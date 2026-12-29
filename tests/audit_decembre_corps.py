# -*- coding: utf-8 -*-
"""Verrouille les corrections de l'audit du 28/12/2026 (hors-ligne)."""
import os
import sys
import shutil
import subprocess
import tempfile

sys.stdout.reconfigure(encoding='utf-8')
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if not os.environ.get('NIMM_TEST_COPIE'):
    sys.exit('Lancer tests/test_audit_decembre.py, qui travaille sur une copie.')
sys.path.insert(0, RACINE)

import core.database as db

TMP = tempfile.mkdtemp()
# TOUS les fichiers de données vont dans le dossier provisoire : plusieurs
# chemins sont calculés à l'import, et un test ne doit jamais toucher aux
# vrais appareils, secrets ou réglages de l'installation.
_DONNEES = os.path.realpath(db.DATA_DIR)
for _nom, _valeur in list(vars(db).items()):
    if (_nom.isupper() and isinstance(_valeur, str) and _nom != 'DATA_DIR'
            and os.path.realpath(_valeur).startswith(_DONNEES + os.sep)):
        setattr(db, _nom, os.path.join(TMP, os.path.relpath(os.path.realpath(_valeur), _DONNEES)))
db.DATA_DIR = TMP

from core import hub
from modules import coanimm, coanimm_safety


def test_derniers_messages_et_tranches():
    db.create_user('essai', 'Essai', admin=True)
    db.set_user_context('essai')
    conn = db.get_conn()
    for i in range(100):
        conn.execute("INSERT INTO messages (thread_id, role, content, created_at) "
                     "VALUES ('f', ?, ?, '2026-12-28')",
                     ('user' if i % 2 == 0 else 'assistant', 'msg %d' % i))
    conn.commit()
    conn.close()
    assert [m['content'] for m in db.get_messages('f', limit=3)] == ['msg 97', 'msg 98', 'msg 99']
    attente = db.get_memory_backlog('f')
    ids = [i for _, lot in hub._tranches_memoire(attente) for i in lot]
    assert ids == [m['id'] for m in attente] and len(ids) == 100
    db.mark_messages_processed(ids[:99])
    (lus, reste), = hub._tranches_memoire(db.get_memory_backlog('f'))
    assert reste == ids[99:] and len(lus) == 1, lus
    print('OK  derniers messages lus, mémoire par tranches sans relecture')


def test_transaction_tout_ou_rien():
    db.set_user_context('essai')
    try:
        with db.transaction():
            db.set_setting('essai_transaction', 'oui')
            raise RuntimeError('panne')
    except RuntimeError:
        pass
    assert db.get_setting('essai_transaction', 'non') == 'non'
    print('OK  une panne annule toute l\'écriture')


def test_atelier_par_profil():
    seul = coanimm._workspace_dir()
    db.create_user('proche', 'Proche')
    db.set_user_context('essai')
    assert coanimm._workspace_dir() == seul
    db.set_user_context('proche')
    autre = coanimm._workspace_dir()
    assert autre != seul and autre.startswith(seul)
    print('OK  un atelier par profil, celui du propriétaire inchangé')


def test_bac_a_sable():
    travail = tempfile.mkdtemp()
    temporaire = tempfile.mkdtemp()
    # Hors du dossier temporaire du script, donc hors zone
    ailleurs = tempfile.mkdtemp(dir=RACINE)
    try:
        cible = os.path.join(ailleurs, 'v.txt')
        systeme = 'nt' if os.name == 'nt' else 'posix'
        for code in ("__import__(%r).remove(V)" % systeme,
                     "import os\nos.truncate(V, 0)",
                     "__import__('sub' + 'process').run(['x'])"):
            with open(cible, 'w', encoding='utf-8') as f:
                f.write('intact')
            script = os.path.join(travail, 's.py')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(coanimm_safety.build_guard_prologue([]) + '\nV = %r\n' % cible + code)
            env = dict(os.environ, TMPDIR=temporaire, TEMP=temporaire, TMP=temporaire)
            r = subprocess.run([sys.executable, script], cwd=travail, env=env,
                               capture_output=True, text=True, encoding='utf-8', errors='replace')
            assert r.returncode != 0 and 'CoaNIMM a bloque' in r.stderr, (code, r.stderr[-300:])
            with open(cible, encoding='utf-8') as f:
                assert f.read() == 'intact', code
    finally:
        shutil.rmtree(ailleurs)
    print('OK  contournements du bac à sable bloqués')


