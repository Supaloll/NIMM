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


def positions(gabarit, cheville, angles, rotation_racine=0.0):
    """Points de toutes les articulations, et angles cumules.

    gabarit  : contenu de gabarit.json
    cheville : (x, y) du contact fixe
    angles   : {nom_segment: angle en degres}
    rotation_racine : orientation du PIED en degres (0 = a plat). Sert au mode
               « appuis » : en pompe, le pied est pose sur sa pointe, donc
               tourne. La rotation se propage dans toute la chaine, puisque
               chaque angle est mesure dans le repere de son parent.

    Rend (points, cumuls) :
      points  : {nom: (x, y)} — pour 'pied' c'est la cheville, pour 'tibia' le
                genou, pour 'cuisse' la hanche, pour 'tronc' l'epaule, etc.
      cumuls  : {nom: angle absolu par rapport au vertical du monde}
    """
    segments = gabarit['segments']
    points = {'pied': (float(cheville[0]), float(cheville[1]))}
    cumuls = {'pied': float(rotation_racine)}


    def pose(nom, parent):
        seg = segments[nom]
        cumuls[nom] = cumuls[parent] + float(angles.get(nom, 0.0))
        rx, ry = seg['neutre']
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
    rx, ry = seg['neutre']
    dx, dy = rotation(rx, ry, cumuls[nom])
    long = float(seg.get('longueur', 0.0))
    x, y = points[nom]
    return (x + dx * long, y + dy * long)


def bornes(seg):
    """Les bornes de l'angle MOTEUR, deduites de l'amplitude ANATOMIQUE.

    L'amplitude est donnee en degres **anatomiques**, signes autour de la
    position neutre : flexion positive, extension negative. Le moteur, lui,
    tourne dans un sens qui depend du membre, d'ou `sens` (+1 ou -1) : c'est la
    seule conversion, et elle vit ici, a un seul endroit.

    Rend (min, max), ou (None, None) si l'articulation n'a pas d'amplitude
    declaree (le pied et la tete, par exemple : ce ne sont pas des articulations).
    """
    amplitude = seg.get('amplitude')
    if not amplitude:
        return (None, None)
    sens = float(seg.get('sens', 1))
    a = float(amplitude['min']) * sens
    b = float(amplitude['max']) * sens
    return (min(a, b), max(a, b))


def anatomique(seg, angle_moteur):
    """L'angle ANATOMIQUE (flexion positive) correspondant a un angle moteur."""
    return float(seg.get('sens', 1)) * float(angle_moteur)


def moteur(seg, angle_anatomique):
    """L'angle MOTEUR correspondant a un angle anatomique. Une multiplication."""
    return float(seg.get('sens', 1)) * float(angle_anatomique)


def dans_les_bornes(gabarit, angles):
    """Rend la liste des articulations hors limites (vide si tout va bien).

    Le message donne les DEUX lectures : l'angle moteur (celui du fichier de
    mouvement) et l'angle anatomique (celui qu'un humain comprend). Sans les
    deux, on ne sait jamais de quoi on parle.
    """
    fautes = []
    for nom, valeur in (angles or {}).items():
        seg = gabarit['segments'].get(nom)
        if not seg:
            fautes.append('%s : articulation inconnue' % nom)
            continue
        mini, maxi = bornes(seg)
        if mini is not None and valeur < mini:
            fautes.append(
                '%s = %.1f < min moteur %.1f  (soit %.1f deg d amplitude '
                'anatomique, minimum %.1f)'
                % (nom, valeur, mini, anatomique(seg, valeur),
                   seg['amplitude']['min']))
        if maxi is not None and valeur > maxi:
            fautes.append(
                '%s = %.1f > max moteur %.1f  (soit %.1f deg d amplitude '
                'anatomique, maximum %.1f)'
                % (nom, valeur, maxi, anatomique(seg, valeur),
                   seg['amplitude']['max']))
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
            # Le pied : centre a mi-longueur depuis le talon, en suivant
            # l'ORIENTATION du pied. A plat (0 deg), cela redonne exactement
            # `longueur*0.5 - cheville_depuis_talon` en x et la cheville en y.
            pied = gabarit['segments']['pied']
            dx, dy = rotation(float(pied['longueur']) * 0.5
                              - float(pied['cheville_depuis_talon']),
                              0.0, cumuls.get(nom, 0.0))
            cx = points['pied'][0] + dx
            cy = points['pied'][1] + dy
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


def normalise(angle):
    """Ramene un angle dans ]-180, 180].

    Indispensable pour l'animation : passer de 350 deg a 10 deg ferait faire un
    tour complet au membre en CSS, alors que le mouvement est de 20 deg.
    """
    a = (float(angle) + 180.0) % 360.0 - 180.0
    if a <= -180.0 + 1e-9:
        a += 360.0
    return a


def ik_vers(gabarit, racine, cible, nom_a, nom_b, plier_vers=1):
    """IK qui respecte le vecteur de REPOS de chaque segment.

    `ik_deux_segments` raisonne pour des segments qui pointent vers le HAUT au
    repos (tibia, cuisse) : son angle 0 veut dire « tout droit vers le haut ».
    Le bras, lui, PEND (repos (0,+1)) : son angle 0 veut dire « vers le bas ».
    Il y a donc 180 deg d'ecart entre les deux conventions, et c'est le genre
    d'ecart qui produit un bras a l'envers pendant six mois sans qu'on sache
    pourquoi. La conversion vit ICI, a un seul endroit.

    Rend (cumul_a, cumul_b) : angles ABSOLUS normalises, dans la convention de
    chaque segment — ceux que `positions()` attend comme cumuls.
    """
    seg = gabarit['segments']
    long_a = float(seg[nom_a].get('longueur', 0.0))
    long_b = float(seg[nom_b].get('longueur', 0.0))
    a, b = ik_deux_segments(racine, cible, long_a, long_b, plier_vers)
    bas_a = list(seg[nom_a]['neutre']) == [0, 1]
    bas_b = list(seg[nom_b]['neutre']) == [0, 1]
    cumul_a = normalise(a + (180.0 if bas_a else 0.0))
    cumul_b = normalise(a + b + (180.0 if bas_b else 0.0))
    return cumul_a, cumul_b

