# -*- coding: utf-8 -*-
"""Identifiant de profil, affichage des textes enregistrés et ricochets
planifiés. Travaille sur une copie temporaire de NIMM."""
import asyncio
import os
import shutil
import sys
import tempfile

_source = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = os.path.join(tempfile.mkdtemp(), 'nimm')
shutil.copytree(_source, d, ignore=shutil.ignore_patterns('data', '.git', '.env', 'nimm.log', '__pycache__', '*.db*'))
os.makedirs(os.path.join(d, 'data'))
os.chdir(d)
sys.path.insert(0, d)

from fastapi.testclient import TestClient
import core.database as db
import main
from modules import coanimm


def vrai(libelle, condition):
    assert condition, libelle
    print('OK ', libelle)


c = TestClient(main.app, base_url='http://localhost', raise_server_exceptions=False)

vrai('premier lancement : un identifiant sain passe',
     c.get('/api/threads', headers={'X-User-ID': 'nouveau'}).status_code != 403)

db._user_ctx.set('')
db.create_user('chef', 'Chef', admin=True)
db.create_user('membre', 'Membre')
db._user_ctx.set('chef')
db.create_thread('fil-chef', 'titre confidentiel')
db.set_user_pin('chef', '4321')
db._user_ctx.set('')


def bases():
    return sorted(n for n in os.listdir(db.DATA_DIR) if n.endswith('.db'))


# Aucun fichier effacé ici : sous Windows, une base encore ouverte est verrouillée.
bases_avant = bases()

for faux in ('x/../nimm_chef', 'CHEF', 'Chef', 'inconnu', '../intrus', 'x\\..\\nimm_chef'):
    r = c.get('/api/threads', headers={'X-User-ID': faux})
    vrai(f'identifiant refusé : {faux!r}', r.status_code == 403 and 'confidentiel' not in r.text)
    r = c.patch('/api/threads/fil-chef', headers={'X-User-ID': faux}, json={'name': 'modifie'})
    vrai(f'écriture refusée : {faux!r}', r.status_code == 403)
    r = c.post('/api/chat', headers={'X-User-ID': 'membre'},
               json={'message': 'x', 'thread_id': 'fil-chef', 'user_id': faux})
    vrai(f'identifiant du corps refusé : {faux!r}', 'confidentiel' not in r.text and r.status_code >= 400)

vrai('aucune base créée pour un identifiant refusé',
     bases() == bases_avant
     and not os.path.exists(os.path.join(d, 'intrus.db')))
vrai('profil à PIN sans preuve : toujours fermé',
     c.get('/api/threads', headers={'X-User-ID': 'chef'}).status_code == 403)
jeton = c.post('/api/users/chef/unlock', headers={'X-User-ID': 'chef'}, json={'pin': '4321'}).json()['token']
vrai('avec la preuve : ouvert',
     'confidentiel' in c.get('/api/threads', headers={'X-User-ID': 'chef', 'X-Unlock-Token': jeton}).text)
vrai('profil sans PIN : ouvert', c.get('/api/threads', headers={'X-User-ID': 'membre'}).status_code == 200)
vrai('liste des profils accessible avec un identifiant périmé',
     c.get('/api/users', headers={'X-User-ID': 'inconnu'}).status_code == 200)

# PIN court refusé à la création, jeton de déverrouillage daté.
ent = {'X-User-ID': 'membre'}
for court in ('1', '123'):
    r = c.post('/api/users/membre/set-pin', headers=ent, json={'pin': court})
    vrai(f'PIN de {len(court)} chiffre(s) refusé ({r.status_code})', r.status_code == 400 and not db.user_has_pin('membre'))
vrai('PIN de 4 chiffres accepté',
     c.post('/api/users/membre/set-pin', headers=ent, json={'pin': '2468'}).status_code == 200)
db.set_user_pin('membre', '7')
vrai('ancien PIN court : ouvre toujours',
     c.post('/api/users/membre/unlock', json={'pin': '7'}).status_code == 200)
