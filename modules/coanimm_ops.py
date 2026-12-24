# -*- coding: utf-8 -*-
"""
CoaNIMM — opérations Fichiers vérifiées (couche tool-calling).

Au lieu de régénérer du code Python à chaque fois, le modèle appelle ces
opérations sûres par leur nom. Toutes celles qui MODIFIENT le disque (renommer,
déplacer, supprimer, créer un dossier) sont confinées aux dossiers autorisés par
l'utilisateur (core.database.list_coanimm_paths). Le listage est en lecture seule.

Extensible : pour ajouter une famille (Documents, Images, Voix), créer une
fonction op_*, une entrée dans OPS_TOOLS, un nom dans OPS_NAMES et un cas dans
dispatch_op — rien d'autre à câbler.
"""
import os


def _real(p):
    try:
        return os.path.realpath(os.path.abspath(p))
    except Exception:
        return None


def _within(path, allowed_dirs):
    """Vrai si `path` est dans l'un des dossiers autorisés (ou l'un d'eux)."""
    rp = _real(path)
    if rp is None:
        return False
    for base in (allowed_dirs or []):
        b = _real(base)
        if b and (rp == b or rp.startswith(b + os.sep)):
            return True
    return False


def _err(msg):
    return f"[Refusé] {msg}"


# ──────────────────────────────────────────
# Opérations
# ──────────────────────────────────────────

def op_list_files(directory, allowed_dirs=None):
    """Liste le contenu d'un dossier (lecture seule, autorisée partout)."""
    d = os.path.abspath(os.path.expanduser((directory or '').strip()))
    if not d:
        return "[Erreur] Aucun dossier indiqué."
    if not os.path.isdir(d):
        return f"[Erreur] Dossier introuvable : {d}"
    try:
        entries = sorted(os.listdir(d))
    except Exception as e:
        return f"[Erreur] Lecture impossible : {e}"
    if not entries:
        return f"Le dossier {d} est vide."
    lines = []
    for name in entries[:200]:
        full = os.path.join(d, name)
        if os.path.isdir(full):
            lines.append(f"- {name} (dossier)")
        else:
            try:
                size = os.path.getsize(full)
            except Exception:
                size = 0
            lines.append(f"- {name} (fichier, {size} octets)")
    more = '' if len(entries) <= 200 else f"\n… et {len(entries) - 200} autres."
    return f"Contenu de {d} ({len(entries)} éléments) :\n" + "\n".join(lines) + more


# ──────────────────────────────────────────
# Lecture de fichier — ajouté le 03/12/2026
# ──────────────────────────────────────────
# Pourquoi cet outil existe : ni list_files (qui ne donne que des noms) ni
# extract_document_text (txt/md/csv seulement, 6 000 caractères, sans numéros de
# ligne) ne permettaient de LIRE un fichier de code. Un .py tombait sur
# « Format non pris en charge », et le modèle répondait — honnêtement, mais à
# tort — qu'il n'avait pas accès au fichier.
_MAX_OCTETS_LUS    = 20 * 1024 * 1024   # au-delà : refus net, pas un gel du serveur
_MAX_LIGNES_LUES   = 800                # plafond dur d'un seul appel
_LIGNES_PAR_DEFAUT = 200
_MAX_CAR_LIGNE     = 400                # une ligne plus longue est coupée, et la coupe est dite


def _entier(valeur, defaut):
    try:
        return int(valeur)
    except Exception:
        return defaut


# Fichiers de clés, refusés en LECTURE où qu'ils soient : un contenu de clé ne
# doit jamais entrer dans une réponse. Règle propre à l'outil — le gabarit injecté
# ne la connaît pas (un script généré pouvait déjà lire un .env avant aujourd'hui) ;
# l'y ajouter changerait le comportement des scripts existants : décision séparée,
# pas un effet de bord de ce lot. `.env.example` tombe dans le refus aussi — un
# gabarit de clés nomme les secrets, et le doute ne se tranche pas en faveur de
# la lecture.
_NOMS_SECRETS = {'.env', '.env.local', '.env.production', '.env.development'}
_EXT_SECRETES = ('.pem', '.key', '.pfx', '.p12', '.keystore')


def _est_secret_nimm(path):
    """Vrai si ce fichier ne doit JAMAIS être lu : secrets de NIMM ou clés.

    Deux règles, et une seule source pour chacune :
      - les fichiers secrets de data/ (clés d'API, profils, bases par profil),
        via `coanimm_safety.is_nimm_secret` — même règle que le garde-fou ;
      - les fichiers de clés eux-mêmes (.env, .pem, .key…), où qu'ils soient.
    """
    try:
        from modules.coanimm_safety import is_nimm_secret
        if is_nimm_secret(path):
            return True
    except Exception:
        pass
    try:
        nom = os.path.basename(os.fspath(path)).lower()
    except Exception:
        return False
    return (nom.startswith('.env') or nom in _NOMS_SECRETS
            or nom.endswith(_EXT_SECRETES) or nom.startswith('.nimm_'))


