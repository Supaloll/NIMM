# -*- coding: utf-8 -*-
"""Rendu SVG d'un mouvement : transforme un squelette en fichier autonome.

CE MODULE NE DECIDE RIEN
Il ne connait ni les angles, ni les contraintes : il recoit des positions et une
liste d'angles par image-cle, et il dessine. Changer l'apparence du mannequin
(changer FORMES) ne doit jamais obliger a toucher un mouvement — et
inversement. C'est la regle de separation du § 4 du document d'architecture.

LE PIEGE DE L'IMBRICATION
En CSS, la propriete `transform` REMPLACE l'attribut `transform` d'un element
SVG. Une rotation animee sur un groupe qui porte deja un `translate` en attribut
ferait donc disparaitre la translation. D'ou la structure retenue, celle de la
maquette : un groupe ENFANT porte la rotation animee, un groupe PARENT porte la
translation vers l'articulation distale.
"""

import io
import os
import re

# Formes du mannequin, dessinees dans le repere LOCAL de chaque segment
# (origine = articulation proximale). C'est ici, et nulle part ailleurs, que
# vit le style.
FORMES = {
    'pied': '<path d="M-8 -7 Q-11 0 -7 8 H24 Q30 5 24 0 L9 -7Z" fill="{corps}"/>',
    'tibia': ('<path d="M0 0L0 -{longueur}" stroke="{corps}" '
              'stroke-width="{epaisseur}" stroke-linecap="round"/>'),
    'cuisse': ('<path d="M0 0L0 -{longueur}" stroke="{corps}" '
               'stroke-width="{epaisseur}" stroke-linecap="round"/>'),
    'tronc': ('<path d="M-12 2 Q-15 -13 -14 -29 L-15 -44 Q0 -53 15 -44 L12 -20 '
              '11 2 Q0 9 -12 2Z" fill="{corps}"/>'),
    'cou': ('<path d="M0 0V-{longueur}" stroke="{corps}" stroke-width="10"/>'),
    'tete': '<ellipse cx="2" cy="-14" rx="{rx}" ry="{ry}" fill="{corps}"/>',
    'bras': ('<path d="M0 0L0 {longueur}" stroke="{contour}" stroke-width="15" '
             'fill="none" stroke-linecap="round"/>'
             '<path d="M0 0L0 {longueur}" stroke="{contour_bras}" '
             'stroke-width="10" fill="none" stroke-linecap="round"/>'),
    'avant_bras': ('<path d="M0 0L0 {longueur}" stroke="{contour}" '
                   'stroke-width="15" fill="none" stroke-linecap="round"/>'
                   '<path d="M0 0L0 {longueur}" stroke="{contour_bras}" '
                   'stroke-width="10" fill="none" stroke-linecap="round"/>'),
}

# Ordre des enfants : chaque parent liste ceux qui se greffent sur lui.
ENFANTS = {
    'pied': ['tibia'],
    'tibia': ['cuisse'],
    'cuisse': ['tronc'],
    'tronc': ['cou', 'bras'],
    'cou': ['tete'],
    'bras': ['avant_bras'],
    'tete': [],
    'avant_bras': [],
}


def _mesures(gabarit, nom):
    seg = gabarit['segments'][nom]
    couleurs = gabarit['couleurs']
    valeurs = {
        'corps': couleurs['corps'],
        'contour': couleurs['contour'],
        'contour_bras': couleurs['contour_bras'],
        'longueur': seg.get('longueur', 0),
        'epaisseur': seg.get('epaisseur', 10),
        'rx': seg.get('largeur', 24) / 2.0,
        'ry': seg.get('hauteur', 28) / 2.0,
    }
    return valeurs


def _forme(gabarit, nom):
    return FORMES[nom].format(**_mesures(gabarit, nom))


def _noeud(gabarit, nom, anime=True):
    """Rend un segment et ses descendants, dans le repere LOCAL du segment."""
    seg = gabarit['segments'][nom]
    contenu = _forme(gabarit, nom)
    enfants = ENFANTS.get(nom, [])
    if enfants:
        if seg.get('parent') is None:
            # La racine (le pied) ne transmet PAS sa longueur : son articulation
            # distale est la cheville, c'est-a-dire son origine. Transmettre
            # `repos * longueur` decalait tout le corps de 41 px.
            dx, dy = 0.0, 0.0
        else:
            long = float(seg.get('longueur', 0.0))
            rx, ry = seg['neutre']
            dx, dy = rx * long, ry * long
        dedans = ''.join(_noeud(gabarit, e) for e in enfants)
        contenu += '<g transform="translate(%.2f %.2f)">%s</g>' % (dx, dy, dedans)
    if anime:
        return '<g class="%s">%s</g>' % (nom, contenu)
    return contenu


def _pourcentage(temps):
    return max(0, min(100, int(round(float(temps) * 100))))


