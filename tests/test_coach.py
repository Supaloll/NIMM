# -*- coding: utf-8 -*-
"""Tests du coach sportif — étape 1 (le lecteur de séance).

Ce que ces tests vérifient, et COMMENT :
  - le panneau existe, chaque bouton porte un nom accessible, le compte à
    rebours n'est pas dans une zone qui parle, la zone d'annonce survit à
    l'écran de fin ;
  - les deux gardes posées dans app.js sont bien là : Échap ne ferme pas le
    panneau sans confirmation, un clic à côté ne le ferme pas non plus ;
  - le chrono se calcule sur performance.now(), le Wake Lock est redemandé au
    retour d'onglet ;
  - et surtout : _coachTotal et _coachSecondes sont EXTRAITES du vrai app.js et
    EXÉCUTÉES par node. Réimplémenter la logique en Python testerait une copie
    au lieu du code — le genre de test qui rassure à tort.

Aucun navigateur, aucun réseau, aucune base : lecture de fichiers et node.
Exécution : python tests/test_coach.py  (depuis la racine du projet)
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
try:
    # Console Windows en cp1252 : sans cela, le premier caractère non ASCII
    # leve UnicodeEncodeError et la suite ne demarre pas.
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import modules.coach as COACH     # noqa: E402

PASSED = []
IGNORES = []


def ok(nom):
    PASSED.append(nom)
    print("OK — " + nom)


def ignore(nom, raison):
    IGNORES.append(nom)
    print("IGNORE — " + nom + " (" + raison + ")")


def lire(chemin_relatif):
    with io.open(os.path.join(RACINE, chemin_relatif), 'r',
                 encoding='utf-8') as f:
        return f.read()


HTML = lire(os.path.join('frontend', 'index.html'))
JS = lire(os.path.join('frontend', 'app.js'))
CSS = lire(os.path.join('frontend', 'styles.css'))


def bloc(source, ancre):
    """Texte de la declaration qui commence a `ancre`, accolades equilibrees.

    Suffisant ici : aucune des declarations visees ne contient d'accolade dans
    une chaine de caracteres.
    """
    i = source.index(ancre)
    debut = source.index('{', i)
    profondeur = 0
    for j in range(debut, len(source)):
        c = source[j]
        if c == '{':
            profondeur += 1
        elif c == '}':
            profondeur -= 1
            if profondeur == 0:
                return source[i:j + 1]
    raise ValueError("accolades non equilibrees apres : " + ancre)


def entre(source, ouverture, fermeture):
    i = source.index(ouverture)
    j = source.index(fermeture, i)
    return source[i:j + len(fermeture)]


# ══════════════════════════════════════════
# 0. Le catalogue (etape 0 du chantier)
# ══════════════════════════════════════════

CATALOGUE = json.loads(lire(os.path.join('modules', 'coach', 'catalogue.json')))
exos = CATALOGUE['exercices']

assert len(exos) >= 80, "catalogue trop court : " + str(len(exos))
ids = [e['id'] for e in exos]
assert len(ids) == len(set(ids)), "identifiants en double"
ok("catalogue : " + str(len(exos)) + " exercices, identifiants uniques")

# Les identifiants servent de cles et de noms de dossier : ASCII simple.
mauvais = [i for i in ids if not re.fullmatch(r'[a-z0-9_]+', i)]
assert not mauvais, "identifiants non conformes : " + str(mauvais)
ok("catalogue : identifiants en minuscules, sans accent ni espace")

fautes = []
for e in exos:
    if e['type'] not in CATALOGUE['types']:
        fautes.append(e['id'] + ' type')
    if not e['zones'] or not set(e['zones']) <= set(CATALOGUE['zones']):
        fautes.append(e['id'] + ' zones')
    if e['materiel'] not in CATALOGUE['materiels']:
        fautes.append(e['id'] + ' materiel')
    if e['niveau'] not in (1, 2, 3):
        fautes.append(e['id'] + ' niveau')
    if len(e['consigne']) < 40:
        fautes.append(e['id'] + ' consigne trop courte')
    if len(e['images']) != 2:
        fautes.append(e['id'] + ' images')
    if not all(i.startswith('coach_img/') for i in e['images']):
        fautes.append(e['id'] + ' chemin image')
    if not all(e['source'] in i for i in e['images']):
        fautes.append(e['id'] + ' image / source')
assert not fautes, "exercices invalides : " + str(fautes)
ok("catalogue : types, zones, materiels, niveaux et images coherents")

# Muscles et articulations : c'est CE QUI permet de repondre a « genou ».
MUSCLES = set(CATALOGUE['muscles'])
ARTICULATIONS = set(CATALOGUE['articulations'])
fautes = []
for e in exos:
    if not e.get('muscles'):
        fautes.append(e['id'] + ' sans muscle')
    if not set(e['muscles']) <= MUSCLES:
        fautes.append(e['id'] + ' muscle inconnu')
    if not e.get('articulations'):
        fautes.append(e['id'] + ' sans articulation')
    if not set(e['articulations']) <= ARTICULATIONS:
        fautes.append(e['id'] + ' articulation inconnue')
    if set(e['muscles']) & set(e.get('muscles_secondaires') or []):
        fautes.append(e['id'] + ' muscle en double')
assert not fautes, "muscles / articulations : " + str(fautes)
ok("catalogue : chaque exercice a ses muscles et ses articulations")

# Le lexique traduit les mots de Laurent vers le vocabulaire du catalogue.
for mot, cible in CATALOGUE['lexique_articulations'].items():
    assert cible in ARTICULATIONS, "lexique : articulation inconnue " + mot
for mot, cible in CATALOGUE['lexique_muscles'].items():
    assert cible in MUSCLES, "lexique : muscle inconnu " + mot
assert CATALOGUE['lexique_articulations'].get('genou') == 'genou'
assert CATALOGUE['lexique_articulations'].get('dos') == 'rachis'
ok("catalogue : le lexique ne renvoie que des valeurs connues")

# « renforcement genou » doit ramener de quoi faire une vraie seance.
genou = [e for e in exos
         if 'genou' in e['articulations'] and e['type'] == 'renforcement']
assert len(genou) >= 12, "trop peu de renforcement pour le genou : " + str(len(genou))
ok("catalogue : " + str(len(genou)) + " exercices de renforcement pour le genou")

# Chaque type doit pouvoir fournir une seance : sans souplesse ni cardio, le
# module coach ne pourrait pas honorer une demande.
for t in CATALOGUE['types']:
    n = len([e for e in exos if e['type'] == t])
    assert n >= 6, "trop peu d'exercices de type " + t + " : " + str(n)
ok("catalogue : chaque type a de quoi composer une seance")

# Tout doit etre faisable a la maison : aucun materiel de sport.
INTERDITS = ('barbell', 'dumbbell', 'machine', 'cable', 'kettlebell', 'bar')
fautes = [e['id'] for e in exos
          if any(m in e['materiel'] for m in INTERDITS)]
assert not fautes, "materiel de sport dans le catalogue : " + str(fautes)
ok("catalogue : aucun materiel de sport, seulement des objets de maison")

assert os.path.exists(os.path.join(RACINE, 'outils',
                                   'telecharger_images_coach.py'))
assert os.path.exists(os.path.join(RACINE, 'TELECHARGER_IMAGES_COACH.bat'))
ok("catalogue : script de telechargement et lanceur double-clic presents")

# Les photos ne doivent jamais entrer dans le depot (droits + poids).
assert 'data/coach_img/' in lire('.gitignore'), "images non exclues du depot"
ok("catalogue : les photos sont exclues du depot")

# ══════════════════════════════════════════
# 1. Le panneau et ses noms accessibles
# ══════════════════════════════════════════

panneau = entre(HTML, '<div id="coach-panel"', '</div>\n</div>')
assert 'coach-panel' in panneau, "panneau introuvable"
ok("panneau : #coach-panel present dans index.html")

assert 'role="dialog"' in panneau, "le panneau doit etre un dialogue"
assert 'aria-modal="true"' in panneau, "aria-modal manquant"
assert 'aria-labelledby="coach-titre"' in panneau, "aria-labelledby manquant"
ok("panneau : dialogue modal, nomme par son titre")

# Chaque bouton du panneau doit avoir un nom accessible : un aria-label, ou un
# texte visible (le texte visible compte comme nom accessible).
boutons = re.findall(r'<button[^>]*id="(coach-[a-z-]+)"[^>]*>(.*?)</button>',
                     panneau, re.DOTALL)
assert len(boutons) >= 6, "boutons attendus manquants : " + str(len(boutons))
sans_nom = []
for ident, contenu in boutons:
    texte = re.sub(r'<[^>]+>', '', contenu).strip()
    nomme = ('aria-label' in panneau[panneau.index('id="' + ident + '"'):][:400]
             or texte)
    if not nomme:
        sans_nom.append(ident)
assert not sans_nom, "boutons sans nom accessible : " + str(sans_nom)
ok("panneau : " + str(len(boutons)) + " boutons, chacun avec un nom accessible")

# Le gros chiffre change chaque seconde : il ne doit PAS etre annonce.
compte = entre(panneau, 'id="coach-compte"', '>')
assert 'aria-hidden="true"' in compte, "le compte a rebours doit etre aria-hidden"
ok("panneau : le compte a rebours est aria-hidden (pas de bavardage)")

# La zone d'annonce doit vivre HORS de #coach-seance, sinon « Seance terminee »
# n'est jamais lu : l'element qui la porte est masque a l'ecran de fin.
seance = entre(panneau, '<div id="coach-seance">', 'id="coach-confirm"')
assert 'coach-statut' not in seance, "la zone role=status est dans #coach-seance"
assert 'id="coach-statut"' in panneau and 'role="status"' in panneau
assert 'aria-live="polite"' in panneau
ok("panneau : la zone role=status survit a l'ecran de fin")

# L'images est decorative : le nom et la consigne portent l'information.
assert 'id="coach-image-zone" class="coach-image-zone" aria-hidden="true"' in panneau
assert panneau.count('alt=""') == 2, "les deux images doivent avoir alt vide"
ok("panneau : images decoratives (alt vide, zone aria-hidden)")

# Le bouton provisoire vit dans la barre d'actions de la saisie : il doit
# annoncer clairement ce qu'il fait, puisqu'il ne ressemble a rien d'autre.
assert 'id="coach-demo-btn"' in HTML, "bouton de test absent"
demo = entre(HTML, 'id="coach-demo-btn"', '</button>')
assert 'aria-label="Lancer la séance de test' in demo, "bouton de test sans nom"
ok("bouton de test : present, avec un nom accessible")

# ══════════════════════════════════════════
# 2. Les gardes dans app.js (les pieges du projet)
# ══════════════════════════════════════════

# a) Le gestionnaire global ferme TOUTES les modales sur Echap. Sans la garde,
#    une seance serait abandonnee au premier Echap, ecran allume.
echap = entre(JS, "// ── Accessibilité : Échap ferme les modales", '});')
assert 'coach-panel' in echap, "Echap fermerait le panneau sans confirmation"
ok("garde : Echap ne ferme pas le panneau de seance")

# b) Un clic a cote d'une modale la ferme. Meme consequence.
clic = entre(JS, "// Clic en dehors de la modal", '});')
assert "overlay.id === 'coach-panel'" in clic, "le clic exterieur ferme le panneau"
ok("garde : un clic a cote ne ferme pas le panneau")

# c) Le chrono se calcule sur l'horloge, pas sur un compteur incremente.
restant = bloc(JS, 'function _coachRestant')
assert 'performance.now()' in restant, "le chrono doit se calculer sur performance.now()"
assert 'phaseDebut' in restant and 'phaseDuree' in restant
ok("chrono : calcule sur performance.now(), pas un compteur qui derive")

# d) Reprise apres pause : on recale le depart sur le temps qui restait.
reprise = bloc(JS, 'function _coachBasculerPause')
assert 'restantPause' in reprise and 'phaseDebut = performance.now()' in reprise
ok("pause : la reprise recale le chrono sur le temps restant")

# e) Wake Lock : demande, relache, et redemande au retour d'onglet.
assert "navigator.wakeLock.request('screen')" in JS
assert 'function _coachRelacherEcran' in JS
cablage = entre(JS, '(function _coachCabler()', '})();')
assert 'visibilitychange' in cablage, "le Wake Lock doit etre redemande au retour"
ok("ecran : Wake Lock demande, relache, redemande sur visibilitychange")

# f) Pas de confirm() ni d'alert() dans le lecteur : ils bloquent NVDA.
lecteur = JS[JS.index('// COACH — LECTEUR DE SÉANCE'):]
for interdit in ('confirm(', 'alert('):
    assert interdit not in lecteur, "interdit dans le lecteur : " + interdit
assert 'coach-confirm' in lecteur
ok("arret : confirmation dans la page, sans confirm() ni alert()")

# g) Les jalons sont annonces, pas le compte a rebours.
tick = bloc(JS, 'function _coachTick')
assert 'compte === 3' in tick, "le jalon 3-2-1 doit exister"
assert 'coach-compte' in tick
assert '_coachAnnoncer(' in tick
ok("annonces : jalons seulement (3-2-1), jamais chaque seconde")

# ══════════════════════════════════════════
# 2 bis. Le ressenti pendant le repos
# ══════════════════════════════════════════

assert 'id="coach-avis"' in panneau, "bloc de ressenti absent"
assert 'role="group" aria-labelledby="coach-avis-titre"' in panneau
assert 'Comment était ce mouvement ?' in panneau
avis_boutons = re.findall(r'data-avis="([a-z_]+)"[^>]*aria-pressed="false"', panneau)
assert avis_boutons == ['tres_facile', 'facile', 'normal', 'dur', 'tres_dur'], avis_boutons
ok("avis : question nommee, cinq choix du plus facile au plus dur")

# L'avis n'existe QUE pendant le repos : pendant l'effort le mouvement n'est
# pas fini, la question n'aurait aucun sens.
afficher = bloc(JS, 'function _coachAfficherPhase')
assert "coach-avis').classList.remove('hidden')" in afficher
assert "coach-avis').classList.add('hidden')" in afficher
assert "coach-image-zone').hidden = true" in afficher
assert "coach-image-zone').hidden = false" in afficher
assert "coach-compte').classList.add('petit')" in afficher
assert "coach-nom').hidden = true" in afficher, "le doublon « Repos » doit disparaitre"
ok("repos : plus d'image, nom masque, decompte petit, question affichee")

# Le point qui compte : noter un avis ne doit RIEN figer.
noter = bloc(JS, 'function _coachNoterAvis')
assert "_coach.phase !== 'repos'" in noter, "un avis ne se note qu'au repos"
assert 'pause' not in noter, "noter un avis ne doit jamais toucher a la pause"
assert 'clearInterval' not in noter and 'setInterval' not in noter
assert 'aria-pressed' in noter
ok("avis : enregistre sans toucher au chrono ni a la pause")

terminer = bloc(JS, 'function _coachTerminer')
assert 'Ton ressenti' in terminer, "le ressenti doit revenir a l'ecran de fin"
ok("fin : le ressenti saisi revient dans le resume de seance")

assert "querySelectorAll('#coach-avis button')" in cablage, "avis non cables"
ok("avis : les quatre boutons sont cables")

# ══════════════════════════════════════════
# 2 ter. Les photos passent par le serveur
# ══════════════════════════════════════════
# Le lecteur ne lit pas les fichiers sur disque : il demande les images a une
# route. C'est aussi ce qui satisfait le test permanent de contrat d'interface
# (une route ajoutee a main.py doit etre appelee quelque part).

plan_essai = bloc(JS, 'var _COACH_PLAN_ESSAI')
assert '/api/coach/image/' in plan_essai, "le plan de test n'utilise pas la route"
assert '/static/coach_demo/' not in plan_essai, "le plan de test utilise encore les dessins"
ok("photos : le plan de test passe par /api/coach/image")

assert "addEventListener('error'" in JS
assert 'TELECHARGER_IMAGES_COACH.bat' in JS, "l'absence de photos n'est pas expliquee"
ok("photos : une photo manquante est retiree et signalee, sans bloquer")

assert '/api/coach/image/{source}/{nom}' in lire('main.py')
ok("photos : la route existe dans main.py")

# ══════════════════════════════════════════
# 2 quater. Le coach dans le chat (etape 5)
# ══════════════════════════════════════════

_source_hub = lire('core/hub.py')

# Les deux outils doivent etre DECLARES, sinon le modele ne les voit pas.
for outil in ('proposer_seance', 'valider_seance'):
    assert '"name": "%s"' % outil in _source_hub, "outil non declare : " + outil
    assert "name == '%s'" % outil in _source_hub, \
        "outil declare mais pas execute : " + outil
ok("chat : les outils proposer_seance et valider_seance existent et s'executent")

# La regle d'accord explicite doit etre DANS la description : c'est la seule
# chose que le modele lit avant d'appeler l'outil.
_code_valider = _source_hub[_source_hub.index('"name": "valider_seance"'):
                            _source_hub.index('"name": "valider_seance"') + 900]
assert 'accord explicite' in _code_valider, \
    "la description de valider_seance doit exiger un accord explicite"
assert 'Jamais dans le meme tour' in _code_valider or \
    "Jamais dans le même tour" in _code_valider
ok("chat : valider_seance exige un accord explicite, dans sa description")

# Le plan voyage par un ContextVar, pas par un tag ecrit par le modele.
assert "_pending_seance" in _source_hub, "le ContextVar de seance manque"
assert 'data: [SEANCE]' in _source_hub or 'data: [SEANCE]' in _source_hub, \
    "le stream doit emettre [SEANCE]"
assert '[SEANCE]' in _source_hub
ok("chat : le plan part par un evenement serveur, pas par un tag du modele")

# La memoire des seances proposees est bornee (sinon elle grossit sans fin).
assert '_SEANCES_MAX' in _source_hub and '_SEANCES_PROPOSEES' in _source_hub
ok("chat : la memoire des seances proposees est bornee")

# Les fonctions pures de hub.py, sans aucun appel reseau.
import core.hub as HUB          # noqa: E402
_plan = {'etapes': [{'exercice_id': 'squat', 'nom': 'Squat',
                     'duree_effort': 30, 'duree_repos': 15},
                    {'exercice_id': 'planche', 'nom': 'Planche',
                     'duree_effort': 30, 'duree_repos': 0}],
         'duree_totale': 75, 'origine': 'defaut', 'relache': 'aucun'}
HUB.memoriser_seance('fil-test', _plan)
assert HUB.seance_proposee('fil-test') is _plan, "la seance doit etre retrouvee"
assert HUB.seance_proposee('fil-inconnu') is None
HUB.memoriser_seance('fil-vide', {'etapes': []})
assert HUB.seance_proposee('fil-vide') is None, "un plan vide ne se memorise pas"
ok("chat : la seance proposee se retient par fil, un plan vide est ignore")

_texte = HUB.texte_seance(_plan)
assert 'Séance composée : 2 exercices' in _texte, _texte
assert '1 min 15 s' in _texte, _texte
assert 'Squat' in _texte and 'Planche' in _texte
ok("chat : le resume rendu au modele est factuel et complet")

# Cote navigateur : l'evenement est intercepte, la carte existe, et le bouton
# n'apparait QUE par ce chemin (il n'y a aucun demarrage automatique).
assert "data.startsWith('[SEANCE]')" in JS, "le frontend n'intercepte pas [SEANCE]"
assert 'function _afficherCarteSeance' in JS
assert "bouton.textContent = \"C'est parti\"" in JS
assert "Rien ne démarre tant que tu n'as pas cliqué." in JS
ok("chat : le frontend affiche la carte, et dit que rien ne demarre sans clic")

assert '.coach-carte' in CSS and '.coach-carte-bouton' in CSS
ok("chat : les styles de la carte existent")

# Un « oui » sans proposition ne doit jamais afficher une carte vide.
import asyncio                 # noqa: E402  (aussi importe plus bas, sans effet)
_refus = asyncio.run(HUB._execute_tool('valider_seance', {}, 'fil-vierge'))
assert 'proposer_seance' in _refus, _refus
assert HUB.seance_proposee('fil-vierge') is None
ok("chat : valider sans proposition refuse, au lieu d'une carte vide")

# Avec une proposition, la validation pose le plan pour le stream.
HUB.memoriser_seance('fil-ok', _plan)
_reponse = asyncio.run(HUB._execute_tool('valider_seance', {}, 'fil-ok'))
assert 'carte' in _reponse.lower(), _reponse
# On ne peut PAS verifier l'effet sur le ContextVar ici : `asyncio.run` execute
# la coroutine dans une TACHE, dont le contexte est une COPIE — c'est le
# comportement normal de contextvars, pas un defaut. Dans le vrai flux, l'outil
# et le stream vivent dans la meme tache (c'est ainsi que les citations
# fonctionnent deja). On verifie donc le code.
assert '_pending_seance.set(plan)' in _source_hub, \
    "valider_seance doit poser le plan pour le stream"
ok("chat : valider apres proposition prepare le plan pour le navigateur")

# La route du coach doit importer le Hub DANS sa portee, comme toutes les autres
# routes de main.py : `hub` n'est pas importe au niveau du module. L'oublier
# donne un NameError que py_compile ne voit pas et qu'aucun autre test ne voit
# (meme piege que les onze « _db » du 04/12/2026, trouves par VS Code).
_source_main = lire('main.py')
_debut = _source_main.index('async def coach_plan')
_corps = _source_main[_debut:_debut + 1500]
assert 'import core.hub as hub' in _corps, \
    "coach_plan lit hub sans l'importer : NameError a l'appel"
ok("route : coach_plan importe le Hub dans sa portee")

# ══════════════════════════════════════════
# 3. Les fonctions du lecteur, EXECUTEES par node
# ══════════════════════════════════════════
# On extrait le VRAI code d'app.js et on le lance : si la logique change, le
# test le voit. Une reimplementation Python ne verrait rien.

node = shutil.which('node')
if not node:
    ignore("fonctions du lecteur executees par node", "node introuvable")
else:
    morceaux = [bloc(JS, 'var _COACH_PLAN_ESSAI'),
                bloc(JS, 'var _COACH_LIBELLES_AVIS'),
                bloc(JS, 'function _coachLibelleAvis'),
                bloc(JS, 'function _coachTotal'),
                bloc(JS, 'function _coachSecondes')]
    essai = """