def op_read_file(path, offset=1, limit=_LIGNES_PAR_DEFAUT):
    """Lit un fichier TEXTE et le renvoie par passages, avec numéros de ligne.

    Lecture seule, autorisée partout où l'utilisateur désigne un fichier, à deux
    exceptions près — et les deux sont volontaires :

      - les fichiers secrets de data/ (clés d'API, profils, bases par profil)
        restent fermés, et les fichiers de clés (.env, .pem, .key…) aussi, où
        qu'ils soient : même règle que le garde-fou d'exécution ;
      - l'encodage. Un fichier qui n'est pas de l'UTF-8 valide est REFUSÉ, avec la
        position de l'octet fautif : on ne bascule jamais sur un autre encodage en
        silence, un repli latin-1 abîmerait accents et émojis sans le dire.

    Le découpage par passages (offset, limit) et les numéros de ligne servent au
    modèle : citer un endroit précis, et ne pas avaler 4 000 lignes d'un coup.
    """
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if not p:
        return _err("aucun fichier indiqué.")
    if _est_secret_nimm(p):
        return _err("fichier protégé de NIMM (clés, profils ou bases) : " + p
                    + " — ces fichiers ne sont jamais lisibles par un outil.")
    if os.path.isdir(p):
        return f"[Erreur] {p} est un dossier. Utilise list_files pour le lister."
    if not os.path.isfile(p):
        return f"[Erreur] Fichier introuvable : {p}"
    try:
        taille = os.path.getsize(p)
    except Exception:
        taille = 0
    if taille > _MAX_OCTETS_LUS:
        return (f"[Erreur] Fichier trop volumineux ({taille} octets, plafond "
                f"{_MAX_OCTETS_LUS}) : cet outil lit des fichiers texte ordinaires.")
    try:
        with open(p, 'rb') as f0:
            debut_octets = f0.read(4096)
    except Exception as e:
        return f"[Erreur] Lecture impossible : {e}"
    if b"\x00" in debut_octets:
        return (f"[Erreur] {os.path.basename(p)} semble binaire (octet nul) : "
                "cet outil ne lit que du texte.")
    deb = max(1, _entier(offset, 1))
    nb = max(1, min(_entier(limit, _LIGNES_PAR_DEFAUT), _MAX_LIGNES_LUES))
    sortie, coupees, total, fin_lue = [], 0, 0, 0
    try:
        with open(p, 'r', encoding='utf-8') as f:
            for i, ligne in enumerate(f, 1):
                total = i
                if i < deb or len(sortie) >= nb:
                    continue
                ligne = ligne.rstrip(chr(10))
                if len(ligne) > _MAX_CAR_LIGNE:
                    coupees += 1
                    ligne = (ligne[:_MAX_CAR_LIGNE] + " ... [ligne coupée ici, "
                             + str(len(ligne)) + " caractères]")
                sortie.append(str(i) + ": " + ligne)
                fin_lue = i
    except UnicodeDecodeError as e:
        return (f"[Erreur] {os.path.basename(p)} n'est pas en UTF-8 valide (octet "
                f"{e.start}) : lecture refusée plutôt que de risquer des accents faux. "
                "Dis-le à l'utilisateur au lieu de deviner le contenu.")
    except Exception as e:
        return f"[Erreur] Lecture impossible : {e}"
    if total == 0:
        return f"Le fichier {p} est vide."
    if not sortie:
        return (f"[Erreur] Le fichier {p} ne compte que {total} ligne(s) : "
                f"l'offset {deb} est au-delà. Relance avec un offset plus petit.")
    entete = [f"Fichier {os.path.basename(p)} — {p}",
              f"Lignes {deb} à {fin_lue} sur {total} ({taille} octets)."]
    if fin_lue < total:
        entete.append(f"Il reste {total - fin_lue} ligne(s) : rappelle read_file "
                      f"avec offset={fin_lue + 1} pour la suite.")
    if coupees:
        entete.append(f"{coupees} ligne(s) coupée(s) à {_MAX_CAR_LIGNE} caractères "
                      "(lignes très longues, coupées et signalées).")
    entete.append("")
    entete.extend(sortie)
    return chr(10).join(entete)


