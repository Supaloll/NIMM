# ============================================
# NIMM — main.py
# Point d'entrée FastAPI + toutes les routes
# ============================================

import uuid
import json
import secrets
import hmac
import hashlib
import os
import re
import asyncio
import threading
import time
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File, Body, Form, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List, Dict

import os as _os_main
import base64 as _base64
import httpx as _httpx

from core.database import (
    init_db, get_threads, get_thread, create_thread, delete_thread, set_thread_mask,
    update_thread_name, update_thread_tags, get_messages, add_message,
    get_setting, set_setting, get_api_keys as _db_get_api_keys, set_api_keys as _db_set_api_keys,
    get_api_keys_effectives, source_api_key,
    get_all_memory, delete_memory,
    update_memory_value, save_memory,
    get_cost_summary, reset_wallet, update_wallet_rates, update_wallet_solde,
    check_auto_resets,
    set_user_context, get_current_user, ProfilVerrouille,
    get_all_users, create_user, delete_user, update_user,
    save_image, get_images, rename_image, delete_image,
    update_last_assistant_image,
    get_external_key, set_external_key, list_external_keys, delete_external_key,
    list_presets, save_preset, delete_preset, apply_preset,
    list_prompts, save_prompt, delete_prompt
)
from core.hub import process_message, memory_worker, _clear_ghost_session


# ══════════════════════════════════════════
# DÉMARRAGE
# ══════════════════════════════════════════

_last_ping = time.time()

def _watchdog():
    """Arrête le serveur si aucun ping reçu depuis 15 secondes."""
    while True:
        time.sleep(5)
        if time.time() - _last_ping > 15:
            print("[NIMM] Fenêtre fermée — arrêt du serveur.")
            os._exit(0)

def _warmup_embeddings():
    """Préchauffage du modèle embeddings en arrière-plan au démarrage."""
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    print("[WARMUP] Thread embeddings demarre...")
    try:
        from core.database import get_setting, _load_users, set_user_context
        users = _load_users()
        if not users:
            print("[WARMUP] Embeddings désactivé — aucun utilisateur.")
            return
        # 'embeddings_enabled' est un réglage PROPRE À CHAQUE PROFIL. Ce thread
        # tourne à part (pas une tâche asyncio) : il n'hérite d'aucun contexte
        # utilisateur. Sans vérifier profil par profil, get_setting() retombe
        # toujours sur son défaut ('false'), même si un profil l'a activé.
        enabled_for = None
        for u in users:
            set_user_context(u['id'])
            if get_setting('embeddings_enabled', 'false').lower() == 'true':
                enabled_for = u['id']
                break
        if not enabled_for:
            print("[WARMUP] Embeddings désactivé pour tous les profils, abandon.")
            return
        print(f"[WARMUP] Embeddings actives pour '{enabled_for}', chargement...")
        # Le paquet peut tout simplement ne pas etre installe — cas d'une
        # machine neuve. On lance l'installation en arriere-plan et on s'arrete
        # la : NIMM demarre normalement, en mode mots-cles, et la recherche par
        # sens s'activera au prochain demarrage.
        from modules.memory import (paquet_embeddings_present,
                                    installer_embeddings_en_fond)
        if not paquet_embeddings_present():
            etat = installer_embeddings_en_fond()
            print(f"[WARMUP] Paquet sentence-transformers absent -> {etat}. "
                  f"NIMM tourne en mode mots-cles en attendant.")
            return
        from modules.memory import _get_model
        print("[WARMUP] Appel _get_model()...")
        model = _get_model()
        print(f"[WARMUP] Resultat _get_model() = {model}")
        if model is not None:
            print("[WARMUP] OK -> modele charge dans _embed_model")
        else:
            print("[WARMUP] ERR -> _get_model a retourne None")
    except Exception as e:
        print(f"[WARMUP] Exception dans le thread : {e}")
        import traceback
        traceback.print_exc()

def _run_decay():
    """Applique le decay mémoire une fois au démarrage — thread daemon."""
    import time
    time.sleep(2)  # Laisse les DB s'initialiser
    from core.database import _load_users
    from modules.memory import apply_decay_on_startup
    users = _load_users()
    if not users:
        print("[DECAY] Aucun utilisateur — decay ignoré au démarrage.")
        return
    for u in users:
        apply_decay_on_startup(user_id=u['id'])

def _run_inference():
    """Lance le moteur d'inférence mémoire en thread daemon."""
    import time
    time.sleep(3)  # Laisse le serveur finir son démarrage
    from core.database import _load_users
    from modules.memory import run_inference_engine
    users = _load_users()
    if not users:
        print("[INFERENCE] Aucun utilisateur — moteur d'inférence ignoré au démarrage.")
        return
    for profil in users:
        try:
            run_inference_engine(user_id=profil['id'])
        except Exception as e:
            print(f"[INFERENCE] Profil {profil['id']} ignoré : {e}")

def _slugify(name: str) -> str:
    """Convertit un prénom en id technique : 'Éric' → 'eric', 'Laurent' → 'laurent'."""
    import unicodedata
    nfkd = unicodedata.normalize('NFKD', name)
    ascii_str = nfkd.encode('ascii', 'ignore').decode('ascii')
    return ascii_str.lower().strip()

def _cleanup_data_dir():
    """Nettoie le dossier data/ au démarrage :
    - Supprime les DB parasites (undefined, null, id inconnu)
    - Crée une DB propre pour chaque utilisateur dans users.json
    """
    import glob
    from core.database import DATA_DIR, _load_users, get_db_path

    os.makedirs(DATA_DIR, exist_ok=True)

    # Charger les utilisateurs connus
    users = _load_users()
    valid_ids = {u['id'] for u in users}

    # ── Étape 1 : DB parasites ──
    # Supprimer toute DB dont l'id ne correspond à aucun utilisateur connu
    PARASITES = {'undefined', 'null', 'none', ''}
    for pattern in ('nimm_*.db', 'nimm_*.db-wal', 'nimm_*.db-shm'):
        for filepath in glob.glob(os.path.join(DATA_DIR, pattern)):
            fname = os.path.basename(filepath)
            part = fname.replace('nimm_', '').split('.')[0]
            if part in PARASITES:
                os.remove(filepath)
                print(f"[CLEANUP] DB parasite supprimée : {fname}")
            elif valid_ids and part not in valid_ids:
                os.remove(filepath)
                print(f"[CLEANUP] DB orpheline supprimée : {fname}")

    # ── Étape 2 : créer les DB manquantes ──
    for user in users:
        db_path = get_db_path(user['id'])
        if not os.path.exists(db_path):
            init_db(user['id'])
            print(f"[CLEANUP] DB créée pour : {user['id']}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    _cleanup_data_dir()
    # N'initialiser la DB que si un utilisateur existe dans users.json
    # Évite de créer nimm_laurent.db fantôme sur les machines des autres
    from core.database import _load_users
    existing_users = _load_users()
    if existing_users:
        for u in existing_users:
            init_db(u['id'])
        print(f"[NIMM] DB initialisées pour {len(existing_users)} utilisateur(s).")
    else:
        print("[NIMM] Aucun utilisateur — DB non créée (onboarding en attente).")
    if existing_users:
        check_auto_resets()
    else:
        print("[NIMM] check_auto_resets ignoré — pas d'utilisateur.")
    threading.Thread(target=_warmup_stt,        daemon=True).start()
    threading.Thread(target=_warmup_embeddings, daemon=True).start()
    server_mode = get_setting('server_mode', 'false').lower() == 'true'
    if not server_mode:
        # threading.Thread(target=_watchdog, daemon=True).start()
        print("[NIMM] Watchdog désactivé.")
    else:
        print("[NIMM] Watchdog désarmé (mode serveur).")
    threading.Thread(target=_run_decay,        daemon=True).start()
    threading.Thread(target=_run_inference,    daemon=True).start()
    asyncio.create_task(memory_worker())
    asyncio.create_task(_noter_pid())
    from modules.coanimm import schedule_worker
    asyncio.create_task(schedule_worker())
    asyncio.create_task(_veille_worker())
    from core.hub import backup_scheduler_worker
    asyncio.create_task(backup_scheduler_worker())
    yield
    _oublier_pid()

async def _noter_pid():
    """Note le numéro du processus pour que les lanceurs n'arrêtent que LEUR
    NIMM. Après un délai : un serveur qui n'a pas obtenu le port s'est déjà
    arrêté et n'écrase rien."""
    await asyncio.sleep(3)
    from core.database import DATA_DIR
    with open(_os_main.path.join(DATA_DIR, 'nimm.pid'), 'w', encoding='ascii') as f:
        f.write(str(_os_main.getpid()))

def _oublier_pid():
    """À l'arrêt, retire le numéro noté s'il est bien le nôtre."""
    from core.database import DATA_DIR
    fichier = _os_main.path.join(DATA_DIR, 'nimm.pid')
    try:
        with open(fichier, encoding='ascii') as f:
            if f.read().strip() != str(_os_main.getpid()):
                return
        _os_main.remove(fichier)
    except OSError:
        pass

async def _veille_worker():
    """Relève les sujets de veille échus, une fois par heure.

    Le relevé fait des appels réseau bloquants : il part dans un fil
    d'exécution séparé, sinon toute la conversation attendrait. Toute panne
    est avalée — une veille qui échoue ne doit jamais arrêter NIMM.
    """
    import asyncio as _aio
    await _aio.sleep(120)          # laisser NIMM démarrer avant d'appeler l'extérieur
    while True:
        try:
            from modules.veille import relever_tous_les_profils
            for m in await _aio.to_thread(relever_tous_les_profils):
                print(f"[VEILLE] {m}")
        except Exception as e:
            print(f"[VEILLE] Relevé impossible : {e}")
        await _aio.sleep(3600)

app = FastAPI(title="NIMM", lifespan=lifespan)

@app.middleware("http")
async def _user_ctx_middleware(request, call_next):
    """Pose le contexte utilisateur pour toutes les routes depuis le header X-User-ID."""
    user_id = request.headers.get('x-user-id', '') or ''
    if not user_id and not _route_sans_verrou(request.method, request.url.path):
        # Dès qu'un profil existe, on ne se sert pas de NIMM sans dire qui on est.
        import core.database as _db
        if _db.get_all_users():
            uid = (_profil_du_ticket(request, request.url.path)
                   if request.method in ('GET', 'HEAD') else '')
            if not uid:
                return JSONResponse({'detail': 'identification_requise'}, status_code=403)
            _db._user_ctx.set(uid)
    if user_id:
        import core.database as _db
        if not _db.profil_connu(user_id):
            if not _route_sans_verrou(request.method, request.url.path):
                return JSONResponse({'detail': 'profil_inconnu'}, status_code=403)
            return await call_next(request)
        try:
            set_user_context(user_id)
        except ProfilVerrouille:
            # Routes d'entrée : elles servent justement à choisir et déverrouiller.
            if not _route_sans_verrou(request.method, request.url.path):
                return _reponse_verrou(user_id)
    return await call_next(request)


def _route_sans_verrou(methode: str, chemin: str) -> bool:
    if not chemin.startswith('/api/'):
        return True
    if methode == 'GET':
        return chemin in ('/api/users', '/api/settings/server-mode', '/api/ping') \
            or chemin.startswith('/api/session/')
    return methode == 'POST' and chemin.startswith('/api/users/') and chemin.endswith('/unlock')


def _reponse_verrou(user_id: str):
    return JSONResponse({'detail': 'session_locked', 'user': user_id}, status_code=403)


@app.exception_handler(ProfilVerrouille)
async def _sur_profil_verrouille(request, exc):
    return _reponse_verrou(exc.user_id)


def _reserve_au_proprietaire(methode: str, chemin: str, moi: str, corps) -> bool:
    """Cette requête touche-t-elle aux profils ou à l'installation sans en
    avoir le droit ?"""
    import core.database as _db
    if _db.est_proprietaire(moi):
        return False
    if methode == 'POST' and chemin in ('/api/users', '/api/update'):
        return True
    if methode == 'POST' and chemin == '/api/onboarding':
        nom = corps.get('name') if isinstance(corps, dict) else ''
        connus = {u.get('id') for u in get_all_users()}
        return _slugify(str(nom or '').strip()) not in connus
    if not chemin.startswith('/api/users/'):
        return False
    cible, _, action = chemin[len('/api/users/'):].partition('/')
    if methode == 'DELETE' or action == 'ts-login':
        return True
    if action == 'set-pin':
        return cible != moi
    if methode == 'PATCH' and not action:
        return cible != moi or not isinstance(corps, dict) or corps.get('admin') is not None
    return False

def _sec_host_allowed(host: str) -> bool:
    """Host/Origine autorisé : local, nom tailnet (.ts.net), ou NIMM_ALLOWED_HOSTS."""
    if not host:
        return True  # client local sans en-tête Host : on n'enferme pas
    h = host.strip().lower()
    if h.startswith('['):
        h = h[1:].split(']')[0]
    elif h.count(':') == 1:
        h = h.split(':')[0]
    if h in ('127.0.0.1', 'localhost', '::1'):
        return True
    if h.endswith('.ts.net'):
        return True
    extra = [x.strip().lower() for x in _os_main.environ.get('NIMM_ALLOWED_HOSTS', '').split(',') if x.strip()]
    return h in extra

def _sec_origin_allowed(origin: str, host: str = '', relais: str = '') -> bool:
    """Origine annoncée par un navigateur : la page doit être celle que NIMM a
    servie. `host` est l'en-tête Host, `relais` le X-Forwarded-Host posé par
    `tailscale serve`. « null » (page isolée ou fichier local) est refusée."""
    from urllib.parse import urlsplit
    extra = [x.strip().lower() for x in _os_main.environ.get('NIMM_ALLOWED_HOSTS', '').split(',') if x.strip()]
    try:
        o = urlsplit(origin)
        if o.scheme not in ('http', 'https'):
            return False
        # Le relais ne compte que s'il porte un nom Tailscale ou déclaré.
        if relais:
            r = (urlsplit('//' + relais.split(',')[0].strip()).hostname or '')
            if not (r.endswith('.ts.net') or r in extra):
                relais = ''
        nom, port = (o.hostname or ''), (o.port or (443 if o.scheme == 'https' else 80))
        for vu in (host, relais):
            if not vu:
                continue
            h = urlsplit('//' + vu.split(',')[0].strip())
            if not h.hostname:
                continue
            port_vu = h.port or (443 if o.scheme == 'https' else 80)
            locaux = ('127.0.0.1', 'localhost', '::1')
            if port == port_vu and (nom == h.hostname or (nom in locaux and h.hostname in locaux)):
                return True
    except ValueError:
        return False
    return nom in extra

def _sec_relais(connexion) -> str:
    """X-Forwarded-Host, cru seulement s'il vient de la machine elle-même."""
    client = connexion.client.host if connexion.client else ''
    if client not in ('127.0.0.1', '::1', 'testclient'):
        return ''
    return connexion.headers.get('x-forwarded-host', '')

def _is_local_host(host: str) -> bool:
    """True si la requête vient de la machine locale (localhost / 127.0.0.1 / ::1).

    Distingue l'interface PC (`http://localhost:8080`) de l'interface mobile
    (PWA servie via Tailscale, host en `.ts.net`) — permet de n'autoriser la
    géolocalisation que sur le téléphone.
    """
    if not host:
        return True  # pas d'en-tête Host : on reste sur le comportement le plus restrictif
    h = host.strip().lower()
    if h.startswith('['):
        h = h[1:].split(']')[0]
    elif h.count(':') == 1:
        h = h.split(':')[0]
    return h in ('127.0.0.1', 'localhost', '::1')

_CLES_CHEMIN = ('path', 'paths', 'files', 'source', 'folder_path', 'destination_folder')

def _nomme_un_secret(valeur, sous_cle_chemin=False) -> bool:
    """Vrai si un champ « chemin » d'une demande désigne un fichier secret."""
    if isinstance(valeur, dict):
        return any(_nomme_un_secret(v, sous_cle_chemin or k in _CLES_CHEMIN)
                   for k, v in valeur.items())
    if isinstance(valeur, list):
        return any(_nomme_un_secret(v, sous_cle_chemin) for v in valeur)
    if not (sous_cle_chemin and isinstance(valeur, str) and 0 < len(valeur) < 1000):
        return False
    from modules.coanimm_safety import is_nimm_secret
    for texte in (valeur.strip(), valeur.strip().strip('"')):
        try:
            chemin = os.path.abspath(os.path.expanduser(texte))
            if os.path.exists(chemin) and is_nimm_secret(chemin):
                return True
        except (ValueError, OSError):
            pass
    return False

@app.middleware("http")
async def _security_middleware(request, call_next):
    """Anti DNS-rebinding / CSRF + capture de l'identité Tailscale.
    Le binding sur 127.0.0.1 limite déjà l'accès distant à `tailscale serve`."""
    if not _sec_host_allowed(request.headers.get('host', '')):
        return JSONResponse({'detail': 'Host non autorisé.'}, status_code=400)
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        origin = request.headers.get('origin')
        if origin:
            if not _sec_origin_allowed(origin, request.headers.get('host', ''),
                                       _sec_relais(request)):
                return JSONResponse({'detail': 'Origine non autorisée.'}, status_code=403)
    # Preuves d'identité : le verrou des profils à PIN s'appuie sur elles.
    # L'en-tête Tailscale ne compte que s'il vient du relais local.
    import core.database as _dbsec
    _client = request.client.host if request.client else ''
    _dbsec.set_preuves({
        'unlock': request.headers.get('x-unlock-token', ''),
        'appareil': request.headers.get('x-device-token', ''),
        'script': request.headers.get('x-script-token', ''),
        'ts': (request.headers.get('tailscale-user-login') or '')
              if _client in ('127.0.0.1', '::1', 'testclient') else '',
        'ticket': (_profil_du_ticket(request, request.url.path)
                   if request.method in ('GET', 'HEAD') else ''),
    })
    # Aucune route ne lit ni ne traite un fichier secret désigné par son chemin.
    if (request.method in ('POST', 'PUT', 'PATCH')
            and request.url.path.startswith('/api/')
            and 'json' in request.headers.get('content-type', '')):
        try:
            _corps = json.loads(await request.body() or b'null')
        except ValueError:
            _corps = None
        if _nomme_un_secret(_corps):
            return JSONResponse({'detail': 'Fichier protégé de NIMM.'}, status_code=403)
    else:
        _corps = None
    if (request.method in ('POST', 'PATCH', 'DELETE')
            and _reserve_au_proprietaire(request.method, request.url.path,
                                         request.headers.get('x-user-id', '') or '', _corps)):
        return JSONResponse({'detail': 'Réservé au propriétaire de NIMM.'}, status_code=403)
    # Identité fournie par `tailscale serve`
    ts_user = request.headers.get('tailscale-user-login') or ''
    try:
        request.state.tailscale_user = ts_user
    except Exception:
        pass
    # Verrou de session (anti-pollution mémoire) sur les écritures de chat.
    # Distant : seul le porteur de l'identité Tailscale liée peut écrire dans sa session.
    # Local : un profil à PIN exige un jeton de déverrouillage valide.
    if request.method == 'POST':
        _p = request.url.path
        if _p.startswith('/api/chat') or _p.endswith('/messages'):
            import core.database as _dbsec
            _target = request.headers.get('x-user-id', '') or ''
            _bound = _dbsec.find_user_by_ts_login(ts_user) if ts_user else None
            if _bound is not None:
                if _target and _target != _bound:
                    return JSONResponse({'detail': 'tailscale_identity_mismatch'}, status_code=403)
            elif _target and _dbsec.user_has_pin(_target):
                _ok = _dbsec.check_unlock_token(_target, request.headers.get('x-unlock-token', ''))
                if not _ok:
                    # Appareil de confiance : le jeton propre à cette machine vaut
                    # déverrouillage pour SON profil, et pour lui seul.
                    _appareil = _dbsec.verifier_jeton_appareil(
                        request.headers.get('x-device-token', ''))
                    _ok = bool(_appareil and _appareil.get('user') == _target)
                if not _ok:
                    return JSONResponse({'detail': 'session_locked', 'user': _target}, status_code=403)
    _resp = await call_next(request)
    # Headers de sécurité HTTP sur toutes les réponses
    _resp.headers.setdefault("X-Frame-Options",        "DENY")
    _resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    _resp.headers.setdefault("X-XSS-Protection",       "1; mode=block")
    _resp.headers.setdefault("Referrer-Policy",        "strict-origin-when-cross-origin")
    # Géolocalisation : bloquée sur l'interface locale (PC via localhost), mais
    # autorisée sur l'interface mobile (PWA via Tailscale) — NIMM l'injecte dans
    # le system prompt à chaque message (cf. _getLocation() dans app.js).
    _pp = "camera=(), microphone=(self), geolocation=()"
    if not _is_local_host(request.headers.get('host', '')):
        _pp = "camera=(), microphone=(self)"
    _resp.headers.setdefault("Permissions-Policy", _pp)
    return _resp

# Fichiers statiques
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), 'frontend')
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

# Timestamp de demarrage -- injecte dans les URLs statiques pour invalider le cache navigateur
import time as _time
_STATIC_VERSION = str(int(_time.time()))


def _injecter_version_static(html: str, version: str = '') -> str:
    """Pose le numero de version du serveur sur app.js et styles.css.

    Le numero deja ecrit dans index.html est remplace QUEL QU'IL SOIT. Depuis
    que la page porte un « ?v=... » fige (session du 24/09/2026), un
    remplacement sur la chaine nue ne trouvait plus rien : l'automatique etait
    mort et le numero fige decidait seul. Consequence : un oubli de mise a jour
    se soldait par un app.js perime servi par le navigateur, sans le moindre
    avertissement — et le test de forme ne peut pas voir un oubli.

    Repli : une page ecrite SANS « ?v= » recoit quand meme le numero, pour que
    le mecanisme ne depende pas de la forme de index.html.
    """
    version = version or _STATIC_VERSION
    html, poses = re.subn(
        r'(/static/(?:app\.js|styles\.css))\?v=[^"]*',
        lambda m: m.group(1) + '?v=' + version, html)
    if not poses:
        html = html.replace('/static/styles.css"', f'/static/styles.css?v={version}"')
        html = html.replace('/static/app.js"',    f'/static/app.js?v={version}"')
    return html


# ══════════════════════════════════════════
# FRONTEND
# ══════════════════════════════════════════

@app.get("/manifest.json")
async def serve_manifest():
    return FileResponse(os.path.join(FRONTEND_DIR, 'manifest.json'), media_type='application/manifest+json')

@app.get("/")
async def root():
    from fastapi.responses import HTMLResponse
    with open(os.path.join(FRONTEND_DIR, 'index.html'), encoding='utf-8') as _f:
        html = _f.read()
    html = _injecter_version_static(html)
    # La page index.html elle-meme ne doit jamais etre mise en cache par le
    # navigateur (contrairement a styles.css/app.js qui ont leur propre
    # cache-busting via ?v=). Sans ca, un telephone peut garder une version
    # perimee de la page (balises meta, structure HTML) malgre nos mises a jour.
    return HTMLResponse(content=html, headers={
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
    })

@app.get("/api/embeddings/status")
async def embeddings_status():
    """Retourne l'état du modèle embeddings : disabled / loading / ready / error.
    Lecture seule — ne déclenche jamais le chargement."""
    from core.database import get_setting
    if get_setting('embeddings_enabled', 'false').lower() != 'true':
        return {"status": "disabled"}
    import modules.memory as _mem
    if _mem._embed_model is not None:
        return {"status": "ready"}
    # Le paquet peut manquer : dans ce cas l'etat utile n'est pas « erreur »
    # mais « installation en cours » ou « installation impossible ». Dire
    # « erreur » a quelqu'un dont le paquet s'installe tout seul en fond, c'est
    # l'inviter a chercher une panne qui n'existe pas.
    _inst = _mem.etat_installation_embeddings()
    if _inst['etat'] == 'installing':
        return {"status": "installing",
                "detail": "Installation du moteur de recherche par sens en cours. "
                          "NIMM fonctionne en mode mots-cles en attendant."}
    if _inst['etat'] == 'failed':
        return {"status": "install_failed", "detail": _inst['detail']}
    if _inst['etat'] == 'absent':
        return {"status": "absent",
                "detail": "Moteur de recherche par sens non installe."}
    if _mem._embed_error is not None:
        return {"status": "error", "detail": _mem._embed_error}
    return {"status": "loading"}


@app.post("/api/embeddings/warmup")
async def warmup_embeddings():
    """Déclenche le chargement embeddings dans un thread — non bloquant."""
    import asyncio
    from core.database import get_setting
    if get_setting('embeddings_enabled', 'false').lower() != 'true':
        return {"status": "disabled"}
    from modules import memory as _mem
    if _mem._embed_model is not None:
        return {"status": "ready"}
    def _load():
        from modules.memory import _get_model
        _get_model()
    # run_in_executor renvoie déjà un futur : inutile de l'envelopper dans
    # create_task (qui attend une coroutine, pas un Future — l'ancien appel
    # levait une TypeError), et on n'instancie plus un ThreadPoolExecutor
    # jetable jamais fermé. Pool de threads par défaut.
    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, _load)
    return {"status": "loading"}


@app.get("/api/ping")
async def ping():
    global _last_ping
    _last_ping = time.time()
    return {"ok": True}


# ══════════════════════════════════════════
# MODÈLES PYDANTIC
# ══════════════════════════════════════════

class ChatRequest(BaseModel):
    message:    str
    thread_id:  str
    images:     Optional[List[dict]] = None
    web_search: Optional[bool] = False
    location:   Optional[str] = None
    user_id:    Optional[str] = None
    # Conversation Live, moteur « chaine » : la réponse sera DITE, pas lue.
    # Le hub ajoute alors les règles de parole (court, sans mise en forme).
    oral:       Optional[bool] = False

class ThreadCreate(BaseModel):
    name:             str
    mode:             Optional[str] = 'chat'
    mask_id:          Optional[str] = None
    personality_mode: Optional[str] = None
    # Mode fantôme demandé DÈS la création : c'est le seul instant où la
    # promesse « aucune trace » peut être tenue entièrement. L'activer après
    # coup laissait déjà passer les premiers échanges.
    ghost:            Optional[bool] = False

class AristonTirageRequest(BaseModel):
    courant_1:   Optional[str]   = None
    courant_2:   Optional[str]   = None
    humeur:      Optional[str]   = None
    vocabulaire: Optional[str]   = None
    posture:     Optional[str]   = None
    temperature: Optional[float] = None

class ThreadRename(BaseModel):
    name: Optional[str] = None
    tags: Optional[str] = None

class MessageCreate(BaseModel):
    role:    str
    content: str

class SettingValue(BaseModel):
    value: str

class ProviderSetting(BaseModel):
    provider: str

class MaskSetting(BaseModel):
    mask_id: str

class MaskSaveRequest(BaseModel):
    name:  str
    emoji: Optional[str] = None

class LengthSetting(BaseModel):
    value: int

class PresenceSetting(BaseModel):
    value: int

class IdentityRequest(BaseModel):
    name: str

class OnboardingRequest(BaseModel):
    name: str
    dob:  Optional[str] = None

class MemoryEdit(BaseModel):
    valeur: str

class TabCreate(BaseModel):
    name:      str
    thread_id: Optional[str] = None

class ApiKeysSetting(BaseModel):
    """Les clés que l'on peut enregistrer.

    LE DÉFAUT QUE CE MODÈLE CACHAIT
    La liste était écrite à la main, et six services du catalogue n'y
    figuraient pas : groq, cerebras, exa, cohere, voyage, jina. Pydantic
    IGNORE en silence un champ qu'il ne connaît pas — l'interface envoyait
    donc la clé Groq, le serveur répondait « ok », et rien n'était enregistré.
    Groq et Cerebras étaient inutilisables depuis leur câblage du 30/07.

    Le modèle s'appuie désormais sur `core/services.py`, seul catalogue.
    Ajouter un service ne peut plus laisser sa clé sur le quai.
    """
    model_config = {'extra': 'allow'}

    def cles_utiles(self) -> dict:
        """Les couples service/clé effectivement fournis, catalogue à l'appui."""
        from core.services import SERVICES as _CATALOGUE
        connus = {s['id'] for s in _CATALOGUE}
        brut = self.model_dump() if hasattr(self, 'model_dump') else self.dict()
        return {k: v for k, v in brut.items()
                if k in connus and isinstance(v, str) and v.strip()}

class VisionProviderSetting(BaseModel):
    provider: str

class ModelSetting(BaseModel):
    model: str

class RoutingSetting(BaseModel):
    chat:     Optional[str] = None
    vision:   Optional[str] = None
    image:    Optional[str] = None
    memoire:  Optional[Dict[str, str]] = None
    titre:    Optional[Dict[str, str]] = None
    synthese: Optional[Dict[str, str]] = None
    # Ajoutés le 03/12/2026 : ils étaient envoyés par l'interface et Pydantic les
    # ignorait en silence — le routage CoaNIMM et la recherche web ne pouvaient
    # donc jamais être enregistrés.
    coanimm:    Optional[Dict[str, str]] = None
    web_search: Optional[Dict[str, str]] = None
    documents:  Optional[str] = None


# ══════════════════════════════════════════
# CHAT
# ══════════════════════════════════════════

@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    from fastapi.responses import StreamingResponse as SR
    from core.hub import process_message_stream
    set_user_context(req.user_id or get_current_user())
    if not req.message.strip() and not req.images:
        raise HTTPException(400, "Message vide.")
    if not req.thread_id:
        raise HTTPException(400, "thread_id manquant.")

    return SR(
        process_message_stream(
            thread_id=req.thread_id,
            user_message=req.message,
            images=req.images,
            web_search=req.web_search or False,
            location=req.location or '',
            oral=bool(req.oral),
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )

@app.delete("/api/chat/{thread_id}/last_assistant")
async def delete_last_assistant_route(thread_id: str):
    """Supprime le dernier message assistant avant régénération."""
    from core.database import delete_last_assistant
    return {"deleted": delete_last_assistant(thread_id)}

@app.delete("/api/chat/{thread_id}/last_pair")
async def delete_last_pair_route(thread_id: str):
    """Supprime la dernière paire user+assistant avant modification d'un message."""
    from core.database import delete_last_pair
    return delete_last_pair(thread_id)

@app.get("/api/search/text")
async def search_text_route(q: str = "", k: int = 20):
    """Recherche textuelle brute (mot exact) dans l'historique des messages."""
    from core.database import search_messages_text
    return {"resultats": search_messages_text(q, k)}

class ForkRequest(BaseModel):
    up_to: int  # index 0-based du message inclus dans le fork

@app.post("/api/chat/{thread_id}/fork")
async def fork_thread_route(thread_id: str, req: ForkRequest):
    """Crée un nouveau fil en copiant les messages 0..up_to du fil source."""
    import uuid
    from core.database import get_messages_up_to, get_thread, create_thread, add_message
    src = get_thread(thread_id)
    src_name = src.get('name', 'Conversation') if src else 'Conversation'
    new_id   = str(uuid.uuid4())
    new_name = f"↕ {src_name}"
    create_thread(new_id, new_name)
    msgs = get_messages_up_to(thread_id, req.up_to)
    for m in msgs:
        add_message(new_id, m['role'], m['content'])
    return {"thread_id": new_id, "name": new_name}

@app.post("/api/chat/{thread_id}/continue")
async def continue_thread_route(thread_id: str):
    """Continue le dernier message assistant tronqué par max_tokens."""
    from fastapi.responses import StreamingResponse as SR
    from core.database import get_messages, append_to_last_assistant
    import core.hub as hub
    import core.engine as engine

    msgs = get_messages(thread_id)
    if not msgs:
        raise HTTPException(404, "Fil vide.")

    settings = hub.load_settings(thread_id)
    provider  = settings.get('provider', '')
    model     = settings.get('model')
    api_keys  = settings.get('api_keys', {})

    try:
        if settings.get('personality_mode') == 'potards':
            mask = {'system_prompt': hub.build_potards_prompt(settings.get('potards', {}))}
        else:
            mask = hub.resolve_mask_for_settings(settings)
    except Exception:
        mask = {'system_prompt': 'Tu es un assistant utile.'}

    system_prompt = mask.get('system_prompt', '')
    # Reprise SANS COUTURE quand le fournisseur sait poursuivre son propre texte
    # (Anthropic, Mistral, DeepSeek) : on lui redonne la fin de sa réponse plutôt
    # qu'un « Continue. » qui le fait redémarrer avec préambule et redites.
    _derniere = next((m for m in reversed(msgs) if m.get('role') == 'assistant'), None)
    _prefixe = (_derniere or {}).get('content', '') if _derniere else ''
    _msgs_avant = msgs[:-1] if (_derniere is msgs[-1] if msgs else False) else msgs

    async def _stream():
        accumulated = ''
        try:
            async for token in engine.continuer_reponse_stream(
                messages=_msgs_avant,
                prefixe=_prefixe,
                provider=provider,
                model=model,
                system_prompt=system_prompt,
                max_tokens=settings.get('max_tokens', 1024),
                temperature=settings.get('temperature', 0.7),
                api_keys=api_keys,
            ):
                if isinstance(token, dict):
                    if token.get('__truncated__'):
                        yield "data: [TRUNCATED]\n\n"
                    continue
                accumulated += token
                yield f"data: {token}\n\n"
        except Exception as e:
            yield f"data: [ERREUR: {e}]\n\n"
        if accumulated:
            append_to_last_assistant(thread_id, accumulated)
        yield "data: [DONE]\n\n"

    return SR(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.post("/api/threads/{thread_id}/summary")
async def summary_route(thread_id: str):
    """Génère un résumé du fil courant via le LLM configuré."""
    from core.database import get_messages
    import core.hub as hub
    import core.engine as engine

    msgs = get_messages(thread_id, limit=60)
    if not msgs:
        return {"summary": "Ce fil est vide."}

    conv_text = "\n".join(
        f"{'Moi' if m['role']=='user' else 'NIMM'} : {m['content'][:400]}"
        for m in msgs
    )
    settings  = hub.load_settings(thread_id)
    provider, model = hub.get_task_provider_model('coanimm', settings)
    try:
        summary = await engine.call_llm(
            messages=[{'role': 'user', 'content': conv_text}],
            provider=provider,
            model=model,
            system_prompt=(
                "Résume cette conversation en 4 à 6 phrases courtes, en français, "
                "en texte brut sans mise en forme. Commence directement par les points essentiels."
            ),
            max_tokens=300,
            temperature=0.3,
            api_keys=settings['api_keys'],
        )
    except Exception as e:
        summary = f"Erreur de génération : {e}"
    return {"summary": summary}

class ExportRequest(BaseModel):
    items: list   # [{role, content}]
    format: str   # txt | docx | pdf | rtf | odt | epub | mp3
    voice: str = ""   # mp3 seulement : voix « elevenlabs:<id> » choisie

@app.post("/api/export")
async def export_route(req: ExportRequest):
    """Génère un fichier exporté (txt, docx, pdf, rtf, odt, epub, mp3)."""
    from modules.export_nimm import export_messages
    from fastapi.responses import Response
    try:
        data, filename, mime = await export_messages(req.items, req.format, req.voice)
        return Response(
            content=data,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except (ValueError, RuntimeError) as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/chat")
async def chat(req: ChatRequest):
    set_user_context(req.user_id or get_current_user())
    if not req.message.strip() and not req.images:
        raise HTTPException(400, "Message vide.")
    if not req.thread_id:
        raise HTTPException(400, "thread_id manquant.")

    result = await process_message(
        thread_id=req.thread_id,
        user_message=req.message,
        images=req.images,
        web_search=req.web_search or False,
        location=req.location or '',
    )
    return result


# ══════════════════════════════════════════
# FILS (THREADS)
# ══════════════════════════════════════════

@app.get("/api/threads")
async def list_threads():
    try:
        return get_threads()
    except (RuntimeError, Exception):
        return []

@app.post("/api/threads")
async def new_thread(req: ThreadCreate):
    thread_id = str(uuid.uuid4())
    create_thread(thread_id, req.name, req.mode)
    if req.mask_id and req.personality_mode:
        set_thread_mask(thread_id, req.mask_id, req.personality_mode)
    elif req.mask_id:
        set_thread_mask(thread_id, req.mask_id, 'mask')
    elif req.personality_mode == 'potards':
        set_thread_mask(thread_id, '', 'potards')
    if req.ghost:
        set_setting('ghost_threads', _add_to_ghost_list(thread_id))
    _t = get_thread(thread_id)
    # L'interface a besoin de savoir tout de suite si le fil est fantôme :
    # elle l'annonce, et n'a pas à poser une seconde question au serveur.
    if isinstance(_t, dict):
        _t = dict(_t)
        _t['ghost'] = bool(req.ghost)
    return _t

@app.get("/api/threads/{thread_id}")
async def get_one_thread(thread_id: str):
    t = get_thread(thread_id)
    if not t:
        raise HTTPException(404, "Fil introuvable.")
    return t

@app.post("/api/threads/{thread_id}/memorize")
async def memorize_thread_route(thread_id: str):
    """Déclenche une passe mémoire silencieuse sur un fil — appelée avant fermeture ou suppression."""
    from core.hub import memorize_thread, load_settings
    settings = load_settings()
    provider = settings.get('provider', '')
    api_keys = settings.get('api_keys', {})
    if not provider or not api_keys.get(provider):
        return {"status": "skipped", "reason": "no provider"}
    try:
        count = await memorize_thread(thread_id, settings)
        return {"status": "ok", "saved": count}
    except Exception as e:
        print(f"[MAIN] ⚠️ Erreur memorize_thread : {e}")
        return {"status": "error"}

@app.delete("/api/threads/{thread_id}")
async def remove_thread(thread_id: str):
    delete_thread(thread_id)
    set_setting(f'session_bilan_{thread_id}', '')
    set_setting('ghost_threads', _remove_from_ghost_list(thread_id))
    _clear_ghost_session(thread_id)
    return {"status": "ok"}

def _add_to_ghost_list(thread_id: str) -> str:
    """Ajoute un thread_id à ghost_threads, sans doublon ni perte des autres."""
    raw = get_setting('ghost_threads', '[]')
    try:
        ghost_list = json.loads(raw)
        if not isinstance(ghost_list, list):
            ghost_list = []
    except Exception:
        # Une liste illisible ne doit pas empêcher d'honorer la demande :
        # mieux vaut repartir d'une liste vide que de ne rien protéger.
        ghost_list = []
    if thread_id not in ghost_list:
        ghost_list.append(thread_id)
    return json.dumps(ghost_list)

def _remove_from_ghost_list(thread_id: str) -> str:
    """Retire un thread_id de la liste ghost_threads lors de sa suppression."""
    raw = get_setting('ghost_threads', '[]')
    try:
        ghost_list = json.loads(raw)
        ghost_list = [t for t in ghost_list if t != thread_id]
        return json.dumps(ghost_list)
    except Exception:
        return '[]'

@app.patch("/api/threads/{thread_id}")
async def rename_thread(thread_id: str, req: ThreadRename):
    if req.name is not None:
        update_thread_name(thread_id, req.name)
    if req.tags is not None:
        update_thread_tags(thread_id, req.tags)
    return {"status": "ok"}


# ══════════════════════════════════════════
# MODE AGENT PAR CONVERSATION
# ══════════════════════════════════════════

@app.get("/api/threads/{thread_id}/agent_mode")
async def get_agent_mode(thread_id: str):
    from core.database import get_thread_agent_mode
    return {"agent_mode": get_thread_agent_mode(thread_id)}

class AgentModeReq(BaseModel):
    mode: str = ""

@app.post("/api/threads/{thread_id}/agent_mode")
async def set_agent_mode(thread_id: str, req: AgentModeReq):
    from core.database import set_thread_agent_mode
    allowed = {"", "coanimm"}
    if req.mode not in allowed:
        raise HTTPException(400, f"Mode invalide : {req.mode}")
    set_thread_agent_mode(thread_id, req.mode)
    return {"status": "ok", "agent_mode": req.mode}

# ══════════════════════════════════════════
# MESSAGES
# ══════════════════════════════════════════

@app.get("/api/threads/{thread_id}/messages")
async def list_messages(thread_id: str):
    # Tout le fil : l'écran ne doit rien perdre d'une longue conversation.
    return get_messages(thread_id, limit=10000)

@app.post("/api/threads/{thread_id}/messages")
async def save_message(thread_id: str, req: MessageCreate):
    add_message(thread_id, req.role, req.content)
    return {"status": "ok"}


@app.get("/api/threads/{thread_id}/carnet")
async def get_thread_carnet(thread_id: str):
    """Retourne les notes du carnet de bord pour un fil donné."""
    from core.database import get_carnet_notes
    return get_carnet_notes(thread_id)


@app.get("/api/threads/{thread_id}/export")
async def export_thread_markdown(thread_id: str):
    """Exporte un fil (ou onglet) en Markdown téléchargeable."""
    from fastapi import Response
    thread = get_thread(thread_id)
    if not thread:
        raise HTTPException(404, "Fil introuvable.")
    messages = get_messages(thread_id, limit=10000)

    titre = thread.get('name') or 'Conversation NIMM'
    lignes = [f"# {titre}", "", f"_Exporté le {datetime.now().strftime('%d/%m/%Y à %H:%M')}_", ""]
    role_labels = {"user": "**Vous**", "assistant": "**NIMM**"}
    for m in messages:
        label = role_labels.get(m['role'], f"**{m['role']}**")
        lignes.append(f"{label} :")
        lignes.append("")
        lignes.append(m['content'] or "")
        lignes.append("")
        lignes.append("---")
        lignes.append("")
    contenu = "\n".join(lignes)

    nom_fichier = re.sub(r'[^\w\-éèàâêîôûüçÉÈÀÂÊÎÔÛÜÇ ]', '', titre).strip() or 'conversation'
    return Response(
        content=contenu,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nom_fichier}.md"'}
    )


# ══════════════════════════════════════════
# ONGLETS (TABS)
# Les onglets sont des threads enfants.
# ══════════════════════════════════════════

@app.get("/api/threads/{thread_id}/tabs")
async def list_tabs(thread_id: str):
    all_threads = get_threads()
    # Les onglets ont leur parent_id dans le champ mode (convention : "tab:{parent_id}")
    tabs = [
        t for t in all_threads
        if t.get('mode', '').startswith(f'tab:{thread_id}')
    ]
    return tabs

@app.post("/api/threads/{thread_id}/tabs")
async def create_tab(thread_id: str, req: TabCreate):
    tab_id = str(uuid.uuid4())
    create_thread(tab_id, req.name, f'tab:{thread_id}')
    return get_thread(tab_id)

@app.post("/api/threads/{thread_id}/title")
async def generate_title(thread_id: str, req: dict = Body(default={})):
    """Genere un titre court pour un onglet et le met a jour en base."""
    from core.hub import generate_tab_title
    content = req.get('content', '')
    if not content:
        raise HTTPException(400, "Contenu requis.")
    title = await generate_tab_title(content)
    if not title.strip():
        # Le LLM a renvoyé un titre vide : on NE remplace PAS le nom actuel du
        # fil (le placeholder '💬 Nouveau fil' reste visible) plutôt que
        # d'écraser avec une chaîne vide, ce qui rendait le fil invisible dans
        # la sidebar. Le prochain message retentera la génération.
        print(f"[HUB] ⚠️ Titre vide reçu pour le fil {thread_id} — nom conservé.")
        return {"name": ""}
    update_thread_name(thread_id, title)
    return {"name": title}

@app.post("/api/threads/{thread_id}/synthesize")
async def synthesize_tab(thread_id: str):
    """Genere une synthese courte du contenu d'un onglet. Ne stocke rien."""
    from core.hub import generate_tab_synthesis
    result = await generate_tab_synthesis(thread_id)
    if not result:
        raise HTTPException(500, "Impossible de generer la synthese.")
    return result

@app.post("/api/threads/{thread_id}/mode")
async def set_thread_mode(thread_id: str, mode: str):
    from core.database import get_conn
    conn = get_conn()
    conn.execute('UPDATE threads SET mode = ? WHERE thread_id = ?', (mode, thread_id))
    conn.commit()
    conn.close()
    return {"status": "ok"}


class ThreadMask(BaseModel):
    mask_id: str = ''
    personality_mode: str = 'mask'

@app.post("/api/threads/{thread_id}/mask")
async def set_thread_mask_route(thread_id: str, req: ThreadMask):
    """Change le masque d'un fil EXISTANT.

    Le masque était figé à la création du fil ; il devient modifiable, parce que
    l'interface propose « avec qui tu veux parler » près de la zone de saisie.
    Les messages suivants utilisent le nouveau masque (load_settings lit le fil).
    """
    if not get_thread(thread_id):
        raise HTTPException(404, "Fil introuvable.")
    mode = 'potards' if req.personality_mode == 'potards' else 'mask'
    set_thread_mask(thread_id, req.mask_id if mode == 'mask' else '', mode)
    return {"status": "ok", "mask_id": req.mask_id, "personality_mode": mode}


# ══════════════════════════════════════════
# MODE FANTÔME — désactive la mémoire par fil
# ══════════════════════════════════════════

@app.get("/api/threads/{thread_id}/ghost")
async def get_ghost_mode(thread_id: str):
    """État du mode confidentiel — liste ghost_threads OU masque déclarant ghost: true."""
    from core.hub import _is_ghost_thread
    try:
        return {"ghost": _is_ghost_thread(thread_id)}
    except Exception:
        import json as _j
        raw = get_setting('ghost_threads', '[]')
        try:
            ghosts = _j.loads(raw)
        except Exception:
            ghosts = []
        return {"ghost": thread_id in ghosts}

@app.post("/api/threads/{thread_id}/ghost")
async def toggle_ghost_mode(thread_id: str):
    import json as _j
    # Masque imposant le mode confidentiel (ghost: true) → impossible à désactiver
    try:
        from core.database import get_thread
        from core.hub import load_mask
        _row = get_thread(thread_id)
        _mask_id = (_row or {}).get('mask_id', '')
        if _mask_id and load_mask(_mask_id).get('ghost'):
            return {"ghost": True}
    except Exception:
        pass
    raw = get_setting('ghost_threads', '[]')
    try:
        ghosts = set(_j.loads(raw))
    except Exception:
        ghosts = set()
    if thread_id in ghosts:
        ghosts.discard(thread_id)
        active = False
    else:
        ghosts.add(thread_id)
        active = True
    set_setting('ghost_threads', _j.dumps(list(ghosts)))
    return {"ghost": active}


# ══════════════════════════════════════════
# MÉMOIRE
# ══════════════════════════════════════════

@app.get("/api/memory/triplets")
async def memory_triplets():
    memories = get_all_memory()
    from modules.memory import sujets_relies, _normalize, is_locked
    relies = sujets_relies(memories)
    # Formater pour le frontend
    result = []
    for m in memories:
        sujet = m.get('sujet', '')
        result.append({
            'key':           m.get('key'),
            'type_mem':      m.get('type', 'trait').upper(),
            'sujet':         sujet,
            'predicat':      m.get('predicat', ''),
            'valeur':        m.get('valeur', ''),
            'categorie':     m.get('categorie', 'quotidien'),
            'profondeur':    m.get('profondeur', 3),
            'type_temporal': m.get('type_temporal', 'persistant'),
            'confiance':     m.get('confiance', 1.0),
            'poids':         m.get('poids', 1.0),
            'memoire_type':  m.get('memoire_type', 'identite'),
            'relie':         _normalize(sujet) in relies,
            'locked':        is_locked(m.get('key')),
        })
    return result

@app.put("/api/memory/{key}")
async def edit_memory(key: str, req: MemoryEdit):
    update_memory_value(key, req.valeur)
    from modules.memory import lock_memory
    lock_memory(key)
    return {"status": "ok"}

@app.post("/api/memory/{key}/lock")
async def lock_memory_route(key: str):
    from modules.memory import lock_memory
    lock_memory(key)
    return {"status": "ok", "locked": True}

@app.post("/api/memory/{key}/unlock")
async def unlock_memory_route(key: str):
    from modules.memory import unlock_memory
    unlock_memory(key)
    return {"status": "ok", "locked": False}

@app.post("/api/memory/audit")
async def audit_memory_route():
    """Lance l'audit memoire -- retourne {count, message}."""
    from core.hub import audit_memory
    return await audit_memory()


@app.post("/api/memory/clean")
async def clean_memory():
    """Déduplique la mémoire : fusionne les triplets sujet+predicat identiques."""
    from core.database import get_all_memory, save_memory, delete_memory
    memories = get_all_memory()
    groups = {}
    for m in memories:
        k = (m.get('sujet','').lower().strip(), m.get('predicat','').lower().strip())
        if k not in groups:
            groups[k] = []
        groups[k].append(m)

    merged = 0
    for k, group in groups.items():
        if len(group) < 2:
            continue
        # Garder celui avec le poids le plus élevé
        group.sort(key=lambda x: float(x.get('poids', 0)), reverse=True)
        keeper = dict(group[0])
        keeper['repetitions'] = sum(int(m.get('repetitions', 0)) for m in group)
        keeper['poids'] = min(float(keeper['poids']), 5.0)
        # Supprimer tous les doublons
        for m in group[1:]:
            delete_memory(m['key'])
        # Sauvegarder le survivant mis à jour
        save_memory(keeper)
        merged += len(group) - 1

    return {"merged": merged}


@app.delete("/api/memory/{key}")
async def remove_memory(key: str):
    """Supprime un souvenir. Le triplet entre dans la liste d'oubli : le worker
    mémoire (qui relit les 80 derniers messages d'un fil) ne le réapprend plus
    depuis une vieille conversation, et sa réciproque est oubliée avec lui."""
    from modules.memory import oublier_triplet
    for m in (get_all_memory() or []):
        if m.get('key') == key:
            oublier_triplet(m.get('sujet', ''), m.get('predicat', ''),
                            m.get('objet', '') or m.get('valeur', ''))
            break
    delete_memory(key)
    return {"status": "ok"}


@app.get("/api/memory/index-theme")
async def memory_index_theme():
    """Retourne l'index thématique de la mémoire."""
    from core.database import get_memory_index_by_theme
    return get_memory_index_by_theme()

@app.get("/api/anecdotes")
async def list_anecdotes():
    """Retourne toutes les anecdotes."""
    from core.database import get_all_anecdotes
    return get_all_anecdotes()

@app.delete("/api/anecdotes/{anecdote_id}")
async def remove_anecdote(anecdote_id: int):
    from core.database import delete_anecdote
    delete_anecdote(anecdote_id)
    return {"status": "ok"}

@app.delete("/api/threads/{thread_id}/carnet/{note_number}")
async def remove_carnet_note(thread_id: str, note_number: int):
    from core.database import delete_carnet_note
    delete_carnet_note(thread_id, note_number)
    return {"status": "ok"}

@app.delete("/api/memory/all")
async def clear_all_memory_route():
    """Vide toute la memoire + rebuild FTS5."""
    from core.database import clear_all_memory
    clear_all_memory()
    return {"status": "ok"}


# ══════════════════════════════════════════
# ENRICHISSEMENT WEB (ingestion → zone de référence)
# ══════════════════════════════════════════
class EnrichText(BaseModel):
    titre: str = ""
    texte: str

class EnrichUrl(BaseModel):
    url: str

@app.get("/api/enrich/list")
async def enrich_list():
    from modules.enrichissement import list_references
    return list_references()

@app.post("/api/enrich/text")
async def enrich_text(req: EnrichText):
    import asyncio, functools, contextvars
    from modules.enrichissement import ingest_text
    fn = functools.partial(ingest_text, req.titre, req.texte, source="texte")
    ctx = contextvars.copy_context()  # propage le contexte utilisateur au thread
    return await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(fn))

@app.post("/api/enrich/url")
async def enrich_url(req: EnrichUrl):
    """Scrape + ingère une URL. Le réseau est bloquant → exécuté dans un thread."""
    import asyncio, functools, contextvars
    from modules.enrichissement import ingest_url
    fn = functools.partial(ingest_url, req.url)
    ctx = contextvars.copy_context()  # propage le contexte utilisateur au thread
    return await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(fn))

@app.delete("/api/enrich/{ref_id}")
async def enrich_delete(ref_id: int):
    from core.database import delete_web_reference
    return {"ok": delete_web_reference(ref_id)}

@app.post("/api/enrich/file")
async def enrich_file(file: UploadFile = File(...), force_ocr: bool = Form(False)):
    """Ingère un fichier joint (PDF, .docx, .rtf, .odt, .epub, .html, image, texte).
    PDF image / image → OCR. `force_ocr` court-circuite l'extraction de texte des PDF.
    Traitement bloquant (lecture, OCR) → exécuté dans un thread."""
    import os, tempfile, asyncio, functools, contextvars
    from modules.enrichissement import ingest_file, mistral_key_from_settings
    from core.hub import load_settings
    data = await file.read()
    settings = load_settings()
    # En mode local, on force l'OCR local (Tesseract) : on n'envoie pas la clé Mistral.
    mistral_key = mistral_key_from_settings(settings)
    suffix = os.path.splitext(file.filename or '')[1]
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.write(data)
    tmp.close()
    try:
        fn = functools.partial(ingest_file, tmp.name, file.filename,
                               mistral_key=mistral_key, force_ocr=force_ocr)
        ctx = contextvars.copy_context()  # propage le contexte utilisateur au thread
        return await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(fn))
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


# ══════════════════════════════════════════
# SETTINGS
# ══════════════════════════════════════════

@app.get("/api/settings/provider")
async def get_provider():
    return {"provider": get_setting('provider', 'anthropic')}

@app.post("/api/settings/provider")
async def set_provider(req: ProviderSetting):
    set_setting('provider', req.provider)
    return {"status": "ok"}

@app.get("/api/settings/mask")
async def get_mask():
    return {"mask_id": get_setting('mask_id', 'lia')}

@app.post("/api/settings/mask")
async def set_mask(req: MaskSetting):
    set_setting('mask_id', req.mask_id)
    return {"status": "ok"}

@app.get("/api/settings/model")
async def get_model_setting():
    return {"model": get_setting('chat_model', '')}

@app.post("/api/settings/model")
async def set_model_setting(req: ModelSetting):
    set_setting('chat_model', req.model)
    return {"status": "ok"}

@app.get("/api/settings/vision-provider")
async def get_vision_provider():
    return {"provider": get_setting('vision_provider', 'anthropic')}

@app.post("/api/settings/vision-provider")
async def set_vision_provider(req: VisionProviderSetting):
    set_setting('vision_provider', req.provider)
    return {"status": "ok"}

@app.get("/api/settings/routing")
async def get_routing():
    from core.hub import _load_provider_routing
    return _load_provider_routing()

@app.post("/api/settings/routing")
async def save_routing(req: RoutingSetting):
    # Lire l'existant
    raw = get_setting('provider_routing', '{}')
    try:
        current = json.loads(raw)
    except Exception:
        current = {}
    # Fusionner uniquement les champs fournis
    updates = req.dict(exclude_none=True)
    # Les tâches fixées par la politique de l'administrateur ne se changent pas
    # depuis un profil : on les écarte et on le DIT, plutôt que d'enregistrer un
    # réglage qui serait ignoré à l'usage.
    refusees = []
    import core.database as _db
    if not _db.is_current_user_admin():
        politique = _db.get_politique_routing()
        refusees = sorted([k for k in updates if k in politique])
        updates = {k: v for k, v in updates.items() if k not in politique}
    current.update(updates)
    set_setting('provider_routing', json.dumps(current))
    # Rétrocompat : sync les clés individuelles
    if 'chat'   in updates: set_setting('provider',        updates['chat'])
    if 'vision' in updates: set_setting('vision_provider', updates['vision'])
    if 'image'  in updates: set_setting('image_provider',  updates['image'])
    return {"status": "ok", "routing": current, "refusees": refusees}


# ─────────── MODERATION ───────────

class ModerationSettingReq(BaseModel):
    enabled: bool = False
    categories: dict = {}

@app.get("/api/settings/moderation")
async def get_moderation_setting():
    import json as _j
    raw_cfg = get_setting('moderation_config', '{}')
    try:
        cfg = _j.loads(raw_cfg)
    except Exception:
        cfg = {}
    return {'enabled': cfg.get('enabled', False), 'categories': cfg.get('categories', {})}

@app.post("/api/settings/moderation")
async def save_moderation_setting(req: ModerationSettingReq):
    import json as _j
    cfg = {'enabled': req.enabled, 'categories': req.categories}
    set_setting('moderation_config', _j.dumps(cfg))
    return {'status': 'ok'}

class PresetSaveRequest(BaseModel):
    name: str

@app.get("/api/presets")
async def get_presets():
    """Liste les préréglages enregistrés (nom -> config + date)."""
    return {"presets": list_presets()}

@app.post("/api/presets")
async def post_preset(req: PresetSaveRequest):
    """Enregistre (ou remplace) un preset à partir des réglages actuels."""
    name = (req.name or '').strip()
    if not name:
        raise HTTPException(400, "Nom de préréglage requis.")
    config = save_preset(name)
    return {"status": "ok", "name": name, "config": config}

@app.delete("/api/presets/{name}")
async def delete_preset_route(name: str):
    delete_preset(name)
    return {"status": "ok"}

@app.post("/api/presets/{name}/apply")
async def apply_preset_route(name: str):
    """Réapplique un preset enregistré aux réglages courants."""
    config = apply_preset(name)
    if config is None:
        raise HTTPException(404, "Préréglage introuvable.")
    return {"status": "ok", "config": config}

class PromptSaveRequest(BaseModel):
    id: Optional[str] = None
    label: str
    text: str
    type: Optional[str] = 'prompt'
    meta: Optional[dict] = None

@app.get("/api/prompts")
async def get_prompts(type: Optional[str] = None):
    """Liste les éléments de la Promptothèque (prompts, gabarits, scripts, tâches agent).
    Filtre optionnel par type via ?type=..."""
    return {"prompts": list_prompts(type)}

@app.post("/api/prompts")
async def post_prompt(req: PromptSaveRequest):
    """Enregistre (ou met à jour) un élément de la Promptothèque."""
    label = (req.label or '').strip()
    text = (req.text or '').strip()
    if not label or not text:
        raise HTTPException(400, "Libellé et texte requis.")
    type_ = (req.type or 'prompt').strip() or 'prompt'
    if type_ not in ('prompt', 'gabarit', 'script', 'tache_agent'):
        raise HTTPException(400, "Type invalide (prompt, gabarit, script ou tache_agent).")
    prompt = save_prompt(req.id, label, text, type_, req.meta)
    return {"status": "ok", "prompt": prompt}

@app.delete("/api/prompts/{prompt_id}")
async def delete_prompt_route(prompt_id: str):
    delete_prompt(prompt_id)
    return {"status": "ok"}


# ══════════════════════════════════════════
# COANIMM — agent d'exécution
# ══════════════════════════════════════════

def _ephemeral_scope(scope):
    """Sécurité (anti auto-grant RCE) : aucune permission d'exécution n'est
    rendue durable via les routes d'exécution. Tout 'project'/'always' reçu dans
    la requête est ramené à 'once' (exécute maintenant, ne persiste rien). Les
    accords durables par identité seront gérés à part, après cartographie."""
    return 'once' if scope in ('project', 'always') else scope


class CoanimmRunScriptRequest(BaseModel):
    script_id: str
    args: Optional[List[str]] = None
    thread_id: Optional[str] = None
    confirm_scope: Optional[str] = None  # 'once' | 'project' | 'always'

@app.post("/api/coanimm/run_script")
async def coanimm_run_script(req: CoanimmRunScriptRequest):
    """Exécute un script de la Promptothèque (type='script') dans le bac à sable
    CoaNIMM. Renvoie 'permission_required' si l'utilisateur doit d'abord accorder
    l'exécution (une fois / pour ce fil / toujours)."""
    from modules.coanimm import run_script_agentique
    if req.confirm_scope not in (None, 'once', 'project', 'always'):
        raise HTTPException(400, "confirm_scope invalide (once, project ou always).")
    return await run_script_agentique(req.script_id, req.args, req.thread_id,
                                      _ephemeral_scope(req.confirm_scope))

class CoanimmPlanRequest(BaseModel):
    consigne: str
    thread_id: Optional[str] = None
    override_provider: Optional[str] = None
    selected_bond_id: Optional[str] = None

@app.post("/api/coanimm/plan")
async def coanimm_plan(req: CoanimmPlanRequest):
    """Génère un plan en langage naturel (sans code) pour validation par l'utilisateur."""
    from modules.coanimm import generate_plan
    if not req.consigne.strip():
        return {'status': 'error', 'message': 'La consigne est vide.'}
    try:
        result = await generate_plan(req.consigne, req.thread_id,
                                     provider_override=req.override_provider,
                                     selected_bond_id=req.selected_bond_id)
        return {'status': 'ok', 'plan': result['plan'], 'needs_explore': result['needs_explore']}
    except Exception as e:
        detail = str(e) or type(e).__name__
        return {'status': 'error', 'message': f"Erreur lors de la planification : {detail}"}

class CoanimmExploreRequest(BaseModel):
    consigne: str
    thread_id: Optional[str] = None
    confirm_scope: Optional[str] = None

@app.post("/api/coanimm/explore")
async def coanimm_explore(req: CoanimmExploreRequest):
    """Génère et exécute un script d'exploration (lecture seule) du disque."""
    from modules.coanimm import explore_directory
    if req.confirm_scope not in (None, 'once', 'project', 'always'):
        raise HTTPException(400, "confirm_scope invalide.")
    return await explore_directory(req.consigne, req.thread_id, _ephemeral_scope(req.confirm_scope))

class CoanimmGenerateRequest(BaseModel):
    consigne: str
    thread_id: Optional[str] = None
    confirm_scope: Optional[str] = None
    selected_bond_id: Optional[str] = None

@app.post("/api/coanimm/generate_and_run")
async def coanimm_generate_and_run(req: CoanimmGenerateRequest):
    """Génère un script Python à partir d'une consigne puis l'exécute dans le bac à sable."""
    from modules.coanimm import run_generated
    if req.confirm_scope not in (None, 'once', 'project', 'always'):
        raise HTTPException(400, "confirm_scope invalide.")
    return await run_generated(req.consigne, req.thread_id, _ephemeral_scope(req.confirm_scope),
                               selected_bond_id=req.selected_bond_id)

class CoanimmGenerateOnlyRequest(BaseModel):
    consigne: str
    thread_id: Optional[str] = None
    explore_stdout: Optional[str] = None   # résultat d'exploration éventuel
    override_provider: Optional[str] = None
    selected_bond_id: Optional[str] = None

@app.post("/api/coanimm/generate")
async def coanimm_generate(req: CoanimmGenerateOnlyRequest):
    """Génère un script Python à partir d'une consigne (sans l'exécuter)."""
    from modules.coanimm import generate_code, _analyze_code_risks
    consigne = req.consigne
    if req.explore_stdout:
        consigne = f"{req.consigne}\n\n[Résultat d'exploration]\n{req.explore_stdout}"
    # Injection du bond sélectionné explicitement
    if req.selected_bond_id:
        from core.database import list_prompts
        from modules.coanimm import _skill_to_text
        _all = list_prompts('skill')
        _sk = (_all or {}).get(req.selected_bond_id)
        if _sk:
            consigne = (
                f"[BOND SÉLECTIONNÉ PAR L'UTILISATEUR — applique impérativement cette méthode]\n"
                f"{_skill_to_text(_sk)}\n\n[CONSIGNE]\n{consigne}"
            )
    try:
        code = await generate_code(consigne, req.thread_id,
                                  provider_override=req.override_provider)
        risks = _analyze_code_risks(code)
        return {'status': 'ok', 'code': code, 'risks': risks}
    except Exception as e:
        import traceback
        detail = traceback.format_exc()
        print('[COANIMM][ERREUR]', detail)
        return JSONResponse({'status': 'error',
                             'message': str(e),
                             'detail': ''})  # derniers 800 car. du traceback

class CoanimmRunCodeDirectRequest(BaseModel):
    code: str
    thread_id: Optional[str] = None
    confirm_scope: Optional[str] = None  # 'once' | 'project' | 'always'
    allow_risky: Optional[bool] = False  # l'utilisateur a confirmé une capacité à risque (subprocess/réseau)
    once_caps: Optional[list] = None  # capacités accordées POUR CE LANCEMENT seulement (non persistées)

@app.post("/api/coanimm/run_code_direct")
async def coanimm_run_code_direct(req: CoanimmRunCodeDirectRequest):
    """Exécute du code Python brut (modifié par l'utilisateur) dans le bac à sable."""
    from modules.coanimm import execute_code, GENERATED_ACTION
    import core.database as _db
    if not req.code.strip():
        return {'status': 'error', 'message': 'Le code est vide.'}
    scope = _ephemeral_scope(req.confirm_scope)  # anti auto-grant RCE : pas de persistance via exécution
    if scope is None and not _db.agent_permission_granted(GENERATED_ACTION, req.thread_id):
        return {'status': 'permission_required', 'action': GENERATED_ACTION,
                'label': "exécuter le code Python"}
    return execute_code(req.code, req.thread_id)


class CoanimmGenerateImageRequest(BaseModel):
    prompt: str
    thread_id: Optional[str] = None


@app.post("/api/coanimm/mistral_code_interpreter")
async def coanimm_mistral_code_interpreter(req: CoanimmGenerateRequest):
    """
    Mode cloud : envoie la consigne a Mistral avec l'outil code_interpreter.
    Retourne le code genere, la sortie d'execution et les fichiers produits.
    """
    import httpx as _hx, json as _j
    try:
        from core.database import get_api_keys_effectives as _gak
        _mkey = (_gak().get('mistral') or '').strip()
    except Exception:
        _mkey = ''
    if not _mkey:
        raise HTTPException(400, "Cle API Mistral non configuree.")

    _system = (
        "Tu es un assistant expert en Python et en analyse de donnees. "
        "Utilise l'outil code_interpreter pour executer du code Python directement. "
        "Renvoie toujours le code que tu executes, le resultat et toute visualisation produite."
    )
    _payload = {
        "model": "mistral-large-latest",
        "messages": [
            {"role": "system", "content": _system},
            {"role": "user",   "content": req.task or req.prompt or ''}
        ],
        "tools": [{"type": "code_interpreter"}],
        "tool_choice": "auto"
    }
    async with _hx.AsyncClient(timeout=120) as client:
        _r = await client.post(
            "https://api.mistral.ai/v1/agents/completions",
            headers={"Authorization": f"Bearer {_mkey}", "Content-Type": "application/json"},
            json=_payload
        )
        if _r.status_code != 200:
            # Fallback : /v1/chat/completions (si agents non dispo)
            _r2 = await client.post(
                "https://api.mistral.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {_mkey}", "Content-Type": "application/json"},
                json=_payload
            )
            if _r2.status_code != 200:
                raise HTTPException(_r2.status_code, f"Erreur Mistral Code Interpreter : {_r2.text[:300]}")
            _res = _r2.json()
        else:
            _res = _r.json()

    _msg     = (_res.get('choices') or [{}])[0].get('message', {})
    _content = _msg.get('content') or ''
    _code_blocks = []
    _outputs     = []
    _files       = []

    for _item in (_msg.get('tool_calls') or []):
        if _item.get('type') == 'function' and _item.get('function', {}).get('name') == 'code_interpreter':
            try:
                _args = _j.loads(_item['function']['arguments'])
                _code_blocks.append(_args.get('code', ''))
            except Exception:
                pass

    for _tc in (_res.get('choices') or [{}])[0:]:
        for _msg2 in (_res.get('messages') or []):
            for _part in (_msg2.get('content') or []):
                if isinstance(_part, dict):
                    if _part.get('type') == 'tool_result':
                        _outputs.append(_part.get('content') or '')
                    if _part.get('type') == 'image_url':
                        _files.append({'type': 'image', 'url': _part.get('image_url', {}).get('url', '')})

    return {
        "text":   _content,
        "code":   '\n\n'.join(_code_blocks),
        "output": '\n'.join(str(o) for o in _outputs),
        "files":  _files,
        "model":  "mistral-large-latest",
        "provider": "mistral_cloud"
    }


@app.get("/api/coanimm/test_stream")
async def coanimm_test_stream():
    """Endpoint de diagnostic : stream 5 lignes de test."""
    from fastapi.responses import StreamingResponse as SR
    import asyncio, json
    async def gen():
        for i in range(1, 6):
            yield f"data: {json.dumps({'type': 'line', 'text': f'Ligne de test {i}/5'})}\n\n"
            await asyncio.sleep(0.3)
        yield f"data: {json.dumps({'type': 'done', 'returncode': 0, 'files_list': []})}\n\n"
    return SR(gen(), media_type="text/event-stream",
              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


_COANIMM_RUNS = {}  # thread_id -> process CoaNIMM en cours (pour annulation)

@app.post("/api/coanimm/run_code_stream")
async def coanimm_run_code_stream(req: CoanimmRunCodeDirectRequest):
    """Exécute du code Python et diffuse la sortie ligne par ligne (SSE)."""
    from fastapi.responses import StreamingResponse as SR
    from modules.coanimm import (GENERATED_ACTION, _workspace_dir, _build_prologue,
                                  _check_syntax, _scan_new_files, _route_new_files,
                                  TIMEOUT_SECONDS)
    import asyncio, tempfile, sys, os
    import core.database as _db

    if not req.code.strip():
        return JSONResponse({"status": "error", "message": "Le code est vide."})
    scope = _ephemeral_scope(req.confirm_scope)  # anti auto-grant RCE : pas de persistance via exécution
    if scope is None and not _db.agent_permission_granted(GENERATED_ACTION, req.thread_id):
        return JSONResponse({"status": "permission_required", "action": GENERATED_ACTION,
                             "label": "exécuter le code Python"})

    syntax_err = _check_syntax(req.code)
    if syntax_err:
        return JSONResponse({"status": "error", "message": syntax_err})

    from modules.coanimm_safety import classify_for_execution, build_guard_prologue, capabilities_of, CAPABILITY_LABELS
    _risks = classify_for_execution(req.code)
    _all_caps = sorted(capabilities_of(req.code))
    _caps_labels = [CAPABILITY_LABELS.get(c, c) for c in _all_caps]
    if _risks["blocked"]:
        try:
            _db.add_coanimm_security_log({"status": "bloqué", "capabilities": _caps_labels,
                "reasons": [r["message"] for r in _risks["blocked"]]})
        except Exception:
            pass
        return JSONResponse({"status": "error",
            "message": "Exécution refusée pour sécurité : ce script " + " ; ".join(r["message"] for r in _risks["blocked"]) + ".",
            "blocked": _risks["blocked"]})
    # Capacités déjà accordées durablement -> on ne redemande pas (rétro-compatible :
    # si rien n'est accordé, _missing == _caps et le comportement reste identique).
    _caps_needing = set(capabilities_of(req.code)) & {"reseau", "programme", "email"}
    _granted_caps = set(_db.list_coanimm_capabilities())
    _once_caps = set(getattr(req, "once_caps", None) or []) & {"reseau", "programme", "email"}
    _effective_caps = _granted_caps | _once_caps  # durables + « pour cette fois »
    _missing_caps = _caps_needing - _effective_caps
    if _risks["needs_confirmation"] and not getattr(req, "allow_risky", False) and _missing_caps:
        return JSONResponse({"status": "confirmation_required",
            "reasons": _risks["needs_confirmation"],
            "missing_capabilities": sorted(_missing_caps),
            "message": "Ce script " + " ; ".join(r["message"] for r in _risks["needs_confirmation"]) + ". Confirmer l'exécution ?"})

    workdir = _workspace_dir(req.thread_id)
    os.makedirs(workdir, exist_ok=True)
    prologue = _build_prologue(req.thread_id, workdir)
    _allowed = _db.list_coanimm_paths()
    _risque_accepte = bool(getattr(req, "allow_risky", False))
    guard = build_guard_prologue(_allowed,
                                 allow_network=(_risque_accepte or ("reseau" in _effective_caps)),
                                 allow_programs=(_risque_accepte or ("programme" in _effective_caps)))
    full_code = guard + "\n" + ((prologue + "\n" + req.code) if prologue else req.code)
    if not _db.code_autorise():
        raise HTTPException(403, _db.MESSAGE_CODE_RESERVE)
    before = set(os.listdir(workdir)) if os.path.isdir(workdir) else set()

    fd, script_path = tempfile.mkstemp(suffix=".py", dir=workdir)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(full_code)

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8:replace"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"  # le garde-fou bloquerait les .pyc

    async def stream_exec():
        proc = None
        _run_key = req.thread_id or "_global"
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-u", script_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,  # mélanger stderr dans stdout
                cwd=workdir,
                env=env,
            )
            _COANIMM_RUNS[_run_key] = proc
            collected_lines = []
            interaction_question = None
            async def _read_and_stream():
                nonlocal interaction_question
                async for raw_line in proc.stdout:
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\n")
                    collected_lines.append(line)
                    if line.startswith("__NIMM_DEMANDE__:"):
                        interaction_question = line[len("__NIMM_DEMANDE__:"):].strip()
                    yield f"data: {json.dumps({'type': 'line', 'text': line})}\n\n"
                await proc.wait()
            timed_out = False
            try:
                async for chunk in _read_and_stream():
                    yield chunk
                # wait_for pour le timeout global
                await asyncio.wait_for(proc.wait(), timeout=TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                timed_out = True
                try: proc.kill()
                except Exception: pass
                yield f"data: {json.dumps({'type': 'error', 'message': f'Délai dépassé ({TIMEOUT_SECONDS}s). Le script a été interrompu.'})}\n\n"
            if timed_out: return

            new_files = _scan_new_files(workdir, before)
            files_info, files_list = _route_new_files(new_files, req.thread_id)
            _n = len(files_list)
            if proc.returncode == 0:
                if _n:
                    _noms = ", ".join(f['filename'] for f in files_list)
                    _summary = f"Terminé. {_n} fichier{'s' if _n > 1 else ''} produit{'s' if _n > 1 else ''} : {_noms}."
                else:
                    _summary = "Terminé sans erreur. Aucun fichier produit."
            else:
                _last = ""
                for _ln in reversed(collected_lines):
                    if _ln.strip():
                        _last = _ln.strip(); break
                _summary = f"Terminé avec une erreur (code {proc.returncode})."
                if _last:
                    _summary += " Dernier message : " + _last[:200]
            try:
                _db.add_coanimm_security_log({
                    'status': 'ok' if proc.returncode == 0 else 'erreur',
                    'returncode': proc.returncode,
                    'capabilities': _caps_labels,
                    'network': ('reseau' in _effective_caps),
                    'folders': (_allowed if 'ecriture' in _all_caps else []),
                    'files': [f.get('filename', '') for f in files_list],
                })
            except Exception:
                pass
            done_payload = {'type': 'done', 'returncode': proc.returncode, 'files_list': files_list, 'summary': _summary}
            if interaction_question:
                done_payload['interaction_needed'] = {
                    'question': interaction_question,
                    'output_so_far': '\n'.join(collected_lines),
                }
            yield f"data: {json.dumps(done_payload)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        finally:
            try:
                if proc is not None and proc.returncode is None:
                    proc.kill()
            except Exception:
                pass
            _COANIMM_RUNS.pop(_run_key, None)
            try:
                os.unlink(script_path)
            except Exception:
                pass

    return SR(stream_exec(), media_type="text/event-stream",
              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

class CoanimmCancelRequest(BaseModel):
    thread_id: Optional[str] = None

@app.post("/api/coanimm/cancel")
async def coanimm_cancel(req: CoanimmCancelRequest):
    """Tue le script CoaNIMM en cours d'exécution pour ce fil, s'il y en a un."""
    key = req.thread_id or "_global"
    proc = _COANIMM_RUNS.get(key)
    if proc is None:
        return {"status": "ok", "cancelled": False, "message": "Aucun script en cours."}
    try:
        proc.kill()
    except Exception as ex:
        return {"status": "error", "message": str(ex)}
    return {"status": "ok", "cancelled": True}


class CoanimmContinueRequest(BaseModel):
    thread_id: Optional[str] = None
    consigne_originale: str
    output_precedent: str
    question_posee: str
    reponse_utilisateur: str
    override_provider: Optional[str] = None

@app.post("/api/coanimm/continue")
async def coanimm_continue(req: CoanimmContinueRequest):
    """Reprend une exécution CoaNIMM après une interaction utilisateur.
    Génère un nouveau script qui tient compte de la réponse et du contexte précédent."""
    from modules.coanimm import generate_code, _analyze_code_risks
    context = (
        f"Consigne originale : {req.consigne_originale}\n\n"
        f"[Résultat de l'étape précédente]\n{req.output_precedent}\n\n"
        f"[Question posée à l'utilisateur]\n{req.question_posee}\n\n"
        f"[Réponse de l'utilisateur]\n{req.reponse_utilisateur}\n\n"
        f"Continue la tâche en tenant compte de cette réponse. "
        f"Ne réaffiche pas ce qui a déjà été fait. "
        f"Si la réponse est négative (non, annuler...), affiche un message et termine proprement."
    )
    try:
        code = await generate_code(context, req.thread_id,
                                   provider_override=req.override_provider)
        risks = _analyze_code_risks(code)
        return {'status': 'ok', 'code': code, 'risks': risks}
    except Exception as e:
        import traceback
        detail = traceback.format_exc()
        print('[COANIMM][ERREUR]', detail)
        return JSONResponse({'status': 'error', 'message': str(e), 'detail': ''})


class CoanimmRepairRequest(BaseModel):
    code: str
    error_output: str
    consigne: Optional[str] = None
    thread_id: Optional[str] = None
    override_provider: Optional[str] = None

@app.post("/api/coanimm/repair")
async def coanimm_repair(req: CoanimmRepairRequest):
    """Corrige un script CoaNIMM qui a planté, à partir de sa sortie d'erreur,
    et renvoie le code corrigé (sans l'exécuter). Utilisé par la boucle
    d'auto-réparation côté interface après un returncode non nul."""
    from modules.coanimm import repair_code, _analyze_code_risks
    if not req.code.strip():
        return {'status': 'error', 'message': 'Aucun code à réparer.'}
    try:
        code = await repair_code(req.code, req.error_output or '', req.consigne or '',
                                 req.thread_id, provider_override=req.override_provider)
        risks = _analyze_code_risks(code)
        return {'status': 'ok', 'code': code, 'risks': risks}
    except Exception as e:
        import traceback
        detail = traceback.format_exc()
        print('[COANIMM][ERREUR]', detail)
        return JSONResponse({'status': 'error', 'message': str(e), 'detail': ''})


# ── Serveurs MCP distants (connecteur Anthropic) ──

class McpServerReq(BaseModel):
    name: str = ""
    url: str = ""
    jeton: Optional[str] = None

@app.get("/api/mcp/servers")
async def mcp_servers_list():
    """Serveurs MCP configurés. Les jetons ne sont JAMAIS renvoyés (seul un
    booléen indique qu'un jeton est enregistré)."""
    import core.database as _db
    return {"servers": _db.list_mcp_servers(), "is_owner": _db.is_current_user_admin()}

@app.post("/api/mcp/servers")
async def mcp_servers_add(req: McpServerReq):
    """Ajoute un serveur MCP distant (réservé au propriétaire : un serveur MCP
    peut exposer des outils qui agissent au nom de l'utilisateur)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut ajouter un serveur MCP.")
    url = (req.url or "").strip()
    if not url.startswith("https://"):
        raise HTTPException(400, "L'adresse doit commencer par https:// (connexion chiffrée exigée).")
    return {"status": "ok", "servers": _db.add_mcp_server(req.name or "", url, req.jeton or "")}

@app.post("/api/mcp/servers/{server_id}/toggle")
async def mcp_servers_toggle(server_id: str):
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut modifier un serveur MCP.")
    return {"status": "ok", "servers": _db.toggle_mcp_server(server_id)}

@app.delete("/api/mcp/servers/{server_id}")
async def mcp_servers_delete(server_id: str):
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut supprimer un serveur MCP.")
    return {"status": "ok", "servers": _db.remove_mcp_server(server_id)}

class BackupConfigReq(BaseModel):
    folder_path: Optional[str] = None
    auto_enabled: Optional[bool] = None
    dismissed: Optional[bool] = None

@app.get("/api/backup/status")
async def backup_status():
    """État de la sauvegarde (dossier, planification, dernier résultat).
    Réservé au propriétaire : une sauvegarde couvre les données de toute la famille."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut consulter la sauvegarde.")
    return _db.get_backup_config()

@app.post("/api/backup/config")
async def backup_config_update(req: BackupConfigReq):
    """Met à jour le dossier de sauvegarde et/ou l'activation de la planification auto."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut configurer la sauvegarde.")
    champs = {}
    if req.folder_path is not None:
        champs['folder_path'] = req.folder_path.strip()
    if req.auto_enabled is not None:
        champs['auto_enabled'] = req.auto_enabled
    if req.dismissed is not None:
        champs['dismissed'] = req.dismissed
    return _db.set_backup_config(**champs)

@app.post("/api/backup/run")
async def backup_run_now():
    """Déclenche une sauvegarde immédiate de tous les profils (bouton manuel)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut déclencher une sauvegarde.")
    from core.hub import trigger_backup
    return trigger_backup()

@app.get("/api/journal-technique")
async def journal_technique(lignes: int = 120, filtre: str = ""):
    """Les dernières lignes de la sortie technique de NIMM.

    POURQUOI CETTE ROUTE
    NIMM démarre en fenêtre cachée : sa sortie technique — les seules traces
    utiles quand un comportement surprend — était perdue, et de toute façon
    illisible au lecteur d'écran. Elle est désormais écrite dans `nimm.log`,
    et cette route la rend consultable depuis l'interface, donc au braille.

    `filtre` accepte une chaîne (ex. « HUB ») pour ne garder que les lignes qui
    la contiennent : cent vingt lignes de démarrage noient le renseignement.
    """
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nimm.log")
    if not os.path.isfile(chemin):
        return {"lignes": [], "fichier": "", "note": (            "Aucun journal technique. Il n'est écrit que si NIMM a été lancé "
            "par LANCER_NIMM (relance-le pour l'activer).")}
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            toutes = f.read().splitlines()
    except Exception as e:
        return {"lignes": [], "fichier": chemin, "note": f"Journal illisible : {e}"}
    if (filtre or "").strip():
        f_bas = filtre.strip().lower()
        toutes = [l for l in toutes if f_bas in l.lower()]
    n = max(1, min(1000, int(lignes or 120)))
    return {"lignes": toutes[-n:], "fichier": chemin, "total": len(toutes), "note": ""}

def _modeles_utilises(db) -> list:
    """[(fournisseur, modèle, usage)] : réglages du profil et valeurs par défaut."""
    from core.engine import _PROVIDER_DEFAULT_MODEL
    from modules import live, video
    utilises = [(f, m, 'Modèle par défaut') for f, m in _PROVIDER_DEFAULT_MODEL.items()
                if f != 'ollama']
    # Réglages enregistrés : tout modèle connu de la table des retraits.
    from core.echeances import RETRAITS
    conn = db.get_conn()
    try:
        for cle, valeur in conn.execute('SELECT key, value FROM settings'):
            if cle in ('nimm_diagnostics', 'nimm_echeances'):
                continue
            for modele, fiche in RETRAITS.items():
                if valeur and (valeur == modele or f'"{modele}"' in str(valeur)):
                    utilises.append((fiche[0], modele, f'Réglage {cle}'))
    finally:
        conn.close()
    utilises += [
        ('openai', 'gpt-image-2.6-flare', 'Image OpenAI'),
        ('mistral', 'ministral-14b-latest', 'Lecture d\'image Mistral'),
        ('gemini', 'gemini-3.8-flash-lite-tts', 'Voix Gemini'),
        ('gemini', live.MODELE_DEFAUT, 'Conversation Live'),
    ]
    utilises += [('gemini', m['id'], 'Vidéo') for m in video.MODELES.values()]
    return utilises


@app.get("/api/echeances")
async def echeances_modeles(forcer: bool = False):
    """Contrôle des modèles, au plus une fois par jour et par profil."""
    import core.database as _db
    from core import engine
    from core.echeances import controler, RELEVE_LE
    from core import catalogue
    if _db.get_db_path(None) is None:     # aucun profil choisi : rien à contrôler
        return {'nouveau': False, 'alertes': []}
    aujourdhui = datetime.now().date().isoformat()
    try:
        ancien = json.loads(_db.get_setting('nimm_echeances', '{}') or '{}')
    except ValueError:
        ancien = {}
    if not forcer and ancien.get('jour') == aujourdhui and ancien.get('releve') == RELEVE_LE:
        return {'nouveau': False, 'alertes': ancien.get('alertes', [])}
    cles = _db.get_api_keys_effectives()
    utilises = _modeles_utilises(_db)
    fournisseurs = sorted(f for f in set(engine._PROVIDER_DEFAULT_MODEL) | {f for f, _, _ in utilises} | set(cles)
                          if (cles.get(f) or '').strip() and engine._models_endpoint(f, 'x'))
    listes = await asyncio.gather(
        *(engine.list_models(f, cles, force=True) for f in fournisseurs),
        return_exceptions=True)
    catalogues = {f: {m['id'] for m in liste} for f, liste in zip(fournisseurs, listes)
                  if isinstance(liste, list) and liste}
    # Sans clé, rien n'est appelé : pas d'alerte pour ce fournisseur.
    nouveautes = catalogue.relever(catalogues, engine._PROVIDER_DEFAULT_MODEL)
    alertes = controler([u for u in utilises if u[0] in fournisseurs], catalogues) + nouveautes
    for texte in alertes:
        _db.add_diagnostic('modèles', texte)
    _db.set_setting('nimm_echeances', json.dumps(
        {'jour': aujourdhui, 'releve': RELEVE_LE, 'alertes': alertes}, ensure_ascii=False))
    return {'nouveau': True, 'alertes': alertes}


@app.get("/api/diagnostics")
async def diagnostics_list():
    """Journal de fonctionnement : les décisions techniques de NIMM, en clair.
    Elles n'existaient que dans la console — illisible au lecteur d'écran."""
    import core.database as _db
    return {"diagnostics": _db.list_diagnostics()}

@app.delete("/api/diagnostics")
async def diagnostics_clear():
    import core.database as _db
    _db.clear_diagnostics()
    return {"status": "ok", "diagnostics": []}

class VerifyReq(BaseModel):
    text: str = ""
    thread_id: Optional[str] = None

@app.post("/api/verify")
async def verify_text(req: VerifyReq):
    """Vérifie les affirmations factuelles d'une réponse par recherche web.
    Pensé pour qui ne peut pas survoler un texte du regard : erreurs d'abord,
    sources ensuite."""
    from core.engine import verify_claims_anthropic
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    return await verify_claims_anthropic(req.text or "",
                                         api_keys=settings.get("api_keys", {}))

class ThreadDocReq(BaseModel):
    chemin: Optional[str] = None
    texte: Optional[str] = None
    titre: Optional[str] = None
    ref_id: Optional[int] = None      # document déjà présent dans la base de connaissances

@app.get("/api/documents/base")
async def documents_base_lister():
    """Documents versés dans la base de connaissances, pour les proposer au choix
    plutôt que d'obliger à saisir un chemin de fichier à la main — une adresse
    Windows tapée au clavier braille est une source d'erreurs pour rien."""
    import core.database as _db
    return {"documents": _db.list_documents_base()}

def _provider_actif(thread_id: str = None) -> str:
    from core.hub import load_settings
    st = load_settings(thread_id)
    return (st.get("provider") or (st.get("routing") or {}).get("chat") or "").lower()

@app.post("/api/threads/{thread_id}/document")
async def thread_document_attacher(thread_id: str, req: ThreadDocReq):
    """Attache un document à UNE conversation : il est fourni au modèle à chaque
    question du fil, en tête du prompt. À la différence de la base de
    connaissances, rien n'est deviné — l'utilisateur a désigné son document."""
    import core.database as _db, os as _os, asyncio as _aio, functools as _ft
    from core.hub import load_settings, regime_de_cache
    settings = load_settings(thread_id)
    texte = req.texte or ""
    titre = (req.titre or "").strip()
    source = ""
    if req.ref_id:
        fiche_base = _db.get_document_base(req.ref_id)
        if not fiche_base:
            return {"ok": False, "erreur": "Ce document n'est plus dans la base de connaissances."}
        texte = fiche_base["texte"]
        titre = titre or fiche_base["titre"]
        source = fiche_base.get("source") or "base de connaissances"
    elif (req.chemin or "").strip():
        chemin = _os.path.abspath(_os.path.expanduser(req.chemin.strip()))
        if not _os.path.isfile(chemin):
            return {"ok": False, "erreur": f"Fichier introuvable : {req.chemin}"}
        try:
            from modules.enrichissement import extract_any, mistral_key_from_settings
            texte = await _aio.get_event_loop().run_in_executor(
                None, _ft.partial(extract_any, chemin, _os.path.basename(chemin),
                                  mistral_key=mistral_key_from_settings(settings)))
        except Exception as e:
            return {"ok": False, "erreur": f"Lecture impossible : {e}"}
        titre = titre or _os.path.basename(chemin)
        source = chemin
    if not (texte or "").strip():
        return {"ok": False, "erreur": "Document vide : rien à attacher."}
    fiche = _db.set_thread_document(thread_id, titre, texte, source)
    prov = _provider_actif(thread_id)
    _db.add_diagnostic("documents",
                       f"Document attaché au fil : « {fiche['titre']} » — "
                       f"{fiche['nb_car']} caractères")
    return {"ok": True, "titre": fiche["titre"], "nb_car": fiche["nb_car"],
            "tronque": fiche["tronque"], "provider": prov,
            "regime": regime_de_cache(prov)}

@app.get("/api/threads/{thread_id}/document")
async def thread_document_lire(thread_id: str):
    """Métadonnées du document attaché (jamais son texte : inutile à renvoyer,
    et cela l'exposerait sans raison)."""
    import core.database as _db
    from core.hub import regime_de_cache
    fiche = _db.get_thread_document(thread_id)
    if not fiche:
        return {"attache": False}
    prov = _provider_actif(thread_id)
    return {"attache": True, "titre": fiche.get("titre", ""),
            "nb_car": fiche.get("nb_car", 0), "tronque": fiche.get("tronque", False),
            "source": fiche.get("source", ""), "attache_le": fiche.get("attache_le", ""),
            "provider": prov, "regime": regime_de_cache(prov)}

@app.delete("/api/threads/{thread_id}/document")
async def thread_document_detacher(thread_id: str):
    """Détache et EFFACE le texte conservé. Un document confidentiel doit pouvoir
    être retiré sans laisser de trace."""
    import core.database as _db
    return {"ok": _db.clear_thread_document(thread_id)}

class GeminiPinReq(BaseModel):
    contenu: str = ""
    chemin: Optional[str] = None
    titre: Optional[str] = None
    consigne: Optional[str] = None
    duree_h: float = 1.0
    thread_id: Optional[str] = None

@app.post("/api/gemini/pins")
async def gemini_pin_creer(req: GeminiPinReq):
    """Épingle un long document chez Gemini (cache explicite) pour l'interroger
    ensuite à tarif réduit. Le contenu part chez Gemini ; seules les
    métadonnées sont conservées localement."""
    import core.database as _db, os as _os, asyncio as _aio, functools as _ft
    from core.engine import create_cache_gemini
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    contenu = req.contenu or ""
    titre = (req.titre or "").strip()
    if (req.chemin or "").strip():
        chemin = _os.path.abspath(_os.path.expanduser(req.chemin.strip()))
        if not _os.path.isfile(chemin):
            return {"ok": False, "erreur": f"Fichier introuvable : {req.chemin}"}
        try:
            from modules.enrichissement import extract_any, mistral_key_from_settings
            contenu = await _aio.get_event_loop().run_in_executor(
                None, _ft.partial(extract_any, chemin, _os.path.basename(chemin),
                                  mistral_key=mistral_key_from_settings(settings)))
        except Exception as e:
            return {"ok": False, "erreur": f"Lecture impossible : {e}"}
        titre = titre or _os.path.basename(chemin)
    res = await create_cache_gemini(contenu, titre, req.consigne or "",
                                    req.duree_h or 1.0,
                                    api_keys=settings.get("api_keys", {}))
    if res.get("ok"):
        _db.add_gemini_pin(res["name"], res.get("titre") or titre, res.get("model", ""),
                           res.get("expire", ""), res.get("nb_tokens", 0))
        _db.add_diagnostic("gemini",
                           f"Document épinglé : « {res.get('titre') or titre} » — "
                           f"{res.get('nb_tokens', 0)} jetons")
    return res

@app.get("/api/gemini/pins")
async def gemini_pin_lister(thread_id: Optional[str] = None):
    """Liste les documents épinglés. On croise le magasin local avec ce que
    Gemini connaît vraiment, pour ne jamais annoncer un document expiré."""
    import core.database as _db
    from core.engine import list_caches_gemini
    from core.hub import load_settings
    settings = load_settings(thread_id)
    distants = await list_caches_gemini(settings.get("api_keys", {}))
    connus = {c["name"] for c in distants}
    locaux = _db.list_gemini_pins()
    vivants = [p for p in locaux if p.get("name") in connus]
    if len(vivants) != len(locaux):
        _db._save_gemini_pins(vivants)
    par_nom = {c["name"]: c for c in distants}
    for p in vivants:
        p["expire"] = par_nom.get(p["name"], {}).get("expire", p.get("expire", ""))
    return {"pins": vivants, "expires": len(locaux) - len(vivants)}

@app.delete("/api/gemini/pins")
async def gemini_pin_liberer(name: str, thread_id: Optional[str] = None):
    """Libère un document épinglé : on cesse d'en payer le stockage."""
    import core.database as _db
    from core.engine import delete_cache_gemini
    from core.hub import load_settings
    settings = load_settings(thread_id)
    ok = await delete_cache_gemini(name, settings.get("api_keys", {}))
    _db.remove_gemini_pin(name)
    return {"ok": ok}

class GeminiPinAskReq(BaseModel):
    reference: str = ""
    question: str = ""
    thread_id: Optional[str] = None

@app.post("/api/gemini/pins/ask")
async def gemini_pin_interroger(req: GeminiPinAskReq):
    """Pose une question à un document épinglé, désigné par son titre ou son identifiant."""
    import core.database as _db
    from core.engine import ask_cache_gemini
    from core.hub import load_settings
    pin = _db.find_gemini_pin(req.reference or "")
    if not pin:
        dispo = ", ".join(p.get("titre", "?") for p in _db.list_gemini_pins()) or "aucun"
        return {"result": f"[Aucun document épinglé ne correspond à « {req.reference} ». "
                          f"Documents disponibles : {dispo}.]"}
    settings = load_settings(req.thread_id)
    texte = await ask_cache_gemini(pin["name"], req.question or "",
                                   model=pin.get("model") or None,
                                   api_keys=settings.get("api_keys", {}))
    return {"result": texte, "titre": pin.get("titre", "")}

class CoanimmAudioReq(BaseModel):
    source: str = ""
    question: Optional[str] = None
    thread_id: Optional[str] = None

@app.post("/api/coanimm/describe_audio")
async def coanimm_describe_audio(req: CoanimmAudioReq):
    """Décrit un document sonore : au-delà des paroles (que Whisper transcrit déjà
    en local), qui parle, sur quel ton, les bruits, la musique, les silences."""
    import core.database as _db
    if "describe_audio" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil « décrire un audio » désactivé dans le catalogue.]"}
    from core.engine import describe_audio_gemini
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    return {"result": await describe_audio_gemini(req.source or "", req.question or "",
                                                  api_keys=settings.get("api_keys", {}))}

class CoanimmVideoReq(BaseModel):
    source: str = ""          # chemin local ou lien (YouTube accepté)
    question: Optional[str] = None
    thread_id: Optional[str] = None

@app.post("/api/coanimm/describe_video")
async def coanimm_describe_video(req: CoanimmVideoReq):
    """Décrit une vidéo (fichier local ou lien) avec repères de temps. Une vidéo est
    le contenu le plus opaque quand on ne voit pas : la bande-son ne dit presque
    jamais ce qui est montré."""
    import core.database as _db
    if "describe_video" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil « décrire une vidéo » désactivé dans le catalogue.]"}
    from core.engine import describe_video_gemini
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    return {"result": await describe_video_gemini(req.source or "", req.question or "",
                                                  api_keys=settings.get("api_keys", {}))}

class CoanimmAskDocsReq(BaseModel):
    question: str = ""
    k: int = 5
    thread_id: Optional[str] = None

@app.post("/api/coanimm/ask_documents")
async def coanimm_ask_documents(req: CoanimmAskDocsReq):
    """Répond à une question À PARTIR de la base de connaissances, en citant la
    phrase exacte de chaque source. Complète search_documents, qui rend les
    passages bruts sans rattacher les affirmations à leur origine."""
    import core.database as _db
    if "ask_documents" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil « interroger la base avec citations » désactivé.]"}
    q = (req.question or "").strip()
    if not q:
        return {"result": "[Aucune question fournie.]"}
    try:
        from modules.enrichissement import search_documents
        passages = search_documents(q, k=max(1, min(8, int(req.k or 5))))
    except Exception as e:
        return {"result": f"[Base de connaissances indisponible : {e}]"}
    from core.engine import answer_with_citations_anthropic
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    return {"result": await answer_with_citations_anthropic(passages or [], q,
                                                  api_keys=settings.get("api_keys", {}))}

class CoanimmPdfVisualReq(BaseModel):
    path: str = ""
    question: Optional[str] = None
    thread_id: Optional[str] = None

@app.post("/api/coanimm/read_pdf_visual")
async def coanimm_read_pdf_visual(req: CoanimmPdfVisualReq):
    """Lecture VISUELLE d'un PDF par Claude (mise en page, tableaux, figures, pages
    scannées) — complète l'extraction de texte locale, qui ne voit que le texte."""
    import core.database as _db, os as _os
    if "read_pdf_visual" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil « lire un PDF visuellement » désactivé dans le catalogue.]"}
    p = _os.path.abspath(_os.path.expanduser((req.path or "").strip()))
    if not p or not _os.path.isfile(p):
        return {"result": f"[PDF introuvable : {req.path}]"}
    if _os.path.getsize(p) > 32 * 1024 * 1024:
        return {"result": "[PDF trop volumineux (> 32 Mo) : découpe-le avec nimm_split_pdf.]"}
    from core.engine import analyze_pdf_anthropic
    from core.hub import load_settings
    settings = load_settings(req.thread_id)
    with open(p, "rb") as fh:
        data = fh.read()
    return {"result": await analyze_pdf_anthropic(data, req.question or "",
                                                  api_keys=settings.get("api_keys", {}))}

@app.get("/api/models/{provider}")
async def models_list(provider: str, force: bool = False, conseilles: str = ""):
    """Modèles réellement disponibles chez le fournisseur (interrogation + cache 1 h).
    Renvoie une liste vide si indisponible : l'interface garde alors sa liste de repli."""
    from core.engine import list_models
    from core.hub import load_settings
    from core import catalogue
    from core.echeances import actuel
    try:
        keys = load_settings(None).get('api_keys', {})
    except Exception:
        keys = {}
    tous = await list_models(provider, keys, force=force)
    ids = {m['id'] for m in tous}
    modeles = [m for m in catalogue.pour_menu(tous) if actuel(m['id'], provider) == m['id']]
    # Pour chaque modèle conseillé par l'interface : sa version la plus récente.
    successeurs = {}
    for m in [x for x in conseilles.split(',') if x]:
        nouveau = catalogue.successeur(m, ids) or actuel(m, provider)
        if nouveau != m and nouveau in ids:
            successeurs[m] = nouveau
    return {"provider": provider, "models": modeles, "successeurs": successeurs,
            "nouveaux": sorted(catalogue.nouveaux(provider))}

class TokenCountReq(BaseModel):
    text: str = ""
    thread_id: Optional[str] = None

@app.post("/api/tokens/estimate")
async def tokens_estimate(req: TokenCountReq):
    """Estime les tokens d'entrée d'un message SANS l'envoyer (donc sans le payer),
    et le coût correspondant CHEZ LE FOURNISSEUR RÉELLEMENT UTILISÉ.

    Seuls Anthropic et Gemini exposent un comptage exact : ailleurs on renvoie
    tokens = -1 (« inconnu »), jamais une estimation inventée. Le tarif appliqué est
    celui du portefeuille du fournisseur courant, pas d'un fournisseur en dur."""
    from core.engine import count_tokens
    from core.hub import load_settings, get_task_provider_model
    import core.database as _db
    settings = load_settings(req.thread_id)
    provider, model = get_task_provider_model('chat', settings)
    n = await count_tokens(provider, req.text or "", model=model,
                           api_keys=settings.get('api_keys', {}))
    cout = None
    if n and n > 0:
        try:
            row = _db.get_conn().execute(
                'SELECT rate_in FROM cost_wallets WHERE provider = ?', (provider,)).fetchone()
            rate = row['rate_in'] if row else (_db.TARIFS_DEFAUT.get(provider, {}) or {}).get('in', 0.0)
            cout = round(n * float(rate or 0.0) / 1_000_000, 6)
        except Exception:
            cout = None
    return {"tokens": n, "cout_usd": cout, "provider": provider,
            "disponible": n is not None and n >= 0}

class AnthropicCacheToggleReq(BaseModel):
    active: bool = True

class ReflexionDeepseekReq(BaseModel):
    active: bool = False

@app.get("/api/settings/deepseek-reflexion")
async def deepseek_reflexion_get():
    """Réglage : laisser DeepSeek réfléchir avant de répondre.

    Ses modèles récents réfléchissent d'office. C'est invisible, ça consomme le
    budget de réponse — d'où des titres de fils vides — et ça ajoute plusieurs
    secondes de silence avant que la synthèse vocale ne démarre. Coupée par
    défaut, donc. Mais c'est un ARBITRAGE entre profondeur et réactivité, pas
    une évidence : le figer en dur retirait le choix à l'utilisateur.

    Même contrat `{active}` que les autres réglages à case à cocher : un
    troisième format aurait été une divergence de plus à maintenir."""
    import core.database as _db
    actif = (_db.get_setting('deepseek_reflexion', 'coupee') or 'coupee').strip().lower() == 'gardee'
    return {'active': actif}

@app.post("/api/settings/deepseek-reflexion")
async def deepseek_reflexion_set(req: ReflexionDeepseekReq):
    import core.database as _db
    _db.set_setting('deepseek_reflexion', 'gardee' if req.active else 'coupee')
    return {'active': bool(req.active)}

@app.get("/api/settings/anthropic-cache")
async def anthropic_cache_get():
    """Réglage : mise en cache automatique des prompts Anthropic (économie d'entrée)."""
    import core.database as _db
    return {"active": str(_db.get_setting("anthropic_cache_active", "1")) not in ("0", "false", "False")}

@app.post("/api/settings/anthropic-cache")
async def anthropic_cache_set(req: AnthropicCacheToggleReq):
    import core.database as _db
    _db.set_setting("anthropic_cache_active", "1" if req.active else "0")
    return {"status": "ok", "active": req.active}

@app.get("/api/settings/coanimm-thinking")
async def coanimm_thinking_get():
    """Réglage : réflexion étendue pour l'écriture et la réparation de scripts."""
    import core.database as _db
    return {"active": str(_db.get_setting("coanimm_thinking_active", "1")) not in ("0", "false", "False")}

@app.post("/api/settings/coanimm-thinking")
async def coanimm_thinking_set(req: AnthropicCacheToggleReq):
    import core.database as _db
    _db.set_setting("coanimm_thinking_active", "1" if req.active else "0")
    return {"status": "ok", "active": req.active}

class CoanimmCritiqueToggleReq(BaseModel):
    active: bool = True

@app.get("/api/settings/coanimm-critique")
async def coanimm_critique_get():
    """Réglage : vérification du résultat après chaque exécution CoaNIMM (1 appel IA en plus)."""
    import core.database as _db
    return {"active": str(_db.get_setting("coanimm_critique_active", "1")) not in ("0", "false", "False")}

@app.post("/api/settings/coanimm-critique")
async def coanimm_critique_set(req: CoanimmCritiqueToggleReq):
    import core.database as _db
    _db.set_setting("coanimm_critique_active", "1" if req.active else "0")
    return {"status": "ok", "active": req.active}

class CoanimmCritiqueRequest(BaseModel):
    consigne: str = ""
    code: str = ""
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0
    files: Optional[List[str]] = None
    thread_id: Optional[str] = None
    override_provider: Optional[str] = None

@app.post("/api/coanimm/critique")
async def coanimm_critique(req: CoanimmCritiqueRequest):
    """Critique le RÉSULTAT d'une exécution réussie : répond-il à la consigne ?
    Utilisé par la boucle agentique côté interface après un returncode nul.
    Fail-open : verdict "ok" si la critique est indisponible."""
    from modules.coanimm import critique_result
    if not (req.consigne or "").strip():
        return {"verdict": "ok", "motif": "", "conseil": ""}
    result = {"status": "ok", "stdout": req.stdout or "", "stderr": req.stderr or "",
              "returncode": req.returncode or 0, "files_list": req.files or []}
    return await critique_result(req.consigne, req.code or "", result,
                                 req.thread_id, provider_override=req.override_provider)


@app.post("/api/coanimm/generate_image")
async def coanimm_generate_image_endpoint(req: CoanimmGenerateImageRequest):
    """Génère une image via le provider configuré et la sauvegarde dans le workspace CoaNIMM."""
    from core.engine import generate_image
    from core.hub import load_settings
    from modules.coanimm import _workspace_dir
    import time
    import core.database as _dbtool
    if "image" in _dbtool.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil désactivé dans les réglages CoaNIMM : génération d'image."}
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(400, "Le prompt est vide.")
    settings   = load_settings(req.thread_id)
    api_keys   = settings.get("api_keys", {})
    img_provider = settings.get("provider_routing", {}).get("image", "gemini")
    try:
        result = await generate_image(req.prompt, img_provider, api_keys)
    except Exception as e:
        return {"status": "error", "message": str(e)}
    workdir  = _workspace_dir(req.thread_id)
    filename = f"nimm_img_{int(time.time())}.png"
    filepath = os.path.join(workdir, filename)
    try:
        if result.get("b64"):
            import base64 as _b64
            with open(filepath, "wb") as _f:
                _f.write(_b64.b64decode(result["b64"]))
        elif result.get("url"):
            from modules.net_guard import telecharger_image
            with open(filepath, "wb") as _f:
                _f.write(await asyncio.to_thread(telecharger_image, result["url"]))
        else:
            return {"status": "error", "message": "Aucune donnée image reçue du provider."}
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde image échouée : {e}"}
    print(f"[COANIMM] Image générée → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename,
            "url": f"/api/coanimm/files/{filename}?thread_id={req.thread_id or '_'}"}

class CoanimmSuggestNameRequest(BaseModel):
    consigne: str
    thread_id: Optional[str] = None

@app.post("/api/coanimm/suggest_name")
async def coanimm_suggest_name(req: CoanimmSuggestNameRequest):
    """Génère un nom court et explicite pour le script CoaNIMM."""
    from core.engine import call_llm
    from core.hub import load_settings, get_task_provider_model
    if not req.consigne.strip():
        return {"status": "ok", "name": ""}
    settings = load_settings(req.thread_id)
    provider, model = get_task_provider_model("coanimm", settings)
    api_keys = settings.get("api_keys", {})
    try:
        name = await call_llm(
            messages=[{"role": "user", "content": req.consigne}],
            provider=provider, model=model, api_keys=api_keys,
            system_prompt=(
                "Tu reçois une consigne d'automatisation. "
                "Réponds UNIQUEMENT avec un nom de script court (4 à 7 mots), "
                "clair et en français, sans ponctuation ni guillemets. "
                "Exemple de consigne : 'liste les PDF du bureau' → 'Lister les PDF du bureau'"
            ),
            max_tokens=20,
            temperature=0.3,
        )
        return {"status": "ok", "name": name.strip().strip('"').strip("'")}
    except Exception:
        return {"status": "ok", "name": ""}  # silencieux, le champ reste vide

class CoanimmSaveSkillRequest(BaseModel):
    consigne: str
    script: str
    thread_id: Optional[str] = None

@app.post("/api/coanimm/save_skill")
async def coanimm_save_skill(req: CoanimmSaveSkillRequest):
    """Capture la méthode d'un script validé par l'utilisateur comme fiche skill
    réutilisable. La fiche est rédigée par le LLM (SKILL_WRITER) ; le nom est auto-généré.
    Renvoie {status: created|skip|error}."""
    from modules.coanimm import write_skill
    if not (req.consigne or "").strip() and not (req.script or "").strip():
        return {"status": "error", "message": "Rien à mémoriser : consigne et script vides."}
    try:
        return await write_skill(req.consigne, req.script, req.thread_id)
    except Exception as e:
        import traceback
        print("[COANIMM][ERREUR] save_skill", traceback.format_exc())
        return JSONResponse({"status": "error", "message": str(e), "detail": ""})

class CoanimmWebSearchRequest(BaseModel):
    query: str
    thread_id: Optional[str] = None

@app.post("/api/coanimm/web_search")
async def coanimm_web_search(req: CoanimmWebSearchRequest):
    """Recherche web pour un script CoaNIMM confiné (Étape D). Réutilise l'infra Brave/
    Tavily existante (endpoint FIXE). Le script passe une REQUÊTE, jamais une URL ; le
    sous-processus ne sort jamais (il appelle ce localhost). Résultat borné en taille."""
    import core.database as _dbtool
    if "web" in _dbtool.list_coanimm_disabled_tools():
        return {"status": "ok", "result": "[Outil recherche web désactivé dans les réglages CoaNIMM]"}
    from modules.websearch import search
    q = (req.query or "").strip()
    if not q:
        return {"status": "ok", "result": "(requête vide)"}
    try:
        result = await search(q, max_results=5)
    except Exception as e:
        return {"status": "ok", "result": f"[Erreur recherche web : {e}]"}
    return {"status": "ok", "result": (result or "")[:4000]}

@app.post("/api/coanimm/github_search")
async def coanimm_github_search(req: CoanimmWebSearchRequest):
    """Recherche GitHub pour un script CoaNIMM confiné (Étape D). Endpoint FIXE
    api.github.com ; le script passe une REQUÊTE, jamais une URL. Recherche de code si
    GITHUB_TOKEN présent (en-tête d'env), sinon recherche de dépôts (API publique).
    Résultat borné en taille."""
    import core.database as _dbtool
    if "github" in _dbtool.list_coanimm_disabled_tools():
        return {"status": "ok", "result": "[Outil recherche GitHub désactivé dans les réglages CoaNIMM]"}
    import os as _os, asyncio as _aio
    import requests as _rq
    q = (req.query or "").strip()
    if not q:
        return {"status": "ok", "result": "(requête vide)"}
    token = (_os.getenv("GITHUB_TOKEN", "") or "").strip()
    def _do():
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "NIMM-CoaNIMM"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
            url, code_mode = "https://api.github.com/search/code", True
        else:
            url, code_mode = "https://api.github.com/search/repositories", False
        try:
            r = _rq.get(url, params={"q": q, "per_page": 5}, headers=headers, timeout=15)
        except Exception as e:
            return f"[Erreur réseau GitHub : {e}]"
        if r.status_code != 200:
            return f"[GitHub a répondu {r.status_code}]"
        try:
            items = (r.json() or {}).get("items", [])[:5]
        except Exception:
            return "[Réponse GitHub illisible]"
        if not items:
            return "[Aucun résultat GitHub]"
        lines = []
        for it in items:
            if code_mode:
                repo = (it.get("repository") or {}).get("full_name", "?")
                lines.append(f"- {repo} : {it.get('path', '?')}\n  {it.get('html_url', '')}")
            else:
                desc = (it.get("description") or "").strip()
                lines.append(f"- {it.get('full_name', '?')} (etoiles {it.get('stargazers_count', 0)}) : {desc}\n  {it.get('html_url', '')}")
        return "\n".join(lines)
    result = await _aio.get_event_loop().run_in_executor(None, _do)
    return {"status": "ok", "result": (result or "")[:4000]}

# Ticket de téléchargement : signé, limité dans le temps, sans aucun jeton
# durable. La clé change à chaque démarrage (l'interface redemande un ticket).
_CLE_TICKET = secrets.token_bytes(32)
_DUREE_TICKET = 3600
# Ce que le navigateur charge sans en-têtes : fichiers et voix en direct.
_CHEMINS_TICKET = ('/api/coanimm/files', '/api/vibe/files', '/api/images/file',
                   '/api/coach/image', '/api/musique/fichier', '/api/video/fichier',
                   '/api/live/ws')


def _profil_du_ticket(connexion, chemin: str) -> str:
    """Profil désigné par le ticket, pour les seuls chemins ci-dessus."""
    if not any(chemin == c or chemin.startswith(c + '/') for c in _CHEMINS_TICKET):
        return ''
    return _lire_ticket(connexion.cookies.get('nimm_ticket', ''))


def _signer_ticket(uid: str, fin: int) -> str:
    import core.database as _db
    # L'empreinte du PIN entre dans la signature : l'activer ou le changer
    # annule les tickets déjà émis.
    pin = next((u.get('pin_hash', '') for u in _db.get_all_users() if u['id'] == uid), '')
    etat = _db.etat_des_preuves(uid)
    return hmac.new(_CLE_TICKET, f'{uid}|{fin}|{pin}|{etat}'.encode('utf-8'),
                    hashlib.sha256).hexdigest()


def _lire_ticket(valeur: str) -> str:
    from urllib.parse import unquote
    try:
        uid, fin, signature = unquote(valeur or '').rsplit('|', 2)
        if int(fin) < time.time() or not hmac.compare_digest(signature, _signer_ticket(uid, int(fin))):
            return ''
        return uid
    except (ValueError, TypeError):
        return ''


def _profil_prouve(request) -> str:
    """Profil annoncé par les en-têtes, s'il est ouvert ; sinon chaîne vide.
    Un profil sans PIN n'est pas authentifié : voir ARCHITECTURE.md."""
    import core.database as _db
    client = request.client.host if request.client else ''
    ts = (request.headers.get('tailscale-user-login', '')
          if client in ('127.0.0.1', '::1', 'testclient') else '')
    _db.set_preuves({'ts': ts,
                     'unlock': request.headers.get('x-unlock-token', ''),
                     'appareil': request.headers.get('x-device-token', ''),
                     'script': request.headers.get('x-script-token', '')})
    uid = request.headers.get('x-user-id', '')
    if not uid or not any(u['id'] == uid for u in _db.get_all_users()) or not _db.profil_ouvert(uid):
        return ''
    return uid


@app.post("/api/fichiers/ticket")
async def ticket_telechargement(request: Request):
    from urllib.parse import quote
    client = request.client.host if request.client else ''
    https = (request.url.scheme == 'https'
             or (client in ('127.0.0.1', '::1')
                 and request.headers.get('x-forwarded-proto', '') == 'https'))
    uid = _profil_prouve(request)
    if not uid:
        raise HTTPException(403, "Session non ouverte.")
    fin = int(time.time()) + _DUREE_TICKET
    valeur = quote(f'{uid}|{fin}|{_signer_ticket(uid, fin)}', safe='')
    reponse = JSONResponse({'status': 'ok', 'duree': _DUREE_TICKET})
    for chemin in _CHEMINS_TICKET:
        reponse.set_cookie('nimm_ticket', valeur, max_age=_DUREE_TICKET, path=chemin,
                           httponly=True, samesite='strict', secure=https)
    return reponse


def _controler_telechargement(request, thread_id: str, anciens_vibe: bool = False) -> None:
    """Avec plusieurs profils, un fichier ne part que vers son profil : ticket
    signé (lien, image) ou en-têtes d'identité (scripts, interface)."""
    import core.database as _db
    if len(_db.get_all_users()) <= 1:
        return
    uid = _lire_ticket(request.cookies.get('nimm_ticket', '')) or _profil_prouve(request)
    if not uid:
        raise HTTPException(403, "Ouvre ta session NIMM pour télécharger ce fichier.")
    if anciens_vibe:
        # Dossier rangé par fil, pas par profil : sans propriétaire connu, refus.
        proprietaire = _db.profil_des_anciens_fichiers(thread_id)
        refuse = proprietaire != uid
    else:
        proprietaire = _db.profil_du_fil(thread_id)
        refuse = bool(proprietaire) and proprietaire != uid
    if refuse:
        raise HTTPException(403, "Ce fichier appartient à un autre profil.")
    _db._user_ctx.set(uid)


@app.get("/api/coanimm/files/{filename}")
async def coanimm_download_file(filename: str, thread_id: str, request: Request):
    """Télécharge un fichier produit par CoaNIMM depuis le workspace.
    thread_id obligatoire : empêche le guessing inter-sessions."""
    if not thread_id:
        raise HTTPException(400, "thread_id obligatoire.")
    from modules.coanimm import _workspace_dir
    import mimetypes
    _controler_telechargement(request, thread_id)
    workdir = _workspace_dir(thread_id)
    filepath = os.path.join(workdir, os.path.basename(filename))
    if not os.path.isfile(filepath):
        raise HTTPException(404, f"Fichier introuvable : {filename}")
    mime, _ = mimetypes.guess_type(filepath)
    mime = mime or "application/octet-stream"
    return FileResponse(
        filepath,
        media_type=mime,
        filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/vibe/files/{filename}")
async def vibe_download_file(filename: str, thread_id: str, request: Request):
    """Fichiers produits par l'ancien mode Vibe, retiré : les liens des
    conversations existantes restent valables. Lecture seule."""
    _controler_telechargement(request, thread_id, anciens_vibe=True)
    if not thread_id:
        raise HTTPException(400, "thread_id obligatoire.")
    import mimetypes
    dossier = re.sub(r'[^A-Za-z0-9_-]', '_', thread_id)[:64]
    import core.database as _db
    filepath = os.path.join(_db.DATA_DIR, 'vibe_files', dossier, os.path.basename(filename))
    if not os.path.isfile(filepath):
        raise HTTPException(404, f"Fichier introuvable : {filename}")
    mime, _ = mimetypes.guess_type(filepath)
    mime = mime or "application/octet-stream"
    return FileResponse(
        filepath,
        media_type=mime,
        filename=os.path.basename(filename),
        headers={"Content-Disposition": f'attachment; filename="{os.path.basename(filename)}"'},
    )

class CoanimmAxeAuditRequest(BaseModel):
    url: str
    thread_id: Optional[str] = None

@app.post("/api/coanimm/axe_audit")
async def coanimm_axe_audit(req: CoanimmAxeAuditRequest):
    """Audit d'accessibilité WCAG d'une URL via axe-core + Playwright.
    L'URL est validée anti-SSRF (net_guard). Retourne les violations classées
    par niveau d'impact (critical, serious, moderate, minor) en texte brut.""";
    import core.database as _db
    if "axe_audit" in _db.list_coanimm_disabled_tools():
        return {"status": "ok", "result": "[Outil audit accessibilité désactivé dans les réglages CoaNIMM]"}
    url = (req.url or "").strip()
    if not url.startswith(("http://", "https://")):
        return {"status": "error", "result": "URL invalide — doit commencer par http:// ou https://"}
    try:
        from modules import net_guard as _ng
        _ng.assert_public_url(url)
    except Exception as _e:
        return {"status": "error", "result": f"URL refusée (protection anti-SSRF) : {_e}"}
    try:
        from playwright.async_api import async_playwright
        from axe_playwright_python.async_playwright import Axe
    except ImportError:
        return {"status": "error", "result": (
            "[axe-playwright-python non installé. "
            "Exécuter : pip install axe-playwright-python && playwright install chromium]"
        )}
    try:
        async with async_playwright() as _pw:
            _browser = await _pw.chromium.launch(headless=True)
            _page = await _browser.new_page()
            await _page.goto(url, timeout=30000, wait_until="networkidle")
            _axe = Axe()
            _results = await _axe.run(_page)
            await _browser.close()
    except Exception as _e:
        return {"status": "error", "result": f"[Erreur lors du chargement de la page : {_e}]"}
    # Formater les violations par niveau d'impact
    _IMPACTS = ["critical", "serious", "moderate", "minor"]
    _violations = getattr(_results, "violations", []) or []
    if not _violations:
        return {"status": "ok", "result": (
            f"Audit axe-core de {url}\n"
            f"Aucune violation d'accessibilité détectée automatiquement.\n"
            f"(Rappel : les outils automatisés couvrent ~30 à 40 % des critères WCAG — "
            f"une évaluation humaine reste nécessaire pour le reste.)"
        )}
    _by_impact = {lvl: [] for lvl in _IMPACTS}
    for v in _violations:
        lvl = (v.get("impact") or "minor").lower()
        if lvl not in _by_impact:
            lvl = "minor"
        _by_impact[lvl].append(v)
    lines = [f"Audit axe-core de {url}", f"{len(_violations)} violation(s) détectée(s) :\n"]
    _LABELS = {"critical": "CRITIQUE", "serious": "GRAVE", "moderate": "MODÉRÉE", "minor": "MINEURE"}
    for lvl in _IMPACTS:
        group = _by_impact[lvl]
        if not group:
            continue
        lines.append(f"--- {_LABELS[lvl]} ({len(group)}) ---")
        for v in group:
            desc = v.get("description") or v.get("help") or v.get("id", "?")
            rule = v.get("id", "")
            nodes = len(v.get("nodes") or [])
            wcag = ", ".join(
                t.get("id", "") for t in (v.get("tags") or [])
                if isinstance(t, dict) and t.get("id", "").startswith("wcag")
            ) if isinstance((v.get("tags") or [{}])[0], dict) else ", ".join(
                t for t in (v.get("tags") or []) if isinstance(t, str) and t.startswith("wcag")
            )
            lines.append(f"  [{rule}] {desc}")
            if wcag:
                lines.append(f"    Critère WCAG : {wcag}")
            lines.append(f"    Éléments affectés : {nodes}")
    lines.append(
        "\n(Les outils automatisés couvrent ~30 à 40 % des critères WCAG. "
        "Une évaluation humaine reste nécessaire.)"
    )
    return {"status": "ok", "result": "\n".join(lines)}


class CoanimmMapRequest(BaseModel):
    thread_id: Optional[str] = None
    title: str = "Plan de trajet"
    city: str = "Paris, France"
    waypoints: list  # [{address, lat, lon, annotation, color, symbol}]
    route_segments: list = []  # [{from_idx, to_idx, color, label}]
    output_format: str = "html"  # html (interactif) ou pdf (statique)

@app.post("/api/coanimm/generate_map")
async def coanimm_generate_map(req: CoanimmMapRequest):
    """Génère un plan de trajet pédestre à partir de waypoints géocodés.
    Utilise OpenStreetMap (osmnx) pour le réseau réel, matplotlib pour le rendu,
    contextily pour le fond de carte, et exporte en PDF ou HTML."""
    import os, math
    try:
        import osmnx as ox
        import networkx as nx
        import folium
        from geopy.geocoders import Nominatim
        from geopy.exc import GeocoderTimedOut
    except ImportError as e:
        return {"status": "error", "result": f"Dépendance manquante : {e}. Installez : pip install osmnx folium geopy --break-system-packages"}

    geocoder = Nominatim(user_agent="nimm-map/1.0")
    waypoints = req.waypoints or []
    if len(waypoints) < 2:
        return {"status": "error", "result": "Il faut au moins 2 waypoints pour générer un plan de trajet."}

    # ── 1. Géocodage ──
    resolved = []
    errors = []
    for i, wp in enumerate(waypoints):
        lat = wp.get("lat")
        lon = wp.get("lon")
        addr = wp.get("address", "")
        if lat and lon:
            resolved.append({**wp, "lat": float(lat), "lon": float(lon)})
            continue
        query = f"{addr}, {req.city}" if addr else None
        if not query:
            errors.append(f"Waypoint {i+1} : adresse manquante et coordonnées absentes.")
            continue
        try:
            loc = geocoder.geocode(query, timeout=10)
            if not loc:
                # Repli 1 : extraire le premier élément ressemblant à une rue
                import re as _re
                _rue = _re.search(r'((?:rue|avenue|boulevard|allée|passage|impasse|place|square|voie)\s+[^,]+)', addr, _re.I)
                if _rue:
                    loc = geocoder.geocode(f"{_rue.group(1).strip()}, {req.city}", timeout=10)
            if not loc:
                # Repli 2 : premier segment de l'adresse
                simplified = addr.split(",")[0].strip()
                if simplified and simplified != addr:
                    loc = geocoder.geocode(f"{simplified}, {req.city}", timeout=10)
        except GeocoderTimedOut:
            loc = None
        if loc:
            resolved.append({**wp, "lat": loc.latitude, "lon": loc.longitude, "address": addr or loc.address})
        else:
            errors.append(f"Waypoint {i+1} ({addr!r}) : adresse non trouvée dans OpenStreetMap.")

    if errors and len(resolved) < 2:
        return {"status": "error", "result": "Erreurs de géocodage (trop peu de waypoints résolus) :\n" + "\n".join(errors)}
    # Avertissements non bloquants si au moins 2 waypoints résolus
    warnings_geo = errors[:]
    errors = []

    # ── 2. Réseau OSM autour du tracé ──
    lats = [p["lat"] for p in resolved]
    lons = [p["lon"] for p in resolved]
    center = (sum(lats)/len(lats), sum(lons)/len(lons))
    # Rayon englobant tous les points + 15 % de marge
    radius = max(
        max(abs(lat - center[0]) for lat in lats) * 111320,
        max(abs(lon - center[1]) for lon in lons) * 111320 * math.cos(math.radians(center[0]))
    ) * 1.15
    radius = max(radius, 200)  # minimum 200 m

    try:
        G = ox.graph_from_point(center, dist=int(radius), network_type="walk", simplify=True)
    except Exception as e:
        return {"status": "error", "result": f"Impossible de charger le réseau OSM : {e}"}

    # ── 3. Tracé des segments entre waypoints (réseau réel) ──
    route_edges = []
    for i in range(len(resolved) - 1):
        try:
            n0 = ox.nearest_nodes(G, resolved[i]["lon"],  resolved[i]["lat"])
            n1 = ox.nearest_nodes(G, resolved[i+1]["lon"], resolved[i+1]["lat"])
            path = nx.shortest_path(G, n0, n1, weight="length")
            route_edges.append(path)
        except nx.NetworkXNoPath:
            route_edges.append(None)

    # ── 4. Rendu ──
    COLORS = ["#e74c3c", "#2980b9", "#27ae60", "#8e44ad", "#e67e22"]
    seg_defs = req.route_segments or [{"from_idx": i, "to_idx": i+1,
                                        "color": COLORS[i % len(COLORS)], "label": f"Segment {i+1}"}
                                       for i in range(len(resolved)-1)]

    out_dir = "/tmp/nimm_maps"
    os.makedirs(out_dir, exist_ok=True)
    import time, hashlib
    slug = hashlib.md5(req.title.encode()).hexdigest()[:8]
    fname = f"trajet_{slug}_{int(time.time())}"

    # ── 5. Export HTML (folium — Leaflet interactif) ──
    # Résumé textuel accessible (commun aux deux formats)
    text_lines = [f"Plan généré : {req.title}", f"Ville : {req.city}", ""]
    text_lines.append("Étapes :")
    for i, wp in enumerate(resolved):
        text_lines.append(f"  {i+1}. {wp.get('address','?')}")
        if wp.get("annotation"):
            text_lines.append(f"     → {wp['annotation']}")
    if any(e is None for e in route_edges):
        text_lines.append("")
        text_lines.append("Attention : certains segments n'ont pas pu être tracés sur le réseau pédestre (réseau OSM incomplet dans cette zone).")

    if req.output_format == "pdf":
        # Rendu PDF avec matplotlib (fallback)
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import matplotlib.patches as mpatches
            import contextily as ctx
        except ImportError as e:
            return {"status": "error", "result": f"Dépendance matplotlib manquante pour le PDF : {e}"}

        fig, ax = plt.subplots(figsize=(12, 10))
        fig.patch.set_facecolor("white")
        ox.plot_graph(G, ax=ax, show=False, close=False,
                      node_size=0, edge_color="#cccccc", edge_linewidth=0.5, bgcolor="white")
        legend_patches = []
        for seg in seg_defs:
            fi = seg.get("from_idx", 0)
            color = seg.get("color", "#e74c3c")
            label = seg.get("label", f"Segment {fi+1}")
            if fi < len(route_edges) and route_edges[fi]:
                path_nodes = route_edges[fi]
                xs = [G.nodes[n]["x"] for n in path_nodes]
                ys = [G.nodes[n]["y"] for n in path_nodes]
                ax.plot(xs, ys, color=color, linewidth=3.5, zorder=4, solid_capstyle="round")
                legend_patches.append(mpatches.Patch(color=color, label=label))
        try:
            ctx.add_basemap(ax, crs="EPSG:4326", source=ctx.providers.OpenStreetMap.Mapnik, zoom="auto")
        except Exception:
            pass
        for i, wp in enumerate(resolved):
            ann = wp.get("annotation", wp.get("address", f"Point {i+1}"))
            color = wp.get("color", "#2c3e50")
            ax.plot(wp["lon"], wp["lat"], "o", color=color, markersize=10, zorder=6,
                    markeredgecolor="white", markeredgewidth=1.5)
            ax.annotate(f"{i+1}. {ann}", xy=(wp["lon"], wp["lat"]),
                        xytext=(8, 8), textcoords="offset points", fontsize=8, color="#1a1a1a",
                        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.85, edgecolor="#cccccc"),
                        zorder=7)
        ax.set_title(req.title, fontsize=14, fontweight="bold", pad=12)
        if legend_patches:
            ax.legend(handles=legend_patches, loc="lower right", fontsize=9, framealpha=0.9)
        fig.text(0.01, 0.01, "Fond de carte © OpenStreetMap contributors", fontsize=7, color="#888888")
        pdf_path = f"{out_dir}/{fname}.pdf"
        plt.tight_layout()
        plt.savefig(pdf_path, format="pdf", dpi=150, bbox_inches="tight")
        plt.close(fig)
        text_lines.append(f"\nFichier PDF : {pdf_path}")
        return {"status": "ok", "result": "\n".join(text_lines), "pdf_path": pdf_path}

    else:
        # Rendu HTML interactif avec folium + Leaflet
        m = folium.Map(location=[center[0], center[1]], zoom_start=16, tiles="OpenStreetMap")

        # Tracé des segments
        for seg in seg_defs:
            fi = seg.get("from_idx", 0)
            color = seg.get("color", "#e74c3c")
            label = seg.get("label", f"Segment {fi+1}")
            if fi < len(route_edges) and route_edges[fi]:
                path_nodes = route_edges[fi]
                coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in path_nodes]
                folium.PolyLine(
                    coords, color=color, weight=6, opacity=0.85,
                    tooltip=label
                ).add_to(m)

        # Marqueurs waypoints
        MARKER_COLORS = ["red", "blue", "green", "purple", "orange", "darkred", "darkblue"]
        for i, wp in enumerate(resolved):
            ann = wp.get("annotation", "")
            addr = wp.get("address", f"Point {i+1}")
            popup_html = f"<b>{i+1}. {addr}</b>"
            if ann:
                popup_html += f"<br><i>{ann}</i>"
            marker_color = MARKER_COLORS[i % len(MARKER_COLORS)]
            if i == 0:
                marker_color = "green"
            elif i == len(resolved) - 1:
                marker_color = "red"
            folium.Marker(
                location=[wp["lat"], wp["lon"]],
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"{i+1}. {ann or addr}",
                icon=folium.Icon(color=marker_color, icon="circle", prefix="fa")
            ).add_to(m)

        # Section texte accessible injectée dans l'HTML
        accessible_section = """
<div id="accessible-summary" style="font-family:Arial,sans-serif;max-width:800px;margin:20px auto;padding:16px;border:1px solid #ccc;border-radius:6px;background:#f9f9f9;">
  <h2 style="font-size:1.1rem;margin-top:0;">{title}</h2>
  <p style="color:#555;font-size:0.9rem;">Carte interactive OpenStreetMap. Les étapes ci-dessous sont lisibles par un lecteur d'écran.</p>
  <ol style="font-size:0.95rem;line-height:1.8;">
{items}
  </ol>
  <p style="font-size:0.8rem;color:#888;margin-bottom:0;">Fond de carte © OpenStreetMap contributors. Réseau pédestre réel.</p>
</div>""".format(
            title=req.title,
            items="\n".join(
                f'    <li><strong>{wp.get("address","?")}</strong>'
                + (f' — {wp["annotation"]}' if wp.get("annotation") else "")
                + "</li>"
                for wp in resolved
            )
        )

        html_path = f"{out_dir}/{fname}.html"
        map_html = m._repr_html_()
        full_html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{req.title}</title>
</head>
<body>
{accessible_section}
<div style="margin:0 auto;max-width:1000px;">
{map_html}
</div>
</body>
</html>"""
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(full_html)

        text_lines.append(f"\nFichier HTML : {html_path}")
        text_lines.append("Ouvrez ce fichier dans un navigateur pour voir la carte interactive.")
        text_lines.append("La section texte en haut du fichier liste toutes les étapes pour votre lecteur d'écran.")
        if warnings_geo:
            text_lines.insert(0, "⚠️ Certains waypoints n'ont pas pu être géocodés et ont été ignorés :\n" + "\n".join(warnings_geo) + "\n")
        return {"status": "ok", "result": "\n".join(text_lines), "html_path": html_path, "warnings": warnings_geo}

class CoanimmPathRequest(BaseModel):
    path: str

@app.get("/api/coanimm/paths")
async def coanimm_paths_list():
    """Liste les dossiers autorisés en écriture pour CoaNIMM."""
    import core.database as _db
    return {"paths": _db.list_coanimm_paths()}

@app.post("/api/coanimm/paths")
async def coanimm_paths_add(req: CoanimmPathRequest):
    """Autorise un dossier en écriture (doit exister)."""
    import core.database as _db, os as _os
    p = (req.path or "").strip()
    if not p:
        return {"status": "error", "message": "Chemin vide."}
    if not _os.path.isdir(p):
        return {"status": "error", "message": "Ce dossier n'existe pas : " + p}
    return {"status": "ok", "paths": _db.add_coanimm_path(p)}

@app.delete("/api/coanimm/paths")
async def coanimm_paths_remove(req: CoanimmPathRequest):
    """Retire un dossier autorisé."""
    import core.database as _db
    return {"status": "ok", "paths": _db.remove_coanimm_path(req.path or "")}


class CoanimmHistoryAdd(BaseModel):
    consigne: str
    status: Optional[str] = "ok"
    summary: Optional[str] = ""
    returncode: Optional[int] = None
    files_count: Optional[int] = 0

@app.get("/api/coanimm/history")
async def coanimm_history_list():
    """Journal global des tâches CoaNIMM (indépendant du fil)."""
    import core.database as _db
    return {"history": _db.list_coanimm_history()}

@app.post("/api/coanimm/history")
async def coanimm_history_add(req: CoanimmHistoryAdd):
    """Enregistre une tâche CoaNIMM terminée dans le journal."""
    import core.database as _db
    hist = _db.add_coanimm_history(req.consigne, req.status or "ok", req.summary or "",
                                   req.returncode, req.files_count or 0)
    return {"status": "ok", "history": hist}

@app.delete("/api/coanimm/history")
async def coanimm_history_clear():
    """Vide le journal des tâches CoaNIMM."""
    import core.database as _db
    _db.clear_coanimm_history()
    return {"status": "ok", "history": []}

class CoanimmWfFromHistoryReq(BaseModel):
    consignes: list = []

@app.post("/api/coanimm/workflow_from_history")
async def coanimm_workflow_from_history(req: CoanimmWfFromHistoryReq):
    """Fait correspondre des consignes (tâches de l'historique) aux skills validés
    les plus proches, pour PRÉ-composer un workflow. N'enregistre rien : renvoie la
    correspondance ; l'utilisateur valide ensuite dans le compositeur de workflow."""
    from modules.coanimm import match_skills_for_consignes
    return {"status": "ok", "matches": match_skills_for_consignes(req.consignes or [])}

class CoanimmCapabilityRequest(BaseModel):
    capability: str

@app.get("/api/coanimm/capabilities")
async def coanimm_capabilities_list():
    """Capacités accordées durablement + liste des capacités accordables (libellés)."""
    import core.database as _db
    from modules.coanimm_safety import CAPABILITY_LABELS
    grantable = [{"capability": c, "label": CAPABILITY_LABELS.get(c, c)}
                 for c in sorted(_db._COANIMM_GRANTABLE_CAPS)]
    return {"granted": _db.list_coanimm_capabilities(), "grantable": grantable,
            "is_owner": _db.is_current_user_admin()}

@app.post("/api/coanimm/capabilities")
async def coanimm_capabilities_add(req: CoanimmCapabilityRequest):
    """Accorde durablement une capacité (réseau / programme / e-mail). Réservé au propriétaire (admin)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire (profil administrateur) peut accorder durablement une capacité. Tu peux l'autoriser « pour cette fois » au moment de l'exécution.")
    return {"status": "ok", "granted": _db.add_coanimm_capability(req.capability or "")}

@app.delete("/api/coanimm/capabilities")
async def coanimm_capabilities_remove(req: CoanimmCapabilityRequest):
    """Retire une capacité accordée. Réservé au propriétaire (admin)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire (profil administrateur) peut retirer une capacité accordée durablement.")
    return {"status": "ok", "granted": _db.remove_coanimm_capability(req.capability or "")}

class CoanimmPreviewReq(BaseModel):
    code: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/preview")
async def coanimm_preview(req: CoanimmPreviewReq):
    """Analyse STATIQUE d'un script avant exécution (n'exécute rien) : capacités,
    dossiers d'écriture autorisés, actions bloquées/sensibles. Aperçu accessible."""
    import core.database as _db
    from modules.coanimm_safety import classify_for_execution, capabilities_of, CAPABILITY_LABELS
    code = req.code or ""
    risks = classify_for_execution(code)
    caps = capabilities_of(code)
    return {
        "capabilities": [{"capability": c, "label": CAPABILITY_LABELS.get(c, c)} for c in caps],
        "allowed_paths": (_db.list_coanimm_paths() if "ecriture" in caps else []),
        "blocked": [r.get("message", "") for r in risks.get("blocked", [])],
        "needs_confirmation": [r.get("message", "") for r in risks.get("needs_confirmation", [])],
    }

class CoanimmSkillUpdateReq(BaseModel):
    label: Optional[str] = None
    description: Optional[str] = None
    mots_cles: Optional[list] = None
    corps: Optional[str] = None

@app.post("/api/coanimm/skills/{skill_id}/update")
async def coanimm_skill_update(skill_id: str, req: CoanimmSkillUpdateReq):
    """Met à jour un skill validé (incrémente la version ; script et capacités préservés)."""
    from modules.coanimm import update_skill
    res = update_skill(skill_id, req.label, req.description, req.mots_cles, req.corps)
    if res.get("status") == "error":
        raise HTTPException(404, res.get("message", "Skill introuvable."))
    return res

@app.delete("/api/coanimm/skills/{skill_id}")
async def coanimm_skill_delete(skill_id: str):
    """Supprime un skill validé."""
    import core.database as _db
    _db.delete_prompt(skill_id)
    return {"status": "ok"}

@app.delete("/api/coanimm/workspace")
async def coanimm_workspace_purge():
    """Vide l'espace de travail CoaNIMM (fichiers produits). Action explicite."""
    from modules.coanimm import purge_workspace
    return purge_workspace()

# ── Journal de sécurité CoaNIMM (audit des exécutions) ──
@app.get("/api/coanimm/security_log")
async def coanimm_security_log_list():
    """Journal d'audit des exécutions CoaNIMM (date, capacités, dossiers, fichiers…)."""
    import core.database as _db
    return {"log": _db.list_coanimm_security_log(), "is_owner": _db.is_current_user_admin()}

@app.delete("/api/coanimm/security_log")
async def coanimm_security_log_clear():
    """Efface le journal de sécurité. Réservé au propriétaire (administrateur)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire (administrateur) peut effacer le journal de sécurité.")
    _db.clear_coanimm_security_log()
    return {"status": "ok", "log": []}

# ── Catalogue d'outils CoaNIMM (activables/désactivables) ──
_COANIMM_TOOLS = [
    {"tool": "web", "label": "Recherche web", "category": "Recherche & web"},
    {"tool": "github", "label": "Recherche GitHub", "category": "Recherche & web"},
    {"tool": "read_url", "label": "Lire une page web", "category": "Recherche & web"},
    {"tool": "doc_search", "label": "Consulter la base de connaissances", "category": "Documents"},
    {"tool": "extract_text", "label": "Extraire le texte d'un document", "category": "Documents"},
    {"tool": "read_pdf_visual", "label": "Lire un PDF visuellement (mise en page, tableaux, scans)", "category": "Documents"},
    {"tool": "ask_documents", "label": "Interroger la base de connaissances avec citations", "category": "Documents"},
    {"tool": "describe_video", "label": "Décrire une vidéo (fichier ou lien)", "category": "Images"},
    {"tool": "video_transcript", "label": "Lire le texte d'une vidéo (sous-titres)", "category": "Images"},
    {"tool": "describe_audio", "label": "Décrire un document sonore (ton, bruits, musique)", "category": "Audio & voix"},
    {"tool": "pin_document", "label": "Épingler un document et l'interroger (cache Gemini)", "category": "Documents"},
    {"tool": "thread_document", "label": "Attacher un document à la conversation", "category": "Documents"},
    {"tool": "veille", "label": "Recherche par le sens et sujets de veille (Exa)", "category": "Recherche & web"},
    {"tool": "make_document", "label": "Créer un document accessible (docx/pdf/epub/pptx)", "category": "Documents"},
    {"tool": "merge_pdf", "label": "Fusionner des PDF", "category": "Documents"},
    {"tool": "split_pdf", "label": "Découper / extraire des pages PDF", "category": "Documents"},
    {"tool": "pdf_from_images", "label": "PDF à partir d'images", "category": "Documents"},
    {"tool": "read_table", "label": "Lire un tableau (CSV/TSV)", "category": "Documents"},
    {"tool": "transcribe", "label": "Transcrire un audio", "category": "Audio & voix"},
    {"tool": "speak", "label": "Donner la voix (texte → audio)", "category": "Audio & voix"},
    {"tool": "audio_overview", "label": "Résumé audio (2 voix)", "category": "Audio & voix"},
    {"tool": "make_daisy", "label": "Livre audio DAISY 2.02 (Victor Reader, AMIS…)", "category": "Audio & voix"},
    {"tool": "ask_llm", "label": "Sous-tâche IA", "category": "Texte & langue"},
    {"tool": "translate", "label": "Traduire", "category": "Texte & langue"},
    {"tool": "expurgate", "label": "Expurger / adapter pour enfants", "category": "Texte & langue"},
    {"tool": "simplify", "label": "Simplifier (FALC)", "category": "Texte & langue"},
    {"tool": "anonymize", "label": "Anonymiser un texte", "category": "Texte & langue"},
    {"tool": "expurgate_doc", "label": "Expurger un document entier", "category": "Documents"},
    {"tool": "ocr_document", "label": "OCR Mistral (PDF/image → texte structuré)", "category": "Documents"},
    {"tool": "mistral_speak", "label": "Synthèse vocale Mistral (voix preset ou clonage)", "category": "Audio & voix"},
    {"tool": "image", "label": "Génération d'image", "category": "Images"},
    {"tool": "coloring", "label": "Coloriage (enfants)", "category": "Images"},
    {"tool": "describe_image", "label": "Décrire une image", "category": "Images"},
    {"tool": "resize_image", "label": "Redimensionner / convertir une image", "category": "Images"},
    {"tool": "qr_code", "label": "Générer un QR code (texte, URL, vCard, Wi-Fi…)", "category": "Utilitaires"},
    {"tool": "wikipedia", "label": "Rechercher sur Wikipedia / Wikimédia", "category": "Recherche & web"},
    {"tool": "wikidata", "label": "Interroger Wikidata (données structurées)", "category": "Recherche & web"},
    {"tool": "sirene", "label": "Annuaire entreprises (INSEE Sirene)", "category": "Recherche & web"},
    {"tool": "annuaire", "label": "Annuaire du service public", "category": "Recherche & web"},
    {"tool": "europeana", "label": "Europeana (patrimoine numérisé)", "category": "Recherche & web"},
    {"tool": "deepl", "label": "Traduire avec DeepL", "category": "Texte & langue"},
    {"tool": "datagouv", "label": "Recherche data.gouv.fr", "category": "Recherche & web"},
    {"tool": "meteo", "label": "Météo (Open-Meteo, sans clé)", "category": "Recherche & web"},
    {"tool": "mistral_agent", "label": "Invoquer un agent Mistral", "category": "Agents"},
    {"tool": "mistral_list_agents", "label": "Lister les agents Mistral disponibles", "category": "Agents"},
]

class CoanimmToolToggleReq(BaseModel):
    tool: str
    enabled: bool = True

@app.get("/api/coanimm/tools")
async def coanimm_tools_list():
    """Liste les outils de l'agent et leur état (activé/désactivé)."""
    import core.database as _db
    disabled = set(_db.list_coanimm_disabled_tools())
    tools = [{"tool": t["tool"], "label": t["label"], "category": t.get("category", "Autres"),
              "enabled": t["tool"] not in disabled}
             for t in _COANIMM_TOOLS]
    return {"tools": tools}

@app.post("/api/coanimm/tools")
async def coanimm_tools_toggle(req: CoanimmToolToggleReq):
    """Active ou désactive un outil de l'agent."""
    import core.database as _db
    if req.tool not in {t["tool"] for t in _COANIMM_TOOLS}:
        raise HTTPException(400, "Outil inconnu.")
    return {"status": "ok", "disabled": _db.set_coanimm_tool_enabled(req.tool, req.enabled)}

# ── Outils CoaNIMM additionnels (lecture seule / local) ──
class CoanimmDocSearchReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None
class CoanimmExtractTextReq(BaseModel):
    path: str = ""
    thread_id: Optional[str] = None
class CoanimmAskLlmReq(BaseModel):
    prompt: str = ""
    system: str = ""
    thread_id: Optional[str] = None
class CoanimmReadUrlReq(BaseModel):
    url: str = ""
    thread_id: Optional[str] = None
class CoanimmVideoTranscriptReq(BaseModel):
    url: str = ""
    langues: str = ""      # « fr,en » : ordre de préférence. Vide = défaut (fr puis en).
    ranger: bool = False   # verser les sous-titres dans la base de connaissances
    thread_id: Optional[str] = None

@app.post("/api/coanimm/doc_search")
async def coanimm_doc_search(req: CoanimmDocSearchReq):
    """Interroge la base de connaissances (RAG) pour un script CoaNIMM. Local."""
    import core.database as _db
    if "doc_search" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil base de connaissances désactivé dans les réglages CoaNIMM]"}
    from modules.enrichissement import search_documents
    q = (req.query or "").strip()
    if not q:
        return {"result": "(requête vide)"}
    passages = search_documents(q, k=5)
    if not passages:
        return {"result": "[Aucun document ne correspond à cette requête.]"}
    blocs = []
    for pp in passages:
        titre = pp.get("titre") or "Document"
        src = pp.get("source") or ""
        blocs.append(f"[{titre} — {src}]\n{pp.get('passage', '')}")
    return {"result": "\n\n".join(blocs)[:6000]}

@app.post("/api/coanimm/extract_text")
async def coanimm_extract_text(req: CoanimmExtractTextReq):
    """Extrait le texte d'un document (PDF/Word/ODT/RTF/EPUB/HTML/image+OCR). Lecture seule."""
    import core.database as _db, os as _os, asyncio as _aio, functools as _ft
    if "extract_text" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil extraction de texte désactivé dans les réglages CoaNIMM]"}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"result": f"[Fichier introuvable : {path}]"}
    try:
        from modules.enrichissement import extract_any, mistral_key_from_settings
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        mkey = mistral_key_from_settings(settings)
        text = await _aio.get_event_loop().run_in_executor(
            None, _ft.partial(extract_any, path, _os.path.basename(path), mistral_key=mkey))
    except Exception as e:
        return {"result": f"[Erreur extraction : {e}]"}
    return {"result": (text or "")[:200000]}

@app.post("/api/coanimm/ask_llm")
async def coanimm_ask_llm(req: CoanimmAskLlmReq):
    """Sous-tâche IA pour un script CoaNIMM : résumer/classer/traduire. Provider configuré."""
    import core.database as _db
    if "ask_llm" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil sous-tâche IA désactivé dans les réglages CoaNIMM]"}
    prompt = (req.prompt or "").strip()
    if not prompt:
        return {"result": "(prompt vide)"}
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        out = await call_llm(
            messages=[{"role": "user", "content": prompt[:12000]}],
            provider=settings.get("provider", "deepseek"),
            model=settings.get("model"),
            system_prompt=(req.system or "Tu es un assistant concis et factuel.")[:2000],
            max_tokens=1500,
            temperature=0.3,
            api_keys=settings.get("api_keys", {}),
        )
    except Exception as e:
        return {"result": f"[Erreur sous-tâche IA : {e}]"}
    return {"result": (out or "")[:8000]}

@app.post("/api/coanimm/read_url")
async def coanimm_read_url(req: CoanimmReadUrlReq):
    """Extrait le texte principal d'une URL précise (anti-SSRF via net_guard)."""
    import core.database as _db, asyncio as _aio, functools as _ft
    if "read_url" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil lecture de page web désactivé dans les réglages CoaNIMM]"}
    url = (req.url or "").strip()
    if not url:
        return {"result": "(URL vide)"}
    try:
        from modules.enrichissement import extract_url
        titre, texte = await _aio.get_event_loop().run_in_executor(
            None, _ft.partial(extract_url, url))
    except Exception as e:
        return {"result": f"[Erreur lecture URL : {e}]"}
    if not texte:
        return {"result": "[Aucun contenu exploitable à cette adresse.]"}
    head = (f"# {titre}\n" if titre else "")
    return {"result": (head + texte)[:8000]}

@app.post("/api/coanimm/video_transcript")
async def coanimm_video_transcript(req: CoanimmVideoTranscriptReq):
    """Lit le TEXTE (les sous-titres) d'une vidéo : le propos, sans l'image.

    Beaucoup moins coûteux que /describe_video, qui envoie la vidéo à Gemini :
    ici aucune clé d'API n'est nécessaire, et le texte peut être rangé dans la
    base de connaissances pour devenir interrogeable comme un document.
    """
    import core.database as _db, asyncio as _aio
    if "video_transcript" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil lecture de vidéo (sous-titres) désactivé dans les réglages CoaNIMM]"}
    url = (req.url or "").strip()
    if not url:
        return {"result": "(lien de vidéo vide)"}
    langues = tuple(x.strip() for x in (req.langues or "").split(",") if x.strip())
    try:
        from modules import youtube as _yt
        lecture = _yt.lire_et_verser if req.ranger else _yt.lire_sous_titres
        res = await _aio.to_thread(lecture, url, langues or None)
    except Exception as e:
        return {"result": f"[Erreur lecture des sous-titres : {e}]"}
    if not res.get("ok"):
        return {"result": f"[Vidéo] {res.get('erreur') or 'Lecture impossible.'}"}
    entete = []
    if res.get("titre"):
        entete.append(res["titre"])
    if res.get("chaine"):
        entete.append(f"chaîne : {res['chaine']}")
    if res.get("duree_texte"):
        entete.append(f"durée : {res['duree_texte']}")
    entete.append("sous-titres en %s%s"
                  % (res.get("langue") or "?",
                     " (automatiques)" if res.get("auto") else ""))
    if req.ranger:
        entete.append("rangé dans la base de connaissances : %s"
                      % ("oui" if res.get("verse") else "NON"))
    fiche = "[Vidéo — %s]" % " | ".join(entete)
    return {"result": (fiche + chr(10) * 2 + (res.get("texte") or ""))[:200000]}

@app.get("/api/video/maj")
async def video_maj(verifier: int = 0):
    """État de yt-dlp : à jour, périmé, ou indéterminé. N'INSTALLE RIEN.

    `verifier=1` force une nouvelle interrogation du catalogue Python ; sinon,
    la réponse en cache (6 h) est rendue telle quelle.
    """
    import asyncio as _aio
    from modules import youtube as _yt
    return await _aio.to_thread(_yt.maj_disponible, bool(verifier))

@app.post("/api/video/maj/installer")
async def video_maj_installer():
    """Installe la dernière version de yt-dlp — SUR UN CLIC, jamais tout seul.

    Pourquoi ce paquet-là et pas les autres : c'est le SEUL dont la péremption
    casse la fonction, parce qu'il parle à des sites tiers qui changent leurs
    défenses. Une version ancienne de numpy ou de whisper tourne des années.

    Mettre à jour tout `requirements.txt` automatiquement serait un autre sujet,
    et un vrai risque : versions épinglées qui sautent, plusieurs gigaoctets
    retéléchargés. On ne le fait pas.
    """
    import asyncio as _aio
    from modules import youtube as _yt
    return await _aio.to_thread(_yt.mettre_a_jour)

class CoanimmTranslateReq(BaseModel):
    text: str = ""
    target_lang: str = "anglais"
    thread_id: Optional[str] = None
class CoanimmExpurgateReq(BaseModel):
    text: str = ""
    consigne: str = ""
    thread_id: Optional[str] = None
class CoanimmColoringReq(BaseModel):
    subject: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/translate")
async def coanimm_translate(req: CoanimmTranslateReq):
    """Traduit un texte (provider configuré). Local au serveur NIMM."""
    import core.database as _db
    if "translate" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil traduction désactivé dans les réglages CoaNIMM]"}
    text = (req.text or "").strip()
    if not text:
        return {"result": "(texte vide)"}
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        out = await call_llm(
            messages=[{"role": "user", "content": text[:12000]}],
            provider=settings.get("provider", "deepseek"),
            model=settings.get("model"),
            system_prompt=f"Traduis fidèlement le texte de l'utilisateur en {req.target_lang or 'anglais'}. Conserve le sens, le registre et la mise en forme. Réponds UNIQUEMENT par la traduction, sans commentaire.",
            max_tokens=2000, temperature=0.2,
            api_keys=settings.get("api_keys", {}),
        )
    except Exception as e:
        return {"result": f"[Erreur traduction : {e}]"}
    return {"result": (out or "")[:12000]}

@app.post("/api/coanimm/expurgate")
async def coanimm_expurgate(req: CoanimmExpurgateReq):
    """Produit une version adaptée aux enfants d'un texte (expurgée, éventuellement abrégée)."""
    import core.database as _db
    if "expurgate" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil expurgation désactivé dans les réglages CoaNIMM]"}
    text = (req.text or "").strip()
    if not text:
        return {"result": "(texte vide)"}
    consigne = (req.consigne or "").strip()
    _sys = ("Tu adaptes un texte pour le rendre adapté aux enfants. Produis une version "
            "expurgée et, si demandé, abrégée : retire ou adoucis les scènes de violence "
            "explicite, de sexualité, d'horreur graphique, de cruauté, ainsi que le langage "
            "grossier, tout en PRÉSERVANT l'histoire, son fil, ses personnages et sa valeur "
            "littéraire. N'ajoute aucun contenu inventé. Conserve la langue d'origine. "
            "Réponds UNIQUEMENT par le texte adapté, sans préambule ni commentaire.")
    if consigne:
        _sys += " Consigne supplémentaire de l'utilisateur : " + consigne[:500]
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        out = await call_llm(
            messages=[{"role": "user", "content": text[:14000]}],
            provider=settings.get("provider", "deepseek"),
            model=settings.get("model"),
            system_prompt=_sys,
            max_tokens=3000, temperature=0.3,
            api_keys=settings.get("api_keys", {}),
        )
    except Exception as e:
        return {"result": f"[Erreur expurgation : {e}]"}
    return {"result": (out or "")[:16000]}

@app.post("/api/coanimm/coloring_page")
async def coanimm_coloring_page(req: CoanimmColoringReq):
    """Génère un coloriage (dessin au trait N&B) sur un sujet, sauvegardé dans le workspace."""
    import core.database as _db, os as _os, time as _time
    if "coloring" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil coloriage désactivé dans les réglages CoaNIMM."}
    subject = (req.subject or "").strip()
    if not subject:
        return {"status": "error", "message": "Le sujet est vide."}
    from core.engine import generate_image
    from core.hub import load_settings
    from modules.coanimm import _workspace_dir
    settings = load_settings(req.thread_id)
    api_keys = settings.get("api_keys", {})
    img_provider = settings.get("provider_routing", {}).get("image", "gemini")
    prompt = ("Coloring book page, black and white line art, bold clean outlines, no shading, "
              "no grayscale, pure white background, simple and friendly, suitable for young children: " + subject)
    try:
        result = await generate_image(prompt, img_provider, api_keys)
    except Exception as e:
        return {"status": "error", "message": str(e)}
    workdir = _workspace_dir(req.thread_id)
    filename = f"coloriage_{int(_time.time())}.png"
    filepath = _os.path.join(workdir, filename)
    try:
        if result.get("b64"):
            import base64 as _b64
            with open(filepath, "wb") as _f:
                _f.write(_b64.b64decode(result["b64"]))
        elif result.get("url"):
            from modules.net_guard import telecharger_image
            with open(filepath, "wb") as _f:
                _f.write(await asyncio.to_thread(telecharger_image, result["url"]))
        else:
            return {"status": "error", "message": "Aucune donnée image reçue du provider."}
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde échouée : {e}"}
    print(f"[COANIMM] Coloriage généré → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename}

class CoanimmMakeDocReq(BaseModel):
    title: str = ""
    sections: list = []
    fmt: str = "docx"
    lang: str = "fr"
    thread_id: Optional[str] = None

@app.post("/api/coanimm/make_document")
async def coanimm_make_document(req: CoanimmMakeDocReq):
    """Crée un document ACCESSIBLE (docx/pdf/epub/html/txt) dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time, re as _re
    if "make_document" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil création de document désactivé dans les réglages CoaNIMM."}
    try:
        from modules.accessible_doc import build_document
        from modules.coanimm import _workspace_dir
        data, ext = build_document(req.title or "Document", req.sections or [], fmt=req.fmt or "docx", lang=req.lang or "fr")
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Erreur création document : {e}"}
    workdir = _workspace_dir(req.thread_id)
    _os.makedirs(workdir, exist_ok=True)
    base = _re.sub(r"[^\w\-]+", "_", (req.title or "document").strip())[:50] or "document"
    filename = f"{base}_{int(_time.time())}.{ext}"
    filepath = _os.path.join(workdir, filename)
    try:
        with open(filepath, "wb") as _f:
            _f.write(data)
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde échouée : {e}"}
    print(f"[COANIMM] Document généré → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename}

class CoanimmMakeDaisyReq(BaseModel):
    title: str = ""
    sections: list = []
    lang: str = "fr"
    voice: str = ""
    style: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/make_daisy")
async def coanimm_make_daisy(req: CoanimmMakeDaisyReq):
    """Crée un livre DAISY 2.02 (ZIP .daisy) dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time, re as _re
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    if "make_daisy" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil DAISY désactivé dans les réglages CoaNIMM."}
    voice = (req.voice or "").strip()
    style = (req.style or "").strip()
    if not voice:
        voice = get_setting("tts_voice", "ff_siwis")
    if not style and voice.startswith("gemini:"):
        style = get_setting("gemini_tts_style", "")
    # Lire la cle Mistral avant le thread executor (ContextVar)
    _voxtral_key = ""
    if voice.startswith("voxtral:"):
        try:
            from core.database import get_api_keys_effectives
            _voxtral_key = (get_api_keys_effectives().get("mistral") or "").strip()
        except Exception:
            pass
    if voice.startswith("elevenlabs:"):
        _voxtral_key = get_external_key("elevenlabs")
    try:
        from modules.daisy import build_daisy
        from modules.coanimm import _workspace_dir
        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(
            None,
            lambda: build_daisy(
                req.title or "Document",
                req.sections or [],
                lang=req.lang or "fr",
                voice=voice,
                style=style,
                api_key=_voxtral_key,
            )
        )
    except RuntimeError as e:
        return {"status": "error", "message": str(e)}
    except Exception as e:
        return {"status": "error", "message": f"Erreur création DAISY : {e}"}
    workdir = _workspace_dir(req.thread_id)
    _os.makedirs(workdir, exist_ok=True)
    base = _re.sub(r"[^\w\-]+", "_", (req.title or "livre").strip())[:50] or "livre"
    filename = f"{base}_{int(_time.time())}.daisy"
    filepath = _os.path.join(workdir, filename)
    try:
        with open(filepath, "wb") as _f:
            _f.write(data)
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde échouée : {e}"}
    print(f"[COANIMM] Livre DAISY 2.02 généré → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename}

class CoanimmTranscribeReq(BaseModel):
    path: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/transcribe")
async def coanimm_transcribe(req: CoanimmTranscribeReq):
    """Transcrit un fichier audio (Whisper local) pour un script CoaNIMM. Lecture seule, local."""
    import core.database as _db, os as _os, asyncio as _aio, functools as _ft
    if "transcribe" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil transcription désactivé dans les réglages CoaNIMM]"}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"result": f"[Fichier introuvable : {path}]"}
    try:
        stt = get_stt()
        res = await _aio.get_event_loop().run_in_executor(None, _ft.partial(stt.transcribe_file, path))
    except Exception as e:
        return {"result": f"[Erreur transcription : {e}]"}
    if isinstance(res, dict):
        if res.get("status") == "ok":
            return {"result": (res.get("text", "") or "")[:16000]}
        return {"result": "[Erreur transcription : " + str(res.get("message") or res.get("error") or "?") + "]"}
    return {"result": str(res)[:16000]}

class CoanimmSpeakReq(BaseModel):
    text: str = ""
    voice: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/speak")
async def coanimm_speak(req: CoanimmSpeakReq):
    """Synthétise un texte en audio (TTS) et l'enregistre dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time, asyncio as _aio, functools as _ft
    if "speak" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil synthèse vocale désactivé dans les réglages CoaNIMM."}
    text = (req.text or "").strip()
    if not text:
        return {"status": "error", "message": "Le texte est vide."}
    try:
        from modules.tts import synthesize, DEFAULT_VOICE
        from modules.coanimm import _workspace_dir
        voice = (req.voice or "").strip() or DEFAULT_VOICE
        data, media = await _aio.get_event_loop().run_in_executor(
            None, _ft.partial(synthesize, text[:8000], voice, api_key=(
                get_external_key("elevenlabs") if voice.startswith("elevenlabs:") else "")))
    except Exception as e:
        return {"status": "error", "message": f"Erreur synthèse vocale : {e}"}
    if not data:
        return {"status": "error", "message": "La synthèse n'a produit aucun son (voix indisponible ?)."}
    ext = "mp3" if media == "audio/mpeg" else "wav"
    workdir = _workspace_dir(req.thread_id)
    _os.makedirs(workdir, exist_ok=True)
    filename = f"audio_{int(_time.time())}.{ext}"
    filepath = _os.path.join(workdir, filename)
    try:
        with open(filepath, "wb") as _f:
            _f.write(data)
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde échouée : {e}"}
    print(f"[COANIMM] Audio généré → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename}

class CoanimmDescribeImageReq(BaseModel):
    path: str = ""
    prompt: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/describe_image")
async def coanimm_describe_image(req: CoanimmDescribeImageReq):
    """Décrit une image (texte alternatif accessible) via le modèle de vision. Lecture seule."""
    import core.database as _db, os as _os, base64 as _b64
    if "describe_image" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil description d'image désactivé dans les réglages CoaNIMM]"}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"result": f"[Fichier introuvable : {path}]"}
    try:
        with open(path, "rb") as _f:
            raw = _f.read()
        ext = _os.path.splitext(path)[1].lower().lstrip(".")
        media = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                 "gif": "image/gif", "webp": "image/webp"}.get(ext, "image/png")
        b64 = _b64.b64encode(raw).decode("ascii")
        from core.engine import call_vision
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        vprov = settings.get("provider_routing", {}).get("vision", "gemini")
        _pm = get_setting('pixtral_model', 'ministral-14b-latest') if vprov == 'mistral' else None
        prompt = (req.prompt or "").strip() or "Décris cette image de façon précise et concise, comme un texte alternatif accessible, en français."
        out = await call_vision(b64, media, prompt, vprov, settings.get("api_keys", {}), vision_model=_pm)
    except Exception as e:
        return {"result": f"[Erreur description image : {e}]"}
    return {"result": (out or "")[:6000]}

class CoanimmSimplifyReq(BaseModel):
    text: str = ""
    niveau: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/simplify")
async def coanimm_simplify(req: CoanimmSimplifyReq):
    """Réécrit un texte en langage simple (FALC — Facile À Lire et à Comprendre)."""
    import core.database as _db
    if "simplify" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil simplification désactivé dans les réglages CoaNIMM]"}
    text = (req.text or "").strip()
    if not text:
        return {"result": "(texte vide)"}
    _sys = ("Réécris le texte de l'utilisateur en FRANÇAIS FACILE À LIRE ET À COMPRENDRE (FALC) : "
            "phrases courtes (une idée par phrase), mots simples et courants, voix active, pas de jargon "
            "ni d'abréviations, explique les mots difficiles entre parenthèses, garde le sens et les "
            "informations importantes. Réponds UNIQUEMENT par le texte simplifié.")
    if (req.niveau or "").strip():
        _sys += " Niveau visé : " + req.niveau.strip()[:200] + "."
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        out = await call_llm(
            messages=[{"role": "user", "content": text[:12000]}],
            provider=settings.get("provider", "deepseek"),
            model=settings.get("model"),
            system_prompt=_sys, max_tokens=2500, temperature=0.3,
            api_keys=settings.get("api_keys", {}),
        )
    except Exception as e:
        return {"result": f"[Erreur simplification : {e}]"}
    return {"result": (out or "")[:14000]}

class CoanimmResizeImageReq(BaseModel):
    path: str = ""
    max_width: int = 1200
    fmt: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/resize_image")
async def coanimm_resize_image(req: CoanimmResizeImageReq):
    """Redimensionne et/ou convertit une image, l'enregistre dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time
    if "resize_image" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil redimensionnement d'image désactivé dans les réglages CoaNIMM."}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"status": "error", "message": f"Fichier introuvable : {path}"}
    try:
        from PIL import Image
        from modules.coanimm import _workspace_dir
        img = Image.open(path)
        mw = max(16, int(req.max_width or 1200))
        if img.width > mw:
            ratio = mw / float(img.width)
            img = img.resize((mw, max(1, int(img.height * ratio))))
        fmt = (req.fmt or "").strip().lower().lstrip(".") or (_os.path.splitext(path)[1].lower().lstrip(".") or "png")
        _map = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP", "gif": "GIF", "bmp": "BMP", "tiff": "TIFF"}
        pilfmt = _map.get(fmt, "PNG")
        if pilfmt == "JPEG" and img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")
        workdir = _workspace_dir(req.thread_id)
        _os.makedirs(workdir, exist_ok=True)
        ext = "jpg" if pilfmt == "JPEG" else fmt
        filename = f"image_{int(_time.time())}.{ext}"
        filepath = _os.path.join(workdir, filename)
        img.save(filepath, format=pilfmt)
    except Exception as e:
        return {"status": "error", "message": f"Erreur redimensionnement : {e}"}
    print(f"[COANIMM] Image redimensionnée → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename}

class CoanimmAnonymizeReq(BaseModel):
    text: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/anonymize")
async def coanimm_anonymize(req: CoanimmAnonymizeReq):
    """Masque les données personnelles d'un texte (anonymisation)."""
    import core.database as _db
    if "anonymize" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil anonymisation désactivé dans les réglages CoaNIMM]"}
    text = (req.text or "").strip()
    if not text:
        return {"result": "(texte vide)"}
    _sys = ("Anonymise le texte de l'utilisateur : remplace les données personnelles "
            "(noms et prénoms de personnes, adresses postales, e-mails, numéros de téléphone, "
            "numéros de sécurité sociale, IBAN, dates de naissance, immatriculations) par des "
            "marqueurs génériques entre crochets : [NOM], [EMAIL], [TÉLÉPHONE], [ADRESSE], [DATE], etc. "
            "Garde le reste du texte intact et lisible. Réponds UNIQUEMENT par le texte anonymisé.")
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        out = await call_llm(
            messages=[{"role": "user", "content": text[:12000]}],
            provider=settings.get("provider", "deepseek"), model=settings.get("model"),
            system_prompt=_sys, max_tokens=2500, temperature=0.1,
            api_keys=settings.get("api_keys", {}),
        )
    except Exception as e:
        return {"result": f"[Erreur anonymisation : {e}]"}
    return {"result": (out or "")[:14000]}

class CoanimmMergePdfReq(BaseModel):
    paths: list = []
    name: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/merge_pdf")
async def coanimm_merge_pdf(req: CoanimmMergePdfReq):
    """Fusionne plusieurs PDF en un seul, enregistré dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time, re as _re
    if "merge_pdf" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil fusion PDF désactivé dans les réglages CoaNIMM."}
    paths = [pp for pp in (req.paths or []) if isinstance(pp, str) and pp.strip()]
    valid = [pp for pp in paths if _os.path.isfile(pp)]
    if not valid:
        return {"status": "error", "message": "Aucun fichier PDF valide fourni."}
    try:
        from pypdf import PdfWriter
        from modules.coanimm import _workspace_dir
        w = PdfWriter()
        for _pp in valid:
            w.append(_pp)
        workdir = _workspace_dir(req.thread_id)
        _os.makedirs(workdir, exist_ok=True)
        base = _re.sub(r"[^\w\-]+", "_", (req.name or "fusion").strip())[:50] or "fusion"
        filename = f"{base}_{int(_time.time())}.pdf"
        filepath = _os.path.join(workdir, filename)
        with open(filepath, "wb") as _f:
            w.write(_f)
    except Exception as e:
        return {"status": "error", "message": f"Erreur fusion PDF : {e}"}
    print(f"[COANIMM] PDF fusionné ({len(valid)}) → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename, "count": len(valid)}

class CoanimmSplitPdfReq(BaseModel):
    path: str = ""
    pages: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/split_pdf")
async def coanimm_split_pdf(req: CoanimmSplitPdfReq):
    """Extrait des pages d'un PDF (ex. pages='1-3,5') dans un nouveau PDF."""
    import core.database as _db, os as _os, time as _time, re as _re
    if "split_pdf" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil découpe PDF désactivé dans les réglages CoaNIMM."}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"status": "error", "message": f"Fichier introuvable : {path}"}
    try:
        from pypdf import PdfReader, PdfWriter
        from modules.coanimm import _workspace_dir
        reader = PdfReader(path)
        total = len(reader.pages)
        idx = []
        for part in (req.pages or "").split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                _a, _, _b = part.partition("-")
                try:
                    _a = int(_a); _b = int(_b)
                except Exception:
                    continue
                for _n in range(_a, _b + 1):
                    if 1 <= _n <= total:
                        idx.append(_n - 1)
            else:
                try:
                    _n = int(part)
                    if 1 <= _n <= total:
                        idx.append(_n - 1)
                except Exception:
                    continue
        if not idx:
            return {"status": "error", "message": f"Aucune page valide (le PDF a {total} page(s)). Exemple : pages='1-3,5'."}
        writer = PdfWriter()
        for _i in idx:
            writer.add_page(reader.pages[_i])
        workdir = _workspace_dir(req.thread_id)
        _os.makedirs(workdir, exist_ok=True)
        base = _re.sub(r"[^\w\-]+", "_", _os.path.splitext(_os.path.basename(path))[0])[:40] or "extrait"
        filename = f"{base}_pages_{int(_time.time())}.pdf"
        filepath = _os.path.join(workdir, filename)
        with open(filepath, "wb") as _f:
            writer.write(_f)
    except Exception as e:
        return {"status": "error", "message": f"Erreur découpe PDF : {e}"}
    return {"status": "ok", "filepath": filepath, "filename": filename, "count": len(idx)}

class CoanimmPdfFromImagesReq(BaseModel):
    paths: list = []
    name: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/pdf_from_images")
async def coanimm_pdf_from_images(req: CoanimmPdfFromImagesReq):
    """Assemble une liste d'images en un PDF (une image par page)."""
    import core.database as _db, os as _os, time as _time, re as _re
    if "pdf_from_images" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil PDF depuis images désactivé dans les réglages CoaNIMM."}
    paths = [pp for pp in (req.paths or []) if isinstance(pp, str) and _os.path.isfile(pp)]
    if not paths:
        return {"status": "error", "message": "Aucune image valide fournie."}
    try:
        from PIL import Image
        from modules.coanimm import _workspace_dir
        imgs = [Image.open(pp).convert("RGB") for pp in paths]
        workdir = _workspace_dir(req.thread_id)
        _os.makedirs(workdir, exist_ok=True)
        base = _re.sub(r"[^\w\-]+", "_", (req.name or "document").strip())[:40] or "document"
        filename = f"{base}_{int(_time.time())}.pdf"
        filepath = _os.path.join(workdir, filename)
        imgs[0].save(filepath, "PDF", save_all=True, append_images=imgs[1:])
    except Exception as e:
        return {"status": "error", "message": f"Erreur création PDF : {e}"}
    return {"status": "ok", "filepath": filepath, "filename": filename, "count": len(paths)}

class CoanimmExpurgateDocReq(BaseModel):
    path: str = ""
    consigne: str = ""
    fmt: str = "docx"
    allow_cloud: bool = False
    thread_id: Optional[str] = None

@app.post("/api/coanimm/expurgate_document")
async def coanimm_expurgate_document(req: CoanimmExpurgateDocReq):
    """Expurge un document entier : extraction du texte puis version adaptee tous publics,
    produite comme fichier accessible (docx/pdf/epub/html)."""
    import core.database as _db
    if "expurgate_doc" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil expurgation de document desactive dans les reglages CoaNIMM]"}
    from modules.coanimm_ops import op_expurgate_doc
    result = await op_expurgate_doc(
        req.path, req.consigne, req.fmt, req.allow_cloud, req.thread_id
    )
    return {"result": result}

class CoanimmReadTableReq(BaseModel):
    path: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/read_table")
async def coanimm_read_table(req: CoanimmReadTableReq):
    """Lit un fichier CSV/TSV et le renvoie en tableau Markdown lisible. Lecture seule."""
    import core.database as _db, os as _os, csv as _csv
    if "read_table" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil lecture de tableau désactivé dans les réglages CoaNIMM]"}
    path = (req.path or "").strip()
    if not path or not _os.path.isfile(path):
        return {"result": f"[Fichier introuvable : {path}]"}
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as _f:
            sample = _f.read(4096)
        delim = ","
        for _d in [";", "\t", "|", ","]:
            if _d in sample:
                delim = _d
                break
        rows = []
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as _f:
            for _i, _row in enumerate(_csv.reader(_f, delimiter=delim)):
                if _i >= 200:
                    break
                rows.append(_row)
    except Exception as e:
        return {"result": f"[Erreur lecture tableau : {e}]"}
    if not rows:
        return {"result": "[Fichier vide]"}
    ncol = max(len(r) for r in rows)
    def _esc(c):
        return str(c).replace("|", "\\|").replace("\n", " ").strip()
    head = (list(rows[0]) + [""] * ncol)[:ncol]
    out = ["| " + " | ".join(_esc(c) for c in head) + " |",
           "| " + " | ".join("---" for _ in range(ncol)) + " |"]
    for _r in rows[1:]:
        _r = (list(_r) + [""] * ncol)[:ncol]
        out.append("| " + " | ".join(_esc(c) for c in _r) + " |")
    return {"result": ("\n".join(out))[:8000]}

class CoanimmAudioOverviewReq(BaseModel):
    content: str = ""
    voice1: str = ""
    voice2: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/audio_overview")
async def coanimm_audio_overview(req: CoanimmAudioOverviewReq):
    """Résumé audio façon NotebookLM : génère un dialogue à 2 voix puis le synthétise (Gemini TTS multi-locuteurs)."""
    import core.database as _db, os as _os, time as _time, asyncio as _aio, functools as _ft
    if "audio_overview" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil résumé audio désactivé dans les réglages CoaNIMM."}
    content = (req.content or "").strip()
    if not content:
        return {"status": "error", "message": "Le contenu est vide."}
    h1, h2 = "Hôte", "Invité"
    try:
        from core.engine import call_llm
        from core.hub import load_settings
        settings = load_settings(req.thread_id)
        _sys = ("Tu écris le script d'un court podcast en français : un dialogue naturel et vivant entre "
                f"deux personnes nommées {h1} et {h2}, qui présentent et discutent le contenu fourni par "
                f"l'utilisateur. Format STRICT : chaque réplique sur sa ligne, préfixée par \"{h1}:\" ou \"{h2}:\". "
                "12 à 18 répliques, ton clair et accessible, pas de didascalies ni de texte hors dialogue. "
                f"Commence par \"{h1}:\".")
        transcript = await call_llm(
            messages=[{"role": "user", "content": content[:12000]}],
            provider=settings.get("provider", "deepseek"), model=settings.get("model"),
            system_prompt=_sys, max_tokens=2000, temperature=0.7,
            api_keys=settings.get("api_keys", {}))
    except Exception as e:
        return {"status": "error", "message": f"Erreur génération du script : {e}"}
    transcript = (transcript or "").strip()
    if not transcript:
        return {"status": "error", "message": "Le script généré est vide."}
    try:
        from modules.tts import synthesize_gemini_multi
        from modules.coanimm import _workspace_dir
        _prompt = f"Lis ce dialogue de podcast entre {h1} et {h2} :\n\n" + transcript
        wav = await _aio.get_event_loop().run_in_executor(
            None, _ft.partial(synthesize_gemini_multi, _prompt,
                              [(h1, (req.voice1 or "Charon")), (h2, (req.voice2 or "Aoede"))]))
    except Exception as e:
        return {"status": "error", "message": f"Erreur synthèse audio : {e}"}
    if not wav:
        return {"status": "error", "message": "Synthèse audio échouée (clé Gemini manquante, modèle TTS indisponible ou quota ?)."}
    workdir = _workspace_dir(req.thread_id)
    _os.makedirs(workdir, exist_ok=True)
    filename = f"resume_audio_{int(_time.time())}.wav"
    filepath = _os.path.join(workdir, filename)
    try:
        with open(filepath, "wb") as _f:
            _f.write(wav)
    except Exception as e:
        return {"status": "error", "message": f"Sauvegarde échouée : {e}"}
    print(f"[COANIMM] Résumé audio généré → {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename, "transcript": transcript[:4000]}

@app.get("/api/settings/gemini-tts-model")
async def get_gemini_tts_model():
    from core.echeances import actuel
    return {"model": actuel(get_setting("gemini_tts_model", "gemini-3.8-flash-lite-tts"), "gemini")}

@app.post("/api/settings/gemini-tts-model")
async def set_gemini_tts_model(req: dict):
    m = (req.get("model") or "").strip() or "gemini-3.8-flash-lite-tts"
    set_setting("gemini_tts_model", m)
    return {"status": "ok", "model": m}

@app.get("/api/settings/gemini-tts-default-voice")
async def get_gemini_tts_default_voice():
    return {"voice": get_setting("gemini_tts_default_voice", "Kore")}

@app.post("/api/settings/gemini-tts-default-voice")
async def set_gemini_tts_default_voice(req: dict):
    v = (req.get("voice") or "Kore").strip()
    set_setting("gemini_tts_default_voice", v)
    return {"status": "ok"}

@app.get("/api/settings/pixtral-model")
async def get_pixtral_model():
    from core.echeances import actuel
    return {"model": actuel(get_setting("pixtral_model", "ministral-14b-latest"), "mistral")}

@app.post("/api/settings/pixtral-model")
async def set_pixtral_model(req: dict):
    m = (req.get("model") or "ministral-14b-latest").strip()
    set_setting("pixtral_model", m)
    return {"status": "ok"}

@app.get("/api/settings/gemini-tts-style")
async def get_gemini_tts_style():
    return {"style": get_setting("gemini_tts_style", "")}

@app.post("/api/settings/gemini-tts-style")
async def set_gemini_tts_style(req: dict):
    s = (req.get("style") or "").strip()
    set_setting("gemini_tts_style", s)
    return {"status": "ok"}


# ── WORKFLOWS ──────────────────────────────────────────────────────────────────

class CoanimmWorkflowRequest(BaseModel):
    label: str
    etapes: list   # [{skill_id, label}]

@app.get("/api/coanimm/workflows")
async def coanimm_workflows_list():
    """Liste les workflows enregistrés."""
    from modules.coanimm import list_workflows
    return {"workflows": list_workflows()}

@app.post("/api/coanimm/workflows")
async def coanimm_workflows_save(req: CoanimmWorkflowRequest):
    """Enregistre un nouveau workflow (séquence de skills validés)."""
    from modules.coanimm import save_workflow
    return save_workflow(req.label or "", req.etapes or [])

@app.post("/api/coanimm/workflows/{workflow_id}/run")
async def coanimm_workflows_run(workflow_id: str, thread_id: str = "", parametre: str = ""):
    """Exécute un workflow pas à pas (non streamé). `parametre` facultatif :
    entrée injectée dans chaque étape par adaptation du script validé."""
    from modules.coanimm import run_workflow
    return await run_workflow(workflow_id, thread_id or None, parametre=parametre or "")

class CoanimmWfRunReq(BaseModel):
    thread_id: Optional[str] = None
    parametre: Optional[str] = None  # entrée facultative : sujet, fichier, URL, texte libre

@app.post("/api/coanimm/workflows/{workflow_id}/run_stream")
async def coanimm_workflows_run_stream(workflow_id: str, thread_id: str = "",
                                       req: Optional[CoanimmWfRunReq] = None):
    """Exécute un workflow en diffusant la progression étape par étape (SSE) :
    step_start / step_adapt / step_repair / step_critique / step_done / done.
    Body JSON facultatif {thread_id, parametre} : l'entrée est injectée dans
    chaque étape par adaptation LLM du script validé (jamais persistée).
    Même moteur et mêmes garanties que POST /run (qui reste disponible)."""
    from fastapi.responses import StreamingResponse as SR
    from modules.coanimm import run_workflow_stream
    import json as _json

    _tid = (req.thread_id if req and req.thread_id else thread_id) or None
    _param = (req.parametre if req and req.parametre else "") or ""

    async def _gen():
        try:
            async for evt in run_workflow_stream(workflow_id, _tid, parametre=_param):
                yield "data: " + _json.dumps(evt, ensure_ascii=False) + "\n\n"
        except Exception as e:
            yield "data: " + _json.dumps({"type": "done", "status": "error",
                                          "message": f"Erreur interne : {e}"},
                                         ensure_ascii=False) + "\n\n"
        yield "data: [DONE]\n\n"

    return SR(_gen(), media_type="text/event-stream")

class CoanimmScheduleReq(BaseModel):
    workflow_id: str = ""
    jour: Optional[int] = None   # None = tous les jours ; 0 = lundi … 6 = dimanche
    heure: int = 9
    minute: int = 0
    parametre: Optional[str] = None

@app.get("/api/coanimm/schedules")
async def coanimm_schedules_list():
    """Ricochets planifiés + droit de gestion (propriétaire)."""
    import core.database as _db
    return {"schedules": _db.list_coanimm_schedules(), "is_owner": _db.is_current_user_admin()}

@app.post("/api/coanimm/schedules")
async def coanimm_schedules_add(req: CoanimmScheduleReq):
    """Planifie un ricochet (réservé au propriétaire). jour None = tous les jours."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut planifier un ricochet.")
    if req.jour is not None and not (0 <= int(req.jour) <= 6):
        raise HTTPException(400, "jour invalide (0 = lundi … 6 = dimanche, ou vide = tous les jours).")
    if not (0 <= int(req.heure) <= 23 and 0 <= int(req.minute) <= 59):
        raise HTTPException(400, "heure invalide.")
    wfs = _db.list_prompts('workflow')
    wf = wfs.get(req.workflow_id or "")
    if not wf:
        raise HTTPException(404, "Ricochet introuvable.")
    return {"status": "ok",
            "schedules": _db.add_coanimm_schedule(req.workflow_id, wf.get('label', ''),
                                                  req.jour, req.heure, req.minute,
                                                  req.parametre or "")}

@app.post("/api/coanimm/schedules/{sched_id}/toggle")
async def coanimm_schedules_toggle(sched_id: str):
    """Active/désactive une planification (réservé au propriétaire)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut modifier une planification.")
    for s in _db.list_coanimm_schedules():
        if s.get('id') == sched_id:
            return {"status": "ok",
                    "schedules": _db.update_coanimm_schedule(sched_id, actif=not s.get('actif', True))}
    raise HTTPException(404, "Planification introuvable.")

@app.post("/api/coanimm/schedules/notifications")
async def coanimm_schedules_notifications():
    """Exécutions planifiées terminées et pas encore annoncées. Les marque comme
    annoncées (lecture unique) : l'interface les lit à voix haute une seule fois.
    POST car la lecture consomme les notifications."""
    import core.database as _db
    pending = []
    for s in _db.list_coanimm_schedules():
        if s.get('notifie') is False and s.get('dernier_statut') not in ('', 'en cours', None):
            pending.append({"label": s.get('label', ''),
                            "statut": s.get('dernier_statut', ''),
                            "message": s.get('dernier_message', ''),
                            "quand": s.get('dernier_run', '')})
            _db.update_coanimm_schedule(s.get('id', ''), notifie=True)
    return {"notifications": pending}

@app.delete("/api/coanimm/schedules/{sched_id}")
async def coanimm_schedules_delete(sched_id: str):
    """Supprime une planification (réservé au propriétaire)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail="Seul le propriétaire peut supprimer une planification.")
    return {"status": "ok", "schedules": _db.remove_coanimm_schedule(sched_id)}

@app.delete("/api/coanimm/workflows/{workflow_id}")
async def coanimm_workflows_delete(workflow_id: str):
    """Supprime un workflow."""
    import core.database as _db
    _db.delete_prompt(workflow_id)
    return {"status": "ok"}


@app.get("/api/search")
async def search_conversations_route(q: str = "", k: int = 8):
    """Recherche par sens dans l'historique des conversations (embeddings)."""
    from modules.recherche import search_conversations
    return {"resultats": search_conversations(q, k)}

@app.get("/api/settings/length")
async def get_length():
    return {"value": int(get_setting('max_tokens', '3500'))}

@app.post("/api/settings/length")
async def set_length(req: LengthSetting):
    set_setting('max_tokens', str(req.value))
    return {"status": "ok"}

@app.get("/api/settings/embeddings")
async def get_embeddings():
    return {"enabled": get_setting('embeddings_enabled', 'false') == 'true'}

@app.post("/api/settings/embeddings")
async def set_embeddings(req: dict):
    val = 'true' if req.get('enabled') else 'false'
    set_setting('embeddings_enabled', val)
    return {"status": "ok"}

@app.get("/api/settings/local-mode")
async def get_local_mode():
    return {
        "enabled": get_setting('local_mode', 'false') == 'true',
        "ollama_model": get_setting('ollama_model', 'llama3.1:8b'),
    }

@app.post("/api/settings/local-mode")
async def set_local_mode(req: dict):
    if 'enabled' in req:
        set_setting('local_mode', 'true' if req.get('enabled') else 'false')
    if req.get('ollama_model'):
        set_setting('ollama_model', str(req['ollama_model']).strip())
    return {"status": "ok"}


# ── Consentement durable pour les documents et l'OCR cloud (04/12/2026) ──
# Décision de Laurent : la question est posée UNE SEULE FOIS, puis l'accord vaut
# pour de bon. Réglage PAR PROFIL, révocable en décochant la case.
@app.get("/api/settings/documents-cloud")
async def get_documents_cloud():
    return {"consenti": get_setting('documents_cloud_consenti', '') == '1'}


@app.post("/api/settings/documents-cloud")
async def set_documents_cloud(req: dict):
    if 'consenti' in req:
        # Chaîne vide plutôt qu'un supprimé : la ligne existe et dit « non ».
        set_setting('documents_cloud_consenti', '1' if req.get('consenti') else '')
    return {"status": "ok",
            "consenti": get_setting('documents_cloud_consenti', '') == '1'}


@app.get("/api/settings/stt-turbo")
async def get_stt_turbo():
    return {"enabled": get_setting('stt_turbo', 'false') == 'true'}

@app.post("/api/settings/stt-turbo")
async def set_stt_turbo(req: dict):
    val = req.get('value')
    if val is None:
        val = 'true' if req.get('enabled') else 'false'
    set_setting('stt_turbo', 'true' if str(val).lower() in ('true', '1') else 'false')
    return {"status": "ok"}

@app.get("/api/settings/user-genre")
async def get_user_genre():
    return {"genre": get_setting('user_genre', '')}

@app.post("/api/settings/user-genre")
async def set_user_genre(req: dict):
    g = (req.get('genre') or '').strip().lower()
    if g not in ('masculin', 'feminin', ''):
        g = ''
    set_setting('user_genre', g)
    return {"status": "ok"}

@app.get("/api/settings/search-provider")
async def get_search_provider():
    return {"provider": get_setting('search_provider', 'auto')}

@app.post("/api/settings/search-provider")
async def set_search_provider(req: dict):
    p = (req.get('provider') or 'auto').strip().lower()
    if p not in ('auto', 'brave', 'tavily'):
        p = 'auto'
    set_setting('search_provider', p)
    return {"status": "ok"}

@app.get("/api/stt/dict")
async def get_stt_dict():
    import json as _j
    raw = get_setting('stt_dict', '[]')
    try:
        return {"entries": _j.loads(raw)}
    except Exception:
        return {"entries": []}

@app.post("/api/stt/dict")
async def save_stt_dict(req: dict = Body(...)):
    import json as _j
    entries = req.get('entries', [])
    set_setting('stt_dict', _j.dumps(entries, ensure_ascii=False))
    return {"status": "ok"}

@app.get("/api/settings/stt")
async def get_stt_settings():
    return {
        "enabled": get_setting('stt_enabled', 'true').lower() == 'true',
        "model":   get_setting('stt_model', 'base'),
    }

@app.post("/api/settings/stt")
async def set_stt_settings(req: dict):
    if 'enabled' in req:
        set_setting('stt_enabled', 'true' if req.get('enabled') else 'false')
    if req.get('model') in ('tiny', 'base', 'small', 'medium', 'large'):
        set_setting('stt_model', req['model'])
    return {"status": "ok"}

class VeilleSujetReq(BaseModel):
    libelle: Optional[str] = None
    requete: Optional[str] = None
    url_reference: Optional[str] = None
    periode: str = "hebdomadaire"
    nb: int = 8
    categorie: str = ""
    actif: Optional[bool] = None

@app.get("/api/veille/sujets")
async def veille_lister():
    """Sujets suivis, avec leur dernier relevé."""
    from modules.veille import list_sujets, veille_due, PERIODES, CATEGORIES
    sujets = list_sujets()
    for s in sujets:
        s["du"] = veille_due(s)
    return {"sujets": sujets, "periodes": list(PERIODES.keys()),
            "categories": [{"valeur": k, "libelle": v} for k, v in CATEGORIES.items()]}

@app.post("/api/veille/sujets")
async def veille_ajouter(req: VeilleSujetReq):
    """Crée un sujet de veille. Une adresse de référence prime sur la requête :
    on cherche alors ce qui RESSEMBLE à cette page, pas ce qui contient ces mots."""
    from modules.veille import add_sujet
    if not (req.requete or "").strip() and not (req.url_reference or "").strip():
        raise HTTPException(400, "Indique une requête ou une adresse de référence.")
    return add_sujet(req.libelle or "", req.requete or "", req.periode,
                     req.url_reference or "", req.nb, req.categorie or "")

@app.patch("/api/veille/sujets/{sujet_id}")
async def veille_modifier(sujet_id: str, req: VeilleSujetReq):
    from modules.veille import update_sujet
    champs = {}
    if req.actif is not None:
        champs["actif"] = bool(req.actif)
    if req.periode:
        champs["periode"] = req.periode
    if req.libelle is not None:
        champs["libelle"] = req.libelle
    sujet = update_sujet(sujet_id, **champs)
    if not sujet:
        raise HTTPException(404, "Sujet de veille introuvable.")
    return sujet

@app.delete("/api/veille/sujets/{sujet_id}")
async def veille_supprimer(sujet_id: str):
    from modules.veille import remove_sujet
    return {"sujets": remove_sujet(sujet_id)}

@app.post("/api/veille/relever/{sujet_id}")
async def veille_relever(sujet_id: str):
    """Relève un sujet tout de suite, sans attendre son échéance."""
    import asyncio as _aio
    from modules.veille import list_sujets, relever_sujet, update_sujet
    from core.database import get_api_keys_effectives
    sujet = next((s for s in list_sujets() if s.get("id") == sujet_id), None)
    if not sujet:
        raise HTTPException(404, "Sujet de veille introuvable.")
    cles = get_api_keys_effectives()
    # to_thread et non run_in_executor : le fil doit savoir quel est le profil,
    # sinon les résultats déjà vus ne sont ni lus ni retenus.
    nouveaux, message = await _aio.to_thread(relever_sujet, sujet, cles)
    # notifie=True : le relevé manuel est déjà sous les yeux de l'utilisateur,
    # il ne doit pas ressortir ensuite en annonce automatique.
    update_sujet(sujet_id, dernier_run=datetime.now().isoformat(timespec="seconds"),
                 dernier_statut=message, nb_trouves=len(nouveaux), notifie=True)
    return {"nouveautes": nouveaux, "message": message}

@app.post("/api/veille/notifications")
async def veille_notifications():
    """Relevés faits en arrière-plan et pas encore annoncés.

    POST parce que la lecture CONSOMME : l'interface annonce chaque relevé une
    seule fois, comme pour les ricochets planifiés. Sans ça, la veille
    travaillait dans le silence — le journal et la console ne se lisent pas
    à l'afficheur braille au fil de l'eau.
    """
    from modules.veille import notifications_en_attente
    return {"notifications": notifications_en_attente()}

class ExaReq(BaseModel):
    requete: Optional[str] = None
    url: Optional[str] = None
    nb: int = 8
    depuis_jours: Optional[int] = None
    categorie: str = ""

@app.post("/api/exa/search")
async def exa_chercher(req: ExaReq):
    """Recherche par le SENS : Exa cherche des documents proches d'une idée, là
    où Brave et Tavily cherchent des mots. Complémentaire, pas concurrent."""
    import asyncio as _aio, functools as _ft
    from modules.veille import exa_search, exa_similar
    from core.database import get_api_keys_effectives
    cles = get_api_keys_effectives()
    if (req.url or "").strip():
        fn = _ft.partial(exa_similar, req.url, req.nb, req.depuis_jours, cles,
                         req.categorie or "")
    else:
        fn = _ft.partial(exa_search, req.requete or "", req.nb, req.depuis_jours,
                         None, req.categorie or "", cles)
    resultats, erreur = await _aio.get_event_loop().run_in_executor(None, fn)
    return {"resultats": resultats, "erreur": erreur}

class ExaLireReq(BaseModel):
    urls: List[str] = []
    nb_caracteres: int = 8000
    ingerer: bool = False

@app.post("/api/exa/lire")
async def exa_lire_pages(req: ExaLireReq):
    """Texte PROPRE d'une page web : sans menus, bandeaux ni publicités.

    Lu au lecteur d'écran, un article vu à travers un navigateur, c'est aussi
    tout le décor du site. Ici on n'a que le contenu — écoutable tel quel, et
    versable dans la base de connaissances si on le demande."""
    import asyncio as _aio, functools as _ft
    from modules.veille import exa_lire
    from core.database import get_api_keys_effectives
    resultats, erreur = await _aio.get_event_loop().run_in_executor(
        None, _ft.partial(exa_lire, req.urls, req.nb_caracteres, get_api_keys_effectives()))
    if req.ingerer and resultats:
        from modules.enrichissement import ingest_text
        for r in resultats:
            if r.get("extrait"):
                try:
                    ingest_text(r["titre"], r["extrait"], source=r["url"])
                except Exception:
                    pass
    return {"resultats": resultats, "erreur": erreur, "ingere": bool(req.ingerer)}

@app.get("/api/settings/services")
async def settings_services():
    """Catalogue des services externes, groupé par famille, avec l'état de
    configuration — jamais les clés elles-mêmes.

    Source unique qui alimente le formulaire des clés : ajouter un service se
    fait dans core/services.py, et l'interface suit."""
    from core.services import par_famille
    from core.database import get_api_keys_effectives
    return {"familles": par_famille(get_api_keys_effectives())}

@app.get("/api/settings/rerank")
async def get_rerank_settings():
    """Réglages du réordonnancement + ce qui s'appliquera VRAIMENT, expliqué."""
    from modules.reranker import moteur_disponible, seuil_pertinence
    from core.database import get_api_keys_effectives
    moteur, note = moteur_disponible(get_api_keys_effectives())
    return {
        "mode":   get_setting('rag_rerank_mode', 'auto'),
        "url":    get_setting('rag_rerank_url', ''),
        "modele": get_setting('rag_rerank_modele', ''),
        "seuil":  seuil_pertinence(),
        "moteur_effectif": moteur,
        "explication": note,
    }

@app.post("/api/settings/rerank")
async def set_rerank_settings(req: dict):
    """Enregistre les réglages puis renvoie l'effet réel : un réglage accepté
    mais sans effet (moteur choisi sans clé) doit être dit, pas deviné."""
    from modules.reranker import moteur_disponible, seuil_pertinence
    from core.database import get_api_keys_effectives
    if req.get('mode') in ('auto', 'off', 'local', 'cohere', 'voyage', 'jina', 'llm'):
        set_setting('rag_rerank_mode', req['mode'])
    if 'url' in req:
        set_setting('rag_rerank_url', (req.get('url') or '').strip())
    if 'modele' in req:
        set_setting('rag_rerank_modele', (req.get('modele') or '').strip())
    if 'seuil' in req:
        try:
            set_setting('rag_rerank_seuil', str(min(1.0, max(0.0, float(req['seuil'])))))
        except (TypeError, ValueError):
            pass
    moteur, note = moteur_disponible(get_api_keys_effectives())
    return {"status": "ok", "moteur_effectif": moteur, "explication": note,
            "seuil": seuil_pertinence()}

class BancRerankReq(BaseModel):
    question: str
    k: Optional[int] = 10
    top_n: Optional[int] = 5
    moteurs: Optional[List[str]] = None

@app.get("/api/rag/banc/moteurs")
async def banc_rerank_moteurs():
    """Ce que le banc d'essai peut interroger, et pourquoi le reste est hors course."""
    from modules.reranker import moteurs_testables
    from core.database import get_api_keys_effectives
    return {"moteurs": moteurs_testables(get_api_keys_effectives())}

@app.post("/api/rag/banc")
async def banc_rerank(req: BancRerankReq):
    """Banc d'essai : la MÊME question passée dans chaque réordonnanceur.

    Ne modifie AUCUN réglage — c'est un instrument de mesure, pas un
    réglage déguisé. Le résultat contient aussi un rapport en texte brut,
    copiable et comparable d'une semaine à l'autre.
    """
    from modules.reranker import banc_essai
    from core.database import get_api_keys_effectives
    res = await banc_essai((req.question or "").strip(), get_api_keys_effectives(),
                           k=req.k or 10, top_n=req.top_n or 5,
                           moteurs=req.moteurs or None)
    if res.get("erreur"):
        raise HTTPException(400, res["erreur"])
    return res

@app.get("/api/settings/presence")
async def get_presence():
    return {"value": int(get_setting('presence', '5'))}

@app.post("/api/settings/presence")
async def set_presence(req: PresenceSetting):
    set_setting('presence', str(req.value))
    return {"status": "ok"}

@app.get("/api/settings/memoire-mode")
async def get_memoire_mode():
    return {"value": get_setting('memoire_mode', 'normal')}

@app.post("/api/settings/memoire-mode")
async def set_memoire_mode(req: SettingValue):
    if req.value not in ('large', 'normal', 'strict'):
        raise HTTPException(status_code=400, detail="Valeur invalide")
    set_setting('memoire_mode', req.value)
    return {"status": "ok"}

@app.get("/api/settings/api-keys")
async def get_api_keys_status():
    """Quelles clés sont configurées — jamais leur valeur.

    La liste vient du CATALOGUE, pas d'une énumération recopiée ici. Celle
    qu'elle remplace omettait groq, cerebras, exa, cohere, voyage et jina :
    l'interface les croyait donc toujours absentes, et grisait leurs options
    même quand la clé existait.

    Depuis le 03/12/2026, elle répond sur les clés EFFECTIVES (profil, puis clés
    globales, puis environnement). Elle ne regardait que le profil : mesuré ce
    jour-là, nadia héritait de anthropic, mistral et openai et l'interface
    affichait « absente » — Laurent croyait devoir ressaisir des clés réglées
    une fois pour toutes.
    """
    from core.services import SERVICES as _CATALOGUE
    keys = get_api_keys_effectives()
    return {s['id']: bool(keys.get(s['id'])) for s in _CATALOGUE}


@app.get("/api/settings/api-keys/sources")
async def get_api_keys_sources():
    """D'où vient chaque clé utilisée : profil, globale, environnement, ou aucune.

    Seule l'ORIGINE sort, jamais la valeur : c'est ce qu'il faut pour écrire
    « fournie par les clés globales » à côté du champ, au lieu de laisser croire
    qu'il doit être rempli à nouveau.
    """
    from core.services import SERVICES as _CATALOGUE
    return {s['id']: source_api_key(s['id']) for s in _CATALOGUE}

@app.post("/api/settings/api-keys")
async def save_api_keys(req: ApiKeysSetting):
    """Enregistre les clés fournies, et DIT lesquelles ont été retenues.

    Rendre la liste plutôt qu'un simple « ok » : c'est exactement ce qui
    manquait pour s'apercevoir que six services étaient ignorés en silence.
    """
    # Lecture BRUTE volontaire : on n'enregistre que les clés du profil. Les
    # effectives incluent les clés globales et l'environnement ; les persister ici
    # les figerait dans le profil, où elles ne suivraient plus nimm_global.json.
    existing = _db_get_api_keys()
    utiles = req.cles_utiles()
    # Un profil non-administrateur ne peut pas saisir une clé que l'administrateur
    # fournit déjà : elle serait ignorée à l'usage, et la laisser enregistrer
    # ferait croire le contraire. On le DIT au lieu de le taire.
    ignorees = []
    import core.database as _db
    if not _db.is_current_user_admin():
        fournies = _db.get_cles_globales_fournies()
        ignorees = sorted([k for k in utiles if k in fournies])
        utiles = {k: v for k, v in utiles.items() if k not in fournies}
    existing.update(utiles)
    _db_set_api_keys(existing)
    return {"status": "ok", "enregistrees": sorted(utiles), "ignorees": ignorees}


@app.get("/api/settings/global-keys")
async def get_global_keys():
    """Retourne la présence (booléen) des clés globales — jamais les valeurs."""
    import os as _os
    _gpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'data', 'nimm_global.json')
    global_keys = {}
    if _os.path.exists(_gpath):
        try:
            with open(_gpath, 'r', encoding='utf-8') as _f:
                global_keys = json.loads(_f.read()).get('api_keys', {})
        except Exception as _e:
            print(f"[GLOBAL-KEYS] Lecture impossible ({_gpath}) : {_e}")
    from core.database import API_KEYS_ENV
    return {p: bool(global_keys.get(p)) for p in API_KEYS_ENV}

@app.post("/api/settings/global-keys")
async def save_global_keys(req: ApiKeysSetting):
    """Sauvegarde les clés globales dans nimm_global.json (admin uniquement)."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail=(
            "Seul le profil administrateur peut modifier les clés globales."))
    try:
        _db.enregistrer_cles_globales(req.dict(exclude_none=True))
    except Exception as _e:
        # Fichier illisible ou chiffrement indisponible : on n'écrit rien.
        print(f"[GLOBAL-KEYS] Écriture annulée : {_e}")
        raise HTTPException(500, detail="Clés globales non enregistrées : fichier illisible ou chiffrement indisponible.")
    return {"status": "ok"}


@app.get("/api/settings/policy")
async def get_policy():
    """Politique des clés et des modèles : quelle clé sert à quelle fonction.

    Lue par tout le monde (l'écran doit pouvoir l'afficher), modifiable par le
    seul administrateur. Ne contient AUCUNE valeur de clé, seulement des
    fournisseurs et des noms de tâches.
    """
    import core.database as _db
    return {
        "routing": _db.get_politique_routing(),
        "admin": _db.is_current_user_admin(),
        "cles_globales": _db.get_cles_globales_fournies(),
        "documents": (_db.get_politique_routing() or {}).get("documents", ""),
    }


@app.post("/api/settings/policy")
async def set_policy(req: dict = Body(...)):
    """Définit la politique (administrateur uniquement).

    Corps accepté : {"routing": {"chat": "deepseek", "image": "gemini", ...}}
    ou directement la table des tâches. Chaîne vide = retirer la tâche de la
    politique, le profil reprend la main pour celle-là.
    """
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, detail=(
            "Seul le profil administrateur définit la politique des clés et des "
            "modèles. Les autres profils en héritent."))
    routing = req.get("routing") if isinstance(req.get("routing"), dict) else req
    actuelle = _db.set_politique_routing(routing)
    return {"status": "ok", "routing": actuelle}

@app.get("/api/settings/personality-mode")
async def get_personality_mode():
    return {"mode": get_setting('personality_mode', 'mask')}

@app.post("/api/settings/personality-mode")
async def set_personality_mode(req: dict = Body(...)):
    mode = req.get('mode', 'mask')
    if mode not in ('mask', 'potards'):
        raise HTTPException(status_code=400, detail="Mode invalide")
    set_setting('personality_mode', mode)
    return {"status": "ok"}

@app.get("/api/settings/potards")
async def get_potards():
    from core.hub import load_potards
    return load_potards()

@app.post("/api/settings/potards")
async def save_potards(req: dict = Body(...)):
    raw = get_setting('potards_settings', '{}')
    try:
        existing = json.loads(raw)
    except Exception:
        existing = {}
    existing.update(req)
    set_setting('potards_settings', json.dumps(existing))
    return {"status": "ok"}


# ══════════════════════════════════════════
# BIBLIOTHÈQUE
# ══════════════════════════════════════════

class BibliothequeCreate(BaseModel):
    thread_id: str

class BibliothequeEdit(BaseModel):
    titre:           Optional[str] = None
    sujet_principal: Optional[str] = None
    tags:            Optional[str] = None

@app.post("/api/bibliotheque")
async def archive_thread(req: BibliothequeCreate):
    """Génère un résumé narratif du fil et le sauvegarde dans la bibliothèque."""
    from core.hub import generate_bibliotheque_entry
    from core.database import save_bibliotheque_entry

    entry = await generate_bibliotheque_entry(req.thread_id)
    if not entry:
        raise HTTPException(500, "Impossible de générer le résumé.")

    entry_id = save_bibliotheque_entry(
        titre            = entry.get('titre', 'Sans titre'),
        sujet_principal  = entry.get('sujet_principal', ''),
        tags             = entry.get('tags', ''),
        resume_texte     = entry.get('resume_texte', ''),
        thread_id_source = req.thread_id,
        date_conversation= entry.get('date_conversation', ''),
        os_json          = entry.get('os_json', ''),
        os_riche         = entry.get('os_riche', ''),
        categories       = entry.get('categories', ''),
        status           = 'active',
        mask_id          = entry.get('mask_id', 'lia'),
    )
    return {"status": "ok", "id": entry_id, "titre": entry.get('titre')}

@app.get("/api/bibliotheque")
async def list_bibliotheque():
    """Retourne toutes les entrées de la bibliothèque."""
    from core.database import get_bibliotheque_entries
    return get_bibliotheque_entries()

@app.get("/api/bibliotheque/search")
async def search_bibliotheque_route(q: str = ''):
    """Recherche dans la bibliothèque."""
    from core.database import search_bibliotheque, get_bibliotheque_entries
    if not q.strip():
        return get_bibliotheque_entries()
    return search_bibliotheque(q.strip())

@app.patch("/api/bibliotheque/{entry_id}")
async def edit_bibliotheque_entry(entry_id: int, req: BibliothequeEdit):
    """Édite le titre, sujet ou tags d'une entrée."""
    from core.database import get_conn
    conn = get_conn()
    updates = {k: v for k, v in req.dict().items() if v is not None}
    if not updates:
        raise HTTPException(400, "Rien à mettre à jour.")
    fields = ', '.join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [entry_id]
    conn.execute(f"UPDATE bibliotheque SET {fields} WHERE id = ?", values)
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.delete("/api/bibliotheque/{entry_id}")
async def delete_bibliotheque_route(entry_id: int):
    """Supprime une entree de la bibliotheque."""
    from core.database import delete_bibliotheque_entry
    delete_bibliotheque_entry(entry_id)
    return {"status": "ok"}


@app.post("/api/bibliotheque/{entry_id}/reprendre")
async def reprendre_archive(entry_id: int):
    """
    Cree un nouveau fil a partir d'une entree de la bibliotheque.
    Insere le resume archive + une question de relance comme messages assistant.
    Retourne { thread_id }.
    """
    from core.database import get_bibliotheque_by_ids, create_thread, add_message
    from core.hub import resume_from_archive

    # 1. Recuperer la fiche
    entries = get_bibliotheque_by_ids([entry_id])
    if not entries:
        raise HTTPException(404, "Entree introuvable.")
    entry = entries[0]

    # 2. Creer un nouveau thread avec le masque de la conversation d'origine
    new_thread_id = str(uuid.uuid4())
    titre = entry.get('titre', 'Reprise archive')
    create_thread(new_thread_id, f"📚 {titre}")
    _mask_id = entry.get('mask_id') or 'lia'
    set_thread_mask(new_thread_id, _mask_id, 'mask')

    # 3. Inserer le resume comme message assistant
    resume_texte = entry.get('resume_texte', '')
    nl = chr(10)
    msg_resume = "📚 **Archive — " + titre + "**" + nl + nl + resume_texte
    add_message(new_thread_id, 'assistant', msg_resume)

    # 4. Generer et inserer la question de relance
    relance = await resume_from_archive(entry)
    add_message(new_thread_id, 'assistant', relance)

    return {"thread_id": new_thread_id}


# ══════════════════════════════════════════
# RAPPELS / AGENDA
# ══════════════════════════════════════════

from core.database import (
    create_rappel, close_rappel,
    get_rappels_actifs, get_all_rappels
)

class RappelCreate(BaseModel):
    description:   str
    date_echeance: Optional[str] = None
    type_rappel:   str = 'normal'

class RappelUpdate(BaseModel):
    description:   Optional[str] = None
    date_echeance: Optional[str] = None
    type_rappel:   Optional[str] = None

@app.get("/api/rappels")
async def list_rappels(all: bool = False):
    """Retourne les rappels actifs (ou tous si ?all=true)."""
    if all:
        return get_all_rappels()
    return get_rappels_actifs()

@app.post("/api/rappels")
async def add_rappel(req: RappelCreate):
    """Crée un rappel depuis la modale agenda."""
    rid = create_rappel(req.description.strip(), req.date_echeance or None, req.type_rappel)
    return {"status": "ok", "id": rid}

class RappelVu(BaseModel):
    seuil: str = 'j1'

@app.get("/api/rappels/a-signaler")
async def list_rappels_a_signaler():
    """Rappels à annoncer dès l'ouverture de NIMM — hors conversation.

    Alimente la modale automatique ouverte à l'entrée du profil. Même règle de
    seuils que le prompt du chat (core/hub.py::_seuil_rappel), plus les rappels
    en retard jamais annoncés.
    """
    from core.hub import get_rappels_a_signaler
    return get_rappels_a_signaler()

@app.post("/api/rappels/{rappel_id}/vu")
async def rappel_vu(rappel_id: int, req: RappelVu):
    """Marque un seuil comme annoncé — la modale remplace le signalement du chat."""
    from core.database import marquer_rappel_emis
    marquer_rappel_emis(rappel_id, req.seuil)
    return {"status": "ok", "id": rappel_id, "seuil": req.seuil}

@app.patch("/api/rappels/{rappel_id}")
async def edit_rappel(rappel_id: int, req: RappelUpdate):
    """Modifie description, date ou type d'un rappel existant."""
    from core.database import get_conn
    conn = get_conn()
    updates = {k: v for k, v in req.dict().items() if v is not None}
    if not updates:
        raise HTTPException(400, "Rien à mettre à jour.")
    # Renommage champ pour correspondre à la colonne DB
    if 'type_rappel' in updates:
        updates['type'] = updates.pop('type_rappel')
    fields = ', '.join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [rappel_id]
    conn.execute(f"UPDATE rappels SET {fields} WHERE id = ?", values)
    conn.commit()
    conn.close()
    return {"status": "ok"}

@app.delete("/api/rappels/{rappel_id}")
async def clos_rappel(rappel_id: int):
    """Marque un rappel comme clos (ne supprime pas — archive)."""
    close_rappel(rappel_id)
    return {"status": "ok"}


# ══════════════════════════════════════════
# MASQUES
# ══════════════════════════════════════════

@app.get("/api/masks")
async def list_masks():
    """Retourne la liste des masques disponibles depuis modules/masks/.

    Un masque privé (champ `owner` = id de profil) n'est visible que par son
    propriétaire — il disparaît du sélecteur pour les autres comptes."""
    from core.database import get_current_user
    uid = (get_current_user() or '').strip().lower()
    masks_dir = os.path.join(os.path.dirname(__file__), 'modules', 'masks')
    result = []
    try:
        for fname in sorted(os.listdir(masks_dir)):
            if not fname.endswith('.json'):
                continue
            mask_id = fname[:-5]  # retire .json
            fpath = os.path.join(masks_dir, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                owner = (data.get('owner') or '').strip().lower()
                if owner and owner != uid:
                    continue  # masque privé d'un autre compte
                name  = data.get('name',  mask_id.capitalize())
                emoji = data.get('emoji', '')
                label = f"{name} {emoji}".strip()
                result.append({'id': mask_id, 'label': label, 'voice': data.get('voice', ''), 'ghost': bool(data.get('ghost', False))})
            except Exception:
                result.append({'id': mask_id, 'label': mask_id.capitalize()})
    except Exception:
        return []
    return result


@app.get("/api/masks/ariston/options")
async def get_ariston_options():
    """Listes fermées pour le panneau de tirage (manuel ou random) du front."""
    from core.hub import (
        ARISTON_COURANTS, ARISTON_HUMEURS, ARISTON_VOCABULAIRES,
        ARISTON_POSTURES, ARISTON_TEMPERATURES,
    )
    return {
        "courants":     ARISTON_COURANTS,
        "humeurs":      ARISTON_HUMEURS,
        "vocabulaires": ARISTON_VOCABULAIRES,
        "postures":     ARISTON_POSTURES,
        "temperatures": [{"valeur": v, "label": l} for v, l in ARISTON_TEMPERATURES],
    }


@app.get("/api/threads/{thread_id}/ariston/config")
async def get_ariston_tirage(thread_id: str):
    """Tirage verrouillé sur ce fil (pour le badge ℹ️), ou {} si pas encore tiré."""
    from core.database import get_ariston_config
    return get_ariston_config(thread_id)


@app.post("/api/threads/{thread_id}/ariston/tirage")
async def tirage_ariston(thread_id: str, req: AristonTirageRequest):
    """Verrouille le tirage Ariston d'un fil.

    Requête vide (tous les champs à None) → tirage aléatoire.
    Requête complète (les 6 champs) → tirage manuel, validé contre les listes
    fermées. Refuse si le fil n'existe pas, si le fil a déjà un message, ou si
    un tirage existe déjà — le verrouillage est définitif pour la durée de vie
    du fil."""
    from core.hub import (
        draw_ariston_config, ARISTON_COURANTS, ARISTON_HUMEURS,
        ARISTON_VOCABULAIRES, ARISTON_POSTURES, ARISTON_TEMPERATURES,
    )
    from core.database import set_ariston_config, get_ariston_config, count_messages, get_thread

    if not get_thread(thread_id):
        raise HTTPException(404, "Fil introuvable.")

    if count_messages(thread_id) > 0:
        raise HTTPException(400, "Ce fil a déjà commencé — le tirage Ariston ne peut plus être modifié.")

    if get_ariston_config(thread_id):
        raise HTTPException(400, "Un tirage est déjà verrouillé sur ce fil.")

    champs = [req.courant_1, req.courant_2, req.humeur, req.vocabulaire, req.posture, req.temperature]

    if all(c is None for c in champs):
        config = draw_ariston_config()
    else:
        if any(c is None for c in champs):
            raise HTTPException(400, "Tirage manuel : les 6 champs sont requis (ou aucun pour un tirage aléatoire).")
        if req.courant_1 == req.courant_2:
            raise HTTPException(400, "Les deux courants doivent être distincts.")
        for val, liste, nom in [
            (req.courant_1,   ARISTON_COURANTS,      "courant_1"),
            (req.courant_2,   ARISTON_COURANTS,      "courant_2"),
            (req.humeur,      ARISTON_HUMEURS,       "humeur"),
            (req.vocabulaire, ARISTON_VOCABULAIRES,  "vocabulaire"),
            (req.posture,     ARISTON_POSTURES,      "posture"),
        ]:
            if val not in liste:
                raise HTTPException(400, f"Valeur invalide pour {nom}.")
        temperatures_valides = [v for v, _ in ARISTON_TEMPERATURES]
        if req.temperature not in temperatures_valides:
            raise HTTPException(400, "Température invalide.")
        temperature_label = next(l for v, l in ARISTON_TEMPERATURES if v == req.temperature)
        config = {
            "courant_1": req.courant_1, "courant_2": req.courant_2,
            "humeur": req.humeur, "vocabulaire": req.vocabulaire, "posture": req.posture,
            "temperature": req.temperature, "temperature_label": temperature_label,
        }

    ok = set_ariston_config(thread_id, config)
    if not ok:
        raise HTTPException(400, "Un tirage est déjà verrouillé sur ce fil.")
    return config


@app.post("/api/masks/save")
async def save_mask_from_potards(req: MaskSaveRequest):
    """Crée un masque personnalisé (fichier JSON) à partir de l'état actuel
    des curseurs (potards), pour pouvoir le réutiliser ensuite tel quel."""
    from core.hub import load_potards, build_potards_prompt

    name = req.name.strip()
    if not name:
        raise HTTPException(400, "Nom manquant.")
    emoji = (req.emoji or '🎛️').strip() or '🎛️'

    import unicodedata
    mask_id = unicodedata.normalize('NFD', name.lower())
    mask_id = ''.join(c for c in mask_id if unicodedata.category(c) != 'Mn')
    mask_id = re.sub(r'\s+', '_', mask_id)
    mask_id = re.sub(r'[^a-z0-9_]', '', mask_id) or 'masque_perso'

    masks_dir = os.path.join(os.path.dirname(__file__), 'modules', 'masks')
    os.makedirs(masks_dir, exist_ok=True)

    # Éviter d'écraser un masque existant sous le même id
    base_id = mask_id
    n = 2
    while os.path.exists(os.path.join(masks_dir, f'{mask_id}.json')):
        mask_id = f'{base_id}_{n}'
        n += 1

    potards = load_potards()
    system_prompt = build_potards_prompt(potards)

    data = {
        'name':          name,
        'emoji':         emoji,
        'id':            mask_id,
        'nom':           name,
        'system_prompt': system_prompt,
    }
    with open(os.path.join(masks_dir, f'{mask_id}.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return {'id': mask_id, 'label': f"{name} {emoji}".strip()}


# ══════════════════════════════════════════
# IDENTITÉ UTILISATEUR
# ══════════════════════════════════════════

@app.post("/api/identity")
async def set_identity(req: IdentityRequest):
    set_setting('user_name', req.name)
    return {"status": "ok"}

@app.post("/api/onboarding")
async def set_onboarding(req: OnboardingRequest):
    """Premier lancement — sauvegarde le profil de base en mémoire (verrouillé)."""
    from modules.memory import lock_memory
    from core.database import _load_users, _save_users

    name = req.name.strip()
    user_id = _slugify(name)

    # Créer le profil dans users.json s'il n'existe pas encore
    from core.database import verrou_profils_fichier
    with verrou_profils_fichier:
        users = _load_users()
        nouveau = not any(u['id'] == user_id for u in users)
        if nouveau:
            users.append({'id': user_id, 'name': name, 'emoji': '👤',
                          'admin': not any(u.get('admin') for u in users)})
            _save_users(users)
            print(f"[ONBOARDING] Profil créé : {user_id} ({name})")

    # Basculer le contexte sur ce nouvel utilisateur et initialiser sa DB
    set_user_context(user_id)
    init_db(user_id)
    if nouveau:
        from core.database import appliquer_choix_installation
        appliquer_choix_installation()

    set_setting('user_name', name)

    now = datetime.now().isoformat()

    def _rec(type_, predicat, objet, categorie, profondeur, type_temporal):
        key = f"mem_{uuid.uuid4().hex[:8]}"
        return {
            'key':             key,
            'type':            type_,
            'sujet':           name,
            'predicat':        predicat,
            'objet':           objet,
            'valeur':          objet,
            'confiance':       1.0,
            'valence':         0.0,
            'sensibilite':     'neutre',
            'cumulatif':       0,
            'categorie':       categorie,
            'profondeur':      profondeur,
            'type_temporal':   type_temporal,
            'expiration':      None,
            'timestamp':       now,
            'repetitions':     0,
            'poids':           2.0,
            'embedding':       None,
            'memoire_type':    'identite',
            'last_reinforced': None,
            'contexte':        None,
            'registre':        None,
        }

    records = []
    if req.dob:
        set_setting('user_dob', req.dob)
        records.append(_rec('evenement', 'anniversaire', req.dob, 'famille', 3, 'permanent'))

    for record in records:
        save_memory(record)
        lock_memory(record['key'])

    return {"status": "ok", "saved": len(records)}

@app.get("/api/identity")
async def get_identity():
    try:
        return {"name": get_setting('user_name', '')}
    except (RuntimeError, Exception):
        return {"name": ""}

@app.get("/api/session/identity")
async def session_identity(request: Request):
    """Identité Tailscale de la requête et profil NIMM lié (pour l'écran de démarrage)."""
    import core.database as _db
    ts = getattr(request.state, 'tailscale_user', '') or ''
    return {"ts_user": ts, "mapped_user": (_db.find_user_by_ts_login(ts) if ts else None)}


# ══════════════════════════════════════════
# TTS
# ══════════════════════════════════════════

from fastapi.responses import StreamingResponse
import io

class TTSRequest(BaseModel):
    text:  str
    voice: Optional[str] = 'ff_siwis'
    style: Optional[str] = None

@app.post("/api/tts/speak")
async def tts_speak(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(400, "Texte vide.")
    try:
        import asyncio
        from modules.tts import synthesize
        loop = asyncio.get_running_loop()
        voice = req.voice or 'ff_siwis'
        # Style : priorité au champ de la requête, sinon réglage persisté (voix Gemini seulement)
        style = (req.style or "").strip()
        if not style and voice.startswith('gemini:'):
            style = get_setting("gemini_tts_style", "")
        # Lire la clé API dans le contexte asyncio (avant le thread executor) —
        # les ContextVar ne traversent pas vers le thread, donc get_api_keys_effectives()
        # DOIT être appelé ICI, pendant qu'on est encore dans le contexte
        # utilisateur, et non à l'intérieur de synthesize() (cf. bug voix Gemini
        # muettes malgré une clé configurée — ARCHITECTURE.md).
        _synth_key = ''
        if voice.startswith('elevenlabs:'):
            _synth_key = get_external_key('elevenlabs')
        elif voice.startswith('voxtral:'):
            try:
                from core.database import get_api_keys_effectives
                _synth_key = (get_api_keys_effectives().get('mistral') or '').strip()
            except Exception:
                _synth_key = ''
        elif voice.startswith('gemini:'):
            try:
                from core.database import get_api_keys_effectives
                _keys = get_api_keys_effectives() or {}
                _synth_key = (_keys.get('gemini') or _keys.get('google') or '').strip()
            except Exception:
                _synth_key = ''
        import functools as _ft
        audio_bytes, media_type = await loop.run_in_executor(
            None, _ft.partial(synthesize, req.text, voice, style, _synth_key)
        )
        if not audio_bytes:
            # La synthèse a échoué en silence côté moteur (clé invalide, quota
            # dépassé, service indisponible...) — sans ce garde-fou, BytesIO(None)
            # plantait plus bas avec un message technique illisible.
            raise HTTPException(502, "La synthèse vocale a échoué (clé API invalide, quota dépassé, ou service momentanément indisponible). Vérifie tes clés API et réessaie.")
        ext = 'mp3' if 'mpeg' in media_type else 'wav'
        return StreamingResponse(
            io.BytesIO(audio_bytes),
            media_type=media_type,
            headers={"Content-Disposition": f"inline; filename=nimm.{ext}"}
        )
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(500, f"Erreur TTS : {e}")

@app.get("/api/tts/voices")
async def tts_voices():
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    try:
        from modules.tts import list_voices
        import asyncio as _aio_v
        return {"voices": await _aio_v.to_thread(list_voices)}
    except Exception as e:
        return {"voices": [], "error": str(e)}

@app.get("/api/coanimm/list_voices")
async def coanimm_list_voices():
    """Liste les voix TTS disponibles (pour CoaNIMM nimm_list_voices)."""
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    try:
        from modules.tts import list_voices
        import asyncio as _aio_v
        voices = await _aio_v.to_thread(list_voices)
        return {"voices": [{"id": v["id"], "label": v["label"], "engine": v.get("engine","")} for v in voices]}
    except Exception as e:
        return {"voices": [], "error": str(e)}


# ══════════════════════════════════════════
# VOICE BANKING — Voxtral TTS (Mistral)
# ══════════════════════════════════════════

async def _lire_url(req, timeout):
    """Appel réseau urllib fait à part, pour ne pas figer le serveur."""
    import asyncio, urllib.request

    def _lire():
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()

    return await asyncio.to_thread(_lire)


class VoiceCreateReq(BaseModel):
    name: str
    language: str = "fr"
    gender: str = ""

@app.post("/api/voice/create")
async def voice_create(name: str = Form(...), language: str = Form("fr"),
                       gender: str = Form(""), file: UploadFile = File(...)):
    """Upload un audio + crée un profil de voix chez Mistral Voxtral."""
    import base64, json
    from core.database import get_api_keys_effectives, create_voice_profile
    keys = get_api_keys_effectives()
    api_key = (keys.get("mistral") or "").strip()
    if not api_key:
        raise HTTPException(400, "Clé API Mistral non configurée.")
    audio_bytes = await file.read()
    if len(audio_bytes) < 1000:
        raise HTTPException(400, "Fichier audio trop court ou vide.")
    # Sauvegarder le sample localement
    import os, time
    voice_dir = os.path.join("data", "voice_samples")
    os.makedirs(voice_dir, exist_ok=True)
    ext = (file.filename or "sample.mp3").rsplit(".", 1)[-1].lower()
    ext = "".join(c for c in ext if c.isalnum())[:8] or "mp3"
    sample_path = os.path.join(voice_dir, f"sample_{int(time.time())}.{ext}")
    with open(sample_path, "wb") as fp:
        fp.write(audio_bytes)
    # Créer la voix chez Mistral
    audio_b64 = base64.b64encode(audio_bytes).decode()
    body = json.dumps({
        "name": name,
        "sample_audio": audio_b64,
        "sample_filename": file.filename or f"sample.{ext}",
        "languages": [language],
        "gender": gender or None,
    }).encode("utf-8")
    import urllib.request, urllib.error
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/audio/voices",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        data = json.loads(await _lire_url(req, 30))
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise HTTPException(502, f"Erreur Mistral API : {e.code} — {detail}")
    mistral_voice_id = data.get("id", "")
    if not mistral_voice_id:
        raise HTTPException(502, f"Mistral n'a pas retourné d'id : {data}")
    # Enregistrer en base
    pid = create_voice_profile(name=name, mistral_voice_id=mistral_voice_id,
                               sample_path=sample_path, language=language, gender=gender)
    return {"status": "ok", "profile_id": pid, "mistral_voice_id": mistral_voice_id, "name": name}


@app.get("/api/voice/profiles")
async def voice_profiles_list():
    """Liste les profils de voix personnalisées."""
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import list_voice_profiles
    profiles = list_voice_profiles()
    # Ne pas exposer sample_path
    for p in profiles:
        p.pop("sample_path", None)
    return {"profiles": profiles}


@app.post("/api/voice/default/{pid}")
async def voice_set_default(pid: str):
    """Définit un profil comme voix TTS par défaut."""
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import set_default_voice_profile, get_voice_profile
    if not get_voice_profile(pid):
        raise HTTPException(404, "Profil introuvable.")
    set_default_voice_profile(pid)
    return {"status": "ok", "default_profile_id": pid}



@app.get("/api/voice/list-mistral")
async def voice_list_mistral():
    """Liste les voix stockées chez Mistral (diagnostic)."""
    import json, urllib.request
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import get_api_keys_effectives
    api_key = (get_api_keys_effectives().get("mistral") or "").strip()
    if not api_key:
        return {"error": "Clé API Mistral non configurée"}
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/audio/voices",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    try:
        return {"mistral_voices": json.loads(await _lire_url(req, 15))}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/voice/test-tts/{pid}")
async def voice_test_tts(pid: str):
    """Teste la synthèse Voxtral pour un profil donné (diagnostic)."""
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    import json, urllib.request, traceback as _tb
    from core.database import get_voice_profile, get_api_keys_effectives
    profile = get_voice_profile(pid)
    if not profile:
        return {"error": "Profil introuvable", "pid": pid}
    vid = profile.get("mistral_voice_id", "")
    if not vid:
        return {"error": "mistral_voice_id vide dans la DB", "profile": dict(profile)}
    api_key = (get_api_keys_effectives().get("mistral") or "").strip()
    if not api_key:
        return {"error": "Clé API Mistral non configurée"}
    body = json.dumps({"voice_id": vid, "input": "Test.", "response_format": "mp3"}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/audio/speech",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        import base64 as _b64
        data = json.loads(await _lire_url(req, 30))
        audio_b64 = data.get("audio_data", "")
        return {
            "ok": True,
            "voice_id": vid,
            "audio_bytes": len(_b64.b64decode(audio_b64)) if audio_b64 else 0,
            "keys_in_response": list(data.keys()),
        }
    except urllib.error.HTTPError as e:
        body = ""
        try: body = e.read().decode("utf-8", errors="replace")
        except: pass
        return {"error": f"HTTP {e.code}: {e.reason}", "mistral_error_body": body,
                "request_body_sent": {"voice_id": vid, "input": "Test.", "response_format": "mp3"}, "voice_id": vid}
    except Exception as e:
        return {"error": str(e), "traceback": _tb.format_exc(), "voice_id": vid}


@app.delete("/api/voice/profile/{pid}")
async def voice_delete_profile(pid: str):
    """Supprime un profil de voix (local + Mistral)."""
    import urllib.request
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import get_api_keys_effectives, get_voice_profile, delete_voice_profile
    profile = get_voice_profile(pid)
    if not profile:
        raise HTTPException(404, "Profil introuvable.")
    # Tenter de supprimer chez Mistral
    keys = get_api_keys_effectives()
    api_key = (keys.get("mistral") or "").strip()
    if api_key and profile.get("mistral_voice_id"):
        try:
            req = urllib.request.Request(
                f'https://api.mistral.ai/v1/audio/voices/{profile["mistral_voice_id"]}',
                method="DELETE",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            await _lire_url(req, 10)
        except Exception as e:
            print(f"[VOICE] Suppression Mistral échouée : {e}")
    delete_voice_profile(pid)
    return {"status": "ok"}


@app.get("/api/voice/export/{pid}")
async def voice_export(pid: str):
    """Exporte un profil de voix en .nimmvoice (zip : sample audio + metadata JSON)."""
    import json, os, zipfile, io
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import get_voice_profile
    profile = get_voice_profile(pid)
    if not profile:
        raise HTTPException(404, "Profil introuvable.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        meta = {
            "name": profile["name"],
            "mistral_voice_id": profile["mistral_voice_id"],
            "language": profile.get("language", "fr"),
            "gender": profile.get("gender", ""),
            "created_at": profile.get("created_at", ""),
            "nimm_version": "1.0",
        }
        zf.writestr("metadata.json", json.dumps(meta, ensure_ascii=False, indent=2))
        sp = profile.get("sample_path", "")
        if sp and os.path.isfile(sp):
            zf.write(sp, "sample" + os.path.splitext(sp)[1])
    buf.seek(0)
    safe_name = profile["name"].replace(" ", "_").lower()
    return StreamingResponse(buf, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.nimmvoice"'})


@app.post("/api/voice/import")
async def voice_import(file: UploadFile = File(...), recreate: str = Form("0")):
    """Importe un profil .nimmvoice. Si recreate=1, recree la voix chez Mistral."""
    import json, os, zipfile, io, time, base64, urllib.request, urllib.error
    from core.database import _load_users
    if not get_current_user():
        _users = _load_users()
        if _users: set_user_context(_users[0]['id'])
    from core.database import create_voice_profile, get_api_keys_effectives
    data = await file.read()
    buf = io.BytesIO(data)
    try:
        with zipfile.ZipFile(buf) as zf:
            meta = json.loads(zf.read("metadata.json"))
            sample_files = [n for n in zf.namelist() if n.startswith("sample")]
            sample_bytes = b""
            sample_ext = ".mp3"
            sample_path = ""
            if sample_files:
                voice_dir = os.path.join("data", "voice_samples")
                os.makedirs(voice_dir, exist_ok=True)
                sample_ext = os.path.splitext(sample_files[0])[1] or ".mp3"
                sample_path = os.path.join(voice_dir, f"import_{int(time.time())}{sample_ext}")
                sample_bytes = zf.read(sample_files[0])
                with open(sample_path, "wb") as fp:
                    fp.write(sample_bytes)
    except Exception as e:
        raise HTTPException(400, f"Fichier .nimmvoice invalide : {e}")
    name = meta.get("name", "Voix importee")
    mistral_voice_id = meta.get("mistral_voice_id", "")
    recreated = False
    if recreate == "1":
        if not sample_bytes:
            raise HTTPException(400, "Impossible de recreer : aucun sample audio dans le fichier.")
        api_key = (get_api_keys_effectives().get("mistral") or "").strip()
        if not api_key:
            raise HTTPException(400, "Cle API Mistral non configuree.")
        body = json.dumps({
            "name": name,
            "sample_audio": base64.b64encode(sample_bytes).decode(),
            "sample_filename": f"sample{sample_ext}",
            "languages": [meta.get("language", "fr")],
            "gender": meta.get("gender") or None,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.mistral.ai/v1/audio/voices",
            data=body,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        try:
            mdata = json.loads(await _lire_url(req, 30))
            mistral_voice_id = mdata.get("id", "")
            recreated = True
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            raise HTTPException(502, f"Erreur Mistral API : {e.code} - {detail}")
    pid = create_voice_profile(
        name=name,
        mistral_voice_id=mistral_voice_id,
        sample_path=sample_path,
        language=meta.get("language", "fr"),
        gender=meta.get("gender", ""),
    )
    return {"status": "ok", "profile_id": pid, "name": name, "recreated": recreated}

# ══════════════════════════════════════════
# AGENTS MISTRAL — gestion + conversations
# ══════════════════════════════════════════

import urllib.request as _ur, urllib.error as _uerr, json as _json_mod

def _mistral_api_key() -> str:
    """Retourne la clé API Mistral ou lève HTTPException."""
    from core.database import get_api_keys_effectives
    key = (get_api_keys_effectives().get('mistral') or '').strip()
    if not key:
        raise HTTPException(400, "Clé API Mistral non configurée.")
    return key


def _mistral_request(method: str, path: str, body: dict = None, api_key: str = None, timeout: int = 30):
    """Appel HTTP vers api.mistral.ai/v1/{path}. Retourne le dict JSON."""
    key = api_key or _mistral_api_key()
    data = _json_mod.dumps(body).encode() if body else None
    req = _ur.Request(
        f'https://api.mistral.ai/v1/{path}',
        data=data, method=method,
        headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
    )
    try:
        with _ur.urlopen(req, timeout=timeout) as resp:
            return _json_mod.loads(resp.read())
    except _uerr.HTTPError as e:
        detail = e.read().decode(errors='replace')
        raise HTTPException(e.code, f'Erreur Mistral API : {detail}')


class MistralAgentReq(BaseModel):
    name: str
    description: str = ''
    instructions: str = ''
    tools: list = []
    model: str = 'mistral-large-latest'


@app.post('/api/mistral-agents/create')
async def mistral_agent_create(req: MistralAgentReq):
    """Crée un agent dans Mistral Studio et le stocke localement."""
    from core.database import upsert_mistral_agent
    body = {
        'name': req.name,
        'description': req.description,
        'instructions': req.instructions,
        'model': req.model,
        'tools': req.tools,
    }
    data = _mistral_request('POST', 'beta/agents', body)
    agent_id = data.get('id', '')
    if not agent_id:
        raise HTTPException(502, f'Mistral n\'a pas retourné d\'id : {data}')
    upsert_mistral_agent(agent_id=agent_id, name=req.name, description=req.description,
                          instructions=req.instructions, tools=req.tools, model=req.model)
    return {'status': 'ok', 'agent_id': agent_id, 'name': req.name}


@app.get('/api/mistral-agents/list')
async def mistral_agents_list():
    """Liste les agents enregistrés localement + rafraîchit depuis Mistral si possible."""
    from core.database import list_mistral_agents, upsert_mistral_agent, get_api_keys_effectives
    # Tenter de récupérer la liste depuis Mistral
    try:
        key = (get_api_keys_effectives().get('mistral') or '').strip()
        if key:
            data = _mistral_request('GET', 'beta/agents', api_key=key, timeout=8)
            for ag in (data.get('data') or []):
                tools = [t.get('type', t) if isinstance(t, dict) else t for t in (ag.get('tools') or [])]
                upsert_mistral_agent(
                    agent_id=ag.get('id',''), name=ag.get('name',''),
                    description=ag.get('description',''), instructions=ag.get('instructions',''),
                    tools=tools, model=ag.get('model','mistral-large-latest')
                )
    except Exception:
        pass
    return {'agents': list_mistral_agents()}


@app.get('/api/mistral-agents/{agent_id}')
async def mistral_agent_get(agent_id: str):
    """Retourne les détails d'un agent (local + Mistral si possible)."""
    from core.database import get_mistral_agent, upsert_mistral_agent
    try:
        data = _mistral_request('GET', f'beta/agents/{agent_id}', timeout=8)
        tools = [t.get('type', t) if isinstance(t, dict) else t for t in (data.get('tools') or [])]
        upsert_mistral_agent(agent_id=agent_id, name=data.get('name',''),
                              description=data.get('description',''),
                              instructions=data.get('instructions',''),
                              tools=tools, model=data.get('model','mistral-large-latest'))
    except Exception:
        pass
    agent = get_mistral_agent(agent_id)
    if not agent:
        raise HTTPException(404, 'Agent introuvable.')
    return agent


class MistralAgentUpdateReq(BaseModel):
    name: str = ''
    description: str = ''
    instructions: str = ''
    tools: list = []
    model: str = ''


@app.patch('/api/mistral-agents/{agent_id}')
async def mistral_agent_update(agent_id: str, req: MistralAgentUpdateReq):
    """Met à jour un agent dans Mistral Studio et localement."""
    from core.database import upsert_mistral_agent, get_mistral_agent
    existing = get_mistral_agent(agent_id)
    body = {k: v for k, v in {
        'name': req.name or existing.get('name',''),
        'description': req.description if req.description else existing.get('description',''),
        'instructions': req.instructions if req.instructions else existing.get('instructions',''),
        'model': req.model or existing.get('model','mistral-large-latest'),
        'tools': req.tools if req.tools else existing.get('tools',[]),
    }.items() if v}
    _mistral_request('PATCH', f'beta/agents/{agent_id}', body)
    upsert_mistral_agent(agent_id=agent_id, **{k: body[k] for k in
        ['name','description','instructions','model'] if k in body},
        tools=body.get('tools',[]))
    return {'status': 'ok', 'agent_id': agent_id}


@app.delete('/api/mistral-agents/{agent_id}')
async def mistral_agent_delete(agent_id: str):
    """Supprime un agent de Mistral Studio et de la base locale."""
    from core.database import delete_mistral_agent_local
    try:
        _mistral_request('DELETE', f'beta/agents/{agent_id}', timeout=10)
    except HTTPException:
        pass
    delete_mistral_agent_local(agent_id)
    return {'status': 'ok'}


# ── Conversations ──

class MistralConvStartReq(BaseModel):
    agent_id: str
    message: str
    thread_id: str = ''
    store: bool = True


@app.post('/api/mistral-conversations/start')
async def mistral_conv_start(req: MistralConvStartReq):
    """Démarre ou continue une conversation Mistral avec un agent."""
    from core.database import get_mistral_conversation, save_mistral_conversation
    existing = get_mistral_conversation(req.agent_id, req.thread_id) if req.thread_id else {}
    if existing:
        # Continuer la conversation existante
        body = {'inputs': req.message, 'store': req.store}
        data = _mistral_request('POST', f'beta/conversations/{existing["id"]}/append', body)
        conv_id = existing['id']
    else:
        # Nouvelle conversation
        body = {'agent_id': req.agent_id, 'inputs': req.message, 'store': req.store}
        data = _mistral_request('POST', 'beta/conversations', body)
        conv_id = data.get('id', data.get('conversation_id', ''))
        if conv_id and req.thread_id:
            save_mistral_conversation(conv_id, req.agent_id, req.thread_id)
    # Extraire le texte de réponse
    outputs = data.get('outputs') or data.get('entries') or []
    reply = ''
    for entry in outputs:
        if isinstance(entry, dict):
            content = entry.get('content') or entry.get('message', {}).get('content', '')
            if isinstance(content, list):
                for c in content:
                    if isinstance(c, dict) and c.get('type') == 'text':
                        reply += c.get('text', '')
            elif isinstance(content, str):
                reply += content
    tool_calls = [e for e in outputs
                  if isinstance(e, dict) and e.get('type') in ('tool_call','function_call')]
    return {
        'reply': reply.strip(),
        'conversation_id': conv_id,
        'tool_calls': tool_calls,
        'raw': data,
    }


# ── Upload fichier pour un agent (document library) ──

@app.post('/api/mistral-agents/{agent_id}/upload-file')
async def mistral_agent_upload_file(agent_id: str, file: UploadFile = File(...)):
    """Upload un fichier dans la bibliothèque de documents d'un agent Mistral."""
    key = _mistral_api_key()
    content = await file.read()
    # Mistral Files API : multipart/form-data
    boundary = b'----NimmBoundary7x9k'
    fname = (file.filename or 'document.pdf').encode('utf-8')
    body = (
        b'--' + boundary + b'\r\n'
        b'Content-Disposition: form-data; name="purpose"\r\n\r\n'
        b'agents\r\n'
        b'--' + boundary + b'\r\n'
        b'Content-Disposition: form-data; name="file"; filename="' + fname + b'"\r\n'
        b'Content-Type: application/octet-stream\r\n\r\n'
        + content +
        b'\r\n--' + boundary + b'--\r\n'
    )
    req = _ur.Request(
        'https://api.mistral.ai/v1/files',
        data=body, method='POST',
        headers={
            'Authorization': f'Bearer {key}',
            'Content-Type': f'multipart/form-data; boundary={boundary.decode()}',
        }
    )
    try:
        with _ur.urlopen(req, timeout=60) as resp:
            file_data = _json_mod.loads(resp.read())
    except _uerr.HTTPError as e:
        raise HTTPException(e.code, e.read().decode(errors='replace'))
    # Associer le fichier à l'agent
    file_id = file_data.get('id', '')
    if file_id:
        try:
            _mistral_request('POST', f'beta/agents/{agent_id}/files', {'file_id': file_id}, api_key=key)
        except Exception:
            pass
    return {'status': 'ok', 'file_id': file_id, 'filename': file.filename}


# ── CoaNIMM : route pour invoquer un agent Mistral ──

class CoanimmMistralAgentReq(BaseModel):
    agent_id: str
    message: str
    thread_id: Optional[str] = None
    new_conversation: bool = False


@app.post('/api/coanimm/mistral_agent')
async def coanimm_mistral_agent(req: CoanimmMistralAgentReq):
    """CoaNIMM invoque un agent Mistral et retourne sa réponse."""
    import core.database as _db
    if 'mistral_agent' in _db.list_coanimm_disabled_tools():
        return {'result': '[Outil Agents Mistral désactivé]'}
    conv_start = MistralConvStartReq(
        agent_id=req.agent_id,
        message=req.message,
        thread_id=req.thread_id or '',
        store=True,
    )
    result = await mistral_conv_start(conv_start)
    reply = result.get('reply') or '[Pas de réponse de l\'agent]'
    tool_calls = result.get('tool_calls', [])
    if tool_calls:
        tools_summary = ', '.join(
            (t.get('function', {}).get('name') or t.get('name', '?'))
            for t in tool_calls
        )
        reply += f'\n\n*Outils utilisés par l\'agent : {tools_summary}*'
    return {'result': reply, 'conversation_id': result.get('conversation_id')}


@app.post('/api/coanimm/mistral_list_agents')
async def coanimm_mistral_list_agents():
    """CoaNIMM liste les agents Mistral disponibles."""
    data = await mistral_agents_list()
    agents = data.get('agents', [])
    if not agents:
        return {'result': 'Aucun agent Mistral configuré. Créez-en un dans Paramètres > Agents Mistral.'}
    lines = ['Agents Mistral disponibles :']
    for ag in agents:
        tools = ', '.join(str(t) for t in (ag.get('tools') or [])[:5]) or 'aucun outil'
        lines.append(f"• **{ag['name']}** (ID : `{ag['agent_id']}`) — {ag.get('description','') or 'sans description'} — outils : {tools}")
    return {'result': '\n'.join(lines)}

# ══════════════════════════════════════════
# UPLOAD — Image / PDF
# ══════════════════════════════════════════
# ── MISTRAL BATCH ───────────────────────────────────────────────────────────────────────────────

class MistralBatchSubmitReq(BaseModel):
    prompts: list
    model: str = "mistral-small-latest"
    max_tokens: int = 1024
    temperature: float = 0.7

@app.post("/api/mistral/batch/submit")
async def mistral_batch_submit(req: MistralBatchSubmitReq):
    """Soumet un lot de requêtes à l'API Mistral Batch (/v1/batch/jobs).
    Chaque élément de `prompts` peut être une chaîne (user only) ou
    un dict {system, user} pour contrôler le system prompt par requête.
    Renvoie le job_id pour suivi.
    """
    import httpx, json as _json
    from core.database import get_api_keys_effectives
    api_key = (get_api_keys_effectives().get('mistral') or '').strip()
    if not api_key:
        raise HTTPException(400, "Clé Mistral non configurée")
    lines = []
    for i, p in enumerate(req.prompts):
        if isinstance(p, str):
            messages = [{"role": "user", "content": p}]
        else:
            messages = []
            if p.get("system"):
                messages.append({"role": "system", "content": p["system"]})
            messages.append({"role": "user", "content": p.get("user", "")})
        lines.append(_json.dumps({
            "custom_id": f"req-{i}",
            "body": {
                "model": req.model,
                "messages": messages,
                "max_tokens": req.max_tokens,
                "temperature": req.temperature,
            }
        }, ensure_ascii=False))
    jsonl_content = ("\n".join(lines) + "\n").encode("utf-8")
    async with httpx.AsyncClient(timeout=60) as client:
        upload_r = await client.post(
            "https://api.mistral.ai/v1/files",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": ("batch.jsonl", jsonl_content, "application/octet-stream")},
            data={"purpose": "batch"},
        )
        upload_r.raise_for_status()
        file_id = upload_r.json()["id"]
        job_r = await client.post(
            "https://api.mistral.ai/v1/batch/jobs",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"input_files": [file_id], "model": req.model, "endpoint": "/v1/chat/completions"},
        )
        job_r.raise_for_status()
        job = job_r.json()
    return {"job_id": job["id"], "status": job.get("status"), "file_id": file_id}

# ── Traitement par lots Anthropic (−50 % sur les tokens, résultat différé) ──

class AnthropicBatchSubmitReq(BaseModel):
    prompts: list
    model: Optional[str] = None
    max_tokens: int = 1024
    temperature: float = 0.7
    system: Optional[str] = None

def _gemini_batch_headers():
    from core.database import get_api_keys_effectives
    key = (get_api_keys_effectives().get('gemini') or '').strip()
    if not key:
        raise HTTPException(400, "Clé Gemini non configurée")
    return {"x-goog-api-key": key, "content-type": "application/json"}

_GEMINI_ETATS = {
    "JOB_STATE_PENDING": "en attente",
    "JOB_STATE_QUEUED": "en file d'attente",
    "JOB_STATE_RUNNING": "en cours",
    "JOB_STATE_SUCCEEDED": "terminé",
    "JOB_STATE_FAILED": "échoué",
    "JOB_STATE_CANCELLED": "annulé",
    "JOB_STATE_EXPIRED": "expiré (48 h dépassées)",
}

class GeminiBatchSubmitReq(BaseModel):
    prompts: List = []
    model: Optional[str] = None
    system: Optional[str] = None
    max_tokens: int = 1024
    temperature: float = 0.7

@app.post("/api/gemini/batch/submit")
async def gemini_batch_submit(req: GeminiBatchSubmitReq):
    """Soumet un lot de requêtes à l'API Batch de Gemini (moitié prix, asynchrone,
    48 h maximum). Chaque élément de `prompts` est une chaîne ou {system, user}."""
    import httpx
    from core.engine import _resolve_model
    if not req.prompts:
        raise HTTPException(400, "Aucune requête à envoyer.")
    modele = _resolve_model('gemini', req.model)
    requetes = []
    for i, p in enumerate(req.prompts):
        sys_p, user_p = req.system or "", p
        if isinstance(p, dict):
            sys_p = p.get("system") or sys_p
            user_p = p.get("user", "")
        r = {"contents": [{"role": "user", "parts": [{"text": str(user_p)}]}],
             "generation_config": {"maxOutputTokens": req.max_tokens,
                                   "temperature": req.temperature}}
        if sys_p:
            r["system_instruction"] = {"parts": [{"text": sys_p}]}
        requetes.append({"request": r, "metadata": {"key": f"req_{i}"}})
    corps = {"batch": {"display_name": f"NIMM {len(requetes)} requêtes",
                       "input_config": {"requests": {"requests": requetes}}}}
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:batchGenerateContent",
            headers=_gemini_batch_headers(), json=corps)
        if r.status_code >= 400:
            from core.engine import _gemini_message_erreur
            raise HTTPException(r.status_code, _gemini_message_erreur(r))
        data = r.json()
    return {"batch_id": data.get("name", ""), "status": "JOB_STATE_PENDING",
            "total": len(requetes)}

def _gemini_batch_etat(data: dict) -> str:
    """L'état vit dans metadata.state, mais certaines réponses le placent à la
    racine : on regarde les deux plutôt que d'annoncer « inconnu » à tort."""
    meta = data.get("metadata") or {}
    return (meta.get("state") or data.get("state")
            or ("JOB_STATE_SUCCEEDED" if data.get("done") else "JOB_STATE_RUNNING"))

@app.get("/api/gemini/batch/status/{batch_id:path}")
async def gemini_batch_status(batch_id: str):
    """Avancement d'un lot Gemini. `batch_id` est de la forme « batches/123 »."""
    import httpx
    nom = batch_id if batch_id.startswith("batches/") else f"batches/{batch_id}"
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(f"https://generativelanguage.googleapis.com/v1beta/{nom}",
                             headers=_gemini_batch_headers())
        if r.status_code >= 400:
            from core.engine import _gemini_message_erreur
            raise HTTPException(r.status_code, _gemini_message_erreur(r))
        data = r.json()
    etat = _gemini_batch_etat(data)
    fini = etat in ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED",
                    "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED")
    return {"batch_id": nom, "status": etat,
            "libelle": _GEMINI_ETATS.get(etat, etat), "termine": fini,
            "erreur": str((data.get("error") or {}).get("message") or "")}

def _gemini_batch_extraire(data: dict) -> list:
    """Remet les réponses d'un lot dans l'ordre de soumission.

    Gemini range les résultats tantôt sous response.inlinedResponses, tantôt
    sous dest.inlinedResponses, et la liste elle-même est parfois encapsulée
    une fois de plus. On accepte les trois formes : mieux vaut un peu de
    souplesse ici qu'une page blanche après une heure d'attente.
    """
    brut = ((data.get("response") or {}).get("inlinedResponses")
            or (data.get("dest") or {}).get("inlinedResponses") or [])
    if isinstance(brut, dict):
        brut = brut.get("inlinedResponses") or []
    sorties = []
    for i, item in enumerate(brut):
        cle = ((item.get("metadata") or {}).get("key")
               or item.get("key") or f"req_{i}")
        texte, erreur = "", ""
        rep = item.get("response") or {}
        if item.get("error"):
            e = item["error"]
            erreur = str(e.get("message") if isinstance(e, dict) else e)
        else:
            cand = (rep.get("candidates") or [{}])[0]
            texte = "".join(pp.get("text", "")
                            for pp in ((cand.get("content") or {}).get("parts") or [])
                            if "text" in pp)
            if not texte and cand.get("finishReason") in ("SAFETY", "RECITATION"):
                erreur = f"réponse bloquée ({cand['finishReason']})"
        sorties.append({"custom_id": cle, "text": texte, "error": erreur})
    def _rang(e):
        try:
            return int(str(e["custom_id"]).rsplit("_", 1)[-1])
        except (ValueError, KeyError):
            return 1 << 30
    sorties.sort(key=_rang)
    return sorties

@app.get("/api/gemini/batch/results/{batch_id:path}")
async def gemini_batch_results(batch_id: str):
    """Résultats d'un lot Gemini terminé. Si Gemini a déposé les résultats dans
    un fichier plutôt qu'en ligne, on le télécharge."""
    import httpx, json as _json
    nom = batch_id if batch_id.startswith("batches/") else f"batches/{batch_id}"
    async with httpx.AsyncClient(timeout=180) as client:
        r = await client.get(f"https://generativelanguage.googleapis.com/v1beta/{nom}",
                             headers=_gemini_batch_headers())
        if r.status_code >= 400:
            from core.engine import _gemini_message_erreur
            raise HTTPException(r.status_code, _gemini_message_erreur(r))
        data = r.json()
        etat = _gemini_batch_etat(data)
        if etat != "JOB_STATE_SUCCEEDED":
            return {"status": etat, "results": [],
                    "message": f"Le lot est {_GEMINI_ETATS.get(etat, etat)}."}
        sorties = _gemini_batch_extraire(data)
        if not sorties:
            fichier = ((data.get("response") or {}).get("responsesFile")
                       or (data.get("dest") or {}).get("fileName") or "")
            if fichier:
                d = await client.get(
                    f"https://generativelanguage.googleapis.com/download/v1beta/{fichier}:download?alt=media",
                    headers=_gemini_batch_headers())
                if d.status_code < 400:
                    lignes = []
                    for ligne in d.text.splitlines():
                        ligne = ligne.strip()
                        if not ligne:
                            continue
                        try:
                            lignes.append(_json.loads(ligne))
                        except Exception:
                            continue
                    sorties = _gemini_batch_extraire({"response": {"inlinedResponses": lignes}})
    return {"status": "ended", "results": sorties}

@app.delete("/api/gemini/batch/{batch_id:path}")
async def gemini_batch_cancel(batch_id: str):
    """Annule un lot Gemini en cours."""
    import httpx
    nom = batch_id if batch_id.startswith("batches/") else f"batches/{batch_id}"
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"https://generativelanguage.googleapis.com/v1beta/{nom}:cancel",
                              headers=_gemini_batch_headers())
        if r.status_code >= 400:
            from core.engine import _gemini_message_erreur
            raise HTTPException(r.status_code, _gemini_message_erreur(r))
    return {"status": "ok", "batch": "JOB_STATE_CANCELLED"}

def _anthropic_batch_headers():
    from core.database import get_api_keys_effectives
    key = (get_api_keys_effectives().get('anthropic') or '').strip()
    if not key:
        raise HTTPException(400, "Clé Anthropic non configurée")
    return {"x-api-key": key, "anthropic-version": "2023-06-01",
            "content-type": "application/json"}

@app.post("/api/anthropic/batch/submit")
async def anthropic_batch_submit(req: AnthropicBatchSubmitReq):
    """Soumet un lot de requêtes à l'API Message Batches (moitié prix, traitement
    asynchrone). Chaque élément de `prompts` est une chaîne ou {system, user}."""
    import httpx
    from core.engine import _PROVIDER_DEFAULT_MODEL
    if not req.prompts:
        raise HTTPException(400, "Aucune requête à envoyer.")
    modele = req.model or _PROVIDER_DEFAULT_MODEL['anthropic']
    requetes = []
    for i, p in enumerate(req.prompts):
        sys_p, user_p = req.system or "", p
        if isinstance(p, dict):
            sys_p = p.get("system") or sys_p
            user_p = p.get("user", "")
        params = {"model": modele, "max_tokens": req.max_tokens,
                  "temperature": req.temperature,
                  "messages": [{"role": "user", "content": str(user_p)}]}
        if sys_p:
            params["system"] = sys_p
        requetes.append({"custom_id": f"req_{i}", "params": params})
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post("https://api.anthropic.com/v1/messages/batches",
                              headers=_anthropic_batch_headers(),
                              json={"requests": requetes})
        r.raise_for_status()
        data = r.json()
    return {"batch_id": data.get("id"), "status": data.get("processing_status"),
            "total": len(requetes)}

@app.get("/api/anthropic/batch/status/{batch_id}")
async def anthropic_batch_status(batch_id: str):
    """Avancement d'un lot Anthropic."""
    import httpx
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"https://api.anthropic.com/v1/messages/batches/{batch_id}",
                             headers=_anthropic_batch_headers())
        r.raise_for_status()
        data = r.json()
    c = data.get("request_counts", {}) or {}
    return {"batch_id": batch_id, "status": data.get("processing_status"),
            "succeeded": c.get("succeeded", 0), "errored": c.get("errored", 0),
            "processing": c.get("processing", 0), "canceled": c.get("canceled", 0),
            "expired": c.get("expired", 0), "results_url": data.get("results_url")}

@app.get("/api/anthropic/batch/results/{batch_id}")
async def anthropic_batch_results(batch_id: str):
    """Résultats d'un lot terminé. L'ordre n'est PAS garanti : on réordonne
    d'après custom_id pour retrouver l'ordre des requêtes soumises."""
    import httpx, json as _json
    async with httpx.AsyncClient(timeout=120) as client:
        s = await client.get(f"https://api.anthropic.com/v1/messages/batches/{batch_id}",
                             headers=_anthropic_batch_headers())
        s.raise_for_status()
        info = s.json()
        if info.get("processing_status") != "ended":
            return {"status": info.get("processing_status"), "results": [],
                    "message": "Le lot est encore en cours de traitement."}
        url = info.get("results_url")
        if not url:
            return {"status": "ended", "results": [], "message": "Aucun résultat disponible."}
        r = await client.get(url, headers=_anthropic_batch_headers())
        r.raise_for_status()
        brut = r.text
    sorties = []
    for ligne in brut.splitlines():
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            o = _json.loads(ligne)
        except Exception:
            continue
        res = o.get("result", {}) or {}
        texte, erreur = "", ""
        if res.get("type") == "succeeded":
            msg = res.get("message", {}) or {}
            texte = "".join(b.get("text", "") for b in msg.get("content", [])
                            if b.get("type") == "text")
        else:
            erreur = str((res.get("error") or {}).get("message") or res.get("type") or "échec")
        sorties.append({"custom_id": o.get("custom_id", ""), "text": texte, "error": erreur})
    def _rang(e):
        try:
            return int(str(e["custom_id"]).rsplit("_", 1)[-1])
        except (ValueError, KeyError):
            return 1 << 30
    sorties.sort(key=_rang)
    return {"status": "ended", "results": sorties}

@app.delete("/api/anthropic/batch/{batch_id}")
async def anthropic_batch_cancel(batch_id: str):
    """Annule un lot en cours."""
    import httpx
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"https://api.anthropic.com/v1/messages/batches/{batch_id}/cancel",
                              headers=_anthropic_batch_headers())
        r.raise_for_status()
        return {"status": "ok", "batch": r.json().get("processing_status")}

@app.get("/api/mistral/batch/status/{job_id}")
async def mistral_batch_status(job_id: str):
    """Statut d'un job batch Mistral."""
    import httpx
    from core.database import get_api_keys_effectives
    api_key = (get_api_keys_effectives().get('mistral') or '').strip()
    if not api_key:
        raise HTTPException(400, "Clé Mistral non configurée")
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(
            f"https://api.mistral.ai/v1/batch/jobs/{job_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        r.raise_for_status()
    data = r.json()
    return {
        "job_id": job_id,
        "status": data.get("status"),
        "total_requests": data.get("total_requests"),
        "succeeded_requests": data.get("succeeded_requests"),
        "failed_requests": data.get("failed_requests"),
        "output_file": (data.get("output_files") or [None])[0],
        "error_file": (data.get("error_files") or [None])[0],
    }

@app.get("/api/mistral/batch/results/{job_id}")
async def mistral_batch_results(job_id: str):
    """Récupère les résultats d'un job batch terminé."""
    import httpx, json as _json
    from core.database import get_api_keys_effectives
    api_key = (get_api_keys_effectives().get('mistral') or '').strip()
    if not api_key:
        raise HTTPException(400, "Clé Mistral non configurée")
    async with httpx.AsyncClient(timeout=60) as client:
        status_r = await client.get(
            f"https://api.mistral.ai/v1/batch/jobs/{job_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        status_r.raise_for_status()
        job = status_r.json()
        if job.get("status") != "SUCCESS":
            return {"status": job.get("status"), "results": []}
        output_files = job.get("output_files") or []
        if not output_files:
            return {"status": "SUCCESS", "results": []}
        dl = await client.get(
            f"https://api.mistral.ai/v1/files/{output_files[0]}/content",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        dl.raise_for_status()
    results = []
    for line in dl.text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = _json.loads(line)
            text = (obj.get("response", {}).get("body", {}).get("choices") or [{}])[0].get("message", {}).get("content", "")
            results.append({"custom_id": obj.get("custom_id", ""), "text": text, "error": obj.get("error")})
        except Exception:
            pass
    results.sort(key=lambda x: x["custom_id"])
    return {"status": "SUCCESS", "results": results}

@app.delete("/api/mistral/batch/{job_id}")
async def mistral_batch_cancel(job_id: str):
    """Annule un job batch en attente."""
    import httpx
    from core.database import get_api_keys_effectives
    api_key = (get_api_keys_effectives().get('mistral') or '').strip()
    if not api_key:
        raise HTTPException(400, "Clé Mistral non configurée")
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.delete(
            f"https://api.mistral.ai/v1/batch/jobs/{job_id}/cancel",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        r.raise_for_status()
    return {"status": "cancelled"}

@app.get("/api/mistral/audio/voices")
async def mistral_audio_voices():
    """
    Liste les voix préréglées Mistral Audio Speech (GET /v1/audio/voices).
    """
    import httpx as _httpx
    from core.database import get_api_keys_effectives as _gak
    _mkey = (_gak().get("mistral") or "").strip()
    if not _mkey:
        raise HTTPException(400, "Clé API Mistral non configurée.")
    async with _httpx.AsyncClient(timeout=15) as _c:
        _r = await _c.get(
            "https://api.mistral.ai/v1/audio/voices",
            headers={"Authorization": f"Bearer {_mkey}"}
        )
        if _r.status_code != 200:
            raise HTTPException(_r.status_code, f"Mistral Voices : {_r.text[:200]}")
    return _r.json()


class MistralSpeakReq(BaseModel):
    text: str
    voice_id: str = ""
    fmt: str = "mp3"
    thread_id: str = ""

@app.post("/api/mistral/audio/speak")
async def mistral_audio_speak(
    text: str = Form(...),
    voice_id: str = Form(default=""),
    fmt: str = Form(default="mp3"),
    thread_id: str = Form(default=""),
    ref_audio: UploadFile = File(None),
):
    """
    TTS Mistral Audio Speech.
    - Avec voice_id : utilise une voix préréglée Mistral.
    - Avec ref_audio : clonage zero-shot (audio de référence encodé en base64).
    Retourne le fichier audio (mp3 par défaut).
    """
    import base64 as _b64
    from modules.tts import synthesize_mistral_speech
    from core.database import get_api_keys_effectives as _gak2
    _mkey2 = (_gak2().get("mistral") or "").strip()
    if not _mkey2:
        raise HTTPException(400, "Clé API Mistral non configurée.")
    _ref_b64 = ""
    if ref_audio and ref_audio.filename:
        _ref_bytes = await ref_audio.read()
        _ref_b64 = _b64.b64encode(_ref_bytes).decode()
    import asyncio as _aio
    try:
        _audio = await _aio.get_event_loop().run_in_executor(
            None,
            lambda: synthesize_mistral_speech(
                text, voice_id=voice_id, ref_audio_b64=_ref_b64,
                fmt=fmt, api_key=_mkey2
            )
        )
    except Exception as _e:
        raise HTTPException(500, f"Erreur TTS Mistral : {_e}")
    if not _audio:
        raise HTTPException(500, "Pas de données audio.")
    _mime = "audio/mpeg" if fmt in ("mp3", "opus") else f"audio/{fmt}"
    _ext = fmt if fmt in ("mp3", "wav", "flac", "opus", "pcm") else "mp3"
    _fname = f"mistral_speech.{_ext}"
    from fastapi.responses import Response as _Resp
    return _Resp(
        content=_audio,
        media_type=_mime,
        headers={"Content-Disposition": f'attachment; filename="{_fname}"'},
    )


@app.post("/api/mistral/audio_analyze")
async def mistral_audio_analyze(file: UploadFile = File(...), prompt: str = Form(default="")):
    """
    Analyse un fichier audio.
    Essaie Voxtral (Mistral) en premier si la clé API est disponible,
    sinon bascule automatiquement sur Whisper local.
    """
    import base64 as _b64, httpx as _httpx, os as _os, tempfile as _tmp, asyncio as _aio, functools as _ft
    data = await file.read()
    filename = (file.filename or '').lower()
    _AUDIO_EXTS = ('.mp3', '.wav', '.ogg', '.m4a', '.flac', '.webm', '.aac', '.oga', '.opus')
    if not any(filename.endswith(e) for e in _AUDIO_EXTS):
        raise HTTPException(400, "Format audio non supporté. Utilisez mp3, wav, ogg, m4a, flac, webm, aac ou opus.")

    # --- Tentative Voxtral ---
    try:
        from core.database import get_api_keys_effectives as _gak
        _mkey = (_gak().get('mistral') or '').strip()
    except Exception:
        _mkey = ''

    if _mkey:
        try:
            _b64_str = _b64.b64encode(data).decode()
            _mime = file.content_type or 'audio/mpeg'
            _audio_url = f"data:{_mime};base64,{_b64_str}"
            _user_prompt = prompt.strip() if prompt.strip() else "Transcris et analyse ce fichier audio."
            _payload = {
                "model": "voxtral-small-latest",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "audio_url", "audio_url": {"url": _audio_url}},
                        {"type": "text", "text": _user_prompt}
                    ]
                }]
            }
            async with _httpx.AsyncClient(timeout=120) as _client:
                _r = await _client.post(
                    "https://api.mistral.ai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {_mkey}", "Content-Type": "application/json"},
                    json=_payload
                )
            if _r.status_code == 200:
                _res  = _r.json()
                _text = ((_res.get('choices') or [{}])[0].get('message', {}).get('content') or '').strip()
                return {"text": _text, "name": file.filename, "model": "voxtral-small-latest"}
            print(f"[AUDIO] Voxtral échec {_r.status_code} — bascule Whisper")
        except Exception as _ve:
            print(f"[AUDIO] Voxtral exception : {_ve} — bascule Whisper")

    # --- Fallback Whisper local ---
    try:
        _ext = _os.path.splitext(filename)[1] or '.mp3'
        with _tmp.NamedTemporaryFile(suffix=_ext, delete=False) as _tf:
            _tf.write(data)
            _tmp_path = _tf.name
        stt = get_stt()
        _res_w = await _aio.get_event_loop().run_in_executor(
            None, _ft.partial(stt.transcribe_file, _tmp_path))
        _os.unlink(_tmp_path)
        if isinstance(_res_w, dict):
            if _res_w.get("status") == "ok":
                _text_w = (_res_w.get("text") or '').strip()
                return {"text": f"[Transcription Whisper]\n{_text_w}", "name": file.filename, "model": "whisper"}
            return {"text": f"[Erreur Whisper : {_res_w.get('message') or _res_w.get('error') or '?'}]",
                    "name": file.filename, "model": "whisper"}
        return {"text": f"[Transcription Whisper]\n{str(_res_w)[:16000]}", "name": file.filename, "model": "whisper"}
    except Exception as _we:
        raise HTTPException(500, f"Transcription impossible (Voxtral et Whisper indisponibles) : {_we}")


class MistralOcrReq(BaseModel):
    url: str = ""
    thread_id: str = ""

@app.post("/api/mistral/ocr")
async def mistral_ocr(file: UploadFile = File(None), url: str = Form(default=""), thread_id: str = Form(default="")):
    """
    OCR via mistral-ocr-latest.
    Accepte un fichier upload (PDF ou image) OU une URL distante.
    Les fichiers texte sont renvoyés directement (sans appel OCR).
    Retourne le texte extrait en Markdown.
    """
    import base64 as _b64, httpx as _httpx
    from core.database import get_api_keys_effectives as _gak
    _mkey = (_gak().get("mistral") or "").strip()
    if not _mkey:
        # Repli : contexte utilisateur non initialisé (ex. appel hors session active)
        try:
            from core.database import _load_users, set_user_context
            _us = _load_users()
            if _us:
                set_user_context(_us[0]['id'])
                _mkey = (_gak().get("mistral") or "").strip()
        except Exception:
            pass
    if not _mkey:
        raise HTTPException(400, "Clé API Mistral non configurée.")

    if file and file.filename:
        _data = await file.read()
        _fname = (file.filename or "").lower()
        _ext = _fname.rsplit(".", 1)[-1] if "." in _fname else ""
        if _ext == "pdf":
            _mime = "application/pdf"
            _doc_type = "document_url"
            _doc_key = "document_url"
        elif _ext in ("jpg", "jpeg", "png", "webp", "gif", "bmp", "tiff", "tif"):
            _mime = file.content_type or f"image/{_ext}"
            _doc_type = "image_url"
            _doc_key = "image_url"
        else:
            # Fichier texte / code : retour direct sans OCR
            try:
                _txt = _data.decode("utf-8", errors="replace")
            except Exception:
                _txt = _data.decode("latin-1", errors="replace")
            return {"text": _txt, "name": file.filename, "pages": 0, "method": "text"}
        _b64_str = _b64.b64encode(_data).decode()
        _doc_url = f"data:{_mime};base64,{_b64_str}"
    elif url.strip():
        _url = url.strip()
        if _url.lower().endswith(".pdf") or "pdf" in _url.lower():
            _doc_type = "document_url"
            _doc_key = "document_url"
        else:
            _doc_type = "image_url"
            _doc_key = "image_url"
        _doc_url = _url
    else:
        raise HTTPException(400, "Fournissez un fichier ou une URL.")

    _payload = {
        "model": "mistral-ocr-latest",
        "document": {
            "type": _doc_type,
            _doc_key: _doc_url,
        }
    }
    async with _httpx.AsyncClient(timeout=120) as _client:
        _r = await _client.post(
            "https://api.mistral.ai/v1/ocr",
            headers={"Authorization": f"Bearer {_mkey}", "Content-Type": "application/json"},
            json=_payload
        )
        if _r.status_code != 200:
            raise HTTPException(_r.status_code, f"Erreur OCR Mistral : {_r.text[:300]}")
        _res = _r.json()

    _pages = _res.get("pages", []) or []
    _text = "\n\n".join((p.get("markdown") or p.get("text") or "") for p in _pages).strip()
    if not _text:
        _text = (_res.get("text") or _res.get("markdown") or "").strip()
    _name_out = file.filename if (file and file.filename) else url.strip()
    return {"text": _text, "name": _name_out, "pages": len(_pages), "model": "mistral-ocr-latest", "method": "mistral_ocr"}


# Limite du texte inséré dans un message joint (PDF, fichier texte, code).
# Mesurée le 04/12/2026 : c'était 4 000 caractères, sans le dire — un PDF de
# quatre pages en fait environ 8 000, donc la moitié disparaissait.
_MAX_TEXTE_JOINT = 20000


def _texte_joint(text):
    """Tronque le texte d'un fichier joint, JAMAIS en silence.

    La coupe est annoncée dans le message, avec la vraie taille du document,
    pour que le modèle ne réponde pas comme s'il avait tout lu. Un document
    ÉPINGLÉ dans le fil n'est pas concerné : il est gardé jusqu'à 300 000
    caractères (core/database.py, _THREAD_DOC_MAX_CAR).
    """
    text = text or ''
    if len(text) <= _MAX_TEXTE_JOINT:
        return text
    reste = (f"{len(text)} caractères au total, seuls les "
             f"{_MAX_TEXTE_JOINT} premiers sont ici. Épingle le document "
             "dans le fil pour qu'il soit gardé en entier, ou demande la suite.")
    # chr(10) plutôt qu'un antislash-n : la source reste lisible telle quelle.
    return text[:_MAX_TEXTE_JOINT] + chr(10) + chr(10) + "[...] Texte coupé : " + reste


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    data     = await file.read()
    filename = (file.filename or '').lower()
    api_keys = {}
    try:
        api_keys = get_api_keys_effectives()
    except Exception:
        pass

    # PDF
    if filename.endswith('.pdf'):
        from modules.pdf_reader import extract_text
        text = extract_text(data)
        # Octets gardés EN MÉMOIRE VIVE (2 h, jamais sur disque) : de quoi archiver
        # ce PDF comme mode d'emploi si l'utilisateur le demande (ajouter_appareil).
        try:
            from modules.appareils import garder_televersement
            _ref = garder_televersement(file.filename, data)
        except Exception:
            _ref = ''
        _entete = f"[PDF : {file.filename}" + (f" — téléversement {_ref}]" if _ref else "]")
        return {"type": "pdf", "text": f"{_entete}\n{_texte_joint(text)}"}

    # Image
    elif filename.endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')):
        import base64
        from core.engine import call_vision
        from core.hub import _load_provider_routing
        b64 = base64.b64encode(data).decode()
        mt  = file.content_type or 'image/jpeg'
        vision_provider = _load_provider_routing().get('vision', 'gemini')
        _pixtral_model = get_setting('pixtral_model', 'ministral-14b-latest') if vision_provider == 'mistral' else None
        try:
            desc = await call_vision(
                b64, mt,
                "Décris précisément le contenu de cette image en français.",
                vision_provider,
                api_keys,
                vision_model=_pixtral_model
            )
            # b64 conservé pour permettre la retouche via Gemini
            return {"type": "image", "text": f"[Image : {file.filename}]\n{desc}", "b64": b64, "mime_type": mt}
        except Exception as e:
            return {"type": "error", "text": f"[Erreur analyse image : {e}]"}

    elif filename.endswith((
        '.md', '.txt', '.csv', '.py', '.json', '.js', '.ts', '.jsx', '.tsx',
        '.html', '.htm', '.css', '.xml', '.yaml', '.yml', '.toml', '.ini',
        '.sh', '.bat', '.ps1', '.sql', '.log', '.c', '.cpp', '.h', '.java',
        '.rs', '.go', '.rb', '.php', '.swift', '.kt', '.r', '.m'
    )):
        text = data.decode('utf-8', errors='replace')
        return {"type": "text", "text": f"[Fichier : {file.filename}]\n{_texte_joint(text)}"}

    else:
        return {"type": "error", "text": "[Format non supporté — utilise une image (jpg/png/webp), un PDF ou un fichier texte/code (.py, .json, .txt, .md…)]"}


# ══════════════════════════════════════════
# GÉNÉRATION IMAGE
# ══════════════════════════════════════════

class ImageGenRequest(BaseModel):
    prompt:   str
    provider: Optional[str] = 'dall-e'

@app.post("/api/image/generate")
async def image_generate(req: ImageGenRequest):
    if not req.prompt.strip():
        raise HTTPException(400, "Prompt vide.")
    api_keys = {}
    try:
        api_keys = get_api_keys_effectives()
    except Exception:
        pass
    # Lire le provider image configuré (priorité sur le paramètre de la requête)
    from core.hub import _load_provider_routing
    provider = _load_provider_routing().get('image', req.provider or 'dall-e')
    try:
        from core.engine import generate_image
        result = await generate_image(req.prompt, provider, api_keys)
        return result
    except Exception as e:
        raise HTTPException(500, f"Erreur génération image : {e}")


# ══════════════════════════════════════════
# STT
# ══════════════════════════════════════════

# Instance globale du module STT
_stt_instance = None
_stt_ready    = False

def get_stt():
    global _stt_instance
    if _stt_instance is None:
        from modules.stt import STTModule
        _stt_instance = STTModule(hub=None)
        # _stt_ready reste False — mis à True uniquement après chargement Whisper
    return _stt_instance

def _warmup_stt():
    """Préchauffage Whisper en arrière-plan au démarrage.
    _stt_ready n'est True que lorsque le modèle Whisper est effectivement chargé.
    Respecte le réglage stt_enabled : si False, skip le chargement.
    """
    global _stt_ready
    try:
        from core.database import get_setting
        stt_enabled = get_setting('stt_enabled', 'true').lower() == 'true'
        if not stt_enabled:
            print("[NIMM] STT désactivé dans les réglages -- Whisper non chargé.")
            return
        stt = get_stt()
        stt._get_model()       # charge le modèle Whisper maintenant, dans ce thread
        _stt_ready = True
        print("[NIMM] STT pret.")
    except Exception as e:
        print(f"[NIMM] STT warmup echoue : {e}")

@app.get("/api/stt/status")
async def stt_status():
    """Indique si Whisper est chargé et prêt."""
    return {"ready": _stt_ready}

class ImageEditRequest(BaseModel):
    prompt: str
    b64:    str

@app.post("/api/image/edit")
async def image_edit(req: ImageEditRequest):
    """Retouche une image existante via Gemini."""
    api_keys = {}
    try:
        api_keys = get_api_keys_effectives()
    except Exception:
        pass
    try:
        from core.engine import edit_gemini_image
        result = await edit_gemini_image(req.prompt, req.b64, api_keys)
        return {"b64": result.get('b64', ''), "prompt": req.prompt}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stt/transcribe")
async def stt_transcribe(
    file:      UploadFile = File(...),
    thread_id: str        = Form(None),
    turbo:     str        = Form(None),
):
    """
    Reçoit un blob audio (webm/wav) enregistré côté client,
    le passe à Whisper dans un thread séparé pour ne pas bloquer l'event loop.
    Si turbo=true et thread_id fourni, injecte les notes du carnet comme
    initial_prompt pour améliorer la précision de la transcription.
    """
    import asyncio, tempfile, os
    stt = get_stt()

    # Construire le contexte carnet si mode turbo actif
    initial_prompt = None
    if turbo == 'true' and thread_id:
        try:
            from core.database import get_carnet_notes
            notes = get_carnet_notes(thread_id)
            if notes:
                # Les 3 dernières notes — résumé compact du contexte récent
                extrait = ' '.join(n['content'] for n in notes[-3:])
                initial_prompt = extrait[:300]
                print(f"[STT-TURBO] Contexte carnet : {initial_prompt[:80]}...")
        except Exception as e:
            print(f"[STT-TURBO] Erreur récupération carnet : {e}")

    # Sauvegarder le blob dans un fichier temporaire
    suffix = '.webm'
    if file.filename and '.' in file.filename:
        suffix = '.' + (''.join(c for c in file.filename.rsplit('.', 1)[-1] if c.isalnum())[:8] or 'webm')

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(await file.read())
            tmp_path = tmp.name

        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None, stt.transcribe_file, tmp_path, initial_prompt
        )
        return result

    except Exception as e:
        print(f"[STT] Erreur upload/transcription : {e}")
        return {"status": "erreur", "text": "", "error": str(e)}

    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

# ══════════════════════════════════════════
# CONVERSATION LIVE — parler à NIMM, et pouvoir le couper
# ══════════════════════════════════════════

def _live_consigne(se_souvient: bool = True) -> str:
    """Assemble l'instruction système d'une session Live.

    Lit la mémoire et le masque, mais N'ÉCRIT RIEN : une session Live ne
    laisse aucune trace, c'est sa raison d'être.
    """
    from modules import live as _live
    if not se_souvient:
        return _live.consigne_vocale(se_souvient=False)
    try:
        from core.hub import load_settings, load_mask
        _s = load_settings()
        _user = _s.get('user_name', '')
        _masque = ''
        try:
            _m = load_mask(_s.get('mask_id') or '')
            _masque = (_m or {}).get('system_prompt', '') or ''
        except Exception as e:
            # Un masque illisible ne doit pas empêcher de parler : on continue
            # sans caractère particulier plutôt que d'échouer au lancement.
            print(f"[LIVE] Masque indisponible ({e}) — session sans masque.")
        _memoire = _live_memoire_courte()
        return _live.consigne_vocale(user_name=_user, memoire=_memoire,
                                     masque=_masque, se_souvient=True)
    except Exception as e:
        print(f"[LIVE] Contexte indisponible ({e}) — session sans mémoire.")
        return _live.consigne_vocale(se_souvient=False)


def _live_memoire_courte(limite: int = 40) -> str:
    """Un résumé compact de la mémoire longue, en phrases.

    Volontairement court : à l'oral, un contexte de dix mille signes ne rend
    pas le modèle plus pertinent, il le rend plus lent à démarrer — et la
    latence est TOUT ce qui compte ici.
    """
    try:
        lignes = []
        for m in (get_all_memory() or [])[:limite]:
            sujet = (m.get('sujet') or '').strip()
            pred = (m.get('predicat') or '').strip()
            obj = (m.get('objet') or m.get('valeur') or '').strip()
            if sujet and obj:
                lignes.append(f"- {sujet} {pred} {obj}".replace('  ', ' '))
        return "\n".join(lignes[:limite])
    except Exception as e:
        print(f"[LIVE] Mémoire indisponible ({e}).")
        return ''


def _live_diag(message: str) -> None:
    """Consigne un incident Live dans le journal de fonctionnement.

    Le journal est lisible depuis l'interface, donc au braille. C'est la
    leçon de la réponse muette : un incident qui n'est écrit nulle part
    coûte trois séances de devinettes.
    """
    try:
        from core.database import add_diagnostic
        add_diagnostic('live', message[:500])
    except Exception:
        pass


def _live_outils():
    """Les outils de NIMM traduits pour la Live API, ou rien s'ils sont coupés.

    Rend (declarations, noms). Ne lève jamais : sans outils, la conversation
    marche encore — elle est seulement coupée du reste de NIMM. Échouer ici
    ferait perdre les deux.
    """
    if get_setting('live_outils', 'oui') != 'oui':
        return [], []
    try:
        from modules import live as _live
        from core.hub import NIMM_TOOLS
        return _live.outils_pour_live(NIMM_TOOLS)
    except Exception as e:
        print(f"[LIVE] Outils indisponibles ({e}) \u2014 session sans outils.")
        _live_diag(f"Outils non d\u00e9clar\u00e9s : {e}")
        return [], []


@app.get("/api/live/options")
async def live_options():
    """Ce qui est ouvert, et ce qui ne l'est pas — avec la raison."""
    from modules import live as _live
    from core.hub import load_settings
    try:
        _keys = load_settings().get('api_keys', {})
    except Exception:
        _keys = {}
    _o = _live.options(_keys, get_setting('live_moteur', 'gemini'))
    _o['voix_enregistree'] = get_setting('live_voix', _live.VOIX_DEFAUT)
    _o['modele'] = get_setting('live_modele', _live.MODELE_DEFAUT)
    _o['outils'] = get_setting('live_outils', 'oui') == 'oui'
    _decl, _noms = _live_outils()
    _o['outils_noms'] = _noms
    _o['outils_ecartes'] = sorted(_live.OUTILS_ECARTES)
    _o['outils_note'] = (
        "%d outils de NIMM sont \u00e0 sa disposition pendant la conversation "
        "(recherche web, base de connaissances, carnet, agenda\u2026). "
        "Ceux qui \u00e9crivent ou ex\u00e9cutent restent dehors : une session Live "
        "ne conserve rien, et l'accord capacit\u00e9 par capacit\u00e9 de CoaNIMM ne "
        "peut pas se donner au milieu d'une phrase." % len(_noms)
        if _noms else
        "Outils coup\u00e9s : NIMM r\u00e9pondra de m\u00e9moire, sans recherche web ni "
        "base de connaissances.")
    return _o


class LiveReglages(BaseModel):
    moteur: Optional[str] = None
    voix:   Optional[str] = None
    modele: Optional[str] = None
    outils: Optional[bool] = None


@app.post("/api/live/options")
async def live_options_set(req: LiveReglages):
    """Retient le moteur, la voix et le modèle choisis, pour ne pas les
    redemander à chaque conversation."""
    from modules import live as _live
    if req.moteur in ('gemini', 'chaine'):
        set_setting('live_moteur', req.moteur)
    if req.voix:
        set_setting('live_voix', _live.voix_valide(req.voix))
    if (req.modele or '').strip():
        set_setting('live_modele', req.modele.strip())
    if req.outils is not None:
        # Débrayable : les outils enrichissent la conversation mais ajoutent
        # une à deux secondes AU TOUR qui les emploie. Certains échanges se
        # passent très bien d'eux.
        set_setting('live_outils', 'oui' if req.outils else 'non')
    return {"status": "ok"}


@app.websocket("/api/live/ws")
async def live_ws(ws: WebSocket):
    """Passerelle entre l'interface et le service vocal de Google.

    POURQUOI PASSER PAR LE SERVEUR PLUTÔT QUE DE CONNECTER LE NAVIGATEUR
    DIRECTEMENT ? Parce que la clé API serait alors dans la page, donc dans
    l'historique du navigateur, dans les outils de développement, et dans
    toute extension installée. Le détour par NIMM coûte quelques
    millisecondes ; il garde la clé sur la machine.

    LE PREMIER MESSAGE de l'interface porte les réglages :
        {"demarrer": {"voix": "...", "se_souvient": true, "modele": "..."}}
    ENSUITE, l'interface envoie :
        {"audio": "<base64 PCM 16 kHz>"} | {"texte": "..."} | {"fin_audio": true}
    ET REÇOIT des événements plats :
        {"type": "prete"|"audio"|"transcription"|"interrompu"|"tour_fini"|"erreur"}
    """
    import asyncio as _aio_live
    import json as _jl
    from modules import live as _live

    # Le middleware HTTP ne voit pas les WebSocket : même contrôle ici.
    origine = ws.headers.get('origin')
    if (not _sec_host_allowed(ws.headers.get('host', ''))
            or (origine and not _sec_origin_allowed(
                origine, ws.headers.get('host', ''), _sec_relais(ws)))):
        await ws.close(code=1008)
        return

    # Et la même identification : ticket signé du profil ouvert. La session
    # travaille alors avec ses clés et sa mémoire.
    import core.database as _db_live
    uid = _profil_du_ticket(ws, '/api/live/ws')
    if _db_live.get_all_users():
        if not uid:
            await ws.accept()
            await ws.send_json({'type': 'erreur', 'texte':
                                "Session non ouverte : rechargez NIMM puis relancez la conversation."})
            await ws.close(code=1008)
            return
        _db_live.set_preuves({'ticket': uid})
        _db_live._user_ctx.set(uid)

    await ws.accept()
    conn = None
    try:
        # ── Réglages d'ouverture ──
        try:
            premier = await _aio_live.wait_for(ws.receive_text(), timeout=30)
            reglages = (_jl.loads(premier) or {}).get('demarrer') or {}
        except Exception as e:
            await ws.send_json({'type': 'erreur',
                                'texte': f"Réglages de session illisibles : {e}"})
            await ws.close()
            return

        try:
            from core.hub import load_settings
            cle = (load_settings().get('api_keys', {}) or {}).get('gemini', '')
        except Exception as e:
            print(f"[LIVE] Clés indisponibles : {e}")
            cle = ''

        consigne = _live_consigne(bool(reglages.get('se_souvient', True)))
        _decl_outils, _noms_outils = _live_outils()
        setup = _live.construire_setup(
            modele=(reglages.get('modele')
                    or get_setting('live_modele', _live.MODELE_DEFAUT)),
            voix=(reglages.get('voix')
                  or get_setting('live_voix', _live.VOIX_DEFAUT)),
            consigne=consigne,
            langue=reglages.get('langue') or 'fr-FR',
            interruption=bool(reglages.get('interruption', True)),
            outils=_decl_outils,
            # L'interface envoie le réglage de CET appareil ; à défaut, on part
            # sur « prudente » — le cas où NIMM s'entendait lui-même.
            sensibilite=(reglages.get('sensibilite')
                         or get_setting('live_sensibilite',
                                        _live.SENSIBILITE_DEFAUT)),
        )

        conn, err = await _live.ouvrir_gemini(cle, setup)
        if err:
            # Dire la cause, toujours. Une session Live qui se ferme sans un
            # mot est le pire des cas : rien à lire, rien à corriger.
            _live_diag(f"Ouverture refusée : {err}")
            await ws.send_json({'type': 'erreur', 'texte': err})
            await ws.close()
            return

        await ws.send_json({'type': 'connectee',
                            'taux_entree': _live.TAUX_ENTREE,
                            'taux_sortie': _live.TAUX_SORTIE,
                            'outils': _noms_outils})

        # ── Sens 1 : l'interface parle, Google écoute ──
        async def _vers_google():
            while True:
                brut = await ws.receive_text()
                try:
                    msg = _jl.loads(brut) or {}
                except Exception:
                    continue
                if msg.get('audio'):
                    await conn.send(_jl.dumps(_live.message_audio(msg['audio'])))
                elif msg.get('texte'):
                    await conn.send(_jl.dumps(_live.message_texte(msg['texte'])))
                elif msg.get('fin_audio'):
                    await conn.send(_jl.dumps(_live.message_fin_audio()))
                elif msg.get('raccrocher'):
                    return

        # ── Les outils : Gemini demande, NIMM exécute, la phrase continue ──
        _annules = set()

        async def _honorer_outil(nom, ident, args):
            """Exécute un outil et renvoie son résultat, sans bloquer l'audio.

            Lancé dans une tâche à part, à dessein : attendre ici arrêterait la
            lecture des paquets venant de Google — donc la voix — pendant toute
            la durée de l'outil. Mieux vaut un silence pendant qu'il tourne
            qu'une parole hachée.
            """
            if nom not in _noms_outils:
                # Un nom jamais déclaré ne s'exécute pas. La règle protège
                # autant d'une dérive du modèle que d'un outil écarté exprès
                # (ceux qui écrivent ou exécutent).
                resultat = "[Outil indisponible en conversation Live]"
                _live_diag(f"Outil refusé en Live : {nom}")
            else:
                try:
                    from core.hub import _execute_tool
                    resultat = await _execute_tool(nom, args or {}, None)
                except Exception as e:
                    print(f"[LIVE] Outil {nom} en échec : {e}")
                    _live_diag(f"Outil {nom} en échec : {e}")
                    resultat = f"[L'outil {nom} a échoué : {e}]"
            if ident and ident in _annules:
                # Le modèle a été coupé pendant que l'outil tournait : sa
                # réponse ne sert plus à rien, et la renvoyer relancerait une
                # phrase que l'utilisateur venait justement d'interrompre.
                await ws.send_json({'type': 'outil_abandonne', 'nom': nom})
                return
            try:
                await conn.send(_jl.dumps(_live.reponse_outil(nom, ident, resultat)))
                await ws.send_json({'type': 'outil_fini', 'nom': nom,
                                    'taille': len(resultat or '')})
            except Exception as e:
                print(f"[LIVE] Réponse d'outil non remise : {e}")

        # ── Sens 2 : Google parle, l'interface écoute ──
        async def _vers_interface():
            _en_cours = set()
            try:
                async for recu in conn:
                    for evt in _live.interpreter(recu):
                        if evt['type'] == 'outil':
                            await ws.send_json(evt)
                            t = _aio_live.create_task(
                                _honorer_outil(evt['nom'], evt['id'], evt['args']))
                            _en_cours.add(t)
                            t.add_done_callback(_en_cours.discard)
                            continue
                        if evt['type'] == 'outil_annule':
                            _annules.update(evt.get('ids') or [])
                        await ws.send_json(evt)
            finally:
                # Ne pas laisser un outil tourner après la fin de la session :
                # il écrirait dans une connexion déjà fermée.
                for t in list(_en_cours):
                    t.cancel()

        taches = [_aio_live.create_task(_vers_google()),
                  _aio_live.create_task(_vers_interface())]
        try:
            # Le premier des deux sens qui s'arrête met fin à la session :
            # une passerelle à sens unique n'a aucun intérêt, et laisser
            # l'autre tâche tourner fuirait une connexion à chaque appel.
            _fini, _reste = await _aio_live.wait(
                taches, return_when=_aio_live.FIRST_COMPLETED)
            for t in _reste:
                t.cancel()
            for t in _fini:
                _e = t.exception()
                if _e and not isinstance(_e, (WebSocketDisconnect,
                                              _aio_live.CancelledError)):
                    print(f"[LIVE] Fin de session sur erreur : {_e}")
                    _live_diag(f"Session interrompue : {_e}")
        finally:
            for t in taches:
                if not t.done():
                    t.cancel()

    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"[LIVE] Erreur inattendue : {e}")
        _live_diag(f"Erreur inattendue : {e}")
        try:
            await ws.send_json({'type': 'erreur', 'texte': f"Incident : {e}"})
        except Exception:
            pass
    finally:
        # Fermer la session chez Google, toujours. Une session laissée ouverte
        # continue d'être facturée et compte dans les quotas.
        if conn is not None:
            try:
                await conn.close()
            except Exception:
                pass
        try:
            await ws.close()
        except Exception:
            pass


class LiveConserver(BaseModel):
    tours: List[Dict] = []
    titre: Optional[str] = None


@app.post("/api/live/conserver")
async def live_conserver(req: LiveConserver):
    """Transforme une transcription Live en fil normal — sur demande EXPRESSE.

    Rien n'est écrit pendant la conversation : c'est seulement ici, après que
    l'utilisateur a dit oui, que quoi que ce soit touche le disque. Le fil
    créé n'est PAS fantôme, puisque son objet est justement d'être gardé.
    """
    tours = [t for t in (req.tours or [])
             if isinstance(t, dict) and (t.get('texte') or '').strip()]
    if not tours:
        return {"status": "vide",
                "message": "Rien à conserver : la transcription est vide."}

    thread_id = str(uuid.uuid4())
    titre = (req.titre or '').strip() or '🎙️ Conversation Live'
    create_thread(thread_id, titre[:120], 'chat')
    gardes = 0
    for t in tours:
        qui = t.get('qui')
        texte = (t.get('texte') or '').strip()
        if qui == 'outil':
            # Les passages par un outil sont conservés, mais crochetés : en
            # relisant le fil plus tard, on doit distinguer ce que NIMM a DIT
            # de ce qu'il est allé chercher.
            add_message(thread_id, 'assistant', '[%s]' % texte)
        else:
            add_message(thread_id, 'user' if qui == 'moi' else 'assistant', texte)
        gardes += 1
    return {"status": "ok", "thread_id": thread_id, "messages": gardes}




# ══════════════════════════════════════════
# COMPACTAGE CONTEXTE
# ══════════════════════════════════════════

@app.post("/api/threads/{thread_id}/compacter")
async def compacter(thread_id: str):
    # L'OS est généré automatiquement par hub.py
    # Cette route existe pour compatibilité frontend
    return {"status": "ok"}


# ══════════════════════════════════════════
# SUIVI DES COÛTS
# ══════════════════════════════════════════

class WalletUpdate(BaseModel):
    solde_depart: float

class RatesUpdate(BaseModel):
    rate_in:  float
    rate_out: float

@app.get("/api/costs")
async def costs_summary():
    """
    Retourne l'état des wallets providers pour lesquels une clé API est
    configurée (Ollama et Brave Search restent toujours affichés : Ollama
    est local/gratuit, Brave a un palier gratuit sans clé)."""
    from core.hub import load_settings
    settings = load_settings()
    api_keys = settings.get('api_keys', {}) or {}

    def _a_une_cle(provider: str) -> bool:
        if provider in ('ollama', 'brave'):
            return True
        key_name = 'stability_ai' if provider == 'stability-ai' else provider
        return bool(api_keys.get(key_name))

    wallets = [w for w in get_cost_summary() if _a_une_cle(w['provider'])]
    return {"wallets": wallets}

@app.post("/api/costs/reset/{provider}")
async def costs_reset(provider: str):
    """Reset manuel des compteurs d'un provider."""
    reset_wallet(provider)
    return {"status": "ok", "provider": provider}

@app.post("/api/costs/wallet/{provider}")
async def costs_wallet_update(provider: str, req: WalletUpdate):
    """Définit le solde de départ (tirelire) d'un provider."""
    update_wallet_solde(provider, req.solde_depart)
    return {"status": "ok", "provider": provider, "solde_depart": req.solde_depart}

@app.post("/api/costs/rates/{provider}")
async def costs_rates_update(provider: str, req: RatesUpdate):
    """Met à jour les tarifs ($/1M tokens) d'un provider."""
    update_wallet_rates(provider, req.rate_in, req.rate_out)
    return {"status": "ok", "provider": provider, "rate_in": req.rate_in, "rate_out": req.rate_out}

@app.get("/api/costs/credits")
async def costs_credits():
    """
    Interroge en temps réel le solde restant des providers dont l'API
    l'expose (OpenRouter, DeepSeek, Stability AI). Les autres providers
    renvoient {'available': False, 'reason': '...'}.
    """
    from core.engine import get_provider_credit, PROVIDERS_WITH_CREDIT
    from core.hub import load_settings
    settings = load_settings()
    api_keys = settings.get('api_keys', {})

    results = {}
    for provider in PROVIDERS_WITH_CREDIT:
        results[provider] = await get_provider_credit(provider, api_keys)
    return {"credits": results}


# ══════════════════════════════════════════
# MISE À JOUR AUTOMATIQUE
# ══════════════════════════════════════════

@app.get("/update")
async def update_page():
    """Page de mise à jour autonome — pour les installations sans bouton natif."""
    from fastapi.responses import HTMLResponse
    html = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mise à jour NIMM</title>
<style>
  body { font-family: system-ui, sans-serif; background: #1a1a2e; color: #e0e0e0;
         display: flex; align-items: center; justify-content: center;
         min-height: 100vh; margin: 0; }
  .card { background: #16213e; border-radius: 16px; padding: 2.5rem 3rem;
          text-align: center; max-width: 420px; box-shadow: 0 8px 32px #0005; }
  h1 { font-size: 1.4rem; margin-bottom: .4rem; }
  p  { color: #aaa; font-size: .9rem; margin-bottom: 2rem; }
  button { background: #4f8ef7; color: #fff; border: none; border-radius: 10px;
           padding: .85rem 2rem; font-size: 1rem; cursor: pointer;
           transition: background .2s; width: 100%; }
  button:hover:not(:disabled) { background: #3a7aed; }
  button:disabled { background: #555; cursor: default; }
  #status { margin-top: 1.2rem; font-size: .9rem; min-height: 1.4em; }
</style>
</head>
<body>
<div class="card">
  <h1>🔄 Mise à jour NIMM</h1>
  <p>Télécharge la dernière version depuis GitHub<br>et remplace les fichiers automatiquement.</p>
  <button id="btn">Vérifier et installer les mises à jour</button>
  <div id="status"></div>
</div>
<script>
document.getElementById('btn').addEventListener('click', async () => {
  const btn = document.getElementById('btn');
  const st  = document.getElementById('status');
  btn.disabled = true;
  btn.textContent = 'Téléchargement en cours…';
  st.textContent  = '';
  try {
    const r = await fetch('/api/update', { method: 'POST' });
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      st.textContent  = '❌ Erreur : ' + (err.detail || r.status);
      btn.disabled    = false;
      btn.textContent = 'Réessayer';
      return;
    }
    st.textContent = '✅ Mise à jour appliquée ! Rechargement dans 3 secondes…';
    setTimeout(() => location.reload(), 3000);
  } catch (e) {
    st.textContent  = '❌ Impossible de joindre le serveur.';
    btn.disabled    = false;
    btn.textContent = 'Réessayer';
  }
});
</script>
</body>
</html>"""
    return HTMLResponse(content=html)


@app.post("/api/update")
async def do_update():
    """Télécharge la dernière version depuis GitHub et remplace les fichiers.

    CE QUE CETTE ROUTE NE FAIT PAS, ET QU'IL FAUT DIRE
    Elle copie des fichiers. Elle ne redémarre pas le serveur, et elle
    n'installe aucune dépendance. Or :

      - Python a déjà chargé `main.py`, `core/` et `modules/` en mémoire :
        les remplacer sur le disque ne change RIEN au processus en cours.
        Seuls les fichiers statiques (page, script, feuille de style) sont
        relus par le navigateur.
      - L'interface neuve appelle donc des routes que l'ancien serveur ne
        connaît pas encore. C'est exactement la panne « contrat interface /
        serveur » que nos tests traquent — sauf qu'ici elle se produit chez
        l'utilisateur, à l'exécution.
      - Et si la nouvelle version exige une bibliothèque de plus (Pillow pour
        la retouche, websockets pour le mode Live), personne ne l'installe.

    L'interface annonçait « Mise à jour appliquée ! Rechargement dans 3
    secondes… » — ce qui est faux sur les trois quarts du logiciel. Elle dit
    désormais la vérité, et cette route lui donne de quoi la dire : ce qui a
    changé, si les dépendances ont bougé, et qu'il faut relancer NIMM.
    """
    import zipfile, shutil, tempfile, pathlib, filecmp

    GITHUB_REPO = "Supaloll/NIMM"
    SKIP_DIRS = {"data", ".git"}
    # Ces fichiers appartiennent à la machine, pas au dépôt : les écraser
    # ferait perdre des réglages locaux ou des traces de diagnostic.
    SKIP_FICHIERS = {"nimm.log", "nimm.log.1", "nimm.err.log", ".env",
                     "MESSAGE_COMMIT.txt"}
    # Un changement dans l'un de ces dossiers n'est actif qu'après un
    # redémarrage : Python les a déjà chargés en mémoire.
    CODE_SERVEUR = {"main.py", "core", "modules", "requirements.txt"}

    try:
        import httpx
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            r = await client.get(
                f"https://github.com/{GITHUB_REPO}/archive/refs/heads/main.zip",
                headers={"Accept": "application/zip"}
            )
            r.raise_for_status()
    except Exception as e:
        raise HTTPException(503, detail=f"Impossible de contacter GitHub : {e}")

    base = pathlib.Path(__file__).parent
    modifies, redemarrage, deps_avant, deps_apres = [], False, '', ''
    try:
        deps_avant = (base / 'requirements.txt').read_text(encoding='utf-8')
    except Exception:
        deps_avant = ''

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = pathlib.Path(tmp_str)
        zip_path = tmp / "update.zip"
        zip_path.write_bytes(r.content)

        try:
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(tmp / "src")
        except Exception as e:
            # L'archive est décompressée AVANT toute copie : une archive
            # abîmée ne doit pas laisser l'installation à moitié remplacée.
            raise HTTPException(502, detail=f"Archive GitHub illisible : {e}")

        extracted = [d for d in (tmp / "src").iterdir() if d.is_dir()]
        if not extracted:
            raise HTTPException(500, detail="Archive GitHub invalide")
        src = extracted[0]

        for item in src.rglob("*"):
            rel = item.relative_to(src)
            parts = rel.parts
            # data/ appartient à la machine, sauf les prompts livrés avec NIMM.
            prompt_livre = (len(parts) == 3 and parts[:2] == ('data', 'prompts')
                            and item.is_file() and item.suffix == '.txt')
            if not parts or parts[-1] in SKIP_FICHIERS:
                continue
            if parts[0] in SKIP_DIRS and not prompt_livre:
                continue
            dst = base / rel
            if item.is_dir():
                dst.mkdir(parents=True, exist_ok=True)
                continue
            # Ne recopier que ce qui DIFFÈRE : sans cela, « fichiers
            # modifiés » vaudrait toujours la totalité du dépôt, et
            # n'apprendrait rien.
            identique = dst.exists() and filecmp.cmp(str(item), str(dst), shallow=False)
            if identique:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if prompt_livre:
                if dst.exists():
                    shutil.copy2(dst, dst.with_name(dst.name + '.ancien'))
                redemarrage = True
            # Copie puis remplacement : jamais de fichier à moitié écrit.
            provisoire = dst.with_name(dst.name + '.maj')
            shutil.copy2(item, provisoire)
            os.replace(provisoire, dst)
            modifies.append(str(rel).replace('\\', '/'))
            if parts[0] in CODE_SERVEUR:
                redemarrage = True

    try:
        deps_apres = (base / 'requirements.txt').read_text(encoding='utf-8')
    except Exception:
        deps_apres = deps_avant

    # Quelles bibliothèques sont apparues ? Les nommer, parce que personne ne
    # les installera à la place de l'utilisateur.
    def _paquets(texte):
        noms = set()
        for ligne in (texte or '').splitlines():
            ligne = ligne.split('#')[0].strip()
            if not ligne:
                continue
            noms.add(re.split(r'[<>=!\[ ]', ligne)[0].strip().lower())
        return {n for n in noms if n}

    nouvelles = sorted(_paquets(deps_apres) - _paquets(deps_avant))

    if modifies:
        _live_diag("Mise à jour : %d fichier(s), redémarrage %s"
                   % (len(modifies), "requis" if redemarrage else "inutile"))

    return {
        "status": "ok",
        "fichiers": len(modifies),
        # Les vingt premiers suffisent à comprendre ce qui a bougé ; la liste
        # complète serait illisible à la synthèse vocale.
        "apercu": modifies[:20],
        "redemarrage_requis": redemarrage,
        "dependances_nouvelles": nouvelles,
        "message": (
            "Aucun changement : tu es déjà à jour."
            if not modifies else
            ("%d fichier%s mis à jour. " % (len(modifies), "s" if len(modifies) > 1 else ""))
            + ("Il faut RELANCER NIMM pour que ça prenne effet : ferme la "
               "fenêtre et relance LANCER_NIMM. Recharger la page ne suffit "
               "pas — le serveur garde l'ancien code en mémoire."
               if redemarrage else
               "Ces fichiers sont relus par le navigateur : un simple "
               "rechargement de la page suffit.")
            + ("" if not nouvelles else
               " ATTENTION : cette version a besoin de %s. Ouvre une invite de "
               "commandes dans le dossier de NIMM et lance : pip install -r "
               "requirements.txt" % ", ".join(nouvelles))
        ),
    }

# ══════════════════════════════════════════
# OLLAMA — PROXY MODÈLES
# ══════════════════════════════════════════

@app.get("/api/ollama/models")
async def ollama_models():
    """Proxy vers Ollama — évite les blocages CORS côté navigateur."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get("http://localhost:11434/api/tags")
            data = r.json()
            names = [m["name"] for m in (data.get("models") or [])]
            return {"models": names}
    except Exception as e:
        return {"models": [], "error": str(e)}


# ══════════════════════════════════════════
# UTILISATEURS
# ══════════════════════════════════════════

class UserCreate(BaseModel):
    id:    str
    name:  str
    emoji: Optional[str] = '👤'
    admin: Optional[bool] = False

class UserUpdate(BaseModel):
    name:  Optional[str] = None
    emoji: Optional[str] = None
    admin: Optional[bool] = None

@app.get("/api/users")
async def list_users():
    # Ne jamais exposer pin_hash/pin_salt — seulement la présence d'un PIN.
    out = []
    for u in get_all_users():
        out.append({
            'id': u.get('id'), 'name': u.get('name'),
            'emoji': u.get('emoji', '👤'), 'admin': u.get('admin', False),
            'has_pin': bool(u.get('pin_hash')),
            'ts_login': u.get('ts_login', ''),
        })
    return out

def _verifier_pin(user_id: str, pin: str, code: int, message: str) -> None:
    import core.database as _db
    attente = _db.attente_pin(user_id)
    if attente:
        raise HTTPException(429, f"Trop d'essais. Réessayez dans {attente // 60 + 1} minute(s).")
    juste = _db.verify_user_pin(user_id, pin)
    _db.noter_essai_pin(user_id, juste)
    if not juste:
        raise HTTPException(code, message)


class CodeReserve(BaseModel):
    reserve: bool


@app.get("/api/settings/code-reserve")
async def lire_code_reserve():
    import core.database as _db
    return {"reserve": _db.code_reserve_au_proprietaire()}


@app.post("/api/settings/code-reserve")
async def ecrire_code_reserve(req: CodeReserve):
    import core.database as _db
    if not _db.est_proprietaire(_db.get_current_user()):
        raise HTTPException(403, "Réservé au propriétaire de NIMM.")
    _db.regler_code_reserve(req.reserve)
    return {"reserve": req.reserve}


class PinSet(BaseModel):
    pin: str = ''
    current_pin: Optional[str] = None

@app.post("/api/users/{user_id}/set-pin")
async def set_pin(user_id: str, req: PinSet):
    import core.database as _db
    # Si un PIN existe déjà, exiger l'actuel pour le changer ou le retirer.
    # Seule exception : le propriétaire réinitialise le PIN oublié d'un autre.
    moi = _db.get_current_user()
    reinitialise = bool(moi and moi != user_id and _db.proprietaire_defini()
                        and _db.est_proprietaire(moi) and _db.user_has_pin(moi))
    if not reinitialise and _db.user_has_pin(user_id):
        _verifier_pin(user_id, req.current_pin or '', 403, "PIN actuel incorrect.")
    # Un PIN vide retire la protection ; un PIN court déjà en place reste valable.
    if req.pin and len(req.pin) < _db.PIN_LONGUEUR_MIN:
        raise HTTPException(400, f"Le code PIN doit compter au moins {_db.PIN_LONGUEUR_MIN} chiffres.")
    _db.set_user_pin(user_id, req.pin or '')
    out = {"status": "ok", "has_pin": _db.user_has_pin(user_id)}
    if moi == user_id and out["has_pin"]:
        out["token"] = _db.unlock_token(user_id)
    return out

class PinUnlock(BaseModel):
    pin: str
    memoriser: bool = False      # mémoriser cet appareil (plus de PIN au lancement)
    appareil: str = ''           # libellé lisible : « PC bureau », « Téléphone »…

@app.post("/api/users/{user_id}/unlock")
async def unlock_session(user_id: str, req: PinUnlock, request: Request):
    import core.database as _db
    if _db.user_has_pin(user_id):
        _verifier_pin(user_id, req.pin or '', 401, "PIN incorrect.")
    out = {"status": "ok", "token": _db.unlock_token(user_id)}
    # Appareil de confiance : le jeton ne repart qu'ici, jamais relu ensuite.
    if req.memoriser:
        # Un appareil = un profil : si ce navigateur était déjà mémorisé pour un
        # autre profil, l'ancien jeton est révoqué (sinon il resterait une porte
        # ouverte, jamais utilisée et jamais fermée).
        ancien = _db.verifier_jeton_appareil(
            request.headers.get('x-device-token', ''), maj_last_seen=False)
        if ancien:
            _db.revoquer_appareil(ancien['id'])
        fiche, jeton = _db.creer_appareil(user_id, req.appareil)
        out.update({"device_token": jeton, "device": fiche})
    return out


# ══════════════════════════════════════════
# APPAREILS DE CONFIANCE — routes
# ══════════════════════════════════════════

@app.get("/api/session/appareil")
async def session_appareil(request: Request):
    """Quel profil cet appareil représente-t-il, d'après son jeton ?

    Appelée au démarrage, avant toute demande de PIN. 404 si le jeton est
    inconnu, révoqué, ou si le PIN du profil a changé depuis.
    """
    import core.database as _db
    jeton = request.headers.get('x-device-token', '')
    fiche = _db.verifier_jeton_appareil(jeton)
    if not fiche:
        raise HTTPException(404, "Appareil non reconnu.")
    return {"appareil": fiche, "user": fiche.get('user', '')}


@app.get("/api/session/appareils")
async def liste_appareils(request: Request):
    """Appareils de confiance du profil courant (tous pour l'administrateur)."""
    import core.database as _db
    if _db.is_current_user_admin():
        return _db.lister_appareils()
    return _db.lister_appareils(_db.get_current_user())


@app.delete("/api/session/appareils/{device_id}")
async def oublier_appareil(device_id: str):
    """Oublie un appareil : il redemandera le PIN au prochain lancement."""
    import core.database as _db
    if not _db.is_current_user_admin():
        raise HTTPException(403, "Seul le propriétaire peut oublier un appareil.")
    return {"status": "ok", "oublie": _db.revoquer_appareil(device_id)}


@app.delete("/api/session/appareils")
async def oublier_tous_appareils():
    """Oublie tous les appareils du profil courant (ou tous, pour l'administrateur)."""
    import core.database as _db
    cible = None if _db.is_current_user_admin() else _db.get_current_user()
    return {"status": "ok", "oublies": _db.revoquer_appareils(cible)}

class TsLogin(BaseModel):
    ts_login: str = ''

@app.post("/api/users/{user_id}/ts-login")
async def set_ts_login(user_id: str, req: TsLogin):
    import core.database as _db
    _db.set_user_ts_login(user_id, req.ts_login or '')
    return {"status": "ok"}

@app.post("/api/users")
async def add_user(req: UserCreate):
    try:
        user = create_user(req.id, req.name, req.emoji or '👤', req.admin or False)
        return user
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.delete("/api/users/{user_id}")
async def remove_user(user_id: str):
    try:
        delete_user(user_id)
        return {"status": "ok"}
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.patch("/api/users/{user_id}")
async def edit_user(user_id: str, req: UserUpdate):
    try:
        user = update_user(user_id, req.name, req.emoji, req.admin)
        return user
    except ValueError as e:
        raise HTTPException(404, str(e))

@app.get("/api/settings/server-mode")
async def get_server_mode():
    return {"enabled": get_setting('server_mode', 'false').lower() == 'true'}

@app.post("/api/settings/server-mode")
async def set_server_mode(req: SettingValue):
    if req.value not in ('true', 'false'):
        raise HTTPException(400, "Valeur invalide (true/false)")
    set_setting('server_mode', req.value)
    return {"status": "ok"}


# ══════════════════════════════════════════
# ══════════════════════════════════════════
# SERVICES EXTERNES — registre + clés API
# ══════════════════════════════════════════

_EXT_SERVICES = [
    # Services français (données publiques)
    {"id": "sirene",       "label": "INSEE Sirene 3.11",        "category": "France",    "needs_key": True,  "key_label": "Clé d'intégration INSEE", "url": "https://portail-api.insee.fr/",          "desc": "Annuaire entreprises SIRET/SIREN/nom"},
    {"id": "legifrance",   "label": "Légifrance (DILA)",        "category": "France",    "needs_key": True,  "key_label": "Clé PISTE (client_key)",  "url": "https://piste.gouv.fr/",                "desc": "Textes de loi, codes, jurisprudence"},
    {"id": "meteo_france", "label": "Météo-France Publique",    "category": "France",    "needs_key": True,  "key_label": "Clé API Météo-France",    "url": "https://portail-api.meteofrance.fr/",   "desc": "Observations et prévisions officielles"},
    {"id": "annuaire",     "label": "Annuaire du service public", "category": "France", "needs_key": False, "key_label": "",                   "url": "https://api-lannuaire.service-public.gouv.fr/", "desc": "Mairies, préfectures, organismes : adresses et horaires"},
    {"id": "datagouv",     "label": "data.gouv.fr",             "category": "France",    "needs_key": False, "key_label": "",                        "url": "https://www.data.gouv.fr/api/1/",       "desc": "Open data officiel français"},
    # Données scientifiques / académiques
    {"id": "pubmed",       "label": "PubMed / NCBI",            "category": "Science",   "needs_key": False, "key_label": "Clé NCBI (optionnelle)",  "url": "https://eutils.ncbi.nlm.nih.gov/",      "desc": "Articles médicaux et scientifiques"},
    {"id": "europeana",    "label": "Europeana",                "category": "Culture",   "needs_key": True,  "key_label": "API Key",                 "url": "https://api.europeana.eu/",             "desc": "Patrimoine culturel européen numérisé"},
    {"id": "bnf",          "label": "BnF / Gallica",            "category": "Culture",   "needs_key": False, "key_label": "",                        "url": "https://gallica.bnf.fr/api/",           "desc": "Fonds numérisés Bibliothèque nationale"},
    {"id": "openlib",      "label": "Open Library (IA)",        "category": "Culture",   "needs_key": False, "key_label": "",                        "url": "https://openlibrary.org/",              "desc": "Base mondiale de livres — Internet Archive"},
    # Outils web / géo / actualités
    {"id": "opencage",     "label": "OpenCage Geocoding",       "category": "Géo",       "needs_key": True,  "key_label": "API Key",                 "url": "https://opencagedata.com/",             "desc": "Géocodage : adresses ↔ coordonnées GPS"},
    {"id": "newsapi",      "label": "NewsAPI",                  "category": "Actualités","needs_key": True,  "key_label": "API Key",                 "url": "https://newsapi.org/",                  "desc": "Actualités mondiales (100 req/jour gratuit)"},
    {"id": "deepl",        "label": "DeepL",                    "category": "Langue",    "needs_key": True,  "key_label": "Auth Key",                "url": "https://www.deepl.com/pro-api",         "desc": "Traduction. Avec une clé gratuite, DeepL peut réutiliser les textes : rien de confidentiel"},
    {"id": "elevenlabs",   "label": "ElevenLabs",               "category": "Voix",      "needs_key": True,  "key_label": "Clé API",                 "url": "https://elevenlabs.io/app/settings/api-keys", "desc": "Voix pour les lectures et exports audio ; le texte lu est transmis à ElevenLabs"},
    {"id": "wolfram",      "label": "Wolfram Alpha",            "category": "Science",   "needs_key": True,  "key_label": "App ID",                  "url": "https://products.wolframalpha.com/api/","desc": "Calculs, science, données factuelles"},
]

class ExtKeyReq(BaseModel):
    service_id: str
    key: str = ""
    label: str = ""

@app.get("/api/settings/ext-keys")
async def ext_keys_list():
    """Liste les services référencés et indique lesquels ont une clé configurée."""
    configured = {r["service_id"] for r in list_external_keys()}
    return {"services": [
        {**svc, "configured": svc["id"] in configured}
        for svc in _EXT_SERVICES
    ]}

@app.post("/api/settings/ext-keys")
async def ext_keys_set(req: ExtKeyReq):
    """Enregistre (ou supprime si key vide) une clé API externe."""
    svc_ids = {s["id"] for s in _EXT_SERVICES}
    if req.service_id not in svc_ids:
        raise HTTPException(400, f"Service inconnu : {req.service_id}")
    set_external_key(req.service_id, req.key.strip(), req.label)
    return {"status": "ok", "service_id": req.service_id, "configured": bool(req.key.strip())}

@app.delete("/api/settings/ext-keys/{service_id}")
async def ext_keys_delete(service_id: str):
    """Supprime une clé API externe."""
    delete_external_key(service_id)
    return {"status": "ok"}


# ── Outils CoaNIMM : Sirene / data.gouv / météo ──

class CoanimmSireneReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/sirene")
async def coanimm_sirene(req: CoanimmSireneReq):
    """Recherche une entreprise dans l'annuaire INSEE Sirene (SIRET/SIREN/dénomination)."""
    import core.database as _db
    if "sirene" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil Sirene désactivé]"}
    from modules.services_externes import chercher_sirene
    return {"result": await chercher_sirene(req.query, get_external_key("sirene"))}


class CoanimmAnnuaireReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/annuaire")
async def coanimm_annuaire(req: CoanimmAnnuaireReq):
    """Cherche un organisme dans l'annuaire du service public."""
    import core.database as _db
    if "annuaire" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil annuaire désactivé]"}
    from modules.services_externes import chercher_annuaire
    return {"result": await chercher_annuaire(req.query)}


class CoanimmEuropeanaReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/europeana")
async def coanimm_europeana(req: CoanimmEuropeanaReq):
    """Cherche dans le patrimoine numérisé d'Europeana."""
    import core.database as _db
    if "europeana" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil Europeana désactivé]"}
    from modules.services_externes import chercher_europeana
    return {"result": await chercher_europeana(req.query, get_external_key("europeana"))}


class CoanimmDeeplReq(BaseModel):
    text: str = ""
    target_lang: str = ""
    source_lang: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/deepl")
async def coanimm_deepl(req: CoanimmDeeplReq):
    """Traduit un texte avec DeepL."""
    import core.database as _db
    if "deepl" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil DeepL désactivé]"}
    from modules.services_externes import traduire_deepl
    return {"result": await traduire_deepl(req.text, req.target_lang,
                                           get_external_key("deepl"), req.source_lang)}


class CoanimmDatagouvReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/datagouv")
async def coanimm_datagouv(req: CoanimmDatagouvReq):
    """Recherche des jeux de données sur data.gouv.fr."""
    import core.database as _db
    if "datagouv" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil data.gouv désactivé]"}
    query = (req.query or "").strip()
    if not query:
        return {"result": "[Requête vide]"}
    try:
        async with _httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as client:
            r = await client.get("https://www.data.gouv.fr/api/1/datasets/",
                                 params={"q": query, "page_size": "5", "sort": "reuse_count"})
            if r.status_code != 200:
                return {"result": f"Erreur data.gouv : {r.status_code}"}
            data = r.json()
        datasets = (data.get("data") or [])
        if not datasets:
            return {"result": f"Aucun jeu de données trouvé pour \u00ab\u00a0{query}\u00a0\u00bb."}
        lines_out = [f"Jeux de données data.gouv.fr pour \u00ab\u00a0{query}\u00a0\u00bb :"]
        for ds in datasets[:5]:
            title = ds.get("title", "?")
            org   = (ds.get("organization") or {}).get("name", ds.get("owner") or "")
            descr = (ds.get("description") or "")[:120].replace("\n", " ")
            url   = f"https://www.data.gouv.fr/fr/datasets/{ds.get('id', '')}"
            reuses = ds.get("metrics", {}).get("reuses", 0)
            lines_out.append(f"\u2022 **{title}**" + (f" ({org})" if org else "") + f"\n  {descr}...\n  {url} ({reuses} réutilisations)")
        return {"result": "\n\n".join(lines_out)}
    except Exception as e:
        return {"result": f"[Erreur data.gouv : {e}]"}


# ── Géolocalisation mobile : reverse geocoding côté serveur ─────────────────
# Le téléphone (PWA) envoie ses coordonnées GPS brutes ; NIMM les convertit en
# ville via Nominatim (OSM). Avant, le navigateur appelait Nominatim en direct,
# mais le service n'envoie plus d'en-tête CORS : le navigateur jetait la
# réponse et NIMM ne recevait jamais de localisation. Côté serveur, l'appel
# part avec un User-Agent identifiable (NIMM/1.0), ce que la politique d'usage
# de Nominatim exige.
_GEO_REVERSE_CACHE = {}


@app.get("/api/geoloc/reverse")
async def geoloc_reverse(lat: float = 0.0, lon: float = 0.0):
    """Reverse geocoding : coordonnées GPS → ville. Renvoie {"location": str|null}.

    Cache court (120 s) en mémoire : le téléphone peut envoyer plusieurs
    messages rapprochés, inutile de marteler Nominatim.
    """
    import time as _tgeo
    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        return {"location": None}
    key = (round(lat, 4), round(lon, 4))
    now = _tgeo.time()
    hit = _GEO_REVERSE_CACHE.get(key)
    if hit and now - hit[0] < 120:
        return {"location": hit[1]}
    try:
        async with _httpx.AsyncClient(timeout=10.0,
                                      headers={"User-Agent": "NIMM/1.0"}) as _client:
            _r = await _client.get("https://nominatim.openstreetmap.org/reverse",
                                   params={"lat": lat, "lon": lon, "format": "json",
                                           "accept-language": "fr"})
            _data = _r.json()
        _a = _data.get("address") or {}
        commune = _a.get("village") or _a.get("town") or _a.get("city") or _a.get("municipality") or ''
        dept    = _a.get("county") or _a.get("state_district") or ''
        region  = _a.get("state") or ''
        loc = ", ".join(x for x in (commune, dept, region) if x) or None
        _GEO_REVERSE_CACHE[key] = (now, loc)
        return {"location": loc}
    except Exception:
        return {"location": None}


class CoanimmMeteoReq(BaseModel):
    location: str = ""
    days: int = 3
    thread_id: Optional[str] = None

@app.post("/api/coanimm/meteo")
async def coanimm_meteo(req: CoanimmMeteoReq):
    """Météo pour une ville ou des coordonnées, via Open-Meteo (sans clé API)."""
    import core.database as _db
    if "meteo" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil météo désactivé]"}
    location = (req.location or "").strip()
    if not location:
        return {"result": "[Lieu non précisé]"}
    _WMO = {0:"dégagé",1:"principalement dégagé",2:"partiellement nuageux",3:"couvert",
            45:"brouillard",48:"brouillard givrant",51:"bruine légère",53:"bruine modérée",
            55:"bruine dense",61:"pluie légère",63:"pluie modérée",65:"pluie forte",
            71:"neige légère",73:"neige modérée",75:"neige forte",
            80:"averses légères",81:"averses modérées",82:"averses violentes",
            95:"orage",96:"orage + grêle",99:"orage + forte grêle"}
    try:
        async with _httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as client:
            # Géocodage via Nominatim (OSM)
            geo = await client.get("https://nominatim.openstreetmap.org/search",
                                   params={"q": location, "format": "json", "limit": "1"})
            places = geo.json()
            if not places:
                return {"result": f"Lieu introuvable : {location}"}
            lat  = float(places[0]["lat"])
            lon  = float(places[0]["lon"])
            name = places[0].get("display_name", location).split(",")[0]
            days = max(1, min(int(req.days or 3), 7))
            # Open-Meteo forecast
            wx = await client.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": lat, "longitude": lon,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
                "timezone": "auto", "forecast_days": days})
            wd = wx.json().get("daily", {})
        dates  = wd.get("time", [])
        t_max  = wd.get("temperature_2m_max", [])
        t_min  = wd.get("temperature_2m_min", [])
        precip = wd.get("precipitation_sum", [])
        codes  = wd.get("weathercode", [])
        lines_out = [f"Météo à **{name}** pour {days} jour(s) :"]
        for i, d in enumerate(dates):
            wmo = _WMO.get(int(codes[i]) if i < len(codes) else 0, "?")
            prec = f"{precip[i]:.1f} mm" if i < len(precip) else "?"
            tmax = f"{t_max[i]:.0f}°C" if i < len(t_max) else "?"
            tmin = f"{t_min[i]:.0f}°C" if i < len(t_min) else "?"
            lines_out.append(f"  {d} : {tmax}/{tmin} — {wmo} — {prec} pluie")
        lines_out.append(f"Source : Open-Meteo (lat={lat:.2f}, lon={lon:.2f})")
        return {"result": "\n".join(lines_out)}
    except Exception as e:
        return {"result": f"[Erreur météo : {e}]"}


# ═══════════════════
# QR CODES + WIKIMEDIA
# ═══════════════════

class CoanimmQrCodeReq(BaseModel):
    content: str = ""
    qr_type: str = "text"        # text | url | vcard | wifi | email | sms | geo
    name: str = ""               # vCard : nom complet
    vcard_phone: str = ""
    vcard_email: str = ""
    vcard_org: str = ""
    vcard_url: str = ""
    vcard_note: str = ""
    wifi_ssid: str = ""
    wifi_password: str = ""
    wifi_security: str = "WPA"   # WPA | WEP | nopass
    thread_id: Optional[str] = None

@app.post("/api/coanimm/qr_code")
async def coanimm_qr_code(req: CoanimmQrCodeReq):
    """Génère un QR code et l’enregistre dans le workspace CoaNIMM."""
    import core.database as _db, os as _os, time as _time
    if "qr_code" in _db.list_coanimm_disabled_tools():
        return {"status": "error", "message": "Outil QR code désactivé dans les réglages CoaNIMM."}
    try:
        import qrcode
        from modules.coanimm import _workspace_dir
        qr_type = (req.qr_type or "text").lower().strip()
        if qr_type == "vcard":
            parts_v = ["BEGIN:VCARD", "VERSION:3.0"]
            if req.name:        parts_v.append(f"FN:{req.name}")
            if req.vcard_phone: parts_v.append(f"TEL:{req.vcard_phone}")
            if req.vcard_email: parts_v.append(f"EMAIL:{req.vcard_email}")
            if req.vcard_org:   parts_v.append(f"ORG:{req.vcard_org}")
            if req.vcard_url:   parts_v.append(f"URL:{req.vcard_url}")
            if req.vcard_note:  parts_v.append(f"NOTE:{req.vcard_note}")
            parts_v.append("END:VCARD")
            data = "\n".join(parts_v)
        elif qr_type == "wifi":
            ssid = req.wifi_ssid or req.content
            pwd  = req.wifi_password
            sec  = req.wifi_security or "WPA"
            data = f"WIFI:T:{sec};S:{ssid};P:{pwd};;"
        elif qr_type == "email":
            data = f"mailto:{req.content}"
        elif qr_type == "sms":
            data = f"sms:{req.content}"
        elif qr_type == "geo":
            data = f"geo:{req.content}"
        else:
            data = req.content
        if not data.strip():
            return {"status": "error", "message": "Contenu vide pour le QR code."}
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        workdir = _workspace_dir(req.thread_id)
        _os.makedirs(workdir, exist_ok=True)
        filename = f"qr_{qr_type}_{int(_time.time())}.png"
        filepath = _os.path.join(workdir, filename)
        img.save(filepath)
    except Exception as e:
        return {"status": "error", "message": f"Erreur QR code : {e}"}
    print(f"[COANIMM] QR code ({qr_type}) -> {filepath}")
    return {"status": "ok", "filepath": filepath, "filename": filename, "qr_type": qr_type}


class CoanimmWikipediaReq(BaseModel):
    query: str = ""
    lang: str = "fr"
    sentences: int = 5
    thread_id: Optional[str] = None

@app.post("/api/coanimm/wikipedia")
async def coanimm_wikipedia(req: CoanimmWikipediaReq):
    """Recherche un article Wikipedia et retourne un résumé accessible."""
    import core.database as _db, urllib.parse as _up, re as _re
    if "wikipedia" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil Wikipedia désactivé]"}
    query = (req.query or "").strip()
    if not query:
        return {"result": "[Requ\u00eate vide]"}
    lang = (req.lang or "fr").strip().lower()[:5]
    try:
        async with _httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as client:
            r = await client.get(
                f"https://{lang}.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": query,
                        "srlimit": "1", "format": "json"})
            results = (r.json().get("query") or {}).get("search") or []
            if not results:
                return {"result": f"Aucun article Wikipedia trouv\u00e9 pour \u00ab\u00a0{query}\u00a0\u00bb."}
            title = results[0]["title"]
            r2 = await client.get(
                f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{_up.quote(title.replace(' ', '_'))}",
                headers={"User-Agent": "NIMM/1.0"})
            if r2.status_code != 200:
                return {"result": f"Article Wikipedia \u00ab\u00a0{title}\u00a0\u00bb introuvable."}
            s = r2.json()
        extract     = s.get("extract") or ""
        description = s.get("description") or ""
        url = (s.get("content_urls") or {}).get("desktop", {}).get("page", "")
        sents = _re.split(r'(?<=[.!?])\s+', extract.strip())
        n = max(1, min(int(req.sentences or 5), 20))
        text = " ".join(sents[:n])
        result = f"**{title}**"
        if description: result += f" ({description})"
        result += f"\n\n{text}"
        if url: result += f"\n\nSource\u00a0: {url}"
        return {"result": result, "title": title, "url": url}
    except Exception as e:
        return {"result": f"[Erreur Wikipedia\u00a0: {e}]"}


class CoanimmWikidataReq(BaseModel):
    query: str = ""
    thread_id: Optional[str] = None

@app.post("/api/coanimm/wikidata")
async def coanimm_wikidata(req: CoanimmWikidataReq):
    """Recherche une entité Wikidata et retourne ses propriétés principales."""
    import core.database as _db
    if "wikidata" in _db.list_coanimm_disabled_tools():
        return {"result": "[Outil Wikidata désactivé]"}
    query = (req.query or "").strip()
    if not query:
        return {"result": "[Requ\u00eate vide]"}
    WD = "https://www.wikidata.org/w/api.php"
    try:
        async with _httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as client:
            r = await client.get(WD, params={
                "action": "wbsearchentities", "search": query,
                "language": "fr", "limit": "3", "format": "json"})
            results = r.json().get("search") or []
            if not results:
                return {"result": f"Aucune entit\u00e9 Wikidata trouv\u00e9e pour \u00ab\u00a0{query}\u00a0\u00bb."}
            lines_out = [f"R\u00e9sultats Wikidata pour \u00ab\u00a0{query}\u00a0\u00bb\u00a0:"]
            for it in results[:3]:
                qid_   = it.get("id", "")
                label_ = it.get("label", qid_)
                desc_  = it.get("description", "")
                lines_out.append(
                    f"\u2022 {label_} ({qid_})" + (f"\u00a0\u2014 {desc_}" if desc_ else "")
                    + f"\n  https://www.wikidata.org/wiki/{qid_}")
            first_qid = results[0].get("id")
            if first_qid:
                r2 = await client.get(WD, params={
                    "action": "wbgetentities", "ids": first_qid,
                    "languages": "fr|en", "props": "claims", "format": "json"})
                claims = ((r2.json().get("entities") or {}).get(first_qid) or {}).get("claims") or {}
                key_props = {
                    "P31": "Type", "P17": "Pays", "P571": "Fondé le",
                    "P569": "Naissance", "P570": "Décès",
                    "P19": "Lieu de naissance", "P106": "Profession",
                }
                prop_lines = []
                for pid, plabel in key_props.items():
                    if pid not in claims: continue
                    sv = (claims[pid][0].get("mainsnak") or {}).get("datavalue") or {}
                    vtype = sv.get("type"); val = sv.get("value")
                    if vtype == "string":
                        prop_lines.append(f"  {plabel}\u00a0: {val}")
                    elif vtype == "wikibase-entityid":
                        eid = (val or {}).get("id", "?")
                        prop_lines.append(f"  {plabel}\u00a0: {eid}")
                    elif vtype == "time" and isinstance(val, dict):
                        t = val.get("time", "")[:11].lstrip("+")
                        prop_lines.append(f"  {plabel}\u00a0: {t}")
                if prop_lines:
                    lbl0 = results[0].get("label", first_qid)
                    lines_out.append(f"\nPropri\u00e9t\u00e9s de {lbl0}\u00a0:")
                    lines_out.extend(prop_lines)
        return {"result": "\n".join(lines_out)}
    except Exception as e:
        return {"result": f"[Erreur Wikidata\u00a0: {e}]"}


# GALERIE IMAGES
# ══════════════════════════════════════════

_IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'images')
os.makedirs(_IMAGES_DIR, exist_ok=True)

class ImageSaveRequest(BaseModel):
    b64:       str = ''
    url:       str = ''
    prompt:    str = ''
    thread_id: str = ''
    link_to_last_message: bool = True

class ImageRenameRequest(BaseModel):
    filename: str

@app.post("/api/images/save")
async def images_save(req: ImageSaveRequest):
    """Sauvegarde une image (b64 ou url) sur disque + DB. Retourne id + filename."""
    ts = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:20]
    filename = f"nimm_{ts}.png"
    filepath = os.path.join(_IMAGES_DIR, filename)
    try:
        if req.b64:
            b64_data = req.b64
            if ',' in b64_data:
                b64_data = b64_data.split(',', 1)[1]
            img_bytes = _base64.b64decode(b64_data)
            with open(filepath, 'wb') as f:
                f.write(img_bytes)
        elif req.url:
            # Adresse fournie par l'extérieur : jamais vers le réseau interne.
            from modules.net_guard import telecharger_image
            contenu = await asyncio.to_thread(telecharger_image, req.url)
            with open(filepath, 'wb') as f:
                f.write(contenu)
        else:
            raise HTTPException(400, "b64 ou url requis")
        img_id = save_image(filename, req.prompt, req.thread_id)
        # Complète le message assistant déjà écrit en base (chemin %%IMAGE:%%
        # côté hub.py) avec la référence du fichier — persistance images.
        # Désactivable via link_to_last_message=False : le chemin bouton dédié
        # écrit son propre message APRÈS cet appel et gère déjà son lien lui-même
        # (sinon ce correctif viserait le message assistant précédent du fil).
        if req.thread_id and req.link_to_last_message:
            try:
                update_last_assistant_image(req.thread_id, filename)
            except Exception as _e_link:
                print(f"[MAIN] Lien image→message échoué (non bloquant) : {_e_link}")
        return {"id": img_id, "filename": filename}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/images")
async def images_list():
    """Toutes les images de la galerie, AVEC leur description quand elle existe.

    La description est jointe ici plutôt que demandée image par image : une
    galerie de cent vignettes ferait cent allers-retours, et une galerie sans
    texte alternatif n'est qu'une grille de cases vides au lecteur d'écran.
    Les images d'avant les fiches n'en ont pas — c'est dit, pas maquillé.
    """
    images = get_images()
    for img in images:
        fiche = _fiche_lire(_IMAGES_DIR, img.get('filename', ''))
        img['alt'] = (fiche.get('alt') or '').strip()
        img['ratio'] = fiche.get('ratio', '')
        img['taille'] = fiche.get('taille', '')
    return images


@app.get("/api/images/file/{filename}")
async def images_file(filename: str):
    """Sert un fichier image depuis le dossier data/images/."""
    filepath = os.path.join(_IMAGES_DIR, _media_nom_sur(filename))
    if not os.path.isfile(filepath):
        raise HTTPException(404, "Image introuvable")
    return FileResponse(filepath)


# ── Coach sportif : photos des exercices ──
# Les images ne sont PAS dans le dépôt (elles sont lourdes et viennent de
# free-exercise-db) : outils/telecharger_images_coach.py les range dans
# data/coach_img/. Cette route les sert sans exposer le reste du disque.
_COACH_IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              'data', 'coach_img')


@app.get("/api/coach/image/{source}/{nom}")
async def coach_image(source: str, nom: str):
    """Sert une photo d'exercice du coach (position 0 ou 1).

    `source` est l'identifiant de l'exercice dans free-exercise-db. Les deux
    segments sont VALIDÉS ici : sans ce contrôle, un appelant pourrait envoyer
    « ..\\..\\ » et lire n'importe quel fichier du disque. Le chemin n'est donc
    jamais construit à partir d'une chaîne libre.
    """
    import re as _re
    if not _re.fullmatch(r'[A-Za-z0-9_.\-]+', source or ''):
        raise HTTPException(400, "Nom d'exercice invalide")
    if nom not in ('0.jpg', '1.jpg'):
        raise HTTPException(400, "Position invalide (0.jpg ou 1.jpg)")
    filepath = os.path.join(_COACH_IMG_DIR, source, nom)
    if not os.path.isfile(filepath):
        raise HTTPException(404, "Image introuvable : lance le telechargement des images du coach")
    return FileResponse(filepath)


class CoachPlanRequest(BaseModel):
    duree_min: int = 20
    types:  list = None      # ['renforcement', 'cardio', 'souplesse']
    zones:  list = None      # ['bas_du_corps', ...]
    mots:   list = None      # ['genou', 'ventre'...] : traduits par le lexique
    niveau: int  = None      # 1 a 3
    exclus: list = None      # identifiants ecartes (ex. « ca tire »)


@app.post("/api/coach/plan")
async def coach_plan(req: CoachPlanRequest):
    """Compose une seance de sport a la maison.

    Passe par le Hub (regle absolue) : le filtrage, l'appel au LLM, la
    validation et le plan de secours vivent dans modules/coach.py. Le plan
    rendu est pret pour le lecteur — nom, consigne, deux URLs d'images, duree
    d'effort et de repos — et ne touche NI la base NI les avis : la
    persistance arrive a l'etape 6.
    """
    demande = {
        'duree_min': req.duree_min,
        'types':     req.types or [],
        'zones':     req.zones or [],
        'mots':      req.mots or [],
        'niveau':    req.niveau,
        'exclus':    req.exclus or [],
    }
    # Import LOCAL, comme toutes les routes de ce fichier : `hub` n'est pas
    # importé au niveau du module. L'oublier donne un NameError que
    # `py_compile` ne voit pas (même piège que les onze « _db » du 04/12/2026).
    import core.hub as hub
    return await hub.composer_seance_coach(demande)



@app.patch("/api/images/{img_id}")
async def images_rename(img_id: int, req: ImageRenameRequest):
    """Renomme une image (nom DB uniquement)."""
    if _media_nom_sur(req.filename) != req.filename:
        raise HTTPException(400, "Nom de fichier invalide.")
    ok = rename_image(img_id, req.filename)
    if not ok:
        raise HTTPException(404, "Image introuvable")
    return {"status": "ok", "filename": req.filename}


@app.delete("/api/images/{img_id}")
async def images_delete(img_id: int):
    """Supprime une image (DB + fichier disque)."""
    filename = delete_image(img_id)
    if not filename:
        raise HTTPException(404, "Image introuvable")
    # Un nom resté en base avec un chemin ne sort pas du dossier des images.
    filepath = os.path.join(_IMAGES_DIR, os.path.basename(filename.replace('\\', '/')))
    if os.path.isfile(filepath):
        os.remove(filepath)
    return {"status": "ok"}


# ══════════════════════════════════════════
# MUSIQUE (Lyria 3, clé Gemini)
# ══════════════════════════════════════════
#
# Pas de table en base : un fichier audio + un fichier « .json » à côté, qui
# porte la consigne et les paroles. Zéro migration, et une bibliothèque qui
# reste lisible même si NIMM n'est pas lancé.

_MUSIQUES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'musiques')
os.makedirs(_MUSIQUES_DIR, exist_ok=True)

class MusiqueRequest(BaseModel):
    prompt: str
    modele: Optional[str] = 'clip'
    format: Optional[str] = 'mp3'

def _musique_nom_sur(nom: str) -> str:
    """Un nom de fichier venant du client ne traverse jamais un dossier."""
    nom = os.path.basename((nom or '').strip())
    if not nom or nom.startswith('.') or '/' in nom or '\\' in nom:
        raise HTTPException(400, "Nom de fichier invalide.")
    return nom

@app.get("/api/musique/modeles")
async def musique_modeles():
    """Modèles Lyria disponibles, et si la clé Gemini est bien là."""
    from modules.musique import modeles_disponibles
    from core.database import get_api_keys_effectives
    return modeles_disponibles(get_api_keys_effectives())

@app.post("/api/musique/generer")
async def musique_generer(req: MusiqueRequest):
    """Génère un morceau et l'écrit sur disque avec ses paroles.

    Les paroles sont renvoyées SÉPARÉMENT de l'audio : c'est la seule partie du
    résultat qui se lit au braille, elle ne doit pas rester enfouie dans le son.
    """
    import json as _json
    from modules.musique import generer, decoder
    from core.database import get_api_keys_effectives
    res = await generer((req.prompt or "").strip(), req.modele or 'clip',
                        req.format or 'mp3', get_api_keys_effectives())
    if res.get('erreur'):
        raise HTTPException(400, res['erreur'])
    octets = decoder(res.get('audio_b64', ''))
    if not octets:
        raise HTTPException(500, "L'audio reçu n'a pas pu être décodé.")
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    nom = f"nimm_{ts}.{res['extension']}"
    with open(os.path.join(_MUSIQUES_DIR, nom), 'wb') as f:
        f.write(octets)
    fiche = {'fichier': nom, 'prompt': res.get('prompt', ''),
             'paroles': res.get('paroles', ''), 'modele': res.get('modele', ''),
             'libelle': res.get('libelle', ''), 'secondes': res.get('secondes', 0),
             'octets': len(octets),
             'cree_le': datetime.now().isoformat(timespec='seconds')}
    try:
        with open(os.path.join(_MUSIQUES_DIR, nom + '.json'), 'w', encoding='utf-8') as f:
            _json.dump(fiche, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[MUSIQUE] Fiche non écrite : {e}")
    fiche['url'] = f"/api/musique/fichier/{nom}"
    return fiche

@app.get("/api/musique")
async def musique_liste():
    """Bibliothèque musicale, la plus récente d'abord."""
    import json as _json
    sortie = []
    try:
        for nom in sorted(os.listdir(_MUSIQUES_DIR), reverse=True):
            if nom.endswith('.json'):
                continue
            fiche = {'fichier': nom, 'prompt': '', 'paroles': '', 'modele': '',
                     'cree_le': ''}
            chemin_fiche = os.path.join(_MUSIQUES_DIR, nom + '.json')
            if os.path.isfile(chemin_fiche):
                try:
                    with open(chemin_fiche, encoding='utf-8') as f:
                        fiche.update(_json.load(f))
                except Exception:
                    pass       # une fiche abîmée ne doit pas cacher le morceau
            fiche['url'] = f"/api/musique/fichier/{nom}"
            sortie.append(fiche)
    except Exception as e:
        print(f"[MUSIQUE] Liste impossible : {e}")
    return {"musiques": sortie}

@app.get("/api/musique/fichier/{nom}")
async def musique_fichier(nom: str):
    """Sert un morceau depuis data/musiques/."""
    nom = _musique_nom_sur(nom)
    chemin = os.path.join(_MUSIQUES_DIR, nom)
    if not os.path.isfile(chemin):
        raise HTTPException(404, "Morceau introuvable.")
    mime = 'audio/wav' if nom.lower().endswith('.wav') else 'audio/mpeg'
    return FileResponse(chemin, media_type=mime, filename=nom)

@app.delete("/api/musique/{nom}")
async def musique_supprimer(nom: str):
    """Supprime un morceau et sa fiche."""
    nom = _musique_nom_sur(nom)
    trouve = False
    for chemin in (os.path.join(_MUSIQUES_DIR, nom),
                   os.path.join(_MUSIQUES_DIR, nom + '.json')):
        if os.path.isfile(chemin):
            os.remove(chemin)
            trouve = True
    if not trouve:
        raise HTTPException(404, "Morceau introuvable.")
    return {"status": "ok"}


# ══════════════════════════════════════════
# MANIPULER UNE IMAGE — exact en local, inventif par le modèle
# ══════════════════════════════════════════

@app.get("/api/retouche/options")
async def retouche_options():
    """Ce que sait faire ce panneau, avec des exemples des deux natures."""
    from modules import retouche as _ret
    from core.hub import load_settings
    try:
        _keys = load_settings().get('api_keys', {})
    except Exception:
        _keys = {}
    return _ret.options(_keys)


class RetoucheAnalyse(BaseModel):
    consigne: str = ""


@app.post("/api/retouche/analyser")
async def retouche_analyser(req: RetoucheAnalyse):
    """Dit quelle voie prendrait la consigne, SANS rien exécuter.

    Sert à l'interface pour annoncer, avant même d'envoyer l'image, si la
    retouche sera exacte ou réinventée. Quelqu'un qui ne voit pas le résultat
    doit pouvoir le savoir avant de lancer, pas après.
    """
    from modules import retouche as _ret
    a = _ret.analyser(req.consigne or '')
    return {'voie': a['voie'], 'raison': a['raison'],
            'operations': [o.get('op') for o in a['operations']]}


def _retouche_galerie(octets, mime, consigne, description, voie, modele=''):
    """Range le résultat d'une retouche dans la galerie — comme « Créer une image ».

    POURQUOI (décision de Laurent, 19/12/2026)
    Le résultat d'une retouche ne vivait que dans la page : perdu au rechargement,
    écrasé par la retouche suivante, et le lien « Télécharger l'image obtenue »
    (une adresse « data: ») ne fait rien sur l'iPhone de Nadia. Chaque résultat —
    étapes intermédiaires comprises — part donc dans data/images avec sa fiche et
    sa ligne en base, comme une image créée.

    L'alt de la fiche est la description de l'image OBTENUE (jamais la consigne) ;
    quand elle manque, la fiche reste sans alt et la galerie le dit elle-même.

    Une erreur d'écriture ne prive JAMAIS l'utilisateur du résultat : elle est
    journalisée et la réponse continue, sans la galerie (dict vide).
    """
    try:
        from modules.imagerie import extension_pour
        ts = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:20]
        nom = f"nimm_{ts}.{extension_pour(mime)}"
        with open(os.path.join(_IMAGES_DIR, nom), 'wb') as f:
            f.write(octets)
        fiche = {
            'fichier': nom, 'prompt': consigne, 'alt': description or '',
            'modele': 'local' if voie == 'local' else (modele or 'modele'),
            'origine': 'retouche', 'voie': voie or '',
            'cree_le': datetime.now().isoformat(timespec='seconds'),
        }
        _fiche_ecrire(_IMAGES_DIR, nom, fiche)
        try:
            fiche['id'] = save_image(nom, consigne, '')
        except Exception as e:
            print(f"[RETOUCHE] Galerie (base) non mise à jour : {e}")
        fiche['url'] = f"/api/images/file/{nom}"
        return fiche
    except Exception as e:
        print(f"[RETOUCHE] Enregistrement galerie impossible : {e}")
        return {}


@app.post("/api/retouche/appliquer")
async def retouche_appliquer(
    file:     UploadFile = File(...),
    consigne: str = Form(""),
    modele:   str = Form("banana3"),
    decrire:  str = Form("true"),
):
    """Applique la consigne à l'image envoyée.

    Rend TOUJOURS de quoi comprendre ce qui s'est passé :
      - `voie`        : 'local' ou 'modele' — découpée ou redessinée ;
      - `raison`      : pourquoi cette voie ;
      - `journal`     : ce qui a vraiment été fait, dimensions comprises ;
      - `description` : ce que contient l'image OBTENUE ;
      - `image`       : les octets en base64, ou une erreur en français.
    """
    from modules import retouche as _ret

    async def _decrire(octets_res, mime_res):
        """Décrit l'image OBTENUE — pas celle qu'on avait demandée.

        C'est le cœur du panneau pour quelqu'un qui ne voit pas : sans cette
        phrase, aucun moyen de savoir si le recadrage a coupé le papillon, ou
        si le modèle a fait disparaître autre chose au passage. La consigne
        n'est JAMAIS servie à la place de la description — c'est la règle du
        texte alternatif honnête, appliquée ici aussi.
        """
        if (decrire or '').lower() not in ('true', '1', 'oui'):
            return ''
        try:
            from core.hub import (_decrire_image, _load_provider_routing,
                                  load_settings as _ls)
            return await _decrire_image(
                octets_res, mime_res or 'image/png',
                {'provider_routing': _load_provider_routing(),
                 'api_keys': _ls().get('api_keys', {})})
        except Exception as e:
            print(f"[RETOUCHE] Description impossible : {e}")
            return ''

    consigne = (consigne or '').strip()
    if not consigne:
        return {"erreur": "Dis ce que tu veux changer : la consigne est vide."}

    try:
        octets = await file.read()
    except Exception as e:
        return {"erreur": f"Fichier illisible : {e}"}
    if not octets:
        return {"erreur": "Le fichier reçu est vide."}
    if len(octets) > 25 * 1024 * 1024:
        return {"erreur": "Image trop lourde (plus de 25 Mo). Réduis-la d'abord."}

    analyse = _ret.analyser(consigne)

    # ── Voie exacte : sur la machine, rien ne sort ──
    if analyse['voie'] == 'local':
        # Pillow travaille en bloquant : hors de la boucle, sinon une grande
        # image fige tout le serveur le temps du redimensionnement.
        res, mime, journal, err = await asyncio.to_thread(
            _ret.appliquer, octets, analyse['operations'])
        if err:
            return {"erreur": err, "voie": "local", "raison": analyse['raison']}
        _desc = await _decrire(res, mime)
        _gal = _retouche_galerie(res, mime, consigne, _desc, 'local')
        return {
            "voie": "local", "raison": analyse['raison'], "journal": journal,
            "image": _base64.b64encode(res).decode('ascii'), "mime": mime,
            "operations": " ; ".join(journal),
            "description": _desc,
            "galerie": _gal,
        }

    # ── Voie inventive : le modèle redessine ──
    from core.hub import load_settings
    try:
        _keys = load_settings().get('api_keys', {})
    except Exception:
        _keys = {}
    if not (_keys.get('gemini') or '').strip():
        return {"erreur": ("Cette demande suppose d'inventer ce qui n'est pas sur "
                           "la photo, ce qui exige une clé Gemini. Sans elle, tu "
                           "peux encore recadrer, pivoter, agrandir, éclaircir ou "
                           "passer en noir et blanc."),
                "voie": "modele", "raison": analyse['raison']}

    from modules import imagerie as _img
    resultat = await _img.generer(
        prompt=consigne, modele=modele or 'banana3', api_keys=_keys,
        images_ref=[{'b64': _base64.b64encode(octets).decode('ascii'),
                     'mime': file.content_type or 'image/png'}])
    if resultat.get('erreur'):
        return {"erreur": resultat['erreur'], "voie": "modele",
                "raison": analyse['raison']}
    images = resultat.get('images') or []
    if not images:
        return {"erreur": ("Le modèle n'a rendu aucune image. Il refuse parfois "
                           "une retouche sur une photo de personne — dans ce cas "
                           "tu n'es pas facturé."),
                "voie": "modele", "raison": analyse['raison']}

    try:
        _octets_res = _base64.b64decode(images[0].get('b64') or '')
    except Exception:
        _octets_res = b''
    _mime_res = images[0].get('mime') or 'image/png'
    _desc = await _decrire(_octets_res, _mime_res)
    _gal = _retouche_galerie(_octets_res, _mime_res, consigne, _desc, 'modele',
                             resultat.get('modele', ''))

    return {
        "voie": "modele", "raison": analyse['raison'],
        "journal": ["image redessinée par %s en %.1f s"
                    % (resultat.get('modele', 'le modèle'),
                       resultat.get('secondes', 0))],
        "image": images[0].get('b64', ''), "mime": _mime_res,
        # Le texte rendu par le modèle n'est PAS une description de l'image :
        # c'est son commentaire sur ce qu'il a fait. Ne pas les confondre — la
        # description est demandée séparément, à un modèle de vision.
        "commentaire": (resultat.get('texte') or '').strip(),
        "operations": "",
        "description": _desc,
        "galerie": _gal,
    }



# ══════════════════════════════════════════
# IMAGERIE (Nano Banana avec réglages) et VIDÉO (Gemini Omni)
# ══════════════════════════════════════════
#
# Note pour plus tard : on n'a PAS ajouté Imagen. Il est déprécié et cesse de
# répondre le 17 août 2026 ; Google renvoie lui-même vers Nano Banana. Les
# réglages qu'on attendait d'Imagen (format, résolution, modèle) sont ici, via
# l'API Interactions.

_VIDEOS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'videos')
os.makedirs(_VIDEOS_DIR, exist_ok=True)

def _media_nom_sur(nom: str) -> str:
    """Un nom de fichier venant du client ne traverse jamais un dossier."""
    nom = os.path.basename((nom or '').strip())
    if not nom or nom.startswith('.') or '/' in nom or '\\' in nom:
        raise HTTPException(400, "Nom de fichier invalide.")
    return nom

def _fiche_ecrire(dossier: str, nom: str, fiche: dict) -> None:
    """Fiche « .json » à côté du média : zéro migration de base, et un dossier
    qui reste lisible même si NIMM n'est pas lancé."""
    import json as _json
    nom = _media_nom_sur(nom)
    try:
        with open(os.path.join(dossier, nom + '.json'), 'w', encoding='utf-8') as f:
            _json.dump(fiche, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[MEDIA] Fiche non écrite : {e}")

def _fiche_lire(dossier: str, nom: str) -> dict:
    import json as _json
    chemin = os.path.join(dossier, _media_nom_sur(nom) + '.json')
    if not os.path.isfile(chemin):
        return {}
    try:
        with open(chemin, encoding='utf-8') as f:
            return _json.load(f)
    except Exception:
        return {}       # une fiche abîmée ne doit pas cacher le média

class ImagerieRequest(BaseModel):
    prompt: str
    modele: Optional[str] = 'banana3'
    ratio:  Optional[str] = '1:1'
    taille: Optional[str] = '1K'
    thread_id: Optional[str] = ''
    decrire: Optional[bool] = True
    images_ref: Optional[List[Dict]] = None

@app.get("/api/imagerie/options")
async def imagerie_options():
    """Modèles, formats et résolutions réglables."""
    from modules.imagerie import options
    from core.database import get_api_keys_effectives
    return options(get_api_keys_effectives())

@app.post("/api/imagerie/generer")
async def imagerie_generer(req: ImagerieRequest):
    """Génère une image avec format et résolution choisis, et la DÉCRIT.

    La description (alt WCAG) n'est pas un supplément : sans elle, une image
    générée est un fichier muet. Elle est produite par le routage vision de
    NIMM et rangée dans la fiche du fichier.
    """
    from modules.imagerie import generer, extension_pour
    from core.database import get_api_keys_effectives, save_image
    api_keys = get_api_keys_effectives()
    res = await generer((req.prompt or "").strip(), req.modele or 'banana3',
                        req.ratio or '1:1', req.taille or '1K', api_keys,
                        images_ref=req.images_ref or [])
    if res.get('erreur'):
        raise HTTPException(400, res['erreur'])

    sorties = []
    for img in res.get('images', []):
        donnees = img.get('b64') or ''
        if ',' in donnees[:100]:
            donnees = donnees.split(',', 1)[1]
        try:
            octets = _base64.b64decode(donnees)
        except Exception:
            continue
        ts = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:20]
        # L'extension suit le format RÉELLEMENT rendu : un JPEG rangé sous .png
        # trompe autant l'utilisateur que le logiciel qui l'ouvrira ensuite.
        nom = f"nimm_{ts}.{extension_pour(img.get('mime'))}"
        with open(os.path.join(_IMAGES_DIR, nom), 'wb') as f:
            f.write(octets)
        alt = ''
        if req.decrire:
            try:
                from core.hub import _decrire_image, _load_provider_routing
                alt = await _decrire_image(
                    octets, img.get('mime') or 'image/png',
                    {'provider_routing': _load_provider_routing(), 'api_keys': api_keys})
            except Exception as e:
                print(f"[IMAGERIE] Description impossible : {e}")
        fiche = {'fichier': nom, 'prompt': res.get('prompt', ''), 'alt': alt,
                 'modele': res.get('modele', ''), 'ratio': res.get('ratio', ''),
                 'taille': res.get('taille', ''),
                 'cree_le': datetime.now().isoformat(timespec='seconds')}
        _fiche_ecrire(_IMAGES_DIR, nom, fiche)
        try:
            fiche['id'] = save_image(nom, res.get('prompt', ''), req.thread_id or '')
        except Exception as e:
            print(f"[IMAGERIE] Galerie non mise à jour : {e}")
        fiche['url'] = f"/api/images/file/{nom}"
        sorties.append(fiche)

    if not sorties:
        raise HTTPException(500, "Aucune image n'a pu être enregistrée.")
    return {"images": sorties, "texte": res.get('texte', ''),
            "secondes": res.get('secondes', 0), "libelle": res.get('libelle', '')}

class DecrireImageRequest(BaseModel):
    b64: str = ''
    url: str = ''
    mime: Optional[str] = 'image/png'

@app.post("/api/image/decrire")
async def image_decrire(req: DecrireImageRequest):
    """Décrit une image déjà produite — texte alternatif accessible (WCAG).

    POURQUOI CETTE ROUTE EXISTE
    Les images créées depuis la conversation portaient jusqu'ici `alt = la
    consigne`. C'est un texte alternatif MENSONGER : il dit ce qui a été
    demandé, pas ce qui a été produit. Quand on lit l'image au lecteur
    d'écran, on ne peut donc pas savoir que le modèle a dérivé.

    Ne lève jamais : sans description, l'appelant doit pouvoir le DIRE plutôt
    que de retomber sur la consigne.
    """
    import base64 as _b64m
    from core.database import get_api_keys_effectives
    api_keys = get_api_keys_effectives()
    donnees = req.b64 or ''
    if ',' in donnees[:100]:
        donnees = donnees.split(',', 1)[1]
    octets = b''
    if donnees:
        try:
            octets = _b64m.b64decode(donnees)
        except Exception:
            octets = b''
    elif (req.url or '').strip():
        try:
            from modules.net_guard import telecharger_image
            octets = await asyncio.to_thread(telecharger_image, req.url)
        except Exception as e:
            return {"description": "", "raison": f"Image illisible : {e}"}
    if not octets:
        return {"description": "", "raison": "Aucune image exploitable."}
    try:
        from core.hub import _decrire_image, _load_provider_routing
        desc = await _decrire_image(
            octets, req.mime or 'image/png',
            {'provider_routing': _load_provider_routing(), 'api_keys': api_keys})
    except Exception as e:
        return {"description": "", "raison": f"Description impossible : {e}"}
    desc = (desc or '').strip()
    return {"description": desc,
            "raison": '' if desc else "Le modèle de vision n'a rien renvoyé."}

class VideoLancerRequest(BaseModel):
    prompt: str
    modele: Optional[str] = 'omni'
    ratio:  Optional[str] = '16:9'
    duree:  Optional[str] = '8'
    resolution: Optional[str] = '720p'
    negatif: Optional[str] = ''

class VideoEtatRequest(BaseModel):
    operation: str

@app.get("/api/video/options")
async def video_options():
    """Modèles vidéo, formats, durées, et les règles de Google en clair."""
    from modules.video import options
    from core.database import get_api_keys_effectives
    return options(get_api_keys_effectives())

@app.post("/api/video/lancer")
async def video_lancer(req: VideoLancerRequest):
    """Démarre une génération vidéo et rend tout de suite l'identifiant à suivre.

    Le travail en cours est écrit sur disque : une génération dure jusqu'à six
    minutes, un rechargement de page ne doit pas la faire disparaître.
    """
    from modules.video import lancer
    from core.database import get_api_keys_effectives
    res = await lancer((req.prompt or "").strip(), req.modele or 'omni',
                       req.ratio or '16:9', req.duree or '8',
                       req.resolution or '720p', get_api_keys_effectives(),
                       negatif=req.negatif or '')
    if res.get('erreur'):
        raise HTTPException(400, res['erreur'])
    res['lance_le'] = datetime.now().isoformat(timespec='seconds')
    _fiche_ecrire(_VIDEOS_DIR, '_en_cours_' + res['operation'].replace('/', '_'), res)
    return res

@app.post("/api/video/etat")
async def video_etat(req: VideoEtatRequest):
    """Suit une génération et, dès qu'elle est prête, RAPATRIE la vidéo.

    Le téléchargement immédiat n'est pas un confort : Google efface la vidéo de
    ses serveurs au bout de deux jours.
    """
    from modules.video import etat, telecharger
    from core.database import get_api_keys_effectives
    api_keys = get_api_keys_effectives()
    # Contrôlé avant tout : ce nom compose un nom de fichier.
    marqueur = _media_nom_sur('_en_cours_' + (req.operation or '').replace('/', '_'))
    st = await etat(req.operation or "", api_keys)
    if not st.get('fait'):
        return {"fait": False, "message": st.get('message', 'Génération en cours.'),
                "erreur": st.get('erreur', '')}
    if st.get('erreur'):
        for c in (os.path.join(_VIDEOS_DIR, marqueur + '.json'),):
            if os.path.isfile(c):
                os.remove(c)
        raise HTTPException(400, st['erreur'])

    octets, err = await telecharger(st.get('uri', ''), api_keys)
    if err:
        return {"fait": True, "erreur": err}
    depart = _fiche_lire(_VIDEOS_DIR, marqueur)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    nom = f"nimm_{ts}.mp4"
    with open(os.path.join(_VIDEOS_DIR, nom), 'wb') as f:
        f.write(octets)
    fiche = {'fichier': nom, 'prompt': depart.get('prompt', ''),
             'modele': depart.get('modele', ''), 'ratio': depart.get('ratio', ''),
             'duree': depart.get('duree', ''), 'resolution': depart.get('resolution', ''),
             'octets': len(octets),
             'cree_le': datetime.now().isoformat(timespec='seconds')}
    _fiche_ecrire(_VIDEOS_DIR, nom, fiche)
    chemin_marqueur = os.path.join(_VIDEOS_DIR, marqueur + '.json')
    if os.path.isfile(chemin_marqueur):
        os.remove(chemin_marqueur)
    fiche['url'] = f"/api/video/fichier/{nom}"
    return {"fait": True, "video": fiche}

@app.get("/api/video/en-cours")
async def video_en_cours():
    """Générations lancées et pas encore rapatriées — pour reprendre après un
    rechargement de page ou un redémarrage de NIMM."""
    sortie = []
    try:
        for nom in sorted(os.listdir(_VIDEOS_DIR)):
            if not (nom.startswith('_en_cours_') and nom.endswith('.json')):
                continue
            fiche = _fiche_lire(_VIDEOS_DIR, nom[:-5])
            if fiche.get('operation'):
                sortie.append(fiche)
    except Exception as e:
        print(f"[VIDEO] Liste des travaux en cours impossible : {e}")
    return {"en_cours": sortie}

@app.get("/api/video")
async def video_liste():
    """Bibliothèque vidéo, la plus récente d'abord."""
    sortie = []
    try:
        for nom in sorted(os.listdir(_VIDEOS_DIR), reverse=True):
            if nom.endswith('.json') or nom.startswith('_en_cours_'):
                continue
            fiche = {'fichier': nom, 'prompt': '', 'modele': '', 'cree_le': ''}
            fiche.update(_fiche_lire(_VIDEOS_DIR, nom))
            fiche['url'] = f"/api/video/fichier/{nom}"
            sortie.append(fiche)
    except Exception as e:
        print(f"[VIDEO] Liste impossible : {e}")
    return {"videos": sortie}

@app.get("/api/video/fichier/{nom}")
async def video_fichier(nom: str):
    """Sert une vidéo depuis data/videos/."""
    nom = _media_nom_sur(nom)
    chemin = os.path.join(_VIDEOS_DIR, nom)
    if not os.path.isfile(chemin):
        raise HTTPException(404, "Vidéo introuvable.")
    return FileResponse(chemin, media_type='video/mp4', filename=nom)

@app.delete("/api/video/{nom}")
async def video_supprimer(nom: str):
    """Supprime une vidéo et sa fiche."""
    nom = _media_nom_sur(nom)
    trouve = False
    for chemin in (os.path.join(_VIDEOS_DIR, nom),
                   os.path.join(_VIDEOS_DIR, nom + '.json')):
        if os.path.isfile(chemin):
            os.remove(chemin)
            trouve = True
    if not trouve:
        raise HTTPException(404, "Vidéo introuvable.")
    return {"status": "ok"}