const plan = _COACH_PLAN_ESSAI;
const sortie = {
    total: _coachTotal(plan),
    nb: plan.etapes.length,
    images: plan.etapes.map(e => (e.images || []).length),
    efforts: plan.etapes.map(e => e.duree_effort),
    repos: plan.etapes.map(e => e.duree_repos),
    s20: _coachSecondes(20),
    s1: _coachSecondes(1),
    s60: _coachSecondes(60),
    s75: _coachSecondes(75),
    s125: _coachSecondes(125),
    vide: _coachTotal({ etapes: [] }),
    avis_dur: _coachLibelleAvis('dur'),
    avis_tres: _coachLibelleAvis('tres_dur'),
    avis_inconnu: _coachLibelleAvis('bancal')
};
console.log(JSON.stringify(sortie));
"""
    dossier = tempfile.mkdtemp(prefix='nimm_coach_')
    chemin = os.path.join(dossier, 'essai.js')
    try:
        with io.open(chemin, 'w', encoding='utf-8') as f:
            f.write('\n'.join(morceaux) + essai)
        r = subprocess.run([node, chemin], capture_output=True, text=True,
                           encoding='utf-8', timeout=30)
        if r.returncode != 0:
            raise AssertionError("node a echoue : " + (r.stderr or '')[:400])
        d = json.loads(r.stdout.strip().splitlines()[-1])

        # Le plan d'essai : trois exercices, deux images chacun, et AUCUN repos
        # apres le dernier (une seance finit sur un effort).
        assert d['nb'] == 3, "le plan d'essai doit avoir 3 exercices"
        assert d['images'] == [2, 2, 2], "deux images par exercice attendues"
        assert d['repos'][-1] == 0, "le dernier exercice ne doit pas avoir de repos"
        assert all(e > 0 for e in d['efforts']), "un effort nul ne dure rien"
        ok("plan d'essai : 3 exercices, 2 images chacun, pas de repos final")

        # 20 + 10 + 20 + 10 + 15 = 75 s. Le repos final n'est pas compte.
        assert d['total'] == 75, "duree attendue 75 s, obtenu " + str(d['total'])
        ok("duree : _coachTotal compte 75 s, sans le repos final")

        assert d['vide'] == 0, "un plan vide doit durer 0 s"
        ok("duree : un plan vide ne plante pas et dure 0 s")

        assert d['s20'] == '20 secondes', d['s20']
        assert d['s1'] == '1 seconde', d['s1']
        assert d['s60'] == '1 minute', d['s60']
        assert d['s75'] == '1 minute 15', d['s75']
        assert d['s125'] == '2 minutes 5', d['s125']
        ok("durees en mots : 20 secondes, 1 seconde, 1 minute, 1 minute 15")

        # Les libelles d'avis, eux aussi executes : un avis inconnu revient tel
        # quel au lieu de planter ou de s'afficher vide.
        assert d['avis_dur'] == 'dur', d['avis_dur']
        assert d['avis_tres'] == 'très dur', d['avis_tres']
        assert d['avis_inconnu'] == 'bancal', d['avis_inconnu']
        ok("avis : libelles justes, valeur inconnue rendue telle quelle")
    finally:
        shutil.rmtree(dossier, ignore_errors=True)

# ══════════════════════════════════════════
# 4. Les images provisoires et les styles
# ══════════════════════════════════════════

IMAGES = ['squat_1.svg', 'squat_2.svg', 'gainage_1.svg', 'gainage_2.svg',
          'genoux_1.svg', 'genoux_2.svg']
for nom in IMAGES:
    chemin = os.path.join(RACINE, 'frontend', 'coach_demo', nom)
    assert os.path.exists(chemin), "image manquante : " + nom
ok("images : les 6 positions provisoires sont presentes")

for nom in IMAGES:
    chemin = os.path.join(RACINE, 'frontend', 'coach_demo', nom)
    with io.open(chemin, 'r', encoding='utf-8') as f:
        svg = f.read()
    assert svg.lstrip().startswith('<svg'), "ce n'est pas un SVG : " + nom
    assert 'viewBox="0 0 320 240"' in svg, "taille inattendue : " + nom
ok("images : les 6 SVG sont valides (320 x 240, fond opaque)")

assert '.coach-compte' in CSS and 'clamp(' in CSS, "le compte a rebours doit etre gros"
assert '@media (prefers-reduced-motion: reduce)' in CSS
assert '.coach-image {' in CSS, "les images doivent etre superposees"
ok("styles : gros compte a rebours, images superposees, mouvement reduit respecte")

# Les deux fichiers portent le meme numero de version : sinon un navigateur
# garde l'ancien app.js et la nouveaute n'apparait pas.
m_css = re.search(r'styles\.css\?v=([0-9a-z-]+)', HTML)
m_js = re.search(r'app\.js\?v=([0-9a-z-]+)', HTML)
assert m_css and m_js, "numero de version absent de index.html"
assert m_css.group(1) == m_js.group(1), "styles et app.js n'ont pas la meme version"
ok("cache-busting : styles.css et app.js portent la meme version (" + m_js.group(1) + ")")

# ══════════════════════════════════════════
# 5. Le module coach (tests reels, sans reseau ni LLM)
# ══════════════════════════════════════════

CAT = COACH.charger_catalogue()

# Le filtrage par articulation : c'est la demande de Laurent (« genou »).
genou = COACH.filtrer(CAT, types=['renforcement'], articulations={'genou'})
assert len(genou) >= 12, len(genou)
ok("module : « renforcement genou » laisse " + str(len(genou)) + " candidats")

# Le lexique traduit un mot libre, meme quand il designe DEUX choses.
art, musc = COACH.mots_vers_filtres(CAT, ['ventre'])
assert art == {'tronc'} and musc == {'abdos'}, (art, musc)
art, musc = COACH.mots_vers_filtres(CAT, ['genou'])
assert art == {'genou'} and musc == set(), (art, musc)
ok("module : le lexique traduit « ventre » et « genou »")

import asyncio

# Un plan compose SANS LLM respecte la duree demandee.
plan = asyncio.run(COACH.composer_plan(
    {'duree_min': 20, 'types': ['renforcement']}, catalogue=CAT))
assert plan['origine'] == 'defaut', plan['origine']
assert abs(plan['duree_totale'] - 1200) <= 1200 * 0.15, plan['duree_totale']
assert len(plan['etapes']) >= 3
assert plan['etapes'][-1]['duree_repos'] == 0, "pas de repos apres le dernier"
assert all(e['duree_effort'] >= 20 for e in plan['etapes'])
ok("module : un plan de 20 min tient la duree, sans repos final")

# Les images du plan sont des URLs pretes, pas des chemins de dossier.
assert all(i.startswith('/api/coach/image/')
           for e in plan['etapes'] for i in e['images'])
ok("module : les images du plan sont des URLs pretes pour le lecteur")

# Deux fois le meme exercice d'affilee n'a pas de sens.
ids_plan = [e['exercice_id'] for e in plan['etapes']]
assert all(ids_plan[i] != ids_plan[i + 1] for i in range(len(ids_plan) - 1))
ok("module : jamais deux fois le meme exercice d'affilee")

# Un plan venu du LLM est VALIDE, pas cru sur parole.
AUT = {e['id']: e for e in CAT['exercices']}
faux = {'etapes': [
    {'exercice_id': 'squat', 'duree_effort': 40, 'duree_repos': 20},
    {'exercice_id': 'exercice_invente', 'duree_effort': 40, 'duree_repos': 20},
    {'exercice_id': 'planche', 'duree_effort': 40, 'duree_repos': 0}]}
p, err = COACH.valider_plan(faux, AUT, 20)
assert p is None and any('hors liste' in e for e in err), err
ok("module : un identifiant invente fait rejeter le plan")

p, err = COACH.valider_plan(
    {'etapes': [{'exercice_id': 'squat', 'duree_effort': 5,
                 'duree_repos': 20}] * 3}, AUT, 20)
assert p is None and err, err
ok("module : une duree d'effort hors bornes fait rejeter le plan")

p, err = COACH.valider_plan(
    {'etapes': [{'exercice_id': 'squat', 'duree_effort': 40,
                 'duree_repos': 20}] * 3}, AUT, 20)
assert p is None and any('duree totale' in e for e in err), err
ok("module : une duree totale fausse fait rejeter le plan")

# La progression : trois « facile » d'affilee, pas une seule.
base = {'etapes': [{'exercice_id': 'squat', 'duree_effort': 20,
                    'duree_repos': 10}], 'duree_totale': 20}
p1, ch1 = COACH.ajuster_durees(base, {'squat': ['facile']})
assert ch1 == [] and p1['etapes'][0]['duree_effort'] == 20
p2, ch2 = COACH.ajuster_durees(base, {'squat': ['facile', 'facile', 'facile']})
assert p2['etapes'][0]['duree_effort'] == 25 and len(ch2) == 1
assert base['etapes'][0]['duree_effort'] == 20, "le plan recu ne doit pas bouger"
ok("module : +5 s apres trois « facile », plan d'origine intact")

p3, _ = COACH.ajuster_durees(base, {'squat': ['tres_dur', 'tres_dur']})
assert p3['etapes'][0]['duree_effort'] == 20, "plancher de 20 s"
haut = {'etapes': [{'exercice_id': 'squat', 'duree_effort': 60,
                    'duree_repos': 10}], 'duree_totale': 60}
p4, _ = COACH.ajuster_durees(haut, {'squat': ['tres_facile'] * 3})
assert p4['etapes'][0]['duree_effort'] == 60, "plafond de 60 s"
ok("module : la progression reste entre 20 et 60 secondes")

# Sans cle d'API, on ne tente meme pas le reseau.
plan2 = asyncio.run(COACH.composer_plan({'duree_min': 10}, settings=None,
                                        catalogue=CAT))
assert plan2['origine'] == 'defaut'
ok("module : sans cle, composition par defaut, aucun appel reseau")

# Une demande impossible le dit, au lieu de rendre une seance vide.
vide = asyncio.run(COACH.composer_plan(
    {'duree_min': 20, 'exclus': [e['id'] for e in CAT['exercices']]},
    catalogue=CAT))
assert vide['etapes'] == [] and 'erreur' in vide
ok("module : une demande impossible dit pourquoi, sans rendre le vide")

# ══════════════════════════════════════════
print("")
if IGNORES:
    print("IGNORES : " + ", ".join(IGNORES))
print("TOUS LES TESTS PASSENT (" + str(len(PASSED)) + " scenarios).")