def op_make_dir(path, allowed_dirs):
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if not _within(p, allowed_dirs):
        return _err(f"création de dossier hors des dossiers autorisés : {p}")
    try:
        os.makedirs(p, exist_ok=True)
        return f"Dossier créé (ou déjà présent) : {p}"
    except Exception as e:
        return f"[Erreur] Création impossible : {e}"


def op_rename(path, new_name, allowed_dirs):
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if _est_secret_nimm(p):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    nn = (new_name or '').strip()
    if not nn or (os.sep in nn) or (os.altsep and os.altsep in nn):
        return _err("le nouveau nom doit être un simple nom, sans chemin ni séparateur.")
    if not os.path.exists(p):
        return f"[Erreur] Introuvable : {p}"
    dest = os.path.join(os.path.dirname(p), nn)
    if not _within(p, allowed_dirs) or not _within(dest, allowed_dirs):
        return _err(f"renommage hors des dossiers autorisés : {p}")
    if os.path.exists(dest):
        return f"[Erreur] Un élément porte déjà ce nom : {dest}"
    try:
        os.rename(p, dest)
        return f"Renommé : {p} → {dest}"
    except Exception as e:
        return f"[Erreur] Renommage impossible : {e}"


def op_move(source, destination_folder, allowed_dirs):
    src = os.path.abspath(os.path.expanduser((source or '').strip()))
    if _est_secret_nimm(src):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    dst_dir = os.path.abspath(os.path.expanduser((destination_folder or '').strip()))
    if not os.path.exists(src):
        return f"[Erreur] Source introuvable : {src}"
    if not os.path.isdir(dst_dir):
        return f"[Erreur] Dossier de destination introuvable : {dst_dir}"
    dest = os.path.join(dst_dir, os.path.basename(src))
    if not _within(src, allowed_dirs) or not _within(dest, allowed_dirs):
        return _err("déplacement hors des dossiers autorisés (la source et la destination doivent être autorisées).")
    if os.path.exists(dest):
        return f"[Erreur] La destination existe déjà : {dest}"
    try:
        import shutil
        shutil.move(src, dest)
        return f"Déplacé : {src} → {dest}"
    except Exception as e:
        return f"[Erreur] Déplacement impossible : {e}"


def op_delete(path, allowed_dirs):
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if _est_secret_nimm(p):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    if not _within(p, allowed_dirs):
        return _err(f"suppression hors des dossiers autorisés : {p}")
    if not os.path.exists(p):
        return f"[Erreur] Introuvable : {p}"
    try:
        if os.path.isdir(p):
            if os.listdir(p):
                return _err("ce dossier n'est pas vide ; supprime d'abord son contenu (sécurité).")
            os.rmdir(p)
            return f"Dossier vide supprimé : {p}"
        os.remove(p)
        return f"Fichier supprimé : {p}"
    except Exception as e:
        return f"[Erreur] Suppression impossible : {e}"


# ──────────────────────────────────────────
# Consentement cloud durable pour les documents (option C, 04/12/2026)
# ──────────────────────────────────────────
# Décision de Laurent : la question est posée UNE SEULE FOIS, puis l'accord vaut
# pour les documents suivants. Réglage PAR PROFIL (table settings), donc chaque
# profil a le sien et il est révocable dans ⚙️ Paramètres → Documents et OCR cloud.
_CLE_CONSENTEMENT = 'documents_cloud_consenti'

_NOTE_CONSENTEMENT = (chr(10) + chr(10) + "[J'ai noté ton accord : je ne te redemanderai "
                      "plus pour les documents. Tu peux le retirer dans ⚙️ Paramètres → "
                      "Documents et OCR cloud.]")


def _consentement_cloud_memorise():
    """Le profil a-t-il déjà donné son accord pour l'envoi des documents au cloud ?"""
    try:
        import core.database as db
        return str(db.get_setting(_CLE_CONSENTEMENT, '') or '') == '1'
    except Exception:
        return False


def _memoriser_consentement_cloud():
    """Retient l'accord donné une fois. True si c'est NOUVEAU (à annoncer)."""
    try:
        import core.database as db
        if str(db.get_setting(_CLE_CONSENTEMENT, '') or '') == '1':
            return False
        db.set_setting(_CLE_CONSENTEMENT, '1')
        return True
    except Exception:
        return False