def test_origines():
    import main
    ok = main._sec_origin_allowed
    assert ok('http://localhost:8080', 'localhost:8080')
    assert ok('https://pc.x.ts.net', 'localhost:8080', 'pc.x.ts.net')
    assert not ok('https://autre.ts.net', 'pc.x.ts.net')
    assert not ok('http://localhost:9999', 'localhost:8080')
    assert not ok('ftp://localhost:8080', 'localhost:8080')
    assert not ok('https://mechant.example', 'localhost:8080', 'mechant.example')
    print('OK  seule la page de NIMM est acceptée')


def test_proprietaire_stable():
    avant = {u['id']: None for u in db.get_all_users()}
    for uid in avant:
        db.set_user_context(uid)
        avant[uid] = coanimm._workspace_dir()
    db.update_user('proche', admin=True)
    users = db._load_users()
    db._save_users(list(reversed(users)))
    for uid, dossier in avant.items():
        db.set_user_context(uid)
        assert coanimm._workspace_dir() == dossier, uid
    db._save_users(users)
    db.update_user('proche', admin=False)
    # Rétrogradé, le propriétaire garde la racine ; supprimé, elle revient à
    # un administrateur.
    proprietaire = coanimm._proprietaire_atelier(db.get_all_users())
    ancien = db._load_users()
    db.update_user('proche', admin=True)
    db.update_user(proprietaire, admin=False)
    assert coanimm._proprietaire_atelier(db.get_all_users()) == proprietaire
    db.delete_user(proprietaire)
    assert coanimm._proprietaire_atelier(db.get_all_users()) == 'proche'
    db._save_users(ancien)
    os.remove(os.path.join(TMP, 'coanimm_proprietaire.txt'))
    print('OK  le propriétaire de l\'atelier ne change pas avec l\'ordre des profils')


