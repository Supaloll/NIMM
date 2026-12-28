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
    print('OK  seule la page de NIMM est acceptée')


if __name__ == '__main__':
    for essai in (test_derniers_messages_et_tranches, test_transaction_tout_ou_rien,
                  test_atelier_par_profil, test_bac_a_sable, test_origines):
        essai()
    shutil.rmtree(TMP, ignore_errors=True)