def op_extract_text(path, allow_cloud=False, thread_id=None):
    """Extrait le texte d'un document et le renvoie (lecture seule).

    Réutilise modules.enrichissement.extract_any (PDF/Word/RTF/ODT/EPUB/HTML/image
    + OCR). Politique cloud-sur-confirmation : si un OCR cloud (Mistral) est requis
    et non encore autorisé, renvoie un message demandant la confirmation.
    """
    # Option C (04/12/2026) : un accord déjà donné vaut pour tous les documents.
    if not allow_cloud and _consentement_cloud_memorise():
        allow_cloud = True
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if _est_secret_nimm(p):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    if not os.path.isfile(p):
        return f"[Erreur] Fichier introuvable : {p}"
    try:
        import core.hub as hub, modules.enrichissement as enr
        mistral_key = enr.mistral_key_from_settings(hub.load_settings(thread_id))
    except Exception:
        mistral_key = None
    try:
        import modules.enrichissement as enr
        res = enr.extract_any(p, os.path.basename(p), mistral_key=mistral_key,
                              allow_cloud=bool(allow_cloud))
    except Exception as e:
        return f"[Erreur] Extraction impossible : {e}"
    st = res.get('status')
    if st == 'confirmation_required':
        return ("[Confirmation requise] " + res.get('reason', '') +
                " Demande explicitement à l'utilisateur s'il accepte cet envoi au cloud ; "
                "s'il accepte, rappelle extract_document_text avec allow_cloud=true. "
                "S'il refuse et qu'aucun OCR local n'est installé, l'extraction sera impossible.")
    if st == 'error':
        return "[Erreur] " + res.get('message', 'extraction impossible.')
    text = (res.get('text') or '')
    if not text.strip():
        return f"Aucun texte extractible dans {os.path.basename(p)}."
    _MAX = 6000
    if len(text) > _MAX:
        text = text[:_MAX] + "\n…[texte tronqué, document plus long]"
    if allow_cloud and _memoriser_consentement_cloud():
        text += _NOTE_CONSENTEMENT
    return f"Texte extrait de {os.path.basename(p)} (méthode : {res.get('method','?')}) :\n\n" + text


# ──────────────────────────────────────────
# Câblage tool-calling
# ──────────────────────────────────────────

OPS_NAMES = {'list_files', 'read_file', 'rename_file', 'move_file', 'delete_file', 'make_folder', 'extract_document_text'}


def _allowed_bases_from_db():
    import core.database as db
    return [b for b in (_real(p) for p in db.list_coanimm_paths()) if b]


def dispatch_op(name, args, thread_id=None):
    """Exécute une opération Fichiers et renvoie un compte rendu texte (pour le LLM)."""
    args = args or {}
    if name == 'list_files':
        return op_list_files(args.get('directory', ''))
    if name == 'read_file':
        return op_read_file(args.get('path', ''), args.get('offset', 1),
                            args.get('limit', _LIGNES_PAR_DEFAUT))
    if name == 'extract_document_text':
        return op_extract_text(args.get('path', ''), args.get('allow_cloud', False), thread_id)
    try:
        allowed = _allowed_bases_from_db()
    except Exception:
        allowed = []
    if name == 'make_folder':
        return op_make_dir(args.get('path', ''), allowed)
    if name == 'rename_file':
        return op_rename(args.get('path', ''), args.get('new_name', ''), allowed)
    if name == 'move_file':
        return op_move(args.get('source', ''), args.get('destination_folder', ''), allowed)
    if name == 'delete_file':
        return op_delete(args.get('path', ''), allowed)
    return f"[Opération fichier inconnue : {name}]"


def _tool(name, description, properties, required):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}


_CONFINE = (" N'agit que dans les dossiers que l'utilisateur a explicitement autorisés "
            "pour CoaNIMM ; sinon l'opération est refusée et il faut lui demander d'ajouter "
            "le dossier dans « Dossiers autorisés ».")

