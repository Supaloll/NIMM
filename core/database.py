# ============================================
# NIMM — core/database.py
# Gestion SQLite : conversations + mémoire
# ============================================

import re
import sqlite3
import os
import tempfile
import functools
import json
import uuid
import threading
import time
from datetime import datetime
from contextlib import contextmanager
from contextvars import ContextVar

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
_user_ctx: ContextVar[str] = ContextVar('nimm_user', default='')

# Preuves d'identité jointes à la requête HTTP en cours. None = travail interne
# (démarrage, tâche planifiée) : aucun verrou à appliquer.
_preuves_ctx: ContextVar = ContextVar('nimm_preuves', default=None)


class ProfilVerrouille(Exception):
    """Accès à un profil protégé par PIN sans preuve d'identité."""

    def __init__(self, user_id: str):
        super().__init__(user_id)
        self.user_id = user_id


def set_preuves(preuves):
    _preuves_ctx.set(preuves)


def set_user_context(user_id: str):
    """Définit l'utilisateur actif pour ce contexte asyncio.

    Point de passage unique : un profil à PIN ne devient actif, pendant une
    requête, que si elle prouve son identité."""
    if not profil_ouvert(user_id):
        raise ProfilVerrouille(user_id)
    _user_ctx.set(user_id)

def get_current_user() -> str:
    """Retourne l'identifiant de l'utilisateur actif.
    Retourne '' par défaut (pas de 'laurent' fantôme) pour éviter
    de créer une DB 'laurent' involontairement."""
    return _user_ctx.get()

def is_current_user_admin() -> bool:
    """L'utilisateur courant est-il administrateur (propriétaire) ?
    Tolérant pour ne pas casser une install mono-profil : sans gestion
    multi-profil (aucun users.json), l'install est personnelle -> True.
    Avec des profils, on lit le flag admin du profil courant ; sans identité
    posée mais un seul profil, c'est forcément le propriétaire."""
    try:
        users = _load_users()
    except Exception:
        return True
    if not users:
        return True
    uid = get_current_user()
    if not uid:
        return len(users) == 1 and not (_preuves_ctx.get() is not None
                                        and users[0].get('pin_hash'))
    for u in users:
        if u.get('id') == uid:
            return bool(u.get('admin'))
    return False

def get_db_path(user_id: str = None) -> str:
    """Chemin vers la DB de l'utilisateur (courant si non précisé).
    Retourne None si aucun utilisateur n'est défini (évite de créer nimm_.db fantôme)."""
    uid = user_id or _user_ctx.get()
    if not uid:
        return None
    if not identifiant_valide(uid):
        raise ValueError("Identifiant de profil non valide.")
    return os.path.join(DATA_DIR, f'nimm_{uid}.db')


def identifiant_valide(user_id: str) -> bool:
    """L'identifiant compose un nom de fichier : ni chemin ni caractère réservé."""
    return bool((user_id or '').strip()) and '..' not in user_id \
        and not any(c in '\\/:*?"<>|\'' or ord(c) < 32 for c in user_id)


def profil_connu(user_id: str) -> bool:
    """L'identifiant reçu désigne-t-il exactement un profil enregistré ? Tant
    qu'aucun profil n'existe (premier lancement), tout identifiant sain passe."""
    if not identifiant_valide(user_id):
        return False
    users = _load_users()
    return not users or any(u.get('id') == user_id for u in users)

# Transaction en cours : les fonctions appelées à l'intérieur partagent la même
# connexion, et rien n'est validé avant la sortie du bloc.
_transaction_ctx: ContextVar = ContextVar('nimm_transaction', default=None)


class _ConnPartagee:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, nom):
        return getattr(self._conn, nom)

    def commit(self):
        pass

    def close(self):
        pass


@contextmanager
def transaction(user_id: str = None):
    """Tout ou rien : un souvenir et sa réciproque ne se séparent pas."""
    chemin = get_db_path(user_id)
    active = _transaction_ctx.get()
    if chemin is None or (active and active[0] == chemin):
        yield
        return
    conn = get_conn(user_id)
    jeton = _transaction_ctx.set((chemin, _ConnPartagee(conn)))
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        _transaction_ctx.reset(jeton)
        conn.close()


def get_conn(user_id: str = None):
    db_path = get_db_path(user_id)
    if db_path is None:
        raise RuntimeError("Aucun utilisateur defini — impossible d'ouvrir une connexion DB. "
                           "Appeler set_user_context() ou passer user_id avant.")
    active = _transaction_ctx.get()
    if active and active[0] == db_path:
        return active[1]
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    return conn

# ══════════════════════════════════════════
# GESTION DES PROFILS UTILISATEURS
# ══════════════════════════════════════════

_USERS_FILE = os.path.join(DATA_DIR, 'users.json')

# Un seul écrivain à la fois sur toute la séquence lecture, modification,
# écriture : sinon deux requêtes se perdent mutuellement leurs changements.
verrou_profils_fichier = threading.RLock()


def _sous_verrou_profils(fonction):
    @functools.wraps(fonction)
    def enveloppe(*args, **kwargs):
        with verrou_profils_fichier:
            return fonction(*args, **kwargs)
    return enveloppe


