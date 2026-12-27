# -*- coding: utf-8 -*-
"""Corrections de l'audit du 24/12 : secrets, clés globales chiffrées,
conversation vocale, identifiants de profil, compte des anomalies."""
import json
import os
import sys
import tempfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

import core.database as db
import modules.coanimm_safety as S


def test_secrets_fermes():
    data = os.path.join(RACINE, 'data')
    for nom in ('nimm_global.json', 'nimm_global.json.bak', 'appareils.json',
                'users.json', os.path.join('sauvegardes', 'nimm_a_1.db')):
        assert S.is_nimm_secret(os.path.join(data, nom)), nom
    assert S.is_nimm_secret(os.path.join(RACINE, '.env'))
    assert not S.is_nimm_secret(os.path.join(data, 'mood_prompts.json'))
    # Les fichiers de travail d'un script, sous data/, restent utilisables
    for nom in ('users.json', '.env'):
        assert not S.is_nimm_secret(os.path.join(data, 'coanimm', nom)), nom
    # Le gabarit injecté dans les scripts applique la même règle
    code = S._GUARD_TEMPLATE
    debut = code.index('def _nimm_secret(path):')
    fin = code.index('def _nimm_deny_secret')
    espace = {'_nimm_os': os, '_NIMM_DATA': os.path.normcase(os.path.realpath(data)),
              '_nimm_real': os.path.realpath}
    exec(code[debut:fin], espace)
    for chemin in (os.path.join(data, 'nimm_global.json'), os.path.join(RACINE, '.env'),
                   os.path.join(data, 'appareils.json'), os.path.join(data, 'mood_prompts.json')):
        assert espace['_nimm_secret'](chemin) == S.is_nimm_secret(chemin), chemin
    print('OK  fichiers secrets fermés (outil et scripts)')


def test_script_ne_contourne_pas_par_une_autre_ouverture():
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        cible = os.path.join(tmp, 'nimm_global.json')
        open(cible, 'w').write('SECRET')
        ancien = S._NIMM_DATA_DIR
        S._NIMM_DATA_DIR = os.path.realpath(tmp)
        try:
            garde = S.build_guard_prologue([])
        finally:
            S._NIMM_DATA_DIR = ancien
        for code in ('import _io; print(_io.open(%r).read())' % cible,
                     'import io; print(io.FileIO(%r).read())' % cible):
            r = subprocess.run([sys.executable, '-c', garde + code],
                               capture_output=True, text=True, timeout=30)
            assert r.returncode != 0 and 'SECRET' not in r.stdout, r.stdout
    print('OK  autres façons d\'ouvrir un fichier : bloquées aussi')


def test_cles_globales_chiffrees():
    ancien = (db._API_KEYS_GLOBAL_FILE, db._API_KEYS_KEYFILE)
    with tempfile.TemporaryDirectory() as tmp:
        db._API_KEYS_GLOBAL_FILE = os.path.join(tmp, 'nimm_global.json')
        db._API_KEYS_KEYFILE = os.path.join(tmp, '.nimm_api_keyfile')
        try:
            with open(db._API_KEYS_GLOBAL_FILE, 'w', encoding='utf-8') as f:
                json.dump({'api_keys': {'mistral': 'ancienne-en-clair'},
                           'routing': {'chat': 'mistral'}}, f)
            assert db._cles_globales() == {'mistral': 'ancienne-en-clair'}
            db.enregistrer_cles_globales({'gemini': 'nouvelle'})
            brut = open(db._API_KEYS_GLOBAL_FILE, encoding='utf-8').read()
            assert 'ancienne-en-clair' not in brut and 'nouvelle' not in brut
            assert db._cles_globales() == {'mistral': 'ancienne-en-clair',
                                           'gemini': 'nouvelle'}
            assert db.get_politique_routing() == {'chat': 'mistral'}
        finally:
            db._API_KEYS_GLOBAL_FILE, db._API_KEYS_KEYFILE = ancien
    print('OK  clés globales chiffrées, anciennes clés reprises')