OPS_TOOLS = [
    _tool("list_files",
          "Liste les fichiers et sous-dossiers d'un dossier du disque (lecture seule). "
          "Utilise-le pour savoir ce que contient un dossier avant d'agir.",
          {"directory": {"type": "string", "description": "Chemin complet du dossier à lister."}},
          ["directory"]),
    _tool("read_file",
          "Lit le contenu d'un fichier TEXTE du disque et te le rend avec les numéros "
          "de ligne (lecture seule, sur n'importe quel fichier que l'utilisateur désigne). "
          "Fonctionne pour le code et les fichiers de données : .py, .js, .json, .txt, .md, "
          ".html, .css, .csv, .log, .bat, .ini, .yml, .toml, .sql, .xml. "
          "Se lit PAR PASSAGES : offset = première ligne voulue (1 = début du fichier), "
          "limit = nombre de lignes (200 par défaut, 800 au plus). La réponse dit toujours "
          "combien de lignes restent et avec quel offset reprendre : ne redemande pas tout "
          "le fichier. Ne promets jamais de lire un fichier de clés (.env, .pem, .key) : il "
          "est refusé, et c'est voulu. Pour un document (PDF, Word, ODT, EPUB, image), utilise plutôt "
          "extract_document_text.",
          {"path": {"type": "string", "description": "Chemin complet du fichier à lire."},
           "offset": {"type": "integer", "description": "Première ligne à renvoyer (1 = début du fichier). Défaut 1."},
           "limit": {"type": "integer", "description": "Nombre de lignes à renvoyer (défaut 200, maximum 800)."}},
          ["path"]),
    _tool("rename_file",
          "Renomme un fichier ou un dossier (même emplacement, nouveau nom)." + _CONFINE,
          {"path": {"type": "string", "description": "Chemin complet de l'élément à renommer."},
           "new_name": {"type": "string", "description": "Nouveau nom simple (sans chemin)."}},
          ["path", "new_name"]),
    _tool("move_file",
          "Déplace un fichier ou un dossier vers un autre dossier." + _CONFINE,
          {"source": {"type": "string", "description": "Chemin complet de l'élément à déplacer."},
           "destination_folder": {"type": "string", "description": "Chemin complet du dossier de destination."}},
          ["source", "destination_folder"]),
    _tool("delete_file",
          "Supprime un fichier (ou un dossier vide)." + _CONFINE,
          {"path": {"type": "string", "description": "Chemin complet de l'élément à supprimer."}},
          ["path"]),
    _tool("make_folder",
          "Crée un nouveau dossier." + _CONFINE,
          {"path": {"type": "string", "description": "Chemin complet du dossier à créer."}},
          ["path"]),
    _tool("extract_document_text",
          "Extrait le texte d'un document (PDF, Word, RTF, ODT, EPUB, HTML, ou image scannée) et te le rend. "
          "Lecture seule, fonctionne sur n'importe quel fichier indiqué par l'utilisateur. "
          "Si le document est scanné et nécessite un OCR cloud (Mistral), l'outil demande d'abord confirmation : "
          "ne mets allow_cloud à true qu'APRÈS un accord explicite de l'utilisateur pour envoyer le contenu au cloud. Un accord durable peut déjà être enregistré : dans ce cas l'outil l'applique seul et il ne faut PAS redemander.",
          {"path": {"type": "string", "description": "Chemin complet du fichier à lire."},
           "allow_cloud": {"type": "boolean", "description": "true uniquement si l'utilisateur a explicitement accepté l'envoi du contenu à l'OCR cloud Mistral. false par défaut."}},
          ["path"]),
]


# ──────────────────────────────────────────
# Famille Documents — résumé (asynchrone : appelle un LLM)
# ──────────────────────────────────────────

def _needs_cloud_confirm(provider, local_mode, allow_cloud):
    """Vrai si résumer enverrait le contenu vers un LLM cloud sans accord préalable."""
    is_local = bool(local_mode) or (str(provider) == 'ollama')
    return (not is_local) and (not allow_cloud)


async def op_summarize(path, allow_cloud=False, thread_id=None):
    """Extrait puis résume un document. Ne renvoie QUE le résumé (le texte intégral
    ne transite pas par la conversation). Politique « cloud sur confirmation » :
    l'OCR cloud (extract_any) ET l'envoi au LLM de synthèse cloud exigent allow_cloud=true.
    En mode local (Ollama), le contenu reste sur la machine, sans confirmation."""
    # Option C (04/12/2026) : un accord déjà donné vaut pour tous les documents.
    if not allow_cloud and _consentement_cloud_memorise():
        allow_cloud = True
    p = os.path.abspath(os.path.expanduser((path or '').strip()))
    if _est_secret_nimm(p):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    if not os.path.isfile(p):
        return f"[Erreur] Fichier introuvable : {p}"
    try:
        import core.hub as hub
        settings = hub.load_settings(thread_id)
    except Exception as e:
        return f"[Erreur] Configuration indisponible : {e}"
    local_mode = bool(settings.get('local_mode'))
    import modules.enrichissement as _enr0
    mistral_key = _enr0.mistral_key_from_settings(settings)

    try:
        import modules.enrichissement as enr
        res = enr.extract_any(p, os.path.basename(p), mistral_key=mistral_key, allow_cloud=bool(allow_cloud))
    except Exception as e:
        return f"[Erreur] Extraction impossible : {e}"
    if res.get('status') == 'confirmation_required':
        return ("[Confirmation requise] " + res.get('reason', '') +
                " Pour l'OCR cloud, rappelle summarize_document avec allow_cloud=true après accord explicite de l'utilisateur.")
    if res.get('status') == 'error':
        return "[Erreur] " + res.get('message', '')
    text = (res.get('text') or '').strip()
    if not text:
        return f"Aucun texte à résumer dans {os.path.basename(p)}."

    try:
        provider, model = hub.get_task_provider_model('synthese', settings)
    except Exception:
        provider, model = (settings.get('provider') or 'anthropic'), None

    if _needs_cloud_confirm(provider, local_mode, allow_cloud):
        return ("[Confirmation requise] Pour résumer ce document, son texte serait envoyé au modèle « "
                + str(provider) + " » (cloud). Demande l'accord explicite de l'utilisateur puis rappelle "
                "summarize_document avec allow_cloud=true. En mode local (Ollama), le résumé resterait sur la machine.")

    try:
        import core.engine as engine
        summary = await engine.call_llm(
            messages=[{'role': 'user', 'content': "Document à résumer :\n\n" + text[:12000]}],
            provider=provider, model=model,
            system_prompt=("Tu résumes fidèlement un document en français, en TEXTE BRUT lisible sur une "
                           "plage braille : aucune mise en forme markdown, pas de puces, des phrases claires. "
                           "Donne les points essentiels et les informations clés, sans rien inventer."),
            max_tokens=900, temperature=0.3,
            api_keys=settings.get('api_keys') or {},
        )
    except Exception as e:
        return f"[Erreur] Résumé impossible : {e}"
    if allow_cloud and _memoriser_consentement_cloud():
        summary = (summary or '') + _NOTE_CONSENTEMENT
    lieu = "en local" if (local_mode or str(provider) == 'ollama') else f"via {provider}"
    return f"Résumé de {os.path.basename(p)} ({lieu}) :\n\n" + (summary or '').strip()



