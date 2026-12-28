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

MESSAGES = [
    {'role': 'user', 'content': "Ma fille Maïssane était à l'IFSI de Sélestat."},
    {'role': 'assistant', 'content': "D'accord."},
]


def _patches(extraction, marques):
    """Patches communs : base, settings, bruit de fond du worker."""
    async def _fake_extract(messages, settings):
        return extraction

    def _fake_mark(ids):
        marques.extend(ids)

    return [
        patch.object(db, 'set_user_context', lambda uid: None),
        patch.object(db, 'get_threads_with_unprocessed', lambda: ['fil-test']),
        patch.object(db, 'get_unprocessed_message_ids', lambda tid: [11, 12]),
        patch.object(db, 'mark_messages_processed', _fake_mark),
        patch.object(db, 'purge_episodic_memories', lambda *a, **k: 0),
        patch.object(db, 'purge_web_references', lambda: 0),
        patch.object(hub, 'get_messages', lambda tid, limit=80: MESSAGES),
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

    async def _fake_extract(messages, settings):
        return -1

    with patch.object(hub, 'get_messages', lambda tid, limit=200: MESSAGES), \
         patch.object(db, 'get_unprocessed_message_ids', lambda tid: [21, 22]), \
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

    async def _fake_extract(messages, settings):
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
        with patch.object(db, 'get_unprocessed_message_ids', lambda tid: [11, 12, 13]):
            asyncio.run(hub._worker_process_user('test'))
        assert len(appels) == 2, "un nouveau message doit relancer l'extraction"
    finally:
        for c in reversed(ctx):
            c.stop()
    assert marques == []
    print("OK  réessais espacés, relance au nouveau message")


def test_lot_partiel_borne():
    hub._echecs_extraction.clear()
    marques = []
    ctx = _patches(hub.LOT_PARTIEL, marques)
    for c in ctx:
        c.start()
    try:
        for essai in (1, 2, 3):
            asyncio.run(hub._worker_process_user('test'))
            assert marques == ([] if essai < 3 else [11, 12]), (essai, marques)
            # on avance l'échéance pour ne pas attendre le délai réel
            for cle, (lot, n, _) in list(hub._echecs_extraction.items()):
                hub._echecs_extraction[cle] = (lot, n, 0)
    finally:
        for c in reversed(ctx):
            c.stop()
    print("OK  lot partiel -> conservé deux fois, clos au troisième essai")


def main():
    print("\n=== TEST WORKER MEMOIRE — ECHEC D'EXTRACTION (hors-ligne) ===\n")
    test_echec_ne_consomme_pas_les_messages()
    test_succes_sans_souvenir_consomme()
    test_succes_avec_souvenirs_consomme()
    test_memorize_thread_echec_ne_consomme_pas()
    test_reessais_espaces()
    test_lot_partiel_borne()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()
