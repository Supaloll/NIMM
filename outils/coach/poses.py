# -*- coding: utf-8 -*-
"""Poses a appuis fixes : le corps est pose, les membres sont resolus par IK.

POURQUOI CE MODULE EXISTE
Le squat se decrit encore par des angles — heritage de la maquette de ChatGPT.
Une pompe ne PEUT pas se decrire ainsi : les mains et les orteils sont fixes au
sol, et ce qui commande le pliage des coudes, c'est la HAUTEUR du corps. Ecrire
cela en angles obligerait a recalculer a la main, image par image, l'angle du
coude qui garde la main au sol : exactement le travail que le moteur doit faire.

LE MODELE (docs/coach_mannequin.md, section 6)
  - les appuis declares sont FIXES : la pointe du pied, la main ;
  - le BASSIN est le parametre du mouvement : on donne sa position ;
  - le tronc est donne en orientation absolue ;
  - la jambe est resolue par IK depuis la cheville jusqu'au bassin ;
  - le bras est resolu par IK depuis l'epaule jusqu'a la main ;
  - si la pose est impossible, on LEVE : on n'allonge jamais un segment, et on
    ne deplace jamais un appui pour « faire passer » le dessin.

CE QUE CE MODULE NE FAIT PAS
Il ne dessine rien (c'est rendu_svg.py) et il ne cherche pas l'equilibre au sens
d'equilibrage.py, qui ne connait qu'un appui au sol : ici, la base d'appui est
le SEGMENT entre les deux appuis declares.
"""

import cinematique as C


# ══════════════════════════════════════════
# 1. LE PIED POSE SUR UN POINT PRECIS
# ══════════════════════════════════════════

def point_contact(gabarit, nom='pointe'):
    """Coin bas du dessin du pied, en repere LOCAL (origine = la cheville)."""
    pied = gabarit['segments']['pied']
    points = pied.get('points_contact') or {}
    if nom not in points:
        raise KeyError('contact de pied inconnu : ' + str(nom))
    return points[nom]


def cheville_depuis_contact(gabarit, contact, nom_contact, angle_pied):
    """Position de la cheville quand ce point du pied est pose au sol.

    Exemple : pointe en (105, 210) et pied incline de 30 deg -> la cheville est
    au-dessus et en arriere de la pointe. C'est la position reelle d'un pied en
    extension dans une pompe, et c'est ce qui evite le defaut n° 1 de la
    maquette (un pied qui flotte a 3 px au-dessus du sol).
    """
    lx, ly = point_contact(gabarit, nom_contact)
    dx, dy = C.rotation(float(lx), float(ly), float(angle_pied))
    return (float(contact[0]) - dx, float(contact[1]) - dy)


def contact_depuis_cheville(gabarit, cheville, nom_contact, angle_pied):
    """Position d'un point de contact du pied, vue depuis la cheville.

    C'est l'inverse exact de `cheville_depuis_contact` : sert a VERIFIER que
    l'appui n'a pas bouge, et pas seulement a le placer.
    """
    lx, ly = point_contact(gabarit, nom_contact)
    dx, dy = C.rotation(float(lx), float(ly), float(angle_pied))
    return (float(cheville[0]) + dx, float(cheville[1]) + dy)


def contact_le_plus_bas(gabarit, cheville, angle_pied):
    """y du point du pied le plus bas : c'est la ligne du sol, vue du dessin."""
    pied = gabarit['segments']['pied']
    bas = None
    for nom in (pied.get('points_contact') or {}):
        lx, ly = point_contact(gabarit, nom)
        dx, dy = C.rotation(float(lx), float(ly), float(angle_pied))
        y = float(cheville[1]) + dy
        bas = y if bas is None else max(bas, y)
    return bas


# ══════════════════════════════════════════
# 2. UNE POSE : LE BASSIN COMMANDE, LES MEMBRES SUIVENT
# ══════════════════════════════════════════