async def op_expurgate_doc(path, consigne='', fmt='docx', allow_cloud=False, thread_id=None):
    """Extrait le texte d'un document, l'expurge (violence/sexualite/grossierete),
    puis produit un nouveau document dans le meme format. Politique cloud sur confirmation."""
    import os as _os
    # Option C (04/12/2026) : un accord déjà donné vaut pour tous les documents.
    if not allow_cloud and _consentement_cloud_memorise():
        allow_cloud = True
    p = _os.path.abspath(_os.path.expanduser((path or '').strip()))
    if _est_secret_nimm(p):
        return '[Erreur] Fichier protégé de NIMM : il ne peut être ni lu, ni déplacé, ni supprimé.'
    if not _os.path.isfile(p):
        return f"[Erreur] Fichier introuvable : {p}"
    try:
        import core.hub as hub
        settings = hub.load_settings(thread_id)
    except Exception as e:
        return f"[Erreur] Configuration indisponible : {e}"
    local_mode = bool(settings.get('local_mode'))
    import modules.enrichissement as enr
    mistral_key = enr.mistral_key_from_settings(settings)

    # 1. Extraction
    try:
        res = enr.extract_any(p, _os.path.basename(p), mistral_key=mistral_key, allow_cloud=bool(allow_cloud))
    except Exception as e:
        return f"[Erreur] Extraction impossible : {e}"
    if res.get('status') == 'confirmation_required':
        return ("[Confirmation requise] " + res.get('reason', '') +
                " Pour l'OCR cloud, rappelle expurgate_document avec allow_cloud=true apres accord.")
    if res.get('status') == 'error':
        return "[Erreur] " + res.get('message', '')
    text = (res.get('text') or '').strip()
    if not text:
        return f"Aucun texte a extraire de {_os.path.basename(p)}."

    # 2. LLM cloud confirm
    try:
        provider, model = hub.get_task_provider_model('synthese', settings)
    except Exception:
        provider = settings.get('provider') or 'anthropic'
        model = None
    if _needs_cloud_confirm(provider, local_mode, allow_cloud):
        return ("[Confirmation requise] Pour expurger ce document, son texte serait envoye a « "
                + str(provider) + " » (cloud). Demande l'accord explicite de l'utilisateur puis rappelle "
                "expurgate_document avec allow_cloud=true. En mode local, le contenu reste sur la machine.")

    # 3. Expurgation LLM
    system_exp = ("Tu es un filtre editorial. Ton seul travail : rendre la version du texte adaptee"
                  " a tous les publics, en retirant ou adoucissant les contenus violents, sexuels, "
                  "horribles ou grossiers. Preserve au maximum la trame narrative. "
                  "Renvoie UNIQUEMENT le texte expurge, sans commentaire.")
    user_prompt = text[:14000]
    if consigne:
        system_exp += "\n\nConsigne supplementaire : " + consigne
    try:
        import core.engine as engine
        expurgated = await engine.call_llm(
            messages=[{'role': 'user', 'content': user_prompt}],
            provider=provider, model=model,
            system_prompt=system_exp,
            max_tokens=4096, temperature=0.3,
            api_keys=settings.get('api_keys') or {},
        )
    except Exception as e:
        return f"[Erreur] Expurgation impossible : {e}"

    # 4. Document produit
    import re, modules.accessible_doc as adoc
    base = re.sub(r'[^\w\s-]', '', _os.path.splitext(_os.path.basename(p))[0]).strip() or 'expurge'
    title = f"Version expurgee — {_os.path.basename(p)}"
    sections = [{"heading": "Texte expurge", "body": expurgated or ''}]
    try:
        out_path = adoc.build_document(title, sections, fmt=fmt, lang='fr')
        # Deplacer dans le workspace
        import shutil, time
        ws = _os.path.join(_os.getcwd(), 'workspace')
        _os.makedirs(ws, exist_ok=True)
        dest = _os.path.join(ws, f"{base}_expurge_{int(time.time())}.{fmt}")
        shutil.move(out_path, dest)
        if allow_cloud and _memoriser_consentement_cloud():
            return f"Document expurge produit : {dest}" + _NOTE_CONSENTEMENT
        return f"Document expurge produit : {dest}"
    except Exception as e:
        return f"[Erreur] Impossible de produire le document : {e}"