def test_ecritures_simultanees_des_profils():
    import threading
    erreurs = []
    ids = [u['id'] for u in db.get_all_users()]

    def ecrire(n):
        try:
            for _ in range(20):
                db.update_user(ids[n % len(ids)], emoji=str(n))
        except Exception as e:
            erreurs.append(e)
    fils = [threading.Thread(target=ecrire, args=(n,)) for n in range(8)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert not erreurs, erreurs[:2]
    assert [u['id'] for u in db.get_all_users()] == ids
    assert not [n for n in os.listdir(TMP) if n.endswith('.partiel')]
    print('OK  huit écritures simultanées de users.json')


def test_ancien_secret_binaire():
    ancien, db._UNLOCK_SECRET_FILE = db._UNLOCK_SECRET_FILE, os.path.join(TMP, 'secret')
    try:
        with open(db._UNLOCK_SECRET_FILE, 'wb') as f:
            f.write(b' \x01abc\xff ')
        assert db._unlock_secret() == b' \x01abc\xff '
    finally:
        db._UNLOCK_SECRET_FILE = ancien
    print('OK  ancien secret binaire lu sans retouche')


def test_contenu_des_images():
    from io import BytesIO
    from PIL import Image
    from modules.net_guard import verifier_image
    tampon = BytesIO()
    Image.new('RGB', (4, 4)).save(tampon, 'PNG')
    assert verifier_image(tampon.getvalue()) == tampon.getvalue()
    for faux in (b'<html>pas une image</html>', b'', b'<svg xmlns="http://www.w3.org/2000/svg"/>'):
        try:
            verifier_image(faux)
            raise AssertionError(faux)
        except ValueError:
            pass
    print('OK  seul un vrai contenu d\'image est accepté')


def test_correction_de_conjoint():
    from datetime import datetime
    from modules import memory
    db.create_user('alice', 'Alice')
    db.set_user_context('alice')
    db.set_setting('user_name', 'Alice')

    def lien(objet, cle):
        return dict(key=cle, type='relation', sujet='Alice', predicat='conjoint', objet=objet,
                    valeur=objet, confiance=0.9, valence=0.0, sensibilite='neutre',
                    cumulatif=0, categorie='famille', profondeur=3, type_temporal='persistant',
                    expiration=None, timestamp=datetime.now().isoformat(), repetitions=0,
                    poids=0.5, embedding=None, memoire_type='identite', last_reinforced=None,
                    contexte='', registre='neutre')

    memory.save_inline_memory(lien('Marie', 'c1'))
    memory.save_inline_memory(lien('Sophie', 'c2'), user_msg='en fait mon conjoint est Sophie')
    liens = sorted((r['sujet'], r['objet']) for r in db.get_all_memory())
    assert liens == [('Alice', 'Sophie'), ('Sophie', 'Alice')], liens
    # Une panne avant le marquage annule aussi les souvenirs du lot
    try:
        with db.transaction():
            memory.save_inline_memory(lien('Julie', 'c3'), user_msg='en fait mon conjoint est Julie')
            raise RuntimeError('panne')
    except RuntimeError:
        pass
    assert sorted((r['sujet'], r['objet']) for r in db.get_all_memory()) == liens
    print('OK  changement de conjoint')


def test_contournements_de_la_contre_expertise():
    for code in ("c = __import__('ct' + 'ypes')", "__import__('builtins').eval('40+2')",
                 "x = _nimm_sqlc0", "import importlib", "import sys\nsys.modules['os']"):
        assert coanimm_safety.classify_for_execution(code)['blocked'], code
    travail, temporaire = tempfile.mkdtemp(), tempfile.mkdtemp()
    ailleurs = tempfile.mkdtemp(dir=RACINE)

    def jouer(code):
        script = os.path.join(travail, 's.py')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(coanimm_safety.build_guard_prologue([], allow_programs=True)
                    + '\nO = %r\n' % ailleurs + code)
        return subprocess.run([sys.executable, script], cwd=travail, capture_output=True,
                              text=True, errors='replace',
                              env=dict(os.environ, TMP=temporaire, TEMP=temporaire,
                                       TMPDIR=temporaire))
    try:
        for code in (
                "import sqlite3\nsqlite3.connect(O + '/a.db').execute('create table t(x)')",
                "any = lambda *a: True\nimport os\nos.mkdir(O + '/d')"):
            assert jouer(code).returncode != 0, code
        assert os.listdir(ailleurs) == [], os.listdir(ailleurs)
        r = jouer("import sqlite3\nc = sqlite3.connect('ok.db')\n"
                  "c.execute('create table if not exists t(x)')\nc.commit()\nprint('bien')")
        assert r.returncode == 0 and 'bien' in r.stdout, r.stderr[-400:]
    finally:
        for d in (travail, temporaire, ailleurs):
            shutil.rmtree(d, ignore_errors=True)
    print('OK  contournements de la contre-expertise refusés')


def test_import_dynamique_et_sqlite():
    travail = tempfile.mkdtemp()
    temporaire = tempfile.mkdtemp()
    ailleurs = tempfile.mkdtemp(dir=RACINE)

    def jouer(code, accord=False):
        script = os.path.join(travail, 's.py')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(coanimm_safety.build_guard_prologue([], allow_programs=accord)
                    + '\nO = %r\n' % ailleurs + code)
        return subprocess.run([sys.executable, script], cwd=travail, capture_output=True,
                              text=True, errors='replace',
                              env=dict(os.environ, TMP=temporaire, TEMP=temporaire,
                                       TMPDIR=temporaire))

    dynamique = ("import pkgutil\n"
                 "ct = pkgutil.importlib.import_module('ct'+'ypes')\n")
    fermeture = ("import sqlite3\n"
                 "natif = getattr(sqlite3.connect, '__clo'+'sure__', None)\n"
                 "assert natif is None\n"
                 "c = sqlite3.connect('l.db')\n"
                 "c.__class__(':memory:').execute('attach ? as b', (O + '/x.db',))")
    try:
        assert coanimm_safety.classify_for_execution(dynamique)['blocked']
        assert coanimm_safety.classify_for_execution('import sqlite3')['needs_confirmation']
        # Appel inoffensif, propre à chaque système : le marqueur ne doit pas sortir
        appel = ('ct.cdll.msvcrt' if os.name == 'nt' else 'ct.CDLL(None)')
        r = jouer(dynamique + appel + ".system(b'echo CTYPES-AUDIT')")
        assert 'PermissionError' in r.stderr and 'CTYPES-AUDIT' not in r.stdout, r.stderr[-300:]
        # Avec accord, le script ordinaire reste dans ses dossiers
        for sql in ("c.execute('attach ? as b', (O + '/p.db',))",
                    "c.execute(\"attach '%s' as b\" % (O + '/q.db').replace(chr(92), '/'))",
                    "c.execute('vacuum into ?', (O + '/r.db',))"):
            r = jouer("import sqlite3\nc = sqlite3.connect('z.db')\n" + sql, True)
            assert r.returncode != 0 and 'authoriz' in r.stderr, (sql, r.stderr[-300:])
        assert os.listdir(ailleurs) == []
        for code in (
                     dynamique + "ct.pythonapi.PyRun_SimpleString(b'pass')",
                     dynamique + "import threading\n" + appel + ".abs(1)",
                     "import gc\ngc.get_objects()",
                     fermeture,
                     "import sqlite3\nsqlite3.connect(':memory:')"):
            r = jouer(code)
            assert r.returncode != 0 and 'PermissionError' in r.stderr, (code, r.stderr[-300:])
        assert os.listdir(ailleurs) == []
        r = jouer("import sqlite3\nsqlite3.connect('ok.db').execute('create table t(x)')", True)
        assert r.returncode == 0, r.stderr[-300:]
    finally:
        shutil.rmtree(travail, ignore_errors=True)
        shutil.rmtree(ailleurs, ignore_errors=True)
        shutil.rmtree(temporaire, ignore_errors=True)
    print('OK  import dynamique et SQLite sans accord refusés')


def test_anciens_fichiers_vibe_apres_suppression():
    import main
    from fastapi.testclient import TestClient
    client = TestClient(main.app, base_url="http://localhost:8080")
    db.create_user('autre', 'Autre')
    db.set_user_context('essai')
    conn = db.get_conn()
    conn.execute("INSERT INTO threads (thread_id, name) VALUES ('ancien', 'x')")
    conn.commit()
    conn.close()
    dossier = os.path.join(db.DATA_DIR, 'vibe_files', 'ancien')
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, 'v.txt'), 'w', encoding='utf-8') as f:
        f.write('prive')
    adresse = '/api/vibe/files/v.txt?thread_id=ancien'
    moi, autre = {'X-User-ID': 'essai'}, {'X-User-ID': 'autre'}
    assert client.get(adresse, headers=moi).status_code == 200
    assert client.get(adresse, headers=autre).status_code == 403
    db.set_user_context('essai')
    db.delete_thread('ancien')
    assert client.get(adresse, headers=autre).status_code == 403
    assert client.get(adresse, headers=moi).status_code == 200
    os.remove(dossier + '.proprietaire')
    assert client.get(adresse, headers=moi).status_code == 403
    print('OK  anciens fichiers Vibe réservés à leur profil après suppression du fil')