def depuis_bassin(gabarit, bassin, tronc_monde, cheville, angle_pied, main,
                  plier_genou=-1, plier_coude=1):
    """Angles de tous les segments pour une pose a appuis fixes.

    Entrees :
      bassin      : (x, y) de la HANCHE (le point `cuisse` du squelette) ;
      tronc_monde : orientation absolue du tronc, en degres (0 = buste droit
                    vers le haut, positif = le buste part vers l'avant) ;
      cheville    : (x, y) deduite de l'appui du pied ;
      angle_pied  : orientation du pied (0 = a plat, positif = pointe en bas) ;
      main        : (x, y) de la main, fixe.

    Rend (angles, details). Leve ValueError si la pose est impossible : c'est le
    generateur qui doit le dire, pas le dessin qui doit le cacher.
    """
    segments = gabarit['segments']
    tronc_monde = float(tronc_monde)
    bassin = (float(bassin[0]), float(bassin[1]))

    # 1. La jambe : de la cheville vers le bassin.
    cum_tibia, cum_cuisse = C.ik_vers(gabarit, cheville, bassin, 'tibia',
                                      'cuisse', plier_genou)

    # 2. Angles RELATIFS au parent — c'est ce que le SVG anime.
    angle_tibia = C.normalise(cum_tibia - float(angle_pied))
    angle_cuisse = C.normalise(cum_cuisse - cum_tibia)
    angle_tronc = C.normalise(tronc_monde - cum_cuisse)

    # 3. L'epaule se deduit du bassin et de l'orientation du tronc.
    dx, dy = C.rotation(0.0, -1.0, tronc_monde)
    long_tronc = float(segments['tronc'].get('longueur', 0.0))
    epaule = (bassin[0] + dx * long_tronc, bassin[1] + dy * long_tronc)

    # 4. Le bras : de l'epaule vers la main.
    cum_bras, cum_avant = C.ik_vers(gabarit, epaule, main, 'bras',
                                    'avant_bras', plier_coude)
    angle_bras = C.normalise(cum_bras - tronc_monde)
    angle_avant = C.normalise(cum_avant - cum_bras)

    angles = {
        'tibia': angle_tibia,
        'cuisse': angle_cuisse,
        'tronc': angle_tronc,
        'bras': angle_bras,
        'avant_bras': angle_avant,
    }
    details = {
        'bassin': bassin,
        'epaule': epaule,
        'main': (float(main[0]), float(main[1])),
        'cheville': (float(cheville[0]), float(cheville[1])),
        'angle_pied': float(angle_pied),
        'tronc_monde': tronc_monde,
        'hors_bornes': C.dans_les_bornes(gabarit, angles),
    }
    return angles, details


# ══════════════════════════════════════════
# 3. UN MOUVEMENT ENTIER, ECHANTILLONNE
# ══════════════════════════════════════════

def _interpole(cles, t):
    """Bassin et orientation du tronc a l'instant t (0 a 1), lineairement."""
    if t <= cles[0]['time']:
        return cles[0]['bassin'], cles[0]['tronc_monde']
    if t >= cles[-1]['time']:
        return cles[-1]['bassin'], cles[-1]['tronc_monde']
    for i in range(len(cles) - 1):
        a, b = cles[i], cles[i + 1]
        if a['time'] <= t <= b['time']:
            d = b['time'] - a['time']
            f = (t - a['time']) / d if d > 0 else 0.0
            bassin = (a['bassin'][0] + f * (b['bassin'][0] - a['bassin'][0]),
                      a['bassin'][1] + f * (b['bassin'][1] - a['bassin'][1]))
            tronc = a['tronc_monde'] + f * (b['tronc_monde'] - a['tronc_monde'])
            return bassin, tronc
    return cles[-1]['bassin'], cles[-1]['tronc_monde']


