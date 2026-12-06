# -*- coding: utf-8 -*-
"""Captures PNG d'un mouvement, pour le REGARDER avant de le valider.

Usage :
    python outils/coach/captures.py pompes
    python outils/coach/captures.py squat --instant 0.5

Ecrit docs/captures/<mouvement>_t<instant>.png, agrandi x2 pour etre lisible.
Il ne recalcule RIEN : il photographie le SVG deja produit par generer.py, donc
ce qu'on regarde est exactement ce qui sera livre.

DEUX PIEGES DEJA PAYES, ecrits ici pour ne pas les rechercher deux fois.
  - Regler `currentTime` pile sur la duree d'une animation `infinite` reboucle
    au debut de l'iteration suivante : on capture alors deux fois la meme
    position, et on croit que le mouvement ne bouge pas. On vise donc la fin
    MOINS 10 ms.
  - Un SVG autonome n'a pas de <head> : `page.add_style_tag` echoue avec
    « Cannot read properties of null ». On passe par l'API Web Animations.
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ANIM = os.path.join(RACINE, 'frontend', 'coach_anim')
SORTIE = os.path.join(RACINE, 'docs', 'captures')


def duree_ms(svg):
    """Duree de l'animation, lue dans le CSS du SVG."""
    trouve = re.search(r'animation:\w+\s+([\d.]+)s', svg)
    if not trouve:
        return 2000
    return int(round(float(trouve.group(1)) * 1000))


def main():
    if len(sys.argv) < 2:
        print('usage : python outils/coach/captures.py <mouvement> '
              '[--instant 0.5]')
        return 2
    ident = sys.argv[1]
    chemin = os.path.join(ANIM, ident + '.svg')
    if not os.path.isfile(chemin):
        print('ERR SVG introuvable : ' + chemin)
        print('    lance d\'abord : python outils/coach/generer.py ' + ident)
        return 1
    with io.open(chemin, 'r', encoding='utf-8') as f:
        svg = f.read()
    duree = duree_ms(svg)

    instants = [0.0, 1.0]
    if '--instant' in sys.argv:
        try:
            instants = [float(sys.argv[sys.argv.index('--instant') + 1])]
        except (IndexError, ValueError):
            print('ERR --instant demande une valeur entre 0 et 1')
            return 2

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('ERR Playwright n\'est pas installe : les captures ne sont pas '
              'possibles sur cette machine.')
        return 1

    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)

    url = 'file:///' + chemin.replace('\\', '/')
    ecrites = []
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for instant in instants:
            # -10 ms : voir le piege du rebouclage en haut de ce fichier.
            temps = max(0, min(duree - 10, int(round(instant * duree))))
            page = nav.new_page(viewport={'width': 320, 'height': 240},
                                device_scale_factor=2)
            page.goto(url)
            page.evaluate(
                "(t) => document.getAnimations().forEach(a => {"
                " a.pause(); a.currentTime = t; })", temps)
            page.wait_for_timeout(150)
            nom = '%s_t%.2f.png' % (ident, instant)
            chemin_png = os.path.join(SORTIE, nom)
            page.screenshot(path=chemin_png)
            page.close()
            ecrites.append((nom, temps))
        nav.close()

    for nom, temps in ecrites:
        print('  %-22s a %4d ms' % (nom, temps))
    print('Dossier : ' + SORTIE)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