@_sous_verrou_profils
def _load_users() -> list:
    if not os.path.exists(_USERS_FILE):
        return []
    try:
        with open(_USERS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []

@_sous_verrou_profils
def _save_users(users: list):
    os.makedirs(DATA_DIR, exist_ok=True)
    # Fichier provisoire propre à l'appel, puis remplacement.
    descripteur, provisoire = tempfile.mkstemp(dir=DATA_DIR, prefix='users.', suffix='.partiel')
    try:
        with os.fdopen(descripteur, 'w', encoding='utf-8') as f:
            json.dump(users, f, ensure_ascii=False, indent=2)
        for essai in range(10):
            try:
                os.replace(provisoire, _USERS_FILE)
                return
            except PermissionError:
                if essai == 9:      # Windows : antivirus ou lecteur encore ouvert
                    raise
                time.sleep(0.05 * (essai + 1))
    finally:
        if os.path.exists(provisoire):
            os.remove(provisoire)

def get_all_users() -> list:
    """Retourne la liste de tous les profils."""
    return _load_users()

def appliquer_choix_installation() -> None:
    """Voix et recherche par le sens choisies à l'installation, pour le profil actif."""
    try:
        with open(os.path.join(DATA_DIR, 'install_defaults.json'), encoding='utf-8') as f:
            choix = json.load(f)
        for cle in ('tts_voice', 'embeddings_enabled'):
            if choix.get(cle):
                set_setting(cle, str(choix[cle]))
    except (OSError, ValueError):
        pass

@_sous_verrou_profils
def create_user(user_id: str, name: str, emoji: str = '👤', admin: bool = False) -> dict:
    """Crée un nouveau profil et initialise sa DB.
    N'appelle PAS set_setting('user_name', ...) — c'est l'onboarding qui le fait,
    pour éviter que le frontend saute l'écran d'onboarding."""
    if not identifiant_valide(user_id):
        raise ValueError("Identifiant de profil non valide.")
    users = _load_users()
    if any(u['id'] == user_id for u in users):
        raise ValueError(f"Profil '{user_id}' déjà existant.")
    user = {'id': user_id, 'name': name, 'emoji': emoji, 'admin': admin}
    users.append(user)
    _save_users(users)
    init_db(user_id)
    # Parametres par defaut pour le nouveau profil
    set_setting('provider',    'deepseek')
    set_setting('model',       'deepseek-flash')
    set_setting('mask',        'lia')
    appliquer_choix_installation()
    print(f'[DB] Profil créé : {user_id} ({name})')
    return user

@_sous_verrou_profils
def delete_user(user_id: str):
    """Supprime un profil (fichier users.json uniquement — DB conservée)."""
    all_users = _load_users()
    admins = [u for u in all_users if u.get('admin')]
    if len(admins) == 1 and admins[0]['id'] == user_id:
        raise ValueError("Impossible de supprimer le dernier administrateur.")
    users = [u for u in all_users if u['id'] != user_id]
    _save_users(users)
    print(f'[DB] Profil supprimé : {user_id}')

@_sous_verrou_profils
def update_user(user_id: str, name: str = None, emoji: str = None, admin: bool = None) -> dict:
    """Met à jour le nom, l'emoji ou le flag admin d'un profil."""
    users = _load_users()
    for u in users:
        if u['id'] == user_id:
            if name  is not None: u['name']  = name
            if emoji is not None: u['emoji'] = emoji
            if admin is not None: u['admin'] = admin
            _save_users(users)
            return u
    raise ValueError(f"Profil '{user_id}' introuvable.")

# ══════════════════════════════════════════
# GESTION SAUVEGARDE — config machine (pas par profil)
# ══════════════════════════════════════════
#
# Le dossier de sauvegarde et l'état de planification sont globaux
# (une sauvegarde couvre TOUTES les DB des profils), donc stockés
# à part des settings par profil, même famille que users.json.

_BACKUP_CONFIG_FILE = os.path.join(DATA_DIR, 'backup_config.json')

_BACKUP_CONFIG_DEFAUT = {
    'folder_path': '',
    'auto_enabled': False,
    'dismissed': False,
    'last_backup_at': None,
    'last_backup_ok': None,
    'last_backup_message': '',
}

def get_backup_config() -> dict:
    """Retourne la config de sauvegarde (fusionnée avec les défauts —
    tolère un fichier absent ou partiel)."""
    if not os.path.exists(_BACKUP_CONFIG_FILE):
        return dict(_BACKUP_CONFIG_DEFAUT)
    try:
        with open(_BACKUP_CONFIG_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        merged = dict(_BACKUP_CONFIG_DEFAUT)
        merged.update(data)
        return merged
    except Exception:
        return dict(_BACKUP_CONFIG_DEFAUT)

def set_backup_config(**champs) -> dict:
    """Met à jour un ou plusieurs champs de la config de sauvegarde."""
    config = get_backup_config()
    for k, v in champs.items():
        if k in _BACKUP_CONFIG_DEFAUT:
            config[k] = v
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_BACKUP_CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    return config

def profil_du_fil(thread_id: str) -> str:
    """Profil dont la base contient ce fil, ou ''."""
    if not thread_id:
        return ''
    for uid, chemin in list_user_db_paths():
        if not chemin or not os.path.exists(chemin):
            continue
        conn = sqlite3.connect(chemin)
        try:
            if conn.execute('SELECT 1 FROM threads WHERE thread_id = ?', (thread_id,)).fetchone():
                return uid
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return ''

def list_user_db_paths() -> list:
    """Retourne [(user_id, chemin_db), ...] pour tous les profils connus,
    y compris sans profil déclaré (fallback : scan des fichiers nimm_*.db)."""
    users = _load_users()
    if users:
        return [(u['id'], get_db_path(u['id'])) for u in users]
    # Fallback mono-profil / pas de users.json : scan direct du dossier data/
    resultats = []
    try:
        for nom in os.listdir(DATA_DIR):
            if nom.startswith('nimm_') and nom.endswith('.db'):
                uid = nom[len('nimm_'):-len('.db')]
                resultats.append((uid, os.path.join(DATA_DIR, nom)))
    except Exception:
        pass
    return resultats

# ══════════════════════════════════════════
# VERROU DE SESSION — PIN local (haché) + identité Tailscale
# ══════════════════════════════════════════
#
# But : empêcher la POLLUTION de mémoire quand on bascule par erreur sur la
# session d'un autre profil sur le PC partagé. Local : PIN par profil (haché,
# jamais en clair). Distant : un profil peut être lié à une identité Tailscale,
# et seul le porteur de cette identité peut écrire dans cette session.
# INERTE par défaut : sans pin_hash ni ts_login, aucun comportement ne change.

import hashlib as _hashlib, hmac as _hmac, secrets as _secrets, base64 as _b64

_UNLOCK_SECRET_FILE = os.path.join(DATA_DIR, '.nimm_unlock_secret')


def _unlock_secret() -> bytes:
    """Secret serveur (généré une fois) pour signer les jetons de déverrouillage."""
    try:
        if os.path.exists(_UNLOCK_SECRET_FILE):
            # Octets bruts : un ancien secret binaire peut commencer ou finir
            # par un blanc, qu'il ne faut pas retirer.
            with open(_UNLOCK_SECRET_FILE, 'rb') as f:
                data = f.read()
            if data:
                return data
    except Exception:
        pass
    # En hexadécimal : la relecture fait strip(), qui amputait un secret binaire
    # commençant ou finissant par un blanc, et invalidait les jetons émis.
    sec = _secrets.token_hex(32).encode('ascii')
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(_UNLOCK_SECRET_FILE, 'wb') as f:
            f.write(sec)
        try:
            os.chmod(_UNLOCK_SECRET_FILE, 0o600)
        except Exception:
            pass
    except Exception:
        pass
    return sec


def _hash_pin(pin: str, salt: bytes) -> str:
    dk = _hashlib.pbkdf2_hmac('sha256', (pin or '').encode('utf-8'), salt, 120000)
    return _b64.b64encode(dk).decode('ascii')


@_sous_verrou_profils
def set_user_pin(user_id: str, pin: str) -> None:
    """Définit (pin non vide) ou retire (pin vide) le PIN d'un profil.
    Stocké haché (PBKDF2 + sel) dans users.json — jamais en clair."""
    users = _load_users()
    for u in users:
        if u['id'] == user_id:
            if pin:
                salt = _secrets.token_bytes(16)
                u['pin_salt'] = _b64.b64encode(salt).decode('ascii')
                u['pin_hash'] = _hash_pin(pin, salt)
            else:
                u.pop('pin_salt', None)
                u.pop('pin_hash', None)
            _save_users(users)
            return
    raise ValueError(f"Profil '{user_id}' introuvable.")


def user_has_pin(user_id: str) -> bool:
    for u in _load_users():
        if u['id'] == user_id:
            return bool(u.get('pin_hash'))
    return False


def verify_user_pin(user_id: str, pin: str) -> bool:
    """True si le PIN correspond, ou si le profil n'a pas de PIN défini."""
    for u in _load_users():
        if u['id'] == user_id:
            ph, ps = u.get('pin_hash'), u.get('pin_salt')
            if not ph or not ps:
                return True  # pas de verrou
            try:
                salt = _b64.b64decode(ps)
            except Exception:
                return False
            return _hmac.compare_digest(_hash_pin(pin or '', salt), ph)
    return False


PIN_LONGUEUR_MIN = 4             # exigée d'un PIN nouveau ou changé
DUREE_DEVERROUILLAGE = 12 * 3600  # validité d'un jeton de déverrouillage, en secondes


def _signer_deverrouillage(user_id: str, fin: int) -> str:
    message = f"{user_id or ''}|{_empreinte_pin(user_id)}|{fin}".encode('utf-8')
    return _hmac.new(_unlock_secret(), message, _hashlib.sha256).hexdigest()


def unlock_token(user_id: str) -> str:
    """Jeton opaque prouvant que le PIN de user_id a été fourni (HMAC du secret).
    Forme « échéance.signature » : il expire, et changer de PIN l'annule."""
    fin = int(time.time()) + DUREE_DEVERROUILLAGE
    return f"{fin}.{_signer_deverrouillage(user_id, fin)}"


# ── Verrou de profil et droits du propriétaire ──

# Jetons remis aux scripts CoaNIMM pour rappeler NIMM : mémoire seule, courts.
_jetons_scripts = {}
_DUREE_JETON_SCRIPT = 900


def jeton_script(user_id: str) -> str:
    maintenant = time.time()
    for jeton, (_, fin) in list(_jetons_scripts.items()):
        if fin < maintenant:
            _jetons_scripts.pop(jeton, None)
    jeton = _secrets.token_urlsafe(32)
    _jetons_scripts[jeton] = (user_id, maintenant + _DUREE_JETON_SCRIPT)
    return jeton


def profil_ouvert(user_id: str) -> bool:
    """La requête en cours peut-elle agir au nom de ce profil ?"""
    preuves = _preuves_ctx.get()
    if preuves is None or not user_id:
        return True
    # Une requête ne peut agir qu'au nom d'un profil enregistré : un
    # identifiant inventé n'a pas de PIN et ouvrirait le fichier d'un autre.
    if not profil_connu(user_id):
        return False
    if not user_has_pin(user_id):
        return True
    # Ticket signé : posé par la couche de sécurité pour les seules lectures de
    # fichiers, que le navigateur charge sans pouvoir envoyer d'en-têtes.
    if preuves.get('ticket') == user_id:
        return True
    ts = preuves.get('ts') or ''
    if ts and find_user_by_ts_login(ts) == user_id:
        return True
    if check_unlock_token(user_id, preuves.get('unlock') or ''):
        return True
    script = _jetons_scripts.get(preuves.get('script') or '')
    if script and script[0] == user_id and script[1] >= time.time():
        return True
    appareil = verifier_jeton_appareil(preuves.get('appareil') or '', maj_last_seen=False)
    return bool(appareil and appareil.get('user') == user_id)


def proprietaire_defini() -> bool:
    return any(u.get('admin') for u in _load_users())


def est_proprietaire(user_id: str) -> bool:
    """Ce profil est-il le propriétaire, identité prouvée ? Sans propriétaire
    désigné (installation personnelle), aucune restriction."""
    users = _load_users()
    if not any(u.get('admin') for u in users):
        return True
    if not user_id:
        return len(users) == 1 and not users[0].get('pin_hash')
    return any(u.get('id') == user_id and u.get('admin') for u in users) \
        and profil_ouvert(user_id)


_ACCES_FILE = os.path.join(DATA_DIR, 'nimm_global_acces.json')


def code_reserve_au_proprietaire() -> bool:
    try:
        with open(_ACCES_FILE, 'r', encoding='utf-8') as f:
            return bool(json.load(f).get('code_reserve', True))
    except FileNotFoundError:
        return True
    except Exception:
        return True


def regler_code_reserve(reserve: bool) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    _ecrire_atomique(_ACCES_FILE, json.dumps({'code_reserve': bool(reserve)}).encode('utf-8'))


def code_autorise() -> bool:
    """Le profil en cours peut-il faire exécuter du code sur cette machine ?"""
    if _preuves_ctx.get() is None or not code_reserve_au_proprietaire():
        return True
    return not proprietaire_defini() or is_current_user_admin()


MESSAGE_CODE_RESERVE = ("L'exécution de code est réservée au propriétaire de NIMM. "
                        "Il peut l'ouvrir aux autres profils dans les réglages, onglet des profils.")

# Essais de PIN : cinq erreurs, puis cinq minutes d'attente (par profil).
_essais_pin = {}


def attente_pin(user_id: str) -> int:
    """Secondes à patienter avant un nouvel essai (0 = essai permis)."""
    _, fin = _essais_pin.get(user_id, (0, 0))
    return max(0, int(fin - time.time()))


def noter_essai_pin(user_id: str, reussi: bool) -> None:
    if reussi:
        _essais_pin.pop(user_id, None)
        return
    erreurs = _essais_pin.get(user_id, (0, 0))[0] + 1
    fin = time.time() + 300 if erreurs >= 5 else 0
    _essais_pin[user_id] = (0 if fin else erreurs, fin)


def check_unlock_token(user_id: str, token: str) -> bool:
    fin, _, signature = (token or '').partition('.')
    try:
        echeance = int(fin)
    except ValueError:
        return False
    if echeance < time.time():
        return False
    return _hmac.compare_digest(signature.encode('utf-8'),
                                _signer_deverrouillage(user_id, echeance).encode('ascii'))


# ══════════════════════════════════════════
# APPAREILS DE CONFIANCE — « ce PC est celui de Laurent »
# ══════════════════════════════════════════
# But : ne plus saisir le PIN à chaque lancement sur une machine personnelle,
# et ne le redemander que quand on change de profil.
#
# Le navigateur garde un jeton long ; le serveur n'en stocke que l'empreinte
# SHA-256. Trois garde-fous que le jeton de session historique n'avait pas
# (HMAC déterministe, identique sur tous les appareils, et immortel) :
#   - un appareil = un profil, avec un jeton propre à cet appareil ;
#   - révocable, un par un ou tous d'un coup ;
#   - invalidé si le PIN du profil change (empreinte du PIN mémorisée).

_APPAREILS_FILE = os.path.join(DATA_DIR, 'appareils.json')
_APPAREIL_TOUCH_DELAI = 3600   # secondes avant de réécrire « last_seen »


def _load_appareils() -> list:
    if not os.path.exists(_APPAREILS_FILE):
        return []
    try:
        with open(_APPAREILS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        liste = data.get('appareils') if isinstance(data, dict) else data
        return liste if isinstance(liste, list) else []
    except Exception as e:
        print(f"[APPAREILS] Lecture impossible : {e}")
        return []


def _save_appareils(appareils: list) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(_APPAREILS_FILE, 'w', encoding='utf-8') as f:
            json.dump({'appareils': appareils}, f, ensure_ascii=False, indent=2)
        try:
            os.chmod(_APPAREILS_FILE, 0o600)
        except Exception:
            pass
    except Exception as e:
        print(f"[APPAREILS] Ecriture impossible : {e}")


def _empreinte_jeton(jeton: str) -> str:
    return _hashlib.sha256((jeton or '').encode('utf-8')).hexdigest()


def _empreinte_pin(user_id: str) -> str:
    """Empreinte du PIN actuel — change dès que le PIN change ou disparaît."""
    for u in _load_users():
        if u.get('id') == user_id:
            return _hashlib.sha256((u.get('pin_hash') or '').encode('utf-8')).hexdigest()
    return ''


def etat_des_preuves(user_id: str) -> str:
    """Change dès qu'un appareil du profil est ajouté ou révoqué, ou que son
    identité Tailscale change : les tickets signés avec l'ancien état meurent."""
    appareils = sorted(str(a.get('id', '')) for a in _load_appareils() if a.get('user') == user_id)
    ts = next((u.get('ts_login', '') for u in _load_users() if u.get('id') == user_id), '')
    return '|'.join(appareils) + '#' + str(ts)


def _appareil_public(rec: dict) -> dict:
    """Vue d'un appareil, sans aucune empreinte."""
    return {'id': rec.get('id', ''), 'user': rec.get('user', ''),
            'label': rec.get('label', ''), 'created': rec.get('created', ''),
            'last_seen': rec.get('last_seen', '')}


def creer_appareil(user_id: str, label: str = '') -> tuple:
    """Crée un appareil de confiance. Retourne (fiche publique, jeton en clair).

    Le jeton n'existe qu'ici, une seule fois : il repart vers le navigateur et
    n'est jamais conservé en clair côté serveur.
    """
    jeton = _secrets.token_urlsafe(32)
    maintenant = datetime.now().isoformat(timespec='seconds')
    rec = {
        'id': uuid.uuid4().hex[:12],
        'user': user_id,
        'label': (label or 'Appareil').strip()[:40],
        'jeton_empreinte': _empreinte_jeton(jeton),
        'pin_empreinte': _empreinte_pin(user_id),
        'created': maintenant,
        'last_seen': maintenant,
    }
    appareils = _load_appareils()
    appareils.append(rec)
    _save_appareils(appareils)
    return _appareil_public(rec), jeton


def verifier_jeton_appareil(jeton: str, maj_last_seen: bool = True):
    """Appareil correspondant à ce jeton, ou None.

    Refuse, et supprime l'appareil, si le profil a disparu ou si son PIN a changé
    depuis l'enregistrement : changer son PIN doit fermer les portes restées
    ouvertes sur d'anciens appareils.
    """
    if not jeton:
        return None
    cible = _empreinte_jeton(jeton)
    appareils = _load_appareils()
    profils = {u.get('id') for u in _load_users()}
    modifie = False
    trouve = None
    for rec in list(appareils):
        if not _hmac.compare_digest(rec.get('jeton_empreinte', ''), cible):
            continue
        if rec.get('user') not in profils:
            appareils.remove(rec)
            modifie = True
            break
        if rec.get('pin_empreinte', '') != _empreinte_pin(rec.get('user', '')):
            appareils.remove(rec)
            modifie = True
            print(f"[APPAREILS] Jeton revoque : le PIN de {rec.get('user')} a change.")
            break
        trouve = rec
        if maj_last_seen:
            maintenant = datetime.now()
            try:
                dernier = datetime.fromisoformat(rec.get('last_seen', ''))
                ecart = (maintenant - dernier).total_seconds()
            except Exception:
                ecart = _APPAREIL_TOUCH_DELAI + 1
            if ecart > _APPAREIL_TOUCH_DELAI:
                rec['last_seen'] = maintenant.isoformat(timespec='seconds')
                modifie = True
        break
    if modifie:
        _save_appareils(appareils)
    return _appareil_public(trouve) if trouve else None


def lister_appareils(user_id: str = None) -> list:
    """Appareils de confiance (sans empreintes), éventuellement d'un seul profil."""
    liste = [_appareil_public(r) for r in _load_appareils()]
    if user_id:
        liste = [a for a in liste if a.get('user') == user_id]
    return sorted(liste, key=lambda a: a.get('last_seen', ''), reverse=True)


def revoquer_appareil(device_id: str) -> bool:
    appareils = _load_appareils()
    restants = [a for a in appareils if a.get('id') != device_id]
    if len(restants) == len(appareils):
        return False
    _save_appareils(restants)
    return True


def revoquer_appareils(user_id: str = None) -> int:
    """Oublie les appareils d'un profil (ou tous si user_id est vide)."""
    appareils = _load_appareils()
    if user_id:
        restants = [a for a in appareils if a.get('user') != user_id]
    else:
        restants = []
    n = len(appareils) - len(restants)
    if n:
        _save_appareils(restants)
    return n


@_sous_verrou_profils
def set_user_ts_login(user_id: str, ts_login: str) -> None:
    """Lie (ou délie si vide) un profil à une identité Tailscale (Tailscale-User-Login)."""
    users = _load_users()
    for u in users:
        if u['id'] == user_id:
            if ts_login:
                u['ts_login'] = ts_login
            else:
                u.pop('ts_login', None)
            _save_users(users)
            return
    raise ValueError(f"Profil '{user_id}' introuvable.")


def find_user_by_ts_login(ts_login: str):
    """id du profil lié à cette identité Tailscale, ou None."""
    if not ts_login:
        return None
    for u in _load_users():
        if u.get('ts_login') and u['ts_login'].lower() == ts_login.lower():
            return u['id']
    return None


def init_bibliotheque(conn):
    """Crée la table bibliothèque si elle n'existe pas."""
    conn.execute('''
        CREATE TABLE IF NOT EXISTS bibliotheque (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            titre            TEXT    NOT NULL,
            sujet_principal  TEXT    DEFAULT '',
            tags             TEXT    DEFAULT '',
            resume_texte     TEXT    DEFAULT '',
            os_json          TEXT    DEFAULT '',
            os_riche         TEXT    DEFAULT '',
            categories       TEXT    DEFAULT '',
            status           TEXT    DEFAULT 'active',
            thread_id_source TEXT    DEFAULT '',
            date_conversation TEXT   DEFAULT '',
            date_creation    TEXT    NOT NULL
        )
    ''')
    conn.commit()

    # ── Migrations douces — colonnes ajoutées après la création initiale ──
    for col, definition in [
        ('os_riche',   'TEXT DEFAULT ""'),
        ('categories', 'TEXT DEFAULT ""'),
        ('mask_id',    'TEXT DEFAULT "lia"'),
    ]:
        try:
            conn.execute(f'ALTER TABLE bibliotheque ADD COLUMN {col} {definition}')
            conn.commit()
            print(f'[DB] Colonne bibliotheque.{col} ajoutée.')
        except Exception:
            pass  # Colonne déjà présente

    # ── FTS5 — recherche thématique bibliothèque ──
    conn.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS bibliotheque_fts USING fts5(
            id    UNINDEXED,
            texte,
            tokenize = 'unicode61 remove_diacritics 1'
        )
    ''')

    # ── Triggers — synchronisation bibliotheque ↔ bibliotheque_fts ──
    conn.execute('''
        CREATE TRIGGER IF NOT EXISTS bibliotheque_fts_insert
        AFTER INSERT ON bibliotheque BEGIN
            INSERT INTO bibliotheque_fts(id, texte)
            VALUES (NEW.id,
                COALESCE(NEW.titre, '') || ' ' ||
                COALESCE(NEW.tags, '') || ' ' ||
                COALESCE(NEW.sujet_principal, '') || ' ' ||
                COALESCE(NEW.os_json, '') || ' ' ||
                COALESCE(NEW.os_riche, ''));
        END
    ''')
    conn.execute('''
        CREATE TRIGGER IF NOT EXISTS bibliotheque_fts_update
        AFTER UPDATE ON bibliotheque BEGIN
            DELETE FROM bibliotheque_fts WHERE id = OLD.id;
            INSERT INTO bibliotheque_fts(id, texte)
            VALUES (NEW.id,
                COALESCE(NEW.titre, '') || ' ' ||
                COALESCE(NEW.tags, '') || ' ' ||
                COALESCE(NEW.sujet_principal, '') || ' ' ||
                COALESCE(NEW.os_json, '') || ' ' ||
                COALESCE(NEW.os_riche, ''));
        END
    ''')
    conn.execute('''
        CREATE TRIGGER IF NOT EXISTS bibliotheque_fts_delete
        AFTER DELETE ON bibliotheque BEGIN
            DELETE FROM bibliotheque_fts WHERE id = OLD.id;
        END
    ''')
    conn.commit()


def save_bibliotheque_entry(titre: str, sujet_principal: str, tags: str,
                             resume_texte: str, thread_id_source: str,
                             date_conversation: str = '',
                             os_json: str = '',
                             os_riche: str = '',
                             categories: str = '',
                             status: str = 'active',
                             mask_id: str = 'lia') -> int:
    """Sauvegarde une entrée dans la bibliothèque. Retourne l'id créé."""
    conn = get_conn()
    now  = datetime.now().isoformat()
    cur  = conn.execute(
        '''INSERT INTO bibliotheque
           (titre, sujet_principal, tags, resume_texte, os_json, os_riche, categories,
            status, thread_id_source, date_conversation, date_creation, mask_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (titre, sujet_principal, tags, resume_texte, os_json, os_riche, categories,
         status, thread_id_source, date_conversation, now, mask_id)
    )
    conn.commit()
    entry_id = cur.lastrowid
    conn.close()
    return entry_id


# ══════════════════════════════════════════
# INTÉRÊTS — antichambre topics
# ══════════════════════════════════════════

def upsert_interet(topic: str, contexte: str = '') -> dict:
    """Crée ou incrémente un intérêt.
    Cooldown 24h : une même session ne compte que pour 1 occurrence.
    Retourne le dict de l'entrée après mise à jour."""
    from datetime import timedelta
    conn = get_conn()
    now  = datetime.now()
    row  = conn.execute(
        'SELECT * FROM interets WHERE topic = ?', (topic,)
    ).fetchone()

    if row is None:
        # Première mention — création
        conn.execute(
            '''INSERT INTO interets (topic, contexte, occurrences, statut,
               premiere_mention, derniere_mention)
               VALUES (?, ?, 1, 'antichambre', ?, ?)''',
            (topic, contexte[:300], now.isoformat(), now.isoformat())
        )
        conn.commit()
    else:
        # Cooldown 24h — on n'incrémente pas si mention < 24h
        derniere = datetime.fromisoformat(row['derniere_mention'])
        if (now - derniere) >= timedelta(hours=24):
            new_occ    = row['occurrences'] + 1
            new_statut = 'confirme' if new_occ >= 3 else row['statut']
            conn.execute(
                '''UPDATE interets
                   SET occurrences = ?, statut = ?,
                       derniere_mention = ?, contexte = ?
                   WHERE topic = ?''',
                (new_occ, new_statut, now.isoformat(), contexte[:300], topic)
            )
            conn.commit()

    result = dict(conn.execute(
        'SELECT * FROM interets WHERE topic = ?', (topic,)
    ).fetchone())
    conn.close()
    return result


def get_interets_confirmes() -> list:
    """Retourne les intérêts confirmés (occurrences >= 3) pour injection contexte."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM interets WHERE statut = 'confirme' ORDER BY occurrences DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def purge_old_interets(jours: int = 30) -> int:
    """Supprime les intérêts en antichambre non réévoqués depuis `jours` jours.
    Les intérêts confirmés ne sont jamais purgés automatiquement.
    Retourne le nombre de lignes supprimées."""
    from datetime import timedelta
    conn    = get_conn()
    seuil   = (datetime.now() - timedelta(days=jours)).isoformat()
    deleted = conn.execute(
        """DELETE FROM interets
           WHERE statut = 'antichambre' AND derniere_mention < ?""",
        (seuil,)
    ).rowcount
    conn.commit()
    conn.close()
    return deleted


def get_bibliotheque_index() -> list:
    """Retourne l'index léger de toutes les fiches : id, titre, tags, categories, date_conversation."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT id, titre, tags, categories, date_conversation FROM bibliotheque ORDER BY date_creation DESC'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_bibliotheque_entries(limit: int = 100) -> list:
    """Retourne les entrées les plus récentes."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM bibliotheque ORDER BY date_creation DESC LIMIT ?', (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_bibliotheque(query: str) -> list:
    """Recherche dans titre, sujet_principal et tags."""
    conn  = get_conn()
    like  = f'%{query}%'
    rows  = conn.execute(
        '''SELECT * FROM bibliotheque
           WHERE titre LIKE ? OR sujet_principal LIKE ? OR tags LIKE ? OR resume_texte LIKE ?
           ORDER BY date_creation DESC LIMIT 50''',
        (like, like, like, like)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_bibliotheque_entry(entry_id: int) -> bool:
    """Supprime une entrée par id."""
    conn = get_conn()
    conn.execute('DELETE FROM bibliotheque WHERE id = ?', (entry_id,))
    conn.commit()
    conn.close()
    return True


def set_bibliotheque_status(entry_id: int, status: str):
    """Met à jour le statut d'une entrée (active / remplacee)."""
    conn = get_conn()
    conn.execute(
        'UPDATE bibliotheque SET status = ? WHERE id = ?', (status, entry_id)
    )
    conn.commit()
    conn.close()


def get_bibliotheque_active_entries(limit: int = 50) -> list:
    """Retourne uniquement les entrées actives (status = active)."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM bibliotheque WHERE status = 'active' ORDER BY date_creation DESC LIMIT ?",
        (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_bibliotheque_fts(query: str, limit: int = 10) -> list:
    """Recherche FTS5 dans os_json — retourne les ids des entrées actives correspondantes."""
    fts_q = _fts5_query(query)
    if not fts_q:
        return []
    try:
        conn = get_conn()
        rows = conn.execute(
            '''SELECT f.id FROM bibliotheque_fts f
               JOIN bibliotheque b ON b.id = f.id
               WHERE bibliotheque_fts MATCH ? AND b.status = 'active'
               ORDER BY f.rank LIMIT ?''',
            (fts_q, limit)
        ).fetchall()
        conn.close()
        return [r['id'] for r in rows]
    except Exception as e:
        print(f"[DB] FTS5 bibliothèque error : {e}")
        return []


def get_bibliotheque_by_ids(ids: list) -> list:
    """Retourne les entrées complètes pour une liste d'ids."""
    if not ids:
        return []
    conn = get_conn()
    placeholders = ','.join('?' * len(ids))
    rows = conn.execute(
        f'SELECT * FROM bibliotheque WHERE id IN ({placeholders})',
        ids
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════
# GALERIE IMAGES
# ══════════════════════════════════════════

def save_image(filename: str, prompt: str = '', thread_id: str = '') -> int:
    """Enregistre une image en DB. Retourne l'id inséré."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        'INSERT INTO images (filename, prompt, thread_id) VALUES (?, ?, ?)',
        (filename, prompt, thread_id)
    )
    conn.commit()
    img_id = c.lastrowid
    conn.close()
    return img_id

def get_images() -> list:
    """Retourne toutes les images, ordre antéchronologique."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT id, filename, prompt, thread_id, created_at FROM images ORDER BY created_at DESC')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def rename_image(img_id: int, new_filename: str) -> bool:
    """Renomme une image en DB. Retourne True si trouvée."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('UPDATE images SET filename = ? WHERE id = ?', (new_filename, img_id))
    conn.commit()
    updated = c.rowcount > 0
    conn.close()
    return updated

def delete_image(img_id: int) -> str:
    """Supprime l'entrée DB et le fichier disque. Retourne le filename ou '' si absent."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT filename FROM images WHERE id = ?', (img_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return ''
    filename = row['filename']
    c.execute('DELETE FROM images WHERE id = ?', (img_id,))
    conn.commit()
    conn.close()
    return filename

def init_db(user_id: str = None):
    os.makedirs(DATA_DIR, exist_ok=True)
    if user_id:
        set_user_context(user_id)
    conn = get_conn()
    c = conn.cursor()

    # ── Fils de conversation ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS threads (
            thread_id       TEXT PRIMARY KEY,
            name            TEXT NOT NULL,
            mode            TEXT DEFAULT 'chat',
            created_at      TEXT DEFAULT (datetime('now')),
            updated_at      TEXT DEFAULT (datetime('now')),
            tags            TEXT DEFAULT '',
            ariston_config  TEXT DEFAULT ''
        )
    ''')

    # Migration douce — ajoute la colonne si la table existait avant
    try:
        c.execute("ALTER TABLE threads ADD COLUMN tags TEXT DEFAULT ''")
        conn.commit()
        print("[DB] Colonne tags (threads) ajoutée.")
    except Exception:
        pass  # Colonne déjà présente — normal au redémarrage
    try:
        c.execute("ALTER TABLE threads ADD COLUMN agent_mode TEXT DEFAULT ''")
        conn.commit()
        print("[DB] Colonne agent_mode (threads) ajoutée.")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE threads ADD COLUMN ariston_config TEXT DEFAULT ''")
        conn.commit()
        print("[DB] Colonne ariston_config (threads) ajoutée.")
    except Exception:
        pass

    # ── Messages ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id              TEXT NOT NULL,
            role                   TEXT NOT NULL,
            content                TEXT NOT NULL,
            created_at             TEXT DEFAULT (datetime('now')),
            processed_for_memory   INTEGER DEFAULT 0,
            FOREIGN KEY (thread_id) REFERENCES threads(thread_id)
        )
    ''')

    # Migration douce — ajoute la colonne si la table existait avant
    try:
        c.execute('ALTER TABLE messages ADD COLUMN processed_for_memory INTEGER DEFAULT 0')
        conn.commit()
        print("[DB] Colonne processed_for_memory ajoutée.")
    except Exception:
        pass  # Colonne déjà présente — normal au redémarrage

    # Migration douce — embedding pour la recherche dans les conversations
    try:
        c.execute('ALTER TABLE messages ADD COLUMN embedding TEXT')
        conn.commit()
        print("[DB] Colonne embedding (messages) ajoutée.")
    except Exception:
        pass  # Colonne déjà présente — normal au redémarrage

    # Migration douce — suivi tokens/coût par message
    for _col_def in [
        ('tokens_in',  'INTEGER DEFAULT 0'),
        ('tokens_out', 'INTEGER DEFAULT 0'),
        ('cost_eur',   'REAL DEFAULT 0.0'),
    ]:
        try:
            c.execute(f'ALTER TABLE messages ADD COLUMN {_col_def[0]} {_col_def[1]}')
            conn.commit()
            print(f"[DB] Colonne {_col_def[0]} (messages) ajoutée.")
        except Exception:
            pass  # Colonne déjà présente

    # ── Résumé OS (Operating Summary) — table conservée pour rétrocompat, plus écrite ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            thread_id   TEXT PRIMARY KEY,
            os          TEXT,
            updated_at  TEXT DEFAULT (datetime('now'))
        )
    ''')

    # ── Carnet de bord ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS carnet (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id   TEXT NOT NULL,
            note_number INTEGER NOT NULL,
            content     TEXT NOT NULL,
            created_at  TEXT DEFAULT (datetime('now'))
        )
    ''')

    # ── Mémoire ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS memory (
            key          TEXT PRIMARY KEY,
            type         TEXT,
            sujet        TEXT,
            predicat     TEXT,
            objet        TEXT,
            valeur       TEXT,
            confiance    REAL DEFAULT 1.0,
            valence      REAL DEFAULT 0.0,
            sensibilite  TEXT DEFAULT 'neutre',
            cumulatif    INTEGER DEFAULT 0,
            categorie    TEXT DEFAULT 'quotidien',
            profondeur   INTEGER DEFAULT 3,
            type_temporal TEXT DEFAULT 'persistant',
            expiration   TEXT,
            timestamp    TEXT DEFAULT (datetime('now')),
            repetitions  INTEGER DEFAULT 0,
            poids        REAL DEFAULT 1.0,
            embedding    TEXT
        )
    ''')

    # ── Paramètres globaux ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key    TEXT PRIMARY KEY,
            value  TEXT
        )
    ''')

    # ── Bibliothèque ──
    init_bibliotheque(conn)

    # ── Intérêts (antichambre topics) ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS interets (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            topic            TEXT NOT NULL UNIQUE,
            contexte         TEXT DEFAULT '',
            occurrences      INTEGER DEFAULT 1,
            statut           TEXT DEFAULT 'antichambre',
            premiere_mention TEXT DEFAULT (datetime('now')),
            derniere_mention TEXT DEFAULT (datetime('now'))
        )
    ''')

    # ── Rappels / Agenda ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS rappels (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            description   TEXT    NOT NULL,
            date_echeance TEXT,
            type          TEXT    NOT NULL DEFAULT 'normal',
            statut        TEXT    NOT NULL DEFAULT 'actif',
            rappels_emis  TEXT    NOT NULL DEFAULT '[]',
            date_creation TEXT    DEFAULT (datetime('now'))
        )
    ''')

    # ── Galerie images ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS images (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            filename    TEXT    NOT NULL,
            prompt      TEXT    DEFAULT '',
            thread_id   TEXT    DEFAULT '',
            created_at  TEXT    DEFAULT (datetime('now'))
        )
    ''')
    # Migration douce — crée la table si elle n'existait pas
    try:
        c.execute("SELECT id FROM images LIMIT 1")
    except Exception:
        pass

    # ── Clés API externes (services tiers : Sirene, Légifrance…) ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS external_api_keys (
            service_id  TEXT PRIMARY KEY,
            key_enc     TEXT NOT NULL,
            label       TEXT DEFAULT '',
            updated_at  TEXT DEFAULT (datetime('now'))
        )
    ''')

    # ── Profils de voix personnalisées (Voxtral TTS) ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS voice_profiles (
            id                TEXT PRIMARY KEY,
            name              TEXT NOT NULL,
            mistral_voice_id  TEXT NOT NULL,
            sample_path       TEXT DEFAULT '',
            language          TEXT DEFAULT 'fr',
            gender            TEXT DEFAULT '',
            created_at        TEXT DEFAULT (datetime('now')),
            is_default        INTEGER DEFAULT 0
        )
    ''')

    # ── Index FTS5 — recherche mémoire rapide ──
    c.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
            key    UNINDEXED,
            texte,
            tokenize = 'unicode61 remove_diacritics 1'
        )
    ''')

    # ── Triggers — synchronisation memory ↔ memory_fts ──
    c.execute('''
        CREATE TRIGGER IF NOT EXISTS memory_fts_insert
        AFTER INSERT ON memory BEGIN
            INSERT INTO memory_fts(key, texte)
            VALUES (
                NEW.key,
                COALESCE(NEW.sujet,'') || ' ' || COALESCE(NEW.predicat,'') || ' ' ||
                COALESCE(NEW.objet,'') || ' ' || COALESCE(NEW.valeur,'')
            );
        END
    ''')

    c.execute('''
        CREATE TRIGGER IF NOT EXISTS memory_fts_update
        AFTER UPDATE ON memory BEGIN
            DELETE FROM memory_fts WHERE key = OLD.key;
            INSERT INTO memory_fts(key, texte)
            VALUES (
                NEW.key,
                COALESCE(NEW.sujet,'') || ' ' || COALESCE(NEW.predicat,'') || ' ' ||
                COALESCE(NEW.objet,'') || ' ' || COALESCE(NEW.valeur,'')
            );
        END
    ''')

    c.execute('''
        CREATE TRIGGER IF NOT EXISTS memory_fts_delete
        AFTER DELETE ON memory BEGIN
            DELETE FROM memory_fts WHERE key = OLD.key;
        END
    ''')

    conn.commit()

    # Migration — colonnes ajoutées en v3
    for col, definition in [
        ('memoire_type',    "TEXT NOT NULL DEFAULT 'identite'"),
        ('last_reinforced', "TEXT"),
        ('contexte',        "TEXT DEFAULT ''"),
    ]:
        try:
            conn.execute(f'ALTER TABLE memory ADD COLUMN {col} {definition}')
            conn.commit()
            print(f"[DB] Colonne '{col}' ajoutée.")
        except Exception:
            pass  # Colonne déjà présente

    # Migration — colonnes mémoire v2
    try:
        conn.execute("ALTER TABLE memory ADD COLUMN registre TEXT DEFAULT 'neutre'")
        conn.commit()
        print("[DB] Colonne 'registre' ajoutée (mémoire v2).")
    except Exception:
        pass  # Colonne déjà présente
    
    # Peupler FTS5 depuis les souvenirs existants (migration silencieuse)
    try:
        conn.execute('''
            INSERT OR IGNORE INTO memory_fts(key, texte)
            SELECT
                key,
                COALESCE(sujet,'') || ' ' || COALESCE(predicat,'') || ' ' ||
                COALESCE(objet,'') || ' ' || COALESCE(valeur,'')
            FROM memory
        ''')
        conn.commit()
    except Exception as e:
        print(f"[DB] Migration FTS5 : {e}")

    # Migration — colonnes bibliothèque ajoutées v3
    for col, definition in [
        ('os_json',  "TEXT DEFAULT ''"),
        ('status',   "TEXT DEFAULT 'active'"),
        ('mask_id',  "TEXT DEFAULT 'lia'"),
    ]:
        try:
            conn.execute(f'ALTER TABLE bibliotheque ADD COLUMN {col} {definition}')
            conn.commit()
            print(f"[DB] Bibliothèque : colonne '{col}' ajoutée.")
        except Exception:
            pass  # Colonne déjà présente

    # Migration — verrouillage masque par fil
    for col, definition in [
        ('mask_id',          "TEXT DEFAULT ''"),
        ('personality_mode', "TEXT DEFAULT ''"),
    ]:
        try:
            conn.execute(f'ALTER TABLE threads ADD COLUMN {col} {definition}')
            conn.commit()
            print(f"[DB] Threads : colonne '{col}' ajoutée.")
        except Exception:
            pass  # Colonne déjà présente

    # Réindexer le FTS5 bibliothèque (titre + tags + sujet + os_json)
    try:
        conn.execute('DELETE FROM bibliotheque_fts')
        conn.execute('''
            INSERT INTO bibliotheque_fts(id, texte)
            SELECT id,
                COALESCE(titre, '') || ' ' ||
                COALESCE(tags, '') || ' ' ||
                COALESCE(sujet_principal, '') || ' ' ||
                COALESCE(os_json, '')
            FROM bibliotheque
        ''')
        conn.commit()
    except Exception as e:
        print(f"[DB] Migration FTS5 bibliothèque : {e}")

    # ── Anecdotes — moments partagés, complicité conversationnelle ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS anecdotes (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            titre             TEXT    NOT NULL,
            contenu           TEXT    DEFAULT '',
            contexte          TEXT    DEFAULT '',
            tags              TEXT    DEFAULT '',
            timestamp         TEXT    DEFAULT (datetime('now')),
            evocations        INTEGER DEFAULT 0,
            derniere_evocation TEXT   DEFAULT NULL
        )
    ''')

    # ── FTS5 — recherche anecdotes ──
    c.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS anecdotes_fts USING fts5(
            id    UNINDEXED,
            texte,
            tokenize = 'unicode61 remove_diacritics 1'
        )
    ''')

    # ── Triggers — synchronisation anecdotes ↔ anecdotes_fts ──
    c.execute('''
        CREATE TRIGGER IF NOT EXISTS anecdotes_fts_insert
        AFTER INSERT ON anecdotes BEGIN
            INSERT INTO anecdotes_fts(id, texte)
            VALUES (NEW.id,
                COALESCE(NEW.titre, '') || ' ' ||
                COALESCE(NEW.contenu, '') || ' ' ||
                COALESCE(NEW.tags, '') || ' ' ||
                COALESCE(NEW.contexte, ''));
        END
    ''')
    c.execute('''
        CREATE TRIGGER IF NOT EXISTS anecdotes_fts_update
        AFTER UPDATE ON anecdotes BEGIN
            DELETE FROM anecdotes_fts WHERE id = OLD.id;
            INSERT INTO anecdotes_fts(id, texte)
            VALUES (NEW.id,
                COALESCE(NEW.titre, '') || ' ' ||
                COALESCE(NEW.contenu, '') || ' ' ||
                COALESCE(NEW.tags, '') || ' ' ||
                COALESCE(NEW.contexte, ''));
        END
    ''')
    c.execute('''
        CREATE TRIGGER IF NOT EXISTS anecdotes_fts_delete
        AFTER DELETE ON anecdotes BEGIN
            DELETE FROM anecdotes_fts WHERE id = OLD.id;
        END
    ''')

    # ── Suivi des coûts — tirelires par provider ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS cost_wallets (
            provider        TEXT PRIMARY KEY,
            display_name    TEXT NOT NULL,
            wallet_type     TEXT NOT NULL DEFAULT 'tirelire',
            solde_depart    REAL DEFAULT 0.0,
            solde_restant   REAL DEFAULT 0.0,
            rate_in         REAL DEFAULT 0.0,
            rate_out        REAL DEFAULT 0.0,
            tokens_in_total INTEGER DEFAULT 0,
            tokens_out_total INTEGER DEFAULT 0,
            requests_total  INTEGER DEFAULT 0,
            reset_policy    TEXT DEFAULT 'manual',
            last_reset      TEXT DEFAULT (datetime('now')),
            updated_at      TEXT DEFAULT (datetime('now'))
        )
    ''')

    # ── Suivi des coûts — log par appel ──
    c.execute('''
        CREATE TABLE IF NOT EXISTS cost_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT DEFAULT (datetime('now')),
            provider    TEXT NOT NULL,
            model       TEXT DEFAULT '',
            tokens_in   INTEGER DEFAULT 0,
            tokens_out  INTEGER DEFAULT 0,
            cost_usd    REAL DEFAULT 0.0,
            pipeline    TEXT DEFAULT 'chat'
        )
    ''')

    conn.commit()

    # ── Initialisation des wallets par défaut (si absents) ──
    default_wallets = [
        # (provider, display_name, wallet_type, rate_in, rate_out, reset_policy)
        ('anthropic',  'Anthropic',    'tirelire',          3.00,  15.00, 'manual'),
        ('deepseek',   'DeepSeek',     'tirelire',          0.27,   1.10, 'manual'),
        ('gemini',     'Gemini',       'tirelire',          1.50,   9.00, 'manual'),
        ('openai',     'OpenAI',       'tirelire',          2.50,  10.00, 'manual'),
        ('openrouter', 'OpenRouter',   'tirelire',          0.50,   1.50, 'manual'),
        ('mistral',    'Mistral',      'compteur_tokens',   0.10,   0.30, 'monthly'),
        ('groq',       'Groq',         'tirelire',          0.59,   0.79, 'manual'),
        ('cerebras',   'Cerebras',     'tirelire',          0.85,   1.20, 'manual'),
        ('venice',     'Venice',       'tirelire',          0.20,   0.90, 'manual'),
        ('ollama',     'Ollama',       'compteur_tokens',   0.0,    0.0,  'never'),
        ('brave',      'Brave Search', 'compteur_requetes', 0.0,    0.0,  'monthly'),
        ('tavily',     'Tavily',       'compteur_requetes', 0.0,    0.0,  'monthly'),
    ]
    for (prov, name, wtype, r_in, r_out, policy) in default_wallets:
        conn.execute('''
            INSERT OR IGNORE INTO cost_wallets
            (provider, display_name, wallet_type, rate_in, rate_out, reset_policy)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (prov, name, wtype, r_in, r_out, policy))
    conn.commit()

    db_path = get_db_path()
    db_name = os.path.basename(db_path) if db_path else "nimm.db"
    conn.close()
    print(f"[DB] {db_name} initialisée.")


