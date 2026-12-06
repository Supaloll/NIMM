# -*- coding: utf-8 -*-
"""Les contraintes physiques : ce qui est IMPOSSIBLE, et qui BLOQUE.

CE MODULE DIT NON
Il ne cherche aucune solution : chercher, c'est le travail de la cinematique et du
solveur. Ici on constate, avec des chiffres, qu'une posture est impossible, et on
dit OU, QUAND, POURQUOI et COMBIEN.

Deux niveaux, et la distinction compte :
  - 'violation'     : physiquement impossible -> empeche l'ecriture du SVG ;
  - 'avertissement' : douteux mais possible   -> signale, ne bloque pas.

POURQUOI L'ENVELOPPE ET PAS LES POINTS
Un coude a y=215,1 pour un sol a 210 ne dit pas s'il traverse le sol : un bras de
15 px de large, oui. La contrainte teste donc des CAPSULES (un segment epaissi
d'un rayon), pas des points. C'est exactement le defaut qu'on n'a pas vu pendant
deux sessions : la physique ignorait le volume.

CE QU'IL NE CONNAIT PAS
Le dessin. Les rayons viennent de l'ENVELOPPE du gabarit, jamais d'une epaisseur
de trait. Ce module ne sait pas qu'un bras est dessine en gris.
"""

import hashlib
import json

import cinematique as C


# ══════════════════════════════════════════
# 1. LES CAPSULES : LE VOLUME, PAS LES POINTS
# ══════════════════════════════════════════

def capsules(gabarit, points, cumuls):
    """Le volume du corps a cet instant : une liste de (nom, A, B, rayon).

    A et B peuvent etre confondus : la tete est une sphere, pas un tube.
    """
    env = gabarit.get('enveloppe') or {}
    desc = env.get('capsules') or {}
    seg = gabarit['segments']
    sortie = []

    def rayon_de(nom):
        if nom not in desc:
            raise KeyError('segment sans enveloppe : ' + nom)
        return float(desc[nom]['rayon'])

    for nom in seg:
        if nom not in desc:
            continue
        d = desc[nom]
        parent = seg[nom].get('parent')

        if d.get('type') == 'multi':
            # Plusieurs capsules le long du segment, en fractions de longueur.
            a = points[parent]
            b = points[nom]
            for frac in d.get('fractions') or []:
                pa = (a[0] + float(frac['debut']) * (b[0] - a[0]),
                      a[1] + float(frac['debut']) * (b[1] - a[1]))
                pb = (a[0] + float(frac['fin']) * (b[0] - a[0]),
                      a[1] + float(frac['fin']) * (b[1] - a[1]))
                sortie.append((nom + ':' + frac['nom'], pa, pb,
                               float(frac['rayon'])))
            continue

        if nom == 'pied':
            # La racine n'a pas de parent : le pied est une PLAQUE, et son
            # enveloppe est la SEMELLE, definie par ses points de contact. Un
            # rayon donnerait un pied qui s'enfonce des qu'il est incline —
            # exactement ce que le verificateur a revele le 06/12/2026.
            cheville = points['pied']
            angle = cumuls.get('pied', 0.0)
            pc = seg['pied'].get('points_contact') or {}
            if 'talon' in pc and 'pointe' in pc:
                dx, dy = C.rotation(float(pc['talon'][0]),
                                    float(pc['talon'][1]), angle)
                talon = (cheville[0] + dx, cheville[1] + dy)
                dx, dy = C.rotation(float(pc['pointe'][0]),
                                    float(pc['pointe'][1]), angle)
                pointe = (cheville[0] + dx, cheville[1] + dy)
            else:
                long_pied = float(seg['pied']['longueur'])
                arriere = float(seg['pied'].get('cheville_depuis_talon', 11))
                dx, dy = C.rotation(-arriere, 0.0, angle)
                talon = (cheville[0] + dx, cheville[1] + dy)
                dx, dy = C.rotation(long_pied - arriere, 0.0, angle)
                pointe = (cheville[0] + dx, cheville[1] + dy)
            sortie.append(('pied', talon, pointe, rayon_de('pied')))
            continue

        if parent is None:
            continue

        if d.get('type') == 'sphere':
            dec = d.get('decalage') or [0, 0]
            dx, dy = C.rotation(float(dec[0]), float(dec[1]),
                                cumuls.get(nom, 0.0))
            centre = (points[nom][0] + dx, points[nom][1] + dy)
            sortie.append((nom, centre, centre, rayon_de(nom)))
            continue

        sortie.append((nom, points[parent], points[nom], rayon_de(nom)))
    return sortie


