# -*- coding: utf-8 -*-
"""
CoaNIMM — garde-fous de sécurité pour l'exécution de code généré.

Deux mécanismes complémentaires, selon la politique choisie par l'utilisateur
(« bloquer le pire, confirmer le reste, confiner les écritures ») :

1) classify_for_execution(code) — analyse statique (AST) AVANT exécution :
     - 'blocked'            : capacités refusées d'office (eval, exec, os.system,
                              os.popen, ctypes, winreg, win32api, win32security) ;
     - 'needs_confirmation' : capacités autorisées seulement après accord explicite
                              de l'utilisateur (subprocess, socket, smtplib, ftplib,
                              paramiko, requests/urllib/http — accès réseau).
   NB : un import dynamique (__import__) peut contourner l'analyse statique ; le
   garde-fou runtime (ci-dessous) reste la protection de fond pour les écritures.

2) build_guard_prologue(allowed_dirs, allow_network) — code injecté EN TÊTE du
   script exécuté. Il confine au RUNTIME les écritures, suppressions et
   déplacements aux seuls dossiers autorisés (workspace + dossiers validés par
   l'utilisateur + dossier temporaire système). Les LECTURES restent libres.
   Toute écriture hors zone lève PermissionError avec un message clair.
"""
import ast
import os


# ──────────────────────────────────────────
# 1) Analyse statique : classer le code avant de l'exécuter
# ──────────────────────────────────────────

_BLOCK_IMPORTS = {
    'ctypes':        "utilise ctypes (fonctions système de très bas niveau)",
    'winreg':        "lit ou modifie le registre Windows",
    'win32api':      "accède directement à l'API Windows",
    'win32security': "modifie des paramètres de sécurité Windows",
    '_ctypes':          "utilise ctypes (fonctions système de très bas niveau)",
    '_winapi':          "accède directement à l'API Windows",
    '_posixsubprocess': "lance des programmes sans contrôle",
}

_CONFIRM_IMPORTS = {
    'subprocess': "peut lancer d'autres programmes sur ton ordinateur",
    'socket':     "peut ouvrir des connexions réseau",
    'smtplib':    "peut envoyer des e-mails",
    'ftplib':     "peut se connecter à un serveur FTP",
    'paramiko':   "peut se connecter en SSH",
    'telnetlib':  "peut ouvrir une connexion réseau",
    'sqlite3':    "utilise SQLite : avec ton accord, il pourrait atteindre n'importe quelle base de la machine, mémoires des profils comprises",
    'requests':   "peut accéder à Internet",
    'urllib':     "peut accéder à Internet",
    'http':       "peut accéder à Internet",
}

_NOMS_INTERDITS = {'__import__', '__builtins__', 'eval', 'exec', 'compile', 'globals',
                   'vars', 'breakpoint'}
_ATTRIBUTS_INTERDITS = {'__import__', '__builtins__', '__globals__', '__closure__', '__code__',
                        '__subclasses__', '__loader__', '__spec__', '__dict__', 'f_globals',
                        'f_locals', 'f_back', 'set_authorizer', 'importlib'}
_MODULES_INTERDITS = {'importlib', 'builtins', 'gc', 'inspect', 'runpy', '_io_', '_sqlite3'}

# Appels shell bloqués d'office (obj, attribut)
_BLOCK_ATTR_CALLS = {
    ('os', 'system'): "lance une commande shell via os.system()",
    ('os', 'popen'):  "lance une commande shell via os.popen()",
}