def resoudre(gabarit, mouvement, images=None):
    """Transforme un mouvement « appuis » en mouvement « angles » a N images.

    Le JSON d'un mouvement a appuis ne donne pas d'angles : il donne la position
    du bassin aux positions-cle et des appuis fixes. On interpole les POSITIONS
    (et non les angles, qui en decoulent), puis on resout chaque image. C'est ce
    qui garantit que les appuis restent fixes ENTRE deux images aussi — le
    defaut invisible quand on n'interpole que les angles.

    Rend (mouvement_prete, bilans). Le mouvement recu n'est pas modifie.
    """
    appuis = mouvement.get('appuis') or {}
    for nom in ('pointe', 'main'):
        if nom not in appuis:
            raise ValueError("mouvement a appuis : l'appui '%s' manque" % nom)
    appui_pied = appuis['pointe']
    contact = (float(appui_pied['position'][0]),
               float(appui_pied['position'][1]))
    angle_pied = float(appui_pied.get('angle', 0.0))
    main = (float(appuis['main']['position'][0]),
            float(appuis['main']['position'][1]))
    cheville = cheville_depuis_contact(gabarit, contact, 'pointe', angle_pied)

    tronc_defaut = float(mouvement.get('tronc_monde', 0.0))
    plier_genou = int(mouvement.get('plier_genou', -1))
    plier_coude = int(mouvement.get('plier_coude', 1))

    cles = []
    for cle in mouvement['keyframes']:
        cles.append({
            'time': float(cle['time']),
            'bassin': (float(cle['bassin'][0]), float(cle['bassin'][1])),
            'tronc_monde': float(cle.get('tronc_monde', tronc_defaut)),
        })
    cles.sort(key=lambda k: k['time'])

    nombre = int(images or mouvement.get('images') or 7)
    if nombre < 2:
        raise ValueError('il faut au moins deux images pour un mouvement')

    images_cles, bilans = [], []
    for i in range(nombre):
        t = i / float(nombre - 1)
        bassin, tronc = _interpole(cles, t)
        angles, details = depuis_bassin(gabarit, bassin, tronc, cheville,
                                        angle_pied, main, plier_genou,
                                        plier_coude)
        etape = dict(angles)
        etape['time'] = round(t, 4)
        images_cles.append(etape)
        details['time'] = etape['time']
        bilans.append(details)

    sortie = dict(mouvement)
    sortie['mode'] = 'angles'          # la suite de la chaine ne voit que ca
    sortie['source_mode'] = 'appuis'
    sortie['keyframes'] = images_cles
    sortie['racine'] = {'position': cheville, 'angle': angle_pied}
    sortie['appuis_fixes'] = {'pointe': contact, 'main': main}
    sortie['sol_y'] = contact_le_plus_bas(gabarit, cheville, angle_pied)
    return sortie, bilans


def sol_du_mouvement(mouvement):
    """Ligne de sol a dessiner : sous les APPUIS, pas sous la cheville."""
    appuis = mouvement['appuis_fixes']
    xs = (float(appuis['pointe'][0]), float(appuis['main'][0]))
    return {'y': float(mouvement['sol_y']),
            'debut': min(xs) - 20.0, 'fin': max(xs) + 12.0}


def equilibre_appuis(gabarit, points, cumuls, appuis_fixes):
    """Le centre de masse tombe-t-il ENTRE les deux appuis ?

    Pour une planche, la base de sustentation n'est pas le pied mais le SEGMENT
    entre les orteils et la main. Un centre de masse hors de ce segment, c'est
    un corps qui bascule — et aucun reglage de bras ne le rattrape.
    """
    cm = C.centre_de_masse(gabarit, points, cumuls)
    xs = sorted([float(appuis_fixes['pointe'][0]),
                 float(appuis_fixes['main'][0])])
    largeur = xs[1] - xs[0]
    return {
        'cm': cm,
        'base': (xs[0], xs[1]),
        'dans_base': xs[0] <= cm[0] <= xs[1],
        'fraction': ((cm[0] - xs[0]) / largeur) if largeur > 0 else 0.0,
    }