def test_cles_lues_pendant_une_ecriture():
    """Un lecteur voit l'ancien contenu ou le nouveau, jamais autre chose.

    Sous Windows, `os.replace` n'est pas atomique pour un lecteur : ouvrir le
    fichier pile pendant son remplacement lève PermissionError. La lecture
    réessaie (comme l'écriture) ; un vide reste toléré sous Windows seulement.
    Une valeur fausse, elle, est une faute partout.
    """
    import threading
    ancien = (db._API_KEYS_GLOBAL_FILE, db._API_KEYS_KEYFILE)
    with tempfile.TemporaryDirectory() as tmp:
        db._API_KEYS_GLOBAL_FILE = os.path.join(tmp, 'nimm_global.json')
        db._API_KEYS_KEYFILE = os.path.join(tmp, '.nimm_api_keyfile')
        try:
            db.enregistrer_cles_globales({'mistral': 'stable'})
            fautes = []
            vides = []

            def lire():
                for _ in range(300):
                    vues = db._cles_globales()
                    if 'mistral' not in vues:
                        vides.append(1)      # fichier en cours de remplacement
                    elif vues.get('mistral') != 'stable':
                        fautes.append(1)     # valeur fausse : interdit partout

            def ecrire():
                for i in range(300):
                    db.enregistrer_cles_globales({'gemini': 'g%d' % i})

            fils = [threading.Thread(target=f) for f in (lire, lire, ecrire)]
            [f.start() for f in fils]
            [f.join() for f in fils]
            assert not fautes, len(fautes)
            if os.name != 'nt':
                assert not vides, len(vides)
            assert sorted(os.listdir(tmp)) == ['.nimm_api_keyfile', 'nimm_global.json']
            # Le fichier reste entier et relisible après la rafale d'écritures
            assert db._cles_globales().get('mistral') == 'stable'
        finally:
            db._API_KEYS_GLOBAL_FILE, db._API_KEYS_KEYFILE = ancien
    print('OK  clés lisibles pendant une écriture (vides tolérés sous Windows : '
          + str(len(vides)) + ')')


def test_routes_et_outils_refusent_les_secrets():
    from fastapi.testclient import TestClient
    import main
    import modules.coanimm_ops as O
    client = TestClient(main.app, base_url='http://localhost:8080')
    with tempfile.TemporaryDirectory() as tmp:
        cible = os.path.join(tmp, 'nimm_global.json')
        open(cible, 'w').write('SECRET')
        ancien = S._NIMM_DATA_DIR
        S._NIMM_DATA_DIR = os.path.realpath(tmp)
        try:
            for route, corps in (('read_table', {'path': cible}),
                                 ('extract_text', {'path': ' "%s" ' % cible}),
                                 ('merge_pdf', {'paths': [cible]})):
                r = client.post('/api/coanimm/' + route, json=corps)
                assert r.status_code == 403 and 'SECRET' not in r.text, (route, r.text)
            for sortie in (O.op_extract_text(cible), O.op_delete(cible, [tmp]),
                           O.op_rename(cible, 'x', [tmp]), O.op_move(cible, tmp, [tmp])):
                assert 'protégé' in sortie, sortie
            assert os.path.exists(cible)
        finally:
            S._NIMM_DATA_DIR = ancien
    r = client.patch('/api/images/1', json={'filename': '../nimm_global.json'})
    assert r.status_code == 400, r.status_code
    print('OK  routes et outils : secrets refusés, images confinées')


def test_identifiants_de_profil():
    for mauvais in ('', '../x', 'a/b', 'a\\b', 'c:d'):
        try:
            db.create_user(mauvais, 'x')
        except ValueError:
            continue
        raise AssertionError(mauvais)
    print('OK  identifiants de profil dangereux refusés')


def test_conversation_vocale_origine():
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect
    import main
    client = TestClient(main.app, base_url='http://localhost:8080')
    try:
        with client.websocket_connect('ws://localhost:8080/api/live/ws', headers={
                'host': 'localhost:8080', 'origin': 'https://site-quelconque.example'}):
            raise AssertionError('connexion étrangère acceptée')
    except WebSocketDisconnect as e:
        assert e.code == 1008, e.code
    try:
        with client.websocket_connect('/api/live/ws', headers={
                'host': 'localhost:8080', 'origin': 'null'}):
            raise AssertionError('origine null acceptée')
    except WebSocketDisconnect as e:
        assert e.code == 1008, e.code
    r = client.post('/api/users', json={}, headers={'origin': 'null'})
    assert r.status_code == 403, r.status_code
    # La page de NIMM, locale ou Tailscale, reste acceptée
    for hote, origine in (('localhost:8080', 'http://localhost:8080'),
                          ('pc.exemple.ts.net', 'https://pc.exemple.ts.net')):
        with client.websocket_connect('/api/live/ws',
                                      headers={'host': hote, 'origin': origine}) as ws:
            ws.close()
    print('OK  conversation vocale : page étrangère refusée')


def test_compte_des_anomalies():
    source = open(os.path.join(RACINE, 'core', 'hub.py'), 'rb').read()
    assert b'\x08' not in source
    print('OK  plus de caractère de retour arrière dans hub.py')


if __name__ == '__main__':
    for nom, fonction in list(globals().items()):
        if nom.startswith('test_'):
            fonction()
    print('TOUS LES TESTS PASSENT')