def bas_de(capsule):
    """y du point le plus bas d'une capsule (le rayon compris)."""
    _, a, b, rayon = capsule
    return max(a[1], b[1]) + rayon


def plus_bas(gabarit, points, cumuls):
    """La capsule la plus basse, avec sa profondeur sous le sol.

    Rend (nom, y du bas). Comparez a `sol_y` pour savoir si ca traverse.
    """
    capsule = max(capsules(gabarit, points, cumuls), key=bas_de)
    return capsule[0], bas_de(capsule)


# ══════════════════════════════════════════
# 2. LA VERIFICATION, SUR TOUTE L'ANIMATION
# ══════════════════════════════════════════

def instants(mouvement, pas=20):
    """Les instants a verifier : les images-cle ET l'interpolation entre elles.

    POURQUOI PAS SEULEMENT LES CLES : le SVG anime des angles entre deux images,
    et une posture intermediaire peut etre impossible alors que les deux bouts
    sont valides. Mesure du 06/12/2026 : la main glisse de 0,09 px entre deux
    images quand il y en a 7, et de 2,42 px quand il n'y en a que 2. Le sol, lui,
    peut etre franchi entre deux cles sans qu'aucune des deux ne le montre.
    """
    cles = sorted(mouvement['keyframes'], key=lambda k: float(k['time']))
    noms = set()
    for cle in cles:
        noms |= set(cle) - {'time'}
    sortie = []
    for i in range(len(cles)):
        sortie.append((float(cles[i]['time']),
                       {n: float(cles[i].get(n, 0.0)) for n in noms}))
        if i == len(cles) - 1:
            break
        a, b = cles[i], cles[i + 1]
        duree = float(b['time']) - float(a['time'])
        for k in range(1, pas):
            f = k / float(pas)
            sortie.append((
                float(a['time']) + f * duree,
                {n: float(a.get(n, 0.0))
                 + f * (float(b.get(n, 0.0)) - float(a.get(n, 0.0)))
                 for n in noms}))
    return sortie


def _violation(contrainte, instant, segment, detail, importance, unite):
    return {'contrainte': contrainte, 'gravite': 'violation',
            'instant': round(float(instant), 3), 'segment': segment,
            'detail': detail, 'importance': round(float(importance), 2),
            'unite': unite}


def verifier(gabarit, mouvement, racine, sol_y=None, contacts=None, pas=20):
    """Verifie toutes les contraintes sur TOUT le mouvement.

    mouvement : {'keyframes': [...]}, deja resolu (des angles par image)
    racine    : {'position': (x, y), 'angle': degres}
    sol_y     : y de la surface d'appui ; par defaut 8 px sous la cheville
    contacts  : {nom: (fonction(points, cumuls) -> (x, y), cible (x, y))}
                les appuis declares FIXES, avec le point qu'ils doivent tenir

    Rend la liste des violations, la plus grave d'abord, **une par segment et
    par contrainte** (celle de plus grande importance, avec son instant).
    """
    cheville = (float(racine['position'][0]), float(racine['position'][1]))
    rotation = float(racine.get('angle', 0.0))
    if sol_y is None:
        sol_y = cheville[1] + float(
            gabarit['segments']['pied'].get('bas_du_pied', 8))
    contacts = dict(contacts or {})
    brutes = []

    for instant, angles in instants(mouvement, pas):
        # 1. Les bornes articulaires.
        for nom, valeur in angles.items():
            seg = gabarit['segments'].get(nom)
            if not seg:
                brutes.append(_violation('borne', instant, nom,
                                         'articulation inconnue', 0.0, 'deg'))
                continue
            mini, maxi = C.bornes(seg)
            if mini is not None and valeur < mini - 1e-9:
                brutes.append(_violation(
                    'borne', instant, nom,
                    'angle moteur %.1f < mini %.1f (soit %.1f deg '
                    'anatomique, mini %.1f)'
                    % (valeur, mini, C.anatomique(seg, valeur),
                       seg['amplitude']['min']),
                    mini - valeur, 'deg'))
            if maxi is not None and valeur > maxi + 1e-9:
                brutes.append(_violation(
                    'borne', instant, nom,
                    'angle moteur %.1f > maxi %.1f (soit %.1f deg '
                    'anatomique, maxi %.1f)'
                    % (valeur, maxi, C.anatomique(seg, valeur),
                       seg['amplitude']['max']),
                    valeur - maxi, 'deg'))

        points, cumuls = C.positions(gabarit, cheville, angles, rotation)

        # 2. Le sol, sur le VOLUME.
        for capsule in capsules(gabarit, points, cumuls):
            bas = bas_de(capsule)
            profondeur = bas - sol_y
            if profondeur > 0.05:
                brutes.append(_violation(
                    'sol', instant, capsule[0],
                    'le volume traverse le sol : bas a %.1f, sol a %.1f'
                    % (bas, sol_y), profondeur, 'px'))

        # 3. Les appuis declares fixes.
        for nom, (atteint_fn, cible) in contacts.items():
            atteint = atteint_fn(points, cumuls)
            ecart = max(abs(atteint[0] - cible[0]), abs(atteint[1] - cible[1]))
            if ecart > 0.5:
                brutes.append(_violation(
                    'appui', instant, nom,
                    'l appui glisse de %.2f px (vise %.1f,%.1f)'
                    % (ecart, cible[0], cible[1]), ecart, 'px'))

    return resume(brutes)