def _animations(mouvement, gabarit):
    """Une regle @keyframes par segment REELLEMENT anime, plus le repli."""
    segments_animes = [n for n in ENFANTS if n != 'pied']
    duree = float(mouvement.get('duration', 2800)) / 1000.0
    regles, repos = [], []
    for nom in segments_animes:
        # Un segment dont toutes les images-cle valent 0 n'a pas besoin
        # d'animation : la regle serait du bruit dans le fichier.
        if all(abs(float(cle.get(nom, 0.0))) < 1e-9
               for cle in mouvement['keyframes']):
            continue
        images = []
        for cle in mouvement['keyframes']:
            angle = float(cle.get(nom, 0.0))
            images.append('%d%%{transform:rotate(%.2fdeg)}'
                          % (_pourcentage(cle['time']), angle))
        regles.append('@keyframes %s{%s}' % (nom, ''.join(images)))
        regles.append('.%s{animation:%s %.3fs ease-in-out infinite}'
                      % (nom, nom, duree))
        # Image fixe : la derniere cle, la plus parlante (position basse).
        # Le POINT devant le nom est indispensable : `tibia` viserait une balise
        # <tibia>, pas la classe .tibia — le repli ne s'appliquait pas.
        fixe = float(mouvement['keyframes'][-1].get(nom, 0.0))
        repos.append('.%s{animation:none;transform:rotate(%.2fdeg)}'
                     % (nom, fixe))
    return '\n'.join(regles), '\n'.join(repos)


def svg_du_mouvement(gabarit, mouvement, cheville, sol=None, modele=None):
    """Construit le SVG autonome complet.

    `sol` : {'y': ..., 'debut': ..., 'fin': ...} — utile quand le pied n'est pas
    a plat (pompes) : la ligne du sol doit passer sous les APPUIS, pas sous la
    cheville. Sans ce parametre, on retombe sur l'ancien reglage (8 px sous la
    cheville), donc les mouvements existants ne changent pas d'un pixel.

    `modele` : l'empreinte du modele physique, ecrite en commentaire. Elle
    permet de savoir si un SVG a ete produit avec les longueurs, les rayons et
    les bornes d'aujourd'hui — sans elle, on ne saurait pas qu'un fichier est
    perime.
    """
    regles, repos = _animations(mouvement, gabarit)
    couleurs = gabarit['couleurs']
    # Le pied n'est pas symetrique autour de la cheville : il descend de 8 px
    # (mesure dans la maquette). Le sol se pose donc a cheville + 8, sinon le
    # personnage flotte — c'etait le defaut n° 1 de la maquette.
    bas_du_pied = float(gabarit['segments']['pied'].get('bas_du_pied', 8))
    sol = dict(sol or {})
    if 'y' in sol:
        sol_y = float(sol['y'])
    else:
        sol_y = float(cheville[1]) + bas_du_pied
    debut = float(sol.get('debut', 90.0))
    fin = float(sol.get('fin', 235.0))
    # Orientation de la racine : 0 pour un mouvement a angles (le pied reste a
    # plat), sinon celle que le resolveur d'appuis a calculee.
    rotation = float((mouvement.get('racine') or {}).get('angle', 0.0))
    corps = _noeud(gabarit, 'pied', anime=False)

    # Chaque morceau est formate separement : melanger `%` et `+` dans une seule
    # expression ne formate que le dernier morceau (piege classique).
    entete = ('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240" '
              'viewBox="0 0 320 240">')
    style = ('<style>\n' + regles
             + '\n@media (prefers-reduced-motion: reduce){\n' + repos
             + '\n}\n</style>')
    fond = '<rect width="320" height="240" fill="%s"/>' % couleurs['fond']
    ligne = ('<path d="M%.0f %.1fH%.0f" stroke="%s" stroke-width="2" '
             'stroke-linecap="round"/>' % (debut, sol_y, fin, couleurs['sol']))
    if abs(rotation) < 1e-9:
        transforme = 'translate(%.1f %.1f)' % (float(cheville[0]),
                                               float(cheville[1]))
    else:
        transforme = ('translate(%.1f %.1f) rotate(%.2f)'
                      % (float(cheville[0]), float(cheville[1]), rotation))
    racine = '<g transform="%s">\n%s\n</g>' % (transforme, corps)
    morceaux = [entete]
    if modele:
        morceaux.append('<!-- modele: %s -->' % modele)
    morceaux += [style, fond, ligne, racine, '</svg>', '']
    return '\n'.join(morceaux)


def modele_de(chemin):
    """L'empreinte du modele physique inscrite dans un SVG, ou None.

    Sert a dire « ce fichier vient d'un autre modele » : perime, mais pas
    forcement faux.
    """
    if not os.path.isfile(chemin):
        return None
    with io.open(chemin, 'r', encoding='utf-8') as f:
        debut = f.read(400)
    trouve = re.search(r'<!-- modele: ([0-9a-f]{6,40}) -->', debut)
    return trouve.group(1) if trouve else None


def ecrire(gabarit, mouvement, cheville, chemin, sol=None, modele=None):
    """Ecrit le SVG de facon ATOMIQUE : temporaire, puis remplacement.

    Pourquoi : une coupure au mauvais moment laisserait un fichier a moitie
    ecrit, donc un dessin casse. `os.replace` remplace d'un coup, meme sur
    Windows.
    """
    texte = svg_du_mouvement(gabarit, mouvement, cheville, sol, modele)
    temporaire = chemin + '.tmp'
    with io.open(temporaire, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte)
    os.replace(temporaire, chemin)
    return len(texte.encode('utf-8'))