frais = db.unlock_token('membre')
vrai('jeton frais accepté', db.check_unlock_token('membre', frais))
duree = db.DUREE_DEVERROUILLAGE
db.DUREE_DEVERROUILLAGE = -1
perime = db.unlock_token('membre')
db.DUREE_DEVERROUILLAGE = duree
vrai('jeton expiré refusé', not db.check_unlock_token('membre', perime))
fin, _, sig = perime.partition('.')
for faux in (f'{int(fin) + 99999}.{sig}', sig, 'x.y', f'{fin}.é', ''):
    vrai(f'jeton falsifié refusé : {faux[:12]!r}', not db.check_unlock_token('membre', faux))
r = c.get('/api/threads', headers={'X-User-ID': 'membre', 'X-Unlock-Token': perime})
vrai('jeton expiré : le code est redemandé', r.status_code == 403 and r.json().get('detail') == 'session_locked')
db.set_user_pin('membre', '')

with open(os.path.join(d, 'frontend', 'app.js'), encoding='utf-8') as f:
    js = f.read()
for brut in ("' + n.content + '", "' + a.titre + '", "' + a.contenu + '", "' + a.tags + '",
             "${entry.resume_texte ||", "savedModel ? ' selected' : ''}>${m}</option>", "${n}</option>"):
    vrai(f'texte neutralisé : {brut}', brut not in js)

# Ricochets : la tâche de fond, sans profil, doit trouver ceux de chaque profil.
lances = []


async def faux_workflow(workflow_id, thread_id=None, parametre=''):
    lances.append((workflow_id, db.get_current_user()))
    return {'status': 'ok', 'message': 'fait'}


coanimm.run_workflow = faux_workflow
db._preuves_ctx.set(None)
db._user_ctx.set('chef')
db.add_coanimm_schedule('wf-chef', 'essai', None, 0, 0, '')
db._user_ctx.set('')
asyncio.run(coanimm.lancer_ricochets_dus())
vrai('ricochet lancé sous son profil', lances == [('wf-chef', 'chef')])
vrai('contexte rendu', db.get_current_user() == '')
asyncio.run(coanimm.lancer_ricochets_dus())
vrai('pas de second lancement', len(lances) == 1)
db._user_ctx.set('chef')
vrai('statut noté', db.list_coanimm_schedules()[0]['dernier_statut'] == 'ok')

from core.services import SERVICES
vrai('chaque service du catalogue a sa clé reconnue',
     not [s['id'] for s in SERVICES if s['id'] not in db.API_KEYS_ENV])

# Veille : même défaut, même remède, avec les clés de chaque profil.
from modules import veille

releves = []


def faux_exa(requete, *a, **k):
    releves.append((requete, db.get_current_user(), (k.get('api_keys') or {}).get('exa')))
    return [], None


veille.exa_search = faux_exa
os.environ.pop('EXA_API_KEY', None)
for profil, sujet in (('chef', 'sujet-chef'), ('membre', 'sujet-membre')):
    db._user_ctx.set(profil)
    db.set_api_keys({'exa': 'cle-' + profil})
    veille.add_sujet(sujet, sujet)
db._user_ctx.set('')


async def releve():
    return await asyncio.to_thread(veille.relever_tous_les_profils, None, False)


asyncio.run(releve())
vrai('veille relevée pour chaque profil, avec sa clé',
     sorted(releves) == [('sujet-chef', 'chef', 'cle-chef'), ('sujet-membre', 'membre', 'cle-membre')])
vrai('contexte rendu après la veille', db.get_current_user() == '')
asyncio.run(releve())
vrai('pas de second relevé', len(releves) == 2)

# Relevé demandé à la main : la mémoire du déjà-vu doit suivre le profil.
veille.exa_search = lambda *a, **k: ([{'url': 'https://exemple.fr/a', 'titre': 'A',
                                       'extrait': '', 'date': ''}], None)
db._user_ctx.set('membre')
sid = veille.list_sujets()[0]['id']
db._user_ctx.set('')
entetes = {'X-User-ID': 'membre'}
premier = c.post('/api/veille/relever/' + sid, headers=entetes).json()
second = c.post('/api/veille/relever/' + sid, headers=entetes).json()
vrai('relevé manuel : nouveauté annoncée une seule fois',
     len(premier['nouveautes']) == 1 and second['nouveautes'] == [])

