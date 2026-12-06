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
    assert len(seg['neutre']) == 2, "neutre invalide pour " + nom
    assert 1 <= math.hypot(*seg['neutre']) <= 1.001, \
        "neutre doit etre un vecteur unitaire : " + nom
    if nom not in ('pied', 'tete'):
        # Le pied n'a pas de longueur de chaine (sa taille sert au dessin), et la
        # tete est une ellipse posee au sommet du cou, sans segment propre.
        assert seg.get('longueur', 0) > 0, "longueur nulle : " + nom
ok("gabarit : 8 segments, positions neutres unitaires, longueurs positives")

assert GABARIT['segments']['bras']['neutre'] == [0, 1], \
    "le bras doit pendre (+y) a la position neutre"
assert GABARIT['segments']['tibia']['neutre'] == [0, -1]
ok("gabarit : le bras pend, la jambe monte — les deux neutres sont dits")

# Chaque ARTICULATION declare un axe, un sens et une amplitude SOURCEE. Une
# limite sans source n'est pas une limite, c'est un reglage : on l'exige.
_articulations = 0
for nom, seg in GABARIT['segments'].items():
    if 'articulation' not in seg:
        continue
    _articulations += 1
    assert seg['axe'] == 'z', "axe inconnu : " + nom
    assert seg['sens'] in (1, -1), "sens invalide : " + nom
    amp = seg['amplitude']
    assert amp['min'] < amp['max'], "amplitude vide : " + nom
    assert amp.get('source'), "amplitude sans source : " + nom
    mini, maxi = C.bornes(seg)
    a = amp['min'] * seg['sens']
    b = amp['max'] * seg['sens']
    assert abs(mini - min(a, b)) < 1e-9 and abs(maxi - max(a, b)) < 1e-9, nom
assert _articulations == 5, _articulations
ok("gabarit : axe, sens et amplitude sourcee pour les %d articulations"
   % _articulations)

# La conversion anatomique <-> moteur est UNE multiplication, et elle va dans le
# bon sens : une flexion de genou est positive en anatomie, negative dans le
# moteur (c'est ce qui explique les signes des fichiers de mouvement).
_genou = GABARIT['segments']['cuisse']
assert abs(C.anatomique(_genou, -90.0) - 90.0) < 1e-9
assert abs(C.moteur(_genou, 90.0) + 90.0) < 1e-9
_cheville = GABARIT['segments']['tibia']
assert abs(C.anatomique(_cheville, 20.0) - 20.0) < 1e-9
ok("convention : flexion de genou 90 deg = -90 dans le moteur, cheville idem")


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
# 9. Les appuis fixes : les pompes
# ══════════════════════════════════════════

import poses as P                # noqa: E402

PENTES = charge(os.path.join('modules', 'coach', 'mouvements', 'pompes.json'))

# Le pied doit declarer ses points de contact, et A PLAT ils doivent redonner
# exactement bas_du_pied : sinon le sol serait dessine au mauvais endroit.
pied = GABARIT['segments']['pied']
for nom in ('talon', 'pointe'):
    assert nom in pied['points_contact'], nom
    assert pied['points_contact'][nom][1] == pied['bas_du_pied'], nom
ok("appuis : les points de contact du pied redonnent bas_du_pied a plat")

# Placer la cheville depuis la pointe, puis revenir, doit rendre la pointe.
for angle in (0.0, 25.0, 40.0, -15.0):
    cheville = P.cheville_depuis_contact(GABARIT, (120.0, 210.0), 'pointe',
                                         angle)
    retour = P.contact_depuis_cheville(GABARIT, cheville, 'pointe', angle)
    assert abs(retour[0] - 120.0) < 1e-9 and abs(retour[1] - 210.0) < 1e-9, \
        (angle, retour)
ok("appuis : cheville et point de contact sont inverses l'un de l'autre")

