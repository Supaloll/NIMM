# -*- coding: utf-8 -*-
"""Cinematique du mannequin : directe (FK) et inverse (IK a deux segments).

CONVENTION (figee le 06/12/2026, voir docs/coach_mannequin.md §5)
  - repere SVG : x vers la droite, y vers le BAS ;
  - angle en degres, positif = sens HORAIRE a l'ecran ;
  - l'angle d'un segment est mesure dans le repere de son PARENT, donc les
    angles se cumulent le long de la chaine ;
  - chaque segment a un vecteur de REPOS (`repos` dans le gabarit) : la direction
    dans laquelle il pointe quand son angle vaut 0. Le tibia monte (0,-1), le
    bras pend (0,+1). C'est ce detail qui manquait dans la maquette et qui
    rendait les signes incomprehensibles.

POURQUOI ON PART DE LA CHEVILLE
La cheville est le point de contact fixe. En construisant la chaine DEPUIS ce
point, le pied ne peut pas glisser : c'est une propriete de la construction, pas
une correction apres coup. L'IK ne servira que pour les exercices a plusieurs
appuis (les pompes : deux mains ET deux pieds).
"""

import math

# Chaine principale, de la racine vers la tete.
CHAINE = ('tibia', 'cuisse', 'tronc', 'cou', 'tete')
# Membres greffes sur le tronc.
GREFFES = (('bras', 'tronc'), ('avant_bras', 'bras'))


def rotation(dx, dy, angle_deg):
    """Fait tourner un vecteur. Angle positif = horaire (repere SVG)."""
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return (dx * c - dy * s, dx * s + dy * c)


def positions(gabarit, cheville, angles):
    """Points de toutes les articulations, et angles cumules.

    gabarit  : contenu de gabarit.json
    cheville : (x, y) du contact fixe
    angles   : {nom_segment: angle en degres}

    Rend (points, cumuls) :
      points  : {nom: (x, y)} — pour 'pied' c'est la cheville, pour 'tibia' le
                genou, pour 'cuisse' la hanche, pour 'tronc' l'epaule, etc.
      cumuls  : {nom: angle absolu par rapport au vertical du monde}
    """
    segments = gabarit['segments']
    points = {'pied': (float(cheville[0]), float(cheville[1]))}
    cumuls = {'pied': 0.0}

    def pose(nom, parent):
        seg = segments[nom]
        cumuls[nom] = cumuls[parent] + float(angles.get(nom, 0.0))
        rx, ry = seg['repos']
        dx, dy = rotation(rx, ry, cumuls[nom])
        px, py = points[parent]
        long = float(seg.get('longueur', 0.0))
        points[nom] = (px + dx * long, py + dy * long)

    for nom in CHAINE:
        pose(nom, segments[nom]['parent'])
    for nom, parent in GREFFES:
        pose(nom, parent)

    return points, cumuls


def point_du_bout(gabarit, points, cumuls, nom):
    """Extremite distale d'un segment (le bout des orteils, la main...).

    `points[nom]` est l'articulation PROXIMALE ; ceci ajoute la longueur.
    """
    seg = gabarit['segments'][nom]
    rx, ry = seg['repos']
    dx, dy = rotation(rx, ry, cumuls[nom])
    long = float(seg.get('longueur', 0.0))
    x, y = points[nom]
    return (x + dx * long, y + dy * long)


def dans_les_bornes(gabarit, angles):
    """Rend la liste des articulations hors limites (vide si tout va bien)."""
    fautes = []
    for nom, valeur in (angles or {}).items():
        seg = gabarit['segments'].get(nom)
        if not seg:
            fautes.append('%s : articulation inconnue' % nom)
            continue
        mini, maxi = seg.get('angle_min'), seg.get('angle_max')
        if mini is not None and valeur < mini:
            fautes.append('%s = %.1f < min %.1f' % (nom, valeur, mini))
        if maxi is not None and valeur > maxi:
            fautes.append('%s = %.1f > max %.1f' % (nom, valeur, maxi))
    return fautes


