# -*- coding: utf-8 -*-
"""
Test hors-ligne de la liste d'oubli mémoire (22/12/2026).

Besoin : un souvenir supprimé à la main ne doit plus revenir tout seul.
Constat de Laurent : « Sinok reste encore dans la mémoire alors que je l'ai
effacé plusieurs fois ». Le worker mémoire relit les 80 derniers messages
d'un fil à chaque nouveau message : un fait effacé pouvait donc être réappris
depuis une vieille conversation.

Ce que ce test protège :
  1. La clé d'oubli est normalisée (minuscules, espaces retirés).
  2. Supprimer un lien oublie aussi sa réciproque (pas de demi-couple).
  3. Le garde-fou est branché aux TROIS portes d'écriture : extraction
     (save_inline_memory), symétrie (_save_symmetric), inférence.
  4. La route DELETE /api/memory/{key} inscrit l'oubli AVANT de supprimer.
  5. L'interface ne retire la ligne que si le serveur a confirmé (res.ok).
  6. Les boutons 🗑️ sont visibles sans survol (téléphone / tablette).

Aucune écriture : les fonctions qui enregistrent sont doublées en mémoire.
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import modules.memory as mem


def _lire(chemin):
    with open(os.path.join(ROOT, chemin), 'r', encoding='utf-8') as f:
        return f.read()


def test_cle_oubli_normalisee():
    assert mem._cle_oubli('Sinok', 'parent', 'Laurent') == 'sinok|parent|laurent'
    assert mem._cle_oubli('  Sinok ', 'PARENT', 'Laurent ') == 'sinok|parent|laurent'
    assert mem._cle_oubli('', 'parent', 'Laurent') == '|parent|laurent'
    print('OK  clé d\'oubli normalisée (minuscules, espaces retirés)')


def test_reste_de_la_suppression():
    """un lien supprimé emporte sa réciproque — doublure mémoire, sans base."""
    vus = set()
    vrai_get, vrai_set = mem.get_oublis, mem._set_oublis
    mem.get_oublis = lambda: set(vus)
    mem._set_oublis = lambda s: (vus.clear(), vus.update(s))
    try:
        ajoutes = mem.oublier_triplet('Sinok', 'parent', 'Laurent')
        assert 'sinok|parent|laurent' in ajoutes, "le triplet supprimé n'est pas oublié"
        assert 'laurent|enfant|sinok' in ajoutes, \
            "la réciproque n'est pas oubliée : le demi-couple peut revenir"
        assert mem.est_oublie({'sujet': 'Sinok', 'predicat': 'parent',
                               'objet': 'Laurent'}) is True
        assert mem.est_oublie({'sujet': 'Sinok', 'predicat': 'parent',
                               'objet': 'Nadia'}) is False
        # Un second appel n'ajoute rien (pas de doublon dans la liste)
        assert mem.oublier_triplet('Sinok', 'parent', 'Laurent') == []
        # La levée d'oubli rend le fait de nouveau apprenable
        assert mem.lever_oubli('sinok|parent|laurent') is True
        assert mem.est_oublie({'sujet': 'Sinok', 'predicat': 'parent',
                               'objet': 'Laurent'}) is False
        assert mem.lever_oubli('inconnue|xyz|personne') is False
    finally:
        mem.get_oublis, mem._set_oublis = vrai_get, vrai_set
    print('OK  suppression d\'un lien -> oubli du triplet ET de sa réciproque')


def test_garde_fous_branches():
    src = _lire('modules/memory.py')
    # 1. Extraction (le worker mémoire passe par save_inline_memory)
    bloc = src[src.index('def save_inline_memory('):]
    bloc = bloc[:bloc.index('duplicate = _find_duplicate(record, existing)')]
    assert 'est_oublie(record)' in bloc, \
        "save_inline_memory ne consulte pas la liste d'oubli"
    # 2. Symétrie
    bloc = src[src.index('def _save_symmetric('):]
    bloc = bloc[:bloc.index('def recall(')]
    assert 'est_oublie(sym)' in bloc, "_save_symmetric ne consulte pas la liste d'oubli"
    # 3. Moteur d'inférence
    bloc = src[src.index('def run_inference_engine('):]
    assert 'est_oublie(rec)' in bloc, \
        "l'inférence peut recréer un fait oublié"
    print('OK  garde-fou branché : extraction, symétrie, inférence')


def test_route_delete_inscrit_loubli():
    main = _lire('main.py')
    bloc = main[main.index('@app.delete("/api/memory/{key}")'):]
    bloc = bloc[:bloc.index('@app.get("/api/memory/index-theme")')]
    assert 'oublier_triplet' in bloc, "la suppression n'inscrit pas l'oubli"
    assert bloc.index('oublier_triplet') < bloc.index('delete_memory(key)'), \
        "l'oubli doit être inscrit AVANT la suppression"
    # Le vidage complet (DELETE /api/memory/all) n'oublie RIEN : il est utilisé
    # par les tests et un vidage manuel ne doit pas bloquer tous les faits.
    bloc_all = main[main.index('@app.delete("/api/memory/all")'):]
    bloc_all = bloc_all[:bloc_all.index('@app.', 10)]
    assert 'oublier_triplet' not in bloc_all, \
        "le vidage complet ne doit pas alimenter la liste d'oubli"
    print('OK  route DELETE : oubli inscrit avant suppression ; /all inchangé')


def test_interface_honnete():
    js = _lire('frontend/app.js')
    corps = js[js.index('async function deleteMemory(key)'):]
    corps = corps[:corps.index('// ══', 10)]
    assert 'res.ok' in corps, \
        "l'interface retire la ligne sans vérifier que le serveur a supprimé"
    assert '_nimm_toast' in corps, "aucun message si la suppression échoue"
    css = _lire('frontend/styles.css')
    assert 'hover: none' in css and '(pointer: coarse)' in css, \
        "les boutons restent invisibles sans souris"
    print('OK  interface : la ligne ne part que si le serveur confirme ; tactile couvert')


def main():
    print('\n=== TEST LISTE D\'OUBLI MÉMOIRE (hors-ligne) ===\n')
    test_cle_oubli_normalisee()
    test_reste_de_la_suppression()
    test_garde_fous_branches()
    test_route_delete_inscrit_loubli()
    test_interface_honnete()
    print('\nTous les tests passent.\n')


if __name__ == '__main__':
    main()