# ══════════════════════════════════════════
# ANECDOTES
# ══════════════════════════════════════════

def save_anecdote(titre: str, contenu: str, contexte: str, tags: str) -> int:
    """Sauvegarde une anecdote. Retourne l'id créé."""
    conn = get_conn()
    now  = datetime.now().isoformat()
    cur  = conn.execute(
        '''INSERT INTO anecdotes (titre, contenu, contexte, tags, timestamp)
           VALUES (?, ?, ?, ?, ?)''',
        (titre, contenu, contexte, tags, now)
    )
    conn.commit()
    entry_id = cur.lastrowid
    conn.close()
    return entry_id


def get_all_anecdotes() -> list:
    """Retourne toutes les anecdotes, triées par date décroissante."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT id, titre, contenu, contexte, tags, timestamp FROM anecdotes ORDER BY timestamp DESC'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def delete_anecdote(anecdote_id: int):
    """Supprime une anecdote par son id."""
    conn = get_conn()
    conn.execute('DELETE FROM anecdotes WHERE id = ?', (anecdote_id,))
    conn.commit()
    conn.close()

def delete_carnet_note(thread_id: str, note_number: int):
    """Supprime une note du carnet de bord."""
    conn = get_conn()
    conn.execute('DELETE FROM carnet WHERE thread_id = ? AND note_number = ?', (thread_id, note_number))
    conn.commit()
    conn.close()

def search_anecdotes_db(query: str, limit: int = 5) -> list:
    """Recherche FTS5 dans les anecdotes. Retourne les entrées complètes."""
    fts_q = _fts5_query(query)
    if not fts_q:
        return []
    try:
        conn = get_conn()
        rows = conn.execute(
            '''SELECT a.* FROM anecdotes_fts f
               JOIN anecdotes a ON a.id = f.id
               WHERE anecdotes_fts MATCH ?
               ORDER BY f.rank LIMIT ?''',
            (fts_q, limit)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"[DB] FTS5 anecdotes error : {e}")
        return []


def increment_anecdote_evocation(anecdote_id: int):
    """Incrémente le compteur d'évocations et met à jour la date."""
    conn = get_conn()
    now  = datetime.now().isoformat()
    conn.execute(
        '''UPDATE anecdotes
           SET evocations = evocations + 1, derniere_evocation = ?
           WHERE id = ?''',
        (now, anecdote_id)
    )
    conn.commit()
    conn.close()


