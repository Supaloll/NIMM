# -*- coding: utf-8 -*-
"""
Test hors-ligne du worker mémoire : un échec d'extraction ne doit JAMAIS
consommer les messages.

Panne d'août 2026 : le gabarit DeepSeek demandait l'ancien format %%MEM%%, que le
parseur ne sait plus lire. L'extraction renvoyait 0, et le worker marquait quand
même les messages « traités » — les faits n'étaient plus jamais réexaminés.
Trois mois de souvenirs perdus, sans une ligne d'alerte.

Ce test verrouille la règle : count < 0 (échec technique) → on ne marque rien.
"""
import os
import sys
import asyncio
from unittest.mock import patch

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import hub
import core.database as db
import modules.memory as memory_module

def _attente(ids):
    return [{'id': i, 'role': 'user', 'content': 'Fait %d' % i, 'precedent': None}
            for i in ids]


def _comme_le_vrai(resultat, options):
    """La vraie extraction marque elle-même les messages quand elle réussit."""
    if resultat >= 0 and options.get('ids_a_marquer'):
        db.mark_messages_processed(options['ids_a_marquer'])
    return resultat


def _patches(extraction, marques):
    """Patches communs : base, settings, bruit de fond du worker."""
    async def _fake_extract(messages, settings, **options):
        return _comme_le_vrai(extraction, options)

    def _fake_mark(ids):
        marques.extend(ids)

    return [
        patch.object(db, 'set_user_context', lambda uid: None),
        patch.object(db, 'get_threads_with_unprocessed', lambda: ['fil-test']),
        patch.object(db, 'get_memory_backlog', lambda tid: _attente([11, 12])),
        patch.object(db, 'mark_messages_processed', _fake_mark),
        patch.object(db, 'purge_episodic_memories', lambda *a, **k: 0),
        patch.object(db, 'purge_web_references', lambda: 0),
        patch.object(hub, 'load_settings', lambda tid=None: {'provider': 'deepseek',
                                                            'api_keys': {'deepseek': 'x'}}),
        patch.object(hub, '_is_ghost_thread', lambda tid: False),
        patch.object(hub, 'extract_memories_from_window', _fake_extract),
        patch.object(memory_module, 'backfill_embeddings', lambda uid: 0),
        patch.object(memory_module, 'run_inference_engine', lambda uid: 0),
    ]


def _run(extraction):
    hub._echecs_extraction.clear()
    marques = []
    ctx = _patches(extraction, marques)
    for c in ctx:
        c.start()
    try:
        erreurs = asyncio.run(hub._worker_process_user('test'))
    finally:
        for c in ctx:
            c.stop()
    return erreurs, marques


def test_echec_ne_consomme_pas_les_messages():
    erreurs, marques = _run(-1)
    assert marques == [], f"messages marqués traités malgré l'échec : {marques}"
    assert erreurs == 1, f"le fil en échec devrait être compté (obtenu {erreurs})"
    print("OK  échec technique (-1) -> messages conservés, erreur comptée")


def test_succes_sans_souvenir_consomme():
    erreurs, marques = _run(0)
    assert marques == [11, 12], f"messages non marqués alors que l'extraction a abouti : {marques}"
    assert erreurs == 0
    print("OK  extraction réussie sans fait (0) -> messages marqués traités")


def test_succes_avec_souvenirs_consomme():
    erreurs, marques = _run(3)
    assert marques == [11, 12]
    assert erreurs == 0
    print("OK  extraction réussie (3 souvenirs) -> messages marqués traités")


def test_memorize_thread_echec_ne_consomme_pas():
    marques = []

    async def _fake_extract(messages, settings, **options):
        return -1

    with patch.object(db, 'get_memory_backlog', lambda tid: _attente([21, 22])), \
         patch.object(db, 'mark_messages_processed',
                      lambda ids: marques.extend(ids)), \
         patch.object(hub, 'extract_memories_from_window', _fake_extract):
        resultat = asyncio.run(hub.memorize_thread('fil-test', {}))
    assert marques == [], f"messages marqués traités malgré l'échec : {marques}"
    assert resultat == 0
    print("OK  memorize_thread en échec -> messages conservés")