def resume(violations):
    """Garde la pire occurrence de chaque (contrainte, segment), grave d'abord.

    Sans ce regroupement, un coude sous le sol produit une vingtaine de lignes
    identiques et le rapport devient illisible — donc inutile.
    """
    pire = {}
    for v in violations:
        cle = (v['contrainte'], v['segment'])
        if cle not in pire or v['importance'] > pire[cle]['importance']:
            pire[cle] = v
    return sorted(pire.values(), key=lambda v: -v['importance'])


# ══════════════════════════════════════════
# 3. L'EMPREINTE DU MODELE PHYSIQUE
# ══════════════════════════════════════════

def _sans_texte_libre(valeur):
    """Retire les cles de texte libre : des mots ne pesent pas sur l'empreinte.

    `source` en fait partie : changer la REFERENCE d'une amplitude ne change pas
    la limite elle-meme, donc pas l'empreinte. Changer la valeur, si.
    """
    if isinstance(valeur, dict):
        return {k: _sans_texte_libre(v) for k, v in valeur.items()
                if k not in ('commentaire', 'note', 'rayon_unite', 'source',
                             'pourquoi', 'regle')}
    if isinstance(valeur, list):
        return [_sans_texte_libre(v) for v in valeur]
    return valeur


def empreinte(gabarit):
    """Empreinte du MODELE PHYSIQUE : longueurs, rayons, bornes, contacts, masses.

    Elle ne depend PAS du dessin. Changer une couleur, une courbe de Bezier ou
    l'ordre des groupes ne la change pas. Changer une longueur, un rayon ou une
    borne la change — et alors les SVG deja valides doivent etre **reverifies**,
    sans pour autant etre declares mauvais (demande de ChatGPT, 06/12/2026).
    """
    donnees = {'segments': {}, 'enveloppe': gabarit.get('enveloppe') or {}}
    for nom, seg in gabarit['segments'].items():
        donnees['segments'][nom] = {
            'parent': seg.get('parent'),
            'longueur': seg.get('longueur'),
            'neutre': seg.get('neutre'),
            'sens': seg.get('sens'),
            'amplitude': seg.get('amplitude'),
            'masse': seg.get('masse'),
            'points_contact': seg.get('points_contact'),
            'cheville_depuis_talon': seg.get('cheville_depuis_talon'),
            'bas_du_pied': seg.get('bas_du_pied'),
        }
    texte = json.dumps(_sans_texte_libre(donnees), sort_keys=True,
                       ensure_ascii=False, default=str)
    return hashlib.sha1(texte.encode('utf-8')).hexdigest()[:12]


# ══════════════════════════════════════════
# 4. LE RAPPORT, PRET A LIRE
# ══════════════════════════════════════════

def texte(violations):
    """Le rapport : contrainte, instant, segment, importance, detail."""
    if not violations:
        return []
    lignes = ['VIOLATIONS : %d' % len(violations)]
    for i, v in enumerate(violations, 1):
        lignes.append('  %d. [%-5s] t=%.2f  %-14s %8.2f %-3s  %s'
                      % (i, v['contrainte'], v['instant'], v['segment'],
                         v['importance'], v['unite'], v['detail']))
    return lignes