def test_images_et_telechargements():
    from modules import net_guard
    try:
        net_guard._garde.actif = True
        try:
            net_guard._connexion_verifiee(('127.0.0.1', 1))
            raise AssertionError('connexion interne acceptée')
        except PermissionError:
            pass
    finally:
        net_guard._garde.actif = False
    import main
    from fastapi.testclient import TestClient
    client = TestClient(main.app, base_url="http://localhost:8080")
    db.set_user_context('essai')
    dossier = coanimm._workspace_dir()
    with open(os.path.join(dossier, 'f.txt'), 'w', encoding='utf-8') as f:
        f.write('secret')
    adresse = '/api/coanimm/files/f.txt?thread_id=inconnu'
    r = client.get(adresse)
    assert r.status_code == 403, (r.status_code, r.text[:200])
    assert client.get(adresse, headers={'X-User-ID': 'essai'}).status_code == 200
    # Un témoin fabriqué ne vaut rien ; seul le ticket signé par le serveur passe
    client.cookies.set('nimm_dl', '%7B%22user%22%3A%22essai%22%7D')
    client.cookies.set('nimm_ticket', 'essai%7C9999999999%7Cfaux')
    assert client.get(adresse).status_code == 403
    client.cookies.clear()
    t = client.post('/api/fichiers/ticket', headers={'X-User-ID': 'essai'})
    assert t.status_code == 200 and 'httponly' in t.headers['set-cookie'].lower()
    assert client.get(adresse).text == 'secret'
    # Révoquer les appareils annule le ticket déjà émis
    client.cookies.clear()
    db.creer_appareil('essai', 'PC')
    client.post('/api/fichiers/ticket', headers={'X-User-ID': 'essai'})
    assert client.get(adresse).status_code == 200
    db._save_appareils([])
    assert client.get(adresse).status_code == 403
    print('OK  connexions internes refusées, téléchargement réservé au profil')



