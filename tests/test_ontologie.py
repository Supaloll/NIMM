# -*- coding: utf-8 -*-
"""
Test hors-ligne de l'ontologie mémoire — trois axes séparés (02/12/2026).

Ce que ce test protège :
  1. Le domaine est DÉCLARÉ (ontologie), plus deviné par mots-clés.
  2. Le régime est une propriété du prédicat, et il est figé pour les faits
     structurels : un « enfant » mal étiqueté « episodique » ne doit pas
     pouvoir s'oublier en 7 jours.
  3. Les régimes inventés par les modèles (« futur », « present », « passe »,
     « engagement » — 24 souvenirs sur 183 en portaient) sont ramenés vers les
     trois valeurs admises.
  4. Les gabarits de prompt demandent la liste au lieu de la recopier : une
     seule source de vérité, aucune divergence possible.

Panne visée : les prédicats inconnus étaient rejetés en silence (24 % des
triplets proposés sur un cycle mesuré le 02/12/2026).
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import modules.memory as mem
from core import hub

PREDICATS_HISTORIQUES = [
    'prenom', 'date_naissance', 'enfant', 'conjoint', 'metier', 'employeur',
    'diplome', 'ecole', 'probleme_sante', 'traitement', 'aime', 'n_aime_pas',
    'sport', 'loisir', 'domicile', 'vehicule', 'ami', 'collegue', 'valeur',
    'objectif', 'anecdote', 'budget', 'ordinateur', 'sommeil', 'qualite',
]


def test_domaines_coherents():
    problemes = []
    for pred, (domaine, regime) in mem.ONTOLOGIE.items():
        if domaine not in mem.DOMAINES:
            problemes.append(f'{pred} : domaine inconnu « {domaine} »')
        if regime not in mem.REGIMES:
            problemes.append(f'{pred} : régime invalide « {regime} »')
    assert not problemes, problemes
    total_listes = sum(len(v) for d in mem.DOMAINES.values() for v in d.values())
    assert total_listes == len(mem.ONTOLOGIE), "un prédicat est rangé deux fois"
    print(f"OK  {len(mem.ONTOLOGIE)} prédicats, {len(mem.DOMAINES)} domaines, "
          f"aucun doublon")


def test_aucun_predicat_perdu():
    manquants = [p for p in PREDICATS_HISTORIQUES
                 if p not in mem.PREDICATS_CANONIQUES]
    assert not manquants, f"prédicats historiques disparus : {manquants}"
    assert mem.PREDICATS_CANONIQUES == set(mem.ONTOLOGIE)
    print("OK  les prédicats historiques sont tous là, liste dérivée de l'ontologie")


def test_liens_de_personne_reconnus():
    """Les liens utilisés par le graphe de connaissances doivent être acceptés."""
    orphelins = sorted(p for p in mem.PREDICATS_LIEN_PERSONNE
                       if p not in mem.PREDICATS_CANONIQUES)
    assert not orphelins, f"liens rejetés à l'entrée : {orphelins}"
    print(f"OK  {len(mem.PREDICATS_LIEN_PERSONNE)} liens de personne acceptés "
          f"(dont 'connaissance', rejeté jusqu'ici)")


def test_domaine_declare_pas_devine():
    attendus = {
        'date_naissance': 'identite', 'enfant': 'famille', 'metier': 'profession',
        'diplome': 'etudes', 'ecole': 'etudes', 'budget': 'finances',
        'salaire': 'finances', 'deuil': 'evenements', 'probleme_sante': 'sante',
        'sport': 'loisirs', 'anneau_inexistant': None,
    }
    for pred, domaine in attendus.items():
        obtenu = mem.domaine_de(pred)
        assert obtenu == domaine, f"{pred} → {obtenu} (attendu {domaine})"
    # La devinette par mots-clés envoyait tout ça dans « quotidien »
    assert mem._infer_categorie('date_naissance') == 'identite'
    assert mem._infer_categorie('budget') == 'finances'
    assert mem._infer_categorie('diplome') == 'etudes'
    print("OK  domaine déclaré (date_naissance→identite, budget→finances, "
          "diplome→etudes)")
def test_regimes_inventes_ramenes():
    cas = {
        'futur': 'persistant', 'present': 'persistant', 'pr\u00e9sent': 'persistant',
        'engagement': 'persistant', 'passe': 'episodique', 'pass\u00e9': 'episodique',
        'permanent': 'permanent', 'persistant': 'persistant',
        'episodique': 'episodique', '\u00e9pisodique': 'episodique',
        'n_importe_quoi': 'persistant',
    }
    for brut, attendu in cas.items():
        obtenu = mem.normalize_regime(brut, 'loisir')
        assert obtenu == attendu, f"{brut} → {obtenu} (attendu {attendu})"
    print(f"OK  {len(cas)} régimes ramenés vers les 3 valeurs admises")


def test_regime_fige_pour_les_faits_structurels():
    """Un modèle ne peut pas affaiblir le régime d'un fait structurel."""
    for pred in ('enfant', 'conjoint', 'date_naissance', 'metier', 'diplome'):
        assert mem.regime_est_fige(pred), f"{pred} devrait être figé"
        obtenu = mem.normalize_regime('episodique', pred)
        assert obtenu == 'permanent', f"{pred} : {obtenu} au lieu de permanent"
    # Un fait souple reste modifiable
    assert not mem.regime_est_fige('probleme_sante')
    assert mem.normalize_regime('episodique', 'probleme_sante') == 'episodique'
    print("OK  régimes figés (enfant/conjoint/metier) et souples respectés")