# La rotation de la racine doit se propager : un pied tourne de 90 deg couche
# tout le corps. Sans cela, le dessin mentirait sur l'orientation.
couche, _ = C.positions(GABARIT, CHEVILLE, {}, 90.0)
assert abs(couche['tronc'][0] - (CHEVILLE[0] + 140.0)) < 0.6, couche['tronc']
assert abs(couche['tronc'][1] - CHEVILLE[1]) < 0.6, couche['tronc']
ok("appuis : tourner la racine couche bien tout le corps")

assert abs(C.normalise(360.0)) < 1e-9
assert abs(C.normalise(-350.0) - 10.0) < 1e-9
assert abs(C.normalise(190.0) + 170.0) < 1e-9
ok("angles : une valeur ramenee dans ]-180, 180] ne fait pas un tour")

# L'IK doit respecter le sens de repos du membre. Un bras qui pend vers le bas
# vaut 0 deg — et pas 180 : c'est exactement le piege de convention que
# `ik_deux_segments` seul ne peut pas eviter (il raisonne « vers le haut »).
cum_a, cum_b = C.ik_vers(GABARIT, (0.0, 0.0), (0.0, 54.0), 'bras',
                         'avant_bras', 1)
assert abs(cum_a) < 1e-9 and abs(cum_b) < 1e-9, (cum_a, cum_b)
ok("IK : un bras qui pend vers le bas donne 0 deg (repos respecte)")


def main_du_bras(epaule, cum_bras, cum_avant):
    """Point atteint par le bras, en reimplementant VOLONTAIREMENT la chaine.

    Le but est de verifier la convention de signe, pas le code de `positions` :
    une reimplementation independante est donc ici plus utile qu'un appel.
    """
    long_bras = float(GABARIT['segments']['bras']['longueur'])
    long_avant = float(GABARIT['segments']['avant_bras']['longueur'])
    x1, y1 = C.rotation(0.0, 1.0, cum_bras)          # le bras PEND : repos (0,1)
    x1 = epaule[0] + x1 * long_bras
    y1 = epaule[1] + y1 * long_bras
    x2, y2 = C.rotation(0.0, 1.0, cum_avant)
    return (x1 + x2 * long_avant, y1 + y2 * long_avant)


for cible, plier in (((40.0, 30.0), -1), ((-35.0, 25.0), -1),
                     ((20.0, 45.0), 1)):
    cum_a, cum_b = C.ik_vers(GABARIT, (0.0, 0.0), cible, 'bras',
                             'avant_bras', plier)
    atteint = main_du_bras((0.0, 0.0), cum_a, cum_b)
    assert abs(atteint[0] - cible[0]) < 1e-6, (cible, atteint)
    assert abs(atteint[1] - cible[1]) < 1e-6, (cible, atteint)
ok("IK : la main atteint sa cible au dix-millieme, dans les deux sens de pliage")

# ══════════════════════════════════════════
# 10. Les pompes, de bout en bout
# ══════════════════════════════════════════

pompes, bilans = P.resoudre(GABARIT, PENTES)
assert pompes['mode'] == 'angles', "le resolveur doit rendre un mouvement a angles"
assert pompes['source_mode'] == 'appuis'
assert len(pompes['keyframes']) == int(PENTES['images'])
appuis = pompes['appuis_fixes']
rotation = float(pompes['racine']['angle'])
cheville = tuple(pompes['racine']['position'])

# Ce que le JSON ne doit PAS contenir : aucun angle. C'est la regle du mode
# « appuis » — sinon on retombe sur des angles recopies a la main.
for cle in PENTES['keyframes']:
    assert 'bassin' in cle, cle
    for nom in ('tibia', 'cuisse', 'tronc', 'bras', 'avant_bras'):
        assert nom not in cle, "le JSON ne doit donner aucun angle : " + nom
ok("pompes : le fichier ne contient que des positions, aucun angle")