def test_reessais_espaces():
    hub._echecs_extraction.clear()
    appels, marques = [], []

    async def _fake_extract(messages, settings, **options):
        appels.append(1)
        return -1

    ctx = _patches(-1, marques)
    ctx.append(patch.object(hub, 'extract_memories_from_window', _fake_extract))
    for c in ctx:
        c.start()
    try:
        asyncio.run(hub._worker_process_user('test'))
        asyncio.run(hub._worker_process_user('test'))
        assert len(appels) == 1, "le même lot ne doit pas être relancé aussitôt"
        with patch.object(db, 'get_memory_backlog', lambda tid: _attente([11, 12, 13])):
            asyncio.run(hub._worker_process_user('test'))
        assert len(appels) == 2, "un nouveau message doit relancer l'extraction"
    finally:
        for c in reversed(ctx):
            c.stop()
    assert marques == []
    print("OK  réessais espacés, relance au nouveau message")


def _faux_partiel(appels):
    async def _extract(messages, settings, accepter_partiel=False, **options):
        appels.append(accepter_partiel)
        return _comme_le_vrai(1 if accepter_partiel else hub.LOT_PARTIEL, options)
    return _extract


def _echeance_passee():
    """Avance les échéances pour ne pas attendre le délai réel."""
    for cle, (lot, n, _, partiels) in list(hub._echecs_extraction.items()):
        hub._echecs_extraction[cle] = (lot, n, 0, partiels)


def _derouler(extractions, lots=None):
    """Enchaîne les cycles du worker avec l'extraction donnée."""
    hub._echecs_extraction.clear()
    marques = []
    ctx = _patches(0, marques)
    ctx.append(patch.object(hub, 'extract_memories_from_window', extractions))
    if lots:
        ctx.append(patch.object(db, 'get_memory_backlog',
                                lambda tid: _attente(lots.pop(0))))
    for c in ctx:
        c.start()
    try:
        for _ in range(3):
            asyncio.run(hub._worker_process_user('test'))
            _echeance_passee()
    finally:
        for c in reversed(ctx):
            c.stop()
    return marques


def test_lot_partiel_borne():
    appels = []
    assert _derouler(_faux_partiel(appels)) == [11, 12]
    assert appels == [False, False, True], appels
    print("OK  lot partiel -> accepté au troisième essai partiel")


def test_nouveau_message_garde_le_compte():
    appels = []
    marques = _derouler(_faux_partiel(appels), lots=[[11], [11, 12], [11, 12, 13]])
    assert appels == [False, False, True] and marques == [11, 12, 13], (appels, marques)
    print("OK  un nouveau message ne remet pas le compte partiel à zéro")


def test_echecs_techniques_non_comptes():
    appels, suite = [], [-1, -1, hub.LOT_PARTIEL]

    async def _extract(messages, settings, accepter_partiel=False, **_):
        appels.append(accepter_partiel)
        return suite.pop(0)

    assert _derouler(_extract) == []
    assert appels == [False, False, False]
    assert [e[3] for e in hub._echecs_extraction.values()] == [1]
    print("OK  les pannes techniques ne consomment pas les essais partiels")


def main():
    print("\n=== TEST WORKER MEMOIRE — ECHEC D'EXTRACTION (hors-ligne) ===\n")
    test_echec_ne_consomme_pas_les_messages()
    test_succes_sans_souvenir_consomme()
    test_succes_avec_souvenirs_consomme()
    test_memorize_thread_echec_ne_consomme_pas()
    test_reessais_espaces()
    test_lot_partiel_borne()
    test_nouveau_message_garde_le_compte()
    test_echecs_techniques_non_comptes()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()