def test_gabarits_demandent_la_liste():
    dossier = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           'data', 'prompts')
    gabarits = [f for f in os.listdir(dossier)
                if f.startswith('memoire_') and f.endswith('.txt')]
    assert gabarits
    bloc = hub._bloc_predicats_ontologie()
    manquants = [p for p in mem.PREDICATS_CANONIQUES if p not in bloc]
    assert not manquants, f"prédicats absents du bloc injecté : {manquants[:5]}"
    # Le petit modèle local garde son gabarit allégé : il est exclu volontairement
    exclus = {'memoire_ollama_llama3_1_8b.txt'}
    for nom in sorted(gabarits):
        if nom in exclus:
            continue
        with open(os.path.join(dossier, nom), 'r', encoding='utf-8') as f:
            contenu = f.read()
        assert '{{PREDICATS}}' in contenu, f"{nom} n'appelle pas {{{{PREDICATS}}}}"
        assert '| engagement' not in contenu, \
            f"{nom} propose encore le régime 'engagement'"
    print(f"OK  {len(gabarits) - len(exclus)} gabarits appellent {{{{PREDICATS}}}} "
          f"({len(bloc)} caractères générés)")


def test_plancher_de_durabilite():
    """Le LLM peut rendre plus durable, jamais moins, pour les possessions."""
    assert mem.normalize_regime('episodique', 'equipement') == 'persistant'
    assert mem.normalize_regime('episodique', 'budget') == 'persistant'
    # Un fait naturellement passager garde le droit d'être un épisode
    assert mem.normalize_regime('episodique', 'probleme_sante') == 'episodique'
    # Et on peut toujours rendre plus durable
    assert mem.normalize_regime('permanent', 'equipement') == 'permanent'
    print("OK  plancher de durabilité (un achat n'est pas un épisode)")


def test_decroissance_par_regime():
    """C'est le RÉGIME qui gouverne l'oubli, plus le domaine de rangement."""
    from datetime import datetime, timedelta
    il_y_a = (datetime.now() - timedelta(days=100)).isoformat()

    def fiche(predicat, regime, categorie):
        return {'sujet': 'Test', 'predicat': predicat, 'objet': 'x',
                'categorie': categorie, 'type_temporal': regime,
                'timestamp': il_y_a, 'poids': 1.0}

    # Un fait permanent ne bouge pas
    assert mem.effective_poids(fiche('enfant', 'permanent', 'famille')) == 1.0
    # Même domaine « sante », deux régimes, deux destins : la grippe et le diabète
    epi = mem.effective_poids(fiche('probleme_sante', 'episodique', 'sante'))
    per = mem.effective_poids(fiche('probleme_sante', 'persistant', 'sante'))
    assert epi < per < 1.0, (epi, per)
    # Un prédicat structurel mal étiqueté est corrigé à la lecture, sans migration
    assert mem.effective_poids(fiche('date_naissance', 'episodique', 'quotidien')) == 1.0
    # Un régime inventé est ramené avant le calcul
    assert (mem.effective_poids(fiche('reve', 'futur', 'quotidien'))
            == mem.effective_poids(fiche('reve', 'persistant', 'quotidien')))
    # Le barème est bien celui retenu avec Laurent (doux)
    assert mem.DECAY_PAR_REGIME == {'permanent': 0.0, 'persistant': 0.003,
                                    'episodique': 0.010}
    print("OK  décroissance par régime (grippe ≠ diabète), corrections à la lecture")


def main():
    print("\n=== TEST ONTOLOGIE MEMOIRE (hors-ligne) ===\n")
    test_domaines_coherents()
    test_aucun_predicat_perdu()
    test_liens_de_personne_reconnus()
    test_domaine_declare_pas_devine()
    test_regimes_inventes_ramenes()
    test_regime_fige_pour_les_faits_structurels()
    test_plancher_de_durabilite()
    test_decroissance_par_regime()
    test_gabarits_demandent_la_liste()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()