def classify_for_execution(code: str) -> dict:
    """Retourne {'blocked': [{'message':...}], 'needs_confirmation': [{'message':...}]}.

    'blocked' non vide ⇒ refuser l'exécution.
    'needs_confirmation' non vide ⇒ exiger un accord explicite (allow_risky).
    """
    blocked, needs = [], []

    def add(lst, msg):
        if msg not in [x['message'] for x in lst]:
            lst.append({'message': msg})

    try:
        tree = ast.parse(code or '')
    except SyntaxError:
        return {'blocked': blocked, 'needs_confirmation': needs}

    for node in ast.walk(tree):
        # Portes dérobées : import dynamique, exécution de texte, accès aux
        # entrailles de l'interpréteur ou du garde-fou. Refusées dès la mention.
        nom = (node.id if isinstance(node, ast.Name) else
               node.attr if isinstance(node, ast.Attribute) else
               node.name if isinstance(node, ast.alias) else
               node.module if isinstance(node, ast.ImportFrom) else '') or ''
        if ((isinstance(node, ast.Name) and nom in _NOMS_INTERDITS)
                or (isinstance(node, ast.Attribute) and nom in _ATTRIBUTS_INTERDITS)
                or (isinstance(node, (ast.alias, ast.ImportFrom))
                    and nom.split('.')[0] in _MODULES_INTERDITS)
                or (nom.startswith('_nimm') and not isinstance(node, ast.Call))
                or (isinstance(node, ast.Attribute) and nom == 'Connection'
                    and getattr(node.value, 'id', '') == 'sqlite3')
                or (isinstance(node, ast.Attribute) and nom == 'modules'
                    and getattr(node.value, 'id', '') == 'sys')):
            add(blocked, f"utilise « {nom} », qui permet de contourner le bac à sable")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = ([node.module] if isinstance(node, ast.ImportFrom)
                     else [a.name for a in node.names])
            for nm in (names or []):
                if not nm:
                    continue
                root = nm.split('.')[0]
                if root in _BLOCK_IMPORTS:
                    add(blocked, _BLOCK_IMPORTS[root])
                elif root in _CONFIRM_IMPORTS:
                    add(needs, _CONFIRM_IMPORTS[root])
        elif isinstance(node, ast.Call):
            f = node.func
            # __import__('x') et import_module('x') comptent comme « import x »
            appel = getattr(f, 'id', getattr(f, 'attr', ''))
            if (appel in ('__import__', 'import_module') and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                root = node.args[0].value.split('.')[0]
                if root in _BLOCK_IMPORTS:
                    add(blocked, _BLOCK_IMPORTS[root])
                elif root in _CONFIRM_IMPORTS:
                    add(needs, _CONFIRM_IMPORTS[root])
            if isinstance(f, ast.Name) and f.id in ('eval', 'exec'):
                add(blocked, f"exécute du code dynamique avec {f.id}() (risque élevé)")
            elif isinstance(f, ast.Attribute):
                obj = f.value.id if isinstance(f.value, ast.Name) else None
                key = (obj, f.attr)
                if key in _BLOCK_ATTR_CALLS:
                    add(blocked, _BLOCK_ATTR_CALLS[key])

    return {'blocked': blocked, 'needs_confirmation': needs}


# ──────────────────────────────────────────
# 1bis) Capacités déclarées : projection LISIBLE de l'analyse statique
# ──────────────────────────────────────────
#
# capabilities_of() ne bloque RIEN : il déclare ce qu'un script fait, pour l'afficher
# et (plus tard) le faire approuver capacité par capacité. Une seule source de vérité :
# il réutilise la même analyse AST que classify_for_execution.

CAPABILITY_LABELS = {
    'ecriture':       "écrit, déplace ou supprime des fichiers",
    'recherche':      "consulte une ressource (recherche web/GitHub, lecture d'une page, base de connaissances, sous-tâche IA) via NIMM, sans sortir du bac à sable",
    'image':          "génère une image",
    'reseau':         "ouvre des connexions réseau brutes",
    'programme':      "lance d'autres programmes et utilise SQLite (confiance entière envers le script)",
    'email':          "envoie des e-mails",
    'systeme':        "accède à des fonctions système de bas niveau",
    'shell':          "lance des commandes shell",
    'code_dynamique': "exécute du code dynamique (eval/exec)",
}

# imports -> capacité normalisée (réseau NIMM via helpers = 'recherche', distinct du réseau brut)
_CAP_IMPORTS = {
    'ctypes': 'systeme', 'winreg': 'systeme', 'win32api': 'systeme', 'win32security': 'systeme',
    'subprocess': 'programme', 'sqlite3': 'programme',
    'socket': 'reseau', 'requests': 'reseau', 'urllib': 'reseau', 'http': 'reseau',
    'ftplib': 'reseau', 'paramiko': 'reseau', 'telnetlib': 'reseau',
    'smtplib': 'email',
}
# Appels aux helpers NIMM injectés (réseau confiné via localhost) -> capacités douces
_CAP_HELPER_CALLS = {
    'nimm_web_search': 'recherche', 'nimm_github_search': 'recherche',
    'nimm_search_documents': 'recherche', 'nimm_read_url': 'recherche',
    'nimm_video_transcript': 'recherche',
    'nimm_ask_llm': 'recherche', 'nimm_translate': 'recherche', 'nimm_expurgate': 'recherche', 'nimm_expurgate_doc': 'recherche', 'nimm_codestral_fim': 'recherche', 'nimm_ocr_document': 'recherche', 'nimm_read_pdf_visual': 'recherche', 'nimm_ask_documents': 'recherche', 'nimm_describe_video': 'recherche', 'nimm_describe_audio': 'recherche', 'nimm_pin_document': 'recherche',
    'nimm_ask_pinned': 'recherche', 'nimm_list_pinned': 'recherche',
    'nimm_unpin_document': 'recherche',
    'nimm_veille': 'recherche', 'nimm_lire_page': 'recherche', 'nimm_suivre_sujet': 'recherche',
    'nimm_attach_document': 'lecture', 'nimm_detach_document': 'lecture', 'nimm_mistral_speak': 'recherche',
    'nimm_describe_image': 'recherche', 'nimm_simplify': 'recherche', 'nimm_anonymize': 'recherche',
    'nimm_audio_overview': 'recherche',
    'nimm_generate_image': 'image', 'nimm_coloring_page': 'image',
    'nimm_wikipedia': 'recherche', 'nimm_wikidata': 'recherche',
    'nimm_sirene': 'recherche', 'nimm_annuaire': 'recherche', 'nimm_europeana': 'recherche', 'nimm_deepl': 'recherche', 'nimm_datagouv': 'recherche', 'nimm_meteo': 'recherche',
    'nimm_mistral_agent': 'recherche', 'nimm_mistral_list_agents': 'recherche',
    # nimm_qr_code : bénin (local uniquement, pas de réseau externe)
}
# Appels (obj, attr) qui écrivent/déplacent/suppriment
_WRITE_ATTR_CALLS = {
    ('shutil', 'move'), ('shutil', 'copy'), ('shutil', 'copy2'), ('shutil', 'copyfile'),
    ('shutil', 'copytree'), ('shutil', 'rmtree'),
    ('os', 'rename'), ('os', 'replace'), ('os', 'remove'), ('os', 'unlink'),
    ('os', 'mkdir'), ('os', 'makedirs'), ('os', 'rmdir'),
}
# Méthodes pathlib.Path d'écriture (heuristique : on déclare 'ecriture' par prudence)
_WRITE_PATH_METHODS = {'write_text', 'write_bytes', 'mkdir', 'unlink', 'rename', 'replace', 'rmdir', 'touch'}

def _open_is_write(call) -> bool:
    mode = None
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant):
        mode = call.args[1].value
    for kw in call.keywords:
        if kw.arg == 'mode' and isinstance(kw.value, ast.Constant):
            mode = kw.value.value
    return isinstance(mode, str) and any(c in mode for c in ('w', 'a', 'x', '+'))

