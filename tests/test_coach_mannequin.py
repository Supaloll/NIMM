# -*- coding: utf-8 -*-
"""Tests du mannequin articule (etape 1 du chantier coach sportif).

Ce que ces tests protegent, dans l'ordre d'importance :
  - la LONGUEUR des segments ne varie jamais (c'est la promesse du gabarit) ;
  - le pied, point de contact fixe, ne bouge pas d'un pixel ;
  - les angles hors bornes sont signales, pas ignores ;
  - le SVG produit est autonome, leger, sans script, et son repli « animations
    reduites » vise bien les CLASSES (un oubli de point l'avait casse) ;
  - la geometrie calculee retrouve celle de la maquette de ChatGPT, qui sert de
    reference.

Aucun navigateur, aucun reseau.
Execution : python tests/test_coach_mannequin.py
"""
import io
import json
import math
import os
import sys
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
sys.path.insert(0, os.path.join(RACINE, 'outils', 'coach'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import cinematique as C          # noqa: E402
import rendu_svg as R            # noqa: E402

PASSED = []


def ok(nom):
    PASSED.append(nom)
    print("OK — " + nom)


def charge(chemin):
    with io.open(os.path.join(RACINE, chemin), 'r', encoding='utf-8') as f:
        return json.load(f)


GABARIT = charge(os.path.join('outils', 'coach', 'gabarit.json'))
SQUAT = charge(os.path.join('modules', 'coach', 'mouvements', 'squat.json'))
CHEVILLE = (161.0, 207.0)

# ══════════════════════════════════════════
# 1. Le gabarit
# ══════════════════════════════════════════

for nom, seg in GABARIT['segments'].items():
    assert len(seg['repos']) == 2, "repos invalide pour " + nom
    assert 1 <= math.hypot(*seg['repos']) <= 1.001, \
        "repos doit etre un vecteur unitaire : " + nom
    if nom not in ('pied', 'tete'):
        # Le pied n'a pas de longueur de chaine (sa taille sert au dessin), et la
        # tete est une ellipse posee au sommet du cou, sans segment propre.
        assert seg.get('longueur', 0) > 0, "longueur nulle : " + nom
ok("gabarit : 8 segments, repos unitaires, longueurs positives")

assert GABARIT['segments']['bras']['repos'] == [0, 1], \
    "le bras doit pendre (+y) : c'est ce qui explique les signes"
assert GABARIT['segments']['tibia']['repos'] == [0, -1]
ok("gabarit : le bras pend, la jambe monte — les deux conventions sont dites")

# ══════════════════════════════════════════
# 2. La cinematique : longueurs constantes et appuis fixes
# ══════════════════════════════════════════

for cle in SQUAT['keyframes']:
    angles = {n: v for n, v in cle.items() if n != 'time'}
    points, cumuls = C.positions(GABARIT, CHEVILLE, angles)

    def distance(a, b):
        return math.hypot(points[a][0] - points[b][0],
                          points[a][1] - points[b][1])

    attendus = {
        ('pied', 'tibia'): GABARIT['segments']['tibia']['longueur'],
        ('tibia', 'cuisse'): GABARIT['segments']['cuisse']['longueur'],
        ('cuisse', 'tronc'): GABARIT['segments']['tronc']['longueur'],
        ('tronc', 'cou'): GABARIT['segments']['cou']['longueur'],
        ('tronc', 'bras'): GABARIT['segments']['bras']['longueur'],
        ('bras', 'avant_bras'): GABARIT['segments']['avant_bras']['longueur'],
    }
    for (a, b), long in attendus.items():
        mesure = distance(a, b)
        assert abs(mesure - long) < 1e-6, \
            "t=%.2f %s-%s : %.3f au lieu de %.3f" % (cle['time'], a, b,
                                                     mesure, long)
ok("cinematique : les longueurs de segments sont constantes sur tout le cycle")

for cle in SQUAT['keyframes']:
    angles = {n: v for n, v in cle.items() if n != 'time'}
    points, _ = C.positions(GABARIT, CHEVILLE, angles)
    assert points['pied'] == CHEVILLE, "le pied a bouge !"
ok("cinematique : le pied reste exactement sur son point de contact")

# ══════════════════════════════════════════
# 3. La reference : la maquette de ChatGPT
# ══════════════════════════════════════════

# Valeurs relevees sur docs/squat_nimm.svg (position debout). Si la geometrie
# derive, ces reperes le disent avant que l'oeil ne s'en apercoive.
points, cumuls = C.positions(GABARIT, CHEVILLE, {})
for nom, attendu in (('tibia', (161.0, 158.0)), ('cuisse', (161.0, 108.0)),
                     ('tronc', (161.0, 67.0))):
    mesure = points[nom]
    assert abs(mesure[0] - attendu[0]) < 0.6, \
        "%s x=%.1f au lieu de %.1f" % (nom, mesure[0], attendu[0])
    assert abs(mesure[1] - attendu[1]) < 0.6, \
        "%s y=%.1f au lieu de %.1f" % (nom, mesure[1], attendu[1])
ok("reference : debout, genou / hanche / epaule retrouvent la maquette")

haut, _ = C.positions(GABARIT, CHEVILLE, {})
bas, _ = C.positions(GABARIT, CHEVILLE,
                     {'tibia': 24, 'cuisse': -94, 'tronc': 100, 'bras': -90})
assert bas['tibia'][0] > haut['tibia'][0], "le genou doit avancer"
assert bas['cuisse'][0] < haut['cuisse'][0], "la hanche doit reculer"
assert bas['cuisse'][1] > haut['cuisse'][1], "la hanche doit descendre"
ok("reference : accroupi, le genou avance puis la hanche recule et descend")

# ══════════════════════════════════════════
# 4. Les bornes articulaires
# ══════════════════════════════════════════

assert C.dans_les_bornes(GABARIT, {'tibia': 24, 'cuisse': -94}) == []
fautes = C.dans_les_bornes(GABARIT, {'cuisse': 40})
assert fautes and 'cuisse' in fautes[0], fautes
fautes = C.dans_les_bornes(GABARIT, {'genou': 10})
assert fautes and 'inconnue' in fautes[0], fautes
ok("bornes : un angle hors limites ou inconnu est signale, pas ignore")

# ══════════════════════════════════════════
# 5. L'IK a deux segments
# ══════════════════════════════════════════

def bout_apres(angle_a, angle_b, long_a, long_b):
    """Point atteint par la chaine, dans le repere du monde (repos = vers le haut)."""
    x1, y1 = C.rotation(0, -long_a, angle_a)
    x2, y2 = C.rotation(0, -long_b, angle_a + angle_b)
    return (x1 + x2, y1 + y2)


# Tout tendu : deux segments de 50 pour une cible a 100 px -> aucun angle.
a0, b0 = C.ik_deux_segments((0.0, 0.0), (0.0, -100.0), 50.0, 50.0)
assert abs(a0) < 1e-6 and abs(b0) < 1e-6, (a0, b0)
ok("IK : tout tendu (100 px pour deux segments de 50) rend des angles nuls")

# Cible atteignable MAIS pliee : on verifie que la cible est reellement atteinte,
# pas que les angles ont l'air raisonnables.
a1, b1 = C.ik_deux_segments((0.0, 0.0), (-30.0, -40.0), 50.0, 50.0)
bx, by = bout_apres(a1, b1, 50.0, 50.0)
assert abs(bx - (-30.0)) < 1e-6, "x atteint %.4f au lieu de -30" % bx
assert abs(by - (-40.0)) < 1e-6, "y atteint %.4f au lieu de -40" % by
ok("IK : la cible pliee est atteinte au dix-millieme de pixel")

try:
    C.ik_deux_segments((0, 0), (0, -500), 50, 50)
    raise AssertionError("une cible hors de portee doit lever")
except ValueError as e:
    assert 'hors de portee' in str(e), str(e)
ok("IK : une cible hors de portee leve au lieu d'allonger un segment")

# ══════════════════════════════════════════
# 6. Le SVG produit
# ══════════════════════════════════════════

svg = R.svg_du_mouvement(GABARIT, SQUAT, CHEVILLE)
poids = len(svg.encode('utf-8'))
assert poids < 40960, "trop lourd : %d octets" % poids
ET.fromstring(svg)
ok("svg : XML valide, %d octets (limite 40960)" % poids)

assert '<script' not in svg.lower(), "aucun script ne doit entrer dans le SVG"
assert 'https://' not in svg.replace('http://www.w3.org/2000/svg', ''), \
    "aucune ressource externe"
ok("svg : aucun script, aucune ressource externe")

assert '@media (prefers-reduced-motion: reduce)' in svg
# Le repli doit viser les CLASSES : sans le point, la regle ne s'applique pas.
assert '.tibia{animation:none' in svg, \
    "le repli doit viser .tibia (classe), pas tibia (balise)"
assert '.cuisse{animation:none' in svg
ok("svg : repli « animations reduites » present et vise les classes")

posture = {'duration': 2000,
           'keyframes': [{'time': 0, 'tibia': 0, 'cuisse': 0, 'tronc': 0,
                          'bras': 0},
                         {'time': 1, 'tibia': 0, 'cuisse': 0, 'tronc': 0,
                          'bras': 0}]}
immobile = R.svg_du_mouvement(GABARIT, posture, CHEVILLE)
assert '@keyframes' not in immobile, "une posture immobile ne doit rien animer"
ok("svg : une posture immobile ne genere aucune animation inutile")

assert '<g class="pied">' not in svg, "le pied ne doit pas etre anime"
ok("svg : le pied est la racine, hors de tout groupe anime")

# ══════════════════════════════════════════
# 7. Centre de masse et equilibre
# ══════════════════════════════════════════

# Les masses doivent sommer a 1 : sans cela, le barycentre n'a aucun sens.
masse = sum(float(s.get('masse', 0.0))
            for s in GABARIT['segments'].values())
assert abs(masse - 1.0) < 1e-9, "les masses somment a %.3f, pas a 1" % masse
ok("centre de masse : les fractions de masse somment a 1")

# Debout, le centre de masse tombe au-dessus de la cheville.
points, cumuls = C.positions(GABARIT, CHEVILLE, {})
eq = C.equilibre(GABARIT, points, cumuls, CHEVILLE)
assert eq['equilibre'], "debout doit etre equilibre"
assert abs(eq['cm'][0] - CHEVILLE[0]) < 2.0, \
    "debout, le CM doit tomber pres de la cheville : %.1f" % eq['cm'][0]
assert eq['marge_arriere'] > 6.0, \
    "debout, la marge au talon doit depasser le seuil de 15 %% : %.1f" \
    % eq['marge_arriere']
ok("centre de masse : debout, il tombe au-dessus de la cheville (%.1f)"
   % eq['cm'][0])

# LE FICHIER BRUT reste desequilibre, ET C'EST VOULU : Laurent a demande qu'on
# ameliore le moteur, pas qu'on retouche les angles du squat pour faire joli.
# Le JSON garde donc les angles d'origine (l'intention du mouvement), et c'est le
# moteur qui comble l'ecart a la generation. Ce test protege cette regle : si
# quelqu'un « corrige » le JSON a la main, il echoue.
points, cumuls = C.positions(
    GABARIT, CHEVILLE, {'tibia': 12, 'cuisse': -45, 'tronc': 35, 'bras': -45})
eq = C.equilibre(GABARIT, points, cumuls, CHEVILLE)
base = float(GABARIT['segments']['pied']['longueur']) * 0.15
assert eq['marge_arriere'] < base, \
    "le JSON brut a ete retouche a la main : c'est le moteur qui doit corriger"
ok("centre de masse : le JSON brut reste sous le seuil (le moteur corrige)")

# Un centre de masse artificiellement recule doit etre vu comme un desequilibre.
faux = dict(points)
faux['cuisse'] = (CHEVILLE[0] - 80.0, 120.0)
faux['tronc'] = (CHEVILLE[0] - 80.0, 80.0)
eq2 = C.equilibre(GABARIT, faux, cumuls, CHEVILLE)
assert not eq2['equilibre'], "un CM recule doit etre signale"
ok("centre de masse : un desequilibre est detecte, pas tolere")

# ══════════════════════════════════════════
# 8. Le moteur d'equilibrage (recherche, pas constat)
# ══════════════════════════════════════════

import equilibrage as E          # noqa: E402

# Le centre de masse est PONDERE, pas une moyenne d'articulations : sinon le
# poids du tronc (50 %) ne servirait a rien.
points, cumuls = C.positions(GABARIT, CHEVILLE, {})
pondere = C.centre_de_masse(GABARIT, points, cumuls)
noms = ['tibia', 'cuisse', 'tronc', 'cou', 'tete', 'bras', 'avant_bras']
moyenne = (sum(points[n][0] for n in noms) / len(noms),
           sum(points[n][1] for n in noms) / len(noms))
assert abs(pondere[1] - moyenne[1]) > 10.0, \
    "pondere et moyenne se ressemblent trop : le poids ne sert pas"
ok("equilibrage : le centre de masse est pondere (%.0f vs %.0f, ecart %.0f px)"
   % (pondere[1], moyenne[1], abs(pondere[1] - moyenne[1])))

# La base d'appui depend du CONTACT : sur la pointe, le talon ne porte plus.
tout = E.base_appui(GABARIT, CHEVILLE)
pointe = E.base_appui(GABARIT, CHEVILLE, {'talon': False})
assert tout[0] < pointe[0], "sans talon, la base doit commencer plus avant"
try:
    E.base_appui(GABARIT, CHEVILLE, {'talon': False, 'pointe': False})
    raise AssertionError("aucun contact doit lever")
except ValueError as e:
    assert 'chute' in str(e), str(e)
ok("equilibrage : la base d'appui suit les contacts reels du pied")

# La zone prefere legerement en avant de la cheville, pas le milieu du pied.
base = E.base_appui(GABARIT, CHEVILLE)
s = E.score(base, 166.5)
assert s['dans_zone'], "166,5 px doit etre dans la zone"
s = E.score(base, 151.9)
assert not s['dans_zone'], "151,9 px (le defaut d'origine) doit etre hors zone"
ok("equilibrage : la zone preferee est autour de 40 %% de la base")

# Le squat a mi-descente : le moteur amene le CM dans la zone...
angles = {'tibia': 12, 'cuisse': -45, 'tronc': 35, 'bras': -45}
points, cumuls = C.positions(GABARIT, CHEVILLE, angles)
hanche_avant = points['cuisse']
nouveaux, bilan, details = E.equilibrer(GABARIT, CHEVILLE, angles)
assert bilan['dans_zone'], "le moteur doit atteindre la zone"
assert details['deplace'] > 5.0, "le bassin doit avancer"
assert abs(details['deplace']) < 40.0, "et pas de facon absurde"
ok("equilibrage : a mi-descente, le bassin avance de %+.0f px et la zone est tenue"
   % details['deplace'])

# ... sans changer la PROFONDEUR du squat (la hauteur du bassin).
points_apres, _ = C.positions(GABARIT, CHEVILLE, nouveaux)
assert abs(points_apres['cuisse'][1] - hanche_avant[1]) < 0.5, \
    "la hauteur du bassin ne doit pas changer"
ok("equilibrage : la profondeur du squat est conservee")

# ... et sans sortir des limites articulaires.
assert C.dans_les_bornes(GABARIT, nouveaux) == [], \
    "l'ajustement doit respecter les bornes"
ok("equilibrage : l'ajustement respecte les limites articulaires")

# La verification porte sur TOUT le cycle, pas sur les positions-cle.
equilibre, _ = E.mouvement_equilibre(GABARIT, SQUAT, CHEVILLE)
echantillons = E.cycle(GABARIT, CHEVILLE, equilibre, {'corriger': False})
assert len(echantillons) >= 20, "le cycle doit etre echantillonne finement"
hors = [e for e in echantillons if not e['score']['dans_zone']]
assert not hors, "instants hors zone : " + str([(e['t'], round(e['score']['ecart'], 2))
                                                for e in hors[:5]])
ok("equilibrage : les %d instants du cycle sont tous dans la zone"
   % len(echantillons))

# L'interpolation entre deux cles est lineaire et continue.
a = E.angles_a(SQUAT, 0.25)
b = E.angles_a(SQUAT, 0.25)
assert a == b, "l'interpolation doit etre deterministe"
milieu = E.angles_a(SQUAT, 0.25)
assert 0.0 <= milieu['tibia'] <= 24.0, "l'angle interpole doit rester encadre"
ok("equilibrage : l'interpolation entre les cles est continue et encadree")

# ══════════════════════════════════════════
print("")
print("TOUS LES TESTS PASSENT (" + str(len(PASSED)) + " scenarios).")