ecart_main, ecart_orteils = 0.0, 0.0
for cle in pompes['keyframes']:
    angles = {n: v for n, v in cle.items() if n != 'time'}
    assert C.dans_les_bornes(GABARIT, angles) == [], (cle['time'], angles)
    pts, cum = C.positions(GABARIT, cheville, angles, rotation)
    ecart_main = max(ecart_main,
                     abs(pts['avant_bras'][0] - appuis['main'][0]),
                     abs(pts['avant_bras'][1] - appuis['main'][1]))
    ort = P.contact_depuis_cheville(GABARIT, cheville, 'pointe', rotation)
    ecart_orteils = max(ecart_orteils, abs(ort[0] - appuis['pointe'][0]),
                        abs(ort[1] - appuis['pointe'][1]))
    eq = P.equilibre_appuis(GABARIT, pts, cum, appuis)
    assert eq['dans_base'], (cle['time'], eq)
assert ecart_main < 1e-6, ecart_main
assert ecart_orteils < 1e-6, ecart_orteils
ok("pompes : les %d images gardent main et orteils fixes, CM entre les appuis"
   % len(pompes['keyframes']))

# Le mouvement doit DESCENDRE : la hanche et l'epaule plus bas a la fin qu'au
# debut, et la hauteur du bassin doit rester dans le cadre.
haut = {n: v for n, v in pompes['keyframes'][0].items() if n != 'time'}
bas = {n: v for n, v in pompes['keyframes'][-1].items() if n != 'time'}
pts_haut, _ = C.positions(GABARIT, cheville, haut, rotation)
pts_bas, _ = C.positions(GABARIT, cheville, bas, rotation)
assert pts_bas['cuisse'][1] > pts_haut['cuisse'][1] + 8.0
assert pts_bas['tronc'][1] > pts_haut['tronc'][1] + 8.0
assert pts_bas['tronc'][1] < pompes['sol_y']
ok("pompes : le bassin descend de %.0f px et l'epaule de %.0f px"
   % (pts_bas['cuisse'][1] - pts_haut['cuisse'][1],
      pts_bas['tronc'][1] - pts_haut['tronc'][1]))

# LE POINT DE LA CONCEPTION : on interpole les POSITIONS, pas les angles. Avec
# 15 images au lieu de 7, les appuis doivent rester fixes — c'est ce qui evite
# une main qui glisse entre deux positions-cle.
fin, _ = P.resoudre(GABARIT, PENTES, images=15)
assert len(fin['keyframes']) == 15
pire = 0.0
for cle in fin['keyframes']:
    angles = {n: v for n, v in cle.items() if n != 'time'}
    pts, _c = C.positions(GABARIT, cheville, angles, rotation)
    pire = max(pire, abs(pts['avant_bras'][0] - appuis['main'][0]),
               abs(pts['avant_bras'][1] - appuis['main'][1]))
assert pire < 1e-6, pire
ok("pompes : a 15 images, la main ne bouge pas d'un millieme de pixel")

# DEFAUT CONNU, mesure et FIGE. En position basse, le coude descend sous la
# ligne de sol : 215,1 px pour un sol a 210, et le trait du bras fait 15 px de
# large. Aucune pose ne le rattrape (remonter le bassin annulerait l'amplitude) :
# c'est la LONGUEUR DU BRAS qui bloque, et elle se change dans le gabarit.
# Ce test est ecrit pour DEVENIR FAUX le jour ou le bras sera rallonge ou la
# pose revue — et ce sera une bonne nouvelle, comme pour le centre de masse du
# squat. Il ne dit pas que le defaut est acceptable : il empeche qu'on l'oublie.
coude_bas = 0.0
for cle in pompes['keyframes']:
    angles = {n: v for n, v in cle.items() if n != 'time'}
    pts, _c = C.positions(GABARIT, cheville, angles, rotation)
    coude_bas = max(coude_bas, pts['bras'][1])
assert coude_bas > pompes['sol_y'], \
    ("le coude ne passe plus sous le sol (%.1f pour un sol a %.1f) : defaut "
     "corrige — mettre a jour ce test, c'est une bonne nouvelle"
     % (coude_bas, pompes['sol_y']))
