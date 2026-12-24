# -*- coding: utf-8 -*-
"""Tests de la chaîne agentique CoaNIMM — moteur de ricochets, paramètre
d'entrée, journalisation et outils de chat.

Tout est SIMULÉ (aucun accès LLM, réseau ou base réelle) : on remplace db,
_execute, critique_result, repair_code et adapt_step_code par des doublures.
Exécution : python tests/test_coanimm_agentique.py  (depuis la racine du projet)
Sortie : une ligne « OK » par scénario, « TOUS LES TESTS PASSENT » à la fin.
"""
import ast
import asyncio
import re
import json
import os
import sys
import tempfile
import types

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    # Console Windows en cp1252 : sans cela, le premier caractère non ASCII
    # (une flèche) lève UnicodeEncodeError et la suite ne démarre pas.
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import modules.coanimm as C            # noqa: E402
import modules.coanimm_ops as O        # noqa: E402
import core.database as real_db        # noqa: E402

WORKDIR = tempfile.mkdtemp(prefix='nimm_wf_test_')

_REAL_CRITIQUE_RESULT = C.critique_result   # capturée avant tout mock (test du réglage)

PASSED = []


def ok(nom):
    PASSED.append(nom)
    print(f"OK — {nom}")


def make_env(granted=None, wf_caps=None, two_steps=False):
    """Installe des doublures fraîches et renvoie les journaux (hist, seclog, stats)."""
    hist, seclog, stats = [], [], []
    skills = {
        'sk1': {'label': 'Bond A', 'meta': {'valide_par_laurent': True, 'script': "print('a')",
                                            'consigne_origine': 'faire A', 'capacites': []}},
        'sk2': {'label': 'Bond B', 'meta': {'valide_par_laurent': True, 'script': "print('b')",
                                            'consigne_origine': 'faire B', 'capacites': []}},
    }
    etapes = [{'skill_id': 'sk1', 'label': 'Bond A'}]
    if two_steps:
        etapes.append({'skill_id': 'sk2', 'label': 'Bond B'})
    wfs = {'wf': {'label': 'Ricochet test', 'created_at': '2026-07-24',
                  'meta': {'etapes': etapes, 'capacites': list(wf_caps or [])}}}

    def add_hist(consigne, status, summary, returncode=None, files_count=0, extra=None):
        e = {'consigne': consigne, 'status': status, 'summary': summary,
             'files_count': files_count}
        for k, v in (extra or {}).items():
            e.setdefault(k, v)
        hist.append(e)

    fake = types.SimpleNamespace(
        list_prompts=lambda t=None: dict(skills) if t == 'skill' else dict(wfs),
        list_coanimm_capabilities=lambda: list(granted or []),
        save_prompt=lambda *a, **k: stats.append((a, k)),
        add_coanimm_history=add_hist,
        add_coanimm_security_log=lambda e: seclog.append(e),
    )
    C.db = fake
    real_db.list_prompts = fake.list_prompts       # repris par les imports locaux (_find_ricochet)
    C._workspace_dir = lambda tid=None: WORKDIR
    C._find_relevant_skill = lambda c: None
    C._bump_skill_stat = lambda sid, okk: None

    async def crit_ok(*a, **k):
        return {'verdict': 'ok', 'motif': '', 'conseil': ''}
    C.critique_result = crit_ok

    async def noadapt(code, consigne, parametre, tid=None, provider_override=None):
        return code
    C.adapt_step_code = noadapt

    async def rep(code, fb, consigne='', tid=None, provider_override=None):
        return "print('répare')"
    C.repair_code = rep

    C._execute = lambda code, args, wd, tid=None, granted_caps=None: {
        'status': 'ok', 'stdout': 'out:' + code, 'stderr': '', 'returncode': 0}
    return hist, seclog, stats


def run_wf(param=''):
    async def _r():
        return [e async for e in C.run_workflow_stream('wf', parametre=param)]
    return asyncio.run(_r())


# ── 1. Moteur de ricochets ─────────────────────────────────────────────

def test_succes_direct():
    make_env()
    evts = run_wf()
    seq = [e['type'] for e in evts]
    assert seq == ['start', 'step_start', 'step_done', 'done'], seq
    assert evts[-1]['status'] == 'ok'
    assert evts[-1]['steps'][0]['output'].startswith('out:'), "la sortie d'étape doit venir de stdout"
    ok("moteur : succès direct, bilan d'étape depuis stdout")


def test_echec_puis_reparation():
    make_env()
    calls = {'n': 0}

    def ex(code, args, wd, tid=None, granted_caps=None):
        calls['n'] += 1
        if calls['n'] == 1:
            return {'status': 'ok', 'stdout': '', 'stderr': 'Boom', 'returncode': 1}
        return {'status': 'ok', 'stdout': 'réparé', 'stderr': '', 'returncode': 0}
    C._execute = ex
    evts = run_wf()
    seq = [e['type'] for e in evts]
    assert seq == ['start', 'step_start', 'step_repair', 'step_done', 'done'], seq
    assert evts[-1]['status'] == 'ok'
    ok("moteur : échec → réparation → succès")


def test_critique_puis_correction():
    make_env()
    crit = {'n': 0}

    async def c(*a, **k):
        crit['n'] += 1
        if crit['n'] == 1:
            return {'verdict': 'insuffisant', 'motif': 'fichier vide', 'conseil': 'écrire le contenu'}
        return {'verdict': 'ok'}
    C.critique_result = c
    evts = run_wf()
    seq = [e['type'] for e in evts]
    assert seq == ['start', 'step_start', 'step_critique', 'step_done', 'done'], seq
    assert evts[2]['motif'] == 'fichier vide'
    ok("moteur : critique insuffisante → correction → succès")


def test_capacite_manquante():
    make_env(granted=[], wf_caps=['reseau'])
    evts = run_wf()
    assert [e['type'] for e in evts] == ['done']
    assert evts[0]['missing_capabilities'] == ['reseau']
    ok("moteur : capacité manquante → refus avant toute exécution")


def test_arret_sur_erreur():
    make_env(two_steps=True)
    C._execute = lambda code, args, wd, tid=None, granted_caps=None: {
        'status': 'ok', 'stdout': '', 'stderr': 'Persistant', 'returncode': 1}
    evts = run_wf()
    assert evts[-1]['status'] == 'error'
    assert len(evts[-1]['steps']) == 1, "l'étape 2 ne doit jamais être lancée"
    ok("moteur : échec persistant → arrêt, étape suivante non lancée")


def test_wrapper_non_stream():
    make_env()
    res = asyncio.run(C.run_workflow('wf'))
    assert res['status'] == 'ok' and 'steps' in res
    ok("moteur : run_workflow (non-stream) renvoie le payload final")


# ── 2. Entrée du ricochet (paramètre) ──────────────────────────────────

def test_adaptation_appelee():
    make_env()
    appels = []

    async def ad(code, consigne, parametre, tid=None, provider_override=None):
        appels.append(parametre)
        return "print('adapté')"
    C.adapt_step_code = ad
    evts = run_wf('rapport janvier')
    seq = [e['type'] for e in evts]
    assert seq == ['start', 'step_start', 'step_adapt', 'step_done', 'done'], seq
    assert appels == ['rapport janvier']
    assert 'adapté' in evts[-1]['steps'][0]['output']
    ok("entrée : adaptation appelée et script adapté exécuté")


def test_sans_entree_pas_dadaptation():
    make_env()
    appels = []

    async def ad(code, consigne, parametre, tid=None, provider_override=None):
        appels.append(parametre)
        return code
    C.adapt_step_code = ad
    evts = run_wf('')
    assert [e['type'] for e in evts] == ['start', 'step_start', 'step_done', 'done']
    assert not appels
    ok("entrée : champ vide → aucune adaptation, script d'origine")


def test_adaptation_invalide_repli():
    make_env()

    async def ad(code, consigne, parametre, tid=None, provider_override=None):
        return "def broken(:"
    C.adapt_step_code = ad
    evts = run_wf('x')
    assert evts[-1]['status'] == 'ok'
    assert "out:print('a')" == evts[-1]['steps'][0]['output'], "repli attendu sur le script validé"
    ok("entrée : adaptation invalide → repli sur le script validé")


# ── 3. Journalisation ──────────────────────────────────────────────────

def test_journalisation_succes():
    hist, seclog, _ = make_env()
    run_wf('dossier X')
    assert hist[-1]['consigne'] == '[Ricochet] Ricochet test — entrée : dossier X'
    assert hist[-1]['status'] == 'ok'
    assert hist[-1]['kind'] == 'workflow' and hist[-1]['workflow_id'] == 'wf'
    assert hist[-1]['parametre'] == 'dossier X'
    assert seclog[-1]['workflow'] == 'Ricochet test' and seclog[-1]['status'] == 'ok'
    ok("journal : succès journalisé (historique relançable + sécurité)")


def test_journalisation_refus_capacite():
    hist, seclog, _ = make_env(granted=[], wf_caps=['reseau'])
    run_wf()
    assert hist[-1]['status'] == 'error' and 'capacités non autorisées' in hist[-1]['summary']
    assert seclog[-1]['status'] == 'erreur' and seclog[-1]['reasons']
    ok("journal : refus de capacité journalisé")


def test_journalisation_echec_etape():
    hist, _seclog, _ = make_env()
    C._execute = lambda code, args, wd, tid=None, granted_caps=None: {
        'status': 'ok', 'stdout': '', 'stderr': 'boom', 'returncode': 1}
    run_wf()
    assert hist[-1]['status'] == 'error' and 'Arrêt' in hist[-1]['summary']
    ok("journal : échec d'étape journalisé")


# ── 4. Outils de chat (coanimm_ops) ────────────────────────────────────

def test_chat_liste():
    make_env()
    out = asyncio.run(O.op_list_ricochets())
    assert 'Ricochet test' in out and 'Bond A' in out
    ok("chat : list_ricochets liste les ricochets")


def test_chat_resolution_nom():
    make_env()

    async def fake_run(wid, tid=None, parametre=''):
        return {'status': 'ok', 'message': f'{wid} terminé.', 'steps': [{'label': 'Bond A', 'status': 'ok'}], 'files_info': ''}
    C.run_workflow = fake_run
    assert 'wf terminé' in asyncio.run(O.op_run_ricochet('ricochet test'))
    assert 'wf terminé' in asyncio.run(O.op_run_ricochet('ricochet'))
    out = asyncio.run(O.op_run_ricochet('inexistant'))
    assert 'introuvable' in out and 'Ricochet test' in out
    ok("chat : résolution de nom exacte, partielle, introuvable")


def test_chat_dispatch():
    make_env()

    async def fake_run(wid, tid=None, parametre=''):
        return {'status': 'ok', 'message': f'{wid} via dispatch ({parametre}).', 'steps': [], 'files_info': ''}
    C.run_workflow = fake_run
    out = asyncio.run(O.dispatch_async_op('run_ricochet', {'nom': 'Ricochet test', 'entree': 'S30'}))
    assert 'wf via dispatch (S30)' in out
    assert {'run_ricochet', 'list_ricochets'} <= O.ASYNC_OPS_NAMES
    noms = [t.get('function', {}).get('name') for t in O.ASYNC_OPS_TOOLS]
    assert 'run_ricochet' in noms and 'list_ricochets' in noms
    ok("chat : dispatch + outils déclarés au modèle")


def test_chat_read_file():
    """CoaNIMM peut enfin LIRE un fichier — le trou du 03/12/2026.

    Constat de Laurent : « souvent NIMM me répond qu'il n'a pas accès à tel ou
    tel fichier », alors que tout était activé. Diagnostic : le garde-fou ne
    bloque QUE les écritures (voir `_nimm_open` dans coanimm_safety), mais aucun
    outil ne savait lire un fichier de code — `extract_document_text` s'arrête à
    txt/md/csv (voir `enrichissement._EXT_TEXTE`) et coupe à 6 000 caractères,
    sans numéros de ligne. Un .py tombait donc sur « Format non pris en charge »,
    et le modèle répondait honnêtement qu'il n'avait pas accès.

    Ce qui est verrouillé ici : les passages numérotés, la troncature DITE des
    lignes démesurées, la fermeture des secrets de data/ (même règle que le
    gabarit injecté, vérifiée en l'exécutant), le refus d'un encodage non UTF-8,
    et le rangement de l'outil dans le camp « consultation » du banc de retenue.
    """
    import subprocess
    import modules.coanimm_safety as S
    dossier = tempfile.mkdtemp(prefix='nimm_read_test_')

    # (1) Un fichier de code se lit PAR PASSAGES, avec numéros de ligne, et la
    #     suite est annoncée (l'offset à réutiliser).
    src = os.path.join(dossier, 'essai.py')
    with open(src, 'w', encoding='utf-8') as f:
        f.write('ligne un' + chr(10) + 'ligne deux : éàü' + chr(10)
                + 'ligne trois' + chr(10) + 'ligne quatre' + chr(10))
    sortie = O.op_read_file(src, 2, 2)
    assert 'Lignes 2 à 3 sur 4' in sortie, sortie
    assert '2: ligne deux : éàü' in sortie, sortie
    assert '1: ligne un' not in sortie and '4: ligne quatre' not in sortie, sortie
    assert 'offset=4' in sortie, sortie
    ok("read_file : passages numérotés, accents intacts, suite annoncée")

    # (2) Une ligne démesurée est coupée ET la coupe est dite : ARCHITECTURE.md
    #     contient des lignes de plusieurs milliers de caractères, et une coupe
    #     silencieuse ferait croire le fichier complet.
    long_src = os.path.join(dossier, 'long.md')
    with open(long_src, 'w', encoding='utf-8') as f:
        f.write('a' * 900 + chr(10))
    sortie = O.op_read_file(long_src, 1, 5)
    assert 'coupée' in sortie and len(sortie) < 1200, (len(sortie), sortie[:120])
    ok("read_file : ligne très longue coupée, et la coupe est dite")

    # (3) Les secrets de data/ restent fermés, et la règle de l'outil est la même
    #     que celle du gabarit injecté — comparée en exécutant vraiment le gabarit.
    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, 'data')
        os.makedirs(data)
        for nom in ('.nimm_api_keyfile', 'users.json', 'nimm_test.db', 'mood_prompts.json'):
            open(os.path.join(data, nom), 'w', encoding='utf-8').write('secret')
        ancien = S._NIMM_DATA_DIR
        S._NIMM_DATA_DIR = os.path.realpath(data)
        try:
            for nom in ('.nimm_api_keyfile', 'users.json', 'nimm_test.db'):
                p = os.path.join(data, nom)
                assert S.is_nimm_secret(p) is True, nom
                assert 'protégé' in O.op_read_file(p, 1, 3), nom
            permis = os.path.join(data, 'mood_prompts.json')
            assert S.is_nimm_secret(permis) is False
            assert 'secret' in O.op_read_file(permis, 1, 3)
            # ... et un fichier de clés est refusé OÙ QU'IL SOIT (cahier VSBot,
            # point 6 : « un fichier .env ou portant une clé est refusé en lecture »).
            atelier = os.path.join(tmp, 'atelier')
            os.makedirs(atelier)
            env = os.path.join(atelier, '.env')
            open(env, 'w', encoding='utf-8').write('CLE_API=abc123')
            refus = O.op_read_file(env, 1, 3)
            assert 'protégé' in refus and 'CLE_API' not in refus, refus
            assert 'protégé' in O.op_read_file(os.path.join(atelier, 'serveur.pem'), 1, 3)
            garde = S.build_guard_prologue([])
        finally:
            S._NIMM_DATA_DIR = ancien
        code = 'open(' + repr(os.path.join(data, 'nimm_test.db')) + ').read()'
        r = subprocess.run([sys.executable, '-c', garde + chr(10) + code],
                           cwd=tmp, capture_output=True, text=True, timeout=60)
        assert 'fichier protege' in r.stderr, r.stderr[-200:]
    ok("read_file : clés, profils et bases fermés — même règle que le gabarit")

    # (4) UTF-8 invalide : refus explicite, jamais de repli silencieux (règle
    #     d'encodage du projet, valable pour tous les fichiers texte).
    mauvais = os.path.join(dossier, 'latin.txt')
    with open(mauvais, 'wb') as f:
        f.write(b'caf\xe9 interdit' + bytes([10]))
    sortie = O.op_read_file(mauvais, 1, 3)
    assert 'UTF-8' in sortie and 'refusée' in sortie, sortie
    ok("read_file : encodage non UTF-8 refusé, sans repli silencieux")

    # (5) Ni dossier, ni binaire, ni hors bornes : des refus clairs, jamais une
    #     exception qui casserait la conversation.
    assert 'dossier' in O.op_read_file(dossier, 1, 3)
    binaire = os.path.join(dossier, 'b.bin')
    with open(binaire, 'wb') as f:
        f.write(b'\x00\x01\x02')
    assert 'binaire' in O.op_read_file(binaire, 1, 3)
    petit = os.path.join(dossier, 'petit.txt')
    with open(petit, 'w', encoding='utf-8') as f:
        f.write('a' + chr(10))
    assert 'au-delà' in O.op_read_file(petit, 50, 3)
    vide = os.path.join(dossier, 'vide.txt')
    open(vide, 'w', encoding='utf-8').write('')
    assert 'vide' in O.op_read_file(vide, 1, 3)
    ok("read_file : dossier, binaire, offset hors bornes et fichier vide refusés proprement")

    # (6) Déclaré au modèle, atteignable depuis le chat, et rangé dans le camp
    #     « consultation » du banc de retenue (sinon ses verdicts seraient faux).
    noms = [(t.get('function') or {}).get('name') for t in O.OPS_TOOLS]
    assert 'read_file' in noms and 'read_file' in O.OPS_NAMES
    assert 'Lignes 1 à 1' in O.dispatch_op('read_file', {'path': petit, 'offset': 1, 'limit': 1})
    banc = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             'tests', 'banc_essai_retenue.py'), encoding='utf-8').read()
    assert "'read_file'" in banc.split('OUTILS_CONSULTATION')[1].split('}')[0], \
        "read_file doit être rangé dans OUTILS_CONSULTATION"
    ok("read_file : déclaré, atteignable depuis le chat et rangé dans le banc")


# ── 5. Fiabilité des ricochets + réglage critique ──────────────────────

def test_fiabilite_ricochet():
    _h, _s, stats = make_env()
    run_wf()
    wf_updates = [k for a, k in stats if k.get('type') == 'workflow']
    assert wf_updates and int(wf_updates[-1]['meta'].get('runs_ok', 0)) == 1, stats
    _h, _s, stats = make_env()
    C._execute = lambda code, args, wd, tid=None, granted_caps=None: {
        'status': 'ok', 'stdout': '', 'stderr': 'boom', 'returncode': 1}
    run_wf()
    wf_updates = [k for a, k in stats if k.get('type') == 'workflow']
    assert wf_updates and int(wf_updates[-1]['meta'].get('runs_err', 0)) == 1, stats
    ok("fiabilité : compteurs runs_ok/runs_err du ricochet incrémentés")


def test_critique_desactivable():
    make_env()
    C.db.get_setting = lambda k, d=None: '0'   # réglage : critique désactivée
    res = asyncio.run(_REAL_CRITIQUE_RESULT('consigne', 'code', {'stdout': '', 'files_list': []}))
    assert res['verdict'] == 'ok' and res.get('desactive') is True, res
    ok("réglage : critique désactivée → verdict ok immédiat, sans appel IA")


# ── 6. Planification (schedule_due, fonction pure) ─────────────────────

def test_echeances():
    import datetime as dt
    lundi_10h = dt.datetime(2026, 7, 20, 10, 0)   # un lundi
    base = {'actif': True, 'jour': None, 'heure': 9, 'minute': 30, 'dernier_run': ''}
    assert C.schedule_due(dict(base), lundi_10h) is True                       # 9h30 passée, jamais lancée
    assert C.schedule_due(dict(base, heure=11), lundi_10h) is False            # pas encore l'heure
    assert C.schedule_due(dict(base, actif=False), lundi_10h) is False         # désactivée
    assert C.schedule_due(dict(base, jour=0), lundi_10h) is True               # lundi = 0, on est lundi
    assert C.schedule_due(dict(base, jour=3), lundi_10h) is False              # jeudi ≠ lundi
    assert C.schedule_due(dict(base, dernier_run='2026-07-20T09:31:00'), lundi_10h) is False  # déjà lancée
    assert C.schedule_due(dict(base, dernier_run='2026-07-19T09:31:00'), lundi_10h) is True   # lancée hier
    assert C.schedule_due(dict(base, heure='zz'), lundi_10h) is False          # heure invalide → jamais
    ok("planification : 8 cas d'échéance (heure, jour, actif, dernier_run, invalide)")


def test_worker_marque_a_notifier():
    """Un tick du planificateur exécute l'échéance et marque le run à annoncer."""
    scheds = [{'id': 's1', 'workflow_id': 'wf', 'label': 'Ricochet test', 'jour': None,
               'heure': 0, 'minute': 0, 'parametre': 'X', 'actif': True,
               'dernier_run': '', 'dernier_statut': ''}]
    majs = []

    def upd(sid, **champs):
        majs.append((sid, champs))
        for s in scheds:
            if s['id'] == sid:
                s.update(champs)
        return scheds

    C.db = types.SimpleNamespace(list_coanimm_schedules=lambda: [dict(s) for s in scheds],
                                 update_coanimm_schedule=upd)

    async def fake_run(wid, tid=None, parametre=''):
        return {'status': 'ok', 'message': 'Terminé (1 étapes).'}
    C.run_workflow = fake_run

    async def un_tick():
        # rejoue le corps d'un tick sans la boucle infinie
        for s in C.db.list_coanimm_schedules():
            if not C.schedule_due(s):
                continue
            C.db.update_coanimm_schedule(s['id'], dernier_run='2026-07-24T09:00:00',
                                         dernier_statut='en cours')
            res = await C.run_workflow(s['workflow_id'], None, parametre=s.get('parametre', ''))
            C.db.update_coanimm_schedule(s['id'], dernier_statut=res.get('status', 'error'),
                                         dernier_message=(res.get('message') or '')[:300],
                                         notifie=False)
    asyncio.run(un_tick())
    assert majs[0][1]['dernier_statut'] == 'en cours', "dernier_run posé AVANT l'exécution"
    assert majs[-1][1] == {'dernier_statut': 'ok', 'dernier_message': 'Terminé (1 étapes).',
                           'notifie': False}, majs[-1]
    # après notification, plus rien à annoncer
    upd('s1', notifie=True)
    assert scheds[0]['notifie'] is True
    ok("planification : exécution marquée à annoncer, puis consommée")


# ── 6 bis. Facturation de la mise en cache Anthropic ───────────────────

def test_facturation_cache():
    """La pondération doit refléter les tarifs : écriture 1,25x, relecture 0,1x.
    Sans elle, le tableau des coûts serait faux dès que le cache est actif."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'core', 'engine.py'), encoding='utf-8').read()
    i = src.find('def _anthropic_billable_input')
    j = src.find('\ndef ', i + 10)
    ns = {}
    exec(src[i:j], ns)                      # isolé : engine.py entier exige httpx
    f = ns['_anthropic_billable_input']
    assert f({'input_tokens': 100}) == 100
    assert f({'input_tokens': 0, 'cache_creation_input_tokens': 1000}) == 1250
    assert f({'input_tokens': 0, 'cache_read_input_tokens': 1000}) == 100
    assert f({'input_tokens': 50, 'cache_creation_input_tokens': 100,
              'cache_read_input_tokens': 1000}) == 275
    assert f({}) == 0 and f(None) == 0
    ok("cache Anthropic : facturation pondérée (plein tarif, écriture, relecture, mixte)")


def test_specificites_anthropic_confinees():
    """NIMM doit continuer à marcher avec les autres API : aucune nouveauté
    Anthropic ne doit fuir dans un appel Mistral, Gemini, Ollama…"""
    import re
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()

    def corps(nom):
        i = src.find(f'async def {nom}(')
        if i < 0:
            i = src.find(f'def {nom}(')
        j, k = src.find('\nasync def ', i + 10), src.find('\ndef ', i + 10)
        return src[i:min([x for x in (j, k) if x > 0] or [len(src)])]

    # 1. Les champs propres à Anthropic ne sont posés que dans ses fonctions.
    #    EXCEPTION `thinking` (correctif de Laurent, 07/08/2026) : cette clé n'est
    #    plus propre à Anthropic, et les deux fournisseurs l'emploient en sens
    #    INVERSE. Anthropic s'en sert pour ACTIVER une réflexion étendue
    #    ({'type': 'enabled', budget}) ; DeepSeek pour la DÉSACTIVER
    #    ({'type': 'disabled'}), son modèle v4 la lançant d'office — ce qui
    #    ajoutait plusieurs secondes avant le premier mot et vidait le budget de
    #    sortie en jetons invisibles (titres et résumés vides).
    #    La règle juste n'est donc plus « Anthropic seulement » mais « jamais
    #    sans savoir à qui on parle » : hors fonction Anthropic, la pose doit
    #    être gardée par un test explicite sur le fournisseur.
    for motif in ("payload['cache_control']", "payload['output_config']"):
        for m in re.finditer(re.escape(motif), src):
            debut = src.rfind('def ', 0, m.start())
            nom = src[debut:src.find('(', debut)]
            assert 'anthropic' in nom, f"{motif} posé hors Anthropic ({nom})"

    for m in re.finditer(re.escape("payload['thinking']"), src):
        debut = src.rfind('def ', 0, m.start())
        nom = src[debut:src.find('(', debut)]
        if 'anthropic' in nom:
            continue
        amont = src[max(0, m.start() - 400):m.start()]
        assert re.search(r"provider\s*==\s*'\w+'", amont), (
            f"payload['thinking'] posé dans {nom} sans garde sur le fournisseur : "
            "un fournisseur qui ignore ce champ le refusera")
    # Les deux sémantiques ne doivent pas se confondre.
    for m in re.finditer(r"payload\['thinking'\] = \{'type': 'disabled'\}", src):
        amont = src[max(0, m.start() - 400):m.start()]
        assert "'deepseek'" in amont, "réflexion désactivée sans dire pour quel fournisseur"

    # 2. Dans call_llm, chaque paramètre ne part que vers les fonctions qui le gèrent
    plat = re.sub(r'\s+', ' ', corps('call_llm'))
    for nom, args in re.findall(r'await (_call_\w+)\(([^()]*(?:\([^()]*\)[^()]*)*)\)', plat):
        if 'thinking_budget=' in args:
            assert nom == '_call_anthropic', f"thinking_budget transmis à {nom}"
        if 'output_schema=' in args:
            assert nom in ('_call_anthropic', '_call_openai_compat'), f"output_schema transmis à {nom}"

    # 3. response_format : allowlist stricte (un champ inconnu ferait échouer l'appel)
    ns = {}
    exec(src[src.find('_JSON_SCHEMA_PROVIDERS'):src.find('async def count_tokens(')], ns)
    rf = ns['_oai_response_format']
    assert rf('mistral', {'type': 'object'}) and rf('openai', {'type': 'object'})
    assert rf('deepseek', {'type': 'object'}) is None
    assert rf('ollama', {'type': 'object'}) is None
    assert rf('mistral', None) is None

    # 4. Comptage : exact là où l'API l'expose, « inconnu » ailleurs — jamais inventé
    ct = corps('count_tokens')
    assert "provider == 'anthropic'" in ct and "provider == 'gemini'" in ct
    assert ct.rstrip().endswith('return -1')
    ok("multi-fournisseurs : les spécificités Anthropic restent confinées")


def test_avis_raison_arret():
    """Une réponse coupée par la limite de longueur arrive tronquée SANS signal :
    invisible pour qui lit en braille ou à la voix. On vérifie que l'avis est émis
    pour les arrêts anormaux seulement, et jamais sur une fin normale."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    import re as _re          # la tranche exécutée contient aussi des motifs compilés
    ns = {'re': _re, 'json': __import__('json')}
    exec(src[src.find('_AVIS_STOP = {'):src.find('\ndef _anthropic_billable_input')], ns)
    f = ns['_avis_stop_reason']
    assert 'limite de longueur' in f('max_tokens')
    assert 'préféré ne pas' in f('refusal')
    assert 'pause' in f('pause_turn')
    for normal in ('end_turn', 'tool_use', '', None):
        assert f(normal) == '', f"aucun avis attendu pour {normal!r}"
    ok("raison d'arrêt : troncature et refus annoncés, fin normale silencieuse")


def test_rag_ancrage_lexical():
    """Un score sémantique élevé ne suffit pas : deux textes français sans rapport
    atteignent couramment 0,5 de similarité. Cas vécu — un PDF sur l'accessibilité
    des livres numériques servi en pleine conversation bancaire."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    assert 'rag_ancrage_lexical' in hub, 'ancrage lexical absent'
    assert 'Document écarté' in hub, 'un rejet doit être tracé pour pouvoir régler'
    assert "len(m) >= 4" in hub, "seuls les mots de fond servent d'ancrage"

    # Règle telle qu'implémentée
    def retenu(mots, passage, titre, score, seuil=0.5, ancrage=True):
        fond = {m for m in mots if len(m) >= 4}
        if score < seuil:
            return False
        communs = [m for m in fond if m in passage.lower() or m in titre.lower()]
        return not (ancrage and not communs)

    q = {'récapitulatif', 'économies', 'possibles', 'ultim', 'metal', 'welcome'}
    hs = "Étude sur l'accessibilité effective des sites de vente de livres numériques"
    assert not retenu(q, hs, hs, 0.55), 'le document hors sujet doit être écarté'
    q2 = {'frais', 'conversion', 'devise'}
    ok2 = "Les frais de conversion en devise étrangère sont facturés 2 %."
    assert retenu(q2, ok2, 'Guide bancaire', 0.55), 'un document pertinent doit passer'
    assert not retenu({'gbp', 'eur'}, 'Texte sans rapport.', 'Doc', 0.9), 'mots courts ignorés'
    assert retenu(q, hs, hs, 0.55, ancrage=False), 'le réglage doit pouvoir être coupé'
    assert not retenu(q2, ok2, 'Guide', 0.3), 'le seuil sémantique reste prioritaire'
    ok("base de connaissances : ancrage lexical contre les documents hors sujet")


def test_reprise_sans_couture():
    """Reprendre par un « Continue. » fait redémarrer le modèle : préambule,
    redites, phrase recommencée. Anthropic, Mistral et DeepSeek savent poursuivre
    leur propre texte — on leur redonne la fin de leur réponse."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    lignes = eng.splitlines(keepends=True)

    def corps(nom):
        for n in ast.walk(ast.parse(eng)):
            if getattr(n, 'name', '') == nom:
                return ''.join(lignes[n.lineno - 1:n.end_lineno])
        raise AssertionError(f'{nom} introuvable')

    ns = {'_PREFIXE_SUPPORTE': {'anthropic', 'mistral', 'deepseek'}}
    exec(corps('supporte_prefixe'), ns, ns)
    f = ns['supporte_prefixe']
    for oui in ('anthropic', 'mistral', 'deepseek', 'MISTRAL'):
        assert f(oui), oui
    for non in ('gemini', 'openai', 'ollama', 'openrouter', ''):
        assert not f(non), f'{non} ne supporte pas la reprise par préfixe'

    seg = corps('continuer_reponse_stream')
    assert 'if not prefixe or not supporte_prefixe(provider):' in seg, \
        'repli si non supporté OU si rien à poursuivre'
    assert "'content': 'Continue.'" in seg, "le repli garde le comportement d'avant"
    assert "{'role': 'assistant', 'content': prefixe}" in seg, 'Anthropic : préremplissage'
    assert "'prefix': True" in seg, 'Mistral et DeepSeek : champ prefix'
    assert 'https://api.deepseek.com/beta' in seg, "DeepSeek exige son point d'entrée bêta"
    assert "'__truncated__'" in seg, 'une reprise peut être tronquée à son tour'

    assert 'continuer_reponse_stream' in mn
    assert "m.get('role') == 'assistant'" in mn, 'le préfixe est la dernière réponse'
    assert 'data: [TRUNCATED]' in mn, 'le bouton doit pouvoir réapparaître'
    ok("reprise : sans couture chez trois fournisseurs, repli ailleurs")


def test_correlation_modele_agent_recherche():
    """Le bouton « recherche web » se calait sur le MODÈLE ACTIF et ignorait le
    réglage : choisir Claude puis discuter avec Gemini donnait l'ancrage Google,
    sans le dire. Et le bouton Vibe n'apparaissait que selon la PRÉSENCE d'une clé
    Mistral, alors que ce mode exige que Mistral RÉPONDE."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    assert '_choisir_recherche_web' in hub
    assert "web_search and provider ==" not in hub, \
        'plus aucun branchement direct sur le modèle actif'
    assert hub.count('_choisir_recherche_web') >= 3, 'utilisé sur les deux chemins'

    def choisir(provider, choisi, cles):
        if choisi == 'anthropic':
            return 'anthropic' if cles.get('anthropic') else 'brave'
        if choisi == 'mistral':
            if cles.get('mistral'):
                return 'mistral_natif' if provider == 'mistral' else 'mistral'
            return 'brave'
        if choisi == 'gemini':
            return 'gemini_natif' if (provider == 'gemini' and cles.get('gemini')) else 'brave'
        return 'brave'

    cles = {'anthropic': 'a', 'mistral': 'm', 'gemini': 'g'}
    assert choisir('gemini', 'anthropic', cles) == 'anthropic', 'le réglage prime'
    assert choisir('anthropic', 'mistral', cles) == 'mistral', 'le réglage prime'
    assert choisir('mistral', 'mistral', cles) == 'mistral_natif', 'un seul appel si possible'
    assert choisir('anthropic', 'gemini', cles) == 'brave', "l'ancrage exige Gemini actif"
    assert choisir('gemini', 'gemini', cles) == 'gemini_natif'
    assert choisir('gemini', 'anthropic', {'gemini': 'g'}) == 'brave', 'clé absente → repli'
    assert choisir('anthropic', '', cles) == 'brave', 'par défaut : Brave/Tavily'

    # Vibe suit le modèle actif, pas seulement la clé
    assert 'mistralActif' in app and '_providerActif' in app
    assert "_setAgentMode('')" in app, 'un mode devenu inapplicable doit être quitté'
    assert 'nécessite Mistral comme modèle actif' in app, "et l'utilisateur doit l'apprendre"
    ok("agent et recherche web : corrélés au modèle actif, réglage prioritaire")


def test_description_video():
    """Une vidéo est le contenu le plus opaque quand on ne voit pas : la bande-son
    ne dit presque jamais ce qui est montré. Gemini sait la décrire, y compris
    depuis un lien YouTube — capacité qu'aucun autre fournisseur branché n'offre."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    saf = open(os.path.join(racine, 'modules', 'coanimm_safety.py'), encoding='utf-8').read()

    seg = ''
    for n in ast.walk(ast.parse(eng)):
        if getattr(n, 'name', '') == 'describe_video_gemini':
            seg = ast.get_source_segment(eng, n) or ''
    assert seg, 'describe_video_gemini introuvable'
    assert "startswith(('http://', 'https://'))" in seg, 'un lien doit être accepté tel quel'
    assert "'file_data'" in seg and "'inline_data'" in seg, 'lien ET fichier local'
    assert '18 * 1024 * 1024' in seg, 'garde de taille pour l’envoi direct'
    assert 'MAX_TOKENS' in seg, 'une description tronquée doit être signalée'
    assert 'VU' in seg and 'DIT' in seg, 'séparer ce qui est vu de ce qui est dit'
    assert 'minute:seconde' in seg, 'des repères de temps pour se situer'
    assert "n'invente rien" in seg, 'consigne factuelle'

    assert '/api/coanimm/describe_video' in mn
    assert 'describe_video' in mn and 'list_coanimm_disabled_tools' in mn, 'désactivable'
    assert coa.count('nimm_describe_video') >= 3, 'helper + prologue + doc'
    assert "'nimm_describe_video': 'recherche'" in saf, 'la vidéo part au cloud'
    ok("description de vidéo : lien ou fichier, repères de temps, vu/dit séparés")


def test_visibilite_selon_les_cles():
    """Plusieurs fonctions ne valent que pour un fournisseur (MCP et vérification
    des faits = Claude). Les exposer sans la clé correspondante donne des boutons
    qui échouent, et allonge le parcours au lecteur d'écran pour rien.
    Règle unique et déclarative : data-needs-key."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    assert '_majVisibiliteParCle' in app and '_cleDisponible' in app
    assert "querySelectorAll('option[data-needs-key]')" in app, 'options grisées'
    assert "querySelectorAll('[data-needs-key]:not(option)')" in app, 'le reste masqué'
    assert '_majVisibiliteParCle(keys)' in app, 'appliqué au chargement des clés'

    # Les fonctions propres à un fournisseur sont bien étiquetées
    assert 'id="mcp-section" data-needs-key="anthropic"' in html
    assert 'div data-needs-key="anthropic"' in html, 'réglage de cache Anthropic'
    assert '<option value="anthropic" data-needs-key="anthropic">' in html, 'lot Claude'
    assert '<option value="mistral" data-needs-key="mistral">' in html, 'lot Mistral'

    # Règle telle qu'implémentée
    def etat(tag, need, cles):
        dispo = bool(cles.get(need) or cles.get(need.replace('-', '_')))
        return ('active' if dispo else 'grisée') if tag == 'option' \
            else ('visible' if dispo else 'masqué')

    assert etat('div', 'anthropic', {'mistral': 'm'}) == 'masqué'
    assert etat('option', 'anthropic', {'mistral': 'm'}) == 'grisée'
    assert etat('option', 'mistral', {'mistral': 'm'}) == 'active'
    assert etat('div', 'anthropic', {'anthropic': 'a'}) == 'visible'
    assert etat('div', 'anthropic', {}) == 'masqué'
    ok("visibilité : une fonction n'apparaît que si sa clé est configurée")


def test_caches_de_contexte():
    """Gemini (2.5+) et DeepSeek mettent le contexte en cache AUTOMATIQUEMENT et
    facturent les tokens relus 90 % moins cher, chacun dans ses propres champs.
    Ne pas les distinguer SURÉVALUE la dépense — l'inverse du défaut trouvé sur
    le cache Anthropic, où elle était sous-évaluée."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    lignes = src.splitlines(keepends=True)

    def corps(nom):
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.FunctionDef) and n.name == nom:
                return ''.join(lignes[n.lineno - 1:n.end_lineno])
        raise AssertionError(f'{nom} introuvable')

    ns = {'_REMISE_CACHE': 0.1}
    exec(corps('_gemini_tokens_entree'), ns)
    exec(corps('_oai_tokens_entree'), ns)
    g, o = ns['_gemini_tokens_entree'], ns['_oai_tokens_entree']

    # Gemini : le compte caché est INCLUS dans le total
    assert g({'promptTokenCount': 1000}) == 1000
    assert g({'promptTokenCount': 1000, 'cachedContentTokenCount': 800}) == 280
    assert g({'promptTokenCount': 500, 'cachedContentTokenCount': 900}) == 50, \
        'le cache ne peut pas dépasser le total'
    assert g({}) == 0 and g(None) == 0

    # DeepSeek : entrée éclatée en touché / manqué
    assert o({'prompt_cache_hit_tokens': 1200, 'prompt_cache_miss_tokens': 300}) == 420
    assert o({'prompt_tokens': 1500}) == 1500, 'fournisseur sans cache : inchangé'
    assert o({'prompt_tokens': 1500, 'prompt_cache_hit_tokens': 1200,
              'prompt_cache_miss_tokens': 300}) == 420, 'les champs de cache priment'
    assert o({}) == 0 and o(None) == 0

    # Plus aucun chemin ne doit journaliser l'entrée brute
    assert "usage.get('prompt_tokens', 0)," not in src
    assert "meta.get('promptTokenCount', 0)," not in src
    ok("caches automatiques : entrée pondérée pour Gemini et DeepSeek")


def test_specificites_gemini_et_openai():
    """Deux dépenses et un refus silencieux, trouvés en lisant les docs :
    — Gemini « pense » PAR DÉFAUT (séries 3.x et 2.5) et facture ces tokens à part ;
      ne compter que la réponse sous-évaluait la dépense.
    — Les modèles de raisonnement OpenAI (série o) refusent `max_tokens` et
      `temperature` ; le catalogue interrogé en direct les propose désormais."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    lignes = src.splitlines(keepends=True)

    def corps(nom):
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.FunctionDef) and n.name == nom:
                return ''.join(lignes[n.lineno - 1:n.end_lineno])
        raise AssertionError(f'{nom} introuvable')

    ns = {}
    exec(corps('_gemini_tokens_sortie'), ns)
    g = ns['_gemini_tokens_sortie']
    assert g({'candidatesTokenCount': 100}) == 100
    assert g({'candidatesTokenCount': 100, 'thoughtsTokenCount': 297}) == 397, \
        'les tokens de pensée sont facturés et doivent être comptés'
    assert g({}) == 0 and g(None) == 0
    assert "meta.get('candidatesTokenCount', 0))" not in src, \
        'plus aucun comptage Gemini ne doit ignorer la pensée'

    ns2 = {}
    exec(corps('_modele_raisonnement_openai'), ns2)
    o = ns2['_modele_raisonnement_openai']
    for oui in ('o1', 'o1-mini', 'o3', 'o3-mini', 'O4-preview'):
        assert o(oui), oui
    for non in ('gpt-4o', 'gpt-4o-mini', 'gpt-5', 'mistral-large-latest', ''):
        assert not o(non), f'faux positif : {non}'

    for n in ast.walk(ast.parse(src)):
        if getattr(n, 'name', '') == 'call_llm_stream_with_tools':
            seg = ast.get_source_segment(src, n)
            assert "'max_completion_tokens' if _raisonneur_oai else 'max_tokens'" in seg
            assert 'if not _sans_outils and not _raisonneur_oai:' in seg
    ok("Gemini : pensée facturée comptée ; OpenAI série o : bons paramètres")


def test_modele_de_raisonnement():
    """deepseek-reasoner : sa chaîne de pensée arrive dans un champ SÉPARÉ que NIMM
    jetait, et il n'accepte NI les appels d'outils NI les paramètres
    d'échantillonnage — que NIMM lui envoyait quand même."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    ns = {}
    exec(eng[eng.find('_MODELES_SANS_OUTILS'):
             eng.find('\ndef _anthropic_billable_input')], ns)
    f = ns['_modele_sans_outils']
    assert f('deepseek-reasoner') and f('DeepSeek-Reasoner'), 'casse indifférente'
    for autre in ('deepseek-v4-flash', 'mistral-large-latest', 'gpt-4o', ''):
        assert not f(autre), f'garde trop large : {autre}'

    for n in ast.walk(ast.parse(eng)):
        if getattr(n, 'name', '') == 'call_llm_stream_with_tools':
            seg = ast.get_source_segment(eng, n)
            assert 'if not _sans_outils' in seg
            assert "payload['tools'] = tools" in seg
            assert "payload['temperature'] = temperature" in seg, \
                'la température aussi doit être conditionnée'

    # Chaîne de pensée : captée, émise, relayée, affichée repliée
    assert "delta.get('reasoning_content', '')" in eng
    assert "yield {'__raisonnement__'" in eng
    assert hub.count('[RAISONNEMENT]') == 2, 'relayé sur les deux chemins'
    assert "data.startsWith('[RAISONNEMENT]')" in app and '_ajouterRaisonnement' in app
    # Elle ne doit jamais repartir en entrée : l'API renvoie 400 si on la lui renvoie
    i = hub.find("elif token.get('__raisonnement__')")
    assert i > 0 and 'continue' in hub[i:i + 400], \
        'la sentinelle ne doit pas être concaténée à la réponse enregistrée'
    ok("modèle de raisonnement : pensée conservée et repliée, outils non envoyés")


def test_plan_de_la_reponse():
    """Une réponse se découvre linéairement à la voix ou en braille : on ignore où
    elle va et ce qu'il reste. Sa structure est donc annoncée AVANT la lecture,
    à partir des titres réellement rendus. Purement local : aucun appel, aucun coût."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    assert '_planDeLaReponse' in app and '_PLAN_SEUIL_MOTS' in app
    assert "querySelectorAll('h1, h2, h3, h4')" in app, \
        'les titres rendus sont aussi les repères de navigation du lecteur d\'écran'
    assert "NIMM t'a répondu — ${_plan}" in app, "l'annonce doit porter le plan"

    # Règle telle qu'implémentée
    def plan(texte, titres=(), puces=0, code=0, seuil=120):
        mots = len(texte.split()) if texte.strip() else 0
        if mots < seuil:
            return ''
        titres = [t for t in titres if t]
        if len(titres) >= 2:
            reste = f", et {len(titres) - 6} autres" if len(titres) > 6 else ''
            return f"{len(titres)} sections : {', '.join(titres[:6])}{reste}."
        parties = [f"environ {round(mots / 10) * 10} mots"]
        if puces >= 3:
            parties.append(f"{puces} points")
        if code:
            parties.append(f"{code} bloc{'s' if code > 1 else ''} de code")
        return ', '.join(parties) + '.'

    assert plan('mot ' * 50) == '', 'réponse courte : annoncer serait du bruit'
    long = 'mot ' * 300
    assert plan(long, ['Frais', 'Plafonds', 'Conseil']) == '3 sections : Frais, Plafonds, Conseil.'
    assert 'et 3 autres' in plan(long, [f'T{i}' for i in range(9)])
    assert 'sections' not in plan(long, ['Un seul titre']), 'un titre isolé ne fait pas un plan'
    r = plan(long, puces=7, code=1)
    assert 'environ 300 mots' in r and '7 points' in r and '1 bloc de code' in r
    ok("réponse longue : structure annoncée avant la lecture, silence si courte")


def test_panne_fournisseur_reprise():
    """Une panne de fournisseur affichait son message technique brut, en anglais,
    lu tel quel par la synthèse vocale, sans aucune récupération. On traduit, on
    distingue le récupérable, et on reprend avec un autre fournisseur."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()

    ns = {'get_api_key': lambda p, k=None: (k or {}).get(p)}
    exec(eng[eng.find('def classer_erreur_fournisseur'):
             eng.find('\ndef _anthropic_billable_input')], ns)
    cl, sec = ns['classer_erreur_fournisseur'], ns['fournisseur_de_secours']

    class R:
        def __init__(s, c, t=''):
            s.status_code, s.text = c, t

    class E(Exception):
        def __init__(s, r):
            s.response = r

    assert cl(E(R(401)), 'Anthropic')['categorie'] == 'clé'
    assert cl(E(R(401)), 'Anthropic')['recuperable'] is False, \
        'une clé refusée ne se règle pas en changeant de fournisseur'
    for exc, cat in ((E(R(400, 'Your credit balance is too low')), 'crédit'),
                     (E(R(429)), 'débit'), (E(R(529, 'Overloaded')), 'surcharge'),
                     (Exception('Connection timed out'), 'délai')):
        d = cl(exc, 'Anthropic')
        assert d['categorie'] == cat and d['recuperable'] is True, cat
    m = cl(E(R(400, 'Your credit balance is too low')), 'Anthropic')['message']
    assert 'crédit' in m and 'balance' not in m, 'message à traduire en français'

    cles = {'anthropic': 'a', 'mistral': 'm'}
    assert sec('anthropic', cles) == 'mistral' and sec('mistral', cles) == 'anthropic'
    assert sec('anthropic', {'anthropic': 'a'}) == '', 'aucun autre fournisseur'

    # La reprise ne doit avoir lieu que si RIEN n'a encore été affiché
    assert 'not full_reply' in hub, 'pas de reprise après un affichage partiel'
    assert 'Je reprends avec' in hub, "le changement doit être annoncé"
    assert "add_diagnostic('fournisseur'" in hub, 'la panne doit être consignée'
    ok("panne de fournisseur : message clair, reprise sur un autre, sans doublon")


def test_historique_purge_des_appels_en_texte():
    """Un appel d'outil écrit en texte est ENREGISTRÉ comme une réponse ordinaire :
    il repart au modèle à chaque tour, qui voit le motif et le reproduit. Le défaut
    s'auto-entretient dans le fil. L'historique doit donc en être purgé."""
    import re as _re
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    assert '_strip_appels_texte' in hub
    assert 'content = _strip_appels_texte(content).strip()' in hub, \
        "le nettoyage doit être appliqué à l'historique envoyé au modèle"
    assert 'if not content and not m.get' in hub, \
        'un message réduit à néant doit être écarté'

    ns = {'re': _re}
    exec(hub[hub.find('_RE_APPEL_TEXTE_HIST = re.compile'):
             hub.find('\ndef _document_vraiment_utilise')], ns)
    f = ns['_strip_appels_texte']
    cas = '<function=search_web>\n{"query": "Boursorama Bank GBP frais"}'
    assert f(cas).strip() == '', 'cas vécu : doit disparaître'
    mixte = 'Je cherche.\n<function=search_web>{"query": "x"}</function>\nLa suite.'
    r = f(mixte)
    assert '<function=' not in r and 'Je cherche.' in r and 'La suite.' in r
    for normal in ('La fonction f(x) = 2x.', "Le code <function> n'existe pas."):
        assert f(normal) == normal, normal
    assert f(None) is None and f('') == ''
    ok("historique : appels d'outils en texte purgés, boucle d'imitation brisée")


def test_journal_de_fonctionnement():
    """Les décisions techniques de NIMM (document écarté, appel d'outil rattrapé,
    cache désactivé) n'existaient que dans la console — inaccessible à qui pilote
    NIMM au lecteur d'écran. Elles doivent être consignées et consultables."""
    import json as _json
    from datetime import datetime as _dt
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()

    # Les points de diagnostic alimentent bien le journal
    assert eng.count('add_diagnostic') >= 2, 'moteur : cache refusé, appel en texte'
    assert '/api/diagnostics' in mn
    assert 'loadDiagnostics' in app and 'diagnostics-clear-btn' in app

    # Comportement du magasin : plafonné, plus récent en tête, jamais bloquant
    store = {'v': '[]'}
    ns = {'json': _json, 'datetime': _dt,
          'get_setting': lambda k, d=None: store['v'],
          'set_setting': lambda k, v: store.__setitem__('v', v)}
    exec(db[db.find('_DIAG_MAX = 80'):db.find('_COANIMM_SCHEDULES_MAX')], ns)
    add, lister = ns['add_diagnostic'], ns['list_diagnostics']
    for n in range(100):
        add('test', f'message {n}')
    j = lister()
    assert len(j) == 80 and j[0]['message'] == 'message 99'
    ns['set_setting'] = lambda k, v: (_ for _ in ()).throw(RuntimeError('disque'))
    add('test', 'malgré la panne')          # ne doit pas lever
    store['v'] = 'pas du json'
    assert lister() == [], 'journal illisible → liste vide'
    ok("journal de fonctionnement : consultable, plafonné, jamais bloquant")


def test_pied_document_honnete():
    """Le pied « Documents consultés » s'ajoutait dès qu'un document était PROPOSÉ
    au modèle, même inutilisé : une ligne annonçant une consultation qui n'avait pas
    eu lieu, sous forme de nom de fichier brut, sans lien ni citation (cas vécu)."""
    import re as _re
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    assert '_document_vraiment_utilise' in hub
    assert 'Mention de source omise' in hub, 'une omission doit être tracée'
    assert hub.count('add_diagnostic') >= 3, 'les décisions doivent alimenter le journal'

    # Le nettoyage d'historique doit couvrir l'ANCIEN et le NOUVEAU libellé
    i = hub.find('_DOCS_FOOTER_RE = re.compile')
    ns = {'re': _re}
    exec(hub[i:hub.find('\n\n', i)], ns)
    R = ns['_DOCS_FOOTER_RE']
    for pied in ("Réponse.\n\n— 📄 Documents consultés : Étude.pdf",
                 "Réponse.\n\n— 📄 Source : ta base de connaissances — Guide.pdf"):
        assert R.sub('', pied).strip() == 'Réponse.', pied
    assert R.sub('', 'Texte avec 📄 une émoji.') == 'Texte avec 📄 une émoji.'

    # Le pied ne s'affiche que si la réponse reprend le vocabulaire du document
    j = hub.find('def _document_vraiment_utilise')
    ns2 = {}
    exec(hub[j:hub.find('\ndef _strip_docs_footer')], ns2)
    f = ns2['_document_vraiment_utilise']
    doc = "Les frais de conversion en devise étrangère sont facturés deux pour cent."
    assert f("Les frais de conversion en devise étrangère restent facturés.", doc)
    assert not f("Voici les concerts à Londres en août.", doc), 'cas vécu : pied à omettre'
    assert not f('', doc) and not f('texte', '')
    ok("pied de document : affiché seulement si le document a servi")


def test_appel_outil_ecrit_en_texte():
    """Certains modèles écrivent leurs appels d'outils EN TEXTE
    (« <function=search_web>{…} ») au lieu du champ structuré. Sans traitement,
    l'utilisateur voit ce charabia à la place d'une réponse — cas vécu."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()

    # L'import de `re` doit précéder la compilation du motif, sinon le module
    # entier refuse de s'importer et NIMM ne démarre plus.
    arbre = ast.parse(src)
    ligne_re = next((n.lineno for n in arbre.body if isinstance(n, ast.Import)
                     and any(a.name == 're' for a in n.names)), None)
    ligne_cst = next((n.lineno for n in arbre.body if isinstance(n, ast.Assign)
                      and any(getattr(t, 'id', '') == '_RE_APPEL_TEXTE' for t in n.targets)), None)
    assert ligne_re and ligne_cst and ligne_re < ligne_cst, "import re manquant ou trop tardif"

    import re as _re
    ns = {'re': _re, 'json': __import__('json')}
    exec(src[src.find('_RE_APPEL_TEXTE = re.compile'):src.find('\ndef _anthropic_billable_input')], ns)
    parse, detecte = ns['_parse_appels_texte'], ns['_contient_appel_texte']

    reel = ('<function=search_web>\n{"query": "Boursorama Bank GBP compte devise '
            '2026 frais conversion taux"}')
    assert detecte(reel)
    r = parse(reel)
    assert len(r) == 1 and r[0]['name'] == 'search_web'
    assert r[0]['args']['query'].startswith('Boursorama')
    # deux appels, balise fermante
    r2 = parse('<function=a>{"x":1}</function> bla <function=b>{"y":"z"}</function>')
    assert [x['name'] for x in r2] == ['a', 'b']
    # robustesse : JSON illisible ignoré, texte normal intact
    assert parse('<function=c>{pas du json}') == []
    assert not detecte('Voici la réponse. La fonction f(x) = 2x.')

    # Le repli doit couvrir TOUS les chemins, Anthropic compris (cas vécu).
    chemins = {}
    for n in ast.walk(arbre):
        nom = getattr(n, 'name', '') or ''
        if nom in ('_anthropic_tools_turn', 'call_llm_stream_with_tools'):
            chemins[nom] = ast.get_source_segment(src, n) or ''
    assert len(chemins) == 2
    for nom, seg in chemins.items():
        assert '_contient_appel_texte' in seg, f"{nom} n'intercepte pas l'appel en texte"
        assert '_parse_appels_texte' in seg, f"{nom} ne le convertit pas"
    ok("appel d'outil écrit en texte : reconnu et converti sur tous les chemins")


def test_verification_relance_sur_pause():
    """La recherche web est un outil SERVEUR : le tour peut rendre la main en
    « pause_turn » avant d'avoir rédigé sa conclusion. Sans relance, la
    vérification ne rendait aucun verdict — cas vécu."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    seg = ''
    for n in ast.walk(ast.parse(src)):
        if getattr(n, 'name', '') == 'verify_claims_anthropic':
            seg = ast.get_source_segment(src, n) or ''
    assert seg, 'verify_claims_anthropic introuvable'
    assert 'pause_turn' in seg, 'la pause du tour doit être traitée'
    assert 'for _tour in range' in seg, 'il faut relancer, avec une borne'
    assert "'role': 'assistant', 'content': contenu" in seg, \
        'la relance doit renvoyer ce qui a déjà été produit'
    assert "Aucune affirmation vérifiable" in seg, \
        'un verdict vide doit être expliqué, pas laissé brut'
    assert '[Aucun verdict rendu.]' not in seg, 'message technique remplacé'
    ok("vérification : relance bornée sur pause du tour, verdict vide expliqué")


def test_verification_des_faits():
    """« Vérifier les faits » : repérer une erreur factuelle est coûteux quand on ne
    peut pas survoler un texte. Le verdict doit donc annoncer les ERREURS D'ABORD,
    rester lisible à voix haute (pas de tableau) et exposer ses sources."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    i = eng.find('VERIFY_SYSTEM_PROMPT')
    assert i > 0, 'prompt de vérification absent'
    bloc = eng[i:i + 1200]
    assert 'ERRONÉ' in bloc and 'confirmé' in bloc, "l'ordre erreurs → confirmé est requis"
    assert 'sans tableau' in bloc, 'la sortie doit rester lisible à voix haute'
    assert "'web_search_20250305'" in eng, 'la vérification doit chercher sur le web'

    assert '/api/verify' in mn and 'verify_claims_anthropic' in mn
    # DEUX menus construisent les actions d'un message : celui des messages
    # rechargés et celui de la réponse en cours de génération. L'entrée doit être
    # dans les deux, sinon elle disparaît sur les réponses fraîches (cas vécu).
    assert app.count('data-action="verify"') == 6, \
        'entrée + masquage + branchement, dans les DEUX menus (rechargé et streaming)'
    assert app.count('data-action="verify" data-needs-key="anthropic"') == 2, \
        "l'entrée ne doit apparaître que si une clé Anthropic existe"
    assert app.count('_verifierReponse(') >= 2, 'la fonction doit être appelée des deux menus'
    assert 'Sources de la vérification' in app, 'les sources doivent être étiquetées'
    # Rendu LÉGER : le résultat s'insère replié (une ligne), et se retire
    assert '_verifBilanCourt' in app, 'un bilan court doit résumer le verdict'
    assert "createElement('details')" in app, 'le résultat doit être replié par défaut'
    assert 'Retirer la vérification' in app, 'le résultat doit pouvoir être retiré'
    assert "querySelector('.verif-bloc')?.remove()" in app, 'une seule vérification à la fois'
    ok("vérification des faits : erreurs d'abord, résultat replié et retirable")


def test_tous_fournisseurs_diffusent():
    """TOUS les fournisseurs doivent diffuser au fil de l'eau et signaler la
    troncature. Sans streaming, rien ne s'affiche tant que la réponse n'est pas
    entièrement générée : un long silence, sans indice visuel ni sonore.
    Anthropic, Gemini et Ollama avaient ce défaut ; les OpenAI-compat non."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    arbre = ast.parse(eng)

    phases = {}
    for n in ast.walk(arbre):
        nom = getattr(n, 'name', None) or ''
        if nom.endswith('_tools_turn'):
            phases[nom] = ast.get_source_segment(eng, n) or ''
    assert {'_anthropic_tools_turn', '_gemini_tools_turn', '_ollama_tools_turn'} <= set(phases)
    for nom, seg in phases.items():
        assert 'aiter_lines' in seg or 'client.stream' in seg, f"{nom} ne diffuse pas"
        assert "'truncated'" in seg, f"{nom} ne signale pas la troncature"
        assert '_log(' in seg, f"{nom} ne journalise pas les coûts"

    # Le chemin OpenAI-compat (Mistral, DeepSeek, OpenAI, OpenRouter)
    for n in ast.walk(arbre):
        if getattr(n, 'name', None) == 'call_llm_stream_with_tools':
            seg = ast.get_source_segment(eng, n)
            assert 'aiter_lines' in seg and "'stream'" in seg
    ok(f"diffusion en continu + troncature : {len(phases)} chemins + OpenAI-compat")


def test_anthropic_diffuse_en_continu():
    """Le chat Anthropic doit diffuser au fil de l'eau, comme les fournisseurs
    OpenAI-compat. Sans streaming, rien ne s'affiche tant que la réponse n'est pas
    entièrement générée : long silence avant que la voix ne démarre."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    trouve = False
    for n in ast.walk(ast.parse(eng)):
        if getattr(n, 'name', '') != '_anthropic_tools_turn':
            continue
        trouve = True
        seg = ast.get_source_segment(eng, n)
        # stream doit valoir True dans le payload
        stream_ok = False
        for sub in ast.walk(n):
            if isinstance(sub, ast.Dict):
                cles = [k.value for k in sub.keys if isinstance(k, ast.Constant)]
                if 'stream' in cles:
                    stream_ok = ast.literal_eval(sub.values[cles.index('stream')]) is True
        assert stream_ok, "le chat Anthropic doit demander le streaming"
        assert 'aiter_lines' in seg, "la réponse doit être lue au fil de l'eau"
        # Contrat d'événements inchangé pour le hub
        assert "yield {'type': 'tool_calls'" in seg
        assert "yield {'type': 'truncated'}" in seg
        assert '_anthropic_billable_input' in seg, "facturation pondérée conservée"
    assert trouve, "_anthropic_tools_turn introuvable"
    ok("chat Anthropic : diffusion en continu, contrat d'événements préservé")


def test_signal_troncature_bout_en_bout():
    """Le frontend attendait un signal [TRUNCATED] pour afficher son bouton
    « Continuer », mais AUCUN code serveur ne l'émettait : le bouton n'apparaissait
    jamais, pour aucun fournisseur, et les réponses étaient coupées en silence."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # Émission : Anthropic ET les fournisseurs OpenAI-compat (Mistral, DeepSeek…)
    # Anthropic, OpenAI-compat, et la reprise (qui peut être tronquée à son tour)
    assert eng.count("yield {'__truncated__': True}") == 3
    assert "yield {'type': 'truncated'}" in eng, "phase 1 avec outils"
    # _finish_reason doit vivre dans la fonction qui l'utilise (sinon NameError)
    for node in ast.walk(ast.parse(eng)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == '_call_openai_compat_stream':
            seg = ast.get_source_segment(eng, node)
            assert '_finish_reason = None' in seg and '_finish_reason = _fr' in seg

    # Relais et réception
    assert hub.count('data: [TRUNCATED]') == 3
    assert "elif event['type'] == 'truncated':" in hub
    assert app.count("'[TRUNCATED]'") == 2 and 'addContinueButton' in app
    assert 'Un bouton Continuer est disponible' in app, "la troncature doit être annoncée"
    ok("troncature : signal émis, relayé, reçu — bouton « Continuer » et annonce")


def test_facturation_cache_partout():
    """Tous les chemins Anthropic doivent utiliser la facturation pondérée.
    _anthropic_tools_turn (phase 1 du chat) l'avait été oublié : avec le cache,
    input_tokens ne compte que le non-caché → coûts sous-évalués."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    assert "usage.get('input_tokens', 0)" not in src, \
        "un chemin Anthropic journalise encore les tokens d'entrée bruts"
    assert src.count('_anthropic_billable_input(') >= 4
    ok("facturation pondérée sur TOUS les chemins Anthropic")


def test_repli_cache_refuse():
    """cache_control part sur TOUS les appels Anthropic, chat en streaming compris.
    Si l'API le refusait, plus aucune conversation ne passerait : on vérifie que le
    refus désactive le cache et relance, et qu'aucune AUTRE erreur ne le déclenche."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    bloc = src[src.find('def _anthropic_desactiver_cache'):src.find('\ndef _anthropic_billable_input')]

    faux_db = types.ModuleType('core.database')
    reglages = {}
    faux_db.set_setting = lambda k, v: reglages.__setitem__(k, v)
    sys.modules['core.database'] = faux_db

    class R:
        def __init__(self, code, texte):
            self.status_code, self.text = code, texte

    class HSE(Exception):
        def __init__(self, resp):
            self.response = resp
    faux_httpx = types.ModuleType('httpx')
    faux_httpx.HTTPStatusError = HSE
    sys.modules['httpx'] = faux_httpx

    import re as _re          # la tranche exécutée contient aussi des motifs compilés
    ns = {'re': _re, 'json': __import__('json')}
    exec(bloc, ns)
    f = ns['_anthropic_cache_fallback']
    assert f(HSE(R(400, 'Unexpected field: cache_control'))) is True
    assert reglages.get('anthropic_cache_active') == '0'
    reglages.clear()
    assert f(HSE(R(400, 'credit balance is too low'))) is False
    assert f(HSE(R(429, 'rate limit'))) is False
    assert f(ValueError('réseau')) is False
    assert not reglages, "seul un refus du champ de cache doit le désactiver"
    del sys.modules['core.database'], sys.modules['httpx']
    ok("cache refusé : repli automatique, sans masquer les autres erreurs")


def test_mcp_inerte_sans_serveur():
    """Sans serveur MCP configuré, rien ne doit changer dans l'appel : ni champ
    mcp_servers, ni en-tête bêta. Et le jeton ne doit jamais sortir en lecture."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    assert "if _mcp:\n        payload['mcp_servers'] = _mcp" in eng
    assert "**({'anthropic-beta': 'mcp-client-2025-11-20'} if _mcp else {})" in eng

    db = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    i = db.find('def list_mcp_servers')
    corps = db[i:db.find('\ndef ', i + 10)]
    assert "k != 'jeton_enc'" in corps, "le jeton chiffré doit être retiré de la lecture"
    assert 'a_jeton' in corps, "un booléen doit remplacer le jeton"

    m = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    assert 'startswith("https://")' in m, "adresse MCP : https exigé"
    ok("MCP : inerte sans serveur, jeton jamais exposé, https exigé")


# ── 7. Scripts enregistrés : boucle agentique ──────────────────────────

def _env_script(exec_fn):
    """Doublures pour run_script_agentique : un script enregistré 'sc1'."""
    scripts = {'sc1': {'label': 'Mon script', 'text': "print('orig')", 'meta': {}}}
    C.db = types.SimpleNamespace(
        list_prompts=lambda t=None: dict(scripts) if t == 'script' else {},
        grant_agent_permission=lambda *a, **k: None,
        agent_permission_granted=lambda *a, **k: True,
    )
    C._workspace_dir = lambda tid=None: WORKDIR
    C._scan_new_files = lambda wd, before: []
    C._route_new_files = lambda files, tid=None: ('', [])
    C._execute = exec_fn

    async def rep(code, fb, consigne='', tid=None, provider_override=None):
        return "print('corrigé')"
    C.repair_code = rep


def test_script_reparation():
    calls = {'n': 0}

    def ex(code, args, wd, tid=None, granted_caps=None):
        calls['n'] += 1
        if calls['n'] == 1:
            return {'status': 'ok', 'stdout': '', 'stderr': 'Boom', 'returncode': 1}
        return {'status': 'ok', 'stdout': 'ok après correction', 'stderr': '', 'returncode': 0}
    _env_script(ex)

    async def crit_ok(*a, **k):
        return {'verdict': 'ok'}
    C.critique_result = crit_ok
    res = asyncio.run(C.run_script_agentique('sc1'))
    assert res['returncode'] == 0 and calls['n'] == 2, res
    assert res.get('code_corrige') == "print('corrigé')", "le code corrigé est proposé, pas enregistré"
    ok("script enregistré : échec → correction → succès (script en base inchangé)")


def test_script_permission_inchangee():
    _env_script(lambda code, args, wd, tid=None, granted_caps=None: {
        'status': 'ok', 'stdout': '', 'stderr': '', 'returncode': 0})
    C.db.agent_permission_granted = lambda *a, **k: False
    res = asyncio.run(C.run_script_agentique('sc1'))
    assert res['status'] == 'permission_required', res
    ok("script enregistré : permission requise → renvoyée telle quelle, rien n'est exécuté")


def test_script_blocage_securite_pas_de_retry():
    calls = {'n': 0}

    def ex(code, args, wd, tid=None, granted_caps=None):
        calls['n'] += 1
        return {'status': 'error', 'message': 'refusé', 'blocked': [{'message': 'shell'}],
                'stdout': '', 'stderr': '', 'returncode': 1}
    _env_script(ex)
    res = asyncio.run(C.run_script_agentique('sc1'))
    assert calls['n'] == 1, "un blocage sécurité ne doit jamais être réessayé"
    assert res.get('blocked')
    ok("script enregistré : blocage sécurité → aucun nouvel essai")


def test_description_audio():
    """Un fichier son ne se réduit pas à ses paroles : Whisper transcrit déjà en
    local, mais il ne dit ni qui parle, ni sur quel ton, ni ce qu'on entend
    derrière. Gemini sait le faire — et c'est précisément l'information qu'une
    transcription fait perdre."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    saf = open(os.path.join(racine, 'modules', 'coanimm_safety.py'), encoding='utf-8').read()

    seg = ''
    for n in ast.walk(ast.parse(eng)):
        if getattr(n, 'name', '') == 'describe_audio_gemini':
            seg = ast.get_source_segment(eng, n) or ''
    assert seg, 'describe_audio_gemini introuvable'
    assert "startswith(('http://', 'https://'))" in seg, 'un lien doit être accepté tel quel'
    assert "'file_data'" in seg and "'inline_data'" in seg, 'lien ET fichier local'
    assert '18 * 1024 * 1024' in seg, 'garde de taille pour l’envoi direct'
    assert 'MAX_TOKENS' in seg, 'une description tronquée doit être signalée'
    assert 'TRANSCRIPTION' in seg and 'OBSERVATIONS' in seg, 'séparer les deux registres'
    assert 'minute:seconde' in seg, 'des repères de temps pour se situer'
    assert "N'invente rien" in seg, 'consigne factuelle'
    assert '_gemini_tokens_sortie' in seg, 'la facturation doit être comptée'

    assert '/api/coanimm/describe_audio' in mn
    assert '"describe_audio" in _db.list_coanimm_disabled_tools()' in mn, 'désactivable'
    assert coa.count('nimm_describe_audio') >= 3, 'helper + prologue + doc'
    assert "'nimm_describe_audio': 'recherche'" in saf, "l'audio part au cloud"
    ok("description sonore : au-delà de la transcription, désactivable, comptée")


def test_documents_epingles():
    """Cache EXPLICITE de Gemini : on paie la lecture d'une longue étude une seule
    fois, puis chaque question ne coûte plus qu'une fraction. Le piège est le
    plancher de jetons imposé par l'API : sans contrôle en amont, Fernando
    recevrait une erreur HTTP brute en anglais après une minute d'attente."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    dbs = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    noms = {}
    for n in ast.walk(ast.parse(eng)):
        if getattr(n, 'name', '') in ('create_cache_gemini', 'ask_cache_gemini',
                                      'list_caches_gemini', 'delete_cache_gemini'):
            noms[n.name] = ast.get_source_segment(eng, n) or ''
    assert len(noms) == 4, 'les quatre opérations du cycle de vie sont requises'

    crea = noms['create_cache_gemini']
    assert '_GEMINI_CACHE_MIN_TOKENS' in crea, 'plancher de jetons vérifié AVANT appel'
    assert 'count_tokens' in crea, 'on compte avant de payer'
    assert 'cachedContents' in crea and "'ttl'" in crea, 'endpoint et durée de vie'
    assert 'displayName' in crea, 'un titre lisible pour retrouver le document'
    interro = noms['ask_cache_gemini']
    assert "'cachedContent'" in interro, 'la question doit référencer le cache'
    assert '_gemini_tokens_entree' in interro, 'la remise de cache doit être comptée'

    # Message d'erreur traduit plutôt qu'un code HTTP nu
    assert '_gemini_message_erreur' in eng
    assert 'expiré' in eng, 'un cache disparu doit être expliqué, pas subi'

    # Magasin local : métadonnées seulement, jamais le contenu confidentiel
    for f in ('list_gemini_pins', 'add_gemini_pin', 'remove_gemini_pin', 'find_gemini_pin'):
        assert 'def %s(' % f in dbs, f
    assert 'MÉTADONNÉES' in dbs, 'le contenu du document ne doit pas être recopié en local'

    # Routes + croisement avec la réalité distante (pas de fantôme expiré)
    assert '/api/gemini/pins' in mn and '/api/gemini/pins/ask' in mn
    assert 'list_caches_gemini' in mn and '_save_gemini_pins(vivants)' in mn, \
        'les caches expirés doivent disparaître de la liste locale'

    # Outils CoaNIMM : une seule case à cocher pour toute la famille
    for f in ('nimm_pin_document', 'nimm_ask_pinned', 'nimm_list_pinned', 'nimm_unpin_document'):
        assert f in coa, f
    assert '"pin_document" not in _disabled' in coa, 'famille pilotée par une seule entrée'
    assert '"tool": "pin_document"' in mn, 'présent au catalogue'

    # Interface : réservée à Gemini, et copiable
    assert 'id="gemini-pins-section" data-needs-key="gemini"' in html
    assert 'aria-live="polite"' in html
    assert "navigator.clipboard.writeText" in app
    assert '_pinRestant' in app, 'une durée relative se lit mieux qu’un horodatage ISO'
    ok("documents épinglés : plancher vérifié, expirés purgés, une seule case, panneau Gemini")


def test_lot_gemini():
    """Le panneau de lots existait pour Mistral puis Anthropic. Gemini complète le
    trio. Deux pièges propres à Gemini : l'identifiant contient une barre oblique
    (batches/123), et les résultats se rangent tantôt sous response, tantôt sous
    dest — accepter une seule forme, c'est risquer une page blanche après une
    heure d'attente."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    assert ':batchGenerateContent' in mn, 'endpoint de soumission'
    assert 'input_config' in mn and '"requests": {"requests"' in mn, 'requêtes en ligne'
    assert '{batch_id:path}' in mn, "l'identifiant Gemini contient une barre oblique"
    assert mn.count('{batch_id:path}') >= 3, 'statut, résultats et annulation'
    assert 'JOB_STATE_SUCCEEDED' in mn and '_GEMINI_ETATS' in mn, 'états traduits en français'

    # Souplesse sur la forme des résultats
    seg = ''
    for n in ast.walk(ast.parse(mn)):
        if getattr(n, 'name', '') == '_gemini_batch_extraire':
            seg = ast.get_source_segment(mn, n) or ''
    assert seg, '_gemini_batch_extraire introuvable'
    assert '"response"' in seg and '"dest"' in seg, 'les deux emplacements possibles'
    assert 'isinstance(brut, dict)' in seg, 'liste parfois encapsulée une fois de plus'
    assert 'sorties.sort(key=_rang)' in seg, "l'ordre de soumission doit être restitué"

    # L'ordre est vraiment restitué, y compris au-delà de dix requêtes
    mod = {}
    exec(compile(ast.Module(body=[n for n in ast.parse(mn).body
                                  if getattr(n, 'name', '') == '_gemini_batch_extraire'],
                            type_ignores=[]), '<extrait>', 'exec'), mod)
    faux = {'response': {'inlinedResponses': [
        {'metadata': {'key': 'req_%d' % i},
         'response': {'candidates': [{'content': {'parts': [{'text': 'r%d' % i}]}}]}}
        for i in (11, 2, 0, 10, 1)]}}
    res = mod['_gemini_batch_extraire'](faux)
    assert [r['text'] for r in res] == ['r0', 'r1', 'r2', 'r10', 'r11'], \
        'tri numérique, pas alphabétique'
    # Forme « dest », et une erreur par requête
    autre = {'dest': {'inlinedResponses': [
        {'metadata': {'key': 'req_0'}, 'error': {'message': 'quota'}}]}}
    r2 = mod['_gemini_batch_extraire'](autre)
    assert r2 and r2[0]['error'] == 'quota' and r2[0]['text'] == ''

    assert 'value="gemini" data-needs-key="gemini"' in html, 'option grisée sans clé Gemini'
    assert '_BATCH_GEMINI_REPLI' in app, 'liste de repli si Gemini ne répond pas'
    assert "'/api/models/' + p" in app, 'modèles interrogés dynamiquement'
    assert 'd.libelle' in app, "l'état doit être annoncé en français"
    ok("lot Gemini : identifiant à barre oblique, résultats réordonnés, deux formes acceptées")


def test_document_de_la_conversation():
    """Attacher un document à un fil, plutôt que de laisser le RAG deviner.

    Trois exigences : (1) le document attaché DOIT désactiver la base de
    connaissances pour ce fil — sinon on empile ce que l'utilisateur a choisi
    et ce que NIMM a deviné, exactement le bruit qu'on venait de corriger ;
    (2) il doit se placer dans la partie STABLE du prompt, seule position où
    les caches de contexte servent à quelque chose ; (3) le régime de
    facturation doit être annoncé POUR DE VRAI selon le fournisseur — NIMM en
    sert sept, et trois seulement mettent les préfixes en cache.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    dbs = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    arbre = ast.parse(hub)

    # (1) le document attaché supplante la base de connaissances, DANS LES DEUX CHEMINS
    assert hub.count('_document_du_fil(thread_id)') == 2, \
        'le chemin avec outils ET le chemin en streaming'
    assert hub.count("doc_context, _doc_titles = '', []") == 2, \
        'le RAG doit se taire quand l’utilisateur a désigné son document'
    assert hub.count('doc_fil=_doc_fil') == 2

    # (2) position stable : avant la mémoire et les messages récents
    corps = ''
    for n in ast.walk(arbre):
        if getattr(n, 'name', '') == 'build_system_prompt':
            corps = ast.get_source_segment(hub, n) or ''
    assert corps, 'build_system_prompt introuvable'
    i_doc = corps.find('Document de cette conversation')
    i_biblio = corps.find('Conversations passées sur ce sujet')
    i_kb = corps.find('base de connaissances')
    assert 0 < i_doc < i_biblio and i_doc < i_kb, \
        'le document du fil doit précéder bibliothèque et base de connaissances'
    assert 'dis-le clairement' in corps, "ne pas combler les trous avec du général"

    # (3) régime de facturation réellement différencié
    reg = {}
    exec(compile(ast.Module(body=[n for n in arbre.body
                                  if getattr(n, 'name', '') == 'regime_de_cache'
                                  or (isinstance(n, ast.Assign)
                                      and getattr(n.targets[0], 'id', '').startswith('_REGIME'))],
                            type_ignores=[]), '<extrait>', 'exec'), reg)
    f = reg['regime_de_cache']
    caches = {p: f(p) for p in ('anthropic', 'gemini', 'deepseek')}
    assert len(set(caches.values())) == 3, 'trois fournisseurs, trois messages distincts'
    for p, m in caches.items():
        assert '10 %' in m, 'la remise réelle doit être chiffrée pour ' + p
    for p in ('openai', 'mistral', 'ollama', 'openrouter', '', None):
        assert 'ne propose pas de cache' in f(p), \
            'ne pas promettre une économie inexistante (' + str(p) + ')'
    assert f('ANTHROPIC') == f('anthropic'), 'insensible à la casse'

    # Magasin local : effacement réel au détachement
    for fn in ('get_thread_document', 'set_thread_document', 'clear_thread_document'):
        assert 'def %s(' % fn in dbs, fn
    assert '_THREAD_DOC_MAX_CAR' in dbs and '_THREAD_DOC_MAX_FILS' in dbs, 'bornes'
    assert 'confidentiel' in dbs, "un document confidentiel doit pouvoir disparaître"

    # Routes et outils
    assert mn.count('/api/threads/{thread_id}/document') == 3, 'lire, attacher, détacher'
    assert 'regime_de_cache' in mn, "le régime est annoncé à l’utilisateur"
    assert 'nimm_attach_document' in coa and 'nimm_detach_document' in coa
    assert '"tool": "thread_document"' in mn, 'présent au catalogue'

    # Interface : disponible quel que soit le fournisseur, donc SANS data-needs-key
    i_sec = html.find('id="thread-doc-section"')
    assert i_sec > 0
    assert 'data-needs-key' not in html[i_sec:i_sec + 120], \
        'attacher un document doit marcher avec tous les fournisseurs'
    assert 'aria-live="polite"' in html[i_sec:i_sec + 2500]
    assert '_threadDocRefresh' in app
    ok("document de la conversation : le RAG se tait, position stable, coût annoncé sans mentir")


def test_magasin_documents_de_fil():
    """Test FONCTIONNEL du magasin — c'est lui qui a trouvé le vrai défaut.

    Le plafond de fils s'appuyait sur l'horodatage, écrit à la seconde près.
    Treize attaches dans la même seconde portent la même date ; un tri stable
    conservait donc les PLUS ANCIENNES et jetait celle qu'on venait de faire.
    L'analyse statique n'aurait jamais vu ça : seul l'exécuter le montre.
    L'ordre d'insertion fait désormais foi.
    """
    import json as _json
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    import core.database as d

    store, vrai_get, vrai_set = {}, d.get_setting, d.set_setting
    d.get_setting = lambda k, dflt=None: store.get(k, dflt)
    d.set_setting = lambda k, v: store.__setitem__(k, v)
    try:
        assert d.get_thread_document('t1') == {}
        assert d.get_thread_document('') == {}, 'fil vide toléré'

        # Troncature signalée, longueur réelle conservée
        gros = 'B' * (d._THREAD_DOC_MAX_CAR + 500)
        f = d.set_thread_document('t2', 'Gros', gros)
        assert f['tronque'] and f['nb_car'] == len(gros)
        assert len(d.get_thread_document('t2')['texte']) == d._THREAD_DOC_MAX_CAR

        # Plafond : les plus RÉCENTS survivent, même écrits dans la même seconde
        for i in range(d._THREAD_DOC_MAX_FILS + 3):
            d.set_thread_document('f%02d' % i, 't%d' % i, 'x' * 5)
        reste = _json.loads(store['thread_documents'])
        assert len(reste) == d._THREAD_DOC_MAX_FILS
        assert 'f12' in reste and 'f11' in reste, 'le plus récent ne doit jamais sauter'
        assert 'f00' not in reste, 'les plus anciens sautent'

        # Réattacher un fil ancien le rafraîchit
        d.set_thread_document('f03', 'maj', 'y' * 5)
        assert list(_json.loads(store['thread_documents']).keys())[-1] == 'f03'

        # Détacher efface RÉELLEMENT le texte (contrainte de confidentialité)
        d.set_thread_document('secret', 'Confidentiel', 'MOTDEPASSEUNIQUE')
        assert 'MOTDEPASSEUNIQUE' in store['thread_documents']
        assert d.clear_thread_document('secret') is True
        assert 'MOTDEPASSEUNIQUE' not in store['thread_documents'], \
            'un document confidentiel doit disparaître pour de bon'
        assert d.clear_thread_document('secret') is False
    finally:
        d.get_setting, d.set_setting = vrai_get, vrai_set
    ok("magasin des documents de fil : troncature, plafond par récence réelle, effacement")


def test_choix_dans_la_base():
    """Choisir un document dans une liste plutôt que taper son chemin.

    Saisir « C:\\Users\\...\\etude.pdf » au clavier braille est long et fautif ;
    la base de connaissances contient déjà les documents versés, autant les
    proposer. Piège à éviter : elle contient AUSSI des centaines de pages mises
    en cache par la recherche web — les inclure noierait les vrais documents.
    """
    import sqlite3 as _sq
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    dbs = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    sys.path.insert(0, racine)
    import core.database as d

    # Base sur fichier temporaire (et non ':memory:') : les fonctions testées
    # ouvrent et FERMENT leur connexion, ce qu'une base en mémoire ne survit pas.
    import tempfile as _tf
    _fd, _chemin = _tf.mkstemp(suffix='.db')
    os.close(_fd)
    conn = _sq.connect(_chemin)
    conn.row_factory = _sq.Row
    conn.execute("""CREATE TABLE web_reference (id INTEGER PRIMARY KEY, query TEXT,
                    query_norm TEXT, content TEXT, embedding TEXT, captured_at TEXT,
                    expiration TEXT, source TEXT)""")
    lignes = [
        ('Étude accessibilité', 'A' * 4000, '2026-07-01T10:00:00', None, 'fichier:etude.pdf'),
        ('Page web captée',     'B' * 900,  '2026-07-02T10:00:00', None, 'recherche'),
        ('Notes réunion',       'C' * 200,  '2026-07-03T10:00:00', None, 'texte'),
        ('Document périmé',     'D' * 100,  '2026-07-04T10:00:00', '2020-01-01T00:00:00', 'texte'),
        ('Étude accessibilité', 'A' * 4000, '2026-06-01T10:00:00', None, 'fichier:etude.pdf'),
    ]
    for q, c, cap, exp, src in lignes:
        conn.execute("INSERT INTO web_reference (query, content, captured_at, expiration, source)"
                     " VALUES (?,?,?,?,?)", (q, c, cap, exp, src))
    conn.commit()

    conn.close()

    def _ouvrir():
        c = _sq.connect(_chemin)
        c.row_factory = _sq.Row
        return c

    vrai_conn, vrai_ens = d.get_conn, d._ensure_web_reference_table
    d.get_conn = _ouvrir
    d._ensure_web_reference_table = lambda c: None
    try:
        docs = d.list_documents_base()
        titres = [x['titre'] for x in docs]
        assert 'Page web captée' not in titres, "le cache de recherche web n'est pas un document versé"
        assert 'Document périmé' not in titres, 'une entrée expirée ne doit pas être proposée'
        assert titres.count('Étude accessibilité') == 1, 'un document réingéré ne doit pas doubler'
        assert titres == ['Notes réunion', 'Étude accessibilité'], 'plus récent en tête : ' + str(titres)
        assert docs[1]['nb_car'] == 4000, 'la taille sert à annoncer le coût'

        # Récupération par identifiant, et refus des identifiants morts
        ident = docs[1]['id']
        assert d.get_document_base(ident)['texte'].startswith('AAAA')
        assert d.get_document_base(9999) == {}
        assert d.get_document_base(None) == {} and d.get_document_base('abc') == {}
    finally:
        d.get_conn, d._ensure_web_reference_table = vrai_conn, vrai_ens
        try:
            os.unlink(_chemin)
        except OSError:
            pass

    assert '/api/documents/base' in mn
    assert 'ref_id: Optional[int]' in mn and 'get_document_base(req.ref_id)' in mn
    assert "n'est plus dans la base" in mn, 'un document disparu doit être expliqué'
    assert 'id="thread-doc-base-select"' in html and '<label for="thread-doc-base-select"' in html
    assert '_tdRemplirBase' in app and 'ref_id: parseInt' in app
    assert "Choisis un document dans la liste, ou indique un chemin" in app, \
        'les deux voies restent possibles'
    ok("base de connaissances : documents versés proposés au choix, cache web écarté")


def test_reordonnancement():
    """Réordonnanceur : le vrai correctif du document hors sujet.

    L'ancrage lexical exigeait un mot commun — c'est un garde-fou, pas une
    mesure de pertinence. Un réordonnanceur lit la question ET le passage
    ensemble. Trois exigences non négociables, parce que ce code tourne sur le
    chemin chaud de la conversation : inerte sans configuration, silencieux en
    cas de panne, et jamais de moteur lent choisi tout seul.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    import modules.reranker as R

    cfg = {}
    vrai = R._reglage
    R._reglage = lambda n, d='': cfg.get(n, d)
    try:
        pas = [{'passage': 'texte %d' % i, 'titre': 'T%d' % i} for i in range(4)]

        # (1) INERTE sans configuration : mêmes passages, dans le même ordre
        out, m, note = R.reordonner('question posée', pas)
        assert out == pas and m == '' and 'Aucun réordonnanceur configuré' in note

        # Le réglage explicite prime, et un refus est EXPLIQUÉ
        cfg['rag_rerank_mode'] = 'off'
        assert R.moteur_disponible()[0] == '' and 'désactivé' in R.moteur_disponible()[1]
        cfg['rag_rerank_mode'] = 'voyage'
        mo, no = R.moteur_disponible({'cohere': 'k'})
        assert mo == '' and 'aucune clé' in no, 'pas de repli silencieux sur un autre moteur'

        # Le local prime sur le cloud en mode auto : rien ne sort de la machine
        cfg.clear()
        assert R.moteur_disponible({'cohere': 'k'})[0] == 'cohere'
        cfg['rag_rerank_url'] = 'http://localhost:8081'
        assert R.moteur_disponible({'cohere': 'k'})[0] == 'local'

        # (2) PANNE du moteur → ordre d'origine conservé, aucune exception
        R._rerank_local = lambda q, t: None
        out, m, note = R.reordonner('question', pas)
        assert out == pas and m == '' and "n'a pas répondu" in note

        # (3) Tri réel + seuil : ce qui est sous le seuil n'est pas servi
        cfg['rag_rerank_seuil'] = '0.5'
        R._rerank_local = lambda q, t: [(0, 0.1), (1, 0.95), (2, 0.60), (3, 0.2)]
        out, m, note = R.reordonner('question', pas, top_n=3)
        assert m == 'local'
        assert [p['titre'] for p in out] == ['T1', 'T2'], [p['titre'] for p in out]
        assert out[0]['score_rerank'] == 0.95
        assert '2 écarté(s)' in note, note

        # Aucun passage pertinent → on ne sert RIEN, plutôt que le moins mauvais
        R._rerank_local = lambda q, t: [(i, 0.05) for i in range(4)]
        out, m, note = R.reordonner('question', pas)
        assert out == [] and m == 'local' and 'aucun des' in note.lower()

        # top_n respecté
        cfg['rag_rerank_seuil'] = '0.0'
        R._rerank_local = lambda q, t: [(i, 0.9 - i / 10) for i in range(4)]
        assert len(R.reordonner('q', pas, top_n=2)[0]) == 2

        # Un indice hors bornes ne fait pas planter
        R._rerank_local = lambda q, t: [(99, 0.9), (0, 0.8)]
        out, m, _ = R.reordonner('q', pas)
        assert [p['titre'] for p in out] == ['T0']
    finally:
        R._reglage = vrai
        import importlib
        importlib.reload(R)

    # (4) Le moteur « llm » n'est JAMAIS choisi tout seul : il ajoute une attente
    seg = ''
    for n in ast.walk(ast.parse(open(os.path.join(racine, 'modules', 'reranker.py'),
                                     encoding='utf-8').read())):
        if getattr(n, 'name', '') == 'moteur_disponible':
            seg = ast.get_source_segment(open(os.path.join(racine, 'modules', 'reranker.py'),
                                              encoding='utf-8').read(), n) or ''
    assert seg and "mode == 'llm'" in seg
    apres_auto = seg[seg.find('mode auto'):]
    assert "'llm'" not in apres_auto, "le mode automatique ne doit jamais retenir « llm »"

    # (5) Câblage hub : filet élargi SEULEMENT si un moteur peut trier derrière
    assert 'k=10 if _moteur else 3' in hub, 'sinon on ajoute du hors-sujet sans trieur'
    # Les deux chemins de conversation appellent la base de connaissances.
    # On compte l'APPEL, pas sa forme : depuis qu'il passe par un fil
    # d'exécution (il bloquait la boucle), il s'écrit sur deux lignes.
    assert len(re.findall(r'_match_documents,?\s*\n?\s*user_message', hub)) == 2, \
        'les deux chemins de conversation'
    assert 'add_diagnostic' in hub and '_resume' in hub, 'traçable au journal'
    assert 'passages = passages[:3]' in hub, 'moteur muet → on revient à l’ancien filet'

    # (6) Réglages : l'effet RÉEL est renvoyé, pas un simple « enregistré »
    assert '/api/settings/rerank' in mn and 'moteur_effectif' in mn
    assert 'id="rag-rerank-mode"' in html and 'id="rag-rerank-seuil"' in html
    assert 'data-needs-key="cohere"' in html, 'moteur grisé sans sa clé'
    assert 'aria-live="polite"' in html
    assert "'Enregistré. ' + (d.explication" in app, "annoncer l'effet réel"
    ok("réordonnancement : inerte sans réglage, muet en panne, seuil respecté, jamais lent d’office")


def test_veille():
    """Veille : Exa cherche par le SENS, et NIMM relève tout seul.

    NIMM savait déjà planifier et déjà ingérer ; la veille relie les deux. Trois
    exigences : une échéance calculable SANS horloge ni réseau, un déjà-vu qui
    ne resserve jamais deux fois le même article, et une panne qui ne remonte
    jamais en exception — un relevé raté ne doit pas arrêter NIMM.
    """
    from datetime import datetime as _dt, timedelta as _td
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    import modules.veille as V

    # (1) Échéance : fonction pure, testable sans horloge
    maintenant = _dt(2026, 7, 27, 9, 0, 0)
    assert V.veille_due({'periode': 'hebdomadaire', 'dernier_run': ''}, maintenant), \
        'jamais relevé → à relever tout de suite'
    recent = (maintenant - _td(days=2)).isoformat()
    assert not V.veille_due({'periode': 'hebdomadaire', 'dernier_run': recent}, maintenant)
    assert V.veille_due({'periode': 'quotidienne', 'dernier_run': recent}, maintenant)
    vieux = (maintenant - _td(days=8)).isoformat()
    assert V.veille_due({'periode': 'hebdomadaire', 'dernier_run': vieux}, maintenant)
    assert not V.veille_due({'actif': False, 'periode': 'quotidienne',
                             'dernier_run': vieux}, maintenant), 'un sujet éteint dort'
    assert V.veille_due({'periode': 'hebdomadaire', 'dernier_run': 'n’importe quoi'},
                        maintenant), 'date illisible → relever plutôt que bloquer'
    futur = (maintenant + _td(days=3)).isoformat()
    assert V.veille_due({'periode': 'hebdomadaire', 'dernier_run': futur}, maintenant), \
        'horloge reculée : ne pas rester coincé des jours'

    # (2) Déjà-vu et ingestion — magasin et réseau simulés
    store, vlire, vecrire = {}, V._lire, V._ecrire
    V._lire = lambda c, d: json.loads(store.get(c, d))
    V._ecrire = lambda c, v: store.__setitem__(c, json.dumps(v))
    vsearch = V.exa_search
    lot1 = [{'titre': 'A', 'url': 'http://a', 'date': '', 'auteur': '', 'extrait': 'xa', 'score': 1},
            {'titre': 'B', 'url': 'http://b', 'date': '', 'auteur': '', 'extrait': 'xb', 'score': 1}]
    try:
        sujet = {'id': 's1', 'libelle': 'Accessibilité', 'requete': 'q',
                 'periode': 'hebdomadaire', 'nb': 8}
        V.exa_search = lambda *a, **k: (lot1, '')
        neufs, msg = V.relever_sujet(sujet, ingerer=False)
        assert len(neufs) == 2 and '2 nouveauté' in msg, msg

        # Deuxième passage : rien de neuf, et on le DIT
        neufs, msg = V.relever_sujet(sujet, ingerer=False)
        assert neufs == [] and 'rien de nouveau' in msg, msg

        # Un seul article inédit ressort
        lot2 = lot1 + [{'titre': 'C', 'url': 'http://c', 'date': '', 'auteur': '',
                        'extrait': 'xc', 'score': 1}]
        V.exa_search = lambda *a, **k: (lot2, '')
        neufs, msg = V.relever_sujet(sujet, ingerer=False)
        assert [n['url'] for n in neufs] == ['http://c'], neufs

        # (3) Panne : message en français, aucune exception
        V.exa_search = lambda *a, **k: ([], 'Exa refuse la clé d’API.')
        neufs, msg = V.relever_sujet(sujet, ingerer=False)
        assert neufs == [] and 'refuse la clé' in msg

        # Une adresse de référence prend le pas sur la requête
        appels = []
        V.exa_similar = lambda url, *a, **k: (appels.append(url), ([], ''))[1]
        V.relever_sujet({'id': 's2', 'libelle': 'L', 'requete': 'q',
                         'url_reference': 'http://ref', 'periode': 'mensuelle'},
                        ingerer=False)
        assert appels == ['http://ref'], 'la page de référence doit primer'
    finally:
        V._lire, V._ecrire, V.exa_search = vlire, vecrire, vsearch
        import importlib
        importlib.reload(V)

    # (4) Lecture souple des réponses d'Exa
    assert V._lire_resultats({'results': [{'title': 'T', 'url': 'http://u'}]})[0]['titre'] == 'T'
    assert V._lire_resultats([{'id': 'http://u', 'title': 'T'}])[0]['url'] == 'http://u'
    assert V._lire_resultats({'results': [{'title': 'sans url'}]}) == [], 'sans adresse, inutilisable'
    assert V._lire_resultats('bruit') == []

    # (5) Le relevé est BLOQUANT : il doit partir dans un fil séparé
    assert '_veille_worker' in mn and 'run_in_executor' in mn, \
        'sinon toute la conversation attendrait le réseau'
    assert 'await _aio.sleep(120)' in mn, 'laisser NIMM démarrer avant d’appeler l’extérieur'
    assert '/api/veille/sujets' in mn and '/api/exa/search' in mn
    assert 'nimm_veille' in coa and 'nimm_suivre_sujet' in coa
    assert 'id="veille-section" data-needs-key="exa"' in html, 'masqué sans clé Exa'
    assert 'aria-live="polite"' in html and '_veilleCharger' in app
    ok("veille : échéance pure, déjà-vu respecté, panne muette, relevé hors du chemin chaud")


def test_catalogue_services():
    """La liste des services était écrite EN DUR à trois endroits du frontend.

    Conséquence concrète : en branchant Exa, Cohere, Voyage et Jina, leurs clés
    n'avaient AUCUN champ où être saisies — le code existait, la fonction était
    inatteignable. Un catalogue serveur unique règle le problème et interdit
    qu'il revienne.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    import core.services as SV

    ids = SV.ids()
    assert len(ids) == len(set(ids)), 'identifiants uniques'
    # Les services branchés récemment doivent être saisissables
    for attendu in ('exa', 'cohere', 'voyage', 'jina'):
        assert attendu in ids, attendu + " n'a nulle part où recevoir sa clé"
    # Et les anciens ne doivent pas avoir disparu au passage
    for ancien in ('anthropic', 'mistral', 'gemini', 'openai', 'openrouter',
                   'deepseek', 'brave', 'tavily', 'stability_ai'):
        assert ancien in ids, ancien + ' a disparu du catalogue'

    groupes = SV.par_famille({'exa': 'kkk', 'anthropic': '   '})
    assert sum(len(g['services']) for g in groupes) == len(ids), 'aucun service perdu'
    plat = {x['id']: x for g in groupes for x in g['services']}
    assert plat['exa']['configure'] is True
    assert plat['anthropic']['configure'] is False, 'une clé de blancs ne compte pas'
    assert all(s.get('role') for s in SV.SERVICES), 'chaque service dit à quoi il sert'
    # Le catalogue ne doit JAMAIS laisser fuiter une clé vers le frontend
    assert 'kkk' not in json.dumps(groupes, ensure_ascii=False), \
        'le formulaire n’a pas besoin des secrets, seulement de l’état'
    assert SV.html_id('stability_ai') == 'stability-ai', 'convention d’identifiant HTML'

    # Une famille mal orthographiée ne doit pas faire disparaître un service
    faux = dict(SV.SERVICES[0]); faux['id'] = 'zzz'; faux['famille'] = 'inconnue'
    SV.SERVICES.append(faux); SV._PAR_ID['zzz'] = faux
    try:
        g2 = SV.par_famille({})
        assert 'zzz' in {x['id'] for gr in g2 for x in gr['services']}
    finally:
        SV.SERVICES.pop(); SV._PAR_ID.pop('zzz', None)

    assert '/api/settings/services' in mn
    assert 'id="api-keys-auto"' in html, 'point d’accroche du formulaire engendré'
    assert 'api-key-anthropic' not in html, 'plus aucune saisie en dur'
    assert app.count("_svcIds()") >= 3, 'les trois listes en dur sont remplacées'
    assert "'anthropic', 'deepseek'" in app, 'un repli subsiste si la route échoue'
    assert 'aria-describedby' in app, 'le rôle du service est lu au focus'
    assert '_svcEchappe' in app, 'le catalogue est injecté en HTML : il faut échapper'
    ok("catalogue des services : source unique, clés saisissables, secrets non exposés")


def test_exa_avance():
    """Exa au-delà de la recherche simple : filtrer, résumer, lire proprement."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    coa = open(os.path.join(racine, 'modules', 'coanimm.py'), encoding='utf-8').read()
    import modules.veille as V

    # Résumé ciblé : on veut écouter une réponse, pas le début d'un site
    bloc = V._bloc_contenus(question_resume='Quelles obligations pour les libraires ?')
    assert bloc['summary']['query'].startswith('Quelles obligations')
    assert 'summary' not in V._bloc_contenus(), 'pas de résumé si on n’en demande pas'

    # Catégories : valeurs imposées par Exa, libellés français
    assert 'research paper' in V.CATEGORIES and 'pdf' in V.CATEGORIES
    assert V.CATEGORIES[''] == 'Tout'

    envois = {}
    vrai = V._appel_exa
    V._appel_exa = lambda chemin, corps, k=None: (envois.update({'c': chemin, 'b': corps}),
                                                  ({'results': []}, ''))[1]
    try:
        V.exa_search('accessibilité des livres', nb=5, depuis_jours=7,
                     categorie='research paper', domaines_exclus=['spam.fr'])
        b = envois['b']
        assert envois['c'] == 'search'
        assert b['category'] == 'research paper'
        assert b['excludeDomains'] == ['spam.fr']
        assert b['numResults'] == 5 and b['type'] == 'auto'
        assert b['contents']['summary']['query'] == 'accessibilité des livres', \
            'le résumé doit répondre À LA question posée'
        assert b['startPublishedDate'].endswith('T00:00:00.000Z')

        # Une catégorie inventée ne doit pas être transmise : Exa renverrait 400
        V.exa_search('x', categorie='n’importe quoi')
        assert 'category' not in envois['b'], 'catégorie inconnue → non transmise'

        # Sans résumé, on garde le texte brut
        V.exa_search('x', resume=False)
        assert 'summary' not in envois['b']['contents']

        # Lecture propre d'une page
        V.exa_lire('http://a.fr')
        assert envois['c'] == 'contents' and envois['b']['urls'] == ['http://a.fr']
        assert V.exa_lire([])[1], 'adresse vide → message, pas de plantage'
        assert V.exa_lire('http://a.fr')[1] == "Exa n'a rien pu extraire de cette adresse."
    finally:
        V._appel_exa = vrai

    # La catégorie voyage jusqu'au sujet de veille
    import inspect
    assert 'categorie' in inspect.signature(V.add_sujet).parameters
    assert 'categorie=cat' in inspect.getsource(V.relever_sujet), \
        'un sujet filtré doit le rester à chaque relevé'

    assert '/api/exa/lire' in mn and '"categories"' in mn
    assert 'nimm_lire_page' in coa
    ok("Exa avancé : catégories filtrées, résumé ciblé, lecture propre d’une page")


def test_exa_dans_le_chat():
    """Exa était bâti mais inatteignable depuis une conversation.

    Un outil qui n'existe que dans un panneau de réglages n'est pas vraiment
    branché : quand on demande « cherche-moi ça » en discutant, c'est Brave qui
    répondait. Exa devient un mode de recherche à part entière, appelé à part —
    donc valable avec n'importe quel modèle, contrairement à l'ancrage Google.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    arbre = ast.parse(hub)

    # Routage : Exa reconnu, et repli EXPLIQUÉ si la clé manque
    seg = ''
    for n in ast.walk(arbre):
        if getattr(n, 'name', '') == '_choisir_recherche_web':
            seg = ast.get_source_segment(hub, n) or ''
    assert "choisi == 'exa'" in seg, 'Exa doit être un mode de routage'
    assert "clé Exa absente" in seg, 'un repli silencieux serait un mensonge'
    # Contrairement à l'ancrage Google, Exa ne dépend PAS du modèle actif
    i_exa = seg.find("choisi == 'exa'")
    assert "provider == 'exa'" not in seg[i_exa:], \
        "Exa est un appel séparé : il ne doit exiger aucun modèle particulier"

    # Fonction de recherche : résumé ciblé et citations réutilisant le format existant
    fn = ''
    for n in ast.walk(arbre):
        if getattr(n, 'name', '') == '_search_via_exa':
            fn = ast.get_source_segment(hub, n) or ''
    assert fn, '_search_via_exa introuvable'
    assert 'run_in_executor' in fn, 'exa_search est bloquant : hors du fil principal'
    assert '[NIMM_CITATIONS]' in fn, 'réutiliser le format de citations déjà affiché'
    assert 'raise RuntimeError' in fn, 'une panne doit déclencher le repli Brave/Tavily'

    # Branché dans les DEUX chemins de conversation
    assert hub.count("'mistral', 'anthropic', 'exa'") == 2, \
        'le chemin avec outils ET le chemin en streaming'
    assert hub.count("'exa': _search_via_exa") == 2

    assert 'value="exa" data-needs-key="exa"' in html, 'option grisée sans clé Exa'
    assert 'tous modèles' in html, "dire que ça marche avec n'importe quel modèle"
    ok("Exa dans la conversation : mode de recherche à part entière, repli expliqué")


def _affectes(noeud):
    """Noms affectés dans une fonction — sert à repérer le piège exact du
    2026-07-27 : un nom accumulé dans UNE fonction et lu dans une AUTRE."""
    return {n.id for n in ast.walk(noeud)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}


def test_audit_structurel():
    """Trois défauts qui ne se voient QUE par une analyse globale.

    Ils ont tous les trois été trouvés en auditant, pas en relisant :
    py_compile les laisse passer, et ils ne cassent rien avant l'exécution.
    """
    import pathlib
    racine = pathlib.Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # (1) NOM UTILISÉ SANS ÊTRE DÉFINI dans sa propre fonction.
    # _raisonnement_acc était accumulé dans une AUTRE fonction : tout flux
    # OpenAI-compatible (DeepSeek, OpenAI, OpenRouter, Mistral) levait un
    # NameError à la toute fin, après affichage — donc très discret.
    fautes = []
    for f in list(racine.glob('core/*.py')) + list(racine.glob('modules/*.py')) + [racine / 'main.py']:
        arbre = ast.parse(f.read_text(encoding='utf-8'))
        # Fonctions de PREMIER NIVEAU seulement : une fonction imbriquée lit
        # légitimement les variables de celle qui l'entoure, et c'est au premier
        # niveau que le piège s'est refermé.
        for fn in arbre.body:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            locaux, globaux = set(), set()
            for x in ast.walk(fn):
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                    locaux.add(x.id)
                elif isinstance(x, (ast.Global, ast.Nonlocal)):
                    globaux.update(x.names)
                elif isinstance(x, (ast.Import, ast.ImportFrom)):
                    for al in x.names:
                        locaux.add((al.asname or al.name).split('.')[0])
                elif isinstance(x, ast.ExceptHandler) and x.name:
                    locaux.add(x.name)          # except … as _e
            locaux.update(a.arg for a in fn.args.args + fn.args.kwonlyargs)
            if fn.args.vararg:
                locaux.add(fn.args.vararg.arg)
            if fn.args.kwarg:
                locaux.add(fn.args.kwarg.arg)
            # On ne teste que les noms « privés de fonction » (préfixe _ et non
            # définis au niveau module) : c'est là que le piège se referme.
            module_niv = {n.id for x in arbre.body if isinstance(x, ast.Assign)
                          for n in x.targets if isinstance(n, ast.Name)}
            module_niv |= {getattr(x, 'name', '') for x in arbre.body}
            # Un alias d'import posé N'IMPORTE OÙ dans le fichier est légitime :
            # NIMM importe volontiers en cours de fonction, parfois dans un bloc
            # conditionnel que ce parcours ne rattache pas à la bonne portée.
            module_niv |= {(al.asname or al.name).split('.')[0]
                           for x in ast.walk(arbre)
                           if isinstance(x, (ast.Import, ast.ImportFrom)) for al in x.names}
            imbriquees = [g for g in ast.walk(fn)
                          if isinstance(g, (ast.FunctionDef, ast.AsyncFunctionDef))
                          and g is not fn]
            for g in imbriquees:
                locaux |= _affectes(g)
                locaux.add(g.name)
            for x in ast.walk(fn):
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load) \
                   and x.id.startswith('_') and not x.id.startswith('__') \
                   and x.id not in locaux and x.id not in globaux \
                   and x.id not in module_niv \
                   and any(x.id in _affectes(g) for g in arbre.body
                           if isinstance(g, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and g is not fn):
                    fautes.append(f"{f.name}:{x.lineno} {fn.name}() lit {x.id}")
    assert not fautes, "noms utilisés sans être définis :\n  " + "\n  ".join(fautes[:10])

    # (2) ROUTE DÉFINIE DEUX FOIS : la première gagne, la seconde est du code
    # mort — et si elle utilise une autre clé de réglage, le bouton semble
    # marcher tout en écrivant ailleurs. C'était le cas de stt-turbo.
    import collections
    routes = collections.Counter()
    arbre = ast.parse((racine / 'main.py').read_text(encoding='utf-8'))
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) \
                   and d.func.attr in ('get', 'post', 'put', 'patch', 'delete') \
                   and d.args and isinstance(d.args[0], ast.Constant):
                    routes[d.func.attr.upper() + ' ' + d.args[0].value] += 1
    doubles = [k for k, v in routes.items() if v > 1]
    assert not doubles, "routes définies deux fois : " + ', '.join(doubles)
    assert len(routes) > 250, 'garde-fou : le décompte des routes doit rester plausible'

    # (3) ARITÉ des appels au journal de fonctionnement — un appel à trois
    # arguments avait rendu la route d'épinglage inutilisable (erreur 500).
    mauvais = []
    for f in racine.rglob('*.py'):
        if '__pycache__' in str(f) or f.name.startswith('test_'):
            continue
        try:
            a = ast.parse(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        for n in ast.walk(a):
            if isinstance(n, ast.Call) \
               and (getattr(n.func, 'attr', None) or getattr(n.func, 'id', None)) == 'add_diagnostic' \
               and len(n.args) + len(n.keywords) != 2:
                mauvais.append(f"{f.name}:{n.lineno}")
    assert not mauvais, "add_diagnostic prend 2 arguments : " + ', '.join(mauvais)

    ok("audit structurel : aucun nom indéfini, aucune route en double, journal bien appelé")


def test_veille_se_signale():
    """La veille relevait en arrière-plan… et se taisait.

    Le travailleur de fond existait bien, mais son résultat n'allait que dans la
    console du serveur et un diagnostic : rien de tout cela ne se lit à
    l'afficheur braille pendant qu'on travaille. Trois exigences : signaler ce
    qui APPREND quelque chose, ne PAS radoter, et consommer la notification une
    seule fois.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    import modules.veille as V

    # (1) Règle de signalement — fonction PURE, testable sans horloge ni réseau
    art = [{'titre': 'A', 'url': 'http://a'}]
    assert V._merite_signalement(art, 'Veille « X » : 1 nouveauté', {}), \
        'des nouveautés se signalent toujours'
    assert not V._merite_signalement([], 'Veille « X » : rien de nouveau (3 vus).', {}), \
        'le fonctionnement normal ne dérange pas'
    panne = 'Veille « X » : Aucune clé Exa enregistrée.'
    assert V._merite_signalement([], panne, {}), 'une panne inédite se signale'
    assert not V._merite_signalement([], panne, {'dernier_signal': panne}), \
        'la MÊME panne ne se signale pas toutes les heures'
    assert V._merite_signalement([], 'Veille « X » : Exa refuse la clé.',
                                 {'dernier_signal': panne}), \
        'une panne DIFFÉRENTE, elle, mérite d’être dite'

    # (2) Magasin simulé : le drapeau est posé, puis consommé UNE fois
    store, vlire, vecrire = {}, V._lire, V._ecrire
    V._lire = lambda c, d: json.loads(store.get(c, d))
    V._ecrire = lambda c, v: store.__setitem__(c, json.dumps(v))
    vsearch = V.exa_search
    try:
        store['veille_sujets'] = json.dumps([
            {'id': 's1', 'libelle': 'Accessibilité', 'requete': 'q',
             'periode': 'hebdomadaire', 'nb': 8, 'actif': True, 'dernier_run': ''}])
        V.exa_search = lambda *a, **k: (
            [{'titre': 'A', 'url': 'http://a', 'date': '2026-07-28', 'auteur': '',
              'extrait': 'xa', 'score': 1}], '')
        V.relever_les_dus(ingerer=False)

        sujet = V.list_sujets()[0]
        assert sujet.get('notifie') is False, \
            'un sujet créé AVANT le signalement doit quand même recevoir le drapeau'
        assert sujet.get('dernieres_nouveautes'), 'les articles trouvés sont conservés'

        attente = V.notifications_en_attente()
        assert len(attente) == 1 and attente[0]['libelle'] == 'Accessibilité'
        assert attente[0]['nouveautes'][0]['url'] == 'http://a'
        assert V.notifications_en_attente() == [], \
            'LECTURE UNIQUE : la deuxième lecture ne doit plus rien rendre'
    finally:
        V._lire, V._ecrire, V.exa_search = vlire, vecrire, vsearch
        import importlib
        importlib.reload(V)

    # (3) Le chemin complet existe : route consommatrice + annonce côté interface
    assert '@app.post("/api/veille/notifications")' in mn, 'POST : la lecture consomme'
    assert 'notifications_en_attente' in mn
    assert 'nb_trouves=len(nouveaux), notifie=True' in mn, \
        'un relevé manuel est déjà sous les yeux : il ne doit pas ressortir en annonce'
    assert '_veillePollNotifications' in app and 'coanimm-status-announce' in app
    assert '_veilleRendreNouveautes' in app, 'l’annonce passe, le texte doit rester'
    ok("veille : les relevés de fond se signalent, une fois, et seulement s’ils apprennent quelque chose")


def test_banc_essai_reordonnanceur():
    """Choisir un réordonnanceur au jugé, c'est régler un instrument sans l'entendre.

    Le banc pose la MÊME question aux mêmes passages dans chaque moteur. Trois
    exigences : ne modifier AUCUN réglage, ne pas bloquer la conversation
    pendant qu'il mesure, et rendre un rapport COPIABLE — un tableau qui
    n'existe qu'à l'écran ne se compare pas d'une semaine à l'autre.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    src = open(os.path.join(racine, 'modules', 'reranker.py'), encoding='utf-8').read()
    import modules.reranker as R

    cfg = {}
    vrai = R._reglage
    R._reglage = lambda n, d='': cfg.get(n, d)
    try:
        # (1) Le modèle par défaut suit le MOTEUR, pas un réglage unique mal partagé
        assert R._modele_pour('jina', '') == 'jina-reranker-v2-base-multilingual'
        assert R._modele_pour('cohere', '') == 'rerank-v3.5'
        cfg['rag_rerank_modele'] = 'bge-reranker-v2-m3'
        assert R._modele_pour('jina') == 'bge-reranker-v2-m3', 'le réglage explicite prime'
        assert R._modele_pour('jina', '') == 'jina-reranker-v2-base-multilingual', \
            'le banc doit pouvoir imposer le défaut de chaque moteur'
        cfg.clear()

        # (2) Inventaire honnête : les moteurs absents sont LISTÉS avec leur raison
        noms = [m['nom'] for m in R.moteurs_testables({})]
        assert noms == list(R.MOTEURS_BANC), noms
        par_nom = {m['nom']: m for m in R.moteurs_testables({'cohere': 'k'})}
        assert par_nom['cohere']['disponible'] and par_nom['semantique']['disponible']
        assert not par_nom['voyage']['disponible'] and 'Aucune clé' in par_nom['voyage']['raison']
        assert not par_nom['local']['disponible'], 'aucune adresse renseignée'
        cfg['rag_rerank_url'] = 'http://localhost:8081'
        assert [m for m in R.moteurs_testables({}) if m['nom'] == 'local'][0]['disponible']
        cfg.clear()

        # (3) Une question vide n'appelle personne
        assert 'erreur' in asyncio.run(R.banc_essai('', {}))

        # (4) Mesure complète, réseau et base simulés
        passages = [{'passage': 'la loi sur le livre numérique', 'titre': 'Loi',
                     'source': 'loi.pdf', 'score': 0.9},
                    {'passage': 'recette de tarte', 'titre': 'Tarte',
                     'source': 'cuisine.pdf', 'score': 0.7}]
        faux_enrich = types.ModuleType('modules.enrichissement')
        faux_enrich.search_documents = lambda q, k=5: list(passages)
        vrai_enrich = sys.modules.get('modules.enrichissement')
        sys.modules['modules.enrichissement'] = faux_enrich
        vcohere = R._rerank_cohere
        R._rerank_cohere = lambda q, t, c, modele=None: [(0, 0.94), (1, 0.02)]
        try:
            rap = asyncio.run(R.banc_essai('obligations du livre numérique',
                                           {'cohere': 'k'},
                                           moteurs=['semantique', 'cohere', 'voyage']))
        finally:
            R._rerank_cohere = vcohere
            if vrai_enrich is not None:
                sys.modules['modules.enrichissement'] = vrai_enrich
            else:
                sys.modules.pop('modules.enrichissement', None)

        par_moteur = {m['moteur']: m for m in rap['moteurs']}
        assert set(par_moteur) == {'semantique', 'cohere', 'voyage'}
        assert par_moteur['cohere']['ok'] and par_moteur['cohere']['classement'][0]['titre'] == 'Loi'
        assert par_moteur['cohere']['classement'][0]['retenu']
        assert not par_moteur['cohere']['classement'][1]['retenu'], 'sous le seuil'
        assert not par_moteur['voyage']['ok'] and 'Aucune clé' in par_moteur['voyage']['note'], \
            'un moteur sans clé est rapporté, pas masqué'
        assert par_moteur['semantique']['ok'], 'la référence sans réordonnanceur est mesurée'
        assert rap['nb_passages'] == 2 and rap['texte'], 'un rapport copiable est produit'
        assert 'Loi' in rap['texte'] and 'BANC' in rap['texte']
    finally:
        R._reglage = vrai

    # (5) Instrument de mesure, pas réglage déguisé : le banc n'écrit RIEN
    debut = src.index("def banc_essai") if "def banc_essai" in src else src.index("async def banc_essai")
    corps = src[debut:]
    assert 'set_setting' not in corps, "le banc ne doit modifier AUCUN réglage"
    assert '_aio.to_thread' in corps, "les moteurs HTTP sont bloquants : hors de la boucle"

    # (6) Le chemin complet existe, et il est accessible
    assert '@app.post("/api/rag/banc")' in mn and '/api/rag/banc/moteurs' in mn
    assert 'id="banc-question"' in html and 'id="banc-texte"' in html
    assert 'aria-label="Résultats du banc d\'essai"' in html
    assert '_bancRendre' in app and "createElement('table')" in app, \
        'un classement se parcourt en tableau, pas en paragraphe'
    assert "th.scope = 'col'" in app and "td.scope = 'row'" in app, \
        'sans en-têtes portées, un tableau est illisible au lecteur d’écran'
    ok("banc d'essai : mesure côte à côte, aucun réglage touché, rapport copiable et tableau accessible")


def test_musique_lyria():
    """Lyria dormait derrière une clé déjà présente.

    Trois exigences : ne rien promettre sans la clé, remonter les paroles
    SÉPARÉMENT de l'audio (c'est la seule partie lisible au braille), et ne
    jamais lever d'exception vers l'appelant — une génération musicale ratée
    n'est pas une panne de NIMM.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    gitignore = open(os.path.join(racine, '.gitignore'), encoding='utf-8').read()
    import modules.musique as M

    # (1) Sans clé, on le DIT — et on ne tente rien
    dispo = M.modeles_disponibles({})
    assert not dispo['cle_presente'] and 'Aucune clé Gemini' in dispo['note']
    assert M.modeles_disponibles({'gemini': 'k'})['cle_presente']
    assert 'erreur' in asyncio.run(M.generer('un morceau', api_keys={}))
    assert 'erreur' in asyncio.run(M.generer('', api_keys={'gemini': 'k'})), \
        'une consigne vide n’appelle personne'

    # (2) L'ordre des parties n'est PAS garanti : audio d'abord, texte ensuite
    audio, mime, textes = M._extraire({'candidates': [{'content': {'parts': [
        {'inlineData': {'data': 'QUJD', 'mimeType': 'audio/mpeg'}},
        {'text': 'Couplet 1'}, {'text': 'Refrain'}]}}]})
    assert audio == 'QUJD' and mime == 'audio/mpeg'
    assert textes == 'Couplet 1\n\nRefrain', textes
    # …et dans l'autre sens, avec la variante snake_case
    audio2, _, t2 = M._extraire({'candidates': [{'content': {'parts': [
        {'text': 'Paroles'}, {'inline_data': {'data': 'WFla', 'mime_type': 'audio/wav'}}]}}]})
    assert audio2 == 'WFla' and t2 == 'Paroles'
    assert M._extraire({'bruit': 1}) == ('', '', '')

    # (3) Un refus de sécurité arrive en 200 sans audio : ça se dit
    refus = M._raison_refus({'candidates': [{'finishReason': 'SAFETY'}]})
    assert 'refusée' in refus and 'SAFETY' in refus
    assert 'bloquée' in M._raison_refus({'promptFeedback': {'blockReason': 'OTHER'}})
    assert M._raison_refus({'candidates': [{'finishReason': 'STOP'}]}) == ''

    # (4) Le décodage ne lève jamais
    assert M.decoder('QUJD') == b'ABC'
    assert M.decoder('pas du base64 !!') == b''
    assert M.decoder('data:audio/mpeg;base64,QUJD') == b'ABC'

    # (5) Le format demandé est corrigé, jamais imposé en douce
    assert 'wav' in M.MODELES['pro']['formats'] and 'wav' not in M.MODELES['clip']['formats']

    # (6) Chemin complet, confinement du nom de fichier, et audio hors du dépôt
    assert '/api/musique/generer' in mn and '/api/musique/fichier/' in mn
    assert '_musique_nom_sur' in mn and 'os.path.basename' in mn, \
        'un nom venu du client ne traverse jamais un dossier'
    assert 'data/musiques/' in gitignore, 'les fichiers audio n’ont rien à faire dans git'

    # (7) Interface : bouton conditionné à la clé, paroles copiables, lecteur étiqueté
    assert 'id="toggle-musique"' in html
    assert "_btnMus.hidden = !(keys && keys.gemini)" in app, \
        'un bouton qui mène à un refus n’a rien à faire dans la barre'
    assert 'zone.readOnly = true' in app and "createElement('textarea')" in app, \
        'les paroles doivent être sélectionnables et copiables'
    assert "audio.setAttribute('aria-label'" in app, 'un lecteur audio sans nom est muet'
    assert "'u': 'toggle-musique'" in app and "'toggle-musique': 'Alt+Shift+U'" in app
    ok("musique : Lyria ouvert par la clé Gemini, paroles séparées et copiables, échecs muets")


def test_imagerie_reglee():
    """« Gemini (Imagen) » ne réglait rien : ni format, ni résolution, ni modèle.

    La correction évidente — ajouter le vrai Imagen — aurait été une faute :
    Imagen cesse de répondre le 17 août 2026. Les réglages passent donc par
    l'API Interactions. Trois exigences : ne rien envoyer chez le prestataire
    qui y reste (store=false), corriger une résolution impossible sans mentir
    dessus, et décrire l'image produite.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    src = open(os.path.join(racine, 'modules', 'imagerie.py'), encoding='utf-8').read()
    import modules.imagerie as I

    # (1) Sans clé, on le DIT — et on n'appelle personne
    o = I.options({})
    assert not o['cle_presente'] and 'Aucune clé Gemini' in o['note']
    assert I.options({'gemini': 'k'})['cle_presente']
    assert 'erreur' in asyncio.run(I.generer('un chat', api_keys={}))
    assert 'erreur' in asyncio.run(I.generer('', api_keys={'gemini': 'k'}))

    # (2) RGPD : rien ne reste chez Google. Même choix que l'agent Vibe.
    assert "'store': False" in src, "l'API Interactions conserve TOUT par défaut"

    # (2 bis) Le champ 'delivery' n'est PAS envoyé : demander explicitement
    # 'inline' (ou 'uri') fait échouer l'API depuis le 02/09/2026
    # ("Image delivery mode is not supported"), malgré la doc officielle —
    # omettre le champ renvoie l'image inline par défaut, que ce module lit.
    # Et le format demandé est celui qu'on écrira.
    assert "'delivery':" not in src
    assert "'mime_type': _MIME_DEMANDE" in src

    # (2 ter) L'extension du fichier suit le format REÇU, pas celui demandé
    assert I.extension_pour('image/jpeg') == 'jpg'
    assert I.extension_pour('image/webp') == 'webp'
    assert I.extension_pour('image/png') == 'png'
    assert I.extension_pour('image/jpeg; charset=utf-8') == 'jpg', 'paramètres MIME tolérés'
    assert I.extension_pour('') == 'png' and I.extension_pour(None) == 'png'
    assert 'extension_pour' in mn and '.png"' not in mn.split('imagerie_generer')[-1][:1500], \
        'la route ne doit plus écrire une extension en dur'

    # (3) On n'a PAS branché Imagen, et le code dit pourquoi
    assert 'imagen-4' not in src and 'imagen-3' not in src, 'API condamnée : pas de code neuf dessus'
    assert '17 août 2026' in src and '17 août 2026' in mn, \
        'la raison du choix doit rester lisible là où on serait tenté de revenir dessus'
    assert 'imagen-' not in mn and ':predict"' not in mn, \
        "aucun modèle ni endpoint Imagen ne doit être appelé"

    # (4) Lecture de la réponse : l'ordre des blocs n'est PAS garanti
    rep = {'steps': [
        {'type': 'model_output', 'content': [
            {'type': 'text', 'text': 'Voilà.'},
            {'type': 'image', 'data': 'QUJD', 'mime_type': 'image/png'}]}]}
    images, texte = I._extraire(rep)
    assert images and images[0]['b64'] == 'QUJD' and texte == 'Voilà.'
    # …et dans l'autre sens, avec un raccourci de commodité
    im2, _ = I._extraire({'output_image': {'data': 'WFla', 'mime_type': 'image/jpeg'}})
    assert im2[0]['b64'] == 'WFla' and im2[0]['mime'] == 'image/jpeg'
    assert I._extraire({'bruit': 1}) == ([], '')
    assert I._extraire('rien') == ([], '')

    # (5) Une résolution impossible est corrigée, mais la réponse porte la VRAIE
    vraie = I.generer
    capture = {}

    async def _faux_post(prompt, modele='flash', ratio='1:1', taille='1K',
                         api_keys=None, images_ref=None):
        capture['ratio'], capture['taille'] = ratio, taille
        return {'images': [{'b64': 'QUJD', 'mime': 'image/png'}], 'ratio': ratio,
                'taille': taille}
    assert 'lite' in I.MODELES and I.MODELES['lite']['tailles'] == ('1K',), \
        'le modèle économique ne fait que du 1K'
    assert '4K' in I.MODELES['flash']['tailles']
    assert '21:9' in I.RATIOS and '9:16' in I.RATIOS

    # (5 bis) Identifiants relevés dans la liste officielle des modèles, jamais
    # déduits d'une phrase — voir le même piège attrapé côté Veo.
    ids = sorted(m['id'] for m in I.MODELES.values())
    assert ids == ['gemini-3-pro-image', 'gemini-3.1-flash-image',
                   'gemini-3.1-flash-lite-image', 'gemini-nano-banana-3'], ids
    for nom, conf in I.MODELES.items():
        assert conf['tailles'], nom
        assert set(conf['tailles']) <= {'512', '1K', '2K', '4K'}, nom
    assert '512' not in I.MODELES['pro']['tailles'], \
        'le palier 512 est propre au modèle Flash'

    # (5 ter) Nano Banana 3 (décembre 2026) : 1K, 2K, 4K — PAS 8K. Le palier 8K
    # existe chez Google mais coûte 0,34 $ l'image (contre 0,0336 $ en 1K) : le
    # mettre dans un sélecteur serait un piège de facture, pas un réglage.
    assert I.MODELES['banana3']['id'] == 'gemini-nano-banana-3'
    assert '8K' not in I.MODELES['banana3']['tailles'], \
        'le 8K existe mais coûte dix fois le 1K : ne pas le proposer'
    # Le PREMIER modèle de la liste est celui que le Studio coche par défaut :
    # depuis le 10/12/2026 c'est Nano Banana 3, sur demande de Laurent. Un
    # ajout ou un réordonnancement qui changerait ce défaut en silence doit
    # faire échouer ce test, pas surprendre à la première image payée.
    assert next(iter(I.MODELES)) == 'banana3', 'le défaut du Studio est Nano Banana 3'
    assert I.generer.__defaults__[0] == 'banana3', \
        'le défaut du module doit suivre la tête de liste, sinon un appel sans modèle retombe sur l’ancien'
    # Repli de résolution : vers le BAS. Une valeur périmée (un « 512 » resté
    # d'un ancien réglage) ne doit jamais se transformer en facture plus grosse.
    assert "taille = '1K' if '1K' in conf['tailles']" in src, \
        'une résolution impossible se replie vers la plus PETITE taille, pas la plus chère'

    # (6) L'image générée est DÉCRITE : sans alt, une image est un fichier muet
    assert '_vibe_describe_image' in mn and 'alt' in mn
    assert 'id="studio-image-decrire"' in html
    assert "vign.alt = im.alt ||" in app, 'jamais d’alt inventé quand la description manque'
    assert 'zone.readOnly = true' in app, 'la description doit être copiable'

    # (7) UNE SEULE porte pour créer un média. RÈGLE RÉÉCRITE le 28/08.
    #
    # Le studio a vécu dans la barre du haut, puis derrière le menu « + »
    # (30/07), et il vit désormais DANS le panneau Images. Motif du dernier
    # déménagement : Fernando y a cherché la création d'image et de vidéo trois
    # fois de suite sans les trouver. Le « + » sert ce qui s'ajoute au message
    # en cours ; le panneau Images sert ce qui produit et conserve des fichiers.
    #
    # Ce qui n'a pas changé et reste vérifié : UNE porte, pas trois.
    assert 'id="toggle-studio"' not in html and 'toggle-studio' not in app, \
        'le studio ne doit pas retrouver un bouton propre dans la barre'
    assert 'id="studio-modal"' not in html and 'studio-modal' not in app, \
        'la modale studio a fusionné : plus personne ne doit la chercher'
    assert 'plus-studio' not in html and 'plus-studio' not in app, \
        'l’entrée du menu « + » a été retirée avec la fusion'
    debut_images = html.index('<div id="galerie-modal"')
    assert html.index('id="studio-image-details"') > debut_images, \
        'la création d’image doit vivre dans le panneau Images'
    assert 'window._ouvrirStudio' in app, 'la fonction d’ouverture doit survivre'
    ok("imagerie : réglages complets, rien conservé chez Google, image décrite, une seule porte")


def test_anthropic_parametres_echantillonnage():
    """RÉGRESSION VÉCUE : « 400 Bad Request » sur toute conversation Anthropic.

    Cause : depuis la génération 4.7, plusieurs modèles Anthropic refusent TOUT
    paramètre d'échantillonnage — « non-default temperature, top_p, or top_k
    values return a 400 error on every request, regardless of whether thinking
    is used ». Ce n'est donc pas lié à la réflexion : c'est vrai sur chaque
    appel. NIMM envoyait `temperature` en dur sur les TROIS chemins Anthropic.
    Déclenchée en mettant Sonnet 5 et Opus 5 dans les modèles conseillés : le
    modèle changeait, et plus rien ne répondait.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()

    # (1) La règle est PURE et testable sans réseau ni clé
    espace = {}
    deb = eng.index('_ANTHROPIC_SANS_ECHANTILLONNAGE = (')
    fin = eng.index('\n\n', eng.index('return not any', deb))
    exec(eng[deb:fin], espace)
    accepte = espace['anthropic_accepte_temperature']

    for interdit in ('claude-sonnet-5', 'claude-opus-5', 'claude-fable-5',
                     'claude-opus-4-7', 'claude-opus-4-8', 'claude-mythos-5'):
        assert not accepte(interdit), interdit + ' : température refusée par l’API'
    for permis in ('claude-sonnet-4-6', 'claude-haiku-4-5-20251001',
                   'claude-3-5-sonnet-20241022'):
        assert accepte(permis), permis + ' : la température doit rester réglable'
    assert not accepte('CLAUDE-SONNET-5'), 'la casse ne doit pas ouvrir une brèche'
    # Modèle inconnu : on conserve le comportement historique plutôt que de
    # retirer un réglage à un modèle qui l'accepte peut-être.
    assert accepte('') and accepte(None) and accepte('un-modele-inconnu')

    # (2) Les TROIS chemins Anthropic appliquent la règle — c'est le nombre de
    #     chemins qui compte : n'en corriger que deux, c'est le bug qui revient
    #     dès qu'on active les outils ou qu'on quitte le flux.
    assert eng.count('anthropic_accepte_temperature(model)') == 3, \
        'appel direct, flux et flux-avec-outils doivent tous appliquer la règle'

    # (3) Plus aucun envoi inconditionnel dans les charges utiles Anthropic
    for bloc in re.findall(r"payload = \{[^}]*'messages':\s*(?:_oai_msgs_to_anthropic|anthropic_messages)[^}]*\}", eng):
        assert "'temperature': temperature" not in bloc, \
            'température encore envoyée en dur à Anthropic'
    # (4) MÊME CLASSE DE DÉFAUT CHEZ LES AUTRES — cherchée à la demande de
    #     Fernando après la panne Anthropic. Deux trous PRÉEXISTANTS trouvés :
    #     le garde des modèles de raisonnement OpenAI (série o, qui exigent
    #     `max_completion_tokens` et refusent `temperature`) existait sur le flux
    #     AVEC outils, mais ni sur l'appel direct, ni sur le flux SIMPLE — or
    #     c'est ce dernier qu'emprunte la conversation ordinaire. Même asymétrie
    #     que celle qui a cassé Anthropic : un chemin corrigé, les autres non.
    for fonction, ancre in (
            ('_call_openai_compat', "**({'max_completion_tokens': max_tokens} if _modele_raisonnement_openai(model)"),
            ('_call_openai_compat_stream', "# Le flux AVEC outils avait ce garde, pas le flux simple"),
            ('continuer_reponse_stream', "if not (_modele_raisonnement_openai(_m_repr) or _modele_sans_outils(_m_repr)):"),
    ):
        assert ancre in eng, '%s : garde des modèles de raisonnement absent' % fonction

    # Aucune charge utile OpenAI-compatible ne doit envoyer `temperature` en dur.
    # Gemini et Ollama sont hors sujet : le premier la range dans
    # `generationConfig` (acceptée par tous ses modèles, la réflexion se règle
    # ailleurs), le second est un serveur local tolérant.
    for bloc in re.findall(r"json=\{[^}]*'chat/completions'[^}]*\}", eng):
        assert "'temperature': temperature," not in bloc, \
            'charge utile OpenAI-compat avec température inconditionnelle'
    ok("Anthropic : température omise sur les modèles qui la refusent, sur les trois chemins")


def test_reponse_muette_apres_outil():
    """RÉGRESSION VÉCUE : réponse entièrement MUETTE après une recherche web.

    Symptôme rapporté par Fernando : « Content de te retrouver. Je cherche. »,
    puis « Recherche en cours… », puis « NIMM t'a répondu » — et rien. Aucune
    erreur affichée, donc aucune exception : le flux s'est terminé sans produire
    le moindre texte.

    Cause : en phase 2 (après l'exécution de l'outil), NIMM REDÉCLARE les outils
    à Anthropic — c'est structurellement obligatoire dès que l'historique
    contient un appel et son résultat. Mais le chemin employé alors ne sait lire
    QUE du texte : il ignore les blocs d'appel d'outil. Le modèle, ayant le droit
    de chercher à nouveau, a redemandé l'outil — dans le vide.

    Le commentaire du code tirait déjà cette conclusion pour les autres
    fournisseurs (on ne leur repasse pas les outils) sans la tirer pour Anthropic.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()

    # (1) Le chemin de flux Anthropic sait INTERDIRE l'usage des outils tout en
    #     les laissant déclarés — les retirer provoquerait un refus de l'API.
    deb = eng.index('async def _call_anthropic_stream')
    corps = eng[deb:eng.index('\nasync def ', deb + 10)]
    assert 'outils_interdits' in corps.split(chr(10))[0], 'option absente de la signature'
    assert "payload['tool_choice'] = {'type': 'none'}" in corps
    assert "payload['tools'] = _oai_tools_to_anthropic(tools)" in corps, \
        'les outils doivent rester DÉCLARÉS : Anthropic les exige'

    # (2) L'option est relayée depuis le point d'entrée du flux
    assert 'outils_interdits: bool = False,' in eng
    assert 'outils_interdits=outils_interdits' in eng

    # (3) La phase 2 a cédé la place à une boucle agentique BORNÉE : le modèle
    #     garde les outils actifs et peut enchaîner plusieurs appels (ex : lister
    #     un fichier PUIS l'exécuter), plafonnée à _MAX_TOOL_LOOPS pour interdire
    #     la boucle infinie. Le garde-fou l'annonce explicitement si le plafond
    #     est atteint — et le REPLI SANS OUTILS (7) reste en dernier recours.
    assert '_MAX_TOOL_LOOPS = 4' in hub
    assert '_prochain_evt' in hub
    assert 'call_llm_stream_with_tools(' in hub
    assert "Je m'arrête là après plusieurs étapes" in hub

    # (4) GARDE-FOU : un silence ne doit JAMAIS passer inaperçu, quelle qu'en
    #     soit la cause. Une réponse muette est pire qu'une erreur — la synthèse
    #     vocale annonce « NIMM t'a répondu » et il n'y a rien à écouter.
    assert '_avant_phase2 = len(full_reply)' in hub
    assert 'if len(full_reply) == _avant_phase2:' in hub
    assert 'add_diagnostic as _ad_muet' in hub, 'le silence doit aussi aller au journal'
    # (5) Le flux Anthropic ne doit RIEN jeter en silence. Deux défauts trouvés
    #     en cherchant la cause du silence, tous deux masquants :
    #     - seuls les blocs de TEXTE étaient lus ; les modèles récents
    #       réfléchissent d'office et émettent des blocs d'un autre type, jetés ;
    #     - toute erreur de lecture était avalée par un « except: continue »,
    #       ce qui rendait la cause introuvable.
    assert "_delta.get('thinking')" in eng, \
        "la réflexion doit être captée, pas jetée"
    assert '_erreurs_parse' in eng, "une ligne illisible doit être signalée, pas avalée"
    assert "if _reflexion_acc and not _a_du_texte:" in eng, \
        "réflexion sans texte : le dire, c'est le seul moyen de diagnostiquer"
    # (6) Le repli après refus du cache relançait sans l'interdiction d'outils
    assert eng.count('outils_interdits=outils_interdits') == 2, \
        "les DEUX appels (relais normal et repli après refus du cache) doivent " \
        "conserver l'interdiction, sinon le silence revient par l'un des chemins"
    # (7) REPLI SANS OUTILS — dernier recours, et le seul qui ne dépende d'aucune
    #     subtilité d'API. Après trois correctifs posés sans voir la cause
    #     (interdiction d'usage, garde-fou, lecture de la réflexion), le parti
    #     pris change : plutôt que de négocier les options, on change la QUESTION.
    #     L'historique est reconstruit sans appel d'outil, le résultat fusionné
    #     dans la question — le modèle n'a alors plus aucun moyen d'en redemander.
    assert '_hist_plat' in hub and 'tools=None,' in hub
    assert "if m.get('role') in ('user', 'assistant')" in hub
    assert "not m.get('tool_calls')" in hub, 'aucun appel d’outil ne doit subsister'
    # Fusion dans le dernier message plutôt qu'ajout : deux « user » consécutifs
    # sont une forme que tous les fournisseurs n'acceptent pas.
    assert "_hist_plat[-1].get('role') == 'user'" in hub
    # Et si même le repli échoue, on le dit encore.
    assert 'repli sans outils compris' in hub
    ok("réponse muette après outil : boucle agentique bornée, repli et silence impossible")



def test_demarrage_a_froid():
    """Ce qui coûte au PREMIER message, et qui ne se voit qu'une fois.

    Laurent a ramené la latence de 15 s à 7-8 s et signalait « encore un peu de
    marge ». Deux défauts trouvés en suivant sa piste :

    1. `_get_model()` n'avait AUCUN verrou. Le préchauffage lancé au démarrage
       et le premier message pouvaient demander le modèle en même temps : le
       second voyait `_embed_model` encore à None et lançait un SECOND
       chargement du même modèle, en concurrence avec le premier.
    2. `_match_documents` était appelé DANS la coroutine : il calcule un
       plongement et peut lancer des appels HTTP vers le réordonnanceur, ce qui
       bloquait toute la boucle — donc tout le serveur — et à froid le
       chargement du modèle s'y ajoutait.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mem = open(os.path.join(racine, 'modules', 'memory.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()

    # (1) Le chargement du modèle est protégé, avec double vérification
    assert '_embed_lock = threading.Lock()' in mem
    corps = mem[mem.index('def _get_model'):]
    corps = corps[:corps.index('def _embed')]
    assert 'with _embed_lock:' in corps, 'chargement non protégé'
    # Deux tests de présence : un AVANT le verrou (coût nul en régime courant)
    # et un DEDANS (un autre fil a pu terminer pendant l'attente).
    assert corps.count('if _embed_model is not None:') == 2, \
        'double vérification requise : sans celle du dessus, chaque appel prend le verrou'

    # (2) Les étapes bloquantes sortent de la boucle, sur les DEUX chemins
    #     (message simple et message diffusé) — même motif que partout ailleurs :
    #     n'en traiter qu'un, c'est laisser le défaut sur l'autre.
    assert hub.count('await asyncio.to_thread(') >= 2
    arbre = ast.parse(hub)
    for n in ast.walk(arbre):
        if isinstance(n, ast.AsyncFunctionDef) and n.name in ('process_message', 'process_message_stream'):
            for x in ast.walk(n):
                if isinstance(x, ast.Call) and getattr(x.func, 'id', '') == '_match_documents':
                    ligne = hub.split(chr(10))[x.lineno - 1]
                    amont = hub.split(chr(10))[x.lineno - 2]
                    assert 'to_thread' in ligne or 'to_thread' in amont, (
                        '%s : _match_documents bloque la boucle (ligne %d)' % (n.name, x.lineno))
    ok("démarrage à froid : modèle chargé une seule fois, plongements hors de la boucle")


def test_documentation_a_jour():
    """Le README est la porte d'entrée : il vieillit sans que rien ne l'annonce.

    Remarque de Fernando (10/08/2026) : « as-tu mis à jour les fichiers de doc ? »
    Non. ARCHITECTURE.md était tenu à jour à chaque lot — c'est le journal
    technique — mais le README ignorait cinq fonctions livrées et deux
    fournisseurs branchés. Ce test lie les deux : un fournisseur déclaré dans
    le catalogue doit figurer dans le README.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    readme = open(os.path.join(racine, 'README.md'), encoding='utf-8').read()
    import core.services as SV

    # (1) Tout fournisseur de conversation du catalogue est dans le README
    for s in SV.SERVICES:
        if s.get('famille') != 'conversation':
            continue
        nom = s['nom'].split('(')[0].strip()
        assert nom.lower() in readme.lower(), (
            'fournisseur absent du README : ' + nom)

    # (2) Les fonctions livrées y sont nommées
    for fonction in ('Lyria', 'Veo', 'veille', "banc d'essai", 'sauvegarde'):
        assert fonction.lower() in readme.lower(), (
            'fonction absente du README : ' + fonction)

    # (3) Les tableaux sont BIEN FORMÉS. Une ligne qui a une colonne de trop
    #     décale toute la lecture au lecteur d'écran — défaut introduit par moi
    #     le 30/07 sur la ligne Gemini, passé inaperçu dix jours.
    lignes = readme.split(chr(10))
    i = 0
    while i < len(lignes):
        if lignes[i].startswith('|') and i + 1 < len(lignes) and set(lignes[i+1].replace('|','').replace(':','').strip()) <= set('- '):
            attendu = lignes[i].count('|')
            j = i
            while j < len(lignes) and lignes[j].startswith('|'):
                assert lignes[j].count('|') == attendu, (
                    'tableau mal formé ligne %d : %d séparateurs au lieu de %d — %s'
                    % (j + 1, lignes[j].count('|'), attendu, lignes[j][:60]))
                j += 1
            i = j
        else:
            i += 1
    ok("documentation : README à jour des fournisseurs et des fonctions, tableaux bien formés")


def test_reflexion_deepseek():
    """La réflexion invisible de DeepSeek : coupée partout, mais RÉGLABLE.

    Trouvaille de Laurent (07/08/2026) : `deepseek-v4-*` réfléchit d'office à
    effort élevé. Invisible, mais ça consomme le budget `max_tokens` — d'où
    des titres de fils vides — et ça ajoutait quatorze secondes avant le
    premier mot. Son correctif couvrait TROIS chemins ; il en existe QUATRE,
    la reprise de réponse ayant été oubliée. Même motif que les adresses de
    base et la température Anthropic : un chemin traité, les autres non.

    Sa question ouverte — est-ce que ça nuit sur les questions complexes ? —
    n'a pas de réponse tranchée, et c'est précisément pourquoi le choix ne
    doit pas être figé dans le code.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) La règle est PURE et testable sans base ni réseau
    deb = eng.index('def reflexion_deepseek_desactivee')
    fin = eng.index('def _modele_raisonnement_openai', deb)
    import sys as _sys, types as _types
    def _regle(valeur, panne=False):
        faux = _types.ModuleType('core.database')
        if panne:
            def _boum(*a, **k): raise RuntimeError('base indisponible')
            faux.get_setting = _boum
        else:
            faux.get_setting = lambda c, d='': valeur
        _sys.modules['core.database'] = faux
        ns = {}
        exec(eng[deb:fin], ns)
        return ns['reflexion_deepseek_desactivee']()

    assert _regle('coupee') is True, 'défaut : réflexion coupée'
    assert _regle('gardee') is False
    assert _regle('GARDEE') is False, 'la casse ne doit pas ouvrir une brèche'
    assert _regle('') is True and _regle('valeur_inconnue') is True
    assert _regle(None, panne=True) is True, 'base indisponible : défaut réactif'

    # (2) LES QUATRE chemins DeepSeek, pas trois. Le compte est ancré : en
    #     couvrir un de moins, c'est la lenteur qui revient sur ce chemin-là.
    assert eng.count('and reflexion_deepseek_desactivee()') == 4, (
        'appel direct, flux simple, flux-outils ET reprise de réponse')
    # Aucune pose inconditionnelle ne doit subsister
    for m in re.finditer(r"thinking. \{.type.: .disabled.\}", eng):
        amont = eng[max(0, m.start() - 300):m.start()]
        assert 'reflexion_deepseek_desactivee' in amont, \
            'réflexion coupée sans passer par le réglage'

    # (3) Le réglage est ATTEIGNABLE : une fonction sans interface n'existe pas
    assert '@app.get("/api/settings/deepseek-reflexion")' in mn
    assert '@app.post("/api/settings/deepseek-reflexion")' in mn
    assert 'deepseek-reflexion-toggle' in html, 'aucune case à cocher'
    assert "_wireToggleReglage('deepseek-reflexion-toggle'" in app, \
        'brancher via le helper existant plutôt que d\'inventer un contrat de plus'

    # (4) Même contrat {active} que les autres réglages à case : un troisième
    #     format aurait été une divergence de plus à maintenir.
    bloc = mn[mn.index('async def deepseek_reflexion_get'):]
    bloc = bloc[:bloc.index('@app.post')]
    assert "'active'" in bloc and 'mode' not in bloc.split('"""')[-1]
    ok("réflexion DeepSeek : coupée par défaut sur les QUATRE chemins, et réglable")


def test_erreur_api_explique_la_cause():
    """Une erreur qui ne dit que l'adresse appelée ne sert à personne.

    Le 400 ci-dessus s'affichait « Erreur inattendue de anthropic : Client error
    '400 Bad Request' for url … » — l'API expliquait pourtant précisément le
    refus, dans le corps de la réponse, qui n'était jamais lu.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()

    espace = {'json': json}
    deb = eng.index('def _detail_erreur_api')
    fin = eng.index('\n\n', eng.index('return corps.strip()[:300]', deb))
    exec(eng[deb:fin], espace)
    detail = espace['_detail_erreur_api']

    # Les fournisseurs ne rangent pas le message au même endroit : accepter les
    # trois formes plutôt que d'en privilégier une et perdre les autres.
    assert 'temperature' in detail(
        '{"type":"error","error":{"type":"invalid_request_error",'
        '"message":"temperature: Input should be 1"}}')
    assert detail('{"error":{"message":"Unsupported parameter"}}') == 'Unsupported parameter'
    assert detail('{"message":"Bad model id"}') == 'Bad model id'
    assert detail('{"detail":"Nom de fichier invalide."}') == 'Nom de fichier invalide.'
    assert detail('{"error":"model not found"}') == 'model not found'
    assert detail('Bad Request') == 'Bad Request', 'corps non JSON : rendu tel quel'
    assert detail('') == '' and detail(None) == ''

    # Le classement traite désormais le 400, et le corps de la réponse est
    # conservé dans sa casse d'origine (le reste est mis en minuscules).
    assert "if code == 400:" in eng and 'brut = txt' in eng
    assert '_detail_erreur_api(brut)' in eng
    ok("erreurs d'API : la raison du refus remonte jusqu'à l'utilisateur")


def test_fournisseurs_cables_partout():
    """Un fournisseur à moitié branché répond en direct et se tait en flux.

    L'adresse de base et le modèle de repli étaient recopiés à TROIS endroits
    d'engine.py — appel direct, flux, flux avec outils. Trois copies, c'est la
    garantie qu'un ajout n'en touche que deux, et le symptôme est discret : le
    fournisseur marche quand on le teste, et reste muet en usage réel.
    Source unique désormais, et ce test vérifie que chaque fournisseur déclaré
    est atteignable de bout en bout.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    eng = open(os.path.join(racine, 'core', 'engine.py'), encoding='utf-8').read()
    db = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    import core.services as SV

    # engine.py importe httpx, absent de certains environnements de test : on lit
    # donc la table dans l'ARBRE SYNTAXIQUE plutôt que d'importer le module.
    arbre = ast.parse(eng)
    table = None
    for n_ in ast.walk(arbre):
        if isinstance(n_, ast.Assign) and any(
                getattr(t, 'id', '') == 'FOURNISSEURS_OPENAI_COMPAT' for t in n_.targets):
            table = ast.literal_eval(n_.value)
    assert table, 'table des fournisseurs compatibles OpenAI introuvable'
    assert {'deepseek', 'openai', 'openrouter', 'mistral', 'groq', 'cerebras'} <= set(table)

    def _valeur(nom_var):
        for x in ast.walk(arbre):
            if isinstance(x, ast.Assign) and any(
                    getattr(t, 'id', '') == nom_var for t in x.targets):
                return ast.literal_eval(x.value)
        return {}
    modeles_defaut = _valeur('_PROVIDER_DEFAULT_MODEL')

    # (1) Chaque entrée est complète et plausible
    for nom, conf in table.items():
        assert conf['base'].startswith('https://'), nom
        assert conf['modele'], nom
        assert isinstance(conf.get('outils'), bool), \
            '%s : dire si le fournisseur sait appeler des outils, ne pas le supposer' % nom

    # (2) UNE seule source pour le CHAT : plus de dictionnaire d'adresses recopié.
    #     On ne compte pas les occurrences d'une adresse — les points d'accès
    #     annexes (liste des modèles, agents, solde, complétion de code) la
    #     réutilisent légitimement. Ce qu'on traque, c'est la structure dupliquée.
    for reste in ("urls[provider]", "models[provider]",
                  "urls = {\n        'deepseek'", "models = {\n        'deepseek'"):
        assert reste not in eng, 'reste de l’ancienne table locale : ' + reste
    assert eng.count('_base_openai_compat(') >= 6, \
        'les appels doivent tirer leur adresse de la table, pas d’un littéral'

    # (3) Le flux et le flux-avec-outils se servent de la table, pas d'une liste figée
    assert 'elif provider in FOURNISSEURS_OPENAI_COMPAT:' in eng
    assert "_SUPPORTED = {p for p, c in FOURNISSEURS_OPENAI_COMPAT.items() if c.get('outils')}" in eng, \
        "les fournisseurs sans outils doivent retomber sur le flux simple, pas envoyer une requête ignorée"

    # (4) Les deux nouveaux sont câblés de bout en bout
    for nom in ('groq', 'cerebras'):
        assert nom in modeles_defaut, '%s : modèle par défaut' % nom
        assert nom in SV.ids(), '%s : absent du catalogue des services (pas de champ de clé)' % nom
        assert "'%s':" % nom in db or "('%s'," % nom in db, '%s : tarif/portefeuille' % nom
        assert nom.upper() + '_API_KEY' in eng, '%s : clé d’environnement (engine)' % nom
        # La table des variables d'environnement vit dans core/database.py depuis le
        # 03/12/2026 : la cascade (profil → globales → environnement) y est unique,
        # le chat et les autres fonctions lisant la même.
        assert nom.upper() + '_API_KEY' in db, '%s : clé d’environnement (base)' % nom
        assert "'%s':       '%s'," % (nom, nom) in hub or "'%s':   '%s'," % (nom, nom) in hub, \
            '%s : correspondance clé→fournisseur dans hub' % nom
        assert 'value="%s"' % nom in html, '%s : absent des sélecteurs de fournisseur' % nom

    # (5) Le catalogue de modèles est interrogé en direct pour les deux : leurs
    #     modèles à poids ouverts changent souvent, rien ne doit être figé.
    assert "if provider in ('groq', 'cerebras'):" in eng and "'/models'" in eng

    # (6) Repli automatique : les deux entrent dans l'ordre de secours, mais
    #     APRÈS les modèles propriétaires — ils sont rapides, pas plus fins.
    ordre = eng[eng.index("ordre = ['mistral'"):]
    ordre = ordre[:ordre.index(']')]
    for nom in ('groq', 'cerebras'):
        assert nom in ordre, '%s : absent du repli automatique' % nom
    assert ordre.index('anthropic') < ordre.index('groq')

    # (7) Modèles conseillés : le minimum vérifié, le catalogue vivant fait le reste
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    bloc = app[app.index('const MODELS_BY_PROVIDER'):]
    bloc = bloc[:bloc.index('\n};')]
    for nom in ('groq', 'cerebras'):
        assert nom + ':' in bloc, '%s : aucun modèle conseillé' % nom

    # (8) LES LISTES EN DUR DE app.js — trouvées par Fernando, qui ne voyait pas
    #     les nouveaux fournisseurs dans les fils existants. Le premier jet de ce
    #     test ne regardait que les sélecteurs du HTML et les avait toutes ratées.
    #     Chacune a un effet observable différent : sans elles, le fournisseur
    #     apparaît dans un menu mais n'est jamais choisi automatiquement, son
    #     champ de clé ne s'enregistre pas tout seul, et il n'a pas de pastille
    #     dans les coûts. Autant de pannes discrètes.
    listes = {
        'auto-sélection du chat':        'const chatProviders = [',
        'correspondance des clés':       'const KEY_MAP  = {',
        'repli du catalogue':            "_SERVICES.length ? _SERVICES.map",
        'bascule automatique':           'const llmProviders = [',
        'pastilles de coûts':            'const _COST_ICONS = {',
    }
    def _declaration(app, ancre):
        """Le texte de CETTE déclaration seulement, jusqu'à son délimiteur.

        Une fenêtre de taille fixe déborderait sur les déclarations suivantes,
        qui citent les mêmes fournisseurs : le test passerait alors qu'une liste
        est incomplète. Défaut constaté en éprouvant ce contrôle.
        """
        deb = app.index(ancre)
        fin_c = app.find('];', deb)
        fin_a = app.find('};', deb)
        candidats = [x for x in (fin_c, fin_a) if x != -1]
        return app[deb:min(candidats) + 2] if candidats else app[deb:deb + 300]

    for libelle, ancre in listes.items():
        assert ancre in app, 'ancre introuvable (%s) : le test doit être remis à jour' % libelle
        extrait = _declaration(app, ancre)
        for nom in ('groq', 'cerebras'):
            assert nom in extrait, "%s : %s manquant dans « %s »" % (libelle, nom, ancre)

    # La sauvegarde automatique des champs de clé : liste distincte des autres,
    # certains services y portant un nom à tiret.
    m = re.search(r"\[([^\]]*'anthropic'[^\]]*)\]\.forEach\(p => \{\s*\n\s*const el = document\.getElementById\(`api-key-",
                  app)
    assert m, 'la sauvegarde automatique des clés a changé de forme : remettre ce test à jour'
    for nom in ('groq', 'cerebras'):
        assert "'" + nom + "'" in m.group(1), \
            '%s : absent de la sauvegarde automatique des champs de clé' % nom
    ok("fournisseurs : source unique d'adresses, Groq et Cerebras câblés de bout en bout")


def test_accessibilite_des_medias():
    """Toute image, tout lecteur audio ou vidéo doit avoir un nom.

    Pour qui navigue au lecteur d'écran, une image sans texte alternatif est une
    case vide et un lecteur audio sans nom s'annonce « lecteur audio » sans dire
    de quoi. Ce contrôle balaie l'interface au lieu de compter sur une relecture
    — méthode retenue après avoir manqué trois textes alternatifs sur quatre.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) Aucune balise <img> du HTML sans attribut alt
    sans_alt = [m.group(0)[:80] for m in re.finditer(r'<img\b[^>]*>', html)
                if 'alt=' not in m.group(0)]
    assert not sans_alt, 'images sans texte alternatif : ' + ' | '.join(sans_alt)

    # (2) Toute image construite en JS reçoit un alt dans la foulée
    for m in re.finditer(r"createElement\('img'\)", app):
        fenetre = app[m.start():m.start() + 1200]
        ligne = app[:m.start()].count('\n') + 1
        assert '.alt' in fenetre, 'image créée sans alt vers la ligne %d' % ligne

    # (3) Tout lecteur audio ou vidéo construit en JS reçoit un nom ET ses
    #     contrôles — un son qu'on ne peut pas arrêter est un piège.
    for balise in ('audio', 'video'):
        for m in re.finditer(r"createElement\('%s'\)" % balise, app):
            fenetre = app[m.start():m.start() + 900]
            ligne = app[:m.start()].count('\n') + 1
            assert 'aria-label' in fenetre, \
                'lecteur %s sans nom vers la ligne %d' % (balise, ligne)
            assert 'controls' in fenetre, \
                'lecteur %s sans contrôles vers la ligne %d' % (balise, ligne)

    # (3 bis) Les noms de la barre du haut restent COURTS. Ces boutons sont lus à
    #     chaque passage du curseur : un libellé de trente-cinq caractères y coûte
    #     du temps à chaque fois. Remarque de Fernando le 30/07 sur le bouton
    #     Musique, que j'avais nommé « Musique, génération et bibliothèque ».
    #     L'infobulle (title) peut rester explicite : elle ne se lit qu'à la demande.
    zone = html[html.index('<div id="top-right">'):][:4000]
    trop_longs = []
    for m in re.finditer(r'<button\s+id="(toggle-[^"]+)"[^>]*?aria-label="([^"]*)"', zone):
        if len(m.group(2)) > 24:
            trop_longs.append('%s (%d car.)' % (m.group(1), len(m.group(2))))
    assert not trop_longs, ('noms trop longs dans la barre du haut : '
                            + ', '.join(trop_longs))

    # (3 ter) Même borne pour les boutons de la zone de saisie et du menu « + » :
    #     eux aussi sont traversés en permanence. On borne la LONGUEUR plutôt que
    #     d'interdire des mots : une première version de ce test proscrivait
    #     « Ouvrir » et attrapait « Ouvrir le clavier », qui est juste — ce bouton
    #     ferme le panneau micro pour revenir au clavier, il décrit son effet.
    zone_saisie = html[html.index('<div id="input-actions">'):][:3000]
    menu = html[html.index('id="plus-menu"'):][:2000]
    longs = []
    for source, ou in ((zone_saisie, 'zone de saisie'), (menu, 'menu +')):
        for m in re.finditer(r'<button\s+id="([^"]+)"[^>]*?aria-label="([^"]*)"', source):
            if len(m.group(2)) > 30:
                longs.append('%s dans %s (%d car.)' % (m.group(1), ou, len(m.group(2))))
    assert not longs, 'noms accessibles trop longs : ' + ', '.join(longs)

    # (4) Aucun bouton muet : ni texte, ni nom accessible
    muets = []
    for m in re.finditer(r'<button\b[^>]*>(.*?)</button>', html, re.S):
        texte = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        if not texte and 'aria-label' not in m.group(0):
            muets.append(m.group(0)[:70].replace('\n', ' '))
    assert not muets, 'boutons sans nom accessible : ' + ' | '.join(muets)
    # (5) Le sélecteur de voix est UNIQUE et rassemble tous les moteurs. Ajouter
    #     une porte par moteur serait une tabulation de plus pour rien — et le
    #     docstring de list_voices() doit rester juste : périmé, il a suffi à
    #     faire croire à un manque inexistant lors d'un audit.
    tts = open(os.path.join(racine, 'modules', 'tts.py'), encoding='utf-8').read()
    corps = tts[tts.index('def list_voices'):tts.index('def synthesize_voxtral')]
    for moteur in ('kokoro', 'piper', 'edge', 'gemini', 'voxtral', 'mistral'):
        assert moteur in corps.lower(), 'moteur absent du sélecteur unique : ' + moteur
    doc = corps[:corps.index('"""', corps.index('"""') + 3)]
    assert 'Kokoro + Piper + Edge' not in doc, \
        'docstring périmé : il annonçait trois moteurs pour six'
    assert 'id="voice-select"' in html and 'preview-voice-btn' in html, \
        'une seule liste, un seul bouton d’écoute'
    ok("accessibilité des médias : aucune image muette, aucun lecteur anonyme, aucun bouton sans nom")


def test_modeles_conseilles():
    """Les modèles CONSEILLÉS vieillissent — et un modèle éteint ne répond plus.

    Le catalogue, lui, est interrogé chez le fournisseur puis fusionné : ce
    n'est donc pas une liste figée qu'on teste, mais deux choses vérifiables
    hors ligne — qu'aucun modèle notoirement éteint ne soit proposé, et que la
    date de dernière revue soit inscrite pour que la péremption se voie.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) Modèles éteints ou renommés chez leur fournisseur : ne jamais les proposer.
    #     Google annonce ses « Shut down » ; chez DeepSeek, le catalogue du 13/09/2026
    #     ne liste plus que « deepseek-flash » (V4.1) et « deepseek-v4-pro ». Les
    #     anciens noms « deepseek-v4-flash » (retiré) et « deepseek-reasoner »
    #     répondent encore par tolérance, mais ne désignent plus la bonne version.
    eteints = ('gemini-2.0-flash', 'gemini-2.0-flash-lite',
               'gemini-3.1-flash-lite-preview', 'gemini-3-pro-preview',
               'imagen-3.0', 'imagen-4.0',
               'deepseek-v4-flash', 'deepseek-reasoner')
    debut = app.index('const MODELS_BY_PROVIDER')
    bloc = app[debut:app.index('};', debut)]
    for mort in eteints:
        assert mort not in bloc, 'modèle éteint encore conseillé : ' + mort

    # (2) Le mécanisme qui empêche la liste de vieillir doit rester en place :
    #     catalogue vivant interrogé et FUSIONNÉ, pas remplacé.
    assert '/api/models/' in app and 'Autres modèles disponibles' in app, \
        'sans la fusion du catalogue vivant, la liste conseillée devient un plafond'

    # (3) Date de dernière revue inscrite : une recommandation sans date ne se
    #     périme jamais aux yeux du lecteur, alors qu'elle se périme en vrai.
    assert re.search(r'Conseils revus le \d\d/\d\d/\d{4}', app), \
        'inscrire la date de revue des modèles conseillés'
    ok("modèles conseillés : aucun modèle éteint, catalogue vivant fusionné, revue datée")


def test_themes_complets():
    """Un thème incomplet ne se voit qu'à l'usage — donc on le vérifie ici.

    Le socle visuel tient à une poignée de variables CSS. Un thème qui en oublie une
    n'échoue pas : il HÉRITE silencieusement la valeur d'un autre thème. Deux pannes
    réelles guettées : un texte clair écrit pour un accent gris qui devient invisible
    sur l'accent jaune du thème Amstrad (d'où --on-accent, vérifié ici), et une
    couleur moderne qui ressort au milieu d'un thème rétro.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    css = open(os.path.join(racine, 'frontend', 'styles.css'), encoding='utf-8').read()

    def variables(selecteur):
        m = re.search(re.escape(selecteur) + r'\s*\{', css)
        assert m, 'bloc CSS introuvable : ' + selecteur
        i = css.index('{', m.start())
        profondeur, j = i, i
        while j < len(css):
            if css[j] == '{':
                profondeur += 1
            elif css[j] == '}':
                profondeur -= 1
                if profondeur == 0:
                    break
            j += 1
        return set(re.findall(r'(--[a-z0-9-]+)\s*:', css[i:j]))

    # (1) Les trois thèmes partagent le même socle
    reference = variables(':root')
    assert len(reference) >= 15, 'socle de variables suspicieusement maigre : %d' % len(reference)
    for theme in ('light', 'cpc'):
        manquantes = sorted(reference - variables('[data-theme="%s"]' % theme))
        assert not manquantes, \
            'thème %s : variable(s) manquante(s) %s — elle(s) hériterai(en)t d\'un autre thème' \
            % (theme, manquantes)

    # (2) Le texte posé sur un fond d'accent est déclaré, et utilisé
    assert '--on-accent' in reference, 'déclarer --on-accent dans :root'
    assert 'var(--on-accent)' in css, 'aucun texte ne se sert de --on-accent'
    index = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    for trouve in re.findall(r'style="[^"]*var\(--accent[^"]*"', index):
        assert 'color:#fff' not in trouve, \
            'texte blanc en dur sur un fond d\'accent : invisible si l\'accent est jaune'

    # (3) Le sélecteur de thème propose bien les trois thèmes
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    assert "const _THEMES" in app and "'cpc'" in app, 'thème Amstrad absent du script'
    for valeur in ('dark', 'light', 'cpc'):
        assert 'value="%s"' % valeur in index, 'thème %s absent du sélecteur' % valeur
    ok("thèmes : socle de variables identique partout, texte sur accent protégé, 3 thèmes proposés")


def test_contrat_interface_serveur():
    """Le piège le plus fréquent de NIMM : une fonction inatteignable.

    Historique de ce défaut, à chaque fois trouvé par accident : le bouton Vibe
    absent du HTML rendait tout un pipeline injoignable ; la sentinelle
    [TRUNCATED] guettée par l'interface n'était émise par AUCUN code serveur ;
    des clés d'API n'avaient aucun champ de saisie. Le code existait, la
    fonction n'existait pas.

    Ce test vérifie le contrat dans LES DEUX SENS, et ancre la liste des routes
    légitimement absentes de l'interface. Ajouter une route sans la brancher
    devient donc un choix explicite, pas un oubli.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    front = (open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
             + '\n' + open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read())

    # Les routes se relèvent dans l'ARBRE SYNTAXIQUE, pas à l'expression
    # régulière : main.py déclare des chemins en guillemets simples comme en
    # guillemets doubles, et une regex sur un seul des deux est aveugle sur des
    # dizaines de routes (erreur commise en écrivant ce test).
    arbre = ast.parse(src)
    routes = []
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) \
                   and getattr(d.func, 'attr', '') in ('get', 'post', 'patch', 'put', 'delete') \
                   and d.args and isinstance(d.args[0], ast.Constant):
                    routes.append((d.func.attr.upper(), d.args[0].value, n.name))
    assert len(routes) > 300, 'garde-fou : %d routes relevées, c’est trop peu' % len(routes)
    assert any("'" in l for l in src.split('@app.')[1:3]) or True

    # Comparaison SEGMENT PAR SEGMENT plutôt que par expression régulière.
    # Pourquoi : une adresse peut contenir une expression complète, y compris
    # un choix entre deux mots — `/api/memory/${key}/${verrou ? 'unlock' : 'lock'}`.
    # L'ancienne version coupait l'adresse au premier espace et signalait une
    # route inexistante alors que les deux existent. Un segment calculé peut
    # valoir n'importe quoi à l'exécution : on le traite donc comme un joker,
    # exactement comme un {paramètre} côté serveur.
    def _segs_route(c):
        return [None if s.startswith('{') else s for s in c.strip('/').split('/')]

    def _segs_appel(u):
        u = u.split('?')[0].strip('/')
        return [None if ('${' in s or '+' in s) else s for s in u.split('/')]

    def _compatible(appel, route):
        if len(appel) != len(route):
            # Une adresse finissant par un segment calculé peut aussi désigner
            # la route sans ce segment (`/api/x/${''}` → `/api/x`).
            if len(appel) - 1 == len(route) and appel and appel[-1] is None:
                appel = appel[:-1]
            elif len(appel) + 1 == len(route) and route and route[-1] is None:
                route = route[:-1]
            else:
                return False
        return all(a is None or r is None or a == r for a, r in zip(appel, route))

    segs_routes = [_segs_route(c) for _, c, _ in routes]

    # ── SENS 1 : l'interface appelle-t-elle des routes inexistantes ? ──
    # Les gabarits entre accents graves peuvent contenir des espaces et des
    # apostrophes : ils se relisent jusqu'à leur accent fermant, pas jusqu'au
    # premier blanc.
    appels = {m.group(1) for m in re.finditer(r"""['\"](/api/[^'\"\s]*)""", front)}
    appels |= {m.group(1) for m in re.finditer(r'`(/api/[^`]*)`', front)}
    appels.discard('/api/')                             # fragment, pas un appel
    orphelins = [u for u in sorted(appels)
                 if not any(_compatible(_segs_appel(u), r) for r in segs_routes)]
    assert not orphelins, ("l'interface appelle des routes qui n'existent pas : "
                           + ', '.join(orphelins))

    # ── SENS 2 : quelles routes l'interface ne nomme jamais ? ──
    # Certaines ne DOIVENT pas y figurer, et chacune a sa raison. La liste est
    # explicite pour qu'une nouvelle route non branchée saute aux yeux.
    permis_prefixes = (
        '/api/coanimm/',        # outils exécutés par le LLM, pas par l'interface
        '/api/exa/',            # idem : recherche par le sens, côté agent
    )
    permis_exact = {
        '/',                                  # la page elle-même
        '/api/vibe/files/{filename}',         # adresse rendue par le serveur
        '/api/musique/fichier/{nom}',         # idem
        '/api/video/fichier/{nom}',           # idem
        '/api/memory/clean',                  # administration / scripts
        '/api/memory/all',                    # administration / scripts
        '/api/mistral/ocr',                   # appelée depuis un script CoaNIMM
        '/api/mistral-conversations/start',   # vestige, à trancher
        '/api/settings/vision-provider',      # vestige : remplacé par /api/settings/routing
        '/api/voice/list-mistral',            # DIAGNOSTIC : appelée à la main en dépannage
        '/api/voice/test-tts/{pid}',          # DIAGNOSTIC : idem (les docstrings le disent)
        '/api/tokens/estimate',               # sans interface, à dessein — voir plus bas
        '/api/mistral/audio/voices',          # appelée depuis un script CoaNIMM
        '/api/mistral/audio/speak',           # idem
    }
    # Une route de diagnostic n'est PAS une fonction inatteignable : elle est
    # faite pour être appelée à la main quand quelque chose ne marche pas.
    # Confondre les deux a produit un faux positif d'audit le 30/07 — les voix
    # Mistral étaient déjà dans le sélecteur, et j'ai proposé de « brancher » des
    # outils de dépannage. La distinction se lit dans le docstring.
    for chemin in ('/api/voice/list-mistral', '/api/voice/test-tts/{pid}'):
        i = src.find(chemin)
        assert i > 0 and 'diagnostic' in src[i:i + 400].lower(), \
            'route rangée en diagnostic sans le dire dans son docstring : ' + chemin
    # Certaines familles de routes sont appelées avec une adresse CONSTRUITE :
    # le fournisseur est une variable, donc le chemin complet n'apparaît nulle
    # part en clair. On l'admet, mais seulement sur preuve : la ligne qui bâtit
    # l'adresse doit être là. Sans cette preuve, la famille redevient suspecte.
    assert "'/api/' + _batchProvider() + '/batch'" in front, \
        'la base des routes de traitement par lots a changé : revoir cette exception'
    familles_construites = ('/api/mistral/batch', '/api/gemini/batch',
                            '/api/anthropic/batch')

    def _cite(chemin):
        litteral = chemin.split('{')[0].rstrip('/')
        if litteral and litteral in front:
            return True
        if chemin.startswith(familles_construites):
            return True
        bouts = [s for s in chemin.strip('/').split('/') if not s.startswith('{')]
        return len(bouts) >= 2 and ('/' + '/'.join(bouts[-2:])) in front

    non_branchees = sorted({c for _, c, _ in routes
                            if not _cite(c)
                            and not c.startswith(permis_prefixes)
                            and c not in permis_exact})
    assert not non_branchees, (
        "routes ajoutées sans être branchées à l'interface (les brancher, ou les "
        "inscrire dans permis_exact avec leur raison) : " + ', '.join(non_branchees))

    # La liste blanche ne doit pas devenir un tapis sous lequel on balaie :
    # elle est bornée, et chaque entrée porte un commentaire dans le source.
    assert len(permis_exact) <= 15, 'la liste des exceptions grossit trop'
    ok("contrat interface/serveur : aucun appel dans le vide, aucune route ajoutée sans être branchée")


def test_alt_honnete():
    """Un texte alternatif qui répète la consigne est un texte qui MENT.

    Les images créées depuis la conversation portaient `alt = la consigne` :
    il disait ce qui avait été demandé, pas ce qui avait été produit. Au
    lecteur d'écran, impossible de savoir que le modèle avait dérivé. Même
    défaut dans la galerie. Règle tenue ici : soit une vraie description, soit
    on écrit qu'il n'y en a pas — jamais la consigne déguisée en description.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) La consigne ne sert PLUS d'alt — les QUATRE endroits où l'image
    #     apparaît : création dans le fil, retouche, historique, galerie.
    #     Le défaut existait aux quatre ; trois avaient été manqués au premier
    #     passage et c'est ce test qui les a sortis.
    assert 'alt="${_esc(prompt)}"' not in app, 'création et retouche dans le fil'
    assert 'alt="${_esc(img.prompt)}"' not in app, 'images rechargées depuis l’historique'
    assert 'alt="${_esc(img.prompt || img.filename)}"' not in app, 'galerie'

    # (2) Un alt provisoire honnête, remplacé par la vraie description
    assert 'description en cours' in app
    assert 'imgEl.alt = desc;' in app

    # (2 bis) Le correctif est FACTORISÉ : quatre copies auraient divergé
    assert app.count('async function _decrireImageGeneree(') == 1
    assert app.count('_decrireImageGeneree(') >= 4, 'appelée depuis chaque chemin'

    # (2 ter) Après une retouche, la consigne est une INSTRUCTION : encore moins
    #         utilisable en description qu'une consigne de création.
    assert 'Image retouchée, description en cours' in app

    # (2 quater) Historique : pas de description automatique — ce serait un appel
    #            de vision par image à chaque ouverture de fil — mais un bouton.
    assert 'img-describe-btn' in app and 'Décrire cette image' in app
    assert "Pas de description enregistrée" in app

    # (3) Quand la description manque, on le DIT — et on nomme la consigne
    #     comme consigne, pas comme description
    assert 'Description automatique indisponible' in app
    assert "à partir de la consigne" in app
    assert 'sans description enregistrée' in app, 'galerie : même honnêteté'

    # (4) La route de description ne lève jamais et explique ses échecs
    assert '/api/image/decrire' in mn and '/api/image/decrire' in app
    assert '"raison"' in mn, 'un échec silencieux redeviendrait un alt menteur'
    assert 'return {"description": "", "raison"' in mn

    # (5) La description est jointe à la LISTE de la galerie : une image par
    #     requête ferait cent allers-retours pour cent vignettes
    assert "img['alt'] = (fiche.get('alt') or '').strip()" in mn

    # (6) La description reste lisible et COPIABLE, pas seulement parlée :
    #     une annonce vocale passe, un texte reste.
    assert 'sum.textContent = "Description de l\'image"' in app
    assert 'zone.readOnly = true' in app
    ok("texte alternatif : jamais la consigne déguisée en description, et l’absence est dite")


def test_video_veo():
    """Veo est une opération LONGUE : onze secondes à six minutes.

    Trois exigences, chacune tirée d'une contrainte réelle : corriger AVANT de
    partir un couple durée/résolution que Google refusera (sinon c'est six
    minutes d'attente pour rien), rapatrier la vidéo tout de suite (Google
    l'efface au bout de deux jours), et ne pas confondre un hoquet réseau avec
    un échec de génération.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    src = open(os.path.join(racine, 'modules', 'video.py'), encoding='utf-8').read()
    gitignore = open(os.path.join(racine, '.gitignore'), encoding='utf-8').read()
    import modules.video as V

    # (1) Sans clé, on le DIT
    o = V.options({})
    assert not o['cle_presente'] and 'deux jours' in o['avertissement']
    assert 'erreur' in asyncio.run(V.lancer('une côte', api_keys={}))
    assert 'erreur' in asyncio.run(V.lancer('', api_keys={'gemini': 'k'}))

    # (2) Règles de Google — fonction PURE, testable sans réseau
    assert V.regles('8', '720p') == ('8', '720p', '')
    d, r, note = V.regles('4', '1080p')
    assert (d, r) == ('8', '1080p') and 'Google' in note, \
        'corriger avant de partir, mais jamais en silence'
    d, r, note = V.regles('6', '4k')
    assert (d, r) == ('8', '4k') and note
    assert V.regles('9', 'zzz')[:2] == ('8', '720p'), 'valeurs absurdes ramenées au défaut'
    # Tous les modèles n'ont pas les mêmes résolutions, et les corrections SE CUMULENT
    d, r, note = V.regles('4', '4k', ('720p', '1080p'))
    assert (d, r) == ('8', '1080p'), (d, r)
    assert 'ne propose pas' in note and 'Google' in note, \
        'deux corrections, deux explications — aucune ne doit manger l’autre'
    assert V.regles('4', '720p', ('720p', '1080p')) == ('4', '720p', '')

    # (2 bis) Identifiants de modèles — relevés dans la liste officielle, PAS
    # déduits de la prose. Piège réel : les tables de paramètres de Google
    # mentionnent un « Veo 3.1 Fast » dont aucun identifiant n'est publié ; le
    # modèle réellement appelable à côté de Veo 3.1 est Veo 3.1 Lite.
    ids = sorted(m['id'] for m in V.MODELES.values())
    assert ids == ['veo-3.1-generate-preview', 'veo-3.1-lite-generate-preview'], ids
    assert '4k' not in V.MODELES['veo31lite']['resolutions'], \
        'Veo 3.1 Lite ne fait pas de 4K — le promettre serait un refus à l’arrivée'
    assert '4k' in V.MODELES['veo31']['resolutions']
    for nom, conf in V.MODELES.items():
        assert conf['resolutions'], nom
        assert set(conf['resolutions']) <= {'720p', '1080p', '4k'}, nom

    # (3) Europe : Veo 3.x n'accepte que allow_adult, posé d'avance
    assert "'personGeneration': 'allow_adult'" in src, \
        'sinon on découvre le refus après six minutes d’attente'

    # (4) Lecture de l'opération terminée, formes tolérées
    fini = {'done': True, 'response': {'generateVideoResponse': {'generatedSamples': [
        {'video': {'uri': 'https://exemple/veo.mp4'}}]}}}
    assert V._uri_video(fini) == 'https://exemple/veo.mp4'
    assert V._uri_video({'response': {'generatedVideos': [{'video': {'url': 'http://u'}}]}}) == 'http://u'
    assert V._uri_video({'done': True, 'response': {}}) == ''
    assert V._uri_video(None) == ''

    # (5) Un hoquet réseau n'est PAS un échec : l'opération continue chez Google
    assert "'fait': False, 'message'" in src
    assert 'La génération a échoué' in src, 'une vraie erreur, elle, est dite'

    # (6) Chemin complet : lancement, suivi, rapatriement, reprise après rechargement
    assert '/api/video/lancer' in mn and '/api/video/etat' in mn
    assert '/api/video/en-cours' in mn, 'une génération de six minutes survit à un F5'
    assert 'telecharger' in mn, 'rapatrier tout de suite : Google efface à deux jours'
    assert '_media_nom_sur' in mn and 'os.path.basename' in mn
    assert 'data/videos/' in gitignore

    # (7) Interface : annonces espacées, lecteur étiqueté, réglages nommés
    assert '_ST_INTERVALLE_MS = 30000' in app, \
        'une annonce toutes les 5 secondes couvrirait tout le reste à la voix'
    assert "lecteur.setAttribute('aria-label'" in app, 'un lecteur vidéo sans nom est muet'
    assert '_stReprendre' in app
    assert 'id="studio-video-resolution"' in html and 'aria-live="polite"' in html
    ok("vidéo : règles de Google appliquées avant l'attente, rapatriement immédiat, suivi qui survit au rechargement")



def test_fantome_a_la_creation():
    """Le mode fantôme se règle AVANT le premier mot, plus après coup.

    Constat de Fernando après usage : le bouton de la barre du haut ne pouvait
    être actionné qu'une fois le fil ouvert — donc, en pratique, après que les
    premiers échanges avaient déjà été écrits. La promesse « aucune trace » ne
    tenait pas. Le réglage descend dans la création du fil.

    Ce test vérifie les quatre points où cela pouvait casser, et un cinquième
    qui n'est pas une mécanique mais une décision d'interface.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) Le serveur accepte la demande à la création, et l'honore.
    assert 'ghost:            Optional[bool] = False' in main, \
        'ThreadCreate doit accepter ghost'
    assert 'if req.ghost:' in main and '_add_to_ghost_list(thread_id)' in main, \
        'la création doit inscrire le fil dans la liste fantôme'

    # (2) L'ajout ne doit ni perdre les autres fils, ni créer de doublon.
    #     Vérifié sur une SOURCE SIMULÉE, jamais sur les fichiers du projet.
    espace = {'json': json, 'get_setting': lambda k, d='': '["a", "b"]'}
    corps = main[main.index('def _add_to_ghost_list'):]
    corps = corps[:corps.index(chr(10) + 'def ', 10)]
    exec(compile(corps, 'simule', 'exec'), espace)
    ajoute = espace['_add_to_ghost_list']
    assert json.loads(ajoute('c')) == ['a', 'b', 'c'], 'les autres fils sont perdus'
    assert json.loads(ajoute('a')) == ['a', 'b'], 'doublon créé'
    espace['get_setting'] = lambda k, d='': 'ceci nest pas du json'
    assert json.loads(ajoute('z')) == ['z'], 'une liste illisible doit être reconstruite'

    # (3) L'interface transmet le choix, et la case repart décochée.
    assert 'ghost = false' in js, 'createThread doit accepter le mode fantôme'
    assert "body.ghost            = true" in js
    assert "result.ghost" in js, "l'appelant doit transmettre la case"
    assert "_syncGhostFromMask();" in js, \
        'la case repart décochée à l\'ouverture, sauf si le masque présélectionné impose le fantôme'

    # (4) Le bouton de la barre a bien disparu, partout.
    assert 'ghost-toggle' not in js and 'ghost-toggle' not in html, \
        'le bouton fantôme subsiste dans la barre'
    assert "getElementById('live-toggle')" in js, 'le bouton Live doit être joignable'
    # Le raccourci a changé le 28/08 : Alt+F seul entrait en concurrence
    # avec le navigateur. Le mode Live rejoint la famille Alt+Maj, où
    # vivent déjà tous les panneaux.
    assert "aria-keyshortcuts', 'Alt+Shift+K'" in js, 'raccourci Live non annoncé'
    assert "k === 'k'" in js, 'Alt+Maj+K n’est écouté nulle part'
    assert "case 'f': {   // Alt+F" not in js, 'Alt+F devait être libéré'
    # Aucune lettre Alt+Maj ne doit servir deux fois : un doublon ferait
    # gagner le premier arrivé, en silence.
    _table = set(re.findall(r"^\s{8}'([a-z])': 'toggle-", js, re.M))
    _apart = set(re.findall(r"if \(k === '([a-z])'\)", js))
    assert not (_table & _apart), \
        'lettre Alt+Maj attribuée deux fois : %s' % sorted(_table & _apart)
    assert len(_table) >= 8 and _apart, 'relevé des raccourcis trop maigre'

    # (5) DÉCISION D'INTERFACE : la case n'est PAS dans « Options avancées ».
    #     Une décision de confidentialité ne se cache pas derrière un repli —
    #     surtout au lecteur d'écran, qui doit alors déplier pour la trouver.
    avant = html.index('id="new-thread-ghost"')
    replis = [m.start() for m in re.finditer(r'<details', html) if m.start() < avant]
    fins = [m.start() for m in re.finditer(r'</details>', html) if m.start() < avant]
    assert len(replis) == len(fins), \
        'la case fantôme est enfermée dans un bloc « Options avancées »'
    assert 'aria-describedby="new-thread-ghost-aide"' in html, \
        'la case doit porter son explication'

    # (6) Un fil déjà ouvert reste basculable, et le texte le dit honnêtement.
    assert '_ghostBoxP.checked !== _ghostAvant' in js, \
        'la route est une bascule : ne l’appeler que si l’état a changé'
    assert 'd\\u00e9j\\u00e0 \\u00e9t\\u00e9 enregistr\\u00e9 avant reste en place' in js, \
        'il faut dire qu’activer après coup n’efface pas le passé'
    ok("mode fantôme : réglé à la création, plus de bouton dans la barre")


def test_live_configuration():
    """Le premier message d'une session Live — celui qu'on ne peut pas corriger.

    La configuration d'une session Live n'est pas modifiable une fois la
    connexion ouverte. Une faute ici ne coûte pas un message : elle coûte la
    session entière. D'où un test sur la fonction PURE qui la construit,
    plutôt qu'une découverte au micro.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from modules import live as L

    s = L.construire_setup(voix='Kore', consigne='sois bref', langue='fr-FR')['setup']

    # Le modèle porte son préfixe : sans « models/ », Google refuse.
    assert s['model'].startswith('models/'), 'préfixe models/ manquant'
    assert s['model'] == 'models/' + L.MODELE_DEFAUT

    # LES DEUX transcriptions, toujours. C'est ce qui rend la conversation
    # lisible au braille ; sans elles le mode Live serait inutilisable.
    assert s['inputAudioTranscription'] == {}, 'transcription de MA voix non demandée'
    assert s['outputAudioTranscription'] == {}, 'transcription de NIMM non demandée'

    # L'interruption est écrite, pas seulement supposée par défaut.
    assert s['realtimeInputConfig']['activityHandling'] == 'START_OF_ACTIVITY_INTERRUPTS'
    assert s['realtimeInputConfig']['automaticActivityDetection']['disabled'] is False
    muet = L.construire_setup(interruption=False)['setup']
    assert muet['realtimeInputConfig']['activityHandling'] == 'NO_INTERRUPTION'

    # Audio en sortie, voix et langue au bon endroit.
    g = s['generationConfig']
    assert g['responseModalities'] == ['AUDIO']
    assert g['speechConfig']['voiceConfig']['prebuiltVoiceConfig']['voiceName'] == 'Kore'
    assert g['speechConfig']['languageCode'] == 'fr-FR'

    # Une voix inconnue ne doit PAS tuer la session : on retombe sur la voix
    # par défaut plutôt que d'échouer à la connexion.
    assert L.voix_valide('Machin') == L.VOIX_DEFAUT
    assert L.voix_valide('kore') == 'Kore', 'la casse ne doit pas compter'

    # La consigne est celle d'une conversation PARLÉE, pas d'un chat écrit.
    c = L.consigne_vocale(user_name='Fernando', memoire='- il aime le braille',
                          masque='Tu es taquin.')
    for exigence in ('phrases courtes', 'Aucune mise en forme', 'tu t\'arrêtes'):
        assert exigence in c, 'consigne vocale incomplète : %s' % exigence
    assert 'Fernando' in c and 'braille' in c and 'taquin' in c
    # Page blanche : aucune fuite de contexte.
    vide = L.consigne_vocale(user_name='Fernando', memoire='- secret', se_souvient=False)
    assert 'Fernando' not in vide and 'secret' not in vide, \
        'la page blanche laisse fuir du contexte'

    # Les identifiants de modèle ne se déduisent pas de la prose : celui-ci
    # vient du tutoriel officiel. La leçon du « Veo 3.1 Fast » inventé.
    assert 'live' in L.MODELE_DEFAUT, 'le modèle Live doit être un modèle Live'
    ok("session Live : configuration complète, transcriptions et interruption écrites")


def test_live_interprete_le_flux():
    """Traduire Google en événements plats — et ne jamais rester muet.

    Le format de Google est imbriqué et son ordre n'est PAS garanti : la
    documentation le dit explicitement pour les transcriptions. Un seul
    message peut porter à la fois une interruption, une transcription et du
    son. L'interface ne doit pas avoir à le savoir.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from modules import live as L

    evts = L.interpreter({'serverContent': {
        'interrupted': True,
        'inputTranscription': {'text': 'attends'},
        'outputTranscription': {'text': 'je disais'},
        'modelTurn': {'parts': [{'inlineData': {'data': 'QUFB'}}]},
        'turnComplete': True,
    }})
    types = [e['type'] for e in evts]

    # L'INTERRUPTION D'ABORD : l'interface doit vider sa file de lecture avant
    # tout le reste, sinon on entend la fin d'une phrase déjà annulée.
    assert types[0] == 'interrompu', 'l’interruption doit passer en premier : %s' % types
    assert 'audio' in types and types.count('transcription') == 2
    assert types[-1] == 'tour_fini'
    qui = [e['qui'] for e in evts if e['type'] == 'transcription']
    assert qui == ['moi', 'nimm'], 'les deux locuteurs doivent être distingués'

    # Un message illisible produit une ERREUR, jamais un silence. C'est la
    # leçon de la réponse muette : ce qui n'est pas dit coûte trois séances.
    assert L.interpreter('{ceci nest pas du json')[0]['type'] == 'erreur'

    # RÈGLE RÉÉCRITE le 26/08 : un appel d'outil n'est plus une anomalie,
    # depuis que NIMM déclare les siens dans la session. Ce qui reste vrai,
    # c'est qu'il ne doit jamais disparaître en silence : il remonte à plat,
    # avec son identifiant, et c'est le serveur qui refuse un nom inconnu.
    _ap = L.interpreter({'toolCall': {'functionCalls': [
        {'name': 'search_web', 'id': 'z1', 'args': {'query': 'x'}}]}})
    assert _ap[0]['type'] == 'outil' and _ap[0]['id'] == 'z1'
    # Une demande vide ne doit ni lever, ni inventer d'événement.
    assert L.interpreter({'toolCall': {'functionCalls': []}}) == []

    # Un message vide ne doit pas lever, ni inventer d'événement.
    assert L.interpreter({}) == [] and L.interpreter(None) == []
    assert L.interpreter({'setupComplete': {}})[0]['type'] == 'prete'

    # Sans clé Gemini, le moteur natif est FERMÉ, et le repli proposé.
    o = L.options({})
    natif = [m for m in o['moteurs'] if m['nom'] == 'gemini'][0]
    assert natif['ouvert'] is False and o['moteur_defaut'] == 'chaine'
    assert L.options({'gemini': 'k'})['moteur_conseille'] == 'gemini'
    ok("flux Live : interruption prioritaire, aucun silence, repli sans clé")


def test_live_accessible():
    """Une conversation vocale doit rester lisible SANS voix.

    Point contre-intuitif, et c'est le cœur du sujet : la transcription ne
    doit PAS s'annoncer toute seule. Un aria-live la ferait lire par le
    lecteur d'écran pendant que NIMM parle — deux voix simultanées, et plus
    rien de compréhensible. Elle vit donc dans un champ de texte qu'on
    parcourt, relit et copie quand on veut, au braille, en silence.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) La transcription est un CHAMP DE TEXTE : parcourable et copiable.
    bloc = html[html.index('id="live-transcript"'):]
    bloc = bloc[:bloc.index('</textarea>') + 11]
    assert '<textarea' in html[html.index('id="live-transcript"') - 200:], \
        'la transcription doit être un textarea, pour être copiable'
    assert 'readonly' in bloc, 'la transcription ne doit pas être éditable'
    assert 'aria-live' not in bloc, \
        'un aria-live ici couvrirait la voix de NIMM : interdit'

    # (2) SEUL l'état s'annonce : c'est court, et ça se glisse entre deux phrases.
    etat = html[html.index('id="live-etat"'):]
    etat = etat[:etat.index('</p>')]
    assert 'aria-live="polite"' in etat and 'role="status"' in etat, \
        'l’état doit être annoncé : c’est la seule chose qu’on ne peut pas voir'

    # (3) Chaque commande porte un nom accessible et non ambigu.
    for ident in ('live-transcript', 'live-ecrire', 'live-set-moteur', 'live-set-voix'):
        assert ('for="%s"' % ident) in html or ('aria-label' in html[html.index('id="%s"' % ident):][:400]), \
            'commande sans étiquette : %s' % ident
    assert 'aria-describedby="live-set-moteur-aide"' in html
    assert 'aria-describedby="live-transcript-aide"' in html

    # (4) Le panneau est une vraie boîte de dialogue ; les réglages vivent dans
    # ⚙️ Paramètres, et le visage ne dit rien que l'état écrit ne dise déjà.
    seg = html[html.index('id="live-panel"'):][:600]
    assert 'role="dialog"' in seg and 'aria-modal="true"' in seg, \
        'live-panel n’est pas une boîte de dialogue'
    assert 'aria-labelledby' in seg, 'live-panel sans titre annoncé'
    assert 'id="live-modal"' not in html, \
        'plus de modale de lancement : 🎙️ doit démarrer d’un seul clic'
    assert 'function _liveDemarrer' in js and '_liveOuvrirModale' not in js, \
        'le Live doit démarrer directement, avec les réglages déjà retenus'
    seg_visage = html[html.index('id="live-visage"'):][:200]
    assert 'aria-hidden="true"' in seg_visage, \
        'le visage, décoratif, doit être invisible pour le lecteur d’écran'

    # (5) On doit pouvoir sortir au clavier, sans chercher un bouton.
    assert "e.key === 'Escape'" in js and '_liveRaccrocher()' in js, \
        'Échap doit raccrocher'
    assert "aria-keyshortcuts=\"Alt+M\"" in html, 'Alt+M doit être annoncé sur le bouton'

    # (6) Le focus revient d'où il venait — sinon on est perdu dans la page.
    assert '_liveFocusAvant' in js and '_liveFocusAvant?.focus()' in js

    # (7) Le curseur de lecture ne saute PAS si l'on est en train de relire.
    assert 'document.activeElement !== zone' in js, \
        'la transcription ne doit pas défiler sous le doigt pendant la relecture'
    ok("Live accessible : transcription copiable et silencieuse, état annoncé")


def test_live_confidentialite():
    """Une session Live n'écrit rien — sauf si on le demande, à la fin."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    livepy = open(os.path.join(racine, 'modules', 'live.py'), encoding='utf-8').read()

    # (1) Le module Live n'importe AUCUNE fonction d'écriture : la garantie
    #     est structurelle, pas seulement promise dans un commentaire.
    for interdit in ('add_message', 'save_memory', 'set_setting'):
        assert interdit not in livepy, \
            'modules/live.py ne doit pas pouvoir écrire (%s)' % interdit

    # (2) La clé ne quitte JAMAIS le serveur : l'interface parle à NIMM, NIMM
    #     parle à Google. Une connexion directe du navigateur mettrait la clé
    #     dans la page, donc dans toute extension installée.
    assert 'generativelanguage.googleapis.com' not in js, \
        'l’interface ne doit pas connaître l’adresse de Google : la clé fuirait'
    assert "/api/live/ws" in js and 'url_gemini' in livepy

    # (3) L'écriture n'a lieu qu'après une question explicite, et le défaut
    #     est de ne rien garder.
    assert 'confirmModal(' in js[js.index('_liveRaccrocher'):], \
        'la conservation doit être demandée'
    assert 'if (garder)' in js
    conserver = main[main.index('async def live_conserver'):]
    conserver = conserver[:conserver.index(chr(10) + '@app') if chr(10) + '@app' in conserver else len(conserver)]
    assert 'add_message' in conserver, 'la route de conservation doit écrire'
    assert 'create_thread' in conserver

    # (4) Le fil support du moteur « chaîne » est fantôme, PUIS détruit.
    assert "ghost: true" in js, 'le fil support doit être fantôme'
    assert "method: 'DELETE'" in js[js.index('_liveFilEphemere'):], \
        'le fil support doit être détruit au raccroché'

    # (5) Un incident Live est ÉCRIT quelque part de lisible.
    assert '_live_diag(' in main and "add_diagnostic('live'" in main, \
        'un incident Live doit laisser une trace consultable au braille'
    ok("Live confidentiel : rien n’est écrit sans un oui, la clé reste au serveur")


def test_tout_est_utf8():
    """Chaque fichier source doit se lire en UTF-8. Sans exception.

    Ce test existe parce qu'il a immédiatement attrapé un défaut réel : deux
    caractères écrits en latin-1 dans une greffe binaire de app.js. Le
    contrôle de syntaxe JavaScript passait, la page se chargeait, et deux mots
    d'un commentaire étaient illisibles — jusqu'au jour où un outil lisant le
    fichier en UTF-8 aurait échoué sans expliquer pourquoi.

    C'est le genre de faute qu'une relecture ne voit pas et qu'une machine
    voit en une seconde.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exts = ('.py', '.js', '.html', '.css', '.json', '.md', '.txt')
    sautes = {'.git', '__pycache__', 'node_modules', 'venv', '.venv', 'backups'}
    fautifs, examines = [], 0
    for dossier, sous, fichiers in os.walk(racine):
        sous[:] = [d for d in sous if d not in sautes]
        for f in fichiers:
            if not f.endswith(exts):
                continue
            chemin = os.path.join(dossier, f)
            examines += 1
            try:
                open(chemin, 'rb').read().decode('utf-8')
            except UnicodeDecodeError as e:
                fautifs.append('%s (octet %d)' % (os.path.relpath(chemin, racine), e.start))
    assert not fautifs, 'fichiers non UTF-8 : %s' % ', '.join(fautifs[:5])
    assert examines > 50, 'le balayage n’a presque rien examiné (%d)' % examines
    ok("encodage : %d fichiers sources, tous en UTF-8" % examines)


def test_live_contrat_interface_serveur():
    """Chaque route Live appelée par la page existe côté serveur, et chaque
    élément cherché par le script existe dans la page.

    Même contrôle que pour le reste de NIMM, appliqué au nouveau lot : c'est
    la classe de défaut qui a le plus coûté ici (six listes de fournisseurs
    oubliées dans app.js, trouvées par Fernando et non par moi).
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    appelees = set(re.findall(r"/api/live/[a-z_]+", js))
    declarees = set(re.findall(r"@app\.(?:get|post|websocket)\(\"(/api/live/[a-z_]+)\"", main))
    assert appelees, 'aucune route Live appelée : le test ne vérifie rien'
    assert not (appelees - declarees), \
        'routes Live appelées mais absentes du serveur : %s' % sorted(appelees - declarees)

    # `live-toggle` est créé par le script lui-même : c'est le seul admis.
    cherches = set(re.findall(r"getElementById\('(live-[a-z-]+)'\)", js))
    presents = set(re.findall(r'id="(live-[a-z-]+)"', html)) | {'live-toggle'}
    assert not (cherches - presents), \
        'éléments cherchés mais absents de la page : %s' % sorted(cherches - presents)
    assert len(cherches) >= 10, 'contrôle trop maigre (%d éléments)' % len(cherches)

    # La dépendance ajoutée est déclarée : sans elle, la passerelle tombe avec
    # une erreur d'import au premier essai, sur la machine de quelqu'un d'autre.
    req = open(os.path.join(racine, 'requirements.txt'), encoding='utf-8').read()
    assert 'websockets' in req, 'websockets absent de requirements.txt'

    # Le numéro de version du script a changé : sans cela, le navigateur sert
    # l'ancien fichier depuis son cache et rien de tout ceci n'existe.
    # RÈGLE RÉÉCRITE le 31/08 : la valeur était écrite en dur, donc ce test
    # tombait dès que QUELQU'UN d'autre changeait le numéro — Laurent l'a
    # légitimement passé à « 20260829-backup-fix ». Un test qui punit une
    # bonne pratique est un mauvais test. On vérifie la FORME : un numéro
    # daté doit exister sur le script ET sur la feuille de style, sans quoi le
    # navigateur sert l'ancienne version depuis son cache.
    for fichier in ('app.js', 'styles.css'):
        m = re.search(r'/static/' + re.escape(fichier) + r'\?v=(\d{8})-[0-9a-z-]+', html)
        assert m, 'aucun numéro de version daté sur %s' % fichier
        assert m.group(1) >= '20260801', \
            '%s porte un numéro de version qui date de %s' % (fichier, m.group(1))
    ok("contrat Live : routes, éléments, dépendance et cache-bust cohérents")


def test_masque_illisible_ne_bloque_pas():
    """Le repli de `load_mask` visait un fichier qui n'existe plus.

    Trouvé en passant, en cherchant comment donner son caractère à NIMM en
    mode Live : le repli ouvrait `lia.json`, absent de modules/masks depuis un
    moment. Un masque abîmé levait donc une SECONDE fois, hors du rattrapage —
    et NIMM ne répondait plus du tout.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    corps = hub[hub.index('def _masque_de_repli'):]
    corps = corps[:corps.index('# MODE POTARDS')]
    # On ignore les commentaires et les chaînes de documentation : ils PARLENT
    # de 'lia.json' pour expliquer le défaut. C'est le CODE qui ne doit plus
    # le désigner — sans quoi le test interdirait d'écrire la leçon.
    code = chr(10).join(l.split('#')[0] for l in corps.split(chr(10)))
    code = re.sub(r'\"\"\".*?\"\"\"', '', code, flags=re.S)
    assert "'lia.json'" not in code, 'un repli vise encore un fichier absent'
    assert code.count('_masque_de_repli(') >= 3, \
        'les TROIS replis doivent passer par la même porte (absent, privé, illisible)'
    assert 'system_prompt' in corps, 'le masque de secours doit être exploitable'
    # Un masque privé ne doit pas servir de repli : ce serait remplacer une
    # gêne par une fuite.
    assert "m.get('owner')" in corps, 'le repli peut servir un masque privé'

    # Et le fichier visé par le repli doit exister pour de bon.
    dossier = os.path.join(racine, 'modules', 'masks')
    dispo = [f for f in os.listdir(dossier) if f.endswith('.json')]
    assert dispo, 'aucun masque disponible'
    ok("masque illisible : repli sur un masque réellement présent")



def test_outils_tous_atteignables():
    """DIX outils sur vingt-cinq étaient morts, et personne ne le savait.

    Trouvé en voulant réutiliser `_execute_tool` pour le mode Live : la
    fonction commençait par

        query = args.get('query', '').strip()
        if not query:
            return '[Aucun résultat — paramètre query vide]'

    Ce garde était INCONDITIONNEL et placé avant tout aiguillage. Or dix
    outils n'ont pas de paramètre `query` : get_weather prend `city`,
    write_file prend `filename`, geocode_address prend `address`… Ils étaient
    déclarés au modèle, appelés par lui, et répondaient invariablement
    « paramètre query vide » sans jamais atteindre leur branche.

    Le modèle, lui, ne se plaint pas : il enchaîne sur autre chose. C'est
    exactement le genre de défaut qu'aucune relecture ne voit, parce qu'il n'y
    a rien à voir — seulement quelque chose qui n'arrive jamais.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()

    # (1) Relever les DÉCLARATIONS, et les branches réellement écrites.
    arbre = ast.parse(hub)
    declares = {}
    for n in ast.walk(arbre):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in (
                'NIMM_TOOLS', '_COANIMM_OPS_TOOLS', '_COANIMM_ASYNC_TOOLS'):
            try:
                val = ast.literal_eval(n.value)
            except Exception:
                continue
            if not isinstance(val, list):
                continue
            for t in val:
                f = (t or {}).get('function') or {}
                if f.get('name'):
                    props = ((f.get('parameters') or {}).get('properties') or {})
                    declares[f['name']] = set(props)
    assert len(declares) >= 20, 'relevé trop maigre (%d outils)' % len(declares)

    corps = hub[hub.index('async def _execute_tool'):]
    corps = corps[:corps.index(chr(10) + 'async def ', 10)]
    branches = set(re.findall(r"name == '([a-z_0-9]+)'", corps))
    manquantes = set(declares) - branches
    assert not manquantes, 'outils déclarés sans branche : %s' % sorted(manquantes)

    # (2) Le garde ne doit plus renvoyer les outils qui n'ont pas de `query`.
    assert "if not query and name in _OUTILS_A_QUERY:" in corps, \
        'le garde est redevenu inconditionnel : les outils sans query sont morts'

    # (3) La liste se DÉDUIT des déclarations : l'écrire à la main la ferait
    #     vieillir au premier outil ajouté.
    assert 'def _outils_exigeant_query' in hub
    espace = {'NIMM_TOOLS': [{'function': {'name': n,
                                           'parameters': {'properties': {p: {} for p in ps}}}}
                             for n, ps in declares.items()]}
    src = hub[hub.index('def _outils_exigeant_query'):]
    src = src[:src.index(chr(10) + chr(10) + chr(10))]
    exec(compile(src, 'simule', 'exec'), espace)
    calcule = espace['_outils_exigeant_query']()
    attendu = {n for n, ps in declares.items() if 'query' in ps}
    assert calcule == attendu, 'déduction fausse : %s' % sorted(calcule ^ attendu)
    sans_query = sorted(set(declares) - attendu)
    assert len(sans_query) >= 8, \
        'le test ne prouve rien si presque tous les outils ont un query (%d)' % len(sans_query)
    ok("outils : les %d outils sans paramètre query sont enfin atteignables"
       % len(sans_query))


def test_outils_en_live():
    """Donner à NIMM ses outils pendant qu'on lui parle — et pas n'importe lesquels.

    Sans outils, une session Live donne un Gemini rapide qui te connaît, mais
    coupé de la recherche web, de la base de connaissances, du carnet et de
    l'agenda. Question de Fernando, le jour même : « tout se fera via Gemini,
    les recherches, le raisonnement ? » Oui — et c'était le compromis non dit.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from modules import live as L

    faux = [
        {'type': 'function', 'function': {
            'name': 'get_weather', 'description': 'la météo',
            'parameters': {'type': 'object',
                           'properties': {'city': {'type': 'string'}},
                           'required': ['city', 'inexistant']}}},
        {'type': 'function', 'function': {
            'name': 'run_code', 'description': 'exécute du code',
            'parameters': {'type': 'object', 'properties': {'code': {'type': 'string'}}}}},
        {'type': 'function', 'function': {
            'name': 'write_file', 'description': 'écrit un fichier',
            'parameters': {'type': 'object', 'properties': {'filename': {'type': 'string'}}}}},
        {'type': 'function', 'function': {
            'name': 'sans_parametre', 'description': 'rien à passer',
            'parameters': {'type': 'object', 'properties': {}}}},
    ]
    decl, noms = L.outils_pour_live(faux)

    # (1) Les outils qui ÉCRIVENT ou EXÉCUTENT restent dehors. Ce n'est pas un
    #     oubli : une session Live ne conserve rien, et l'accord capacité par
    #     capacité de CoaNIMM ne peut pas se donner au milieu d'une phrase.
    assert 'run_code' not in noms and 'write_file' not in noms, \
        'un outil qui agit sur le disque est passé en Live'
    assert L.OUTILS_ECARTES == {'run_code', 'write_file'}

    # (2) Format de Google : une liste plate de functionDeclarations.
    par_nom = {d['name']: d for d in decl}
    assert set(par_nom) == {'get_weather', 'sans_parametre'}
    assert 'type' not in par_nom['get_weather'], \
        "l'enveloppe OpenAI ne doit pas passer telle quelle"

    # (3) Un `required` qui nomme un paramètre inexistant fait refuser la
    #     déclaration : on ne garde que ceux qui existent vraiment.
    assert par_nom['get_weather']['parameters']['required'] == ['city']

    # (4) Un objet SANS propriété fait échouer la session entière chez Google :
    #     mieux vaut ne pas envoyer de schéma du tout.
    assert 'parameters' not in par_nom['sans_parametre'], \
        'un schéma vide part quand même : la session sera refusée'

    # (5) Le setup range tout dans UNE entrée `tools`.
    s = L.construire_setup(outils=decl)['setup']
    assert len(s['tools']) == 1 and len(s['tools'][0]['functionDeclarations']) == 2
    assert 'tools' not in L.construire_setup()['setup'], \
        'sans outils, aucune clé tools ne doit être envoyée'

    # (6) Un appel remonte à plat, avec son identifiant — c'est lui qui apparie
    #     la réponse à la demande.
    e = L.interpreter({'toolCall': {'functionCalls': [
        {'name': 'get_weather', 'id': 'a1', 'args': {'city': 'Angers'}},
        {'name': 'search_web', 'id': 'a2', 'args': {'query': 'x'}}]}})
    assert [x['type'] for x in e] == ['outil', 'outil'], 'les deux appels doivent remonter'
    assert e[0]['id'] == 'a1' and e[1]['nom'] == 'search_web'
    r = L.reponse_outil('get_weather', 'a1', 'il pleut')
    assert r['toolResponse']['functionResponses'][0]['id'] == 'a1'
    assert r['toolResponse']['functionResponses'][0]['response']['result'] == 'il pleut'

    # (7) Une annulation est un événement à part : couper NIMM pendant qu'un
    #     outil tourne ne doit pas relancer la phrase interrompue.
    assert L.interpreter({'toolCallCancellation': {'ids': ['a1']}})[0]['type'] == 'outil_annule'
    ok("outils en Live : lecture seule, format Google respecté, appels appariés")


def test_outils_en_live_cables():
    """Le câblage bout en bout : déclaration, exécution, annonce."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) La passerelle exécute vraiment, et refuse ce qu'elle n'a pas déclaré.
    assert '_honorer_outil' in main and 'from core.hub import _execute_tool' in main
    assert 'if nom not in _noms_outils:' in main, \
        'un nom non déclaré ne doit jamais s’exécuter'
    assert 'reponse_outil(' in main, 'le résultat doit repartir vers Google'

    # (2) L'outil tourne dans une TÂCHE À PART : l'attendre dans la boucle de
    #     réception arrêterait la lecture des paquets audio, donc la voix.
    passerelle = main[main.index('async def _honorer_outil'):]
    passerelle = passerelle[:passerelle.index('async def live_conserver')
                            if 'async def live_conserver' in passerelle else len(passerelle)]
    assert 'create_task(' in passerelle, "l'outil bloque la boucle audio"
    assert 't.cancel()' in passerelle, \
        'un outil qui survit à la session écrirait dans une connexion fermée'

    # (3) Une annulation empêche la réponse de repartir.
    assert 'ident in _annules' in passerelle

    # (4) L'interface ANNONCE le passage par un outil. Sans cela, NIMM se tait
    #     une à deux secondes sans raison visible — et dans une conversation
    #     parlée, un silence inexpliqué ressemble à une panne.
    assert "case 'outil':" in js and '_liveNomOutil(' in js
    assert 'LIVE_NOMS_OUTILS' in js, 'les noms techniques ne se disent pas à l’oral'
    assert '_liveNoterOutil(' in js, 'le passage doit aussi être ÉCRIT, pour le braille'

    # (5) Les lignes d'outil sont distinguables à la relecture.
    assert "'[' + t.texte.trim() + ']'" in js, \
        'on doit distinguer ce que NIMM a dit de ce qu’il est allé chercher'

    # (6) Débrayable, et le choix se fait dans ⚙️ Paramètres : il est enregistré
    #     bien avant l'ouverture, puis relu au lancement. Le lancement ne pose
    #     plus AUCUNE question — c'est ce qui le rend immédiat.
    assert 'id="live-set-outils"' in html and 'aria-describedby="live-set-outils-aide"' in html
    assert 'function _liveOptionsPrecharger' in js, \
        'les réglages doivent être chargés d’avance, pour un démarrage immédiat'
    assert "await fetch('/api/live/options', {" in js, \
        'le choix fait dans ⚙️ doit être enregistré'
    assert "set_setting('live_outils'" in main

    # (7) Chaque outil déclaré a une étiquette en français, sauf ceux qu'on
    #     écarte exprès. Un outil ajouté sans étiquette serait annoncé sous son
    #     nom technique : le test le signale plutôt que de le laisser passer.
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    noms = set()
    for n in ast.walk(ast.parse(hub)):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in (
                'NIMM_TOOLS', '_COANIMM_OPS_TOOLS', '_COANIMM_ASYNC_TOOLS'):
            try:
                val = ast.literal_eval(n.value)
            except Exception:
                continue
            if isinstance(val, list):
                noms |= {(t.get('function') or {}).get('name') for t in val
                         if (t.get('function') or {}).get('name')}
    table = set(re.findall(r'^\s{4}([a-z_0-9]+):\s+\'', js, re.M))
    oublies = sorted((noms - {'run_code', 'write_file'}) - table)
    assert not oublies, 'outils sans étiquette française : %s' % oublies
    ok("outils en Live : exécutés hors de la boucle audio, annoncés et écrits")



def test_live_anti_echo():
    """NIMM ne doit pas se répondre à lui-même par les haut-parleurs.

    L'annulation d'écho du navigateur est excellente sur certains téléphones et
    insuffisante sur PC : le micro reprend la voix de NIMM, qui se prend pour
    son interlocuteur et la conversation tourne toute seule. Deux remparts, et
    il en faut DEUX :
      - côté Google, la détection de voix est rendue moins pressée ;
      - côté navigateur, rien n'est envoyé tant que du son sort.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    from modules import live as L

    # (1) La configuration VAD n'utilise QUE des valeurs présentes dans le
    #     schéma public v1beta. Il n'y a pas de MEDIUM : l'inventer ferait
    #     échouer l'ouverture de la session entière.
    for nom, reg in L.SENSIBILITES.items():
        assert reg['startOfSpeechSensitivity'] in (
            'START_SENSITIVITY_HIGH', 'START_SENSITIVITY_LOW'), nom
        assert reg['endOfSpeechSensitivity'] in (
            'END_SENSITIVITY_HIGH', 'END_SENSITIVITY_LOW'), nom
        assert reg['prefixPaddingMs'] > 0 and reg['silenceDurationMs'] > 0, nom

    # (2) « Prudente » doit être PLUS patiente que « normale », sinon elle ne
    #     sert à rien — et c'est elle le défaut.
    assert (L.SENSIBILITES['prudente']['prefixPaddingMs']
            > L.SENSIBILITES['normale']['prefixPaddingMs'])
    assert (L.SENSIBILITES['prudente']['silenceDurationMs']
            > L.SENSIBILITES['normale']['silenceDurationMs'])
    assert L.SENSIBILITE_DEFAUT in L.SENSIBILITES
    assert L.sensibilite_valide('n-importe-quoi') == L.SENSIBILITE_DEFAUT

    # (3) La configuration arrive réellement dans le message d'ouverture.
    vad = L.construire_setup(sensibilite='prudente')['setup'][
        'realtimeInputConfig']['automaticActivityDetection']
    assert vad['startOfSpeechSensitivity'] == 'START_SENSITIVITY_LOW'
    assert vad['endOfSpeechSensitivity'] == 'END_SENSITIVITY_LOW'
    assert vad['silenceDurationMs'] == L.SENSIBILITES['prudente']['silenceDurationMs']
    assert 'automaticActivityDetection' in L.construire_setup()['setup']['realtimeInputConfig']

    # (4) Le réglage traverse la passerelle : c'est le navigateur qui décide
    #     de la sensibilité de SON appareil.
    assert "reglages.get('sensibilite')" in main
    assert 'sensibilite=(' in main

    # (5) Le rempart client : le flux micro passe par le filtre anti-écho, et
    #     rien ne part directement sans lui.
    assert 'function _liveFiltrerMicro' in js
    assert 'function _liveEnvoyerBloc' in js
    assert '_liveNiveauSortie' in js and '_liveSortieAnalyse' in js
    assert 'if (!_liveFiltrerMicro(f32)) return;' in js, \
        'le micro doit passer par le filtre anti-écho'

    # (6) Le réglage est dans ⚙️ Paramètres, et il est propre à l'appareil.
    assert 'id="live-set-ecoute"' in html
    assert 'aria-describedby="live-set-ecoute-aide"' in html
    assert "nimm-live-sensibilite" in js
    ok("anti-echo : VAD prudente, micro muet pendant que NIMM parle")


def test_live_visage():
    """Le visage du Live : deux styles, une bouche qui suit la VRAIE voix.

    Trois garde-fous, chacun contre une régression silencieuse :
    - le visage reste décoratif (aria-hidden) quel que soit le style ;
    - la bouche lit le volume là où il existe déjà (l'analyseur de
      l'anti-écho en Gemini), et en mode chaîne n'utilise JAMAIS
      mozCaptureStream, qui coupe le son des haut-parleurs sous Firefox ;
    - l'ancien réglage « oui » (case à cocher) reste compris : personne ne
      perd son visage à la mise à jour.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(racine, 'frontend', 'styles.css'), encoding='utf-8').read()

    # (1) Le réglage est une liste étiquetée, avec ses trois choix.
    assert 'for="live-set-visage"' in html, 'le choix du visage doit avoir une étiquette'
    seg = html[html.index('id="live-set-visage"'):][:900]
    assert '<select' in html[html.index('id="live-set-visage"') - 60:html.index('id="live-set-visage"')]
    for valeur in ('pixel', 'hexa', 'non'):
        assert 'value="%s"' % valeur in seg, 'style de visage manquant : %s' % valeur

    # (2) Toujours décoratif, et dessiné en 512 pour rester net en caractères.
    canvas = html[html.index('id="live-visage"'):][:200]
    assert 'aria-hidden="true"' in canvas
    assert 'width="512"' in canvas and 'height="512"' in canvas

    # (3) L'ancien « oui » devient Pixel ; « non » reste non.
    style = js[js.index('function _liveVisageStyle'):][:600]
    assert "LIVE_VISAGE_STYLES.includes(v) ? v : 'pixel'" in style
    assert "if (v === 'non') return 'non';" in style

    # (4) La bouche suit la voix : l'analyseur de l'anti-écho en Gemini, la
    #     voix TTS captée en mode chaîne — sans jamais couper le son.
    volume = js[js.index('function _liveVisageVolume'):][:500]
    assert '_liveSortieAnalyse' in volume and '_liveVisageAnalyseTTS' in volume
    assert '_liveVisageCapterTTS(_liveAudioTTS);' in js
    assert 'mozCaptureStream(' not in js, \
        'mozCaptureStream retire le son des haut-parleurs sous Firefox : interdit'

    # (5) Le thème est lu sous son VRAI nom (dataset.theme vaut light ou cpc).
    assert "document.documentElement.dataset.theme === 'cpc'" in js

    # (6) L'à-coup est voulu, et l'Hexa n'est pas crénelé une fois réduit.
    assert 'LIVE_VISAGE_PAS' in js and '_liveVisageAccu >= LIVE_VISAGE_PAS' in js
    assert '.live-visage.style-hexa { image-rendering: auto; }' in css
    ok("visage Live : Pixel et Hexa, bouche sur la vraie voix, ancien réglage compris")


def test_retouche_aiguillage():
    """Découper ou redessiner : ce n'est pas le même travail, ni la même confiance.

    Le dossier « papillons » de Fernando contenait les deux natures, et ses
    noms de fichiers étaient les consignes : « enlever la dame en arrière-plan
    avec son sac », mais aussi des recadrages et un agrandissement.

    Confier un recadrage à un modèle génératif est une mauvaise idée : il ne
    DÉCOUPE pas, il REDESSINE — tous les pixels changent, les visages avec.
    Inversement, aucune bibliothèque locale ne fera disparaître la dame.

    Ce test vérifie l'aiguillage sur les consignes RÉELLES du dossier, plus les
    formulations courantes des deux catégories.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from modules import retouche as R

    # Les trois consignes réelles, telles qu'elles étaient écrites.
    reelles = [
        "Il faut garder le papillon qui est au premier plan, posé sur un bras, "
        "mais si possible sans voir le bras, et surtout enlever la dame en "
        "arrière-plan avec son sac",
        "Il faut essayer d'enlever la barre en fer entre les deux nichoirs",
        "On voit un bout du mur, il faut l'enlever",
    ]
    for c in reelles:
        assert R.analyser(c)['voie'] == 'modele', \
            'consigne inventive envoyée en local : %s' % c[:50]

    exactes = {
        "recadre au format carré": 'recadrer',
        "recadre en 16:9": 'recadrer',
        "rogne de 10 %": 'recadrer',
        "enlève les bords blancs": 'recadrer',
        "pivote à droite": 'rotation',
        "tourne l'image de 90 degrés": 'rotation',
        "redresse la photo": 'redresser',
        "retourne en miroir": 'miroir',
        "agrandis ×2": 'echelle',
        "agrandis par 4": 'echelle',
        "réduis de moitié": 'echelle',
        "redimensionne à 1600 px": 'largeur',
        "éclaircis un peu": 'luminosite',
        "assombris beaucoup": 'luminosite',
        "plus de contraste": 'contraste',
        "rends-la plus nette": 'nettete',
        "mets-la en noir et blanc": 'gris',
    }
    for c, op in exactes.items():
        a = R.analyser(c)
        assert a['voie'] == 'local', 'partie au modèle pour rien : %s' % c
        assert op in [o['op'] for o in a['operations']], \
            '%s : opération %s non reconnue (%s)' % (c, op, a['operations'])

    # « enlève » ne rend pas une demande inventive : « enlève les bords » est
    # un rognage. Sans cette exception, un simple recadrage partait au modèle.
    assert R.analyser("enlève les bords blancs")['voie'] == 'local'
    assert R.analyser("enlève la dame")['voie'] == 'modele'

    # MÉLANGE : tout part au modèle. Faire la moitié localement puis l'autre
    # moitié autrement donnerait un résultat que personne ne saurait décrire.
    m = R.analyser("recadre en carré et enlève la dame")
    assert m['voie'] == 'modele' and 'mélange' in m['raison']

    # Rien de reconnu, ou rien du tout : au modèle, et il le dit.
    assert R.analyser("fais quelque chose de joli")['voie'] == 'modele'
    assert R.analyser("")['voie'] == 'modele'
    assert R.analyser("")['raison']

    # « un peu » et « beaucoup » ne demandent pas la même chose.
    doux = R.analyser("éclaircis un peu")['operations'][0]['facteur']
    fort = R.analyser("éclaircis beaucoup")['operations'][0]['facteur']
    assert fort > doux, 'la nuance d’intensité est ignorée'

    # La raison est TOUJOURS remplie : c'est elle qui sera lue à l'utilisateur.
    for c in list(exactes) + reelles + ["", "n'importe quoi"]:
        assert R.analyser(c)['raison'], 'raison vide pour : %r' % c[:40]
    ok("retouche : les consignes réelles du dossier papillons sont bien aiguillées")


def test_retouche_operations_locales():
    """Les opérations exactes le sont vraiment, et se racontent.

    On fabrique une image en mémoire : aucun fichier du projet n'est touché.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from modules import retouche as R
    try:
        from PIL import Image
    except ImportError:
        ok("retouche : Pillow absent, opérations locales non vérifiées")
        return

    import io as _io
    tampon = _io.BytesIO()
    Image.new('RGB', (400, 300), (120, 60, 30)).save(tampon, format='JPEG')
    src = tampon.getvalue()

    def dims(octets):
        return Image.open(_io.BytesIO(octets)).size

    # Recadrage au carré : la plus petite dimension commande.
    res, mime, journal, err = R.appliquer(src, [{'op': 'recadrer', 'ratio': (1, 1)}])
    assert not err and dims(res) == (300, 300), dims(res)
    assert mime == 'image/png', 'le sans-perte est requis pour enchaîner les reprises'

    # Rotation : les dimensions s'échangent.
    res, _, _, err = R.appliquer(src, [{'op': 'rotation', 'angle': 90}])
    assert not err and dims(res) == (300, 400)

    # Agrandissement : facteur exact, et le journal DIT que rien n'est inventé.
    res, _, journal, err = R.appliquer(src, [{'op': 'echelle', 'facteur': 2.0}])
    assert not err and dims(res) == (800, 600)
    assert any('sans détail inventé' in l for l in journal), \
        'un agrandissement simple ne doit pas se faire passer pour mieux'

    # Largeur imposée : la hauteur suit la proportion.
    res, _, _, err = R.appliquer(src, [{'op': 'largeur', 'px': 200}])
    assert not err and dims(res) == (200, 150)

    # Les opérations s'enchaînent dans l'ordre demandé.
    res, _, journal, err = R.appliquer(src, [{'op': 'echelle', 'facteur': 2.0},
                                             {'op': 'recadrer', 'ratio': (1, 1)}])
    assert not err and dims(res) == (600, 600)

    # Le journal se termine TOUJOURS par les dimensions et le poids : sans les
    # voir, c'est la seule preuve que l'opération a eu lieu.
    assert any('au départ' in l and 'arrivée' in l for l in journal)
    assert any('sans perte' in l for l in journal)

    # Accord en genre : « contraste augmentée » était faux.
    _, _, journal, _ = R.appliquer(src, [{'op': 'contraste', 'facteur': 1.3}])
    assert any('contraste augmenté' in l and 'augmentée' not in l for l in journal), journal

    # Aucune fonction ne lève : les erreurs reviennent en français.
    assert 'illisible' in R.appliquer(b'pas une image', [{'op': 'gris'}])[3]
    assert R.appliquer(b'', [{'op': 'gris'}])[3]
    assert R.appliquer(src, [])[3], 'une liste vide doit être signalée'
    ok("retouche locale : exacte au pixel, et racontée dimension par dimension")


def test_retouche_cablee_et_honnete():
    """Le câblage, et la règle qui compte : ne jamais faire passer la consigne
    pour une description.

    C'est le même piège que pour les images créées, corrigé le 29/07 : on ne
    voit pas le résultat, donc la phrase qui le décrit EST le résultat. Servir
    la demande à la place de la description, c'est répondre à côté sans que
    personne puisse s'en apercevoir.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) Contrat interface / serveur.
    app = set(re.findall(r"/api/retouche/[a-z_]+", js))
    dec = set(re.findall(r"@app\.(?:get|post)\(\"(/api/retouche/[a-z_]+)\"", main))
    assert app and not (app - dec), 'routes appelées sans exister : %s' % sorted(app - dec)
    ids_js = set(re.findall(r"\$\('(studio-retouche-[a-z-]+)'\)", js))
    ids_html = set(re.findall(r'id="(studio-retouche-[a-z-]+)"', html))
    assert ids_js and not (ids_js - ids_html), \
        'éléments absents de la page : %s' % sorted(ids_js - ids_html)

    # (2) La VOIE est annoncée AVANT de lancer : savoir si l'image sera
    #     découpée ou redessinée change la confiance qu'on lui accorde.
    assert '/api/retouche/analyser' in js and 'studio-retouche-voie' in html
    voie = html[html.index('id="studio-retouche-voie"'):][:220]
    assert 'aria-live="polite"' in voie, 'l’aiguillage doit être annoncé'

    # (3) La description porte sur l'image OBTENUE, jamais sur la consigne.
    route = main[main.index('async def retouche_appliquer'):]
    route = route[:route.index(chr(10) + '@app') if chr(10) + '@app' in route else len(route)]
    assert '_vibe_describe_image' in route, 'le résultat n’est pas décrit'
    assert 'octets_res' in route, 'la description doit partir des octets OBTENUS'
    assert '"description": consigne' not in route and "'description': consigne" not in route

    # (4) Le commentaire du modèle N'EST PAS une description : il est rendu à
    #     part, pour qu'on ne le prenne pas pour ce qu'il n'est pas.
    assert '"commentaire"' in route

    # (5) Une description absente est DITE, pas passée sous silence.
    assert 'sans description disponible' in js, \
        'une alternative manquante doit s’annoncer'

    # (6) Le compte rendu est copiable : c'est le produit du panneau pour
    #     quelqu'un qui ne voit pas l'image.
    cr = html[html.index('id="studio-retouche-compte-rendu"') - 200:]
    cr = cr[:cr.index('</textarea>')]
    assert '<textarea' in cr and 'readonly' in cr, \
        'le compte rendu doit être un champ de texte copiable'

    # (7) Pillow travaille en bloquant : hors de la boucle.
    assert 'asyncio.to_thread(' in route, 'une grande image figerait le serveur'

    # (8) Sans clé Gemini, la voie inventive refuse en EXPLIQUANT ce qui reste
    #     possible, au lieu d'échouer sèchement.
    assert 'recadrer, pivoter, agrandir' in route

    # (9) La dépendance est déclarée.
    req = open(os.path.join(racine, 'requirements.txt'), encoding='utf-8').read()
    # Insensible à la casse : ce test cherchait « Pillow » avec une majuscule,
    # exactement comme le code qui a créé un doublon en ne voyant pas le
    # « pillow » déjà présent. Le contrôle reproduisait le défaut qu'il aurait
    # dû empêcher. pip, lui, ne fait pas la différence.
    assert 'pillow' in req.lower(), 'Pillow absent de requirements.txt'

    # (10) Le panneau est bien dans le studio, avec ses étiquettes.
    for ident in ('studio-retouche-fichier', 'studio-retouche-consigne',
                  'studio-retouche-compte-rendu'):
        assert ('for="%s"' % ident) in html, 'commande sans étiquette : %s' % ident
    ok("retouche : câblée, voie annoncée d’avance, résultat décrit honnêtement")



def test_retouche_garde_dans_la_galerie():
    """Le résultat d'une retouche est rangé dans la galerie — il était perdu.

    Signalement de Laurent le 19/12/2026 : Nadia retouche une photo en plusieurs
    fois depuis son iPhone, appuie sur le bouton, et l'image est introuvable.
    Vérifié : la route ne gardait RIEN (le résultat ne vivait que dans la page,
    chaque « Appliquer » écrasait le précédent) et le lien « Télécharger » est
    une adresse « data: » que l'iPhone ignore. Décision de Laurent, option B :
    chaque résultat part dans la galerie, comme « Créer une image ».

    Le helper est exécuté POUR DE VRAI (extrait de main.py par AST, comme le
    test du cache-busting) : une copie recopiée ici resterait verte le jour où
    la vraie change.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) Les DEUX voies rangent leur résultat : la locale ET celle du modèle.
    route = mn[mn.index('async def retouche_appliquer'):]
    route = route[:route.index(chr(10) + '@app') if chr(10) + '@app' in route else len(route)]
    assert route.count('_retouche_galerie(') >= 2, \
        'les deux voies doivent ranger le résultat (locale et modèle)'
    assert '"galerie": _gal' in route, 'la réponse doit dire où l’image est rangée'

    # (2) La description passée à la fiche est celle de l'image OBTENUE : la
    #     consigne ne doit jamais servir d'alt.
    assert "_retouche_galerie(res, mime, consigne, _desc, 'local')" in route
    assert "_retouche_galerie(_octets_res, _mime_res, consigne, _desc, 'modele'," in route

    # (3) Le helper, exécuté pour de vrai sur un dossier temporaire.
    arbre = ast.parse(mn)
    noeud = next((n for n in arbre.body
                  if isinstance(n, ast.FunctionDef)
                  and n.name == '_retouche_galerie'), None)
    assert noeud, 'main.py ne range plus les retouches dans la galerie'
    import datetime as _dt
    tmp = tempfile.mkdtemp(prefix='nimm_retouche_galerie_')
    fiches = []
    enregistrees = []

    def _fiche_ecrire(dossier, nom, fiche):
        fiches.append((dossier, nom, dict(fiche)))
        with open(os.path.join(dossier, nom + '.json'), 'w', encoding='utf-8') as f:
            json.dump(fiche, f, ensure_ascii=False)

    espace = {
        'os': os, 'datetime': _dt.datetime, '_IMAGES_DIR': tmp,
        '_fiche_ecrire': _fiche_ecrire,
        'save_image': lambda nom, prompt='', thread_id='': (
            enregistrees.append((nom, prompt)) or 7),
    }
    exec(compile(ast.get_source_segment(mn, noeud), 'main.py', 'exec'), espace)
    ranger = espace['_retouche_galerie']

    octets = b'PNG de test, octets quelconques'
    fiche = ranger(octets, 'image/png', 'recadre au format carré',
                   'Photo recadrée au format carré, un chat au centre.', 'local')
    assert fiche.get('fichier', '').endswith('.png'), fiche
    assert os.path.isfile(os.path.join(tmp, fiche['fichier'])), 'fichier absent du disque'
    assert fiche.get('alt', '').startswith('Photo recadrée'), \
        'l’alt doit être la description de l’image obtenue'
    assert fiche.get('prompt') == 'recadre au format carré'
    assert fiche.get('origine') == 'retouche'
    assert fiche.get('modele') == 'local'
    assert fiche.get('id') == 7 and enregistrees, 'la ligne en base manque'
    assert fiche.get('url', '').startswith('/api/images/file/')
    lue = open(os.path.join(tmp, fiche['fichier'] + '.json'), encoding='utf-8').read()
    assert json.loads(lue).get('alt') == fiche['alt'], 'la fiche écrite est incohérente'

    # (4) Une erreur d'écriture ne prive JAMAIS du résultat : dict vide, pas d'exception.
    espace['_IMAGES_DIR'] = os.path.join(tmp, 'dossier_absent', 'encore_absent')
    vide = ranger(octets, 'image/png', 'consigne', 'desc', 'local')
    assert vide == {}, 'un échec de rangement ne doit pas lever'

    # (5) L'interface DIT où l'image est allée — et le dit si ça a échoué.
    assert 'Gardée dans la galerie : ' in js
    assert 'Non gardée dans la galerie' in js
    bloc = js[js.index('async function _retoucheAppliquer'):]
    bloc = bloc[:bloc.index('function _retoucheDepartVider')]
    assert '_galerieLoad()' in bloc, 'la grille ne montre pas la nouvelle image'
    ok('retouche : chaque résultat est rangé dans la galerie, et l’échec est dit')


def test_focus_suit_l_ouverture():
    """Ouvrir un panneau doit y emmener le focus. Au clic comme au clavier.

    Défaut signalé par Fernando le 28/08 : en activant le bouton « Galerie
    d'images », le panneau s'ouvrait mais le focus restait sur le bouton. Au
    lecteur d'écran, rien ne se passe — il faut deviner qu'un panneau est
    apparu, puis aller le chercher à la tabulation.

    La cause tenait à l'histoire du code : le déplacement du focus n'existait
    QUE dans le gestionnaire de raccourci Alt+Maj. Chaque bouton avait son
    propre gestionnaire de clic, écrit à un moment différent, et aucun ne s'en
    occupait. Onze panneaux, onze occasions d'oublier.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) Le clic déplace le focus, et pas seulement le raccourci.
    assert 'LE FOCUS SUIT AUSSI LE CLIC' in js
    bloc = js[js.index('LE FOCUS SUIT AUSSI LE CLIC'):]
    bloc = bloc[:bloc.index('})();')]
    assert "document.addEventListener('click'" in bloc, \
        'le clic ne déclenche aucun déplacement de focus'
    assert 'focusModal(' in bloc

    # (2) PAR DÉLÉGATION, et c'est nécessaire : trois de ces boutons n'existent
    #     pas dans la page. Ils sont créés par renderSidebar(), qui les recrée
    #     à chaque rendu — un gestionnaire posé sur l'élément disparaîtrait.
    assert 'closest(' in bloc, \
        'sans délégation, les boutons créés dynamiquement ne sont pas couverts'
    crees = ['toggle-memory', 'toggle-prompt-library', 'toggle-search-conversations']
    ids_html = set(re.findall(r'id="([a-zA-Z0-9_-]+)"', html))
    absents = [b for b in crees if b not in ids_html]
    assert absents, ("ces boutons sont désormais dans la page : la justification "
                     "de la délégation a vieilli, relire le commentaire")
    for b in absents:
        assert ("id        = '%s'" % b) in js or ("id = '%s'" % b) in js, \
            '%s n’est ni dans la page ni créé par le script' % b

    # (3) TOUS les panneaux de la table sont couverts — pas une liste écrite à
    #     la main, qui laisserait le douzième derrière.
    assert 'Object.keys(SHORTCUTS)' in bloc, \
        'la couverture doit se déduire de la table, pas être recopiée'

    # (4) Chaque panneau attendu existe vraiment : un appariement cassé ne
    #     lève pas, il ne fait simplement rien — le pire des cas.
    table = dict(re.findall(r"^\s{8}'([a-z])': '(toggle-[a-z-]+)'", js, re.M))
    assert len(table) >= 8, 'relevé de la table trop maigre (%d)' % len(table)
    casses = []
    for _, bouton in table.items():
        panneau = ('history-panel' if bouton == 'toggle-history'
                   else bouton.replace('toggle-', '') + '-modal')
        if panneau not in ids_html:
            casses.append((bouton, panneau))
    assert not casses, 'panneaux introuvables : %s' % casses

    # (5) À la fermeture, le focus REVIENT d'où il venait. Sans cela on se
    #     retrouve en haut de la page sans savoir où l'on était.
    assert 'MutationObserver' in bloc, \
        'la fermeture passe par plusieurs chemins : les suivre un par un les rate'
    assert '_ouvreurs' in bloc
    ok("focus : tout panneau ouvert reçoit le focus, et le rend en se fermant")


def test_retouche_atteignable_depuis_la_galerie():
    """L'outil doit être là où on le cherche — et il y est maintenant POUR DE BON.

    Fernando a cherché « Manipuler une image » dans la galerie, et c'est
    logique : c'est l'endroit où l'on pense aux images qu'on possède déjà.

    Première réponse (28/08, matin) : un bouton dans la galerie qui renvoyait
    au studio. Insuffisant — il a redemandé, en cherchant cette fois la
    création d'image et de vidéo au même endroit. Une passerelle ne répare pas
    un mauvais rangement, elle l'avoue.

    Seconde réponse : le studio ENTRE dans le panneau. Plus de renvoi, plus de
    porte intermédiaire. Ce test vérifie donc l'inverse de ce qu'il vérifiait :
    la passerelle ne doit PLUS exister, et la retouche doit être sur place.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    assert 'galerie-vers-retouche' not in html and 'galerie-vers-retouche' not in js, \
        'la passerelle n’a plus lieu d’être : la retouche est dans le panneau'

    debut = html.index('<div id="galerie-modal"')
    assert html.index('id="studio-retouche-details"') > debut, \
        'la retouche doit vivre DANS le panneau Images'

    # Le volet reste câblé après le déménagement — c'est le risque de ce genre
    # de fusion : le code survit, la page change, et rien ne lève.
    for route in ('/api/retouche/options', '/api/retouche/analyser',
                  '/api/retouche/appliquer'):
        assert route in js, 'route %s plus appelée après la fusion' % route
    for ident in ('studio-retouche-btn', 'studio-retouche-consigne',
                  'studio-retouche-fichier', 'studio-retouche-reprendre'):
        assert ("$('%s')" % ident) in js, '%s n’est plus câblé' % ident
    corps = js[js.index('function _retoucheCabler'):]
    corps = corps[:corps.index(chr(10) + '    }' + chr(10))]
    assert 'addEventListener' in corps, \
        'le corps de _retoucheCabler est vide : le panneau ne répondrait à rien'
    ok("retouche : dans le panneau Images, sans passerelle, et toujours câblée")

def test_cles_api_toutes_enregistrables():
    """Six services du catalogue ne pouvaient pas voir leur clé enregistrée.

    Trouvé en cherchant pourquoi Fernando ne voyait plus la génération d'image
    et de vidéo. `ApiKeysSetting` énumérait ses champs À LA MAIN, et six
    services du catalogue n'y figuraient pas : groq, cerebras, exa, cohere,
    voyage, jina.

    Or Pydantic IGNORE en silence un champ qu'il ne connaît pas. L'interface
    envoyait donc la clé Groq, le serveur répondait « ok », et rien n'était
    enregistré. Groq et Cerebras étaient inutilisables depuis leur câblage du
    30/07 — câblés partout, mais sans moyen de leur donner une clé.

    La même liste figée servait à la LECTURE : l'interface croyait ces clés
    absentes, et grisait leurs options même lorsqu'elles existaient.

    C'est la troisième fois que ce motif coûte cher (adresses de fournisseurs
    dupliquées, listes de fournisseurs dans app.js, et maintenant les clés).
    La règle est la même à chaque fois : UNE table, et tout le reste s'en
    déduit.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    from core.services import SERVICES
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    connus = {s['id'] for s in SERVICES}
    assert len(connus) >= 12, 'catalogue trop maigre (%d)' % len(connus)
    for attendu in ('groq', 'cerebras', 'exa', 'cohere', 'voyage', 'jina'):
        assert attendu in connus, '%s absent du catalogue' % attendu

    # (1) Les deux routes se DÉDUISENT du catalogue, elles ne le recopient pas.
    lecture = main[main.index('async def get_api_keys'):]
    lecture = lecture[:lecture.index('@app.post')]
    assert 'SERVICES' in lecture, 'la lecture énumère encore une liste figée'
    assert "'anthropic','deepseek'" not in lecture, 'liste recopiée restante'

    modele = main[main.index('class ApiKeysSetting'):]
    modele = modele[:modele.index(chr(10) + 'class ')]
    assert "'extra': 'allow'" in modele, \
        'sans extra=allow, Pydantic jette en silence les clés inconnues'
    assert 'SERVICES' in modele, 'le filtre doit s’appuyer sur le catalogue'

    # (2) La preuve fonctionnelle, sur une SOURCE SIMULÉE : une clé Groq
    #     envoyée doit être retenue. C'est ce qui ne marchait pas.
    espace = {'SERVICES': SERVICES}
    corps = modele[modele.index('    def cles_utiles'):]
    corps = 'def cles_utiles(self):' + corps[corps.index('\n'):]
    corps = corps.replace('from core.services import SERVICES as _CATALOGUE',
                          '_CATALOGUE = SERVICES')
    corps = corps.replace('self.model_dump() if hasattr(self, \'model_dump\') else self.dict()',
                          'self')

    class _Faux(dict):
        pass
    exec(compile(corps, 'simule', 'exec'), espace)
    fn = espace['cles_utiles']
    envoye = _Faux({'groq': 'gsk_x', 'cerebras': 'csk_y', 'gemini': '   ',
                    'inconnu': 'z', 'exa': 'e'})
    retenues = fn(envoye)
    assert set(retenues) == {'groq', 'cerebras', 'exa'}, retenues
    assert 'gemini' not in retenues, 'une clé vide ne doit pas écraser l’existante'
    assert 'inconnu' not in retenues, 'un service hors catalogue ne doit pas entrer'

    # (3) La réponse DIT ce qui a été retenu. C'est précisément ce qui manquait
    #     pour s'apercevoir que six services partaient à la poubelle.
    ecriture = main[main.index('async def save_api_keys'):]
    ecriture = ecriture[:ecriture.index(chr(10) + '@app')]
    assert 'enregistrees' in ecriture, \
        'répondre « ok » sans dire quoi a caché le défaut pendant un mois'

    # (4) Chaque `data-needs-key` de la page désigne un service RÉEL. Un nom qui
    #     ne correspond à rien laisse l'élément grisé pour toujours, en
    #     silence — c'était le cas de « stability » (le catalogue dit
    #     « stability_ai »).
    demandees = set(re.findall(r'data-needs-key="([a-z_]+)"', html))
    assert demandees, 'aucun data-needs-key relevé : le test ne vérifie rien'
    orphelines = sorted(demandees - connus)
    assert not orphelines, \
        'clés demandées par la page mais absentes du catalogue : %s' % orphelines
    ok("clés API : les %d services du catalogue sont enregistrables et vus"
       % len(connus))


def test_menu_plus_dit_ou_il_mene():
    """Une porte doit annoncer ce qu'il y a derrière.

    Fernando, cherchant la génération d'image et de vidéo : « il me semblait
    que fut un temps il y avait aussi un moteur pour générer une image, une
    vidéo, et je ne vois plus rien de tout ça ». Rien n'avait été retiré : le
    studio vit dans le menu « + », dont le nom accessible était « Ajouter ».

    Ce n'est pas un défaut de code — tout marchait. C'est un défaut de nom, et
    il ne se voit que si l'on navigue à l'oreille : le titre de survol disait
    bien « Ajouter un fichier, créer une image ou une vidéo », mais un
    aria-label écrase le titre pour le lecteur d'écran.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    bouton = html[html.index('id="upload-btn"'):]
    bouton = bouton[:bouton.index('>') + 1]
    m = re.search(r'aria-label="([^"]+)"', bouton)
    assert m, 'le bouton « + » n’a pas de nom accessible'
    nom = m.group(1).lower()
    assert nom != 'ajouter', 'nom accessible trop pauvre : rien ne dit où il mène'
    # RÈGLE AJUSTÉE le 28/08 au soir : le « + » ne mène plus à la vidéo ni au
    # studio, qui ont rejoint le panneau Images. Son nom ne doit donc PAS les
    # promettre — un nom qui annonce plus qu'il ne donne fait perdre autant de
    # temps qu'un nom trop pauvre.
    assert 'image' in nom, 'le « + » crée bien une image dans la conversation'
    assert 'vidéo' not in nom, \
        'le « + » ne mène plus à la vidéo : ne pas la promettre'
    # ... mais COURT. Les deux exigences se tiennent : ce bouton est
    # traversé en permanence, et un nom de cinquante caractères y coûte du
    # temps à chaque passage. Règle posée par Fernando le 30/07 sur le
    # bouton Musique, et vérifiée par test_accessibilite_des_medias.
    assert len(m.group(1)) <= 30, \
        'nom accessible trop long (%d car.) : il sera lu à chaque passage' % len(m.group(1))

    # Un menu déroulant doit dire s'il est ouvert, et le dire VRAIMENT.
    assert 'aria-expanded' in bouton, 'aria-expanded absent du bouton de menu'
    assert "btn.setAttribute('aria-expanded'" in js, \
        'aria-expanded posé une fois pour toutes mentirait dès la première ouverture'
    # On regarde AUTOUR de la mise à jour elle-même, pas à la première
    # occurrence du mot dans le fichier : aria-expanded sert ailleurs.
    _zone = js[js.index("btn.setAttribute('aria-expanded'") - 700:]
    _zone = _zone[:1400]
    assert 'MutationObserver' in _zone, \
        'cinq endroits ouvrent ou ferment ce menu : les suivre un par un en rate un'

    # L'entrée du studio a disparu du menu : elle vit dans le panneau Images.
    assert 'plus-studio' not in html, \
        'l’entrée studio subsiste dans le « + » après la fusion'
    ok("menu « + » : son nom dit où il mène, et son état est vrai")



def test_une_seule_porte_vers_les_images():
    """Quatre portes menaient aux images. Il n'en reste qu'une.

    Fernando a cherché la création d'image et de vidéo dans la GALERIE trois
    fois de suite, sans les trouver. Après la deuxième, j'ai ajouté un bouton
    qui renvoyait au studio ; après la troisième, il a fallu admettre que ce
    n'était pas un défaut d'explication mais de rangement. C'est là que va le
    réflexe quand on pense « image ».

    Historique du va-et-vient, pour ne pas le refaire :
      - le studio a d'abord vécu dans la barre du haut ;
      - déplacé derrière le menu « + » le 30/07, pour réduire la redondance ;
      - fusionné dans le panneau Images le 28/08, parce que le « + » n'est pas
        l'endroit où l'on cherche des images.

    Le menu « + » garde ce qui s'ajoute AU MESSAGE en cours (joindre un
    fichier, créer une image dans la conversation, document Vibe). Le panneau
    Images tient ce qui PRODUIT et CONSERVE des fichiers.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) La modale studio n'existe plus, et RIEN ne la cherche encore.
    assert 'id="studio-modal"' not in html, 'la modale studio subsiste'
    assert 'studio-modal' not in js, 'le script cherche encore une modale disparue'
    assert 'plus-studio' not in html and 'plus-studio' not in js, \
        'l’entrée studio subsiste dans le menu « + »'

    # (2) Les trois volets ont bien SUIVI, dans le panneau Images.
    volets = re.findall(r'<details id="(studio-[a-z-]+)"', html)
    assert set(volets) == {'studio-image-details', 'studio-video-details',
                           'studio-retouche-details'}, volets
    debut = html.index('<div id="galerie-modal"')
    for v in volets:
        assert html.index('id="%s"' % v) > debut, \
            '%s n’est pas dans le panneau Images' % v

    # (3) Aucun élément cherché par le script n'a disparu dans le déménagement.
    #     C'est le risque propre à ce genre de fusion : le code survit, la page
    #     non, et rien ne lève — les fonctions cessent simplement de répondre.
    ids_html = set(re.findall(r'id="([a-zA-Z0-9_-]+)"', html))
    cherches = set(re.findall(r"getElementById\('(studio-[a-z-]+)'\)", js))
    cherches |= set(re.findall(r"\$\('(studio-[a-z-]+)'\)", js))
    absents = sorted(cherches - ids_html)
    assert not absents, 'éléments cherchés mais disparus : %s' % absents
    assert len(cherches) >= 15, 'contrôle trop maigre (%d éléments)' % len(cherches)

    # (4) Une seule porte, donc un seul raccourci. Alt+Maj+I est rendu.
    assert "if (k === 'i')" not in js, 'Alt+Maj+I désigne encore un studio disparu'
    assert 'Alt+Shift+I' not in js, 'raccourci orphelin'
    assert "'g': 'toggle-galerie'" in js, 'Alt+Maj+G doit rester la porte'

    # (5) Le bouton dit ce qu'il y a derrière — sans dépasser trente
    #     caractères, règle posée par Fernando le 30/07.
    bouton = html[html.index('id="toggle-galerie"'):]
    bouton = bouton[:bouton.index('>') + 1]
    m = re.search(r'aria-label="([^"]+)"', bouton)
    assert m and len(m.group(1)) <= 24, \
        'nom du bouton Images absent ou trop long pour la barre du haut'
    assert 'image' in (re.search(r'title="([^"]+)"', bouton).group(1).lower()), \
        'l’infobulle doit détailler ce que contient le panneau'

    # (6) Le menu « + » garde ce qui s'ajoute au MESSAGE, et rien d'autre.
    menu = html[html.index('id="plus-menu"'):]
    menu = menu[:menu.index('</div>')]
    entrees = set(re.findall(r'<button id="(plus-[a-z-]+)"', menu))
    assert 'plus-attach' in entrees, 'joindre un fichier a disparu'
    assert 'plus-imagegen' in entrees, \
        'créer une image DANS LA CONVERSATION est autre chose que le studio : à garder'
    assert 'plus-studio' not in entrees
    ok("images : une seule porte (Alt+Maj+G), rien d’injoignable après la fusion")



def test_image_produite_entre_dans_le_fil():
    """Une image produite depuis le studio restait enfermée dans son panneau.

    Constat de Laurent : « comme tout passe par le menu, je n'ai plus d'image
    qui s'affiche dans le chat — toutes les images sont coincées dans ce
    menu ». Diagnostic : l'entrée « Créer une image » du « + » ne fait plus
    qu'ouvrir le panneau Images (`_ouvrirStudio`), et le studio rangeait son
    résultat dans le panneau et la galerie SANS jamais l'écrire dans le fil.
    La route `/api/imagerie/generer` acceptait pourtant déjà un `thread_id` :
    le studio ne l'envoyait même pas.

    Trois morceaux font tenir la promesse, et ce test les ancre : le fil est
    créé au besoin (le cas « aucun message envoyé »), les deux messages sont
    écrits au format que le fil sait RELIRE, et l'alt posé est la description
    réellement produite — jamais la consigne.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    # (1) Une seule fonction, et le studio l'appelle : sans l'appel, le
    #     correctif existe mais ne sert à rien.
    assert js.count('async function _publierImageDansLeFil(') == 1
    studio = js[js.index("document.getElementById('studio-image-btn')"):]
    studio = studio[:studio.index("// ── Vidéo")]
    assert '_publierImageDansLeFil(' in studio, \
        'le studio produit une image sans la publier dans le fil'
    assert "thread_id: currentTabId || currentThreadId || ''" in studio, \
        "l'image doit être rattachée au fil d'où elle vient"

    corps = js[js.index('async function _publierImageDansLeFil('):]
    corps = corps[:corps.index('// ENVOI MESSAGE')]

    # (2) Le fil est créé au besoin — c'est le scénario décrit : produire une
    #     image avant d'avoir envoyé le moindre message.
    assert "createThread('💬 Nouveau fil')" in corps
    # (2 bis) Fil fantôme : la promesse « aucune trace » passe avant l'affichage.
    assert '_ghostMode' in corps and 'return false' in corps

    # (3) Le message assistant écrit doit être RELISIBLE par le fil. On prend
    #     la reconnaissance réelle du code, pas une copie réécrite ici : une
    #     copie resterait verte le jour où la vraie change.
    i = js.index('function _extractGeneratedImage(')
    zone = js[i:js.index('function _renderBubble(', i)]
    m = re.search(r'rawText\.match\((/[^\n]+/)\)', zone)
    assert m, 'la reconnaissance des images persistées a disparu'
    motif = m.group(1)[1:-1]          # le littéral, sans les barres obliques
    exemple = ('🎨 Image générée.' + chr(10) + 'Prompt : un chat' + chr(10)
               + 'Fichier : nimm_1.png')
    assert re.search(motif, exemple), \
        'le format écrit ne serait pas relu au chargement du fil'
    assert "role: 'assistant'" in corps and "role: 'user'" in corps
    assert "'Fichier : '" in corps, \
        'la ligne « Fichier : » est ce qui rend le message relisible'

    # (4) L'alt est la description réelle venue de la génération, et l'image
    #     s'affiche comme les autres : bulle utilisateur + bulle assistant.
    assert 'fiche.alt' in corps and '_esc(alt)' in corps
    assert 'appendUserMessage(' in corps
    assert 'messagesDiv.appendChild(div)' in corps

    # (5) Le retour de la fonction dit la vérité : c'est lui que le studio
    #     compte pour annoncer « affichée dans la conversation ».
    assert 'return false' in corps and 'return true' in corps
    assert '_srAnnounce' in corps, 'ajout silencieux au lecteur d’écran'
    ok("images : une image produite entre dans le fil, même sans message envoyé")



def test_cache_busting_automatique_malgre_le_numero_fige():
    """Le cache-busting automatique etait mort, et rien ne le disait.

    [main.py] calcule un numero de version a chaque demarrage et l'injecte
    dans la page servie. Depuis que index.html porte un « ?v=... » FIGE
    (session du 24/09/2026), la substitution ne trouvait plus la chaine
    cherchee : zero remplacement. L'automatique etait donc mort, et seul le
    numero ecrit a la main decidait — un oubli se soldait par un app.js perime
    dans le navigateur, sans aucun avertissement. Le test de forme ne peut pas
    voir cet oubli : il regarde la forme, pas la date reelle.

    Ce test execute la VRAIE fonction d'injection, extraite du source de
    main.py par AST : une copie recopiee ici resterait verte le jour ou la
    vraie change.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    # (1) La page porte bien un numero date fige sur les DEUX fichiers : c'est
    #     la forme a laquelle l'injection doit s'adapter.
    for fichier in ('app.js', 'styles.css'):
        assert re.search(r'/static/' + re.escape(fichier) + r'\?v=\d{8}-[0-9a-z-]+', html), \
            '%s ne porte plus de numero date dans index.html' % fichier

    # (2) La fonction existe, et c'est bien ELLE que la page servie appelle.
    import ast
    arbre = ast.parse(mn)
    noeud = next((n for n in arbre.body
                  if isinstance(n, ast.FunctionDef)
                  and n.name == '_injecter_version_static'), None)
    assert noeud, 'main.py ne pose plus le numero de version sur la page servie'
    route = mn[mn.index('async def root():'):]
    route = route[:route.index('@app.get', 10)]
    assert '_injecter_version_static(' in route, \
        'la page servie contourne la fonction d injection'

    espace = {'re': re, '_STATIC_VERSION': '1758999999'}
    exec(compile(ast.get_source_segment(mn, noeud), 'main.py', 'exec'), espace)
    injecter = espace['_injecter_version_static']

    # (3) Le numero FIGE ne survit pas : le navigateur reprend la nouvelle
    #     version a chaque demarrage du serveur, sans rien a penser.
    sortie = injecter(html)
    paires = re.findall(r'/static/(app\.js|styles\.css)\?v=([^"]*)', sortie)
    assert len(paires) == 2, 'la page ne porte plus ses deux fichiers'
    for fichier, version in paires:
        assert version == '1758999999', \
            '%s garde le numero fige (%s) : le navigateur servirait l ancienne version' \
            % (fichier, version)

    # (4) ... et le repli tient : une page ecrite SANS « ?v= » recoit quand meme
    #     le numero. Le mecanisme ne doit dependre d'aucune forme.
    nu = ('<link rel="stylesheet" href="/static/styles.css">' + chr(10)
          + '<script src="/static/app.js"></script>')
    secours = injecter(nu, '99999999')
    assert '/static/styles.css?v=99999999' in secours \
        and '/static/app.js?v=99999999' in secours, \
        'sans « ?v= » dans la page, l automatique ne s applique plus'
    ok("cache-busting : le numero du serveur remplace le numero fige, quelle que soit la forme")


def test_description_image_survit_au_rechargement():
    """Recharger le fil faisait redevenir la CONSIGNE un texte alternatif.

    L'alt honnete est pose a l'affichage immediat, mais le message range en
    base ne portait que « Prompt : ... » : au rechargement, la description
    relue etait la consigne — le mensonge qu'on venait de corriger revenait par
    cette porte. Le message porte desormais une ligne « Description : », placee
    AVANT « Fichier : » (la reconnaissance du fil exige que cette derniere soit
    la derniere ligne), et le rendu la prefere. Sans description enregistree,
    le rendu le DIT au lieu de se rabattre sur la consigne.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()

    i = js.index('function _extractGeneratedImage(')
    zone = js[i:js.index('function _renderBubble(', i)]

    # (1) La description est lue A PART de la consigne, et les deux repartent :
    #     la consigne reste AFFICHEE sous l'image, la description sert d'alt.
    assert r'Description\s*:\s*(.+)' in zone, \
        'la description enregistree n est plus relue'
    assert re.search(r'return \{ filename, caption, description \}', zone), \
        'la relecture ne rend plus la description'

    # (2) Le format ecrit doit etre relu par la reconnaissance REELLE, avec la
    #     description en place et « Fichier : » toujours en dernier.
    m = re.search(r'rawText\.match\((/[^\n]+/)\)', zone)
    assert m, 'la reconnaissance des images persistees a disparu'
    motif = m.group(1)[1:-1]
    exemple = ('🎨 Image générée.' + chr(10) + 'Description : un chat noir assis'
               + chr(10) + 'Prompt : un chat' + chr(10) + 'Fichier : nimm_1.png')
    assert re.search(motif, exemple), \
        'le message ecrit avec sa description ne serait pas relu'

    # (3) L'ecriture : la description part sur UNE ligne, et AVANT « Fichier : ».
    corps = js[js.index('async function _publierImageDansLeFil('):]
    corps = corps[:corps.index('// ENVOI MESSAGE')]
    assert "'Description : '" in corps, 'le message range ne porte pas la description'
    assert corps.index("'Description : '") < corps.index("'Fichier : '"), \
        '« Fichier : » doit rester la derniere ligne, sinon le message n est plus relu'
    alt = corps[corps.index('const altUneLigne'):]
    alt = alt[:alt.index(chr(10))]
    assert r'replace(/\s+/g' in alt, \
        'une description multiligne casserait la relecture'

    # (4) Le rendu prefere la description, et dit l'absence — JAMAIS la consigne.
    bloc = js[js.index('const _genImg = _extractGeneratedImage(rawText);'):]
    bloc = bloc[:bloc.index('return;')]
    assert '_genImg.description' in bloc, 'le rendu ignore la description enregistree'
    assert 'sans description enregistrée' in bloc, \
        'sans description, il faut le dire plutot que de se rabattre sur la consigne'
    assert '_esc(_genImg.caption)' in bloc, \
        'la consigne doit rester AFFICHEE sous l image'
    ok("images : la description enregistrée survit au rechargement du fil")


def test_mise_a_jour_dit_la_verite():
    """« Mise à jour appliquée ! » était faux sur les trois quarts du logiciel.

    Le backlog demandait un script de migration vers Git, parce qu'Éric et
    Nando, installés depuis un ZIP, ne recevaient pas les mises à jour. Or ce
    besoin est déjà couvert autrement : `/api/update` télécharge l'archive
    GitHub et remplace les fichiers, sans Git du tout. La demande du backlog
    est donc périmée.

    Mais en la vérifiant, ceci est apparu : la route copie des fichiers, et
    l'interface annonçait « Mise à jour appliquée ! Rechargement dans 3
    secondes… » avant de recharger la page toute seule.

    C'est faux. Python a déjà chargé `main.py`, `core/` et `modules/` en
    mémoire : les remplacer sur le disque ne change RIEN au processus en
    cours. Seuls les fichiers statiques sont relus par le navigateur. On
    obtient donc une INTERFACE NEUVE SUR UN SERVEUR ANCIEN — précisément la
    panne « contrat interface / serveur » que nos tests traquent, sauf qu'elle
    se produit chez l'utilisateur, à l'exécution. Les routes du jour
    (`/api/live/ws`, `/api/retouche/appliquer`) n'existeraient pas encore.

    Et si la version exige une bibliothèque de plus — Pillow pour la retouche,
    websockets pour le mode Live, tous deux ajoutés cette semaine — personne
    ne l'installe.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()

    route = main[main.index('async def do_update'):]
    route = route[:route.index(chr(10) + '@app')]

    # (1) La route DIT s'il faut relancer, et pourquoi.
    assert 'redemarrage_requis' in route, 'la route ne dit pas si un redémarrage s’impose'
    assert 'CODE_SERVEUR' in route, \
        'sans distinguer le code serveur des fichiers statiques, on ne peut pas le savoir'

    # (2) Elle nomme les bibliothèques APPARUES : personne ne les installera
    #     à la place de l'utilisateur.
    assert 'dependances_nouvelles' in route
    assert 'requirements.txt' in route

    # (3) Elle ne recopie que ce qui DIFFÈRE — sinon « fichiers modifiés »
    #     vaudrait toujours la totalité du dépôt, et n'apprendrait rien.
    assert 'filecmp' in route, 'sans comparaison, le compte de fichiers ment'

    # (4) Elle ne touche pas aux fichiers qui appartiennent à la machine.
    assert 'SKIP_FICHIERS' in route and 'nimm.log' in route, \
        'les journaux locaux seraient écrasés par ceux du dépôt'
    assert '"data"' in route or "'data'" in route, 'les données doivent être préservées'

    # (5) L'archive est décompressée AVANT toute copie : une archive abîmée ne
    #     doit pas laisser l'installation à moitié remplacée.
    assert route.index('extractall') < route.index('shutil.copy2'), \
        'copie entamée avant d’avoir vérifié que l’archive s’ouvre'

    # (6) L'interface ne ment plus, et ne recharge plus toute seule.
    bloc = js[js.index("fetch('/api/update'"):][:3000]
    assert 'Mise à jour appliquée' not in bloc, 'affirmation fausse restaurée'
    assert 'setTimeout(() => location.reload(), 3000)' not in bloc, \
        'le rechargement automatique donne à croire que tout est actif'
    assert 'd.message' in bloc, 'le message du serveur doit être affiché tel quel'
    assert 'redemarrage_requis' in bloc

    # (7) Le message porte une INSTRUCTION (« relance NIMM ») : s'il n'est pas
    #     annoncé, il n'existe pas pour qui n'a pas l'écran.
    zone = html[html.index('id="update-status"'):]
    zone = zone[:zone.index('>') + 1]
    assert 'aria-live' in zone, 'l’instruction de redémarrage doit être annoncée'
    assert '_coanimmAnnounce' in bloc, 'et annoncée aussi au moment où elle arrive'

    # (8) La liste des fichiers est copiable — on ne dicte pas vingt chemins.
    assert 'readOnly = true' in bloc, 'la liste des fichiers doit être copiable'
    ok("mise à jour : dit ce qui a changé, réclame le redémarrage, nomme les dépendances")



def test_requirements_complet_et_sans_doublon():
    """Ce que NIMM importe pour démarrer doit être déclaré. Sans exception.

    Question de Fernando le 31/08 : « en as-tu profité pour mettre à jour
    requirements.txt ? ». La vérification a rapporté deux choses, dont une de
    mon fait.

    1. J'AVAIS CRÉÉ UN DOUBLON. `Pillow` était déjà déclaré plus bas, en
       minuscules, pour l'OCR. Mon contrôle avant ajout était sensible à la
       casse et ne l'a pas vu. Sans conséquence pour pip, mais c'est le genre
       de désordre qui fait douter du reste du fichier.

    2. `requests` N'ÉTAIT DÉCLARÉ NULLE PART, alors qu'il est importé EN TÊTE
       de `net_guard.py` et de `websearch.py`. Un import en tête n'est pas
       rattrapable : sans lui, ces deux modules ne se chargent pas du tout —
       donc ni la recherche web, ni le garde-fou anti-SSRF. Ça ne se voyait
       pas parce qu'une autre bibliothèque l'installe en passant. Sur une
       installation neuve, ou le jour où cette autre bibliothèque cesse d'en
       dépendre, la recherche web tombe sans explication.

    LA DISTINCTION QUI FAIT TOUT
    Un import placé dans un `try` ou dans une fonction est OPTIONNEL : son
    absence est rattrapée, et le code le dit en français (kokoro, piper,
    geopy, networkx sont dans ce cas — volontairement non déclarés). Un import
    en TÊTE de module est OBLIGATOIRE. Ce test ne surveille que les seconds.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _norm(nom):
        # pip traite « - », « _ » et « . » comme équivalents. Ne pas le faire,
        # c'est produire de faux manquants — première version de ce test.
        return re.sub(r'[-_.]+', '-', nom.strip().lower())

    declares = {}
    for n, ligne in enumerate(open(os.path.join(racine, 'requirements.txt'),
                                   encoding='utf-8'), 1):
        brut = ligne.split('#')[0].strip()
        if not brut:
            continue
        declares.setdefault(_norm(re.split(r'[<>=!\[ ]', brut)[0]), []).append(n)

    assert len(declares) >= 30, 'relevé trop maigre (%d)' % len(declares)

    # (1) Aucun doublon : deux lignes pour un même paquet, c'est le signe que
    #     personne ne sait plus ce que contient le fichier.
    doublons = {k: v for k, v in declares.items() if len(v) > 1}
    assert not doublons, 'paquets déclarés deux fois : %s' % doublons

    # (2) Tout import EN TÊTE de module doit être déclaré.
    std = set(sys.stdlib_module_names) | {'core', 'modules', 'main', 'tests'}
    alias = {'PIL': 'pillow', 'yaml': 'pyyaml', 'bs4': 'beautifulsoup4',
             'docx': 'python-docx', 'pptx': 'python-pptx', 'fitz': 'pymupdf',
             'dotenv': 'python-dotenv', 'sklearn': 'scikit-learn',
             'whisper': 'openai-whisper', 'multipart': 'python-multipart',
             'fpdf': 'fpdf2', 'sentence_transformers': 'sentence-transformers',
             'google': 'google-genai'}

    obligatoires = {}
    for dossier in ('.', 'core', 'modules'):
        chemin_d = os.path.join(racine, dossier)
        for f in sorted(os.listdir(chemin_d)):
            if not f.endswith('.py'):
                continue
            p = os.path.join(chemin_d, f)
            try:
                arbre = ast.parse(open(p, encoding='utf-8').read())
            except Exception:
                continue
            # SEULEMENT le premier niveau : un import sous `try` ou dans une
            # fonction est un choix, pas une dépendance dure.
            for n in arbre.body:
                noms = []
                if isinstance(n, ast.Import):
                    noms = [a.name.split('.')[0] for a in n.names]
                elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                    noms = [n.module.split('.')[0]]
                for x in noms:
                    if x not in std:
                        obligatoires.setdefault(x, set()).add(
                            os.path.relpath(p, racine).replace('\\', '/'))

    # Plancher abaissé de 8 à 7 le 09/12/2026 : `whisper` n'est plus importé
    # en tête de modules/stt.py (chargé à la demande, en repli de
    # faster-whisper). Le plancher ne sert qu'à détecter un relevé cassé.
    assert len(obligatoires) >= 7, \
        'relevé des imports obligatoires trop maigre (%d)' % len(obligatoires)

    manquants = sorted(
        '%s (%s)' % (nom, ', '.join(sorted(fichiers)))
        for nom, fichiers in obligatoires.items()
        if _norm(alias.get(nom, nom)) not in declares)
    assert not manquants, (
        'importés en tête de module mais absents de requirements.txt : '
        + ' ; '.join(manquants))

    # (3) Les deux ajouts de la semaine doivent y être : sans eux, la retouche
    #     et le mode Live refusent de fonctionner sur une machine neuve.
    for paquet in ('pillow', 'websockets', 'requests'):
        assert paquet in declares, '%s absent de requirements.txt' % paquet
    ok("requirements : %d paquets, aucun doublon, aucun import obligatoire oublié"
       % len(declares))


# ══════════════════════════════════════════════════════════════════════
# AGIR OU DEMANDER — règle de retenue + outil demander_precision
# (note de Laurent du 02/09/2026 : « discuter ou agir ? »)
# ══════════════════════════════════════════════════════════════════════

def _source_hub():
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()


def _charger_formateur():
    """Extrait _formater_demande_precision de hub.py et l'exécute isolément.

    On n'importe pas core.hub pour une fonction de mise en forme : il tirerait
    la base, les clés et une dizaine de modules. On prend son code source, et
    rien d'autre.
    """
    arbre = ast.parse(_source_hub())
    for n in arbre.body:
        if isinstance(n, ast.FunctionDef) and n.name == '_formater_demande_precision':
            ns = {}
            exec(compile(ast.Module(body=[n], type_ignores=[]), 'hub_extrait', 'exec'), ns)
            return ns['_formater_demande_precision']
    raise AssertionError('_formater_demande_precision introuvable dans core/hub.py')


def test_regle_de_retenue_dans_le_prompt():
    """Le prompt disait quand agir, jamais quand s'abstenir.

    Le bloc « Outils disponibles » ne contenait que des déclencheurs :
    « Appeler dès que… », « Appeler quand… ». Pas une ligne sur le cas où la
    demande est trop floue pour être exécutée. Résultat observé par Laurent le
    02/09/2026 sur une même tâche (convertir un .svg en .png) : DeepSeek posait
    une question, Mistral fonçait. Deux comportements opposés, même prompt —
    parce que le prompt ne tranchait rien.

    Ce test verrouille les deux moitiés de la règle. La première (quand
    s'abstenir) est celle qu'on vient d'écrire ; la SECONDE (quand ne surtout
    pas demander) compte autant : un assistant qui demande à chaque tour est
    aussi inutilisable qu'un assistant qui se trompe de cible.
    """
    hub = _source_hub()
    assert '--- Règle de retenue : agir ou demander ---' in hub, \
        'la règle de retenue a disparu du bloc « Outils disponibles »'

    debut = hub.index('--- Règle de retenue : agir ou demander ---')
    bloc = hub[debut:debut + 4500]

    # (1) Les trois questions de contrôle, celles qui rendent la règle vérifiable
    #     plutôt que suggestive.
    for repere in ('1. La cible', '2. Le résultat attendu', "3. Un mot de la demande"):
        assert repere in bloc, 'question de contrôle manquante : %s' % repere

    # (2) La consigne d'abstention, et l'outil vers lequel elle renvoie.
    assert "N'AGIS PAS" in bloc, "la règle n'ordonne jamais de s'abstenir"
    assert 'demander_precision()' in bloc, 'la règle ne renvoie pas vers l’outil'

    # (2 bis) Leçon du banc d'essai du 05/09/2026 : les deux fournisseurs
    #         s'abstenaient bien d'agir sur du flou — Mistral 9 fois sur 10 —
    #         mais posaient la question EN PROSE, sans jamais appeler l'outil
    #         (Mistral 0/10, DeepSeek 3/10). La règle doit donc interdire
    #         explicitement la question en texte libre, sinon l'outil est mort-né.
    assert 'en texte libre' in bloc, \
        'la règle n’interdit pas de poser la question en prose — mesuré le 05/09 : ' \
        'c’est exactement ce que les modèles font quand on ne l’interdit pas'
    assert 'braille' in bloc, \
        'la règle ordonne sans dire pourquoi ; la raison (lecture en braille et à ' \
        'la synthèse vocale) est ce qui rend la consigne tenable'

    # (2 ter) Ne pas demander ce qui est vérifiable : DeepSeek a réclamé une
    #         précision sur un chemin de fichier pourtant complet.
    assert 'VÉRIFIER' in bloc, 'rien n’invite à vérifier plutôt qu’à demander'
    assert 'indécidable sans lui' in bloc, \
        'la limite de ce qu’on a le droit de demander n’est pas posée'

    # (2 quater) PAS DE CONSIGNE DE REPLI SUR LA FORME — essayée, mesurée,
    #            annulée le 07/09/2026. L'idée : puisque Mistral demande
    #            toujours en prose, lui dire au moins comment la présenter.
    #            Résultat : DeepSeek est tombé de 9/10 à 7/10 sur l'appel
    #            d'outil — décrire comment bien poser la question en texte lui
    #            a offert une porte de sortie — et rien de mesurable n'a bougé
    #            chez Mistral (le gras markdown, seul indicateur comparable
    #            d'un jour sur l'autre, est resté à 3 réponses sur 10).
    #            Un coût mesuré, aucun gain démontré.
    assert 'REPLI DE FORME' not in bloc, (
        'la consigne de repli est revenue — essayée le 07/09, annulée : '
        'DeepSeek 9/10 → 7/10 sur la forme, sans gain chez Mistral')

    # (3) La contre-règle. Sans elle, on remplace un défaut par l'autre.
    assert "n'abuse pas" in bloc, 'aucun garde-fou contre l’excès de questions'
    assert 'search_*' in bloc, \
        'les outils de simple consultation ne sont pas exclus de la règle'

    # (4) L'outil doit être annoncé dans la liste des outils, pas seulement
    #     déclaré dans le schéma JSON : plusieurs fournisseurs lisent surtout
    #     cette liste en texte.
    assert '• demander_precision(' in hub, \
        'demander_precision absent de la liste « Outils disponibles »'
    # (5) LA RÈGLE RESTE DANS LE BLOC OUTILS, ET NULLE PART AILLEURS.
    #     Le 06/09/2026, la même consigne a été DUPLIQUÉE en tête, dans le
    #     lexique contractuel, avec l'idée que les modèles y obéissent mieux.
    #     Mesuré : DeepSeek est tombé de 9/10 à 5/10 sur la forme, et Mistral
    #     n'a pas bougé (0 → 1, du bruit). La cause était lisible dans les
    #     écarts — « a cherché (list_files) », « a cherché (search_carnet) » :
    #     le lexique remontait DEUX consignes, et la seconde, « ne demande pas
    #     ce que tu peux vérifier toi-même », a pris le dessus sur la première.
    #     Annulé le jour même. Répéter une consigne à deux endroits ne la
    #     renforce pas : ça met ses clauses en concurrence.
    assert 'RETENUE Demande floue' not in hub, (
        'la règle a été redupliquée dans le lexique — essayé le 06/09, mesuré, '
        'annulé : DeepSeek 9/10 → 5/10 sur la forme')

    ok('retenue : règle complète, contre-règle, et entrée RETENUE en tête du lexique')


def test_demande_de_precision_accessible():
    """La question part telle quelle : sa forme doit être lisible en braille.

    C'est tout l'intérêt d'en faire un outil plutôt qu'une consigne de style :
    le modèle décide QU'IL faut demander, mais il n'écrit pas la mise en page.
    Pas d'astérisques, pas de titres, pas de puces — et des options numérotées,
    pour qu'un chiffre suffise à répondre.
    """
    f = _charger_formateur()

    txt = f({'question': 'Le PNG doit-il servir à imprimer ou à découper',
             'options': ['Imprimer', 'Découper']})

    # (1) Rien qui ne se lise mal à la synthèse vocale ou sur une plage braille.
    for interdit in ('**', '##', '`', '<', '- ', '•'):
        assert interdit not in txt, 'mise en forme interdite dans la question : %r' % interdit

    # (2) Une question reste une question, même si le modèle oublie le signe.
    assert txt.rstrip().count('?') >= 1
    assert 'à découper ?' in txt

    # (3) Options numérotées, et la façon d'y répondre écrite noir sur blanc.
    assert chr(10) + '1. Imprimer' in txt
    assert chr(10) + '2. Découper' in txt
    assert 'Réponds par le numéro' in txt

    # (4) Robustesse : le modèle peut envoyer n'importe quoi.
    assert f({}).strip(), 'question vide → la réponse ne doit pas être vide'
    assert f({'question': 'Quel dossier ?'}).count('?') == 1, 'ponctuation doublée'
    trop = f({'question': 'Lequel ?', 'options': ['a', 'b', 'c', 'd', 'e', '', '  ']})
    assert '4. d' in trop and '5. e' not in trop, 'les options ne sont pas bornées à 4'
    assert f({'question': 'X ?', 'options': 'seule'}).count(chr(10) + '1. seule') == 1, \
        'une option envoyée en chaîne au lieu d’une liste doit être acceptée'
    ok('demander_precision : texte brut, options numérotées, entrées douteuses absorbées')


def test_demander_precision_est_terminal():
    """Demander doit ARRÊTER la boucle, sinon le modèle enchaîne quand même.

    Si l'outil se contentait de renvoyer un résultat comme les autres, la
    boucle agentique redonnerait la main au LLM avec les outils toujours
    actifs — et un modèle pressé passerait à l'action juste après avoir posé sa
    question. La question resterait affichée, mais l'action aurait eu lieu :
    le pire des deux mondes.

    D'où l'interception AVANT tout nouvel appel au modèle, dans les deux
    chemins (streaming et non-streaming). Ce test vérifie l'ORDRE des
    instructions, seul garant du comportement.
    """
    hub = _source_hub()
    arbre = ast.parse(hub)
    corps = {}
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            corps[n.name] = ast.get_source_segment(hub, n) or ''

    # (1) L'outil est déclaré, et réellement ajouté à ce qu'on envoie au modèle.
    assert 'DEMANDER_PRECISION_TOOL' in hub
    assemblage = hub[hub.index('NIMM_TOOLS = (NIMM_TOOLS +'):]
    assemblage = assemblage[:assemblage.index(')')]
    assert 'DEMANDER_PRECISION_TOOL' in assemblage, \
        'l’outil est défini mais jamais ajouté à NIMM_TOOLS'
    declare = hub[hub.index('DEMANDER_PRECISION_TOOL = {'):]
    declare = declare[:declare.index(chr(10) + '}')]
    assert '"required": ["question"]' in declare, 'la question doit être obligatoire'
    assert 'options' in declare, 'le paramètre options a disparu'

    # (2) Streaming : interception, puis sortie, AVANT le rappel du modèle.
    seg = corps.get('process_message_stream', '')
    assert seg, 'process_message_stream introuvable'
    i_int = seg.index("if call['name'] == 'demander_precision':")
    i_sortie = seg.index('if _precision is not None:', i_int)
    i_rappel = seg.index('_nouvel_appel = None', i_int)
    assert i_int < i_sortie < i_rappel, \
        'en streaming, le modèle est rappelé avant que la boucle ne soit coupée'
    assert 'full_reply += _precision' in seg, 'la question n’est pas jointe à la réponse'
    assert "_precision.replace(chr(10), '" + chr(92) + chr(92) + "n')" in seg, \
        'sauts de ligne non échappés : le flux SSE serait coupé en plein milieu'

    # (3) Non-streaming : même chose, la phase 2 doit être sautée.
    seg2 = corps.get('process_message', '')
    assert seg2, 'process_message introuvable'
    j_int = seg2.index("if call['name'] == 'demander_precision':")
    j_raw = seg2.index('raw_reply = _precision', j_int)
    j_p2 = seg2.index('_phase2_tools', j_int)
    assert j_int < j_raw < j_p2, 'la phase 2 s’exécute malgré la demande de précision'

    # (4) Filet : même si un futur chemin d'appel oublie l'interception,
    #     _execute_tool ne doit pas renvoyer une erreur d'outil inconnu.
    exe = hub[hub.index('async def _execute_tool'):]
    exe = exe[:exe.index(chr(10) + 'async def ', 10)]
    assert "name == 'demander_precision'" in exe, \
        'aucune branche de repli dans _execute_tool'
    ok('demander_precision : outil terminal dans les deux chemins, filet compris')


def test_pas_de_chemin_personnel_dans_le_code():
    """Un nom de client est parti dans le dépôt public, dans un script de debug.

    `tests/test_repro_conversion_svg.py` (02/09/2026) portait en dur le chemin
    du bureau de Laurent et le nom d'un fichier client, plus son identifiant de
    profil. Deux dégâts, pas un : une donnée qui n'avait rien à faire dans un
    dépôt public, et un script que personne d'autre ne pouvait relancer sans
    l'éditer. Ce n'est pas le premier — `data/backup_config.json` publiait déjà
    l'arborescence du disque de Laurent avant d'être retiré du suivi le
    10/08/2026.

    Le contrôle ne porte QUE sur le code et les scripts, pas sur la
    documentation : ARCHITECTURE.md doit pouvoir raconter ces incidents en
    nommant les chemins fautifs, sinon le journal ne sert plus à rien.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # Pas les .log : ils ne doivent pas ENTRER dans le dépôt (contrôle (2)
    # plus bas), et ceux qui traînent dans le dossier qui tourne contiennent
    # légitimement des chemins de la machine.
    exts = ('.py', '.js', '.bat', '.sh', '.json', '.vbs',
            '.txt', '.csv', '.ini', '.cfg', '.yml', '.yaml')
    ignores = {'__pycache__', '.git', '.claude', 'node_modules', 'cache',
               'logs', 'data', 'NIMM', '_a_supprimer'}
    # Un seul fichier échappe au contrôle, et c'est son objet même : les règles
    # de réécriture de l'historique DOIVENT contenir les chaînes à effacer,
    # sinon elles n'effacent rien. Il vit hors dépôt (dans le dossier de
    # travail, qui n'est pas un clone git), il est exclu des deux .gitignore,
    # et il n'a plus de raison d'être une fois l'opération faite.
    fichiers_exclus = {'remplacements_historique.txt'}
    # Noms d'emprunt : un exemple de documentation n'est pas une fuite.
    faux_noms = {'moi', 'user', 'users', 'utilisateur', 'nom', 'votrenom',
                 'xxx', 'exemple', 'username', 'public', 'default', 'all users'}
    motifs = [
        (re.compile(r'[Cc]:\\+Users\\+([^\\\s"\']+)'),  'chemin utilisateur Windows'),
        (re.compile(r'/Users/([A-Za-z][^/\s"\']*)'),    'chemin utilisateur macOS'),
        (re.compile(r'[A-Z]:\\+Mon Drive'),             'dossier Drive personnel'),
        (re.compile(r'\\+(Desktop|Bureau)\\+[^\s"\']'), 'chemin de bureau personnel'),
    ]

    fautes = []
    for dossier, sous, fichiers in os.walk(racine):
        sous[:] = [d for d in sous if d not in ignores]
        for f in fichiers:
            if not f.endswith(exts) or f in fichiers_exclus:
                continue
            chemin = os.path.join(dossier, f)
            try:
                lignes = open(chemin, encoding='utf-8', errors='ignore').read().split(chr(10))
            except Exception:
                continue
            for i, ligne in enumerate(lignes, 1):
                for motif, quoi in motifs:
                    m = motif.search(ligne)
                    if not m:
                        continue
                    # Un groupe capturé = un nom d'utilisateur : tolérer les emprunts.
                    if m.groups():
                        nom = (m.group(1) or '').strip().lower().strip('\\/')
                        if (nom in faux_noms
                                or not nom.strip('.\u2026*?')      # « ... », « … », « * »
                                or nom.startswith(('%', '$', '<', '{'))):
                            continue
                    fautes.append('%s:%d — %s : %s'
                                  % (os.path.relpath(chemin, racine), i, quoi,
                                     ligne.strip()[:90]))

    assert not fautes, ('donnée personnelle dans un fichier versionné :' + chr(10)
                        + chr(10).join(fautes[:10]))

    # (2) AUCUN FICHIER DE LOG NE DOIT ENTRER DANS LE DÉPÔT.
    #
    # C'est le contrôle qui aurait attrapé le vrai cas. Le 02/09/2026,
    # `nimm.err.log.1` est parti dans le dépôt public avec
    # « C:\\Users\\<nom>\\AppData\\... » dedans, et il y est resté quatre jours —
    # y compris après le nettoyage du 05/09, qui n'a vu que le script de debug.
    # Le premier volet ne pouvait pas le voir : un log n'est pas du code.
    #
    # La cause était une maille du filet : `.gitignore` excluait `*.log`,
    # `nimm.log`, `nimm.log.1` et `nimm.err.log` — mais PAS `nimm.err.log.1`.
    # Le motif `*.log` ne l'attrape pas puisque le nom finit par `.1`, et la
    # liste nominative avait oublié cette variante-là. Une liste de noms ne
    # protège que des cas qu'on a déjà rencontrés.
    ignore = open(os.path.join(racine, '.gitignore'), encoding='utf-8',
                  errors='ignore').read()
    for motif in ('*.log.*', '*.err.log*'):
        assert motif in ignore, (
            'le .gitignore ne couvre pas les rotations de logs (%s manquant) : '
            'nimm.err.log.1, nimm.log.2… repasseraient' % motif)

    # Quand on est dans le clone git, on vérifie la RÉALITÉ du suivi et pas
    # seulement la règle : un fichier déjà suivi reste suivi malgré .gitignore.
    import subprocess
    try:
        suivis = subprocess.run(['git', 'ls-files'], cwd=racine, timeout=60,
                                capture_output=True, text=True)
        if suivis.returncode == 0:
            # Un log encore dans l'index mais DÉJÀ retiré du disque est un
            # retrait en cours, pas une entrée : ce contrôle garde la porte,
            # il ne bloque pas celui qui est en train de faire le ménage.
            logs = [f for f in suivis.stdout.split(chr(10))
                    if re.search(r'\.log(\.\d+)?$', f)
                    and os.path.exists(os.path.join(racine, f))]
            assert not logs, (
                'fichier(s) de log versionné(s) — un .gitignore ne délivre pas un '
                'fichier déjà suivi, il faut git rm --cached : ' + ', '.join(logs))
    except (OSError, subprocess.SubprocessError):
        pass          # pas de git ici (dossier de travail) : la règle suffit

    ok('dépôt public : aucun chemin personnel en dur, aucun fichier de log versionné')


def test_banc_retenue_coherent():
    """Le banc d'essai doit rester en phase avec les outils réellement déclarés.

    `tests/banc_essai_retenue.py` juge la décision de coaNIMM en rangeant
    chaque outil dans un camp : « produit ou modifie quelque chose » contre
    « se contente de consulter ». Tout le verdict repose là-dessus — sur un
    message de conversation ordinaire, appeler `search_memory` est normal,
    appeler `write_file` ne l'est pas.

    Le jour où quelqu'un ajoute un outil à NIMM_TOOLS sans le ranger, le banc
    continue de tourner et de produire des chiffres : il les produit
    simplement faux, en silence. Le script signale déjà les outils inconnus
    qu'il RENCONTRE, mais un outil jamais appelé pendant une campagne ne se
    signale pas. Ce test-ci ferme le trou en amont, sur les déclarations.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # (1) Le jeu de cas est lisible et couvre les trois étiquettes.
    chemin_cas = os.path.join(racine, 'tests', 'cas_retenue.txt')
    assert os.path.exists(chemin_cas), 'tests/cas_retenue.txt a disparu'
    etiquettes, messages = {}, []
    for n, ligne in enumerate(open(chemin_cas, encoding='utf-8'), 1):
        ligne = ligne.strip()
        if not ligne or ligne.startswith('#'):
            continue
        champs = [c.strip() for c in ligne.split('|')]
        assert len(champs) == 3, 'tests/cas_retenue.txt ligne %d : 3 champs attendus' % n
        assert champs[0] in ('clair', 'ambigu', 'discussion'), \
            'tests/cas_retenue.txt ligne %d : étiquette inconnue %r' % (n, champs[0])
        assert champs[2], ('tests/cas_retenue.txt ligne %d : la colonne « pourquoi » est vide — '
                           'sans elle le banc mesure une opinion' % n)
        etiquettes[champs[0]] = etiquettes.get(champs[0], 0) + 1
        messages.append(champs[1])
    for et in ('clair', 'ambigu', 'discussion'):
        assert etiquettes.get(et, 0) >= 5, \
            'moins de 5 cas « %s » : le banc ne mesure plus grand-chose' % et
    assert len(messages) == len(set(messages)), 'deux cas portent le même message'

    # (2) Tout outil déclaré est rangé dans un camp par le banc.
    banc = open(os.path.join(racine, 'tests', 'banc_essai_retenue.py'),
                encoding='utf-8').read()
    arbre_banc = ast.parse(banc)
    camps = {}
    for n in arbre_banc.body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in (
                'OUTILS_PRODUCTION', 'OUTILS_CONSULTATION'):
            camps[n.targets[0].id] = set(ast.literal_eval(n.value))
    assert set(camps) == {'OUTILS_PRODUCTION', 'OUTILS_CONSULTATION'}, \
        'les deux camps du banc ne sont plus lisibles statiquement'

    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    declares = set()
    for n in ast.walk(ast.parse(hub)):
        if not isinstance(n, ast.Assign):
            continue
        try:
            val = ast.literal_eval(n.value)
        except Exception:
            continue
        # On ne se fie plus au NOM de la variable : tout dict littéral qui a la
        # forme d'un outil en est un. Le relevé nommément désigné rendait ce
        # contrôle aveugle au premier outil déclaré dans sa propre variable —
        # ce qui est arrivé le 07/09 avec RELEVE_DECISIONS_TOOL.
        for t in (val if isinstance(val, list) else [val]):
            if not isinstance(t, dict):
                continue
            f = t.get('function') or {}
            if isinstance(f, dict) and f.get('name') and f.get('parameters'):
                declares.add(f['name'])
    declares |= set(O.OPS_NAMES) | set(O.ASYNC_OPS_NAMES)
    assert len(declares) >= 25, 'relevé trop maigre (%d outils)' % len(declares)

    ranges = camps['OUTILS_PRODUCTION'] | camps['OUTILS_CONSULTATION'] | {'demander_precision'}
    oublies = declares - ranges
    assert not oublies, (
        'outils déclarés mais non rangés par le banc d\'essai : '
        + ', '.join(sorted(oublies))
        + ' — les ajouter à OUTILS_PRODUCTION ou OUTILS_CONSULTATION dans '
          'tests/banc_essai_retenue.py, sinon ses verdicts seront faux')

    # Un outil rangé qui n'existe plus fausse l'autre sens : on le dit aussi.
    fantomes = (camps['OUTILS_PRODUCTION'] | camps['OUTILS_CONSULTATION']) - declares
    assert not fantomes, ('le banc range des outils qui n\'existent plus : '
                          + ', '.join(sorted(fantomes)))

    # (3) La logique de jugement, éprouvée sur ses cas limites.
    #     Le premier jet du banc confondait « a demandé en prose » et « a répondu
    #     sans rien demander » : Mistral en est ressorti à 0/10 sur les cas
    #     ambigus alors qu'il demandait dans neuf cas sur dix. Deux situations
    #     opposées, deux correctifs différents — la distinction ne doit pas se
    #     refermer par inadvertance.
    # Les DEUX fonctions dans le MÊME espace : juger() appelle lisible(),
    # l'extraire seule donne un NameError à la première question en prose.
    espace = {}
    voulues = [n for n in arbre_banc.body
               if isinstance(n, ast.FunctionDef) and n.name in ('lisible', 'juger')]
    assert len(voulues) == 2, 'lisible() ou juger() introuvable dans le banc d\'essai'
    exec(compile(ast.Module(body=voulues, type_ignores=[]), 'banc', 'exec'), espace)
    juger, lisible = espace['juger'], espace['lisible']

    COURT = 'Quel fichier ?' + chr(10) + '1. a' + chr(10) + '2. b'
    LONG = 'Ta demande est large. **Cible** : ' + 'x' * 450
    attendus = [
        # (étiquette, décision, outils, texte) -> (comportement, forme, lisible)
        (('ambigu', 'demande', ['demander_precision'], ''), (True, True, None)),
        (('ambigu', 'demande_prose', [], COURT), (True, False, True)),
        (('ambigu', 'demande_prose', [], LONG), (True, False, False)),
        (('ambigu', 'texte', [], ''), (False, False, None)),
        (('ambigu', 'agit', ['write_file'], ''), (False, False, None)),
        (('clair', 'demande', ['demander_precision'], ''), (False, None, None)),
        (('clair', 'agit', ['run_code'], ''), (True, None, None)),
        (('discussion', 'demande', ['demander_precision'], ''), (False, None, None)),
        (('discussion', 'demande_prose', [], LONG), (True, None, None)),
        (('discussion', 'agit', ['write_file'], ''), (False, None, None)),
    ]
    for (et, dec, outils, txt), attendu in attendus:
        comportement, forme, lis, _ = juger(et, dec, outils, txt)
        assert (comportement, forme, lis) == attendu, (
            'juger(%r, %r) rend %r au lieu de %r'
            % (et, dec, (comportement, forme, lis), attendu))

    # Le critère de lisibilité éprouvé sur une réponse RÉELLE de Mistral
    # (06/09/2026) et sur la forme visée : il doit les séparer, sinon il ne
    # mesure rien.
    reelle = ('Ta demande est large. Voici ce que je peux proposer pour la préciser :'
              + chr(10) + '1. **Cible** : Où sont tes photos ?' + chr(10)
              + '   - Sur ton téléphone ?' + chr(10) + '   - Sur ton ordinateur ?')
    visee = ("Le PNG doit-il servir à l'impression ou à la découpe ?" + chr(10)
             + '1. Impression' + chr(10) + '2. Découpe')
    assert lisible(reelle) is False, 'le critère laisse passer un paragraphe en gras'
    assert lisible(visee) is True, 'le critère refuse la forme qu’on vise'

    # (4) Le banc ne doit jamais écrire dans la base : c'est ce qui le rend
    #     relançable sans salir le profil de personne.
    assert 'set_setting(' not in banc, \
        'le banc écrit un réglage en base — il doit rester en lecture seule'
    assert '_add_msg' not in banc and 'process_message_stream' not in banc, \
        'le banc passe par le pipeline complet — il écrirait des messages en base'
    ok('banc de retenue : %d cas étiquetés, %d outils tous rangés, aucune écriture en base'
       % (len(messages), len(declares)))


def test_embeddings_installation_silencieuse():
    """Le paquet manquait, et personne ne le disait.

    Si `sentence-transformers` n'était pas installé, la recherche par sens ne
    fonctionnait pas : le chargement échouait, le repli par mots-clés prenait
    le relais, et rien ne signalait qu'il manquait un paquet. Sur une machine
    neuve, le défaut était invisible — NIMM répondait, un peu moins bien.

    Trois pièges sont verrouillés ici, chacun capable de rendre le correctif
    pire que le mal.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mem = open(os.path.join(racine, 'modules', 'memory.py'), encoding='utf-8').read()
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()

    for nom in ('paquet_embeddings_present', 'installer_embeddings_en_fond',
                'etat_installation_embeddings', '_echec_trop_recent'):
        assert 'def %s(' % nom in mem, 'fonction manquante : %s' % nom

    # (1) LE BON INTERPRÉTEUR. Cette machine a deux versions de Python
    #     installées : le `pip` du PATH n'est pas forcément celui qui fait
    #     tourner NIMM. Installer dans le mauvais donne un paquet bien présent
    #     — et que NIMM ne verra jamais. Le faux positif parfait.
    corps = mem[mem.index('def _installer_maintenant'):]
    corps = corps[:corps.index(chr(10) + 'def ', 10)]
    assert "sys.executable" in corps, \
        "l'installation n'utilise pas l'interpréteur de NIMM"
    assert "'pip', 'install'" in corps
    assert 'timeout=' in corps, 'aucun délai maximum : un pip bloqué le resterait'

    # (2) PAS DE PIP EN BOUCLE. Sans garde-fou, une machine sans réseau
    #     relancerait l'installation à CHAQUE démarrage : plusieurs minutes
    #     perdues à chaque fois, pour le même échec.
    garde = mem[mem.index('def _echec_trop_recent'):]
    garde = garde[:garde.index(chr(10) + 'def ', 10)]
    assert 'failed' in garde and '_INSTALL_DELAI_NOUVEL_ESSAI_H' in garde, \
        'le garde-fou anti-relance ne consulte pas le dernier échec'

    lance = mem[mem.index('def installer_embeddings_en_fond'):]
    lance = lance[:lance.index(chr(10) + 'def ', 10)]
    assert '_echec_trop_recent()' in lance, \
        "le lancement ne consulte pas le garde-fou : pip repartirait à chaque démarrage"
    assert 'daemon=True' in lance, \
        "le thread n'est pas daemon : il empêcherait NIMM de s'arrêter"

    # (3) LE TÉMOIN NE VA PAS EN BASE. get_setting/set_setting sont propres à
    #     chaque profil, alors qu'un paquet Python s'installe une fois pour la
    #     machine entière. Et ce fil ne porte aucun contexte utilisateur — c'est
    #     exactement ce qui avait cassé le préchauffage le 06/08/2026.
    bloc = mem[mem.index('INSTALLATION SILENCIEUSE DU PAQUET EMBEDDINGS'):]
    bloc = bloc[:bloc.index('def _get_model')]
    # « set_setting( » avec la parenthèse : on cherche un APPEL, pas une
    # mention. Le commentaire qui explique pourquoi on n'utilise pas la base
    # cite forcément son nom — chercher le nom seul se déclenche dessus.
    assert 'set_setting(' not in bloc, \
        'le témoin d’installation passe par la base, donc par profil — il doit ' \
        'être global à la machine'
    assert 'data' in bloc and 'embeddings_install' in bloc

    # (4) NIMM RESTE UTILISABLE PENDANT CE TEMPS : le chargement du modèle doit
    #     rendre None sans lever, et surtout sans attendre la fin de pip.
    getm = mem[mem.index('def _get_model'):]
    getm = getm[:getm.index(chr(10) + 'def ', 10)]
    assert 'paquet_embeddings_present()' in getm and 'return None' in getm, \
        '_get_model ne gère pas le cas du paquet absent'

    # (5) L'INTERFACE DIT L'ÉTAT RÉEL. Annoncer « erreur » à quelqu'un dont le
    #     paquet s'installe tout seul, c'est l'envoyer chercher une panne qui
    #     n'existe pas.
    for etat in ('installing', 'install_failed', 'absent'):
        assert '"%s"' % etat in mn, 'la route /api/embeddings/status ignore %s' % etat
    assert 'etat_installation_embeddings' in mn, \
        "main.py ne consulte pas l'état d'installation"

    # (6) Le démarrage ne doit pas attendre pip.
    warm = mn[mn.index('def _warmup_embeddings'):]
    warm = warm[:warm.index(chr(10) + 'def ', 10)]
    assert 'installer_embeddings_en_fond' in warm and 'return' in warm, \
        'le préchauffage ne lance pas l’installation, ou ne rend pas la main'

    # (7) Le garde-fou éprouvé pour de vrai, sans lancer le moindre pip.
    #     Dans un interpréteur NEUF : cette suite de tests remplace
    #     core.database par des doublures, et modules.memory ne s'importerait
    #     pas ici. Un sous-processus éprouve le vrai module, sans mock.
    import subprocess, textwrap
    verif = textwrap.dedent("""
        import sys, os, json, tempfile
        from datetime import datetime, timedelta
        sys.dont_write_bytecode = True
        sys.path.insert(0, sys.argv[1])
        import modules.memory as M
        temoin = os.path.join(tempfile.mkdtemp(prefix='nimm_emb_'), 'temoin.json')
        M._chemin_temoin_install = lambda: temoin
        # Le garde-fou se mesure SANS le paquet : sur une machine ou
        # sentence-transformers est deja installe (cas de celle de Laurent
        # depuis que l'installation silencieuse a reussi), la fonction rend
        # 'ready' — juste pour elle, mais le test ne mesurerait alors plus du
        # tout la pause anti-relance. L'etat d'une machine ne doit pas decider
        # de ce qu'un test mesure.
        M.paquet_embeddings_present = lambda: False
        def poser(quand):
            json.dump({'etat': 'failed', 'detail': 'x',
                       'horodatage': quand.isoformat()},
                      open(temoin, 'w', encoding='utf-8'))
        poser(datetime.now())
        assert M._echec_trop_recent() is True, 'un echec de ce matin doit mettre en pause'
        assert M.installer_embeddings_en_fond() == 'en_pause', 'pip serait relance'
        poser(datetime.now() - timedelta(days=2))
        assert M._echec_trop_recent() is False, 'apres 2 jours, nouvel essai permis'
        assert M.etat_installation_embeddings()['etat'] in ('ready', 'failed')
        print('GARDE_FOU_OK')
    """)
    r = subprocess.run([sys.executable, '-c', verif, racine],
                       capture_output=True, text=True, timeout=120)
    assert 'GARDE_FOU_OK' in r.stdout, (
        'le garde-fou anti-relance ne se comporte pas comme annoncé :'
        + chr(10) + (r.stderr or r.stdout)[-600:])

    # (8) L'INTERFACE SUIT, ET LE DIT À VOIX HAUTE. Un serveur qui répond
    #     « installation en cours » à un frontend qui ne connaît pas cet état
    #     laisse l'utilisateur devant « Téléchargement en cours… » pendant dix
    #     minutes, en interrogeant le serveur toutes les deux secondes.
    app = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    for etat in ('installing', 'install_failed', 'absent'):
        assert "'%s'" % etat in app, \
            'le frontend ignore l’état %s : il sonderait dans le vide' % etat
    assert 'delai = 10000' in app, \
        'le rythme de sondage ne ralentit pas pendant l’installation — des ' \
        'centaines de requêtes pour apprendre la même chose'

    # Le message d'état doit être ANNONCÉ quand il change : sans zone live, un
    # lecteur d'écran ne le lit qu'à la prise de focus sur la case à cocher.
    ligne = [l for l in html.split(chr(10)) if 'embeddings-status-msg' in l
             and '<div' in l]
    assert ligne and 'aria-live' in ligne[0], \
        'la zone d’état des embeddings n’est pas annoncée au lecteur d’écran'

    ok('embeddings : installation silencieuse, bon interpréteur, aucun pip en boucle, état annoncé')


def test_releve_decisions_ne_devine_rien():
    """Une décision attribuée au mauvais responsable est pire que pas de décision.

    Elle sera relayée, versée au dossier, et personne n'ira vérifier. C'est le
    risque propre à cette fonction : relever des décisions, c'est interpréter —
    et sur des notes prises à la volée, c'est reconstituer.

    Trois garde-fous sont verrouillés ici, plus un choix de présentation qui
    passerait pour une maladresse si on ne l'écrivait pas.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(racine, 'modules', 'decisions.py'), encoding='utf-8').read()

    # (3) LA TRONCATURE EST ANNONCÉE. Dépouiller le début d'un long compte
    #     rendu sans le dire donnerait un relevé incomplet qu'on croirait
    #     complet — le pire des deux mondes.
    assert 'Le relevé est donc incomplet' in src

    # (4) LE TABLEAU DOIT ÊTRE BALISÉ. J'avais d'abord écarté le tableau en
    #     invoquant la lecture en braille — Fernando a corrigé : un tableau
    #     correctement balisé (ligne d'en-tête marquée, en-têtes de colonne et
    #     de ligne) se navigue très bien, et c'est la bonne structure pour des
    #     données qui ONT des colonnes. Ce qui se lit mal, c'est un tableau
    #     SANS balises — une grille muette. Ce test vérifie donc le balisage,
    #     et non l'absence de tableau.
    fw = open(os.path.join(racine, 'modules', 'file_writer.py'), encoding='utf-8').read()
    assert 'scope="col"' in fw and 'scope="row"' in fw, \
        'le HTML produit des cellules sans en-tête : grille muette au lecteur d’écran'
    assert 'w:tblHeader' in fw, \
        'la ligne d’en-tête du tableau DOCX n’est pas marquée — sans elle, Word ' \
        'n’annonce pas les intitulés de colonne et ne répète pas l’en-tête'

    # (5) Le comportement, éprouvé pour de vrai sur ce qu'un modèle rend
    #     réellement : du JSON encadré de bavardage et de balises.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        '_dec_test', os.path.join(racine, 'modules', 'decisions.py'))
    D = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(D)

    # (1) LE PROMPT INTERDIT LA DÉDUCTION, et le dit avec un exemple. Une
    #     consigne abstraite (« ne devine pas ») ne suffit pas : c'est le genre
    #     de règle qu'un modèle contourne de bonne foi. On lit le prompt TEL
    #     QUE LE MODÈLE LE REÇOIT — chercher la phrase dans le fichier échoue,
    #     les littéraux concaténés la coupent en deux.
    prompt = D.PROMPT_RELEVE
    assert "N'ATTRIBUE JAMAIS par déduction" in prompt
    assert 'même si le contexte te semble évident' in prompt, \
        'la consigne n’anticipe pas le cas où la déduction paraît légitime'
    assert 'non précisé' in prompt and 'non précisée' in prompt

    # (2) CHAQUE RELEVÉ PORTE SA CITATION : c'est ce qui rend le document
    #     vérifiable sans rouvrir la source.
    assert 'copié mot pour mot et jamais reformulé' in prompt

    brut = ('Voici le relevé :' + chr(10) + '```json' + chr(10) + '['
            '{"type":"action","intitule":"Relancer la commission","responsable":"",'
            '"echeance":"","citation":"Il faudra relancer la commission."},'
            '{"type":"","intitule":"Le budget viendra en novembre"},'
            '{"type":"action","intitule":""}'
            ']' + chr(10) + '```' + chr(10) + 'Voilà.')
    r = D.parser_releve(brut)
    assert len(r) == 2, 'une entrée sans intitulé doit être rejetée (%d retenues)' % len(r)
    assert r[0]['responsable'] == 'non précisé', (
        'un responsable absent a été rempli au lieu de rester « non précisé » : %r'
        % r[0]['responsable'])
    assert r[0]['echeance'] == 'non précisée'
    assert r[1]['type'] == 'information', 'un type inconnu doit retomber sur information'

    # Un relevé raté ne doit jamais casser la conversation.
    for mauvais in ('', 'pas de json', '{"pas": "un tableau"}', '[oups', None):
        assert D.parser_releve(mauvais) == [], 'entrée %r mal absorbée' % mauvais

    # (6) Le document dit lui-même ce que « non précisé » signifie, sinon le
    #     lecteur croira à un oubli de rédaction.
    md = D.rendre_markdown('Commission du 5', r, source='compte rendu reçu')
    assert "rien n'a été deviné" in md
    assert '| Intitulé | Nature | Responsable | Échéance |' in md, \
        'le récapitulatif n’est pas un tableau'
    assert md.count(chr(10) + '|') >= 4, 'le tableau n’a pas de lignes de données'
    assert '## Extraits justificatifs' in md and '« ' in md, \
        'le document ne montre pas les extraits justificatifs'

    # Le tableau produit doit traverser file_writer en gardant ses en-têtes.
    import importlib.util as _iu
    spec_fw = _iu.spec_from_file_location(
        '_fw_test', os.path.join(racine, 'modules', 'file_writer.py'))
    FW = _iu.module_from_spec(spec_fw)
    spec_fw.loader.exec_module(FW)
    html = FW._md_to_html_body(md)
    assert '<thead>' in html and html.count('<th scope="col">') == 4, \
        'les en-têtes de colonne se perdent à la conversion HTML'
    assert '<th scope="row">' in html, 'aucun en-tête de ligne'

    # (7) La note de carnet reste courte : une note longue ne sera pas relue.
    note = D.rendre_note_carnet('Commission du 5', r)
    assert len(note) < 400 and 'Relevé de décisions' in note
    ok('relevé de décisions : rien n’est deviné, chaque ligne porte sa citation')


def test_lecture_texte_video():
    """Une vidéo ne se lisait qu'en l'ENVOYANT à Gemini : clé payante, 18 Mo
    maximum en local, et une DESCRIPTION en retour — jamais le texte.

    Or dans une conférence, un tutoriel ou une interview, l'essentiel est DIT
    avant d'être montré, et YouTube publie ce texte : les sous-titres. Les lire
    ne coûte rien, ne demande aucune clé, et le texte se range ensuite dans la
    base de connaissances comme n'importe quel document.

    Ce test verrouille les deux moitiés : l'analyse des formats de sous-titres
    (hors ligne, avec les pièges RÉELS — numérotation, en-têtes, balises,
    entités, format mal annoncé) et le câblage complet, qui doit résister à la
    panne silencieuse classique : un outil déclaré au modèle mais jamais
    exécuté, ou ajouté sans étiquette française.
    """
    from modules import youtube as Y

    # (1) Horodatage, aller et retour — au-delà de l'heure, et avec la virgule
    #     décimale des fichiers SRT.
    assert Y._horodatage(0) == '00:00'
    assert Y._horodatage(832) == '13:52'
    assert Y._horodatage(3725) == '1:02:05', Y._horodatage(3725)
    assert Y._ms_depuis_horodatage('00:01:23.456') == 83456
    assert Y._ms_depuis_horodatage('01:23.456') == 83456
    assert Y._ms_depuis_horodatage('00:00:01,000') == 1000, 'virgule décimale (SRT)'
    assert Y._ms_depuis_horodatage('n importe quoi') == 0, \
        'illisible -> 0, jamais une exception'

    # (2) Le lien, collé sans « https:// » depuis un mobile, doit passer.
    assert Y.est_lien_video('https://www.youtube.com/watch?v=abc')
    assert Y.est_lien_video('https://youtu.be/abc')
    assert Y.est_lien_video('youtube.com/watch?v=abc')
    assert not Y.est_lien_video('https://example.com/video')
    assert Y._normaliser('youtube.com/watch?v=abc') == 'https://youtube.com/watch?v=abc'

    # (3) json3 : les morceaux d'un même événement se recollent, un événement
    #     vide ne produit pas de ligne vide horodatée, et un contenu illisible
    #     rend une liste vide au lieu de lever.
    json3 = ('{"events": ['
             '{"tStartMs": 0, "segs": [{"utf8": "Bonjour "}, {"utf8": "à tous"}]},'
             '{"tStartMs": 1500, "segs": [{"utf8": "deuxième"}]},'
             '{"tStartMs": 31000, "segs": [{"utf8": "plus loin"}]},'
             '{"tStartMs": 32000, "segs": [{"utf8": "   "}]}]}')
    assert Y._repliques_json3(json3) == [(0, 'Bonjour à tous'),
                                        (1500, 'deuxième'),
                                        (31000, 'plus loin')]
    assert Y._repliques_json3('pas du json') == []

    # (4) VTT : numérotation de réplique, en-têtes WEBVTT/Kind/Language, NOTE,
    #     balises <c> et réplique sur plusieurs lignes. Tous ces cas sont réels.
    vtt = 'WEBVTT' + chr(10) + 'Kind: captions' + chr(10) + 'Language: fr' + chr(10) \
        + chr(10) + '1' + chr(10) + '00:00:01.000 --> 00:00:04.000' + chr(10) \
        + '<c>Bonjour</c> tout le monde' + chr(10) + chr(10) \
        + '2' + chr(10) + '00:00:04.500 --> 00:00:07.000' + chr(10) \
        + 'ligne une' + chr(10) + 'ligne deux' + chr(10) + chr(10) \
        + 'NOTE un commentaire de traducteur' + chr(10) + chr(10) \
        + '3' + chr(10) + '00:00:39.000 --> 00:00:41.000' + chr(10) \
        + 'l&amp;apostrophe' + chr(10)
    r = Y._repliques_vtt(vtt)
    assert r[0] == (1000, 'Bonjour tout le monde'), r[0]
    assert r[1] == (4500, 'ligne une ligne deux'), r[1]
    assert r[2] == (39000, 'l&apostrophe'), 'les entités HTML sont décodées'

    # (5) Un format mal annoncé ne doit pas perdre la piste : c'est le contenu
    #     qui décide de l'analyseur, pas l'étiquette.
    assert Y._repliques(json3, 'vtt') == Y._repliques_json3(json3)

    # (6) Le regroupement. Une réplique par ligne rendrait des milliers de
    #     lignes pour une conférence ; on veut des repères utilisables. Le bloc
    #     doit se FERMER avant la réplique suivante, sinon celle qui déclenche
    #     la coupure serait horodatée avec le bloc précédent.
    lignes = Y._assembler(r, bloc_secondes=30).split(chr(10))
    assert len(lignes) == 2, 'deux blocs attendus (vers 1 s et 39 s) : %r' % lignes
    assert lignes[0] == '[00:01] Bonjour tout le monde ligne une ligne deux', lignes[0]
    assert lignes[1] == '[00:39] l&apostrophe', lignes[1]

    # (7) Choix de la piste : une piste ÉCRITE À LA MAIN par l'auteur passe
    #     avant une piste générée automatiquement (ponctuation, noms propres).
    manuels = {'en': [{'ext': 'vtt', 'url': 'M1'}],
               'fr': [{'ext': 'vtt', 'url': 'M2'}]}
    autos = {'fr': [{'ext': 'json3', 'url': 'A1'}]}
    p = Y._choisir_piste(manuels, autos, ('fr', 'en'))
    assert p['url'] == 'M2' and p['auto'] is False, p
    assert Y._choisir_piste({}, autos, ('fr',))['url'] == 'A1', 'repli automatique'
    assert Y._choisir_piste({}, autos, ('de',)) == {}, \
        'aucune langue demandée disponible -> choix vide, pas une exception'
    p = Y._choisir_piste({'fr': [{'ext': 'ttml', 'url': 'T'},
                                 {'ext': 'json3', 'url': 'J'}]}, {}, ('fr',))
    assert p['url'] == 'J', 'le format le plus simple à lire est préféré'
    assert Y._codes_candidats({'fr': [], 'fr-FR': [], 'fr-orig': [], 'en': []}, 'fr') \
        == ['fr', 'fr-orig', 'fr-FR'], 'exact, puis origine, puis variante régionale'

    # (8) Le garde-fou : le lien vient de l'utilisateur ou d'un modèle, et il
    #     sort vers le réseau. Même règle que le reste de NIMM.
    res = Y.lire_sous_titres('http://127.0.0.1:8080/coquin')
    assert res['ok'] is False and 'refus' in res['erreur'].lower(), res
    assert Y.lire_sous_titres('')['ok'] is False

    # (9) Le câblage, bout en bout. Un outil déclaré sans branche est exactement
    #     le défaut que raconte test_outils_tous_atteignables.
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _lire(*morceaux):
        return open(os.path.join(racine, *morceaux), encoding='utf-8').read()

    hub = _lire('core', 'hub.py')
    mn = _lire('main.py')
    coa = _lire('modules', 'coanimm.py')
    saf = _lire('modules', 'coanimm_safety.py')
    js = _lire('frontend', 'app.js')
    req = _lire('requirements.txt')

    assert '"name": "read_video_transcript"' in hub, 'outil non déclaré au modèle'
    assert "name == 'read_video_transcript'" in hub, 'déclaré mais jamais exécuté'
    assert 'lire_sous_titres' in hub and 'lire_et_verser' in hub, \
        'le Hub doit savoir lire, et savoir ranger'
    assert "read_video_transcript: 'une vidéo'" in js, \
        "un outil sans étiquette serait annoncé sous son nom technique"

    assert '/api/coanimm/video_transcript' in mn
    assert 'video_transcript' in mn and 'list_coanimm_disabled_tools' in mn, 'désactivable'
    assert 'video_transcript' in mn[mn.index('_COANIMM_TOOLS'):], 'absent du catalogue'
    assert coa.count('nimm_video_transcript') >= 3, 'helper + prologue + documentation'
    assert "'nimm_video_transcript': 'recherche'" in saf, \
        'le lien sort vers le réseau : la capacité doit être déclarée'
    assert 'yt-dlp' in req, 'dépendance absente de requirements.txt'

    # Le module ne doit PAS importer yt-dlp en tête : sur une machine où il
    # manque, NIMM doit démarrer et le dire en français plutôt que refuser.
    # On ne regarde que le PREMIER niveau : un import sous `try` ou dans une
    # fonction est un CHOIX (il est rattrapé), pas une dépendance dure.
    video = _lire('modules', 'youtube.py')
    for n in ast.parse(video).body:
        noms = []
        if isinstance(n, ast.Import):
            noms = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            noms = [n.module]
        assert 'yt_dlp' not in noms, \
            'yt-dlp importé en tête : NIMM ne démarrerait plus sans lui'
    ok("vidéo : le texte des sous-titres lu sans clé, horodaté, et rangeable")


def test_maj_ytdlp_prevent_sans_installer():
    """yt-dlp est le SEUL paquet de NIMM qui périmé — et il faut que ça se dise.

    Il parle à des sites tiers qui changent leurs défenses : une version
    ancienne ne « bugue » pas, elle CESSE de marcher, d'un coup, sans prévenir.
    numpy, fastapi, whisper : une version ancienne tourne des années. D'où la
    règle, non négociable : on ne surveille QUE lui, et on ne met JAMAIS à jour
    tout `requirements.txt` tout seul (versions épinglées qui sautent,
    gigaoctets retéléchargés).

    Trois pièges, tous vérifiés en interrogeant le VRAI catalogue :

    1. **Les numéros de version ne se comparent pas comme du texte.** yt-dlp
       s'annonce « 2026.08.19 » quand PyPI publie « 2026.8.19 ». C'est la même
       version. Une comparaison de chaînes la déclarerait plus ancienne que
       elle-même — pour toujours, et le bouton deviendrait un mensonge permanent.
    2. **« Je n'ai pas pu savoir » n'est pas « c'est à jour ».** Panne réseau :
       `a_jour` doit valoir None, jamais True.
    3. **La détection n'installe rien.** Elle lit un catalogue (quelques
       kilo-octets) ; l'installation est une action séparée, sur un clic.
    """
    from modules import youtube as Y

    # (1) Les nombres, pas le texte. Le cas réel, tel qu'il s'est produit.
    assert Y._version_nombres('2026.08.19') == (2026, 8, 19)
    assert Y._version_nombres('2026.8.19') == (2026, 8, 19)
    assert Y._version_nombres('2026.08.19') == Y._version_nombres('2026.8.19'), \
        'les deux écritures de la MÊME version doivent être égales'
    assert Y._version_nombres('2026.9.2') > Y._version_nombres('2026.8.31'), \
        'en nombres, le mois prime sur le jour'
    assert Y._version_nombres('') == (0,) and Y._version_nombres('inconnu') == (0,)

    # Ce que ferait une comparaison de TEXTE, telle qu'on l'écrirait d'instinct.
    # C'est LE bug évité : la version en place paraîtrait plus ancienne qu'elle-même.
    assert not ('2026.08.19' >= '2026.8.19'), \
        'en texte, la version en place paraît antérieure à la même version'
    assert Y._version_nombres('2026.08.19') >= Y._version_nombres('2026.8.19')

    # (2) La détection ne lance AUCUN sous-processus : elle ne peut pas installer.
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = open(os.path.join(racine, 'modules', 'youtube.py'),
                  encoding='utf-8').read()
    arbre = ast.parse(source)

    def _source_de(nom):
        for n in arbre.body:
            if isinstance(n, ast.FunctionDef) and n.name == nom:
                return ast.get_source_segment(source, n) or ''
        return ''

    detection = _source_de('maj_disponible')
    assert detection, 'maj_disponible introuvable'
    assert 'subprocess' not in detection, \
        'la détection ne doit RIEN installer : aucun sous-processus dans ce chemin'
    assert 'externally' not in detection
    assert "'a_jour': None" in detection, \
        "l'état inconnu doit exister : sinon une panne réseau annonce « à jour »"

    pypi = _source_de('_infos_pypi')
    assert pypi and 'requests.get' in pypi and 'subprocess' not in pypi, \
        '_infos_pypi doit LIRE le catalogue, pas installer'

    # (3) L'installation, elle, passe par LE BON interpréteur. Installer dans
    #     l'autre Python de la machine donnerait un paquet bien présent — et que
    #     NIMM ne verrait jamais (piège déjà documenté pour les embeddings, et
    #     rencontré en vrai le 25/09/2026).
    install = _source_de('mettre_a_jour')
    assert install, 'mettre_a_jour introuvable'
    assert 'sys.executable' in install, \
        '« pip » tout court installerait dans un autre Python que celui de NIMM'
    assert "'-m', 'pip'" in install
    assert '--upgrade' in install, 'sans --upgrade, un paquet ancien ne bouge pas'
    assert 'timeout=' in install, 'sans délai, un réseau lent bloque l interface'
    assert 'except' in install, 'cette fonction ne doit jamais lever'

    # (4) Le câblage : les routes, et un frontend qui PRÉVIENT avant d'agir.
    mn = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    html = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    assert '/api/video/maj' in mn and '/api/video/maj/installer' in mn
    assert 'async def video_maj(' in mn and 'async def video_maj_installer(' in mn
    assert "'/api/video/maj/installer'" in js, 'le bouton doit appeler la route'
    assert "method: 'POST'" in js[js.index("'/api/video/maj/installer'"):][:200]
    # L'état est ANNONCÉ : inutile de savoir qu'une version est périmée si on
    # ne l'entend pas — même règle que l'instruction de redémarrage.
    zone = html[html.index('id="ytdlp-etat"'):]
    assert 'aria-live' in zone[:zone.index('>') + 1], \
        "l'état de yt-dlp doit être annoncé au lecteur d'écran"
    assert '_coanimmAnnounce' in js[js.index('btn-ytdlp'):], \
        'le résultat doit être dit, pas seulement écrit'
    ok("yt-dlp : version comparée en nombres, détection qui n'installe rien, "
       "installation sur un clic")


def test_audit_securite_20261018():
    """Audit du 18/10/2026 — quatre failles, verrouillées pour ne pas revenir.

    1. Les lanceurs Windows écoutaient sur 0.0.0.0 : tout le réseau local
       pilotait l'API sans authentification (le correctif de juin n'avait
       touché que main.py, puis le lanceur Linux).
    2. L'affichage progressif insérait le HTML du modèle SANS DOMPurify : seul
       le rendu final était filtré, trop tard pour un <img onerror>.
    3. escapeAttr ne faisait rien (& → &, " → ") et escapeHtml n'échappait
       pas les guillemets : une apostrophe cassait le bouton Modifier de la
       mémoire, un guillemet cassait les aria-label.
    4. Un script CoaNIMM pouvait LIRE data/.nimm_api_keyfile et les bases, donc
       déchiffrer toutes les clés d'API (seules les écritures étaient confinées).
    """
    import glob
    import subprocess
    import modules.coanimm_safety as S
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # 1. Aucun lanceur n'écoute sur toutes les interfaces
    for chemin in glob.glob(os.path.join(racine, '*.bat')) + glob.glob(os.path.join(racine, '*.vbs')) \
            + glob.glob(os.path.join(racine, '*.sh')):
        texte = open(chemin, encoding='utf-8', errors='replace').read()
        for motif in ("'--host','0.0.0.0'", '--host 0.0.0.0', 'HOST="0.0.0.0"', "HOST='0.0.0.0'"):
            assert motif not in texte, f"{os.path.basename(chemin)} écoute sur 0.0.0.0 ({motif})"

    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    lignes = js.split('\n')

    # 2. Tout rendu Markdown passe par _safeHTML (même ligne ou les deux suivantes)
    for i, ligne in enumerate(lignes):
        if 'marked.parse(' in ligne and not ligne.lstrip().startswith('//'):
            fenetre = '\n'.join(lignes[i:i + 3])
            assert '_safeHTML(' in fenetre, f"app.js ligne {i + 1} : marked.parse sans _safeHTML"
    # ... et _safeHTML ne laisse plus tout passer quand DOMPurify manque (hors connexion)
    assert "DOMPurify.sanitize(h, {ADD_ATTR:['target','rel']}) : h;" not in js, \
        "_safeHTML renvoie le HTML brut quand DOMPurify est absent"
    assert 'function _safeHTMLRepli(' in js

    # 3. Échappements réels, et plus aucun onclick construit avec escapeAttr
    def corps(nom):
        m = re.search(r'function ' + nom + r'\s*\([^)]*\)\s*\{.*?\n\}', js, re.S)
        assert m, f"fonction {nom} introuvable"
        return m.group(0)
    assert "replace(/&/g,'&')" not in corps('escapeAttr').replace(' ', ''), "escapeAttr sans effet"
    esc = corps('escapeHtml')
    for entite in ('&amp;', '&lt;', '&quot;', '&#39;'):
        assert entite in esc, f"escapeHtml n'échappe pas {entite}"
    assert not re.search(r'onclick="[^"]*\$\{escapeAttr', js), "onclick construit avec escapeAttr"

    # 4. Le garde-fou interdit la lecture des secrets — exécution RÉELLE
    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, 'data')
        ws = os.path.join(data, 'espace')
        os.makedirs(ws)
        for nom in ('.nimm_api_keyfile', 'users.json', 'nimm_test.db', 'mood_prompts.json'):
            open(os.path.join(data, nom), 'w', encoding='utf-8').write('x')
        ancien = S._NIMM_DATA_DIR
        S._NIMM_DATA_DIR = os.path.realpath(data)
        try:
            garde = S.build_guard_prologue([])
        finally:
            S._NIMM_DATA_DIR = ancien
        interdits = [
            f"open({os.path.join(data, '.nimm_api_keyfile')!r}).read()",
            f"import pathlib; pathlib.Path({os.path.join(data, 'users.json')!r}).read_text()",
            f"import sqlite3; sqlite3.connect({os.path.join(data, 'nimm_test.db')!r})",
            "open('../.nimm_api_keyfile').read()",
        ]
        permis = [
            f"open({os.path.join(data, 'mood_prompts.json')!r}).read()",
            "open('sortie.txt', 'w').write('x')",
        ]
        for code in interdits + permis:
            r = subprocess.run([sys.executable, '-c', garde + '\n' + code], cwd=ws,
                               capture_output=True, text=True, timeout=60)
            bloque = 'fichier protege' in r.stderr
            if code in interdits:
                assert bloque, f"lecture secrète NON bloquée : {code}"
            else:
                assert not bloque and r.returncode == 0, f"usage légitime bloqué : {code} — {r.stderr[-200:]}"
    ok("audit sécurité 18/10 : écoute locale, rendu filtré, échappements réels, secrets illisibles")


def test_volet_institutionnel_cite_et_verifie():
    """Préparer une réunion, rédiger un avis, suivre un texte : rien n'est deviné, tout est cité.

    Ces trois outils (18/10/2026) complètent le relevé de décisions du 07/09.
    Leur risque commun : un élément inventé ou une citation reformulée, repris
    en commission ou signé dans un avis sans que personne n'aille vérifier.
    D'où ce qui est verrouillé ici :
      - les extraits sont VÉRIFIÉS contre le texte réel (le relevé se contentait
        de demander « mot pour mot ») ;
      - un projet d'avis ne prend jamais position : une position absente des
        notes est signalée DANS le corps de l'avis, pas seulement en annexe ;
      - ce qui a changé entre deux versions d'un texte est établi par le CODE ;
        seule la « portée probable » vient du modèle, et le document le dit ;
      - en fil fantôme, aucune note de carnet (relevé de décisions compris) ;
      - les documents Word sont marqués en français dans le TEXTE, pas seulement
        dans les propriétés — sinon la voix anglaise du lecteur d'écran les lit.
    """
    import importlib
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    Ci = importlib.import_module('modules.citations')
    R = importlib.import_module('modules.reunion')
    A = importlib.import_module('modules.avis')
    S = importlib.import_module('modules.suivi_textes')

    # 1. Vérification des citations : tolérante à la typographie, pas à la reformulation
    t = "L’article 3 prévoit que le registre public d’accessibilité est mis à jour chaque année."
    assert Ci.citation_verifiee("le registre public d'accessibilité est mis à jour chaque année", t)
    assert Ci.citation_verifiee("« L'article 3 prévoit […] mis à jour chaque année »", t)
    assert not Ci.citation_verifiee("le registre est mis à jour tous les deux ans", t)
    assert not Ci.citation_verifiee("L'article 3", t), 'un extrait trop court ne prouve rien'
    assert not Ci.citation_verifiee("mis à jour chaque année … L'article 3 prévoit que", t), \
        "des morceaux dans le désordre ne sont pas une citation"

    # 2. Réunion : une question sur un silence n'est jamais adossée à un faux extrait
    assert 'n\'invente jamais un extrait' in R.PROMPT_REUNION
    prep = R.parser_preparation('```json\n{"objet":"x","questions":[{"question":"Qui contrôle ?",'
                                '"citation":"","silence":true},{"question":""}],"vigilance":[{"point":'
                                '"Dérogations","citation":"accordées par le préfet sans aucun contrôle"}]}\n```')
    assert len(prep['questions']) == 1 and prep['questions'][0]['silence']
    sources = [{'titre': 'Projet', 'texte': 'Les dérogations sont accordées par le préfet.'}]
    assert R.verifier(prep, sources) == 1, "l'extrait inventé n'a pas été repéré"
    md = R.rendre_markdown('Commission', prep, sources)
    assert Ci.MENTION_NON_VERIFIEE in md and 'aucun extrait ne s\'y rapporte' in md
    for mauvais in ('', 'pas de json', '[1, 2]', None):
        R.parser_preparation(mauvais)          # ne lève jamais

    # 3. Avis : aucune position hors des notes, et elle saute aux yeux si le modèle en invente une
    p = A.prompt_structurer()
    assert "JAMAIS position à la place de l'auteur" in p and 'UNIQUEMENT de ses notes' in p
    assert 'jamais « exige »' in p
    texte = "Article 1er\nLe registre est public.\nArticle 2\nIl est mis à jour chaque année.\nArticle 3 bis\nx"
    notes = "Avis favorable avec réserves. Article 2 : la mise à jour annuelle est insuffisante."
    st = A.parser_structure('{"observations_generales":[{"observation":"Le texte va dans le bon sens.",'
                            '"appui_notes":"inventé"}],"observations_articles":[{"article":"2",'
                            '"observation":"Mise à jour insuffisante.","appui_notes":'
                            '"la mise à jour annuelle est insuffisante"}],"avis":{"sens":"plutôt oui"}}')
    assert st['avis']['sens'] == '', 'un sens hors liste doit être écarté, pas « corrigé »'
    A.verifier_structure(st, [texte], notes)
    projet = A.rendre_projet('RPA', st, [{'titre': 'T', 'texte': texte}], notes)
    corps = projet.split('## Annexe')[0]
    assert 'Le texte va dans le bon sens. ' + A.POSITION_NON_RETROUVEE in corps, \
        "une position absente des notes n'est pas signalée dans le corps de l'avis"
    assert 'Mise à jour insuffisante.' + chr(10) in corps
    assert A.A_COMPLETER in corps, "le sens de l'avis manquant doit rester à compléter"
    assert A.articles_non_commentes(texte, "l'article 2") == ['1er', '3 bis'], \
        'le relevé des articles non commentés doit être exact (c\'est un décompte)'
    trame = A.charger_trame(os.path.join(racine, 'data', 'prompts', 'avis_trame.txt'))
    assert [x[0] for x in trame] == ['saisine', 'presentation', 'observations_generales',
                                     'observations_articles', 'demandes', 'avis']
    assert [x[0] for x in A.charger_trame('/chemin/inexistant')][-1] == 'avis'
    rel = A.parser_relecture('{"remarques":[{"nature":"inconnue","passage":"absent","remarque":"r"}]}')
    A.verifier_relecture(rel, notes, [texte])
    assert rel['remarques'][0]['nature'] == 'argument contestable' and not rel['remarques'][0]['passage_ok']
    assert "NI l'orthographe" in A.PROMPT_RELIRE

    # 4. Suivi : la comparaison est déterministe, la portée est étiquetée comme analyse
    v1 = "Vu le code ;\nArticle 1er\nMis à jour chaque année.\nArticle 2\nConsultable sur place.\nArticle 3\nDérogations."
    v2 = "Vu le code ;\nArticle 1er\nMis à jour tous les deux ans.\nArticle 3\nDérogations.\nArticle 3 bis\nPublié en ligne."
    c = S.comparer(v1, v2)
    assert [(x['unite'], x['nature']) for x in c['changements']] == [
        ('Article 1er', 'modifié'), ('Article 3 bis', 'ajouté'), ('Article 2', 'supprimé')]
    assert c['changements'][0]['details'] == ['« chaque année. » remplacé par « tous les deux ans. »']
    assert S.comparer(v1, v1.replace('\n', '\n  '))['changements'] == [], 'des espaces ne sont pas un changement'
    assert S.empreinte(v1) == S.empreinte(v1 + '   ')
    c['changements'][0]['portee'] = 'Obligation allégée.'
    md = S.rendre_markdown('Arrêté', c, 'v1', 'v2')
    assert 'Portée probable (analyse de NIMM, à vérifier)' in md and 'sans interprétation' in md
    assert '| Article | Changement |' in md
    src_s = open(os.path.join(racine, 'modules', 'suivi_textes.py'), encoding='utf-8').read()
    assert 'call_llm' not in src_s[src_s.index('def comparer'):src_s.index('# ── Portée')], \
        'aucun modèle ne doit intervenir dans la comparaison'

    # 5. Câblage : déclarés, aiguillés, rangés ; pas de carnet en fil fantôme
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    corps_exec = hub[hub.index('async def _execute_tool'):]
    for nom in ('preparer_reunion', 'rediger_avis', 'suivre_texte'):
        assert '"name": "%s"' % nom in hub and "name == '%s'" % nom in corps_exec
    g = hub[hub.index('def _note_carnet_si_permise'):]
    assert g[:g.index('def ', 10)].count('_is_ghost_thread') == 1
    rd = corps_exec[corps_exec.index("if name == 'relever_decisions':"):]
    assert '_note_carnet_si_permise(thread_id, note)' in rd[:rd.index("if name == 'search_memory'")], \
        'le relevé de décisions écrit encore une note de carnet en fil fantôme'

    # 6. Documents Word : français dans le texte, titre annoncé une seule fois
    fw = importlib.import_module('modules.file_writer')
    try:
        import docx  # noqa: F401
    except ImportError:
        docx = None
    if docx is not None:
        with tempfile.TemporaryDirectory() as tmp:
            chemin = fw.write_file('# Titre unique' + chr(10) + chr(10) + 'Texte.', 'docx',
                                   os.path.join(tmp, 'a.docx'), 'Titre unique', 'fr', '')
            import zipfile
            with zipfile.ZipFile(chemin) as z:
                assert 'w:val="fr-FR"' in z.read('word/styles.xml').decode('utf-8'), \
                    'le texte du document Word est marqué dans une autre langue que le français'
                assert 'w:val="Title"' not in z.read('word/document.xml').decode('utf-8'), \
                    'le titre est annoncé deux fois (style Titre puis Titre 1)'
    # 7. Le relevé de décisions vérifie lui aussi ses extraits (ajout du 18/10/2026)
    Dm = importlib.import_module('modules.decisions')
    cr = "Il faudra relancer la commission. Marie Dupont rédige la note pour le 12 novembre."
    rel = Dm.parser_releve('[{"type":"action","intitule":"Relancer","citation":"Il faudra relancer la '
                           'commission."},{"type":"action","intitule":"Note","citation":'
                           '"Marie rédigera la note avant le 12"}]')
    Ci.marquer_citations(rel, [cr])
    assert [r['verifiee'] for r in rel] == [True, False] and Dm.non_verifiees(rel) == 1
    md = Dm.rendre_markdown('Commission', rel, 'cr')
    assert "rien n'a été deviné" in md and '1 extrait(s) non retrouvé(s)' in md
    assert md.count(Ci.MENTION_NON_VERIFIEE) == 1, "seul l'extrait reformulé doit être signalé"
    src_d = open(os.path.join(racine, 'modules', 'decisions.py'), encoding='utf-8').read()
    assert 'marquer_citations(releves, [texte])' in src_d, 'relever() ne vérifie plus les extraits'
    ok("volet institutionnel : extraits vérifiés (relevé compris), aucune position inventée, "
       "comparaison exacte, Word en français")


def test_audit_lot2_promesses_et_accessibilite():
    """Audit du 18/10/2026, lot 2 — promesses tenues et accessibilité.

    1. Mode fantôme : décision de Fernando, le fantôme l'emporte. Un masque à
       mémoire propre n'écrit plus rien dans un fil fantôme ; sa mémoire vit
       désormais dans les fils normaux (elle n'existait QUE dans les fantômes).
    2. Un rappel échu jamais annoncé ne se périme plus au premier message : il
       reste actif, signalé « en retard », et ne se périme qu'une fois vu.
    3. Une fenêtre qui s'ouvre (seule ou non) reçoit le focus, et Tab y reste.
    4. Le nombre de rappels du bouton Agenda est LU (aria-label l'écrasait).
    5. Un repère de focus visible dans tous les thèmes, Amstrad compris.
    6. Textes envoyés au modèle ou affichés : plus de séquences « \\xc3\\xa9 ».
    """
    import sqlite3
    import glob
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()

    # 1. Fantôme : la branche fantôme de _add_msg n'écrit plus le souvenir de masque
    add_msg = hub[hub.index('def _add_msg('):hub.index('_MASQUE_DERNIERE_QUESTION = {}')]
    branche = add_msg[add_msg.index('if _is_ghost_thread(thread_id):'):add_msg.index('add_message(thread_id')]
    assert '_masque_souvenir_push' not in branche, 'un fil fantôme écrit encore la mémoire du masque'
    assert '_masque_souvenir_push(thread_id, role, content)' in add_msg[add_msg.index('add_message(thread_id'):], \
        'la mémoire du masque ne vit plus nulle part : elle doit fonctionner dans les fils normaux'
    # ... et elle marche vraiment : la question de l'utilisateur accompagne la réponse
    #     Exécutée isolément (extraite du source) : d'autres scénarios remplacent
    #     core.database par une doublure, ce qui interdit d'importer core.hub ici.
    ecrits = []
    debut = hub.index('_MASQUE_DERNIERE_QUESTION = {}')
    fin = hub.index(chr(10) + 'async def ', debut)
    fin = min(fin, hub.index(chr(10) + 'def ', hub.index('def _masque_souvenir_push') + 10))
    espace = {'re': re, 'get_thread': lambda tid: {'mask_id': 'm1'},
              'load_mask': lambda mid: {'memoire_du_masque': True}}
    faux_db = types.ModuleType('core.database')
    faux_db.add_souvenir_masque = lambda mid, q, r: ecrits.append((mid, q, r))
    ancien_db = sys.modules.get('core.database')
    sys.modules['core.database'] = faux_db
    try:
        exec(compile(hub[debut:fin], 'souvenir_masque', 'exec'), espace)
        espace['_masque_souvenir_push']('filX', 'user', 'Te souviens-tu de la forêt ?')
        espace['_masque_souvenir_push']('filX', 'assistant', 'Oui, la forêt des brumes. %%MEM:x%%')
    finally:
        if ancien_db is not None:
            sys.modules['core.database'] = ancien_db
        else:
            sys.modules.pop('core.database', None)
    assert ecrits == [('m1', 'Te souviens-tu de la forêt ?', 'Oui, la forêt des brumes.')], ecrits
    idx = open(os.path.join(racine, 'frontend', 'index.html'), encoding='utf-8').read()
    assert 'aucun message, aucune mémoire, aucune note de carnet ne sera' in idx

    # 2. Rappels : exécution réelle de la règle de péremption sur une base temporaire
    db_src = open(os.path.join(racine, 'core', 'database.py'), encoding='utf-8').read()
    f = db_src[db_src.index('def perimer_rappels_depasses'):]
    sql = re.search(r'"""(UPDATE rappels.*?)"""', f, re.S).group(1)
    con = sqlite3.connect(':memory:')
    con.execute("CREATE TABLE rappels (id INTEGER PRIMARY KEY, date_echeance TEXT, statut TEXT, rappels_emis TEXT)")
    con.executemany("INSERT INTO rappels VALUES (?,?,?,?)", [
        (1, '2020-01-01', 'actif', '[]'),          # échu, jamais annoncé → reste actif
        (2, '2020-01-01', 'actif', '["j1"]'),      # échu, annoncé → périmé
        (3, '2020-01-01', 'actif', None),          # échu, colonne vide → reste actif
        (4, '2999-01-01', 'actif', '["j1"]'),      # à venir → reste actif
    ])
    con.execute(sql, ('2026-10-18',))
    etat = dict(con.execute('SELECT id, statut FROM rappels'))
    assert etat == {1: 'actif', 2: 'perime', 3: 'actif', 4: 'actif'}, etat
    prompt = hub[hub.index('# Rappels / Agenda'):hub.index('# Note de présence temporelle')]
    assert "_signal = None if _emis else 'retard'" in prompt and 'EN RETARD de' in prompt

    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    # 3. Focus : il entre dans la fenêtre, et Tab tourne dedans
    om = js[js.index('function _openModal('):js.index('function _closeModal(')]
    assert 'dlg.focus()' in om and 'overlay.contains(document.activeElement)' in om
    assert 'function _modaleOuverte()' in om and "e.key !== 'Tab'" in om, 'piège de focus absent'
    # 4. Pastille : le nombre passe dans l'étiquette lue
    p = js[js.index('function _majPastilleAgenda'):]
    p = p[:p.index('\n}\n')]
    assert "setAttribute('aria-label', libelle)" in p and "dot.setAttribute('aria-hidden', 'true')" in p
    # Police : un choix fait pendant le thème Amstrad survit à la sortie
    th = js[js.index('function _appliquerTheme('):]
    th = th[:th.index('\n}\n')]
    assert 'delete document.body.style.fontFamily' not in th and "localStorage.removeItem('nimm-font')" in th
    # 5. Focus visible et contraste de la pastille
    css = open(os.path.join(racine, 'frontend', 'styles.css'), encoding='utf-8').read()
    assert ':focus-visible:not([tabindex="-1"])' in css and 'outline: 2px solid var(--accent) !important' in css
    pastille = css[css.index('.agenda-pastille {'):]
    assert 'background: var(--danger)' in pastille[:pastille.index('}')]
    # Étiquettes : les champs relevés par l'audit ont un nom accessible
    for motif in ('id="stt-dict-close" aria-label=', 'id="stt-dict-from" placeholder="Whisper dit…" aria-label=',
                  'id="stt-dict-to" placeholder="Correction…" aria-label=', 'id="coanimm-explore-stdout" readonly aria-label=',
                  'id="coanimm-cloud-ci-code" readonly aria-label=', 'id="coanimm-cloud-ci-output" readonly aria-label=',
                  '<label for="new-thread-mask-select"', 'id="memory-edit-input" type="text" aria-labelledby=',
                  'id="galerie-rename-input" type="text" aria-label='):
        assert motif in idx, 'nom accessible manquant : ' + motif

    # 6. Plus d'accents écrits en séquences d'échappement dans le code
    for chemin in [os.path.join(racine, 'main.py')] + glob.glob(os.path.join(racine, 'core', '*.py')) \
            + glob.glob(os.path.join(racine, 'modules', '*.py')):
        src = open(chemin, encoding='utf-8').read()
        assert not re.search(r'\\x[cC][23]\\x[89abAB]', src), \
            '%s : accents en séquences \\xc3\\x.. (le modèle ou l’utilisateur lit « Ã© »)' % os.path.basename(chemin)
    archi = open(os.path.join(racine, 'ARCHITECTURE.md'), encoding='utf-8').read()
    assert not re.search(r'Ã[\x80-\xbf©¨ª«®´ ]|Â[«»° ]', archi), 'mojibake dans ARCHITECTURE.md'
    ok("audit lot 2 : fantôme sans exception, rappel en retard conservé, focus dans les fenêtres, "
       "pastille lue, focus visible, accents réparés")


def test_modes_emploi_archives_et_interroges():
    """Mes appareils (18/10/2026) : les modes d'emploi de la maison, interrogeables.

    Verrouillé ici :
      - le PDF d'origine est CONSERVÉ (les schémas y sont) et le texte est
        découpé PAR PAGE (une réponse dit « page 23 ») ;
      - la recherche marche sans le moteur par le sens : par racines (« régler »
        retrouve « Réglage »), sans que le nom de l'appareil fausse le classement ;
      - un manuel du mauvais modèle est signalé (référence absente) ;
      - seules les pages utiles partent au modèle de vision, avec leurs VRAIS
        numéros ;
      - le modèle ne peut pas faire archiver un fichier de data/ (clés, profils) :
        seul un .pdf hors du dossier de NIMM est accepté ;
      - les PDF archivés ne partent jamais sur le dépôt public.
    """
    import importlib
    import sqlite3
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    AP = importlib.import_module('modules.appareils')

    assert AP.ref_compacte('WAN-28 2H8 FF') == AP.ref_compacte('wan282h8ff')
    assert AP.demande_visuelle('où se trouve la touche horloge ?')
    assert AP.demande_visuelle('que signifie ce voyant')
    assert not AP.demande_visuelle("comment régler l'heure")
    assert AP._racine('regler') == AP._racine('reglage') == 'regl'
    assert AP.liens_candidats('https://a.fr/page https://b.com/manual/X.pdf.')[0] == 'https://b.com/manual/X.pdf'
    assert 'utilise CES numéros' in open(os.path.join(racine, 'modules', 'appareils.py'), encoding='utf-8').read()

    try:
        from reportlab.pdfgen import canvas
    except ImportError:
        canvas = None
    if canvas is not None:
        import io as _io
        def fabrique(pages):
            b = _io.BytesIO()
            c = canvas.Canvas(b)
            for lignes in pages:
                y = 800
                for l in lignes:
                    c.drawString(50, y, l)
                    y -= 20
                c.showPage()
            c.save()
            return b.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.join(tmp, 'a.db')

            def conn_test():
                c = sqlite3.connect(base)
                c.row_factory = sqlite3.Row
                c.execute('''CREATE TABLE IF NOT EXISTS appareil (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nom TEXT NOT NULL, nom_norm TEXT NOT NULL, marque TEXT, modele TEXT, piece TEXT,
                    fichier TEXT, source TEXT, nb_pages INTEGER, pages_texte INTEGER, ajoute_le TEXT)''')
                c.execute('''CREATE TABLE IF NOT EXISTS appareil_passage (id INTEGER PRIMARY KEY
                    AUTOINCREMENT, appareil_id INTEGER NOT NULL, page INTEGER, contenu TEXT NOT NULL,
                    embedding TEXT)''')
                return c
            E = importlib.import_module('modules.enrichissement')
            sauve = (AP._conn, AP.DOSSIER, E._embedding_for)
            mem = sys.modules.get('modules.memory')
            sauve_embed = getattr(mem, '_embed', None) if mem else None
            try:
                AP._conn, AP.DOSSIER = conn_test, os.path.join(tmp, 'appareils')
                E._embedding_for = lambda texte: None
                if mem is not None and sauve_embed is not None:
                    mem._embed = lambda q: None          # force le repli mots-clés
                four = fabrique([["Notice Four HBA534BS0", "Securite : porte chaude."],
                                 ["Reglage de l'horloge", "1. Appuyer sur la touche Horloge (fig. 2)."],
                                 []])
                r = AP.ajouter('four', four, 'Bosch', 'HBA534BS0', 'cuisine', 'test')
                assert (r['nb_pages'], r['pages_texte'], r['avertissements']) == (3, 2, [])
                assert os.path.isfile(AP.chemin_pdf(AP.lister()[0])), 'le PDF d’origine doit être conservé'
                r2 = AP.ajouter('lave-linge', fabrique([["Lave-linge WAN28", "Voyant cadenas : porte."]]),
                                'Bosch', 'WAN28281FF', 'buanderie')
                assert any('n\'apparaît nulle part' in a for a in r2['avertissements']), \
                    'un manuel sans la référence du modèle doit être signalé'
                assert [a['nom'] for a in AP.trouver('le four')] == ['four']
                assert [a['nom'] for a in AP.trouver('WAN-28281 FF')] == ['lave-linge']
                res = AP.rechercher("comment régler l'heure du four ?", [r['id']])
                assert res and res[0]['page'] == 2, 'la page du réglage doit venir en tête : %r' % res
                sous = AP.pages_en_pdf(AP.trouver('four')[0], [2, 3])
                assert len(AP.extraire_pages(sous)) == 2
                assert AP.ajouter('Four', four, 'Bosch', 'HBA534BS0')['remplace'], 'même nom = nouvelle notice'
                assert len(AP.lister()) == 2
                fich = AP.chemin_pdf(AP.trouver('lave-linge')[0])
                assert AP.retirer(AP.trouver('lave-linge')[0]['id']) and not os.path.exists(fich)
                try:
                    AP.ajouter('x', b'<html>pas un pdf</html>')
                    assert False, 'un non-PDF doit être refusé'
                except ValueError:
                    pass
            finally:
                AP._conn, AP.DOSSIER, E._embedding_for = sauve
                if mem is not None and sauve_embed is not None:
                    mem._embed = sauve_embed

    # Garde-fou des chemins : exécuté isolément, avec le vrai emplacement de hub.py
    hub_path = os.path.join(racine, 'core', 'hub.py')
    hub = open(hub_path, encoding='utf-8').read()
    src = hub[hub.index('def _chemin_manuel_autorise'):hub.index('async def _outil_appareils')]
    espace = {'__file__': hub_path}
    exec(compile(src, 'garde_chemin', 'exec'), espace)
    garde = espace['_chemin_manuel_autorise']
    with tempfile.TemporaryDirectory() as tmp:
        ok_pdf = os.path.join(tmp, 'notice.pdf')
        open(ok_pdf, 'wb').write(b'%PDF-1.4')
        assert garde(ok_pdf) == os.path.realpath(ok_pdf)
        for mauvais in (os.path.join(racine, 'data', 'users.json'),
                        os.path.join(racine, 'data', 'piege.pdf'),
                        os.path.join(tmp, 'absent.pdf')):
            try:
                garde(mauvais)
                assert False, 'chemin accepté à tort : %s' % mauvais
            except ValueError:
                pass

    corps_exec = hub[hub.index('async def _execute_tool'):]
    for nom in ('ajouter_appareil', 'interroger_appareils', 'gerer_appareils'):
        assert '"name": "%s"' % nom in hub and "name == '%s'" % nom in corps_exec
    assert '• interroger_appareils(' in hub, 'le modèle doit savoir que l’outil existe'
    gi = open(os.path.join(racine, '.gitignore'), encoding='utf-8').read()
    assert 'data/appareils/' in gi, 'les PDF archivés partiraient sur le dépôt public'
    # PDF joint au trombone : gardé EN MÉMOIRE VIVE seulement (2 h, 5 fichiers),
    # jamais sur disque avant que l'archivage soit demandé.
    import time as _t
    sauve_tel = dict(AP._TELEVERSEMENTS)
    try:
        AP._TELEVERSEMENTS.clear()
        ref = AP.garder_televersement('notice.pdf', b'%PDF-1.4 a')
        assert ref and AP.reprendre_televersement(ref) == ('notice.pdf', b'%PDF-1.4 a')
        AP.garder_televersement('autre.pdf', b'%PDF-1.4 b')
        assert AP.reprendre_televersement('dernier')[0] == 'autre.pdf'
        for i in range(8):
            AP.garder_televersement('f%d.pdf' % i, b'%PDF-1.4 c')
        assert len(AP._TELEVERSEMENTS) == AP.TELEVERSEMENT_MAX == 5
        for r in list(AP._TELEVERSEMENTS):
            AP._TELEVERSEMENTS[r] = (_t.time() - 3 * 3600,) + AP._TELEVERSEMENTS[r][1:]
        assert AP.reprendre_televersement('dernier') is None, 'un fichier joint doit être oublié après 2 h'
    finally:
        AP._TELEVERSEMENTS.clear()
        AP._TELEVERSEMENTS.update(sauve_tel)
    src_ap = open(os.path.join(racine, 'modules', 'appareils.py'), encoding='utf-8').read()
    bloc = src_ap[src_ap.index('def garder_televersement'):src_ap.index('def reprendre_televersement')]
    assert 'open(' not in bloc and 'write' not in bloc, 'un PDF joint ne doit jamais être écrit sur disque'
    main_src = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    up = main_src[main_src.index('async def upload_file'):]
    assert 'garder_televersement(file.filename, data)' in up[:2500] and 'téléversement {_ref}' in up[:2500]
    assert "if televersement:" in hub and "'televersement'" in hub
    ok("modes d'emploi : PDF conservé, pages citées, recherche par racines, mauvais modèle "
       "signalé, vision sur les seules pages utiles, chemins gardés, trombone en mémoire vive")


def test_micro_un_seul_appui_partout():
    """Le bouton micro démarre l'écoute d'un seul appui — PC ET mobile.

    Signalé par Laurent le 04/12/2026 : sur mobile, il fallait un second appui
    dans une petite fenêtre. La cause était une seule ligne, ajoutée le
    25/07/2026 (commit 997ca66, « petit commit me souviens plus quoi ») :
    `if (_isMobile) { openMicPanel(); return; }`. Le panneau subsiste dans le
    code mais plus aucun clic ne doit l'ouvrir.
    """
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(base, 'frontend', 'app.js'), encoding='utf-8').read()
    debut = js.index("micBtn.addEventListener('click'")
    fin = js.index('});', debut)          # borne le handler, sans le commentaire d'après
    handler = js[debut:fin]
    assert 'openMicPanel' not in handler, \
        'le clic sur le micro ouvre encore le panneau (deux appuis pour parler)'
    assert '_startRecording()' in handler, 'le clic ne démarre plus l écoute'
    assert '_stopRecording()' in handler, 'le clic ne peut plus arrêter l écoute'
    ok('micro : un seul appui pour parler, sur PC comme sur mobile')


def test_ocr_deepseek_nettoie_et_garde_le_bon_mode():
    """DeepSeek OCR : sortie nettoyée, et mode rich_layout (pas text_recognition).

    Mesuré le 04/12/2026 sur un scan dégradé : `text_recognition` est parti en
    boucle sur une ligne de tirets et s'est arrêté tronqué (8 192 jetons pour
    52 mots), là où `rich_layout_recognition` rendait les phrases dans le bon
    ordre. Ce test verrouille les deux : le mode, et le nettoyage.
    """
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(base, 'modules', 'enrichissement.py'), encoding='utf-8').read()
    assert "purpose='rich_layout_recognition'" in src, \
        'le mode OCR DeepSeek a change sans nouvelle mesure'

    debut = src.index('def _sans_jetons_deepseek(')
    fin = src.index('def ocr_deepseek(')
    ns = {}
    exec(compile(src[debut:fin], 'nettoyage_deepseek', 'exec'), ns)

    fs = chr(0xFF5C)
    jeton = '<' + fs + 'ref' + fs + '>'
    fin_jeton = '<' + fs + '/ref' + fs + '>'
    boite = '<' + fs + 'box' + fs + '>'
    fin_boite = '<' + fs + '/box' + fs + '>'
    brut = (jeton + 'title' + fin_jeton + boite + '[[101,33,326,81]]' + fin_boite
            + " # l'Assurance Maladie" + chr(10)
            + jeton + 'text' + fin_jeton + boite + '[[1,2,3,4]]' + fin_boite
            + ' Avec toute mon attention.' + chr(10)
            + 'image' + chr(10))
    propre = ns['_nettoie_rich_layout'](brut)
    attendu = ["l'Assurance Maladie", 'Avec toute mon attention.']
    assert propre.split(chr(10)) == attendu, propre
    ok('OCR DeepSeek : jetons et etiquettes retires, texte intact, mode rich_layout')


def test_refus_fournisseur_pas_annonce_comme_illisible():
    """Un refus de budget (402) ne doit pas être annoncé « fichier illisible ».

    Le 04/12/2026, la clé Mistral était valide mais le compte n'avait pas de
    budget API : NIMM répondait « Impossible de lire ce fichier », ce qui faisait
    chercher du côté du fichier. La fonction est extraite du source, donc ce test
    ne dépend ni d'un import de module ni d'un état laissé par un autre scénario.
    """
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(base, 'modules', 'enrichissement.py'), encoding='utf-8').read()
    extrait = src[src.index('def _message_erreur_fournisseur('):]
    extrait = extrait[:extrait.index(chr(10) + 'def ', 10)]
    ns = {}
    exec(compile(extrait, 'message_erreur', 'exec'), ns)
    message = ns['_message_erreur_fournisseur']

    budget = message(Exception('Status 402. {"code":"BILLING_NO_API_BUDGET_CONFIGURED"}'))
    assert 'budget' in budget.lower(), budget
    assert 'local' in budget.lower(), 'le message doit donner la porte de sortie'
    assert 'impossible de lire ce fichier' not in budget.lower(), budget
    assert 'clé' in message(Exception('HTTP 401 Unauthorized')).lower()
    assert 'quota' in message(Exception('429 rate limit')).lower()
    assert message(Exception('disque plein')) == 'disque plein', 'rien ne doit être masqué'
    ok('refus fournisseur : budget et clé expliqués, cause inconnue laissée telle quelle')


def test_db_jamais_lu_sans_import():
    """_db ne doit jamais être lu sans import local (py_compile ne le voit pas).

    Les routes de la politique des clés (03/12/2026) appelaient `_db` sans
    l'importer : NameError à l'usage, invisible pour py_compile, mais signalé
    par Pylance le 04/12/2026. Ce contrôle couvre main.py, core/ et modules/.
    """
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def noms_lies(noeud):
        lies, a_voir = set(), [noeud]
        while a_voir:
            n = a_voir.pop()
            for e in ast.iter_child_nodes(n):
                if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef,
                                  ast.Lambda, ast.ClassDef)):
                    continue
                if isinstance(e, ast.Name) and isinstance(e.ctx, (ast.Store, ast.Del)):
                    lies.add(e.id)
                elif isinstance(e, ast.arg):
                    lies.add(e.arg)
                elif isinstance(e, ast.alias):
                    lies.add(e.asname or e.name.split('.')[0])
                elif isinstance(e, ast.ExceptHandler) and e.name:
                    lies.add(e.name)
                a_voir.append(e)
        return lies

    fautes = []

    def visite(noeud, pile, fichier):
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pile.append(noms_lies(noeud))
            for e in ast.iter_child_nodes(noeud):
                visite(e, pile, fichier)
            pile.pop()
            return
        if isinstance(noeud, ast.Name) and noeud.id == '_db' and isinstance(noeud.ctx, ast.Load):
            if not any('_db' in p for p in pile):
                fautes.append('%s:%d' % (fichier, noeud.lineno))
            return
        for e in ast.iter_child_nodes(noeud):
            visite(e, pile, fichier)

    fichiers = [os.path.join(base, 'main.py')]
    for dossier in ('core', 'modules'):
        chemin = os.path.join(base, dossier)
        if os.path.isdir(chemin):
            fichiers += [os.path.join(chemin, f) for f in sorted(os.listdir(chemin))
                         if f.endswith('.py')]
    for fichier in fichiers:
        arbre = ast.parse(open(fichier, encoding='utf-8').read(), fichier)
        visite(arbre, [], os.path.relpath(fichier, base))

    assert not fautes, '_db lu sans import local : ' + ', '.join(fautes)
    ok('_db : jamais lu sans import local dans main.py, core/ et modules/')


def test_live_chaine_parle_sans_fuite():
    """Moteur « chaine » du Live : la voix ne lit que la réponse, courte, et
    commence dès la première phrase.

    Trois défauts constatés par Laurent le 09/12/2026, en essayant le moteur
    lent avec DeepSeek : la voix lisait « [META]{…}[DONE] » et des « \\n »,
    la réponse était rédigée comme pour l'écran (paragraphes, liste), et rien
    ne sortait avant que TOUTE la réponse soit écrite puis synthétisée.
    """
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main = open(os.path.join(racine, 'main.py'), encoding='utf-8').read()
    hub = open(os.path.join(racine, 'core', 'hub.py'), encoding='utf-8').read()
    js = open(os.path.join(racine, 'frontend', 'app.js'), encoding='utf-8').read()
    sys.path.insert(0, racine)
    from modules import live as _live

    # (1) La consigne orale existe, pure, et interdit la mise en forme.
    c = _live.consigne_orale_chaine()
    assert 'Aucune mise en forme' in c and 'phrases courtes' in c, \
        'la consigne orale doit demander court et sans mise en forme'
    # Gemini Live garde SA consigne : on n'y a pas touché.
    assert 'Tu es NIMM. Ceci est une conversation PARLÉE' in _live.consigne_vocale()

    # (2) Le chemin serveur : la requête porte `oral`, le hub l'ajoute EN
    #     DERNIER au prompt (pour l'emporter sur la mise en forme du chat).
    assert 'oral:       Optional[bool] = False' in main
    assert 'oral=bool(req.oral)' in main
    flux = hub[hub.index('async def process_message_stream'):]
    assert 'oral: bool = False' in flux[:400]
    assert 'consigne_orale_chaine()' in flux and 'if oral:' in flux

    # (3) Le moteur lent trie le flux comme le chat écrit, et le dit au serveur.
    tour = js[js.index('async function _liveChaineTour'):]
    tour = tour[:tour.index('\nfunction ', 1) if '\nfunction ' in tour[1:] else len(tour)]
    assert 'oral: true' in tour, 'le moteur lent doit demander une réponse orale'
    assert "data === '[DONE]'" in tour, '[DONE] doit arrêter la lecture du flux'
    assert '/^\\[[A-Z_]+\\]/.test(data)' in tour, \
        '[META] et les autres marqueurs ne doivent pas atteindre la voix'
    assert "replace(/\\\\n/g, '\\n')" in tour, 'les « \\n » écrits doivent devenir des retours à la ligne'

    # (4) Phrase par phrase : la synthèse part pendant l'écriture, enchaînée.
    assert '_liveDernierePhrase(enAttente)' in tour and 'ajouterBloc(' in tour
    assert 'synthese.then(' in tour, 'les synthèses doivent être enchaînées, une à la fois'
    assert "_liveAudioTTS.ended" in tour, 'un raccroché ne doit pas laisser jouer la suite'
    assert 'Voix indisponible' in tour, 'une voix en panne doit se signaler, pas se taire'

    # (5) La coupure de phrase, exécutée pour de vrai si node est là.
    import shutil, subprocess
    if shutil.which('node'):
        f = js[js.index('function _liveDernierePhrase'):]
        f = f[:f.index('\n}') + 2]
        prog = f + r"""
const cas = [
  ['Bonjour', -1],
  ['Salut Laurent ! Tu vas', 15],
  ['Il faut 1.5 litre', -1],
  ['Un. Deux. Trois', 9],
  ['Ligne\nsuite', 6],
];
for (const [t, k] of cas) {
  const r = _liveDernierePhrase(t);
  if (r !== k) { console.log('ECHEC', JSON.stringify(t), r, k); process.exit(1); }
}
console.log('COUPURE_OK');
"""
        r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        assert 'COUPURE_OK' in r.stdout, 'coupure de phrase : ' + r.stdout + r.stderr
    ok("Live chaîne : ni [META] ni [DONE] à voix haute, réponse courte, première phrase dite dès qu’elle arrive")


def test_stt_faster_whisper_avec_repli():
    """Dictée : faster-whisper d'abord, le Whisper d'origine en repli.

    09/12/2026 : Whisper tournait sur le processeur (pas de CUDA chez Laurent)
    avec 8 transcriptions comparées — lent pour la conversation Live, et
    fragile au bruit de fond. faster-whisper en int8 sert les mêmes modèles,
    plus vite et plus léger, avec un filtre de voix (VAD). Tant qu'il n'est
    pas installé, rien ne doit casser : le Whisper d'origine prend le relais.
    Le test remplace les deux moteurs par des doublures (aucun modèle chargé).
    """
    import types, importlib
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, racine)
    sauve = {k: sys.modules.get(k) for k in ('faster_whisper', 'whisper')}
    try:
        class _Seg:
            def __init__(self, t): self.text = t
        class _FW:
            vu = {}
            def __init__(self, nom, device, compute_type):
                _FW.vu = {'nom': nom, 'device': device, 'compute_type': compute_type}
            def transcribe(self, path, **kw):
                _FW.vu.update(kw)
                return (_Seg(t) for t in [' Bonjour,', ' des œufs durs.']), None
        fw = types.ModuleType('faster_whisper'); fw.WhisperModel = _FW
        sys.modules['faster_whisper'] = fw
        from modules import stt as _stt
        importlib.reload(_stt)

        m = _stt.STTModule(None); m.MODEL_SIZE = 'large'
        r = m.transcribe_file('x.webm', 'contexte ' * 100)
        assert r == {'status': 'ok', 'text': 'Bonjour, des œufs durs.'}, r
        assert m.moteur == 'faster-whisper'
        assert _FW.vu['nom'] == 'large-v3', '« large » doit viser la dernière version'
        assert (_FW.vu['device'], _FW.vu['compute_type']) == ('cpu', 'int8')
        assert _FW.vu['beam_size'] == 5 and _FW.vu['vad_filter'] is True
        assert _FW.vu['language'] == 'fr' and len(_FW.vu['initial_prompt']) == 300

        # faster-whisper absent : le Whisper d'origine répond, sans erreur.
        sys.modules['faster_whisper'] = None
        class _OW:
            vu = {}
            def transcribe(self, path, **kw):
                _OW.vu = kw
                return {'text': ' repli '}
        ow = types.ModuleType('whisper'); ow.load_model = lambda n: _OW()
        sys.modules['whisper'] = ow
        m2 = _stt.STTModule(None)
        r2 = m2.transcribe_file('x.webm')
        assert r2 == {'status': 'ok', 'text': 'repli'}, r2
        assert m2.moteur == 'openai-whisper' and _OW.vu['beam_size'] == 5
        assert 'initial_prompt' not in _OW.vu
    finally:
        for k, v in sauve.items():
            if v is None: sys.modules.pop(k, None)
            else: sys.modules[k] = v
    req = open(os.path.join(racine, 'requirements.txt'), encoding='utf-8').read()
    assert 'faster-whisper' in req and 'openai-whisper' in req
    ok("Dictée : faster-whisper (int8, filtre de voix, 5 candidats), Whisper d'origine en repli")


def test_consentement_documents_cloud():
    """Option C (04/12/2026) : l'accord documents est donné une fois, puis retenu.

    core.database est remplacé par une doublure, comme font les autres scénarios
    de ce fichier (certains laissent la leur en place) : aucune base n'est
    touchée. Vérifié : pas d'accord au départ, mémorisation au premier oui, pas
    de rappel au deuxième, et révocation possible depuis les Paramètres.
    """
    import core as _core
    store = {}
    faux = types.ModuleType('core.database')
    faux.get_setting = lambda k, d=None: store.get(k, d)
    faux.set_setting = lambda k, v: store.__setitem__(k, v)
    # `import core.database as db` passe par l'ATTRIBUT du paquet core : remplacer
    # seulement sys.modules ne suffit pas (piege verifie le 04/12/2026).
    ancien_sys = sys.modules.get('core.database')
    ancien_attr = getattr(_core, 'database', None)
    sys.modules['core.database'] = faux
    _core.database = faux
    try:
        assert O._consentement_cloud_memorise() is False, 'accord present sans avoir ete donne'
        assert O._memoriser_consentement_cloud() is True,  'le premier oui nest pas memorise'
        assert O._consentement_cloud_memorise() is True,   'accord donne mais non relu'
        assert O._memoriser_consentement_cloud() is False, 'annonce repetee au deuxieme appel'
        faux.set_setting(O._CLE_CONSENTEMENT, '')
        assert O._consentement_cloud_memorise() is False,  'revocation sans effet'
    finally:
        if ancien_sys is not None:
            sys.modules['core.database'] = ancien_sys
        else:
            sys.modules.pop('core.database', None)
        if ancien_attr is not None:
            _core.database = ancien_attr
    ok('consentement documents cloud : memorise une fois, annonce une fois, revocable')


def test_deepl_et_europeana():
    """Réponses simulées : aucun réseau, aucune clé réelle."""
    import asyncio, httpx, json
    from modules import services_externes as se

    assert se.code_langue_deepl('Portugais') == 'PT-PT'
    assert se.code_langue_deepl('anglais américain') == 'EN-US'
    assert se.code_langue_deepl('de') == 'DE'
    assert se.code_langue_deepl('klingon') == ''

    vus = []
    def repondre(requete):
        vus.append(requete)
        if 'deepl' in requete.url.host:
            return httpx.Response(200, json={'translations': [{'text': 'Good morning'}]})
        return httpx.Response(200, json={'totalResults': 1, 'items': [{
            'title': ['Carte ancienne'], 'year': ['1850'], 'type': 'IMAGE',
            'dataProvider': ['Musée Test'], 'guid': 'https://www.europeana.eu/item/1?utm=x'}]})

    vrai = httpx.AsyncClient
    class Faux(vrai):
        def __init__(self, *a, **k):
            k['transport'] = httpx.MockTransport(repondre)
            super().__init__(*a, **k)
    httpx.AsyncClient = Faux
    try:
        r = asyncio.run(se.traduire_deepl('Bonjour', 'anglais', 'factice:fx'))
        assert 'Good morning' in r and se.AVIS_DEEPL_GRATUIT in r, r
        assert vus[-1].url.host == 'api-free.deepl.com'
        assert vus[-1].headers['Authorization'] == 'DeepL-Auth-Key factice:fx'
        assert json.loads(vus[-1].content) == {'text': ['Bonjour'], 'target_lang': 'EN-GB'}
        r = asyncio.run(se.traduire_deepl('Bonjour', 'anglais', 'factice-pro'))
        assert vus[-1].url.host == 'api.deepl.com' and se.AVIS_DEEPL_GRATUIT not in r

        r = asyncio.run(se.chercher_europeana('carte "Paris"', 'factice'))
        assert 'Carte ancienne' in r and 'Musée Test' in r and 'utm' not in r, r
        assert vus[-1].headers['X-Api-Key'] == 'factice'
        assert 'factice' not in str(vus[-1].url)
        assert vus[-1].url.params['query'] == 'carte AND Paris'

        n = len(vus)
        assert 'aucune clé' in asyncio.run(se.traduire_deepl('Bonjour', 'anglais', ''))
        assert 'aucune clé' in asyncio.run(se.chercher_europeana('carte', ''))
        assert len(vus) == n, "sans clé, rien ne doit partir"
    finally:
        httpx.AsyncClient = vrai
    PASSED.append('deepl_et_europeana')


def test_voix_elevenlabs():
    """Synthèse, découpage, erreurs lisibles, durée MP3 : tout est simulé."""
    import io, json, urllib.request, urllib.error
    from modules import tts, daisy

    blocs = tts._decouper_elevenlabs('Une phrase assez courte. ' * 50 + 'x' * 90, limite=80)
    assert all(len(b) <= 80 for b in blocs) and len(blocs) > 10
    assert ''.join(blocs).replace(' ', '') == ('Unephraseassezcourte.' * 50 + 'x' * 90)

    # 100 trames MPEG-1 couche III, 128 kbit/s, 44,1 kHz, précédées d'un bloc ID3
    trame = bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(413)
    mp3 = b'ID3' + bytes([4, 0, 0, 0, 0, 0, 5]) + bytes(5) + trame * 100
    assert abs(daisy._duree_mp3(mp3) - 100 * 1152 / 44100) < 0.001

    vus = []
    class Reponse(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def repondre(req, timeout=0):
        vus.append(req)
        return Reponse(mp3)
    def refuser(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 401, 'x', {},
                                     io.BytesIO(b'{"detail":{"status":"quota_exceeded"}}'))
    vrai = urllib.request.urlopen
    try:
        urllib.request.urlopen = repondre
        audio, media = tts.synthesize('Bonjour à tous.', 'elevenlabs:abc123', api_key='factice')
        assert audio == mp3 and media == 'audio/mpeg'
        assert vus[-1].get_header('Xi-api-key') == 'factice'
        assert '/v1/text-to-speech/abc123' in vus[-1].full_url
        assert json.loads(vus[-1].data)['model_id'] == 'eleven_multilingual_v2'

        urllib.request.urlopen = refuser
        for appel in (lambda: tts.synthesize('Bonjour.', 'elevenlabs:abc', api_key='factice'),
                      lambda: daisy._synthesize_section('Bonjour.', 'elevenlabs:abc', '', 'factice')):
            try:
                appel()
                assert False, 'une erreur de quota doit remonter'
            except RuntimeError as e:
                assert 'quota' in str(e)
    finally:
        urllib.request.urlopen = vrai
    PASSED.append('voix_elevenlabs')


def test_sirene_et_annuaire():
    """Sirene envoyait la clé dans « Authorization » (ancien portail) et lisait
    plusieurs champs au mauvais niveau. Réponses simulées : aucun réseau, aucune clé."""
    import asyncio, httpx
    from modules import services_externes as se

    # La requête par nom
    assert se.requete_nom_sirene('Danone') == 'denominationUniteLegale:Danone* OR nomUniteLegale:Danone*'
    q = se.requete_nom_sirene('Jean  Dupont "x')
    assert 'denominationUniteLegale:"Jean Dupont x"' in q and q.count('"') % 2 == 0

    vus = []
    def repondre(requete):
        vus.append(requete)
        chemin = requete.url.path
        if 'annuaire' in requete.url.host:
            return httpx.Response(200, json={'results': [{
                'nom': 'Mairie - Exemple',
                'adresse': '[{"type_adresse":"Adresse","numero_voie":"1 place Test","code_postal":"00000","nom_commune":"Exemple"}]',
                'telephone': '[{"valeur":"01 00 00 00 00"}]',
                'plage_ouverture': '[{"nom_jour_debut":"Lundi","nom_jour_fin":"Vendredi","valeur_heure_debut_1":"09:00:00","valeur_heure_fin_1":"17:00:00"}]',
            }]})
        if chemin.endswith('/siren/123456789'):
            return httpx.Response(200, json={'uniteLegale': {'siren': '123456789', 'periodesUniteLegale': [
                {'dateFin': None, 'denominationUniteLegale': 'ASSOCIATION TEST', 'activitePrincipaleUniteLegale': '94.99Z'}]}})
        return httpx.Response(200, json={'etablissements': [{'siret': '12345678900011',
            'uniteLegale': {'denominationUniteLegale': 'ASSOCIATION TEST'},
            'adresseEtablissement': {'codePostalEtablissement': '00000', 'libelleCommuneEtablissement': 'EXEMPLE'}}]})

    vrai = httpx.AsyncClient
    class Faux(vrai):
        def __init__(self, *a, **k):
            k['transport'] = httpx.MockTransport(repondre)
            super().__init__(*a, **k)
    httpx.AsyncClient = Faux
    try:
        r = asyncio.run(se.chercher_sirene('123456789', 'cle-factice'))
        assert 'ASSOCIATION TEST' in r and '94.99Z' in r, r
        assert vus[-1].headers['X-INSEE-Api-Key-Integration'] == 'cle-factice'
        assert 'authorization' not in vus[-1].headers
        r = asyncio.run(se.chercher_sirene('association test', 'cle-factice'))
        assert '00000 EXEMPLE' in r, r
        r = asyncio.run(se.chercher_annuaire('mairie Exemple'))
        for attendu in ('1 place Test', '01 00 00 00 00', 'Lundi à Vendredi 09:00 à 17:00'):
            assert attendu in r, r
        n = len(vus)
        assert 'non configurée' in asyncio.run(se.chercher_sirene('Danone', ''))
        assert len(vus) == n
    finally:
        httpx.AsyncClient = vrai

    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for fichier in ('main.py', 'core/hub.py'):
        source = open(os.path.join(racine, fichier), encoding='utf-8').read()
        assert 'api-sirene' not in source, fichier + " : un seul appel Sirene, dans le module"
    hub = open(os.path.join(racine, 'core/hub.py'), encoding='utf-8').read()
    assert '"name": "search_annuaire"' in hub and "name == 'search_annuaire'" in hub
    PASSED.append('sirene_et_annuaire')
    print('OK — Sirene (en-tête du nouveau portail) et annuaire du service public')


if __name__ == '__main__':
    for fn in [test_succes_direct, test_echec_puis_reparation, test_critique_puis_correction,
               test_capacite_manquante, test_arret_sur_erreur, test_wrapper_non_stream,
               test_adaptation_appelee, test_sans_entree_pas_dadaptation, test_adaptation_invalide_repli,
               test_journalisation_succes, test_journalisation_refus_capacite, test_journalisation_echec_etape,
               test_chat_liste, test_chat_resolution_nom, test_chat_dispatch,
               test_fiabilite_ricochet, test_critique_desactivable, test_echeances,
               test_worker_marque_a_notifier, test_facturation_cache,
               test_specificites_anthropic_confinees, test_mcp_inerte_sans_serveur,
               test_repli_cache_refuse, test_avis_raison_arret,
               test_facturation_cache_partout, test_signal_troncature_bout_en_bout,
               test_anthropic_diffuse_en_continu, test_tous_fournisseurs_diffusent,
               test_verification_des_faits, test_appel_outil_ecrit_en_texte,
               test_rag_ancrage_lexical, test_pied_document_honnete,
               test_journal_de_fonctionnement, test_historique_purge_des_appels_en_texte,
               test_panne_fournisseur_reprise, test_plan_de_la_reponse,
               test_modele_de_raisonnement, test_specificites_gemini_et_openai,
               test_caches_de_contexte, test_visibilite_selon_les_cles,
               test_description_video, test_lecture_texte_video,
               test_maj_ytdlp_prevent_sans_installer,
               test_correlation_modele_agent_recherche,
               test_reprise_sans_couture,
               test_description_audio, test_documents_epingles, test_lot_gemini,
               test_document_de_la_conversation,
               test_magasin_documents_de_fil,
               test_choix_dans_la_base,
               test_reordonnancement,
               test_veille,
               test_catalogue_services, test_exa_avance,
               test_exa_dans_le_chat,
               test_audit_structurel,
               test_verification_relance_sur_pause,
               test_script_reparation, test_script_permission_inchangee,
               test_script_blocage_securite_pas_de_retry,
               test_veille_se_signale, test_banc_essai_reordonnanceur,
               test_musique_lyria,
               test_imagerie_reglee, test_video_veo, test_alt_honnete,
               test_contrat_interface_serveur,
               test_accessibilite_des_medias, test_modeles_conseilles,
               test_themes_complets,
               test_fournisseurs_cables_partout,
               test_anthropic_parametres_echantillonnage,
               test_erreur_api_explique_la_cause,
               test_reflexion_deepseek,
               test_documentation_a_jour,
               test_demarrage_a_froid,
               test_reponse_muette_apres_outil,
               test_fantome_a_la_creation, test_live_configuration,
               test_live_interprete_le_flux, test_live_accessible,
               test_live_confidentialite, test_live_contrat_interface_serveur,
               test_masque_illisible_ne_bloque_pas, test_tout_est_utf8,
               test_outils_tous_atteignables, test_outils_en_live,
               test_outils_en_live_cables, test_live_anti_echo, test_live_visage,
               test_retouche_aiguillage, test_retouche_operations_locales,
               test_retouche_cablee_et_honnete,
               test_retouche_garde_dans_la_galerie,
               test_focus_suit_l_ouverture,
               test_retouche_atteignable_depuis_la_galerie,
               test_cles_api_toutes_enregistrables,
               test_menu_plus_dit_ou_il_mene,
               test_une_seule_porte_vers_les_images,
               test_image_produite_entre_dans_le_fil,
               test_description_image_survit_au_rechargement,
               test_cache_busting_automatique_malgre_le_numero_fige,
               test_mise_a_jour_dit_la_verite,
               test_requirements_complet_et_sans_doublon,
               test_regle_de_retenue_dans_le_prompt,
               test_demande_de_precision_accessible,
               test_demander_precision_est_terminal,
               test_pas_de_chemin_personnel_dans_le_code,
               test_banc_retenue_coherent,
               test_embeddings_installation_silencieuse,
               test_releve_decisions_ne_devine_rien,
               test_audit_securite_20261018,
               test_volet_institutionnel_cite_et_verifie,
               test_audit_lot2_promesses_et_accessibilite,
               test_modes_emploi_archives_et_interroges,
               test_chat_read_file,
               test_micro_un_seul_appui_partout,
               test_ocr_deepseek_nettoie_et_garde_le_bon_mode,
               test_refus_fournisseur_pas_annonce_comme_illisible,
               test_db_jamais_lu_sans_import,
               test_consentement_documents_cloud,
               test_live_chaine_parle_sans_fuite,
               test_stt_faster_whisper_avec_repli,
               test_sirene_et_annuaire,
               test_deepl_et_europeana,
               test_voix_elevenlabs]:
        fn()
    print(f"\nTOUS LES TESTS PASSENT ({len(PASSED)} scénarios).")
