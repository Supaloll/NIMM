# -*- coding: utf-8 -*-
"""Page de demonstration du mannequin : postures statiques, squelette et rendu.

Usage : python outils/coach/demo.py
Ecrit frontend/coach_anim/demo_mannequin.html, ouvrable d'un double-clic.
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cinematique                      # noqa: E402
import equilibrage                      # noqa: E402
import poses                            # noqa: E402
import rendu_svg                        # noqa: E402


RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
GABARIT = os.path.join(RACINE, 'outils', 'coach', 'gabarit.json')
MOUVEMENTS = os.path.join(RACINE, 'modules', 'coach', 'mouvements')
SORTIE = os.path.join(RACINE, 'frontend', 'coach_anim')
CHEVILLE = (161.0, 207.0)

# Les postures montrees : celles du plan de l'etape 1.
POSTURES = [
    ('Debout', {'tibia': 0, 'cuisse': 0, 'tronc': 0, 'bras': 0}),
    ('Mi-descente', {'tibia': 12, 'cuisse': -45, 'tronc': 35, 'bras': -45}),
    ('Squat bas', {'tibia': 24, 'cuisse': -94, 'tronc': 100, 'bras': -90}),
]


def charge(chemin):
    with io.open(chemin, 'r', encoding='utf-8') as f:
        return json.load(f)


def _etat(gabarit, angles, cheville):
    """Positions des articulations, bouts de segments et angles cumules."""
    points, cumuls = cinematique.positions(gabarit, cheville, angles)
    segments = gabarit['segments']
    bouts = {nom: cinematique.point_du_bout(gabarit, points, cumuls, nom)
             for nom in segments}
    return points, bouts, cumuls


def svg_squelette(gabarit, angles, cheville):
    """Vue technique : segments et articulations, SANS volume.

    ATTENTION AU NOMNAGE : la chaine part du pied et monte, donc
    `points['tibia']` est le GENOU (le haut du tibia), pas la cheville. Un
    segment se dessine donc de l'articulation de son PARENT vers la sienne :
    tibia = points['pied'] -> points['tibia'].
    """
    points, bouts, cumuls = _etat(gabarit, angles, cheville)
    sol_y = cheville[1] + float(gabarit['segments']['pied']['bas_du_pied'])
    # Le centre de masse : c'est lui qui dit si la posture tient debout.
    eq = cinematique.equilibre(gabarit, points, cumuls, cheville)
    cx, cy = eq['cm']
    lignes = ['<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240" '
              'viewBox="0 0 320 240">',
              '<rect width="320" height="240" fill="#201c1a"/>',
              '<path d="M90 %.1fH235" stroke="#514943" stroke-width="2"/>' % sol_y]

    # (segment, parent) : chaque trait va du parent au segment.
    liens = [('tibia', 'pied'), ('cuisse', 'tibia'), ('tronc', 'cuisse'),
             ('cou', 'tronc')]
    for nom, parent in liens:
        (x0, y0), (x1, y1) = points[parent], points[nom]
        lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
                      'stroke="#7fd8b0" stroke-width="2"/>' % (x0, y0, x1, y1))
    for nom, parent in (('bras', 'tronc'), ('avant_bras', 'bras')):
        (x0, y0), (x1, y1) = points[parent], points[nom]
        lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
                      'stroke="#8fb8d8" stroke-width="2"/>' % (x0, y0, x1, y1))

    # Le pied : du talon a la pointe, autour de la cheville.
    talon_x = cheville[0] - float(gabarit['segments']['pied']
                                  .get('cheville_depuis_talon', 11))
    pointe_x = talon_x + float(gabarit['segments']['pied']['longueur'])
    bas = cheville[1] + float(gabarit['segments']['pied']['bas_du_pied'])
    lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
                  'stroke="#7fd8b0" stroke-width="2"/>'
                  % (talon_x, bas, pointe_x, bas))

    for nom in ('tibia', 'cuisse', 'tronc', 'cou', 'bras', 'avant_bras'):
        x, y = points[nom]
        lignes.append('<circle cx="%.1f" cy="%.1f" r="3" fill="#d8b06f"/>'
                      % (x, y))
    lignes.append('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#e8e8e8"/>'
                  % (cheville[0], cheville[1]))

    # Centre de masse : croix + fil a plomb jusqu'au sol. Vert s'il tombe dans la
    # base de sustentation, ROUGE sinon — c'est la verification d'equilibre.
    couleur = '#7fd8b0' if eq['equilibre'] else '#e05252'
    lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
                  'stroke="%s" stroke-width="1" stroke-dasharray="3 3"/>'
                  % (cx, cy, cx, sol_y, couleur))
    lignes.append('<circle cx="%.1f" cy="%.1f" r="5" fill="none" stroke="%s" '
                  'stroke-width="2"/>' % (cx, cy, couleur))
    lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                  'stroke-width="2"/>' % (cx - 9, cy, cx + 9, cy, couleur))
    lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                  'stroke-width="2"/>' % (cx, cy - 9, cx, cy + 9, couleur))
    # La base de sustentation, entre talon et pointe.
    lignes.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                  'stroke-width="3" stroke-dasharray="2 4"/>'
                  % (eq['talon'], sol_y, eq['pointe'], sol_y, couleur))

    lignes.append('</svg>')
    return '\n'.join(lignes)


def svg_posture(gabarit, angles, cheville):
    """Vue dessinee : une posture figee, MEME geometrie que le squelette."""
    mouvement = {'duration': 2800,
                 'keyframes': [dict(angles, time=0), dict(angles, time=1)]}
    return rendu_svg.svg_du_mouvement(gabarit, mouvement, cheville)


def page(gabarit):
    """Ecrit un fichier SVG par vue et les inclut en <img>.

    POURQUOI DES FICHIERS SEPARES : le <style> d'un SVG INLINE est global au
    document. Les trois postures partageaient donc les memes classes .cuisse et
    les memes @keyframes — la derniere ecrasait les autres, et chaque vignette
    affichait un instant different du meme mouvement. Un fichier en <img> est
    isole par construction, et c'est aussi le mode d'affichage reel dans NIMM.
    """
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)

    def ecrit(nom, contenu):
        with io.open(os.path.join(SORTIE, nom), 'w', encoding='utf-8') as f:
            f.write(contenu)
        return nom

    def texte_bilan(details, bilan):
        """Ce que le moteur a fait, en clair."""
        base_px = (bilan.get('vise', 0) - bilan.get('marge', 0)) or 41
        if abs(details.get('deplace', 0.0)) < 0.5:
            return ('deja equilibre : centre de masse a %.1f px du talon'
                    % (bilan['fraction'] * 41))
        return ('moteur : bassin avance de %+.0f px, centre de masse '
                '%.1f -> %.1f (zone %s)'
                % (details['deplace'], details.get('cm_avant', 0),
                   details.get('cm_apres', 0),
                   'tenue' if bilan['dans_zone'] else 'NON TENUE'))

    blocs = []
    for i, (titre, angles) in enumerate(POSTURES):
        # Le moteur CHERCHE l'equilibre AVANT de dessiner : les vignettes
        # montrent le resultat du moteur, pas la posture brute du fichier.
        angles_eq, bilan, details = equilibrage.equilibrer(gabarit, CHEVILLE,
                                                           angles)
        base = 'demo_p%d' % (i + 1)
        f_sk = ecrit(base + '_squelette.svg',
                     svg_squelette(gabarit, angles_eq, CHEVILLE))
        f_rd = ecrit(base + '_rendu.svg',
                     svg_posture(gabarit, angles_eq, CHEVILLE))
        blocs.append(
            '<figure><figcaption>' + titre + '</figcaption>'
            '<div class="duo"><img src="' + f_sk + '" width="320" height="240"'
            ' alt="Squelette technique : ' + titre + '">'
            '<img src="' + f_rd + '" width="320" height="240"'
            ' alt="Rendu dessine : ' + titre + '"></div>'
            '<p class="legende">squelette technique (avec le centre de masse) / '
            'rendu final — memes donnees geometriques</p>'
            '<p class="verdict">' + texte_bilan(details, bilan)
            + '</p></figure>')

    mouvement = charge(os.path.join(MOUVEMENTS, 'squat.json'))
    # Le squat anime est AUSSI equilibre par le moteur : sinon la vignette
    # montrerait un mouvement que le generateur ne produirait pas.
    mouvement, _bilans = equilibrage.mouvement_equilibre(gabarit, mouvement,
                                                         CHEVILLE)
    ecrit('squat.svg', rendu_svg.svg_du_mouvement(gabarit, mouvement, CHEVILLE))

    # Les pompes : deux appuis fixes (orteils et main). Le mouvement ne donne
    # AUCUN angle — c'est poses.py qui les calcule a partir des positions.
    pompes = charge(os.path.join(MOUVEMENTS, 'pompes.json'))
    pompes, _bilans_p = poses.resoudre(gabarit, pompes)
    cheville_p = tuple(pompes['racine']['position'])
    ecrit('pompes.svg', rendu_svg.svg_du_mouvement(
        gabarit, pompes, cheville_p, poses.sol_du_mouvement(pompes)))


    gab = gabarit['segments']
    mesures = ''
    for nom in ('tibia', 'cuisse', 'tronc', 'cou', 'bras', 'avant_bras'):
        mesures += ('<tr><td>%s</td><td>%s</td></tr>'
                    % (nom, gab[nom].get('longueur', '-')))

    entete = (
        '<!DOCTYPE html>\n<html lang="fr"><head><meta charset="utf-8">\n'
        '<title>NIMM — mannequin du coach (etape 1)</title>\n'
        '<style>\n'
        'body{background:#121010;color:#e8e8e8;font-family:system-ui,'
        'sans-serif;margin:0;padding:24px;line-height:1.5}\n'
        'h1{font-size:1.2rem;margin:0 0 4px}\n'
        'p.intro{color:#888;font-size:.85rem;margin:0 0 20px;max-width:70ch}\n'
        'figure{margin:0 0 26px;background:#1a1614;border:1px solid #3a3530;'
        'border-radius:12px;padding:14px}\n'
        'figcaption{font-weight:600;margin-bottom:10px}\n'
        '.duo{display:flex;gap:10px;flex-wrap:wrap}\n'
        'svg{background:#201c1a;border-radius:8px}\n'
        '.legende{color:#777;font-size:.75rem;margin:8px 0 0}\n'
        '.verdict{color:#d8b06f;font-size:.8rem;margin:4px 0 0;font-weight:600}\n'
        'table{border-collapse:collapse;font-size:.8rem;margin-top:6px}\n'
        'td{border:1px solid #3a3530;padding:3px 10px}\n'
        '</style></head><body>\n'
        '<h1>NIMM — mannequin articule, etape 1</h1>\n'
        '<p class="intro">Trois postures du squat, chacune en deux vues : le '
        'squelette technique (segments et articulations) et le rendu final. '
        "Les deux sortent de la MEME geometrie — c'est ce qui garantit que le "
        'dessin ne peut pas mentir sur le mouvement. En bas, la version '
        'animee.</p>\n')

    pied = ('\n<figure><figcaption>Squat anime (2,8 s, aller-retour, pieds '
            'fixes)</figcaption>'
            '<img src="squat.svg" width="320" height="240" '
            'alt="Squat anime, de profil">'
            + '<p class="legende">Produit par outils/coach/generer.py a partir '
            'de modules/coach/mouvements/squat.json</p></figure>\n'
            '<figure><figcaption>Pompes animees (2,4 s) — deux appuis fixes : '
            'les orteils ET la main</figcaption>'
            '<img src="pompes.svg" width="320" height="240" '
            'alt="Pompes animees, de profil">'
            '<p class="legende">Le fichier de ce mouvement ne contient AUCUN '
            'angle : il donne la position du bassin, et le moteur resout la '
            'jambe et le bras par cinematique inverse. La main et les orteils '
            'restent au pixel, y compris entre deux images.</p></figure>\n'
            '<figure><figcaption>Gabarit (pixels du cadre 320x240)</figcaption>'

            '<table>' + mesures + '</table>'
            '<p class="legende">Une seule source pour les 80 exercices : aucun '
            "mouvement ne peut modifier la longueur d'un segment.</p>"
            '</figure>\n</body></html>\n')

    return entete + '\n'.join(blocs) + pied


def main():
    gabarit = charge(GABARIT)
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    chemin = os.path.join(SORTIE, 'demo_mannequin.html')
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write(page(gabarit))
    print('Page : ' + chemin)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