# Sans identification, plus aucune route de travail ne répond.
import re
from starlette.routing import Route
public = {('GET', '/api/users'), ('GET', '/api/settings/server-mode'), ('GET', '/api/ping'),
          ('GET', '/api/session/identity'), ('GET', '/api/session/appareil'),
          ('POST', '/api/users/{user_id}/unlock')}
ouvertes = []
c.cookies.clear()
for route in main.app.routes:
    if not getattr(route, 'path', '').startswith('/api/') or not getattr(route, 'methods', None):
        continue
    for methode in route.methods - {'HEAD', 'OPTIONS'}:
        chemin = re.sub(r'\{[^}]+\}', 'x', route.path)
        if (methode, route.path) in public or route.path.startswith('/api/session/') \
                or route.path.endswith('/unlock'):
            continue
        if c.request(methode, chemin).status_code != 403:
            ouvertes.append((methode, route.path))
vrai(f'aucune route ouverte sans identification {ouvertes[:5]}', not ouvertes)
vrai('la liste des profils reste lisible', c.get('/api/users').status_code == 200)
vrai('profil sans PIN : il suffit de le désigner',
     c.get('/api/settings/api-keys', headers={'X-User-ID': 'membre'}).status_code == 200)
vrai('profil à PIN lié à Tailscale : sans saisie',
     db.set_user_ts_login('chef', 'fernando@exemple') or
     c.get('/api/threads', headers={'X-User-ID': 'chef',
                                    'tailscale-user-login': 'fernando@exemple'}).status_code == 200)

# Fichiers chargés par le navigateur : le ticket suffit, en lecture seulement.
os.makedirs(main._VIDEOS_DIR, exist_ok=True)
with open(os.path.join(main._VIDEOS_DIR, 'essai.mp4'), 'wb') as f:
    f.write(b'video')
for profil, entetes in (('membre', {'X-User-ID': 'membre'}),
                        ('chef', {'X-User-ID': 'chef', 'X-Unlock-Token': jeton})):
    jeton = c.post('/api/users/chef/unlock', json={'pin': '4321'}).json()['token']
    if profil == 'chef':
        entetes['X-Unlock-Token'] = jeton
    c.cookies.clear()
    vrai(f'{profil} : fichier refusé sans ticket', c.get('/api/video/fichier/essai.mp4').status_code == 403)
    vrai(f'{profil} : ticket délivré', c.post('/api/fichiers/ticket', headers=entetes).status_code == 200)
    r = c.get('/api/video/fichier/essai.mp4')
    vrai(f'{profil} : fichier servi avec le ticket ({r.status_code})', r.status_code == 200)
    vrai(f'{profil} : le ticket n\'ouvre pas les autres routes', c.get('/api/threads').status_code == 403)
    vrai(f'{profil} : ni les écritures',
         c.delete('/api/video/essai.mp4').status_code == 403)
    # Voix en direct : la session s'ouvre sous le profil du ticket.
    vus = []
    origine = main._live_consigne

    def consigne(*a, **k):
        vus.append(db.get_current_user())
        raise RuntimeError('arrêt volontaire avant tout appel extérieur')

    main._live_consigne = consigne
    try:
        with c.websocket_connect('ws://localhost/api/live/ws', headers={'cookie': 'nimm_ticket=' + c.cookies.get('nimm_ticket', path='/api/live/ws')} if c.cookies else {}) as ws:
            ws.send_json({'demarrer': {}})
            ws.receive_json()
    except Exception:
        pass
    main._live_consigne = origine
    vrai(f'{profil} : voix en direct sous son profil {vus}', vus == [profil])

c.cookies.clear()
with c.websocket_connect('ws://localhost/api/live/ws', headers={'cookie': 'nimm_ticket=' + c.cookies.get('nimm_ticket', path='/api/live/ws')} if c.cookies else {}) as ws:
    vrai('voix en direct sans ticket : refusée', 'Session non ouverte' in ws.receive_json()['texte'])

entetes = {'X-User-ID': 'membre'}
for mauvaise in ('..\\..\\x', 'a\\b'):
    r = c.post('/api/video/etat', headers=entetes, json={'operation': mauvaise})
    vrai(f'vidéo : opération refusée {mauvaise!r} ({r.status_code})', r.status_code == 400)
