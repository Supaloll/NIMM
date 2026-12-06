# -*- coding: utf-8 -*-
"""Equilibrage : le moteur CHERCHE l'equilibre au lieu de le constater.

POURQUOI CE MODULE EXISTE
La version precedente verifiait l'equilibre et signalait les postures bancales.
C'est insuffisant : un humain qui descend en squat ne « verifie » pas son
equilibre, il l'ADAPTE — il avance le bassin, incline le buste, ajuste les
chevilles. Ce module fait la meme chose : il deplace le bassin d'avant en
arriere jusqu'a ce que le centre de masse tombe dans une zone confortable.

CE QU'IL NE FAIT PAS
Il ne retouche jamais la profondeur du squat (la hauteur du bassin est
conservee), il ne change pas les angles demandes a la main, et il ne « triche »
pas en allongeant un segment. Si une posture est intenable, il le DIT.

LES CINQ EXIGENCES (reprendre docs/coach_mannequin.md § 13)
  1. centre de masse pondere par les masses de segment (deja fait) ;
  2. base d'appui = les parties du pied REELLEMENT au sol ;
  3. une zone preferentielle, pas seulement « a l'interieur » ;
  4. ajustement automatique des articulations libres ;
  5. verification tout au long du mouvement, pas aux seules positions-cle.
"""

import math

import cinematique as C


# ══════════════════════════════════════════
# 2. LA BASE D'APPUI
# ══════════════════════════════════════════

def base_appui(gabarit, cheville, contact=None):
    """Portion du pied en contact avec le sol, en x.

    `contact` : {'talon': True, 'pointe': True}. Par defaut le pied entier — ce
    qui est le cas du squat. Sur la pointe des pieds (elevations de mollets), le
    talon ne touche plus et la base se reduit a l'avant du pied : sans ce
    parametre, le moteur croirait que le talon porte encore.
    """
    pied = gabarit['segments']['pied']
    talon = float(cheville[0]) - float(pied.get('cheville_depuis_talon', 11))
    pointe = talon + float(pied.get('longueur', 41))
    contact = contact or {}
    garde_talon = contact.get('talon', True)
    garde_pointe = contact.get('pointe', True)
    if not garde_talon and not garde_pointe:
        raise ValueError('aucun contact au sol : la posture est une chute')
    if not garde_talon:
        talon = float(cheville[0])          # la base commence a la cheville
    if not garde_pointe:
        pointe = float(cheville[0])
    return talon, pointe


# ══════════════════════════════════════════
# 3. LA ZONE PREFERENTIELLE ET LE SCORE
# ══════════════════════════════════════════

def zone(cible=0.40, tolerance=0.18):
    """Zone visee, en fraction de la base d'appui.

    La cible par defaut est a **40 % de la base depuis le talon**. Pourquoi pas
    le milieu (50 %) : la cheville est deja a 27 % de la base, et le centre de
    masse d'un humain debout tombe a peine en avant d'elle — quelques
    centimetres, pas au milieu du pied. Une cible a 55 % declarait donc la
    position DEBOUT elle-meme desequilibree, ce qui n'a aucun sens.

    La tolerance est la demi-largeur de la zone confortable : +/- 18 % de la
    base, soit environ 7 px ici.

    A NE PAS APPLIQUER PARTOUT : certains exercices DEPLACENT volontairement le
    centre de masse (fente avant, montee sur chaise, equilibre sur une jambe).
    L'appelant peut passer `corriger=False` pour desactiver la recherche.
    """
    return float(cible), float(tolerance)


def score(base, cm_x, cible=0.40, tolerance=0.18):
    """Position du centre de masse dans la base d'appui. 0 = parfait.

    - `dans_base`    : le centre tombe entre le talon et la pointe (survit) ;
    - `dans_zone`    : il tombe dans la zone confortable (tient bien) ;
    - `ecart`        : distance normalisee a la cible, en fraction de la base ;
    - `marge`        : distance au bord le plus proche, en pixels.
    """
    debut, fin = base
    largeur = fin - debut
    if largeur <= 0:
        return {'dans_base': False, 'dans_zone': False, 'ecart': 9.9,
                'marge': -99.0, 'fraction': 0.0}
    fraction = (cm_x - debut) / largeur
    vise = debut + largeur * cible
    ecart = abs(cm_x - vise) / largeur
    return {
        'dans_base': debut <= cm_x <= fin,
        'dans_zone': abs(fraction - cible) <= tolerance,
        'ecart': ecart,
        'marge': min(cm_x - debut, fin - cm_x),
        'fraction': fraction,
        'vise': vise,
    }


# ══════════════════════════════════════════
# 4. L'AJUSTEMENT AUTOMATIQUE
# ══════════════════════════════════════════