def capabilities_of(code: str) -> list:
    """Liste TRIÉE des capacités sensibles d'un script (lecture seule, ne bloque rien).
    Projection de la même analyse AST que classify_for_execution."""
    caps = set()
    try:
        tree = ast.parse(code or '')
    except SyntaxError:
        return []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = ([node.module] if isinstance(node, ast.ImportFrom)
                     else [a.name for a in node.names])
            for nm in (names or []):
                root = (nm or '').split('.')[0]
                if root in _CAP_IMPORTS:
                    caps.add(_CAP_IMPORTS[root])
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id in ('eval', 'exec'):
                    caps.add('code_dynamique')
                elif f.id in _CAP_HELPER_CALLS:
                    caps.add(_CAP_HELPER_CALLS[f.id])
                elif f.id == 'open' and _open_is_write(node):
                    caps.add('ecriture')
            elif isinstance(f, ast.Attribute):
                obj = f.value.id if isinstance(f.value, ast.Name) else None
                if (obj, f.attr) in (('os', 'system'), ('os', 'popen')):
                    caps.add('shell')
                elif (obj, f.attr) in _WRITE_ATTR_CALLS:
                    caps.add('ecriture')
                elif f.attr in _WRITE_PATH_METHODS:
                    caps.add('ecriture')
    return sorted(caps)