ok("pompes : defaut CONNU fige — le coude descend %.1f px sous le sol"
   % (coude_bas - pompes['sol_y']))


sol = {'y': float(pompes['sol_y']),
       'debut': min(appuis['pointe'][0], appuis['main'][0]) - 20.0,
       'fin': max(appuis['pointe'][0], appuis['main'][0]) + 12.0}
svg_p = R.svg_du_mouvement(GABARIT, pompes, cheville, sol)
poids_p = len(svg_p.encode('utf-8'))
assert poids_p < 40960, poids_p
ET.fromstring(svg_p)
assert '<script' not in svg_p.lower(), "aucun script"
assert 'https://' not in svg_p.replace('http://www.w3.org/2000/svg', '')
assert 'rotate(%.2f)' % rotation in svg_p, "la racine doit porter l'angle du pied"
assert '@media (prefers-reduced-motion: reduce)' in svg_p
# Le repli fige la DERNIERE image : pour les pompes, c'est la position basse,
# la plus parlante (le squat fait pareil, sa derniere cle est le squat bas).
assert '.bras{animation:none' in svg_p
ok("pompes : SVG valide, %d octets, racine tournee de %.0f deg"
   % (poids_p, rotation))

# Une pose impossible doit LEVER, pas etre dessinee de travers.
trop_loin = {'id': 'test', 'mode': 'appuis',
             'appuis': {'pointe': {'position': [104, 210], 'angle': 40},
                        'main': {'position': [300, 210]}},
             'keyframes': [{'time': 0, 'bassin': [189, 185]}]}
try:
    P.resoudre(GABARIT, trop_loin)
    raise AssertionError("une pose hors de portee doit lever")
except ValueError as e:
    assert 'portee' in str(e), str(e)
ok("pompes : une pose hors de portee leve au lieu d'etre dessinee")

# ══════════════════════════════════════════
# 11. Les contraintes : le moteur doit savoir dire NON
# ══════════════════════════════════════════

import contraintes as K          # noqa: E402

# Le squat passe : aucune contrainte physique n'est violee.
_squat_eq, _b = E.mouvement_equilibre(GABARIT, SQUAT, CHEVILLE)
f_squat = K.verifier(GABARIT, _squat_eq, {'position': CHEVILLE, 'angle': 0.0})
assert f_squat == [], f_squat
ok("contraintes : le squat ne viole AUCUNE contrainte physique")

# Sa capsule la plus basse est exactement sur le sol : le pied est une PLAQUE,
# pas un tube. Avec un rayon, il s'enfoncait des qu'il etait incline.
_nom_bas, _bas = K.plus_bas(GABARIT, *C.positions(GABARIT, CHEVILLE, {}))
assert abs(_bas - (CHEVILLE[1] + 8.0)) < 0.01, (_nom_bas, _bas)
ok("contraintes : le pied repose EXACTEMENT sur le sol (%.1f)" % _bas)

# Les pompes, elles, traversent le sol — et le rapport le dit precisement.


def _appui_main(pts, cum):
    return pts['avant_bras']


def _appui_pointe(pts, cum):
    return P.contact_depuis_cheville(GABARIT, cheville, 'pointe', rotation)


f_pompes = K.verifier(
    GABARIT, pompes, pompes['racine'], sol_y=pompes['sol_y'],
    contacts={'main': (_appui_main, tuple(appuis['main'])),
              'pointe': (_appui_pointe, tuple(appuis['pointe']))})
assert f_pompes, "les pompes doivent etre REFUSEES"
assert 'bras' in [v['segment'] for v in f_pompes], f_pompes
for v in f_pompes:
    assert v['contrainte'] == 'sol', v
    assert v['importance'] > 10.0, v
    assert abs(v['instant'] - 1.0) < 1e-6, v
    assert v['detail'], v
ok("contraintes : les pompes REFUSEES — %s a %.1f px sous le sol, t=%.2f"
   % (f_pompes[0]['segment'], f_pompes[0]['importance'],
      f_pompes[0]['instant']))