def equilibrer(gabarit, cheville, angles, reglages=None):
    """Avance ou recule le BASSIN jusqu'a ramener le centre de masse dans la zone.

    Ce que le moteur ajuste : la position horizontale du bassin. Sa HAUTEUR ne
    change pas, donc la profondeur du squat est conservee. Les angles de la jambe
    sont recalcules par cinematique inverse, et l'angle du tronc reste relatif a
    la cuisse — le buste s'incline donc comme le ferait un humain qui se
    rattrape.

    Rend (angles_ajustes, score, details). Si aucune position ne satisfait la
    zone, `details['abouti']` vaut False : on rend le MOINS MAUVAIS et on le
    dit — on ne rallonge pas un segment pour faire joli.
    """
    reglages = reglages or {}
    cible = float(reglages.get('cible_cm', 0.40))
    tolerance = float(reglages.get('tolerance_cm', 0.18))
    contact = reglages.get('contact')
    plier = int(reglages.get('plier_vers', -1))
    amplitude = float(reglages.get('amplitude_bassin', 70))

    base = base_appui(gabarit, cheville, contact)
    points, cumuls = C.positions(gabarit, cheville, angles)
    hanche_x, hanche_y = points['cuisse']
    cm = C.centre_de_masse(gabarit, points, cumuls)
    depart = score(base, cm[0], cible, tolerance)
    if depart['dans_zone']:
        return dict(angles), depart, {'abouti': True, 'deplace': 0.0,
                                      'essais': 0, 'angles_avant': dict(angles)}

    long_tibia = float(gabarit['segments']['tibia']['longueur'])
    long_cuisse = float(gabarit['segments']['cuisse']['longueur'])
    vise = depart['vise']

    meilleur = None
    essais = 0
    pas = amplitude / 70.0
    i = -70
    while i <= 70:
        dx = i * pas
        i += 1
        cible_hanche = (hanche_x + dx, hanche_y)
        try:
            a, b = C.ik_deux_segments(cheville, cible_hanche, long_tibia,
                                      long_cuisse, plier)
        except ValueError:
            continue
        candidat = dict(angles)
        candidat['tibia'] = a
        candidat['cuisse'] = b
        if C.dans_les_bornes(gabarit, candidat):
            continue
        essais += 1
        pts, cum = C.positions(gabarit, cheville, candidat)
        cmx = C.centre_de_masse(gabarit, pts, cum)[0]
        ecart = abs(cmx - vise)
        if meilleur is None or ecart < meilleur[0]:
            meilleur = (ecart, dx, candidat, cmx)

    if meilleur is None:
        return dict(angles), depart, {'abouti': False, 'deplace': 0.0,
                                      'essais': 0, 'angles_avant': dict(angles)}

    _, dx, candidat, cmx = meilleur
    final = score(base, cmx, cible, tolerance)
    return candidat, final, {
        'abouti': final['dans_zone'],
        'deplace': dx,
        'essais': essais,
        'angles_avant': dict(angles),
        'cm_avant': cm[0],
        'cm_apres': cmx,
    }


# ══════════════════════════════════════════
# 5. TOUT AU LONG DU MOUVEMENT
# ══════════════════════════════════════════

def mouvement_equilibre(gabarit, mouvement, cheville, reglages=None):
    """Rend une COPIE du mouvement dont les positions-cle sont equilibrees.

    L'original n'est jamais modifie : on ne veut pas qu'un passage du moteur
    reecrive silencieusement le fichier d'un exercice. Rend (mouvement, bilans).
    """
    reglages = reglages or {}
    sortie = dict(mouvement)
    sortie['keyframes'] = []
    bilans = []
    for cle in mouvement['keyframes']:
        angles = {n: v for n, v in cle.items() if n != 'time'}
        nouveaux, bilan, details = equilibrer(gabarit, cheville, angles, reglages)
        etape = dict(nouveaux)
        etape['time'] = cle['time']
        sortie['keyframes'].append(etape)
        bilans.append({'time': float(cle['time']), 'score': bilan,
                       'details': details})
    return sortie, bilans


def angles_a(mouvement, t):
    """Angles interpoles a l'instant t (0 a 1), entre deux positions-cle.

    Verifier seulement les positions-cle laisse passer les fautes : c'est ENTRE
    deux cles que le centre de masse peut sortir de la zone. On interpole donc
    lineairement, comme le fait l'animation.
    """
    cles = sorted(mouvement['keyframes'], key=lambda k: float(k['time']))
    noms = set()
    for cle in cles:
        noms |= set(cle) - {'time'}
    if t <= float(cles[0]['time']):
        return {n: float(cles[0].get(n, 0.0)) for n in noms}
    if t >= float(cles[-1]['time']):
        return {n: float(cles[-1].get(n, 0.0)) for n in noms}
    for i in range(len(cles) - 1):
        a, b = cles[i], cles[i + 1]
        debut, fin = float(a['time']), float(b['time'])
        if debut <= t <= fin:
            f = (t - debut) / (fin - debut) if fin > debut else 0.0
            return {n: float(a.get(n, 0.0))
                    + f * (float(b.get(n, 0.0)) - float(a.get(n, 0.0)))
                    for n in noms}
    return {n: float(cles[-1].get(n, 0.0)) for n in noms}


def cycle(gabarit, cheville, mouvement, reglages=None, pas=0.04):
    """Parcourt le mouvement entier, equilibre chaque instant et rend le bilan.

    Le reglage `equilibrer` peut etre desactive (mouvement qui DOIT perdre
    l'equilibre : une fente, une montee sur chaise). Dans ce cas on mesure sans
    corriger, et on le dit.
    """
    reglages = dict(reglages or {})
    corriger = bool(reglages.pop('corriger', True))
    echantillons = []
    t = 0.0
    while t <= 1.0001:
        angles = angles_a(mouvement, t)
        if corriger:
            angles, bilan, details = equilibrer(gabarit, cheville, angles,
                                                reglages)
        else:
            base = base_appui(gabarit, cheville, reglages.get('contact'))
            points, cumuls = C.positions(gabarit, cheville, angles)
            cm = C.centre_de_masse(gabarit, points, cumuls)
            bilan = score(base, cm[0],
                          float(reglages.get('cible_cm', 0.40)),
                          float(reglages.get('tolerance_cm', 0.18)))
            details = {'abouti': bilan['dans_zone'], 'deplace': 0.0}
        echantillons.append({'t': round(t, 3), 'angles': angles,
                             'score': bilan, 'details': details})
        t += pas
    return echantillons