ASYNC_OPS_NAMES = {'summarize_document', 'expurgate_document', 'list_ricochets', 'run_ricochet'}

ASYNC_OPS_TOOLS = [
    _tool("summarize_document",
          "Résume un document (PDF, Word, RTF, ODT, EPUB, HTML, image scannée). Extrait le texte "
          "puis le résume, et ne renvoie QUE le résumé (le texte intégral ne passe pas dans la conversation). "
          "Si le résumé nécessite un envoi au cloud (OCR Mistral ou LLM de synthèse cloud), l'outil demande "
          "d'abord confirmation : ne mets allow_cloud à true qu'APRÈS un accord explicite de l'utilisateur. "
          "Un accord durable peut déjà être enregistré : dans ce cas l'outil l'applique seul, sans redemander. "
          "En mode local, le contenu reste sur la machine.",
          {"path": {"type": "string", "description": "Chemin complet du document à résumer."},
           "allow_cloud": {"type": "boolean", "description": "true uniquement si l'utilisateur a explicitement accepté l'envoi du contenu au cloud. false par défaut."}},
          ["path"]),
    _tool("expurgate_document",
          "Extrait le texte d'un document (PDF, Word, ODT, EPUB, image scannée) et produit une "
          "version expurgée (violence, sexualité, grossièretés retirées ou adoucies), "
          "enregistrée dans le workspace. Politique cloud sur confirmation : "
          "mettre allow_cloud=true uniquement après accord explicite. "
          "Un accord durable peut déjà exister : l'outil l'applique seul, sans redemander.",
          {"path": {"type": "string", "description": "Chemin complet du document à expurger."},
           "consigne": {"type": "string", "description": "Consigne supplémentaire (optionnelle)."},
           "fmt": {"type": "string", "description": "Format de sortie : docx (défaut), pdf, epub, html."},
           "allow_cloud": {"type": "boolean", "description": "true uniquement si l'utilisateur a explicitement accepté l'envoi cloud."}},
          ["path"]),
    _tool("list_ricochets",
          "Liste les ricochets (workflows) enregistrés : séquences de bonds validés, rejouables. "
          "Lecture seule. Utilise cet outil quand l'utilisateur demande quels ricochets ou workflows existent.",
          {}, []),
    _tool("run_ricochet",
          "Lance un ricochet (workflow) enregistré, par son nom, avec une entrée facultative "
          "(sujet, chemin de fichier, lien ou texte) qui adapte chaque étape. "
          "NE LANCE un ricochet QUE si l'utilisateur le demande explicitement dans la conversation. "
          "Les capacités sensibles restent soumises aux autorisations déjà accordées : en cas de refus, "
          "transmets le message à l'utilisateur sans insister.",
          {"nom": {"type": "string", "description": "Nom (ou début de nom) du ricochet à lancer."},
           "entree": {"type": "string", "description": "Entrée facultative appliquée aux étapes (sujet, fichier, lien, texte)."}},
          ["nom"]),
]