def centre_de_masse(gabarit, points, cumuls):
    """Centre de masse du corps : un barycentre des segments.

    Chaque segment porte une `masse` (la somme vaut 1 : ce sont des fractions de
    la masse corporelle) et un `centre` (la fraction de sa longueur ou se trouve
    son propre centre de masse). Additionner ces points ponderes donne le centre
    de gravite du bonhomme — c'est le chiffre qui decide s'il tient debout.

    Les valeurs viennent des tables anthropometriques classiques (Dempster,
    reprises par Winter) : tronc ~50 %, cuisses 20 %, tibias 9 %, tete 8 %.
    """
    segments = gabarit['segments']
    total, sx, sy = 0.0, 0.0, 0.0
    for nom, seg in segments.items():
        masse = float(seg.get('masse', 0.0))
        if masse <= 0:
            continue
        parent = seg.get('parent')
        if parent is None:
            # Le pied : centre a mi-longueur, a hauteur de la cheville.
            pied = gabarit['segments']['pied']
            cx = points['pied'][0] - float(pied['cheville_depuis_talon']) \
                + float(pied['longueur']) * 0.5
            cy = points['pied'][1]
        else:
            x0, y0 = points[parent]
            x1, y1 = points[nom]
            f = float(seg.get('centre', 0.5))
            cx = x0 + f * (x1 - x0)
            cy = y0 + f * (y1 - y0)
        sx += masse * cx
        sy += masse * cy
        total += masse
    if total <= 0:
        return (points['pied'][0], points['pied'][1])
    return (sx / total, sy / total)


def equilibre(gabarit, points, cumuls, cheville):
    """Le centre de masse tombe-t-il au-dessus du pied ?

    En 2D, la base de sustentation est le segment talon-pointe. Un centre de
    masse en arriere du talon fait basculer le corps en arriere : c'est
    exactement ce qu'on voit sur une position de squat mal construite.
    """
    cx, cy = centre_de_masse(gabarit, points, cumuls)
    pied = gabarit['segments']['pied']
    talon = float(cheville[0]) - float(pied.get('cheville_depuis_talon', 11))
    pointe = talon + float(pied.get('longueur', 41))
    return {
        'cm': (cx, cy),
        'talon': talon,
        'pointe': pointe,
        'marge_arriere': cx - talon,
        'marge_avant': pointe - cx,
        'equilibre': talon <= cx <= pointe,
    }


def ik_deux_segments(racine, cible, longueur_a, longueur_b, plier_vers=1):
    """Cinematique inverse pour un membre a deux segments.

    Sert quand une extremite doit atteindre un point precis (les mains au sol
    dans une pompe). Resolution analytique par la loi des cosinus : pas
    d'optimisation, donc un resultat reproductible et verifiable.

    Rend (angle_a, angle_b) en degres, dans la convention du projet — ou leve
    ValueError si la cible est hors de portee, ce qui doit etre DIT et non
    contourne en allongeant un segment.
    """
    x0, y0 = racine
    x1, y1 = cible
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)
    if distance > longueur_a + longueur_b + 1e-9:
        raise ValueError(
            'cible hors de portee : %.1f px demandes, %.1f px possibles'
            % (distance, longueur_a + longueur_b))
    if distance < abs(longueur_a - longueur_b) - 1e-9:
        raise ValueError('cible trop proche : le membre ne peut pas se replier')

    # Angle du segment A par rapport a la verticale du monde, vers la cible.
    vers_cible = math.degrees(math.atan2(dx, -dy))   # 0 = tout droit vers le haut
    cos_a = (longueur_a ** 2 + distance ** 2 - longueur_b ** 2) / (
        2 * longueur_a * distance)
    ecart = math.degrees(math.acos(max(-1.0, min(1.0, cos_a))))
    angle_a = vers_cible - plier_vers * ecart

    # Angle relatif du segment B (loi des cosinus dans le triangle).
    cos_b = (longueur_a ** 2 + longueur_b ** 2 - distance ** 2) / (
        2 * longueur_a * longueur_b)
    angle_b = plier_vers * (180.0 - math.degrees(
        math.acos(max(-1.0, min(1.0, cos_b)))))
    return angle_a, angle_b