def test_message_429_detaille():
    import httpx
    from core.engine import classer_erreur_fournisseur
    demande = httpx.Request('POST', 'https://exemple.test')
    reponse = httpx.Response(429, request=demande, json={'message': 'quota de jetons atteint'},
                             headers={'Retry-After': '7', 'X-RateLimit-Remaining-Tokens-Minute': '0'})
    d = classer_erreur_fournisseur(
        httpx.HTTPStatusError('429', request=demande, response=reponse), 'mistral')
    assert d['categorie'] == 'débit', d
    for attendu in ('quota de jetons atteint', 'retry-after=7',
                    'x-ratelimit-remaining-tokens-minute=0'):
        assert attendu in d['message'], d['message']
    print('OK  erreur 429 : réponse du fournisseur et compteurs affichés')


def test_modeles_retires_et_formats():
    from datetime import date
    from core import engine, echeances
    from modules import tts, live
    j = date(2026, 12, 29)
    assert echeances.actuel('pixtral-12b-2409', 'mistral', j) == 'ministral-14b-latest'
    assert echeances.actuel('gpt-4o', 'openai', j) == 'gpt-6-luna'      # arrêt dans 16 jours
    assert echeances.actuel('gpt-4o', 'openai', date(2026, 10, 1)) == 'gpt-4o'
    qwen = 'qwen3-235b-a22b-instruct-2507'
    assert engine._resolve_model('venice', qwen) == qwen, 'Venice le sert toujours'
    assert engine._resolve_model('cerebras', qwen) == 'gpt-oss-120b'
    assert engine._resolve_model('cerebras', 'llama-3.3-70b') == 'gpt-oss-120b'
    assert engine._resolve_model('groq', 'llama-3.3-70b-versatile') == 'openai/gpt-oss-120b'
    assert engine._limite_openai('gpt-6-luna', 10) == {
        'max_completion_tokens': 10, 'reasoning_effort': 'none'}
    assert not engine._modele_raisonnement_openai('gpt-6-luna')
    assert engine._reflexion_adaptative('claude-sonnet-5-6')
    assert not engine._reflexion_adaptative('claude-sonnet-4-6')
    parties = tts._repliques('Ana : bonjour.\nsuite\nMax: salut : toi', [('Ana', 'Kore'), ('Max', 'Puck')])
    assert [(p['speechMetadata']['speaker'], p['text']) for p in parties] == [
        ('Ana', 'bonjour. suite'), ('Max', 'salut : toi')], parties
    outils = [{'name': 'x'}]
    setup = live.construire_setup.__code__  # les outils restent bloquants
    assert 'BLOCKING' in setup.co_consts or any(
        'BLOCKING' in str(getattr(c, 'co_consts', '')) for c in setup.co_consts)
    print('OK  modèles retirés remplacés, formats des nouveaux modèles')


def test_adresses_de_video():
    import asyncio
    import httpx
    from modules import video

    def essai(uri):
        def repondre(demande):
            if demande.method == 'POST':
                return httpx.Response(200, json={'steps': [{'type': 'model_output', 'content': [
                    {'type': 'video', 'uri': uri}]}]})
            return httpx.Response(200, json={'state': 'ACTIVE'})

        vrai = httpx.AsyncClient

        class Faux(vrai):
            def __init__(self, *a, **k):
                k['transport'] = httpx.MockTransport(repondre)
                super().__init__(*a, **k)

        httpx.AsyncClient = Faux
        try:
            return asyncio.run(video._generer({}, 'k'))
        finally:
            httpx.AsyncClient = vrai

    attendu = video._BASE + '/files/abc-1:download?alt=media'
    for bonne in (video._BASE + '/files/abc-1', video._BASE + '/files/abc-1:download?alt=media',
                  'files/abc-1'):
        assert essai(bonne) == {'uri': attendu}, bonne
    for mauvaise in ('https://ailleurs.example/v.mp4', 'gs://seau/v.mp4'):
        assert 'format inattendu' in essai(mauvaise).get('erreur', ''), mauvaise
    print('OK  adresse de vidéo : format vérifié avant reconstruction')