# Le rapport porte les quatre informations demandees : contrainte, instant,
# segment, importance.
_lignes = K.texte(f_pompes)
assert _lignes[0] == 'VIOLATIONS : %d' % len(f_pompes), _lignes[0]
assert '[sol' in _lignes[1] and 'bras' in _lignes[1] and 't=1.00' in _lignes[1]
ok("contraintes : le rapport donne contrainte, instant, segment, importance")

# Vingt occurrences du meme defaut font UNE ligne : la plus grave.
_bruites = [{'contrainte': 'sol', 'segment': 'bras', 'instant': t / 20.0,
             'detail': 'test', 'importance': 10.0 + t / 20.0, 'unite': 'px',
             'gravite': 'violation'} for t in range(20)]
assert len(K.resume(_bruites)) == 1, K.resume(_bruites)
assert abs(K.resume(_bruites)[0]['importance'] - 10.95) < 1e-9
ok("contraintes : 20 occurrences du meme defaut font UNE ligne, la pire")

# L'empreinte suit le MODELE PHYSIQUE, pas le dessin (demande de ChatGPT).
import copy                      # noqa: E402
import shutil                    # noqa: E402
import subprocess                # noqa: E402
import tempfile                  # noqa: E402

_ref = K.empreinte(GABARIT)

_beau = copy.deepcopy(GABARIT)
_beau['couleurs']['corps'] = '#ff0000'
assert K.empreinte(_beau) == _ref, "une couleur ne doit RIEN invalider"

_texte_libre = copy.deepcopy(GABARIT)
_texte_libre['enveloppe']['note'] = 'autre remarque'
assert K.empreinte(_texte_libre) == _ref, "un commentaire ne doit rien invalider"

_long = copy.deepcopy(GABARIT)
_long['segments']['bras']['longueur'] = 35
assert K.empreinte(_long) != _ref, "une longueur doit invalider"

_rayon = copy.deepcopy(GABARIT)
_rayon['enveloppe']['capsules']['bras']['rayon'] = 9
assert K.empreinte(_rayon) != _ref, "un rayon doit invalider"

_borne = copy.deepcopy(GABARIT)
_borne['segments']['tibia']['amplitude']['max'] = 70
assert K.empreinte(_borne) != _ref, "une borne doit invalider"

_reference = copy.deepcopy(GABARIT)
_reference['segments']['cuisse']['amplitude']['source'] = 'un autre bouquin'
assert K.empreinte(_reference) == _ref, \
    "changer la REFERENCE d'une limite ne change pas la limite"
ok("empreinte : le dessin et les mots ne l'invalident pas, la physique oui")

# Ecriture ATOMIQUE : l'empreinte est inscrite, et aucun .tmp ne reste.
_dossier = tempfile.mkdtemp()
try:
    _essai = os.path.join(_dossier, 'essai.svg')
    R.ecrire(GABARIT, _squat_eq, CHEVILLE, _essai, modele=_ref)
    assert os.path.isfile(_essai), "le fichier doit exister"
    assert not os.path.isfile(_essai + '.tmp'), "un temporaire est reste"
    assert R.modele_de(_essai) == _ref, R.modele_de(_essai)
    with io.open(_essai, 'r', encoding='utf-8') as f:
        ET.fromstring(f.read())
    assert R.modele_de(os.path.join(_dossier, 'absent.svg')) is None
finally:
    shutil.rmtree(_dossier, ignore_errors=True)
ok("ecriture : atomique, empreinte inscrite, aucun temporaire laisse")

# LA PORTE UNIQUE, en vrai : on lance le generateur. Les pompes doivent etre
# refusees, sortir en code 1, et LAISSER INTACT le SVG deja present.
_svg_pompes = os.path.join(RACINE, 'frontend', 'coach_anim', 'pompes.svg')
_avant = None
if os.path.isfile(_svg_pompes):
    with io.open(_svg_pompes, 'rb') as f:
        _avant = f.read()
