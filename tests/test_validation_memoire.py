# -*- coding: utf-8 -*-
"""
Test hors-ligne de la passe mémoire face aux réponses défaillantes du modèle.

Trois pannes visées :
  1. un champ en liste, en nombre ou à null interrompait tout le lot ;
  2. une réponse illisible (ancien format %%MEM%%, JSON tronqué, réponse vide)
     comptait comme « rien à retenir » et les faits étaient perdus sans alerte ;
  3. un gabarit périmé resté dans data/prompts/ provoquait la panne n° 2.
"""
import os
import sys
import asyncio
import tempfile
from unittest.mock import patch

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import hub
import core.database as db
import modules.memory as mem

SETTINGS = {'provider': 'deepseek', 'model': 'x', 'api_keys': {},
            'user_name': 'Paul', 'provider_routing': {}}
BON = ('{"registre":"neutre","sujet":"Paul","predicat":"metier",'
       '"objet":"comptable"}')


def _extraire(reponse, accepter_partiel=False):
    enregistres = []

    async def _faux_llm(**kwargs):
        return reponse

    with patch.object(hub, 'call_llm', _faux_llm), \
         patch.object(db, 'get_all_memory', lambda: []), \
         patch.object(mem, 'save_inline_memory',
                      lambda item, existing=None: enregistres.append(item)):
        resultat = asyncio.run(hub.extract_memories_from_window(
            [{'role': 'user', 'content': 'Je suis comptable.'}], SETTINGS,
            accepter_partiel=accepter_partiel))
    return resultat, enregistres


def test_reponses_illisibles():
    for reponse in ('', None,
                    '%%MEM:trait|Paul|metier|comptable||identite|1|permanent%%',
                    '[{"sujet":"Paul"', 'Erreur du fournisseur'):
        resultat, enregistres = _extraire(reponse)
        assert resultat == -1 and not enregistres, (reponse, resultat)
    print("OK  réponse illisible ou vide -> échec (-1)")


def test_tableau_vide():
    assert _extraire('[]') == (0, [])
    print("OK  [] -> rien à retenir (0)")


def test_entree_fautive_isolee():
    for faux in ('"objet":["a","b"]', '"objet":null', '"sujet":{"a":1}',
                 '"predicat":null', '"registre":["neutre","figure"]'):
        mauvais = BON[:-1] + ',' + faux + '}'   # la dernière clé l'emporte
        resultat, enregistres = _extraire(f'[{mauvais},{BON},"texte"]')
        assert resultat == hub.LOT_PARTIEL and not enregistres, (faux, resultat)
        resultat, enregistres = _extraire(f'[{mauvais},{BON},"texte"]', True)
        assert resultat == 1 and len(enregistres) == 1, (faux, resultat)
    print("OK  lot partiel : rien n'est écrit avant le dernier essai")


def test_registre():
    for registre in ('inconnu', 'calme'):
        assert _extraire(f'[{BON[:-1]},"registre":"{registre}"}}]') == (-1, [])
    # registre valide mais écarté par le curseur : succès sans souvenir
    assert _extraire(f'[{BON[:-1]},"registre":"hypothese"}}]') == (0, [])
    resultat, _ = _extraire(f'[{BON[:-1]},"registre":"Neutre"}}]')
    assert resultat == 1
    print("OK  registre inconnu -> échec ; les cinq valeurs admises")


def test_formes_rattrapables():
    resultat, enregistres = _extraire(
        '[{"sujet":["Paul"],"predicat":"age","objet":45,"profondeur":"x",'
        '"poids":"lourd"}]')
    assert resultat == 1
    item = enregistres[0]
    assert item['sujet'] == 'Paul' and item['objet'] == '45'
    assert item['poids'] == 0.5 and item['profondeur'] == 3
    print("OK  liste d'un élément et nombre convertis, champs parasites ignorés")


def test_lot_entierement_fautif():
    assert _extraire('[{"objet":null}]') == (-1, [])
    print("OK  aucune entrée exploitable -> échec (-1)")


def test_gabarit_perime_ignore():
    with tempfile.TemporaryDirectory() as dossier:
        for nom, texte in (('memoire_deepseek.txt', '%%MEM:x%% {{CONV_TEXT}}'),
                           ('memoire_default.txt', 'JSON {{CONV_TEXT}}')):
            with open(os.path.join(dossier, nom), 'w', encoding='utf-8') as f:
                f.write(texte)
        with patch.object(hub, '_PROMPTS_DIR', dossier), \
             patch.dict(hub._memoire_prompt_cache, clear=True):
            assert hub._load_memoire_prompt_template('deepseek').startswith('JSON')
    print("OK  gabarit %%MEM%% ignoré au profit du gabarit par défaut")


def test_enregistrement_reel():
    """Sans simuler l'enregistrement : la base exige tous les champs."""
    ecrits = []
    complet = ('{"registre":"neutre","type":"trait","sujet":"Paul",'
               '"predicat":"metier","objet":"comptable","memoire_type":"travail",'
               '"profondeur":2,"type_temporal":"permanent","contexte":""}')
    minimal = '{"sujet":"Marie","predicat":"metier","objet":"juriste"}'

    with tempfile.TemporaryDirectory() as dossier, \
         patch.object(db, 'DATA_DIR', dossier), \
         patch.object(mem, '_embed', lambda texte: None):
        db.set_user_context('essai_validation')
        db.init_db('essai_validation')

        async def _faux_llm(**kwargs):
            return f'[{complet},{minimal}]'

        with patch.object(hub, 'call_llm', _faux_llm):
            resultat = asyncio.run(hub.extract_memories_from_window(
                [{'role': 'user', 'content': 'x'}], SETTINGS))
        ecrits = sorted(m['sujet'] for m in db.get_all_memory())
    assert resultat == 2 and ecrits == ['Marie', 'Paul'], (resultat, ecrits)
    print("OK  enregistrement réel : contexte vide et champs absents acceptés")


def main():
    test_reponses_illisibles()
    test_tableau_vide()
    test_entree_fautive_isolee()
    test_registre()
    test_formes_rattrapables()
    test_lot_entierement_fautif()
    test_gabarit_perime_ignore()
    test_enregistrement_reel()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()