def _fts5_query(query: str) -> str:
    """Construit une requête FTS5 avec prefix matching sur chaque mot."""
    import re
    tokens = re.split(r'[\s\W]+', query.lower())
    tokens = [re.sub(r'["*()\:^]', '', t) for t in tokens if len(t) > 1]
    if not tokens:
        return ''
    return ' OR '.join(f'{t}*' for t in tokens)


def search_memory_fts(query: str, limit: int = 50) -> list:
    """Recherche FTS5 — retourne les clés des souvenirs correspondants."""
    fts_q = _fts5_query(query)
    if not fts_q:
        return []
    try:
        conn = get_conn()
        rows = conn.execute(
            'SELECT key FROM memory_fts WHERE memory_fts MATCH ? ORDER BY rank LIMIT ?',
            (fts_q, limit)
        ).fetchall()
        conn.close()
        return [r['key'] for r in rows]
    except Exception as e:
        print(f"[DB] FTS5 search error : {e}")
        return []


def get_memories_by_keys(keys: list) -> list:
    """Retourne les souvenirs complets pour une liste de clés."""
    if not keys:
        return []
    conn = get_conn()
    placeholders = ','.join('?' * len(keys))
    rows = conn.execute(
        f'SELECT * FROM memory WHERE key IN ({placeholders})',
        keys
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_permanent_memories() -> list:
    """Retourne tous les souvenirs permanents (toujours injectés)."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM memory WHERE type_temporal = 'permanent'"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_embeddings() -> list:
    """Retourne [(key, embedding)] pour les souvenirs vectorisés.
    Sert à la recherche par sens : permet de parcourir tous les vecteurs sans
    charger les enregistrements complets."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT key, embedding FROM memory WHERE embedding IS NOT NULL AND embedding != ''"
    ).fetchall()
    conn.close()
    return [(r['key'], r['embedding']) for r in rows]


# ══════════════════════════════════════════
# RÉFÉRENCES WEB — cache des recherches scrapées
# Zone SÉPARÉE de la mémoire personnelle (ne pollue pas le profil).
# Chaque entrée porte une expiration = périssabilité de l'information.
# ══════════════════════════════════════════

def _ensure_web_reference_table(conn):
    conn.execute(
        '''CREATE TABLE IF NOT EXISTS web_reference (
               id          INTEGER PRIMARY KEY AUTOINCREMENT,
               query       TEXT NOT NULL,
               query_norm  TEXT,
               content     TEXT NOT NULL,
               embedding   TEXT,
               captured_at TEXT NOT NULL,
               expiration  TEXT,
               source      TEXT
           )'''
    )
    # Migration : ajoute `source` aux bases créées avant l'introduction de la colonne.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(web_reference)").fetchall()]
    if 'source' not in cols:
        conn.execute("ALTER TABLE web_reference ADD COLUMN source TEXT")