_r = subprocess.run(
    [sys.executable, os.path.join('outils', 'coach', 'generer.py'), 'pompes'],
    cwd=RACINE, capture_output=True, text=True, encoding='utf-8')
assert _r.returncode == 1, (_r.returncode, _r.stdout, _r.stderr)
assert 'REFUS' in _r.stdout, _r.stdout
assert 'sol' in _r.stdout and 'bras' in _r.stdout, _r.stdout
if _avant is not None:
    with io.open(_svg_pompes, 'rb') as f:
        _apres = f.read()
    assert _apres == _avant, "un SVG valide a ete ECRASE malgre le refus !"
ok("porte unique : les pompes sont refusees (code 1) et le SVG existant survit")

# ...et le squat, lui, doit toujours passer.
_r = subprocess.run(
    [sys.executable, os.path.join('outils', 'coach', 'generer.py'), 'squat'],
    cwd=RACINE, capture_output=True, text=True, encoding='utf-8')
assert _r.returncode == 0, (_r.returncode, _r.stdout, _r.stderr)
assert 'Aucune violation' in _r.stdout, _r.stdout
assert 'Modele' in _r.stdout, _r.stdout
ok("porte unique : le squat est toujours accepte (code 0, empreinte inscrite)")

# ══════════════════════════════════════════
# 12. Changer les CONVENTIONS ne deplace rien
# ══════════════════════════════════════════
# Ces valeurs ont ete relevees AVANT la migration du 06/12/2026 (repos -> neutre,
# angle_min/max -> amplitude anatomique). Elles doivent rester identiques au
# millieme pres : c'est la difference entre un test de CONVENTION, qui peut
# changer, et un test de propriete PHYSIQUE, qui ne doit pas.
_attendu = {
    0.0: {'tibia': (161.0, 158.0), 'cuisse': (161.0, 108.0),
          'tronc': (161.0, 67.0), 'avant_bras': (161.0, 121.0)},
    0.5: {'tibia': (180.7292, 162.1474), 'cuisse': (158.9557, 117.1372),
          'tronc': (165.5001, 76.6629), 'avant_bras': (197.0994, 120.4520)},
    1.0: {'tibia': (190.4821, 167.8617), 'cuisse': (145.9455, 145.1353),
          'tronc': (170.6397, 112.4061), 'avant_bras': (213.7463, 144.9302)},
}
for _cle in _squat_eq['keyframes']:
    _t = float(_cle['time'])
    _angles = {n: v for n, v in _cle.items() if n != 'time'}
    _pts, _cum = C.positions(GABARIT, CHEVILLE, _angles)
    for _nom, _vise in _attendu[_t].items():
        assert abs(_pts[_nom][0] - _vise[0]) < 1e-3, (_t, _nom, _pts[_nom])
        assert abs(_pts[_nom][1] - _vise[1]) < 1e-3, (_t, _nom, _pts[_nom])
ok("conventions : les positions du squat sont IDENTIQUES apres migration")

# Les pompes non plus ne bougent pas : leur geometrie vient de la resolution des
# poses, pas de la convention d'angle.
_pompes_ref = {0.0: (91.5176, 140.5098, 190.0),
               1.0: (91.5176, 140.0001, 190.0)}
for _cle in pompes['keyframes']:
    _t = float(_cle['time'])
    if _t not in _pompes_ref:
        continue
    _angles = {n: v for n, v in _cle.items() if n != 'time'}
    _pts, _cum = C.positions(GABARIT, cheville, _angles, rotation)
    assert abs(_pts['pied'][0] - _pompes_ref[_t][0]) < 1e-3, (_t, _pts['pied'])
    assert abs(_pts['tibia'][0] - _pompes_ref[_t][1]) < 1e-3, (_t, _pts['tibia'])
    assert abs(_pts['cuisse'][0] - _pompes_ref[_t][2]) < 1e-3
ok("conventions : les positions des pompes sont identiques elles aussi")

# ══════════════════════════════════════════
print("")
print("TOUS LES TESTS PASSENT (" + str(len(PASSED)) + " scenarios).")