# ──────────────────────────────────────────
# 2) Garde-fou runtime : confiner les écritures aux dossiers autorisés
# ──────────────────────────────────────────

def build_guard_prologue(allowed_dirs, allow_network: bool = False,
                         allow_programs: bool = False) -> str:
    """Construit le code Python injecté en tête du script exécuté.

    `allowed_dirs` : itérable de dossiers (chemins absolus) où l'écriture est
    permise. Le dossier courant (workspace) et le dossier temporaire système y
    sont ajoutés automatiquement. Si `allow_network` est faux, l'ouverture de
    sockets est bloquée (ceinture + bretelles avec l'analyse statique).
    """
    dirs = [str(d) for d in (allowed_dirs or []) if d]
    literal = "[" + ", ".join(repr(d) for d in dirs) + "]"
    net_block = "" if allow_network else _NET_BLOCK_SNIPPET
    return (_GUARD_TEMPLATE.replace("__ALLOWED_DIRS__", literal)
            .replace("__NIMM_DATA_DIR__", repr(_NIMM_DATA_DIR))
            .replace("__ALLOW_NETWORK__", repr(bool(allow_network)))
            .replace("__ALLOW_PROGRAMS__", repr(bool(allow_programs)))
            .replace("__NET_BLOCK__", net_block)
            .replace("__HOOK__", repr(_HOOK_SOURCE)))


# Dossier data/ de NIMM : ses fichiers DIRECTS sont des secrets (clé Fernet qui
# déchiffre les clés d'API, secret de déverrouillage, profils et PIN hachés,
# bases de chaque profil). Les sous-dossiers (dont l'espace de travail CoaNIMM)
# ne sont PAS concernés. Audit du 18/10/2026 : un script généré pouvait lire
# .nimm_api_keyfile + nimm_*.db et déchiffrer toutes les clés d'API.
_NIMM_DATA_DIR = os.path.realpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'data'))


def is_nimm_secret(path) -> bool:
    """Vrai si `path` est un fichier de data/ qui doit rester inaccessible.

    Même règle que `_nimm_secret` écrite dans le gabarit injecté plus bas : le
    sous-processus ne peut pas appeler cette fonction, la règle y est donc
    recopiée. Les deux doivent rester alignées — le test permanent
    « read_file : les secrets restent fermés » compare les deux, en exécutant
    vraiment le gabarit.

    Pourquoi cette version côté serveur : depuis le 03/12/2026, un outil de chat
    peut LIRE n'importe quel fichier (read_file). Les clés d'API, les profils et
    les bases par profil doivent rester la seule exception.
    """
    if isinstance(path, int):
        return False
    try:
        rp = os.path.realpath(os.path.abspath(os.fspath(path)))
    except Exception:
        return False
    rp = os.path.normcase(rp)
    _data = os.path.normcase(_NIMM_DATA_DIR)
    _b = os.path.basename(rp).lower()
    # Le .env de NIMM, a la racine du programme
    if os.path.dirname(rp) == os.path.dirname(_data) and _b.startswith('.env'):
        return True
    if not rp.startswith(_data + os.sep):
        return False
    # Partout sous data/ : cle de chiffrement, cles globales, bases
    if (_b.startswith(('.nimm_', 'nimm_global'))
            or (_b.startswith('nimm_') and '.db' in _b)):
        return True
    # A la racine de data/ seulement : un script peut avoir son propre
    # users.json ou .env dans son dossier de travail, sous data/.
    return (os.path.dirname(rp) == _data
            and (_b.startswith('.env') or _b.startswith(('users.json', 'appareils.json'))))


_NET_BLOCK_SNIPPET = (
    "try:\n"
    "    import socket as _nimm_sock\n"
    "    _nimm_conn0 = _nimm_sock.socket.connect\n"
    "    _NIMM_LOCAL = ('127.0.0.1', 'localhost', '::1', '0.0.0.0', '')\n"
    "    def _nimm_connect(self, address):\n"
    "        _h = address[0] if isinstance(address, (tuple, list)) else address\n"
    "        if str(_h) not in _NIMM_LOCAL:\n"
    "            raise PermissionError('CoaNIMM a bloque une connexion reseau vers ' + str(_h) + ' (non autorise pour ce script).')\n"
    "        return _nimm_conn0(self, address)\n"
    "    _nimm_sock.socket.connect = _nimm_connect\n"
    "except Exception:\n"
    "    pass\n"
)


