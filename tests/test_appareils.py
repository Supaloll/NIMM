# -*- coding: utf-8 -*-
"""
Test hors-ligne des appareils de confiance (02/12/2026).

Besoin : ne plus saisir le PIN à chaque lancement sur une machine personnelle,
et ne le redemander qu'en changeant de profil.

Ce que ce test protège :
  1. Le jeton d'appareil n'est jamais stocké en clair (empreinte SHA-256 seule).
  2. Une fiche d'appareil exposée ne fuit AUCUNE empreinte.
  3. Le middleware accepte un jeton d'appareil pour SON profil, et pour lui seul.
  4. Le badge « qui je suis » et la liste révocable sont bien branchés.
  5. Le fichier des appareils n'est pas publiable (données locales).

Aucune écriture : les fonctions qui enregistrent ne sont pas appelées.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import core.database as db


def _lire(chemin):
    with open(os.path.join(ROOT, chemin), 'r', encoding='utf-8') as f:
        return f.read()


def test_empreinte_jamais_en_clair():
    """Le serveur ne garde qu'une empreinte, jamais le jeton lui-même."""
    jeton = 'jeton-de-test-1234567890'
    empreinte = db._empreinte_jeton(jeton)
    assert jeton not in empreinte, "le jeton apparaît dans son empreinte"
    assert len(empreinte) == 64, f"empreinte inattendue : {len(empreinte)}"
    assert empreinte == db._empreinte_jeton(jeton), "empreinte non déterministe"
    assert empreinte != db._empreinte_jeton(jeton + 'x')
    assert db._empreinte_jeton('') != empreinte
    print("OK  le jeton n'est jamais stocké en clair (SHA-256)")


def test_fiche_publique_sans_empreinte():
    """Une fiche exposée à l'interface ne contient aucune empreinte."""
    rec = {'id': 'abc', 'user': 'laurent', 'label': 'PC bureau',
           'created': '2026-12-02T10:00:00', 'last_seen': '2026-12-02T11:00:00',
           'jeton_empreinte': 'secret', 'pin_empreinte': 'secret2'}
    publique = db._appareil_public(rec)
    assert 'jeton_empreinte' not in publique
    assert 'pin_empreinte' not in publique
    assert publique['user'] == 'laurent' and publique['id'] == 'abc'
    print("OK  la fiche exposée ne fuit aucune empreinte")


def test_jeton_absent_refuse():
    """Sans jeton, aucune reconnaissance — et aucune écriture disque."""
    assert db.verifier_jeton_appareil('') is None
    assert db.verifier_jeton_appareil(None) is None
    print("OK  jeton vide ou absent refusé")


def test_revocation_inconnue_inerte():
    """Révoquer un identifiant inconnu ne touche à rien."""
    assert db.revoquer_appareil('inexistant_0000') is False
    print("OK  révocation d'un appareil inconnu sans effet")


def test_middleware_accepte_lappareil_pour_son_profil():
    """Le jeton d'appareil vaut déverrouillage pour SON profil, pas un autre."""
    main = _lire('main.py')
    assert 'x-device-token' in main, "le middleware ne lit pas X-Device-Token"
    bloc = main[main.index("elif _target and _dbsec.user_has_pin(_target):"):]
    bloc = bloc[:bloc.index('_resp = await call_next(request)')]
    assert "verifier_jeton_appareil" in bloc, \
        "le middleware n'appelle pas verifier_jeton_appareil"
    assert "_appareil.get('user') == _target" in bloc, \
        "le middleware ne vérifie pas que l'appareil appartient au profil visé"
    print("OK  middleware : appareil accepté pour son profil, et lui seul")


def test_routes_presentes():
    main = _lire('main.py')
    for route in ('/api/session/appareil', '/api/session/appareils',
                  '/api/users/{user_id}/unlock'):
        assert route in main, f"route absente : {route}"
    assert 'creer_appareil' in main and 'revoquer_appareil' in main
    # L'ancien appareil du même navigateur est révoqué quand on en mémorise un autre
    assert "revoquer_appareil(ancien['id'])" in main
    print("OK  routes session/appareils et r\u00e9vocation de l'ancien jeton")


def test_interface():
    html = _lire('frontend/index.html')
    js   = _lire('frontend/app.js')
    css  = _lire('frontend/styles.css')
    assert 'id="profil-badge"' in html, "badge de profil absent de la barre du haut"
    assert 'profil-badge' in css, "style du badge absent"
    assert '_majBadgeProfil' in js, "le badge n'est jamais rempli"
    assert 'X-Device-Token' in js, "le front n'envoie pas le jeton d'appareil"
    assert '/api/session/appareil' in js, "le démarrage n'interroge pas l'appareil"
    assert 'Appareils de confiance' in js, "la liste révocable est absente des Réglages"
    assert 'showUserPicker(true)' in js, "le badge n'ouvre pas le sélecteur"
    print("OK  badge, envoi du jeton, reconnaissance au démarrage, liste révocable")


def test_fichier_non_publiable():
    ignore = _lire('.gitignore')
    assert 'data/appareils.json' in ignore, \
        "le fichier des appareils doit être ignoré par Git (données locales)"
    print("OK  data/appareils.json exclu du dépôt")


def main():
    print("\n=== TEST APPAREILS DE CONFIANCE (hors-ligne) ===\n")
    test_empreinte_jamais_en_clair()
    test_fiche_publique_sans_empreinte()
    test_jeton_absent_refuse()
    test_revocation_inconnue_inerte()
    test_middleware_accepte_lappareil_pour_son_profil()
    test_routes_presentes()
    test_interface()
    test_fichier_non_publiable()
    print("\nTous les tests passent.\n")


if __name__ == '__main__':
    main()
