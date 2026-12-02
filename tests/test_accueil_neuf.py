# -*- coding: utf-8 -*-
"""
Test hors-ligne de la page d'accueil neuve (02/12/2026).

Demande de Laurent : « il faut une page "neuve" au lancement ; on choisit son
fil si on veut y retourner », et le masque doit être proposé près de la zone de
texte (« avec qui je souhaite interagir »).

Ce que ce test protège :
  1. Le démarrage ne reprend plus le dernier fil consulté.
  2. Le premier message crée le fil, avec le masque choisi dans le sélecteur.
  3. Le sélecteur de masque existe près de la saisie, et change le masque DU FIL.
  4. La route de changement de masque d'un fil existant existe.
  5. L'ancien « dernier fil » n'est plus lu nulle part.

Aucun appel réseau, aucune écriture.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _lire(chemin):
    with open(os.path.join(ROOT, chemin), 'r', encoding='utf-8') as f:
        return f.read()


def test_demarrage_ne_reprend_plus_le_dernier_fil():
    js = _lire('frontend/app.js')
    # init() appelle la page neuve
    debut = js[js.index('async function init()'):]
    debut = debut[:debut.index('function isMobile()')]
    assert '_afficherPageNeuve()' in debut, "init() n'affiche pas la page neuve"
    assert 'selectThread(' not in debut, "init() ouvre encore un fil au démarrage"
    assert 'Conversation générale' not in debut, "init() crée encore un fil d'office"
    # Plus aucune LECTURE du dernier fil
    assert not re.search(r"localStorage\.getItem\('last-thread-id'\)", js), \
        "le dernier fil est encore lu quelque part"
    print("OK  démarrage sur une page neuve, plus de reprise du dernier fil")


def test_page_neuve_vide_la_conversation():
    js = _lire('frontend/app.js')
    bloc = js[js.index('async function _afficherPageNeuve'):]
    bloc = bloc[:bloc.index('async function selectThread')]
    assert 'currentThreadId = null' in bloc
    assert 'currentTabId    = null' in bloc
    assert "getElementById('messages')" in bloc, "la zone des messages n'est pas vidée"
    assert 'accueil-vierge' in bloc, "aucun message d'accueil"
    print("OK  page neuve : ni fil ni onglet, zone vidée, accueil affiché")


def test_premier_message_cree_le_fil_avec_le_masque():
    js = _lire('frontend/app.js')
    bloc = js[js.index('async function sendMessage'):]
    bloc = bloc[:bloc.index('showLoader')]
    assert '_masqueChoisi()' in bloc, "sendMessage ignore le masque choisi"
    assert '_masqueChoisi()' in js[js.index('async function sendMessage'):][:4000]
    assert 'createThread(' in bloc and 'mask' in bloc
    print("OK  le premier message crée le fil avec le masque du sélecteur")


def test_selecteur_pres_de_la_saisie():
    html = _lire('frontend/index.html')
    css  = _lire('frontend/styles.css')
    js   = _lire('frontend/app.js')
    assert 'id="input-mask-select"' in html, "sélecteur absent de la zone de saisie"
    zone = html[html.index('id="input-area"'):]
    zone = zone[:zone.index('</main>')]
    assert 'input-mask-select' in zone, "le sélecteur n'est pas dans la zone de saisie"
    assert '#input-mask-select' in css, "style du sélecteur absent"
    assert _lire('frontend/index.html').count('id="mask-select"') >= 1
    # Synchronisation avec le masque du fil ouvert
    sel = js[js.index('async function selectThread'):]
    sel = sel[:sel.index('function _updateMaskIndicator')]
    assert '_selMask.value' in sel, "le sélecteur ne suit pas le masque du fil"
    # Changement de masque d'un fil existant
    assert "/mask'" in js and 'personality_mode' in js
    print("OK  sélecteur près de la saisie, synchronisé, et qui change le fil")


def test_route_masque_de_fil():
    main = _lire('main.py')
    assert '@app.post("/api/threads/{thread_id}/mask")' in main, \
        "route de changement de masque absente"
    assert 'set_thread_mask(' in main
    bloc = main[main.index('async def set_thread_mask_route'):]
    bloc = bloc[:bloc.index('return {"status": "ok", "mask_id"')]
    assert "get_thread(thread_id)" in bloc, "aucun contrôle d'existence du fil"
    print("OK  route POST /api/threads/{id}/mask, avec contrôle du fil")


def test_accueil_style_separe():
    css = _lire('frontend/styles.css')
    for classe in ('.accueil-vierge', '.accueil-emoji', '.accueil-titre',
                   '.accueil-aide'):
        assert classe in css, f"style d'accueil manquant : {classe}"
    print("OK  styles de l'accueil vierge présents")


def main():
    print("\n=== TEST PAGE D'ACCUEIL NEUVE (hors-ligne) ===\n")
    test_demarrage_ne_reprend_plus_le_dernier_fil()
    test_page_neuve_vide_la_conversation()
    test_premier_message_cree_le_fil_avec_le_masque()
    test_selecteur_pres_de_la_saisie()
    test_route_masque_de_fil()
    test_accueil_style_separe()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()