# Source du contrôle de fond, exécutée à part dans le script.
_HOOK_SOURCE = r'''
import os, sys

def _poser(bases, donnees, reseau, programmes):
    reel, absolu, fspath = os.path.realpath, os.path.abspath, os.fspath
    casse, sep, joindre = os.path.normcase, os.sep, os.path.join
    dossier, nom_de = os.path.dirname, os.path.basename
    lien = getattr(os, 'readlink', None)
    nul = casse(os.devnull)
    ecriture = (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, 'O_TRUNC', 0))
    data = casse(donnees)
    lancements = ('subprocess.Popen', 'os.system', 'os.exec', 'os.spawn', 'os.posix_spawn',
                  'os.fork', 'os.forkpty', 'os.startfile', 'os.startfile/2', 'pty.spawn',
                  '_winapi.CreateProcess')
    natifs = ('system', '_wsystem', 'popen', '_popen', 'fork', 'execl', 'execv', 'execve',
              'execvp', 'posix_spawn', 'CreateProcessA', 'CreateProcessW', 'WinExec',
              'ShellExecuteA', 'ShellExecuteW')
    # événement -> (position du chemin, position du dir_fd)
    chemins = {'os.remove': ((0, 1),), 'os.rmdir': ((0, 1),), 'os.mkdir': ((0, 2),),
               'os.truncate': ((0, None),), 'os.chmod': ((0, 2),), 'os.chown': ((0, 3),),
               'os.utime': ((0, 3),), 'os.rename': ((0, 2), (1, 3)),
               'os.link': ((0, 2), (1, 3)), 'os.symlink': ((1, 2),),
               'shutil.rmtree': ((0, None),)}

    def texte_de(p):
        p = fspath(p)
        return p.decode('utf-8', 'surrogateescape') if isinstance(p, bytes) else p

    def autorise(p, dir_fd=None):
        if isinstance(p, int):
            return True          # descripteur déjà ouvert, contrôlé à l'ouverture
        try:
            p = texte_de(p)
            if isinstance(dir_fd, int) and dir_fd >= 0 and lien:
                try:
                    p = joindre(lien('/proc/self/fd/%d' % dir_fd), p)
                except OSError:
                    return True
            if casse(p) == nul:
                return True
            r = casse(reel(absolu(p)))
        except Exception:
            return False
        return any(r == casse(b) or r.startswith(casse(b) + sep) for b in bases)

    def secret(p):
        try:
            r = casse(reel(absolu(texte_de(p))))
        except Exception:
            return False
        b = nom_de(r).lower()
        if dossier(r) == dossier(data) and b.startswith('.env'):
            return True
        if not r.startswith(data + sep):
            return False
        if b.startswith(('.nimm_', 'nimm_global')) or (b.startswith('nimm_') and '.db' in b):
            return True
        return dossier(r) == data and b.startswith(('.env', 'users.json', 'appareils.json'))

    def refuser(quoi, cible):
        raise PermissionError('CoaNIMM a bloque ' + quoi + ' : ' + str(cible))

    def interdit_secret(p):
        if secret(p):
            refuser("l'acces a un fichier protege de NIMM", p)

    def base_sqlite(cible):
        """(chemin, lecture seule) pour le nom donné à SQLite."""
        nom = texte_de(cible)
        if nom.startswith('file:'):
            chemin, _, options = nom[5:].partition('?')
            from urllib.parse import unquote
            return unquote(chemin), 'mode=ro' in options or 'mode=memory' in options
        return nom, False

    bibliotheques = (casse(dossier(os.__file__)) + sep,) + tuple(
        casse(p) + sep for p in sys.path
        if p.rstrip('/\\').endswith(('site-packages', 'dist-packages')))

    def demande_par_le_script():
        """Faux seulement pendant le chargement d'une bibliothèque : un import
        se trouve alors dans la pile avant tout code du script."""
        f = sys._getframe(2)
        while f is not None:
            source = f.f_code.co_filename
            if source.startswith('<frozen importlib'):
                return False
            nom = casse(source)
            if not (nom.startswith(bibliotheques) or source.startswith('<frozen ')):
                return True
            f = f.f_back
        return True

    def pas_d_attache(action, fichier, *reste):
        # ATTACH et VACUUM INTO ouvrent un second fichier
        if action == 24 and fichier not in ('', ':memory:'):
            if fichier is None:
                return 1        # nom passé en paramètre : invérifiable
            chemin, lecture = base_sqlite(fichier)
            if secret(chemin) or not (lecture or autorise(chemin)):
                return 1
        return 0

    def controle(event, args):
        if event == 'open':
            p = args[0] if args else None
            if not isinstance(p, (str, bytes)):
                return
            interdit_secret(p)
            mode = args[1] if len(args) > 1 else None
            drapeaux = args[2] if len(args) > 2 else 0
            ecrit = (any(c in mode for c in 'wax+') if isinstance(mode, str)
                     else bool(isinstance(drapeaux, int) and drapeaux & ecriture))
            if ecrit and not autorise(p):
                refuser('une ecriture de fichier hors des dossiers autorises', p)
        elif event in chemins:
            for i, j in chemins[event]:
                dir_fd = args[j] if j is not None and len(args) > j else None
                if not autorise(args[i], dir_fd):
                    refuser('une operation hors des dossiers autorises', args[i])
        elif event == 'sqlite3.connect':
            chemin, lecture = base_sqlite(args[0])
            if chemin not in ('', ':memory:'):
                interdit_secret(chemin)
            # Une connexion SQLite, même en mémoire, peut rattacher n'importe
            # quel fichier : sans accord, aucune.
            if not programmes:
                refuser("l'usage de SQLite sans accord (le script doit commencer par : "
                        "import sqlite3)", args[0])
            if chemin not in ('', ':memory:') and not (lecture or autorise(chemin)):
                refuser("une base hors des dossiers autorises (pour la lire : "
                        "'file:...?mode=ro', uri=True)", chemin)
        elif event in lancements:
            if not programmes:
                refuser("le lancement d'un programme (le script doit commencer par : "
                        "import subprocess)", event)
        elif event.startswith(('ctypes.', 'winreg.', 'gc.get_')):
            if demande_par_le_script():
                refuser("l'acces aux fonctions systeme de bas niveau", event)
            if (event == 'ctypes.dlsym' and not programmes and len(args) > 1
                    and args[1] in natifs):
                refuser("le lancement d'un programme", args[1])
        elif event in ('socket.connect', 'socket.sendto', 'socket.sendmsg'):
            adresse = args[1] if len(args) > 1 else None
            if not reseau and isinstance(adresse, tuple):
                if str(adresse[0]) not in ('127.0.0.1', 'localhost', '::1', '0.0.0.0', ''):
                    refuser('une connexion reseau (non autorisee pour ce script)', adresse[0])

    sys.dont_write_bytecode = True
    sys.addaudithook(controle)
    # Sans accord, aucune connexion ne s'ouvre. Avec accord, cet autoriseur
    # retient un script ordinaire dans ses dossiers ; un script qui cherche à
    # le contourner le peut : donner l'accord, c'est faire confiance au script.
    if programmes:
        try:
            import sqlite3, _sqlite3
        except ImportError:
            return
        ouvrir = _sqlite3.connect

        def connect(*a, **k):
            connexion = ouvrir(*a, **k)
            connexion.set_authorizer(pas_d_attache)
            return connexion

        sqlite3.connect = sqlite3.dbapi2.connect = _sqlite3.connect = connect
'''