async def op_codestral_fim(prefix: str, suffix: str = '', stop: list = None,
                           temperature: float = 0.0, thread_id: str = None) -> str:
    """Complète du code via l'API Codestral FIM (/v1/fim/completions).
    prefix : code avant le curseur.
    suffix : code après le curseur (optionnel).
    Renvoie le texte généré uniquement (sans prefix/suffix).
    """
    import httpx, core.database as _db
    keys = _db.get_api_keys_effectives()
    api_key = (keys.get('mistral') or '').strip()
    if not api_key:
        return '[Codestral FIM : clé Mistral non configurée]'
    body = {
        'model': 'codestral-latest',
        'prompt': prefix,
        'suffix': suffix or '',
        'temperature': temperature,
        'max_tokens': 1024,
    }
    if stop:
        body['stop'] = stop
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                'https://codestral.mistral.ai/v1/fim/completions',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
            return data['choices'][0]['message']['content']
    except Exception as e:
        return f'[Codestral FIM erreur : {e}]'


def _find_ricochet(nom: str):
    """Retrouve un workflow par nom : exact (insensible à la casse), sinon
    sous-chaîne si UNE seule correspondance. Renvoie (id, wf) ou (None, message)."""
    import core.database as _db
    nom = (nom or '').strip().lower()
    if not nom:
        return None, "[Erreur] Aucun nom de ricochet indiqué."
    wfs = _db.list_prompts('workflow')
    exact = [(wid, w) for wid, w in wfs.items() if (w.get('label', '') or '').strip().lower() == nom]
    if len(exact) == 1:
        return exact[0]
    partial = [(wid, w) for wid, w in wfs.items() if nom in (w.get('label', '') or '').lower()]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        dispo = ', '.join((w.get('label', '') or wid) for wid, w in list(wfs.items())[:10]) or 'aucun'
        return None, f"[Erreur] Ricochet « {nom} » introuvable. Ricochets disponibles : {dispo}."
    noms = ', '.join(w.get('label', '') for _w, w in partial[:10])
    return None, f"[Erreur] Plusieurs ricochets correspondent à « {nom} » : {noms}. Précise le nom."


async def op_list_ricochets(thread_id=None) -> str:
    """Liste les ricochets enregistrés (lecture seule)."""
    from modules.coanimm import list_workflows
    wfs = list_workflows()
    if not wfs:
        return "Aucun ricochet enregistré. On peut en composer un depuis le panneau CoaNIMM (bonds validés)."
    lines = []
    for w in wfs:
        meta = w.get('meta', {})
        etapes = [e.get('label', '') for e in meta.get('etapes', [])]
        caps = ', '.join(meta.get('capacites', [])) or 'aucune capacité sensible'
        ok = int(meta.get('runs_ok', 0)); err = int(meta.get('runs_err', 0))
        fiab = f" — fiabilité : {ok} réussite(s), {err} échec(s)" if (ok + err) else ''
        lines.append(f"- {w.get('label', w.get('id', '?'))} : {len(etapes)} étape(s) ({' → '.join(etapes)}) ; capacités : {caps}{fiab}")
    return "Ricochets enregistrés :\n" + "\n".join(lines)


async def op_run_ricochet(nom: str, entree: str = '', thread_id=None) -> str:
    """Lance un ricochet par son nom (entrée facultative) via run_workflow —
    mêmes garanties que le panneau : capacités pré-accordées, arrêt-sur-erreur,
    réparation/critique par étape, journalisation."""
    from modules.coanimm import run_workflow
    wid, wf = _find_ricochet(nom)
    if wid is None:
        return wf  # message d'erreur
    result = await run_workflow(wid, thread_id, parametre=(entree or '').strip())
    lines = [result.get('message', '')]
    for s in result.get('steps', []):
        icone = '✓' if s.get('status') == 'ok' else '✗'
        l = f"{icone} {s.get('label', '')}"
        if s.get('error'):
            l += f" — {s['error']}"
        lines.append(l)
    if result.get('files_info'):
        lines.append(result['files_info'])
    if result.get('missing_capabilities'):
        lines.append("Capacités à autoriser dans « Capacités autorisées en exécution » : "
                     + ', '.join(result['missing_capabilities']) + ".")
    return "\n".join(l for l in lines if l)


async def dispatch_async_op(name, args, thread_id=None):
    """Dispatch des opérations asynchrones (appel LLM ou moteur agentique)."""
    args = args or {}
    if name == 'summarize_document':
        return await op_summarize(args.get('path', ''), args.get('allow_cloud', False), thread_id)
    if name == 'expurgate_document':
        return await op_expurgate_doc(args.get('path',''), args.get('consigne',''), args.get('fmt','docx'), args.get('allow_cloud',False), thread_id)
    if name == 'list_ricochets':
        return await op_list_ricochets(thread_id)
    if name == 'run_ricochet':
        return await op_run_ricochet(args.get('nom', ''), args.get('entree', ''), thread_id)
    return f"[Opération asynchrone inconnue : {name}]"