def save_web_reference(query, query_norm, content, embedding, expiration, source=None):
    """Enregistre une référence web. `expiration` = ISO ou None (jamais).
    `source` distingue l'origine : 'recherche' (cache auto) ou une URL / 'texte' (ingéré)."""
    from datetime import datetime
    conn = get_conn()
    _ensure_web_reference_table(conn)
    cur = conn.execute(
        '''INSERT INTO web_reference (query, query_norm, content, embedding, captured_at, expiration, source)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (query, query_norm, content, embedding, datetime.now().isoformat(), expiration, source)
    )
    rid = cur.lastrowid
    conn.commit()
    conn.close()
    return rid

def get_active_web_references() -> list:
    """Références non expirées (expiration nulle ou future)."""
    from datetime import datetime
    conn = get_conn()
    _ensure_web_reference_table(conn)
    now = datetime.now().isoformat()
    rows = conn.execute(
        "SELECT * FROM web_reference WHERE expiration IS NULL OR expiration > ?", (now,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def list_documents_base() -> list:
    """Documents VOLONTAIREMENT ingérés dans la base de connaissances.

    On écarte les entrées de source « recherche » : ce sont des pages mises en
    cache automatiquement par la recherche web, pas des documents que
    l'utilisateur a choisi de verser. Les mélanger noierait sa vingtaine de
    documents dans des centaines de captures.
    """
    from datetime import datetime
    conn = get_conn()
    _ensure_web_reference_table(conn)
    now = datetime.now().isoformat()
    rows = conn.execute(
        """SELECT id, query, source, captured_at, LENGTH(content) AS nb_car
             FROM web_reference
            WHERE (expiration IS NULL OR expiration > ?)
              AND COALESCE(source, '') <> 'recherche'
         ORDER BY captured_at DESC""", (now,)).fetchall()
    conn.close()
    vus, sortie = set(), []
    for r in rows:
        d = dict(r)
        titre = (d.get('query') or '').strip()
        if not titre or titre.casefold() in vus:
            continue          # un même document réingéré ne doit apparaître qu'une fois
        vus.add(titre.casefold())
        sortie.append({'id': d['id'], 'titre': titre, 'source': d.get('source') or '',
                       'nb_car': d.get('nb_car') or 0,
                       'capture': (d.get('captured_at') or '')[:10]})
    return sortie

def get_document_base(ref_id) -> dict:
    """Contenu d'un document de la base, par son identifiant. {} si absent ou expiré."""
    from datetime import datetime
    try:
        ref_id = int(ref_id)
    except (TypeError, ValueError):
        return {}
    conn = get_conn()
    _ensure_web_reference_table(conn)
    row = conn.execute(
        "SELECT id, query, content, source FROM web_reference "
        "WHERE id = ? AND (expiration IS NULL OR expiration > ?)",
        (ref_id, datetime.now().isoformat())).fetchone()
    conn.close()
    if not row:
        return {}
    d = dict(row)
    return {'id': d['id'], 'titre': d.get('query') or 'Document',
            'texte': d.get('content') or '', 'source': d.get('source') or ''}

def purge_web_references() -> int:
    """Supprime les références expirées. Retourne le nombre supprimé."""
    from datetime import datetime
    conn = get_conn()
    _ensure_web_reference_table(conn)
    now = datetime.now().isoformat()
    cur = conn.execute(
        "DELETE FROM web_reference WHERE expiration IS NOT NULL AND expiration <= ?", (now,)
    )
    n = cur.rowcount
    conn.commit()
    conn.close()
    return n

def delete_web_reference(ref_id) -> bool:
    """Supprime une référence par son id (et ses passages). True si une ligne supprimée."""
    conn = get_conn()
    _ensure_web_reference_table(conn)
    cur = conn.execute("DELETE FROM web_reference WHERE id = ?", (ref_id,))
    n = cur.rowcount
    conn.commit()
    conn.close()
    try:
        delete_reference_chunks(ref_id)
    except Exception:
        pass
    return n > 0


# ══════════════════════════════════════════
# PASSAGES DE RÉFÉRENCE — découpage des documents ingérés pour la recherche
# (« interroge mes documents »). Séparé de la mémoire personnelle.
# ══════════════════════════════════════════

def _ensure_reference_chunk_table(conn):
    conn.execute(
        '''CREATE TABLE IF NOT EXISTS reference_chunk (
               id         INTEGER PRIMARY KEY AUTOINCREMENT,
               ref_id     INTEGER,
               titre      TEXT,
               source     TEXT,
               ordinal    INTEGER,
               content    TEXT NOT NULL,
               embedding  TEXT,
               created_at TEXT
           )'''
    )

def save_reference_chunks(ref_id, titre, source, chunks):
    """`chunks` = liste de tuples (ordinal, content, embedding_sérialisé|None)."""
    from datetime import datetime
    conn = get_conn()
    _ensure_reference_chunk_table(conn)
    now = datetime.now().isoformat()
    conn.executemany(
        '''INSERT INTO reference_chunk (ref_id, titre, source, ordinal, content, embedding, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        [(ref_id, titre, source, o, c, e, now) for (o, c, e) in chunks]
    )
    conn.commit()
    conn.close()

def get_all_reference_chunks() -> list:
    """Tous les passages (pour la recherche par sens). Liste de dicts."""
    conn = get_conn()
    _ensure_reference_chunk_table(conn)
    rows = conn.execute(
        "SELECT id, ref_id, titre, source, ordinal, content, embedding FROM reference_chunk"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def delete_reference_chunks(ref_id):
    """Supprime les passages d'un document."""
    conn = get_conn()
    _ensure_reference_chunk_table(conn)
    conn.execute("DELETE FROM reference_chunk WHERE ref_id = ?", (ref_id,))
    conn.commit()
    conn.close()


def get_memory_index_by_theme() -> dict:
    """
    Retourne un index thématique de la mémoire.
    - Tiers (famille, amis…) : noms propres groupés par thème → search_memory(prénom)
    - Utilisateur : liste de prédicats disponibles → search_memory(prédicat)
    Généré en direct depuis la DB — se met à jour automatiquement.
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT categorie, sujet, predicat FROM memory "
        "WHERE sujet IS NOT NULL AND sujet != '' AND predicat != 'prenom' "
        "AND objet IS NOT NULL AND objet != '' "
        "ORDER BY categorie, sujet"
    ).fetchall()
    conn.close()

    THEME_LABELS = {
        'famille':    'Famille',
        'sante':      'Santé',
        'profession': 'Travail',
        'loisirs':    'Loisirs',
        'projets':    'Projets',
        'croyances':  'Valeurs',
        'amities':    'Amis',
        'quotidien':  'Quotidien',
        'etudes':     'Études',
        # Domaines ajoutés avec l'ontologie du 02/12/2026 (trois axes séparés) :
        # ils existaient déjà comme prédicats mais tombaient tous dans « Quotidien ».
        'identite':   'Identité',
        'finances':   'Finances',
        'evenements': 'Événements',
    }

    # Prédicats structurels non affichés dans l'index
    _PREDS_SILENT = {
        'date_naissance', 'anciennete_debut', 'age',
        'taille_cm', 'poids_kg', 'groupe_sanguin',
    }

    def _is_name(s: str) -> bool:
        """Vrai si s ressemble à un nom propre — pas une date, pas un âge."""
        if not s or len(s) > 25:
            return False
        if any(c.isdigit() for c in s):
            return False
        if len(s.split()) > 3:
            return False
        return s[0].isupper()

    _uid = get_current_user().lower()

    themes     = {}   # noms propres tiers, groupés par thème
    user_preds = set()  # prédicats disponibles pour l'utilisateur

    for r in rows:
        cat   = (r['categorie'] or 'quotidien').lower()
        label = THEME_LABELS.get(cat, cat.capitalize())
        sujet = (r['sujet'] or '').strip()
        pred  = (r['predicat'] or '').strip()

        if sujet.lower() == _uid:
            # Entrées de l'utilisateur → prédicats disponibles
            if pred and pred not in _PREDS_SILENT:
                user_preds.add(pred)
        elif _is_name(sujet):
            # Tiers identifiés → noms propres par thème
            if label not in themes:
                themes[label] = set()
            themes[label].add(sujet)

    result = {k: sorted(v)[:8] for k, v in themes.items() if v}
    if user_preds:
        result['Profil'] = sorted(user_preds)[:15]

    return result


def get_memory_index() -> list:
    """Retourne les sujets distincts + prédicats disponibles (hors prenom) — pour l'index LLM."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT sujet, GROUP_CONCAT(DISTINCT predicat) as predicats "
        "FROM memory "
        "WHERE sujet IS NOT NULL AND sujet != '' AND predicat != 'prenom' "
        "GROUP BY sujet "
        "ORDER BY sujet"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════
# MÉMOIRE PRIVÉE D'UN MASQUE (fichier local, jamais versionné)
# ══════════════════════════════════════════

# Un masque de jeu peut garder « ses » souvenirs des échanges, ISOLÉS de la
# mémoire NIMM (table `memory`) et des autres masques : un fichier par masque,
# dans un dossier ignoré par git. Volontairement hors de la base — cette mémoire
# est liée à un masque précis et ne doit jamais se mêler aux souvenirs de la
# personne. Dossier : `data/souvenirs_masques/`.

SOUVENIRS_MASQUES_DIR  = os.path.join(DATA_DIR, 'souvenirs_masques')
SOUVENIRS_MASQUES_MAX  = 12     # fragments conservés par masque (les plus récents)
SOUVENIRS_QUESTION_MAX = 90     # caractères gardés du message de l'utilisateur
SOUVENIRS_REPONSE_MAX  = 110    # caractères gardés de la réponse du masque


def _chemin_souvenirs(mask_id: str) -> str:
    _nom = ''.join(c for c in (mask_id or '') if c.isalnum() or c in '-_')
    return os.path.join(SOUVENIRS_MASQUES_DIR, _nom + '.json')


def get_souvenirs_masque(mask_id: str, limit: int = None) -> list:
    """Fragments mémorisés par ce masque (le plus récent en dernier)."""
    if not mask_id:
        return []
    try:
        with open(_chemin_souvenirs(mask_id), 'r', encoding='utf-8') as f:
            _d = json.load(f)
        _s = _d.get('souvenirs') or []
    except (OSError, ValueError):
        return []
    return _s[-limit:] if limit else _s


def add_souvenir_masque(mask_id: str, question: str, reponse: str) -> None:
    """Ajoute un fragment (message de l'utilisateur + réponse du masque),
    tronqué, et ne conserve que les SOUVENIRS_MASQUES_MAX derniers.
    Écriture atomique : fichier temporaire puis remplacement."""
    if not mask_id:
        return
    _q = ' '.join((question or '').split())[:SOUVENIRS_QUESTION_MAX]
    _r = ' '.join((reponse or '').split())[:SOUVENIRS_REPONSE_MAX]
    if not _q and not _r:
        return
    import datetime as _dt
    _s = get_souvenirs_masque(mask_id)
    _s.append({'ts': _dt.datetime.now().strftime('%d/%m %Hh%M'),
               'laurent': _q, 'masque': _r})
    _s = _s[-SOUVENIRS_MASQUES_MAX:]
    try:
        os.makedirs(SOUVENIRS_MASQUES_DIR, exist_ok=True)
        _c = _chemin_souvenirs(mask_id)
        with open(_c + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'souvenirs': _s}, f, ensure_ascii=False, indent=2)
        os.replace(_c + '.tmp', _c)
    except OSError as _e:
        print('[DB] Souvenir de masque non ecrit : %s' % _e)


# ══════════════════════════════════════════
# THREADS
# ══════════════════════════════════════════

def create_thread(thread_id: str, name: str, mode: str = 'chat'):
    conn = get_conn()
    conn.execute(
        'INSERT INTO threads (thread_id, name, mode) VALUES (?, ?, ?)',
        (thread_id, name, mode)
    )
    conn.commit()
    conn.close()

def get_threads():
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM threads ORDER BY updated_at DESC'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_thread(thread_id: str):
    conn = get_conn()
    row = conn.execute(
        'SELECT * FROM threads WHERE thread_id = ?', (thread_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def set_thread_mask(thread_id: str, mask_id: str, personality_mode: str):
    """Verrouille le masque actif sur un fil (appelé au premier message)."""
    conn = get_conn()
    conn.execute(
        'UPDATE threads SET mask_id = ?, personality_mode = ? WHERE thread_id = ?',
        (mask_id, personality_mode, thread_id)
    )
    conn.commit()
    conn.close()

def get_ariston_config(thread_id: str) -> dict:
    """Retourne le tirage Ariston verrouillé sur ce fil (courant_1, courant_2,
    humeur, vocabulaire, posture, temperature), ou {} si aucun tirage encore fait."""
    conn = get_conn()
    row = conn.execute(
        'SELECT ariston_config FROM threads WHERE thread_id = ?', (thread_id,)
    ).fetchone()
    conn.close()
    raw = row['ariston_config'] if row else ''
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}

def set_ariston_config(thread_id: str, config: dict):
    """Verrouille le tirage Ariston sur un fil (appelé une seule fois, au premier
    message). N'écrase jamais un tirage déjà présent — le verrouillage est définitif
    pour la durée de vie du fil."""
    if get_ariston_config(thread_id):
        return False
    conn = get_conn()
    conn.execute(
        'UPDATE threads SET ariston_config = ? WHERE thread_id = ?',
        (json.dumps(config, ensure_ascii=False), thread_id)
    )
    conn.commit()
    conn.close()
    return True

def _note_proprietaire_vibe(thread_id: str) -> str:
    """Fichier qui retient à qui sont les anciens fichiers Vibe d'un fil."""
    dossier = re.sub(r'[^A-Za-z0-9_-]', '_', thread_id or '')[:64]
    return os.path.join(DATA_DIR, 'vibe_files', dossier + '.proprietaire')


def profil_des_anciens_fichiers(thread_id: str) -> str:
    """Profil propriétaire d'anciens fichiers Vibe, même après suppression du
    fil, ou '' s'il est inconnu."""
    uid = profil_du_fil(thread_id)
    if uid:
        return uid
    try:
        with open(_note_proprietaire_vibe(thread_id), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def delete_thread(thread_id: str):
    note = _note_proprietaire_vibe(thread_id)
    uid = profil_du_fil(thread_id)
    if uid and os.path.isdir(note[:-len('.proprietaire')]):
        with open(note, 'w', encoding='utf-8') as f:
            f.write(uid)
    conn = get_conn()
    conn.execute('DELETE FROM messages WHERE thread_id = ?', (thread_id,))
    conn.execute('DELETE FROM conversations WHERE thread_id = ?', (thread_id,))
    conn.execute('DELETE FROM carnet WHERE thread_id = ?', (thread_id,))
    conn.execute('DELETE FROM threads WHERE thread_id = ?', (thread_id,))
    conn.execute("DELETE FROM settings WHERE key = ?", (f'os_last_count_{thread_id}',))
    conn.execute("DELETE FROM settings WHERE key = ?", (f'dominant_{thread_id}',))
    conn.commit()
    conn.close()

def update_thread_name(thread_id: str, name: str):
    conn = get_conn()
    conn.execute(
        'UPDATE threads SET name = ?, updated_at = ? WHERE thread_id = ?',
        (name, datetime.now().isoformat(), thread_id)
    )
    conn.commit()
    conn.close()

def update_thread_tags(thread_id: str, tags: str):
    """Enregistre les étiquettes d'un fil (chaîne libre, ex: 'projet, urgent')."""
    conn = get_conn()
    conn.execute(
        'UPDATE threads SET tags = ? WHERE thread_id = ?',
        (tags or '', thread_id)
    )
    conn.commit()
    conn.close()

def get_thread_agent_mode(thread_id: str) -> str:
    """Retourne le mode agent du fil (vide ou 'coanimm')."""
    conn = get_conn()
    row = conn.execute('SELECT agent_mode FROM threads WHERE thread_id = ?', (thread_id,)).fetchone()
    conn.close()
    mode = (row[0] or '') if row else ''
    # Les fils restés sur l'ancien mode Vibe reviennent en mode standard.
    return '' if mode == 'vibe' else mode

def set_thread_agent_mode(thread_id: str, mode: str) -> None:
    """Définit le mode agent du fil."""
    conn = get_conn()
    conn.execute('UPDATE threads SET agent_mode = ? WHERE thread_id = ?', (mode or '', thread_id))
    conn.commit()
    conn.close()

def touch_thread(thread_id: str):
    conn = get_conn()
    conn.execute(
        'UPDATE threads SET updated_at = ? WHERE thread_id = ?',
        (datetime.now().isoformat(), thread_id)
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════
# MESSAGES
# ══════════════════════════════════════════

def add_message(thread_id: str, role: str, content: str):
    conn = get_conn()
    conn.execute(
        'INSERT INTO messages (thread_id, role, content) VALUES (?, ?, ?)',
        (thread_id, role, content)
    )
    conn.commit()
    conn.close()
    touch_thread(thread_id)

def update_last_message_usage(thread_id: str, tokens_in: int, tokens_out: int, cost_eur: float):
    """Met à jour tokens_in/out et cost_eur du dernier message assistant d'un fil."""
    conn = get_conn()
    conn.execute(
        '''UPDATE messages SET tokens_in = ?, tokens_out = ?, cost_eur = ?
           WHERE id = (
               SELECT id FROM messages
               WHERE thread_id = ? AND role = 'assistant'
               ORDER BY id DESC LIMIT 1
           )''',
        (tokens_in, tokens_out, cost_eur, thread_id)
    )
    conn.commit()
    conn.close()

def update_last_assistant_image(thread_id: str, filename: str):
    """Complète le dernier message assistant d'un fil avec la référence du
    fichier image généré (persistance images — associe la bulle du fil à la
    galerie). N'agit que si un thread_id valide est fourni."""
    if not thread_id or not filename:
        return
    conn = get_conn()
    conn.execute(
        '''UPDATE messages SET content = content || ?
           WHERE id = (
               SELECT id FROM messages
               WHERE thread_id = ? AND role = 'assistant'
               ORDER BY id DESC LIMIT 1
           )''',
        (f'\nFichier : {filename}', thread_id)
    )
    conn.commit()
    conn.close()

def get_messages(thread_id: str, limit: int = 200):
    """Les `limit` messages les PLUS RÉCENTS du fil, rendus dans l'ordre."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT role, content, created_at, tokens_in, tokens_out, cost_eur FROM '
        '(SELECT * FROM messages WHERE thread_id = ? ORDER BY id DESC LIMIT ?) '
        'ORDER BY id ASC',
        (thread_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_messages_up_to(thread_id: str, up_to: int) -> list:
    """Retourne les messages d'un fil, du premier jusqu'à la position up_to incluse (0-indexé)."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT role, content FROM messages '
        'WHERE thread_id = ? ORDER BY id ASC LIMIT ?',
        (thread_id, up_to + 1)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def count_messages(thread_id: str) -> int:
    conn = get_conn()
    n = conn.execute(
        'SELECT COUNT(*) FROM messages WHERE thread_id = ?', (thread_id,)
    ).fetchone()[0]
    conn.close()
    return n


# ══════════════════════════════════════════
# RECHERCHE DANS LES CONVERSATIONS (embeddings)
# ══════════════════════════════════════════

def save_message_embedding(message_id: int, embedding: str) -> None:
    """Enregistre l'embedding (sérialisé) d'un message existant."""
    conn = get_conn()
    conn.execute('UPDATE messages SET embedding = ? WHERE id = ?', (embedding, message_id))
    conn.commit()
    conn.close()

def get_messages_missing_embedding(limit: int = 50) -> list:
    """Messages sans embedding (texte non vide), pour rattrapage progressif."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, content FROM messages "
        "WHERE (embedding IS NULL OR embedding = '') AND content IS NOT NULL AND content != '' "
        "ORDER BY id DESC LIMIT ?",
        (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_all_message_embeddings() -> list:
    """Tous les messages disposant d'un embedding, avec le nom de leur fil."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT m.id, m.thread_id, m.role, m.content, m.created_at, m.embedding, t.name AS thread_name "
        "FROM messages m JOIN threads t ON t.thread_id = m.thread_id "
        "WHERE m.embedding IS NOT NULL AND m.embedding != ''"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def count_memories() -> int:
    """Retourne le nombre total de souvenirs — pour le radar uniquement."""
    conn = get_conn()
    n = conn.execute('SELECT COUNT(*) FROM memory').fetchone()[0]
    conn.close()
    return n


def search_messages_text(query: str, limit: int = 20) -> list:
    """Recherche textuelle brute dans tous les messages (LIKE insensible à la casse).
    Retourne les messages correspondants, les plus récents en premier."""
    if not query or not query.strip():
        return []
    conn = get_conn()
    rows = conn.execute(
        "SELECT m.id, m.thread_id, m.role, m.content, m.created_at, t.name AS thread_name "
        "FROM messages m JOIN threads t ON t.thread_id = m.thread_id "
        "WHERE LOWER(m.content) LIKE LOWER(?) "
        "ORDER BY m.id DESC LIMIT ?",
        (f'%{query.strip()}%', limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_last_assistant(thread_id: str) -> bool:
    """Supprime uniquement le dernier message assistant (régénération sans modifier le message user)."""
    conn = get_conn()
    row = conn.execute(
        "SELECT id FROM messages WHERE thread_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1",
        (thread_id,)
    ).fetchone()
    deleted = False
    if row:
        conn.execute("DELETE FROM messages WHERE id = ?", (row['id'],))
        conn.commit()
        deleted = True
    conn.close()
    return deleted


def delete_last_pair(thread_id: str) -> dict:
    """Supprime la dernière paire user+assistant (modification d'un message utilisateur)."""
    conn = get_conn()
    deleted = {'assistant': False, 'user': False}
    row = conn.execute(
        "SELECT id FROM messages WHERE thread_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1",
        (thread_id,)
    ).fetchone()
    if row:
        conn.execute("DELETE FROM messages WHERE id = ?", (row['id'],))
        deleted['assistant'] = True
    row = conn.execute(
        "SELECT id FROM messages WHERE thread_id = ? AND role = 'user' ORDER BY id DESC LIMIT 1",
        (thread_id,)
    ).fetchone()
    if row:
        conn.execute("DELETE FROM messages WHERE id = ?", (row['id'],))
        deleted['user'] = True
    conn.commit()
    conn.close()
    return deleted


def append_to_last_assistant(thread_id: str, extra: str) -> bool:
    """Ajoute du texte à la suite du dernier message assistant (continuation après max_tokens)."""
    conn = get_conn()
    row = conn.execute(
        "SELECT id, content FROM messages WHERE thread_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1",
        (thread_id,)
    ).fetchone()
    if not row:
        conn.close()
        return False
    conn.execute(
        "UPDATE messages SET content = ? WHERE id = ?",
        (row['content'] + extra, row['id'])
    )
    conn.commit()
    conn.close()
    return True


# ══════════════════════════════════════════
# WORKER MÉMOIRE — fonctions de traçabilité
# ══════════════════════════════════════════

def get_threads_with_unprocessed() -> list:
    """Retourne les thread_id ayant au moins un message processed_for_memory = 0."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT DISTINCT thread_id FROM messages WHERE processed_for_memory = 0'
    ).fetchall()
    conn.close()
    return [r['thread_id'] for r in rows]

def get_unprocessed_message_ids(thread_id: str) -> list:
    """Retourne les id des messages non encore traités pour la mémoire dans un fil."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT id FROM messages WHERE thread_id = ? AND processed_for_memory = 0',
        (thread_id,)
    ).fetchall()
    conn.close()
    return [r['id'] for r in rows]

def get_memory_backlog(thread_id: str) -> list:
    """Messages pas encore analysés par la mémoire, dans l'ordre, avec pour
    chacun le message qui le précède dans le fil (contexte d'un « oui »)."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT id, role, content, processed_for_memory FROM messages '
        'WHERE thread_id = ? ORDER BY id ASC', (thread_id,)
    ).fetchall()
    conn.close()
    attente, precedent = [], None
    for r in rows:
        message = {'id': r['id'], 'role': r['role'], 'content': r['content'] or ''}
        if not r['processed_for_memory']:
            attente.append(dict(message, precedent=precedent))
        precedent = message
    return attente

def mark_messages_processed(ids: list) -> None:
    """Passe processed_for_memory = 1 pour les ids fournis."""
    if not ids:
        return
    conn = get_conn()
    placeholders = ','.join('?' * len(ids))
    conn.execute(
        f'UPDATE messages SET processed_for_memory = 1 WHERE id IN ({placeholders})',
        ids
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════
# SUIVI DES COÛTS
# ══════════════════════════════════════════

# Tarifs de référence ($/1M tokens) — modifiables via update_wallet_rate()
TARIFS_DEFAUT = {
    'anthropic':    {'in': 3.00,  'out': 15.00},
    'deepseek':     {'in': 0.27,  'out': 1.10},
    'gemini':       {'in': 1.50,  'out': 9.00},
    'gemini_image': {'in': 0.50,  'out': 60.00},  # gemini-3.1-flash-image — pas encore loggé (voir ARCHITECTURE.md)
    'openai':       {'in': 2.50,  'out': 10.00},
    'openrouter':   {'in': 0.50,  'out': 1.50},
    # Ordres de grandeur pour un modèle 70B ; ces deux fournisseurs facturent
    # selon la taille du modèle choisi — à ajuster dans l'onglet Coûts.
    'groq':         {'in': 0.59,  'out': 0.79},
    'cerebras':     {'in': 0.85,  'out': 1.20},
    # Venice AI (pay-as-you-go à crédits) — moyenne des modèles uncensored ;
    # va de 0,07/0,40 (GLM Heretic) à 0,50/2,00 (RP) selon le modèle choisi.
    'venice':       {'in': 0.20,  'out': 0.90},
    'mistral':      {'in': 0.10,  'out': 0.30},
    'ollama':       {'in': 0.0,   'out': 0.0},
    'brave':        {'in': 0.0,   'out': 0.0},
    'tavily':       {'in': 0.0,   'out': 0.0},
}

def log_cost(provider: str, model: str, tokens_in: int, tokens_out: int,
             pipeline: str = 'chat'):
    """Enregistre un appel LLM et déduit le coût du wallet du provider."""
    from datetime import datetime
    conn = get_conn()

    # Récupérer les tarifs du wallet (ou tarifs par défaut)
    row = conn.execute(
        'SELECT rate_in, rate_out, wallet_type FROM cost_wallets WHERE provider = ?',
        (provider,)
    ).fetchone()
    if row:
        rate_in, rate_out = row['rate_in'], row['rate_out']
        wallet_type = row['wallet_type']
    else:
        t = TARIFS_DEFAUT.get(provider, {'in': 0.0, 'out': 0.0})
        rate_in, rate_out = t['in'], t['out']
        wallet_type = 'tirelire'

    cost_usd = (tokens_in * rate_in + tokens_out * rate_out) / 1_000_000

    # Log de l'appel
    conn.execute('''
        INSERT INTO cost_log (timestamp, provider, model, tokens_in, tokens_out, cost_usd, pipeline)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (datetime.now().isoformat(), provider, model or '', tokens_in, tokens_out, cost_usd, pipeline))

    # Mise à jour du wallet
    conn.execute('''
        UPDATE cost_wallets SET
            tokens_in_total  = tokens_in_total  + ?,
            tokens_out_total = tokens_out_total + ?,
            requests_total   = requests_total   + 1,
            solde_restant    = CASE WHEN wallet_type = 'tirelire'
                               THEN MAX(0.0, solde_restant - ?)
                               ELSE solde_restant END,
            updated_at       = ?
        WHERE provider = ?
    ''', (tokens_in, tokens_out, cost_usd, datetime.now().isoformat(), provider))

    conn.commit()
    conn.close()


def get_cost_summary() -> list:
    """Retourne tous les wallets avec leur état actuel."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM cost_wallets ORDER BY provider'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def reset_wallet(provider: str):
    """Remet à zéro les compteurs d'un provider (reset manuel ou automatique)."""
    from datetime import datetime
    conn = get_conn()
    conn.execute('''
        UPDATE cost_wallets SET
            tokens_in_total  = 0,
            tokens_out_total = 0,
            requests_total   = 0,
            solde_restant    = solde_depart,
            last_reset       = ?,
            updated_at       = ?
        WHERE provider = ?
    ''', (datetime.now().isoformat(), datetime.now().isoformat(), provider))
    conn.commit()
    conn.close()


def update_wallet_rates(provider: str, rate_in: float, rate_out: float):
    """Met à jour les tarifs d'un provider."""
    from datetime import datetime
    conn = get_conn()
    conn.execute('''
        UPDATE cost_wallets SET rate_in = ?, rate_out = ?, updated_at = ?
        WHERE provider = ?
    ''', (rate_in, rate_out, datetime.now().isoformat(), provider))
    conn.commit()
    conn.close()


def update_wallet_solde(provider: str, solde_depart: float):
    """Définit le solde de départ (tirelire) d'un provider."""
    from datetime import datetime
    conn = get_conn()
    conn.execute('''
        UPDATE cost_wallets SET
            solde_depart  = ?,
            solde_restant = ?,
            updated_at    = ?
        WHERE provider = ?
    ''', (solde_depart, solde_depart, datetime.now().isoformat(), provider))
    conn.commit()
    conn.close()


def check_auto_resets():
    """Vérifie et applique les resets automatiques (monthly → Mistral, daily → Gemini).
    À appeler au démarrage du serveur."""
    from datetime import datetime, date
    now = datetime.now()
    conn = get_conn()
    rows = conn.execute(
        "SELECT provider, reset_policy, last_reset FROM cost_wallets"
    ).fetchall()
    conn.close()

    for row in rows:
        policy = row['reset_policy']
        last   = row['last_reset']
        try:
            last_dt = datetime.fromisoformat(last)
        except Exception:
            continue

        should_reset = False
        if policy == 'monthly':
            # Reset si on est dans un nouveau mois calendaire
            if (now.year, now.month) > (last_dt.year, last_dt.month):
                should_reset = True
        elif policy == 'daily':
            # Reset si on est un nouveau jour
            if now.date() > last_dt.date():
                should_reset = True

        if should_reset:
            reset_wallet(row['provider'])
            print(f"[COSTS] Reset automatique : {row['provider']} ({policy})")


def get_last_user_message_time():
    """Timestamp du dernier message utilisateur — toutes conversations confondues.
    Retourne un objet datetime ou None. Passe par database.py — pas d'accès SQLite direct."""
    from datetime import datetime
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT MAX(created_at) FROM messages WHERE role = 'user'"
        ).fetchone()
        conn.close()
        if row and row[0]:
            return datetime.fromisoformat(row[0])
    except Exception:
        conn.close()
    return None


# ══════════════════════════════════════════
# OS (Operating Summary) — conservé pour rétrocompat, plus utilisé
# ══════════════════════════════════════════

def get_os(thread_id: str) -> str | None:
    conn = get_conn()
    row = conn.execute(
        'SELECT os FROM conversations WHERE thread_id = ?', (thread_id,)
    ).fetchone()
    conn.close()
    return row['os'] if row else None

def set_os(thread_id: str, summary: str):
    conn = get_conn()
    conn.execute(
        '''INSERT INTO conversations (thread_id, os, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT(thread_id) DO UPDATE SET os = excluded.os,
           updated_at = excluded.updated_at''',
        (thread_id, summary, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════
# CARNET DE BORD
# ══════════════════════════════════════════

def add_carnet_note(thread_id: str, note_number: int, content: str, msg_debut: int = 0):
    """Ajoute une note au carnet du fil.
    msg_debut : numéro du premier message résumé par cette note.
    Utilisé pour l'injection glissante (ne montrer la note que quand ce message
    est sorti de la fenêtre active)."""
    conn = get_conn()
    # Migration douce : ajouter la colonne si absente (bases existantes)
    try:
        conn.execute('ALTER TABLE carnet ADD COLUMN msg_debut INTEGER DEFAULT 0')
        conn.commit()
    except Exception:
        pass  # Colonne déjà présente
    conn.execute(
        '''INSERT INTO carnet (thread_id, note_number, content, msg_debut)
           VALUES (?, ?, ?, ?)''',
        (thread_id, note_number, content, msg_debut)
    )
    conn.commit()
    conn.close()

def get_carnet_notes(thread_id: str) -> list:
    """Retourne toutes les notes du carnet, triées par note_number."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT note_number, content FROM carnet WHERE thread_id = ? ORDER BY note_number ASC',
        (thread_id,)
    ).fetchall()
    conn.close()
    return [{'note_number': r['note_number'], 'content': r['content']} for r in rows]

def count_carnet_notes(thread_id: str) -> int:
    """Retourne le nombre de notes existantes pour ce fil."""
    conn = get_conn()
    row = conn.execute(
        'SELECT COUNT(*) as n FROM carnet WHERE thread_id = ?', (thread_id,)
    ).fetchone()
    conn.close()
    return row['n'] if row else 0

def get_carnet_notes_actives(thread_id: str, n_messages: int, fenetre: int = 60) -> list:
    """Retourne uniquement les notes dont les messages résumés sont sortis de la fenêtre active.
    Une note est active si : msg_debut < n_messages - fenetre.
    Les notes sans msg_debut (valeur 0, bases existantes) sont toujours injectées."""
    conn = get_conn()
    seuil = max(0, n_messages - fenetre)
    rows = conn.execute(
        '''SELECT note_number, content, msg_debut FROM carnet
           WHERE thread_id = ?
             AND (msg_debut = 0 OR msg_debut < ?)
           ORDER BY note_number ASC''',
        (thread_id, seuil)
    ).fetchall()
    conn.close()
    return [{'note_number': r['note_number'], 'content': r['content']} for r in rows]


# ══════════════════════════════════════════
# SETTINGS
# ══════════════════════════════════════════

def get_setting(key: str, default=None):
    try:
        conn = get_conn()
        row = conn.execute(
            'SELECT value FROM settings WHERE key = ?', (key,)
        ).fetchone()
        conn.close()
        return row['value'] if row else default
    except RuntimeError:
        return default

def set_setting(key: str, value: str):
    conn = get_conn()
    conn.execute(
        '''INSERT INTO settings (key, value) VALUES (?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value''',
        (key, value)
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════
# CLÉS API — CHIFFREMENT AU REPOS (Fernet)
# ══════════════════════════════════════════
#
# Les clés API de l'utilisateur sont stockées CHIFFRÉES dans settings['api_keys'].
# get_api_keys()/set_api_keys() chiffrent/déchiffrent de façon transparente : tout le
# reste du code passe par elles et ne voit jamais ni la clé Fernet, ni le token.
# Migration douce : une valeur encore en clair (JSON hérité) est rechiffrée à la
# première lecture, sans perte. Modèle de menace local « accident, pas adversaire ».

_API_KEYS_KEYFILE = os.path.join(DATA_DIR, '.nimm_api_keyfile')


_VERROU_GLOBAL = threading.RLock()
_VERROU_CLE = threading.RLock()


def _api_keys_fernet():
    """Clé Fernet serveur (générée une fois), stockée dans data/.nimm_api_keyfile (0600).
    Même patron que _unlock_secret()."""
    from cryptography.fernet import Fernet
    with _VERROU_CLE:
        try:
            if os.path.exists(_API_KEYS_KEYFILE):
                with open(_API_KEYS_KEYFILE, 'rb') as f:
                    data = f.read().strip()
                if data:
                    return Fernet(data)
        except Exception:
            pass
        key = Fernet.generate_key()
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            _ecrire_atomique(_API_KEYS_KEYFILE, key, 0o600)
        except Exception:
            pass
        return Fernet(key)


def get_api_keys() -> dict:
    """Retourne les clés API utilisateur déchiffrées (dict).

    Migration douce : si la valeur stockée est encore du JSON en clair (installations
    antérieures au chiffrement), elle est lue puis rechiffrée en place — aucune clé
    n'est perdue."""
    raw = get_setting('api_keys', '')
    if not raw:
        return {}
    # 1. Tenter le déchiffrement Fernet (cas normal une fois migré).
    try:
        plain = _api_keys_fernet().decrypt(raw.encode('utf-8')).decode('utf-8')
        return json.loads(plain)
    except Exception:
        pass  # soit valeur en clair héritée, soit cryptography indisponible
    # 2. Valeur héritée en clair : la lire, puis la rechiffrer en place.
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
    except Exception:
        return {}
    try:
        set_api_keys(data)
    except Exception:
        pass
    return data


def set_api_keys(keys: dict) -> None:
    """Chiffre (Fernet) et stocke les clés API utilisateur dans settings['api_keys']."""
    payload = json.dumps(keys or {}, ensure_ascii=False)
    try:
        token = _api_keys_fernet().encrypt(payload.encode('utf-8')).decode('utf-8')
        set_setting('api_keys', token)
    except Exception:
        # cryptography indisponible : préserver le comportement legacy plutôt que
        # de perdre les clés (le déchiffrement relira ce JSON en clair).
        set_setting('api_keys', payload)


# Environnement accepté en dernier recours. Cette table vivait dans core/hub.py ;
# elle est ici depuis le 03/12/2026 pour qu'il n'y en ait qu'une.
API_KEYS_ENV = {
    'anthropic':    'ANTHROPIC_API_KEY',
    'deepseek':     'DEEPSEEK_API_KEY',
    'groq':         'GROQ_API_KEY',
    'cerebras':     'CEREBRAS_API_KEY',
    'venice':       'VENICE_API_KEY',
    'gemini':       'GEMINI_API_KEY',
    'openai':       'OPENAI_API_KEY',
    'openrouter':   'OPENROUTER_API_KEY',
    'mistral':      'MISTRAL_API_KEY',
    'stability_ai': 'STABILITY_AI_API_KEY',
    'brave':        'BRAVE_API_KEY',
    'tavily':       'TAVILY_API_KEY',
    'exa':          'EXA_API_KEY',
    'cohere':       'COHERE_API_KEY',
    'voyage':       'VOYAGE_API_KEY',
    'jina':         'JINA_API_KEY',
}

_API_KEYS_GLOBAL_FILE = os.path.join(DATA_DIR, 'nimm_global.json')


def _lire_global() -> dict:
    """Contenu de `data/nimm_global.json` (dict vide si absent ou illisible).

    Windows n'ouvre pas un fichier en cours de remplacement (`os.replace`) :
    une lecture pile à ce moment-là tombe sur PermissionError et rendait un
    dict vide. On réessaie, comme `_ecrire_atomique` le fait à l'écriture.
    """
    for essai in range(50):
        try:
            if os.path.exists(_API_KEYS_GLOBAL_FILE):
                with open(_API_KEYS_GLOBAL_FILE, 'r', encoding='utf-8') as f:
                    data = json.loads(f.read())
                if isinstance(data, dict):
                    return data
            return {}
        except PermissionError:  # Windows : fichier en cours de remplacement
            if essai == 49:
                print('[CLES] Lecture de nimm_global.json impossible : fichier occupe')
                return {}
            time.sleep(0.02)
        except Exception as e:
            print('[CLES] Lecture de nimm_global.json impossible : ' + str(e))
            return {}
    return {}


def _ecrire_atomique(chemin: str, contenu: bytes, mode: int = 0o666) -> None:
    """Remplace un fichier d'un seul coup : un lecteur voit l'ancien contenu ou
    le nouveau, jamais un fichier à moitié écrit."""
    temporaire = f'{chemin}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        fd = os.open(temporaire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, 'wb') as f:
            f.write(contenu)
        for essai in range(50):
            try:
                os.replace(temporaire, chemin)
                return
            except PermissionError:  # Windows : fichier en cours de lecture
                if essai == 49:
                    raise
                time.sleep(0.02)
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)


def _ecrire_global(data: dict) -> None:
    """Écrit `data/nimm_global.json` sans toucher aux autres sections."""
    _ecrire_atomique(_API_KEYS_GLOBAL_FILE,
                     json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))


_PREFIXE_CHIFFRE = 'enc:v1:'


def _chiffrer_valeur(valeur: str) -> str:
    """Chiffre une clé. Lève une erreur plutôt que de produire une valeur
    en clair ou un jeton que la clé sur disque ne saurait pas relire."""
    jeton = _api_keys_fernet().encrypt(valeur.encode('utf-8'))
    _api_keys_fernet().decrypt(jeton)  # relu avec la clé réellement enregistrée
    return _PREFIXE_CHIFFRE + jeton.decode('utf-8')


def _dechiffrer_valeur(valeur) -> str:
    if not isinstance(valeur, str) or not valeur.startswith(_PREFIXE_CHIFFRE):
        return valeur or ''
    try:
        jeton = valeur[len(_PREFIXE_CHIFFRE):].encode('utf-8')
        return _api_keys_fernet().decrypt(jeton).decode('utf-8')
    except Exception:
        print('[CLES] Une clé globale est illisible : ressaisis-la dans les réglages.')
        return ''


def enregistrer_cles_globales(nouvelles: dict) -> None:
    """Ajoute ou remplace des clés globales, toutes écrites chiffrées."""
    with _VERROU_GLOBAL:
        _enregistrer_cles_globales(nouvelles)


def _enregistrer_cles_globales(nouvelles: dict) -> None:
    data = {}
    if os.path.exists(_API_KEYS_GLOBAL_FILE):
        with open(_API_KEYS_GLOBAL_FILE, 'r', encoding='utf-8') as f:
            data = json.loads(f.read())  # illisible : on n'écrase rien
    cles = dict(data.get('api_keys') or {})
    cles.update({k: v for k, v in (nouvelles or {}).items() if v})
    for nom, valeur in cles.items():
        if isinstance(valeur, str) and valeur and not valeur.startswith(_PREFIXE_CHIFFRE):
            cles[nom] = _chiffrer_valeur(valeur)
    data['api_keys'] = cles
    _ecrire_global(data)


def _cles_globales() -> dict:
    """Clés partagées de `data/nimm_global.json` (section `api_keys`), en clair.
    Une clé encore écrite en clair dans le fichier est chiffrée au passage."""
    cles = _lire_global().get('api_keys') or {}
    if not isinstance(cles, dict):
        return {}
    if any(isinstance(v, str) and v and not v.startswith(_PREFIXE_CHIFFRE)
           for v in cles.values()):
        try:
            enregistrer_cles_globales({})
        except Exception as e:
            print('[CLES] Chiffrement des clés globales impossible : ' + str(e))
    return {k: _dechiffrer_valeur(v) for k, v in cles.items()}


def get_cles_globales_fournies() -> list:
    """Fournisseurs pour lesquels l'administrateur fournit déjà une clé.

    Sert à DEUX choses : dire à l'écran « fournie par les clés globales », et
    empêcher un profil non-administrateur de saisir une clé qui serait de toute
    façon ignorée.
    """
    return sorted([p for p, v in _cles_globales().items() if (v or '').strip()])


def get_politique_routing() -> dict:
    """Politique de routage décidée par l'administrateur (section `routing`).

    Mesuré le 03/12/2026 : le routage (chat, image, vision, memoire, titre,
    synthese, coanimm, web_search) vivait PAR PROFIL. Laurent paie les clés et
    veut décider une fois pour toutes quelle clé sert à quelle fonction, sans que
    Nadia, Maya, Maïssane et Innès puissent y toucher.
    """
    politique = _lire_global().get('routing') or {}
    return politique if isinstance(politique, dict) else {}


def _fusionner_routing(routing: dict) -> dict:
    """Enregistre la politique de routage (fusion, rien d'autre n'est écrasé).

    Une valeur None est ignorée ; une chaîne vide RETIRE la tâche de la
    politique (le profil reprend la main pour cette tâche-là).
    """
    data = _lire_global()
    actuelle = data.get('routing') if isinstance(data.get('routing'), dict) else {}
    for tache, valeur in (routing or {}).items():
        if valeur is None:
            continue
        if isinstance(valeur, str) and not valeur.strip():
            actuelle.pop(tache, None)
        else:
            actuelle[tache] = valeur
    data['routing'] = actuelle
    _ecrire_global(data)
    return actuelle


def set_politique_routing(routing: dict) -> dict:
    """Enregistre la politique de routage, sans croiser une autre écriture."""
    with _VERROU_GLOBAL:
        return _fusionner_routing(routing)


def source_api_key(provider: str) -> str:
    """D'où vient la clé réellement utilisée : profil, globale, environnement, ou rien.

    Sert à DIRE la vérité à l'écran. Mesure du 03/12/2026 : le profil `nadia`
    avait brave/deepseek/gemini et héritait de anthropic/mistral/openai par les
    clés globales — mais l'interface affichait « clé absente » et Laurent croyait
    devoir les saisir à la main.
    """
    profil = get_api_keys() or {}
    if (profil.get(provider) or '').strip():
        return 'profil'
    if (_cles_globales().get(provider) or '').strip():
        return 'globale'
    if (os.environ.get(API_KEYS_ENV.get(provider, ''), '') or '').strip():
        return 'environnement'
    return ''


def get_api_keys_effectives() -> dict:
    """Clés réellement utilisables : profil → globales → environnement.

    La cascade existait déjà pour le CHAT (core/hub.py, `_load_api_keys`), mais
    les autres fonctions lisaient `get_api_keys()` en direct et ignoraient donc
    les clés globales : voix Mistral, recherche Brave/Tavily, veille Exa, OCR
    cloud, vidéo, musique. Mesuré le 03/12/2026 — nadia héritait bien des clés
    pour discuter, et se voyait répondre « clé manquante » pour la voix.

    Ne remplace PAS `get_api_keys()` partout : l'ENREGISTREMENT des clés doit
    rester sur celles du profil, sinon un simple « Enregistrer » recopierait les
    clés globales dans chaque profil, où elles resteraient figées.
    """
    profil = get_api_keys() or {}
    globales = _cles_globales()
    effectives = {}
    for provider, env in API_KEYS_ENV.items():
        valeur = ((profil.get(provider) or '').strip()
                  or (globales.get(provider) or '').strip()
                  or (os.environ.get(env, '') or '').strip())
        if valeur:
            effectives[provider] = valeur
    return effectives



# ══════════════════════════════════════════
# PRÉRÉGLAGES (presets de configuration)
# ══════════════════════════════════════════

# Clés de `settings` qui composent un preset (provider/modèle, routage par
# tâche, masque, mode local, niveau de mémorisation, longueur des réponses…).
PRESET_KEYS = [
    'provider', 'chat_model', 'vision_provider', 'image_provider',
    'provider_routing', 'mask_id', 'local_mode', 'ollama_model',
    'memoire_mode', 'max_tokens', 'search_provider', 'presence',
]

def list_presets() -> dict:
    """Retourne {nom: {config: {...}, created_at: ...}} pour tous les presets."""
    raw = get_setting('presets', '{}')
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def save_preset(name: str) -> dict:
    """Enregistre (ou remplace) un preset à partir des réglages actuels.
    Retourne la config enregistrée."""
    presets = list_presets()
    config = {}
    for k in PRESET_KEYS:
        v = get_setting(k)
        if v is not None:
            config[k] = v
    presets[name] = {
        'config': config,
        'created_at': datetime.now().isoformat(timespec='seconds'),
    }
    set_setting('presets', json.dumps(presets, ensure_ascii=False))
    return config

def delete_preset(name: str) -> None:
    presets = list_presets()
    if name in presets:
        del presets[name]
        set_setting('presets', json.dumps(presets, ensure_ascii=False))

def apply_preset(name: str):
    """Réapplique un preset enregistré. Retourne sa config, ou None si absent."""
    presets = list_presets()
    entry = presets.get(name)
    if not entry:
        return None
    for k, v in entry.get('config', {}).items():
        set_setting(k, v)
    return entry.get('config', {})


# ══════════════════════════════════════════
# BIBLIOTHÈQUE DE PROMPTS (avec variables {{...}})
# ══════════════════════════════════════════

def list_prompts(type: str = None) -> dict:
    """Retourne {id: {label, text, type, created_at, meta?}} pour les éléments de la
    Promptothèque. Les entrées créées avant l'ajout du champ 'type' sont traitées comme
    'prompt'. Filtre optionnel par type."""
    raw = get_setting('prompt_library', '{}')
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
    except Exception:
        return {}
    for entry in data.values():
        entry.setdefault('type', 'prompt')
    if type:
        return {k: v for k, v in data.items() if v.get('type', 'prompt') == type}
    return data

def save_prompt(prompt_id: str, label: str, text: str, type: str = 'prompt', meta: dict = None) -> dict:
    """Enregistre (ou met à jour si prompt_id existe) un élément de la Promptothèque.
    Retourne {id, label, text, type, created_at, meta?}."""
    prompts = list_prompts()
    if prompt_id and prompt_id in prompts:
        entry = prompts[prompt_id]
        entry['label'] = label
        entry['text'] = text
        entry['type'] = type or entry.get('type', 'prompt')
        if meta is not None:
            entry['meta'] = meta
    else:
        prompt_id = prompt_id or uuid.uuid4().hex
        entry = {
            'label': label,
            'text': text,
            'type': type or 'prompt',
            'created_at': datetime.now().isoformat(timespec='seconds'),
        }
        if meta is not None:
            entry['meta'] = meta
        prompts[prompt_id] = entry
    set_setting('prompt_library', json.dumps(prompts, ensure_ascii=False))
    result = dict(entry)
    result['id'] = prompt_id
    return result

def delete_prompt(prompt_id: str) -> None:
    prompts = list_prompts()
    if prompt_id in prompts:
        del prompts[prompt_id]
        set_setting('prompt_library', json.dumps(prompts, ensure_ascii=False))


# ══════════════════════════════════════════
# COANIMM — DOSSIERS AUTORISÉS EN ÉCRITURE
# ══════════════════════════════════════════
#
# CoaNIMM confine par défaut ses écritures et suppressions à son workspace. Pour
# qu'un script (ou une opération Fichiers) puisse agir ailleurs — par exemple le
# dossier Téléchargements — l'utilisateur doit l'autoriser explicitement. La liste
# est stockée en chemins absolus dans les settings.

def list_coanimm_paths() -> list:
    """Retourne la liste des dossiers (chemins absolus) autorisés en écriture pour CoaNIMM."""
    raw = get_setting('coanimm_allowed_paths', '[]')
    try:
        data = json.loads(raw)
        return [str(p) for p in data] if isinstance(data, list) else []
    except Exception:
        return []

def add_coanimm_path(path: str) -> list:
    """Ajoute un dossier autorisé (normalisé en chemin absolu). Retourne la liste à jour."""
    p = os.path.abspath((path or '').strip())
    if not p or not (path or '').strip():
        return list_coanimm_paths()
    paths = list_coanimm_paths()
    if p not in paths:
        paths.append(p)
        set_setting('coanimm_allowed_paths', json.dumps(paths, ensure_ascii=False))
    return paths

def remove_coanimm_path(path: str) -> list:
    """Retire un dossier autorisé. Retourne la liste à jour."""
    p = os.path.abspath((path or '').strip())
    paths = [x for x in list_coanimm_paths() if x != p]
    set_setting('coanimm_allowed_paths', json.dumps(paths, ensure_ascii=False))
    return paths


# ══════════════════════════════════════════
# HISTORIQUE DES TÂCHES CoaNIMM (global, par profil)
# ══════════════════════════════════════════
#
# Journal des tâches CoaNIMM (consigne + résultat), indépendant du fil de
# conversation : CoaNIMM est un atelier d'automatisation, pas une notion par-fil.
# Stocké en JSON dans les settings, le plus récent d'abord, plafonné.

_COANIMM_HISTORY_MAX = 50

# ── Serveurs MCP distants (connecteur Anthropic) ──
# Le jeton d'autorisation est un SECRET : chiffré au repos avec la même clé Fernet
# que les clés API, et jamais renvoyé par l'API de lecture.
_MCP_SERVERS_MAX = 20

def list_mcp_servers(inclure_jeton: bool = False) -> list:
    """Serveurs MCP configurés. Par défaut le jeton est masqué (`a_jeton` booléen)."""
    raw = get_setting('mcp_servers', '[]')
    try:
        data = json.loads(raw)
        if not isinstance(data, list):
            return []
    except Exception:
        return []
    out = []
    for s in data:
        e = {k: v for k, v in s.items() if k != 'jeton_enc'}
        e['a_jeton'] = bool(s.get('jeton_enc'))
        if inclure_jeton and s.get('jeton_enc'):
            try:
                e['jeton'] = _api_keys_fernet().decrypt(s['jeton_enc'].encode()).decode()
            except Exception:
                e['jeton'] = ''
        out.append(e)
    return out

def _save_mcp_servers(servers: list) -> None:
    set_setting('mcp_servers', json.dumps(servers[:_MCP_SERVERS_MAX], ensure_ascii=False))

def _raw_mcp_servers() -> list:
    try:
        data = json.loads(get_setting('mcp_servers', '[]'))
        return data if isinstance(data, list) else []
    except Exception:
        return []

def add_mcp_server(name: str, url: str, jeton: str = '') -> list:
    """Ajoute un serveur MCP distant (jeton chiffré si fourni)."""
    servers = _raw_mcp_servers()
    entry = {
        'id': uuid.uuid4().hex,
        'name': (name or '').strip()[:100] or 'serveur MCP',
        'url': (url or '').strip()[:500],
        'actif': True,
        'cree_le': datetime.now().isoformat(timespec='seconds'),
    }
    if jeton:
        try:
            entry['jeton_enc'] = _api_keys_fernet().encrypt(jeton.encode('utf-8')).decode('utf-8')
        except Exception:
            entry['jeton_enc'] = ''
    servers.append(entry)
    _save_mcp_servers(servers)
    return list_mcp_servers()

def toggle_mcp_server(server_id: str) -> list:
    servers = _raw_mcp_servers()
    for s in servers:
        if s.get('id') == server_id:
            s['actif'] = not s.get('actif', True)
            break
    _save_mcp_servers(servers)
    return list_mcp_servers()

def remove_mcp_server(server_id: str) -> list:
    _save_mcp_servers([s for s in _raw_mcp_servers() if s.get('id') != server_id])
    return list_mcp_servers()

# ── Journal de fonctionnement ──
# Les décisions techniques de NIMM (document écarté, appel d'outil converti, cache
# désactivé…) partaient uniquement dans la console. Inutilisable pour qui pilote
# NIMM au lecteur d'écran : on les consigne ici pour les rendre consultables.
_DIAG_MAX = 80

def list_diagnostics() -> list:
    raw = get_setting('nimm_diagnostics', '[]')
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def add_diagnostic(categorie: str, message: str) -> None:
    """Consigne une décision technique. Silencieux : ne doit jamais gêner le chat."""
    try:
        journal = list_diagnostics()
        journal.insert(0, {
            'ts': datetime.now().isoformat(timespec='seconds'),
            'categorie': (categorie or 'info')[:40],
            'message': (message or '')[:300],
        })
        set_setting('nimm_diagnostics', json.dumps(journal[:_DIAG_MAX], ensure_ascii=False))
    except Exception:
        pass

def clear_diagnostics() -> None:
    set_setting('nimm_diagnostics', '[]')

_COANIMM_SCHEDULES_MAX = 50

_THREAD_DOC_MAX_CAR = 300000   # au-delà, on tronque : aucun modèle ne suit plus
_THREAD_DOC_MAX_FILS = 10      # on ne garde le texte que des 10 derniers fils

def get_thread_document(thread_id: str) -> dict:
    """Document attaché à un fil de conversation : {titre, texte, source, nb_car,
    tronque, attache_le}. Rend {} si le fil n'en a pas."""
    if not thread_id:
        return {}
    try:
        data = json.loads(get_setting('thread_documents', '{}'))
    except Exception:
        return {}
    return data.get(thread_id) or {} if isinstance(data, dict) else {}

def set_thread_document(thread_id: str, titre: str, texte: str, source: str = '') -> dict:
    """Attache un document à un fil. Le texte est conservé EN LOCAL uniquement,
    et détaché sur demande efface réellement le contenu — Fernando doit pouvoir
    confier un document confidentiel puis le retirer sans laisser de trace."""
    if not thread_id:
        return {}
    try:
        data = json.loads(get_setting('thread_documents', '{}'))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    texte = texte or ''
    tronque = len(texte) > _THREAD_DOC_MAX_CAR
    fiche = {'titre': (titre or 'Document')[:200], 'texte': texte[:_THREAD_DOC_MAX_CAR],
             'source': (source or '')[:400], 'nb_car': len(texte), 'tronque': tronque,
             'attache_le': datetime.now().isoformat(timespec='seconds')}
    # L'ordre d'INSERTION fait foi, pas l'horodatage : celui-ci est à la seconde,
    # donc plusieurs attaches rapprochées portent la même date et un tri stable
    # conserverait alors les PLUS ANCIENNES. On réinsère en dernier, puis on
    # coupe par la tête.
    data.pop(thread_id, None)
    data[thread_id] = fiche
    for vieux in list(data.keys())[:-_THREAD_DOC_MAX_FILS]:
        data.pop(vieux, None)
    set_setting('thread_documents', json.dumps(data, ensure_ascii=False))
    return fiche

def clear_thread_document(thread_id: str) -> bool:
    """Détache et EFFACE le texte. Rend True si un document était bien attaché."""
    try:
        data = json.loads(get_setting('thread_documents', '{}'))
    except Exception:
        return False
    if not isinstance(data, dict) or thread_id not in data:
        return False
    data.pop(thread_id, None)
    set_setting('thread_documents', json.dumps(data, ensure_ascii=False))
    return True

def list_gemini_pins() -> list:
    """Documents épinglés dans le cache explicite Gemini.

    On ne garde ici que des MÉTADONNÉES (titre, identifiant du cache, modèle,
    date d'expiration, nombre de jetons) : le contenu du document reste chez
    Gemini et n'est de toute façon pas relisible via l'API. Rien de
    confidentiel n'est donc recopié dans la base locale.
    """
    raw = get_setting('gemini_pins', '[]')
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def _save_gemini_pins(pins: list) -> list:
    set_setting('gemini_pins', json.dumps(pins[:50], ensure_ascii=False))
    return pins[:50]

def add_gemini_pin(name: str, titre: str, model: str, expire: str, nb_tokens: int = 0) -> list:
    pins = [p for p in list_gemini_pins() if p.get('name') != name]
    pins.insert(0, {'name': name, 'titre': (titre or 'Document')[:200], 'model': model,
                    'expire': expire, 'nb_tokens': int(nb_tokens or 0),
                    'cree_le': datetime.now().isoformat(timespec='seconds')})
    return _save_gemini_pins(pins)

def remove_gemini_pin(name: str) -> list:
    return _save_gemini_pins([p for p in list_gemini_pins() if p.get('name') != name])

def find_gemini_pin(reference: str) -> dict:
    """Retrouve un document épinglé par son identifiant exact OU par son titre
    (comparaison souple : casse et espaces ignorés). Rend {} si rien ne colle."""
    ref = (reference or '').strip()
    if not ref:
        return {}
    pins = list_gemini_pins()
    for p in pins:
        if p.get('name') == ref:
            return p
    cible = ref.casefold().strip()
    for p in pins:
        if (p.get('titre') or '').casefold().strip() == cible:
            return p
    for p in pins:
        if cible and cible in (p.get('titre') or '').casefold():
            return p
    return {}

def list_coanimm_schedules() -> list:
    """Ricochets planifiés : [{id, workflow_id, label, jour (None=tous, 0=lundi..6),
    heure, minute, parametre, actif, dernier_run, dernier_statut}]."""
    raw = get_setting('coanimm_schedules', '[]')
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def _save_coanimm_schedules(scheds: list) -> list:
    scheds = scheds[:_COANIMM_SCHEDULES_MAX]
    set_setting('coanimm_schedules', json.dumps(scheds, ensure_ascii=False))
    return scheds

def add_coanimm_schedule(workflow_id: str, label: str, jour, heure: int, minute: int,
                         parametre: str = '') -> list:
    """Ajoute une planification. jour : None = tous les jours, sinon 0 (lundi) à 6 (dimanche)."""
    scheds = list_coanimm_schedules()
    scheds.append({
        'id': uuid.uuid4().hex,
        'workflow_id': workflow_id,
        'label': (label or '')[:200],
        'jour': None if jour is None else int(jour),
        'heure': max(0, min(23, int(heure))),
        'minute': max(0, min(59, int(minute))),
        'parametre': (parametre or '').strip()[:500],
        'actif': True,
        'cree_le': datetime.now().isoformat(timespec='seconds'),
        'dernier_run': '',
        'dernier_statut': '',
    })
    return _save_coanimm_schedules(scheds)

def update_coanimm_schedule(sched_id: str, **champs) -> list:
    """Met à jour les champs fournis d'une planification (actif, dernier_run…)."""
    scheds = list_coanimm_schedules()
    for s in scheds:
        if s.get('id') == sched_id:
            s.update(champs)
            break
    return _save_coanimm_schedules(scheds)

def remove_coanimm_schedule(sched_id: str) -> list:
    scheds = [s for s in list_coanimm_schedules() if s.get('id') != sched_id]
    return _save_coanimm_schedules(scheds)

def list_coanimm_history() -> list:
    """Retourne la liste des tâches CoaNIMM passées (plus récente d'abord)."""
    raw = get_setting('coanimm_history', '[]')
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def add_coanimm_history(consigne: str, status: str = 'ok', summary: str = '',
                        returncode=None, files_count: int = 0, extra: dict = None) -> list:
    """Ajoute une tâche au journal CoaNIMM. Retourne la liste à jour (plafonnée).
    `extra` : champs additionnels fusionnés dans l'entrée (ex. workflow_id, parametre
    pour permettre de relancer un ricochet depuis l'historique)."""
    consigne = (consigne or '').strip()
    if not consigne:
        return list_coanimm_history()
    hist = list_coanimm_history()
    entry = {
        'id': uuid.uuid4().hex,
        'ts': datetime.now().isoformat(timespec='seconds'),
        'consigne': consigne[:2000],
        'status': status or 'ok',
        'summary': (summary or '')[:500],
        'returncode': returncode,
        'files_count': int(files_count or 0),
    }
    for k, v in (extra or {}).items():
        entry.setdefault(k, v)
    hist.insert(0, entry)
    hist = hist[:_COANIMM_HISTORY_MAX]
    set_setting('coanimm_history', json.dumps(hist, ensure_ascii=False))
    return hist

def clear_coanimm_history() -> None:
    """Vide le journal des tâches CoaNIMM."""
    set_setting('coanimm_history', '[]')


# ── Journal de sécurité CoaNIMM (audit des exécutions) ──
_COANIMM_SECLOG_MAX = 200

def list_coanimm_security_log() -> list:
    """Journal d'audit des exécutions CoaNIMM (plus récent d'abord)."""
    raw = get_setting('coanimm_security_log', '[]')
    try:
        d = json.loads(raw)
        return d if isinstance(d, list) else []
    except Exception:
        return []

def add_coanimm_security_log(entry: dict) -> list:
    """Ajoute une entrée d'audit (date + id auto). Retourne la liste plafonnée."""
    log = list_coanimm_security_log()
    entry = dict(entry or {})
    entry.setdefault('ts', datetime.now().isoformat(timespec='seconds'))
    entry['id'] = uuid.uuid4().hex
    log.insert(0, entry)
    log = log[:_COANIMM_SECLOG_MAX]
    set_setting('coanimm_security_log', json.dumps(log, ensure_ascii=False))
    return log

def clear_coanimm_security_log() -> None:
    """Vide le journal de sécurité CoaNIMM."""
    set_setting('coanimm_security_log', '[]')


# ── Catalogue d'outils CoaNIMM (activables/désactivables) ──
def list_coanimm_disabled_tools() -> list:
    """Outils de l'agent désactivés par l'utilisateur (par défaut : aucun)."""
    raw = get_setting('coanimm_disabled_tools', '[]')
    try:
        d = json.loads(raw)
        return d if isinstance(d, list) else []
    except Exception:
        return []

def set_coanimm_tool_enabled(tool: str, enabled: bool) -> list:
    """Active ou désactive un outil de l'agent. Retourne la liste des désactivés."""
    tool = (tool or '').strip()
    disabled = set(list_coanimm_disabled_tools())
    if not tool:
        return sorted(disabled)
    if enabled:
        disabled.discard(tool)
    else:
        disabled.add(tool)
    set_setting('coanimm_disabled_tools', json.dumps(sorted(disabled), ensure_ascii=False))
    return sorted(disabled)


# ══════════════════════════════════════════
# CAPACITÉS CoaNIMM ACCORDÉES (durables, par capacité)
# ══════════════════════════════════════════
#
# Capacités « accordables » par l'utilisateur, qui sinon déclenchent une confirmation
# à chaque exécution : réseau brut, lancement de programmes, e-mail. Une capacité ici
# = approuvée DURABLEMENT (Laurent l'a validée une fois pour toutes). Les capacités
# bloquées (système/shell/code dynamique) ne sont PAS accordables ; l'écriture reste
# gérée par la liste des dossiers autorisés ; la recherche NIMM est confinée et libre.

_COANIMM_GRANTABLE_CAPS = {'reseau', 'programme', 'email'}

def list_coanimm_capabilities() -> list:
    """Capacités accordées durablement pour CoaNIMM (sous-ensemble de _COANIMM_GRANTABLE_CAPS)."""
    raw = get_setting('coanimm_capabilities', '[]')
    try:
        data = json.loads(raw)
        return [c for c in data if c in _COANIMM_GRANTABLE_CAPS] if isinstance(data, list) else []
    except Exception:
        return []

def add_coanimm_capability(cap: str) -> list:
    """Accorde durablement une capacité (si accordable). Retourne la liste à jour."""
    cap = (cap or '').strip()
    if cap not in _COANIMM_GRANTABLE_CAPS:
        return list_coanimm_capabilities()
    caps = list_coanimm_capabilities()
    if cap not in caps:
        caps.append(cap)
        set_setting('coanimm_capabilities', json.dumps(caps, ensure_ascii=False))
    return caps

def remove_coanimm_capability(cap: str) -> list:
    """Retire une capacité accordée. Retourne la liste à jour."""
    cap = (cap or '').strip()
    caps = [c for c in list_coanimm_capabilities() if c != cap]
    set_setting('coanimm_capabilities', json.dumps(caps, ensure_ascii=False))
    return caps



# ══════════════════════════════════════════
# PERMISSIONS AGENT (CoaNIMM)
# ══════════════════════════════════════════
#
# Une "action" est une chaîne libre (ex: 'exec_script:<id>') que CoaNIMM doit
# pouvoir réaliser sans confirmation. L'accord peut être donné :
#   - 'once'    : pour cette seule exécution, jamais persisté ;
#   - 'project' : pour le fil de conversation courant (thread_id) ;
#   - 'always'  : pour toujours, tous fils confondus.

def list_agent_grants() -> dict:
    """Retourne {'always': [actions...], 'threads': {thread_id: [actions...]}}."""
    raw = get_setting('agent_permissions', '{}')
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data.setdefault('always', [])
    data.setdefault('threads', {})
    return data

def agent_permission_granted(action: str, thread_id: str = None) -> bool:
    grants = list_agent_grants()
    if action in grants['always']:
        return True
    if thread_id and action in grants['threads'].get(thread_id, []):
        return True
    return False

def grant_agent_permission(action: str, scope: str, thread_id: str = None) -> None:
    """Enregistre un accord durable. scope='once' n'est jamais persisté (no-op)."""
    grants = list_agent_grants()
    if scope == 'always':
        if action not in grants['always']:
            grants['always'].append(action)
    elif scope == 'project':
        if not thread_id:
            return
        lst = grants['threads'].setdefault(thread_id, [])
        if action not in lst:
            lst.append(action)
    else:
        return
    set_setting('agent_permissions', json.dumps(grants, ensure_ascii=False))

def revoke_agent_permission(action: str, thread_id: str = None) -> None:
    grants = list_agent_grants()
    changed = False
    if action in grants['always']:
        grants['always'].remove(action)
        changed = True
    if thread_id and action in grants['threads'].get(thread_id, []):
        grants['threads'][thread_id].remove(action)
        changed = True
    if changed:
        set_setting('agent_permissions', json.dumps(grants, ensure_ascii=False))


# ══════════════════════════════════════════
# MÉMOIRE
# ══════════════════════════════════════════

def save_memory(record: dict):
    conn = get_conn()
    conn.execute('''
        INSERT INTO memory (
            key, type, sujet, predicat, objet, valeur,
            confiance, valence, sensibilite, cumulatif,
            categorie, profondeur, type_temporal, expiration,
            timestamp, repetitions, poids, embedding,
            memoire_type, last_reinforced, contexte, registre
        ) VALUES (
            :key, :type, :sujet, :predicat, :objet, :valeur,
            :confiance, :valence, :sensibilite, :cumulatif,
            :categorie, :profondeur, :type_temporal, :expiration,
            :timestamp, :repetitions, :poids, :embedding,
            :memoire_type, :last_reinforced, :contexte, :registre
        )
        ON CONFLICT(key) DO UPDATE SET
            valeur          = excluded.valeur,
            objet           = excluded.objet,
            confiance       = excluded.confiance,
            repetitions     = excluded.repetitions,
            poids           = excluded.poids,
            embedding       = excluded.embedding,
            timestamp       = excluded.timestamp,
            memoire_type    = excluded.memoire_type,
            last_reinforced = excluded.last_reinforced,
            contexte        = excluded.contexte,
            registre        = excluded.registre
    ''', record)
    conn.commit()
    conn.close()

def get_all_memory():
    conn = get_conn()
    rows = conn.execute('SELECT * FROM memory ORDER BY poids DESC').fetchall()
    conn.close()
    return [dict(r) for r in rows]

def delete_memory(key: str):
    conn = get_conn()
    conn.execute('DELETE FROM memory WHERE key = ?', (key,))
    conn.commit()
    conn.close()

def purge_episodic_memories(exclure_predicats: list = None) -> int:
    """
    Supprime les souvenirs episodiques non renforces selon leur profondeur :
    - profondeur >= 4 : expire apres 7 jours
    - profondeur 3    : expire apres 30 jours
    Seuls les triplets avec repetitions <= 1 sont concernes.

    `exclure_predicats` : prédicats dont le régime est FIGÉ en permanent
    (enfant, date_naissance, diplome…). Sans cette exclusion, un fait structurel
    mal étiqueté « episodique » par un ancien modèle était purgé — la purge lit
    la colonne brute, alors que tout le reste de la mémoire relit le régime via
    normalize_regime(). L'appelant (hub) fournit la liste, database.py ne peut
    pas importer modules.memory sans créer de cycle.
    """
    from datetime import datetime, timedelta
    conn = get_conn()
    now = datetime.now()
    cutoff_7  = (now - timedelta(days=7)).isoformat()
    cutoff_30 = (now - timedelta(days=30)).isoformat()
    clause = ''
    params = [cutoff_7, cutoff_30]
    if exclure_predicats:
        placeholders = ','.join('?' * len(exclure_predicats))
        clause = f' AND predicat NOT IN ({placeholders})'
        params += list(exclure_predicats)
    cur = conn.execute(
        f"""DELETE FROM memory
           WHERE type_temporal = 'episodique'
           AND repetitions <= 1
           AND (
               (profondeur >= 4 AND timestamp < ?)
            OR (profondeur = 3  AND timestamp < ?)
           ){clause}""",
        params
    )
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    return deleted

def update_memory_value(key: str, valeur: str):
    conn = get_conn()
    conn.execute(
        'UPDATE memory SET valeur = ? WHERE key = ?', (valeur, key)
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════
# RAPPELS / AGENDA
# ══════════════════════════════════════════

def create_rappel(description: str, date_echeance: str | None, type_rappel: str) -> int:
    """Crée un rappel. Retourne l'id créé."""
    conn = get_conn()
    cur = conn.execute(
        '''INSERT INTO rappels (description, date_echeance, type, statut, rappels_emis)
           VALUES (?, ?, ?, 'actif', '[]')''',
        (description, date_echeance, type_rappel)
    )
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid

def update_rappel_date(rappel_id: int, date_echeance: str) -> bool:
    """Met à jour la date/heure d'un rappel existant."""
    conn = get_conn()
    conn.execute(
        'UPDATE rappels SET date_echeance = ? WHERE id = ?',
        (date_echeance, rappel_id)
    )
    conn.commit()
    conn.close()
    return True

def close_rappel(rappel_id: int) -> bool:
    """Marque un rappel comme clos (utilisateur confirme que c'est passé)."""
    conn = get_conn()
    conn.execute(
        "UPDATE rappels SET statut = 'clos' WHERE id = ?",
        (rappel_id,)
    )
    conn.commit()
    conn.close()
    return True

def get_rappels_actifs() -> list:
    """Retourne tous les rappels actifs, triés par date."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT * FROM rappels WHERE statut = 'actif'
           ORDER BY date_echeance ASC NULLS LAST"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_all_rappels() -> list:
    """Retourne tous les rappels (actifs + clos + périmés)."""
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM rappels ORDER BY date_echeance ASC NULLS LAST'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def marquer_rappel_emis(rappel_id: int, seuil: str):
    """Ajoute un seuil à rappels_emis. Ex: seuil='j7'."""
    import json
    conn = get_conn()
    row = conn.execute('SELECT rappels_emis FROM rappels WHERE id = ?', (rappel_id,)).fetchone()
    if row:
        emis = json.loads(row['rappels_emis'] or '[]')
        if seuil not in emis:
            emis.append(seuil)
        conn.execute(
            'UPDATE rappels SET rappels_emis = ? WHERE id = ?',
            (json.dumps(emis), rappel_id)
        )
        conn.commit()
    conn.close()

def perimer_rappels_depasses():
    """Passe en 'perime' les rappels dépassés QUI ONT ÉTÉ ANNONCÉS.

    Un rappel échu sans avoir jamais été annoncé reste actif : il est signalé
    « en retard » (modale d'ouverture et chat), et ne se périme qu'une fois vu.
    Auparavant, fermer la modale par la croix puis envoyer un message suffisait
    à le faire disparaître sans que l'utilisateur l'ait jamais lu (audit 18/10/2026).
    """
    from datetime import datetime
    now = datetime.now().strftime('%Y-%m-%d')
    conn = get_conn()
    conn.execute(
        """UPDATE rappels SET statut = 'perime'
           WHERE statut = 'actif'
           AND date_echeance IS NOT NULL
           AND date_echeance < ?
           AND COALESCE(NULLIF(TRIM(rappels_emis), ''), '[]') <> '[]'""",
        (now,)
    )
    conn.commit()
    conn.close()

def clear_all_memory():
    """Vide toutes les entrées mémoire + rebuild FTS5."""
    conn = get_conn()
    conn.execute("DELETE FROM memory")
    conn.execute("INSERT INTO memory_fts(memory_fts) VALUES('rebuild')")
    conn.commit()
    conn.close()
    print("[DB] Memoire videe + FTS5 rebuilt.")

# ══════════════════════════
# CLÉS API EXTERNES (services tiers)
# ══════════════════════════

def get_external_key(service_id: str) -> str:
    """Retourne la clé déchiffrée pour un service, ou '' si absente."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT key_enc FROM external_api_keys WHERE service_id = ?', (service_id,))
    row = c.fetchone()
    conn.close()
    if not row or not row['key_enc']:
        return ''
    try:
        fern = _api_keys_fernet()
        return fern.decrypt(row['key_enc'].encode('utf-8')).decode('utf-8')
    except Exception:
        return row['key_enc']


def set_external_key(service_id: str, key: str, label: str = '') -> None:
    """Chiffre et stocke (ou supprime si key vide) une clé API externe."""
    conn = get_conn()
    if not key:
        conn.execute('DELETE FROM external_api_keys WHERE service_id = ?', (service_id,))
        conn.commit()
        conn.close()
        return
    try:
        jeton = _api_keys_fernet().encrypt(key.encode('utf-8'))
        _api_keys_fernet().decrypt(jeton)
        key_enc = jeton.decode('utf-8')
    except Exception as e:
        conn.close()
        raise RuntimeError('Chiffrement impossible, clé non enregistrée : ' + str(e))
    conn.execute(
        '''INSERT INTO external_api_keys (service_id, key_enc, label, updated_at)
           VALUES (?, ?, ?, datetime('now'))
           ON CONFLICT(service_id) DO UPDATE SET
               key_enc = excluded.key_enc,
               label   = excluded.label,
               updated_at = datetime('now')''',
        (service_id, key_enc, label or service_id)
    )
    conn.commit()
    conn.close()


def list_external_keys() -> list:
    """Liste les services avec clé configurée (sans exposer les valeurs)."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT service_id, label, updated_at FROM external_api_keys ORDER BY service_id')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def delete_external_key(service_id: str) -> None:
    """Supprime une clé API externe."""
    conn = get_conn()
    conn.execute('DELETE FROM external_api_keys WHERE service_id = ?', (service_id,))
    conn.commit()
    conn.close()

# ══════════════════════════
# PROFILS DE VOIX PERSONNALISÉES (Voxtral TTS)
# ══════════════════════════

def create_voice_profile(name: str, mistral_voice_id: str,
                         sample_path: str = '', language: str = 'fr', gender: str = '') -> str:
    """Crée un profil de voix et retourne son id local."""
    import uuid
    pid = str(uuid.uuid4())
    conn = get_conn()
    conn.execute(
        '''INSERT INTO voice_profiles (id, name, mistral_voice_id, sample_path, language, gender)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (pid, name, mistral_voice_id, sample_path, language, gender)
    )
    conn.commit()
    conn.close()
    return pid


def list_voice_profiles() -> list:
    """Retourne tous les profils de voix enregistrés."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT * FROM voice_profiles ORDER BY is_default DESC, created_at DESC')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def get_voice_profile(pid: str) -> dict:
    """Retourne un profil de voix par son id local, ou {}."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT * FROM voice_profiles WHERE id = ?', (pid,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else {}


def delete_voice_profile(pid: str) -> None:
    """Supprime un profil de voix (et son fichier sample si présent)."""
    import os
    profile = get_voice_profile(pid)
    if profile.get('sample_path') and os.path.isfile(profile['sample_path']):
        try: os.unlink(profile['sample_path'])
        except OSError: pass
    conn = get_conn()
    conn.execute('DELETE FROM voice_profiles WHERE id = ?', (pid,))
    conn.commit()
    conn.close()


def set_default_voice_profile(pid: str) -> None:
    """Définit un profil comme voix par défaut (un seul à la fois)."""
    conn = get_conn()
    conn.execute('UPDATE voice_profiles SET is_default = 0')
    if pid:
        conn.execute('UPDATE voice_profiles SET is_default = 1 WHERE id = ?', (pid,))
    conn.commit()
    conn.close()


def get_default_voice_profile() -> dict:
    """Retourne le profil de voix par défaut, ou {}."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT * FROM voice_profiles WHERE is_default = 1 LIMIT 1')
    row = c.fetchone()
    conn.close()
    return dict(row) if row else {}