_GUARD_TEMPLATE = '''\
# === Garde-fou CoaNIMM (écritures confinées) — injecté automatiquement ===
import builtins as _nimm_b, os as _nimm_os, tempfile as _nimm_tf
_NIMM_ALLOWED = __ALLOWED_DIRS__
def _nimm_real(p):
    try:
        return _nimm_os.path.realpath(_nimm_os.path.abspath(p if isinstance(p, str) else _nimm_os.fspath(p)))
    except Exception:
        return None
_NIMM_BASES = []
for _d in list(_NIMM_ALLOWED) + [_nimm_os.getcwd(), _nimm_tf.gettempdir()]:
    _r = _nimm_real(_d)
    if _r:
        _NIMM_BASES.append(_r)
def _nimm_ok(path):
    # Le puits du système (NUL, /dev/null) n'est pas un fichier.
    if isinstance(path, str) and path.lower() == _nimm_os.devnull.lower():
        return True
    rp = _nimm_real(path)
    if rp is None:
        return False
    for _base in _NIMM_BASES:
        if rp == _base or rp.startswith(_base + _nimm_os.sep):
            return True
    return False
def _nimm_deny(path, what):
    raise PermissionError(
        "CoaNIMM a bloque " + what + " hors des dossiers autorises : " + str(path)
        + ". Ajoute ce dossier dans les Dossiers autorises de CoaNIMM si c'est voulu.")
# Fichiers secrets de NIMM : interdits en LECTURE comme en ecriture
_NIMM_DATA = _nimm_os.path.normcase(__NIMM_DATA_DIR__)
def _nimm_secret(path):
    if isinstance(path, int):
        return False
    rp = _nimm_real(path)
    if not rp:
        return False
    rp = _nimm_os.path.normcase(rp)
    _b = _nimm_os.path.basename(rp).lower()
    if _nimm_os.path.dirname(rp) == _nimm_os.path.dirname(_NIMM_DATA) and _b.startswith('.env'):
        return True
    if not rp.startswith(_NIMM_DATA + _nimm_os.sep):
        return False
    if _b.startswith(('.nimm_', 'nimm_global')) or (_b.startswith('nimm_') and '.db' in _b):
        return True
    return (_nimm_os.path.dirname(rp) == _NIMM_DATA
            and (_b.startswith('.env') or _b.startswith(('users.json', 'appareils.json'))))
def _nimm_deny_secret(path):
    raise PermissionError(
        "CoaNIMM a bloque l'acces a un fichier protege de NIMM (cles, profils ou bases) : "
        + str(path) + ". Ces fichiers ne sont jamais accessibles aux scripts.")
# builtins.open (couvre aussi pathlib.Path.open / write_text / write_bytes)
_nimm_open0 = _nimm_b.open
def _nimm_open(file, mode='r', *a, **k):
    if _nimm_secret(file):
        _nimm_deny_secret(file)
    if not isinstance(file, int):
        _m = mode if isinstance(mode, str) else 'r'
        if any(_c in _m for _c in ('w', 'a', 'x', '+')):
            if not _nimm_ok(file):
                _nimm_deny(file, "une ecriture de fichier")
    return _nimm_open0(file, mode, *a, **k)
_nimm_b.open = _nimm_open
# Contrôle de fond. Les remplacements de fonctions se contournent (posix, nt,
# import dynamique) ; les événements d'audit de Python, eux, partent quel que
# soit le chemin emprunté, et un crochet posé ne se retire pas.
# Le crochet vit dans un espace de noms à part : un script qui redéfinit un nom
# (any, _nimm_real…) ne change pas ce que le contrôle exécute.
_nimm_env = {'__builtins__': dict(_nimm_b.__dict__)}
exec(__HOOK__, _nimm_env)
# io.open (utilisé par pathlib.Path.open / write_text / write_bytes)
import io as _nimm_io
_nimm_io.open = _nimm_open
# Python 3.10 : pathlib garde sa propre reference a io.open (_NormalAccessor),
# capturee a l'import — sans ceci, Path.read_text / write_text echappaient au
# garde-fou (lectures secretes ET ecritures hors zone). Inutile a partir de 3.11.
try:
    import pathlib as _nimm_pl
    if hasattr(getattr(_nimm_pl, '_NormalAccessor', None), 'open'):
        _nimm_pl._NormalAccessor.open = staticmethod(_nimm_open)
except Exception:
    pass
# os.open (bas niveau)
_nimm_osopen0 = _nimm_os.open
_NIMM_WFLAGS = _nimm_os.O_WRONLY | _nimm_os.O_RDWR | _nimm_os.O_CREAT | _nimm_os.O_APPEND | getattr(_nimm_os, 'O_TRUNC', 0)
def _nimm_osopen(path, flags, *a, **k):
    if _nimm_secret(path):
        _nimm_deny_secret(path)
    if (flags & _NIMM_WFLAGS) and not _nimm_ok(path):
        _nimm_deny(path, "une ecriture de fichier")
    return _nimm_osopen0(path, flags, *a, **k)
_nimm_os.open = _nimm_osopen
# Suppressions / créations (1 chemin)
def _nimm_wrap1(name, what):
    _orig = getattr(_nimm_os, name, None)
    if _orig is None:
        return
    def _w(path, *a, **k):
        if not _nimm_ok(path):
            _nimm_deny(path, what)
        return _orig(path, *a, **k)
    setattr(_nimm_os, name, _w)
for _n in ('remove', 'unlink', 'rmdir', 'removedirs', 'mkdir', 'makedirs'):
    _nimm_wrap1(_n, "une operation sur fichier ou dossier")
# Renommer / remplacer (source ET destination)
def _nimm_wrap2(name):
    _orig = getattr(_nimm_os, name, None)
    if _orig is None:
        return
    def _w(src, dst, *a, **k):
        if not _nimm_ok(src):
            _nimm_deny(src, "un deplacement")
        if not _nimm_ok(dst):
            _nimm_deny(dst, "un deplacement")
        return _orig(src, dst, *a, **k)
    setattr(_nimm_os, name, _w)
for _n in ('rename', 'replace'):
    _nimm_wrap2(_n)
# shutil
import shutil as _nimm_sh
def _nimm_sh_dst(name):
    _orig = getattr(_nimm_sh, name, None)
    if _orig is None:
        return
    def _w(src, dst, *a, **k):
        if not _nimm_ok(dst):
            _nimm_deny(dst, "une copie ou un deplacement")
        if name == 'move' and not _nimm_ok(src):
            _nimm_deny(src, "un deplacement")
        return _orig(src, dst, *a, **k)
    setattr(_nimm_sh, name, _w)
for _n in ('move', 'copy', 'copy2', 'copyfile', 'copytree'):
    _nimm_sh_dst(_n)
_nimm_rmtree0 = getattr(_nimm_sh, 'rmtree', None)
if _nimm_rmtree0 is not None:
    def _nimm_rmtree(path, *a, **k):
        if not _nimm_ok(path):
            _nimm_deny(path, "la suppression d'un dossier entier")
        return _nimm_rmtree0(path, *a, **k)
    _nimm_sh.rmtree = _nimm_rmtree
__NET_BLOCK___nimm_env['_poser'](tuple(_NIMM_BASES), __NIMM_DATA_DIR__, __ALLOW_NETWORK__, __ALLOW_PROGRAMS__)
del _nimm_env
# === fin garde-fou CoaNIMM ===
'''