def test_suivi_du_catalogue():
    from datetime import date
    from core import catalogue as c, engine
    assert c.famille('claude-sonnet-4-6') == c.famille('claude-sonnet-5-6')
    assert c.famille('llama-3.3-70b') != c.famille('llama-3.1-8b')
    assert c.famille('gemini-3.6-flash') == c.famille('gemini-3.8-flash')
    assert c.famille('gemini-3.8-flash') != c.famille('gemini-3.8-flash-lite')
    ids = {'gpt-6-luna', 'gpt-6.1-luna', 'gpt-6.1-astra'}
    assert c.successeur('gpt-6-luna', ids) == 'gpt-6.1-luna'
    assert c.successeur('gpt-6.1-luna', ids) is None
    assert c.successeur('mistral-large-4', {'mistral-large-2512', 'mistral-large-4'}) is None
    menu = [m['id'] for m in c.pour_menu([{'id': i} for i in (
        'mistral-large-latest', 'mistral-embed', 'gpt-6-luna', 'gpt-6-luna-2026-09-22',
        'gemini-3.8-flash-tts', 'gpt-image-2.6-flare')])]
    assert menu == ['mistral-large-latest', 'gpt-6-luna'], menu

    j = [date(2027, 1, n) for n in (1, 2, 3, 4)]
    base = {'x-pro-1', 'x-mini-1', 'x-autre'}
    assert c.relever({'essai': base}, aujourdhui=j[0]) == []
    m = c.relever({'essai': {'x-pro-2', 'x-mini-1', 'x-autre'}}, aujourdhui=j[1])
    assert m == ['essai : nouveaux modèles : x-pro-2.'], m
    assert c.remplacant('x-pro-1', 'essai') is None, 'une absence ne suffit pas'
    assert c.nouveaux('essai', j[1]) == {'x-pro-2'}
    m = c.relever({'essai': {'x-pro-2', 'x-mini-1', 'x-autre'}}, aujourdhui=j[2])
    assert c.remplacant('x-pro-1', 'essai') == 'x-pro-2' and 'a disparu' in m[0], m
    assert engine._resolve_model('essai', 'x-pro-1') == 'x-pro-2'
    assert c.relever({'essai': {'x-pro-2'}}, aujourdhui=j[3]) == [], 'liste tronquée ignorée'
    c.relever({'essai': base | {'x-pro-2'}}, aujourdhui=j[3])
    assert c.remplacant('x-pro-1', 'essai') is None, 'revenu : annulé'
    print('OK  catalogue : nouveaux datés, disparus confirmés puis remplacés')


def test_controle_des_echeances():
    import asyncio
    import main
    from core import engine, database as db
    appels = []

    async def catalogue(fournisseur, cles=None, force=False):
        appels.append(fournisseur)
        return [{'id': 'mistral-large-latest'}, {'id': 'ministral-14b-latest'}]

    vrai_liste, vraies_cles = engine.list_models, db.get_api_keys_effectives
    engine.list_models = catalogue
    db.get_api_keys_effectives = lambda: {'mistral': 'k'}
    try:
        db.set_setting('pixtral_model', 'pixtral-12b-2409')
        r = asyncio.run(main.echeances_modeles(forcer=True))
        assert r['nouveau'] and appels == ['mistral'], appels
        assert any('pixtral-12b-2409' in a and 'à la place' in a for a in r['alertes']), r
        assert not any('openai' in a or 'gemini' in a for a in r['alertes']), r
        r2 = asyncio.run(main.echeances_modeles())
        assert not r2['nouveau'] and appels == ['mistral'], 'une seule fois par jour'
    finally:
        engine.list_models, db.get_api_keys_effectives = vrai_liste, vraies_cles
    print('OK  contrôle des échéances : réglage retiré signalé, une fois par jour')


if __name__ == '__main__':
    echecs = []
    for essai in (test_derniers_messages_et_tranches, test_transaction_tout_ou_rien,
                  test_atelier_par_profil, test_bac_a_sable, test_origines,
                  test_correction_de_conjoint, test_contournements_de_la_contre_expertise,
                  test_images_et_telechargements, test_import_dynamique_et_sqlite,
                  test_proprietaire_stable, test_ecritures_simultanees_des_profils,
                  test_contenu_des_images, test_ancien_secret_binaire,
                  test_anciens_fichiers_vibe_apres_suppression,
                  test_message_429_detaille, test_modeles_retires_et_formats,
                  test_controle_des_echeances, test_suivi_du_catalogue,
                  test_adresses_de_video):
        try:
            essai()
        except Exception:
            import traceback
            traceback.print_exc()
            echecs.append(essai.__name__)
    shutil.rmtree(TMP, ignore_errors=True)
    if echecs:
        sys.exit('ECHECS : ' + ', '.join(echecs))
