# -*- coding: utf-8 -*-
"""Verrouille les corrections de l'audit du 28/12/2026 (hors-ligne)."""
import os
import sys
import shutil
import subprocess
import tempfile

sys.stdout.reconfigure(encoding='utf-8')
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

import core.database as db

TMP = tempfile.mkdtemp()
db.DATA_DIR = TMP
db._USERS_FILE = os.path.join(TMP, 'users.json')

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
    ailleurs = tempfile.mkdtemp(dir=RACINE)

    def jouer(code, accord=False):
        script = os.path.join(travail, 's.py')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(coanimm_safety.build_guard_prologue([], allow_programs=accord)
                    + '\nO = %r\n' % ailleurs + code)
        return subprocess.run([sys.executable, script], cwd=travail, capture_output=True,
                              text=True, errors='replace')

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
        for code in (dynamique + "ct.CDLL(None)",
                     dynamique + "ct.pythonapi.PyRun_SimpleString(b'pass')",
                     dynamique + "import threading\nct.CDLL(None).abs(1)",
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
    print('OK  import dynamique et SQLite sans accord refusés')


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
    print('OK  connexions internes refusées, téléchargement réservé au profil')


if __name__ == '__main__':
    for essai in (test_derniers_messages_et_tranches, test_transaction_tout_ou_rien,
                  test_atelier_par_profil, test_bac_a_sable, test_origines,
                  test_correction_de_conjoint, test_contournements_de_la_contre_expertise,
                  test_images_et_telechargements, test_import_dynamique_et_sqlite,
                  test_proprietaire_stable, test_ecritures_simultanees_des_profils,
                  test_contenu_des_images):
        essai()
    shutil.rmtree(TMP, ignore_errors=True)