# ──────────────────────────────────────────
# 3) Risques pour AFFICHAGE (UI) — dérivés du MÊME classifieur que le blocage
# ──────────────────────────────────────────

# Opérations confinées mais notables (informationnel : le garde-fou les limite
# déjà aux dossiers autorisés, mais on les signale à l'utilisateur).
_WARN_DELETE_CALLS = {
    ('shutil', 'rmtree'): "supprime un dossier entier et son contenu (dans les dossiers autorisés uniquement)",
    ('os', 'remove'):     "supprime des fichiers (dans les dossiers autorisés uniquement)",
    ('os', 'unlink'):     "supprime des fichiers (dans les dossiers autorisés uniquement)",
    ('os', 'rmdir'):      "supprime des dossiers (dans les dossiers autorisés uniquement)",
}


def _scan_delete_warnings(code: str) -> list:
    out, seen = [], set()
    try:
        tree = ast.parse(code or '')
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            obj = node.func.value.id if isinstance(node.func.value, ast.Name) else None
            key = (obj, node.func.attr)
            if key in _WARN_DELETE_CALLS and key not in seen:
                seen.add(key)
                out.append(_WARN_DELETE_CALLS[key])
    return out


def risks_for_display(code: str) -> list:
    """Liste d'avertissements pour l'interface, dérivée de classify_for_execution
    (donc cohérente avec ce qui est réellement bloqué / à confirmer) + les
    suppressions notables. Format : [{'level': 'danger'|'warning', 'message': str}]."""
    c = classify_for_execution(code)
    out = []
    for r in c.get('blocked', []):
        out.append({'level': 'danger', 'message': r['message']})
    for r in c.get('needs_confirmation', []):
        out.append({'level': 'warning', 'message': r['message']})
    return out
