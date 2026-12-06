# -*- coding: utf-8 -*-
"""Planche statique du mannequin : proportions, centres articulaires, habillage.

USAGE
    python outils/coach/planche.py

Ecrit frontend/coach_anim/planche_mannequin.html, ouvrable d'un double-clic.
Aucun moteur cinematique n'est appele : c'est un JEU DE POSITIONS en dur, tire
des valeurs extraites du modele OpenSim (docs/coach_anatomie.md). Le but n'est
pas d'animer, c'est de REGARDER les proportions.

Trois vignettes : le nouveau mannequin de profil, de face, et l'ancien de profil
a la meme hauteur, pour comparer.
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
SORTIE = os.path.join(RACINE, 'frontend', 'coach_anim')

# Echelle issue de l'outil : 183 px / 1706.5 mm.
ECHELLE = 0.107237
SOL = 222.0          # y du sol dans le cadre 320x240
CENTRE = 160.0       # x de l'axe du corps

# Hauteurs (mm au-dessus du sol) et decalages avant-arriere (mm, + = avant),
# releves par outils/coach/importer_anatomie.py en posture neutre.
NOUVEAU = {
    'hanche': (861.5, 0.0),
    'genou': (451.9, -4.5),
    'cheville': (55.4, -6.4),
    'sous_astragalienne': (13.5, -55.2),
    'metatarses': (11.5, 123.6),
    'lombaire': (1021.5, -44.4),
    'epaule': (1393.0, -41.3),
    'coude': (1106.7, -28.1),
    'poignet': (857.9, -43.6),
    'main': (817.9, -48.6),          # bout de la main : 40 mm sous le poignet
    'sommet': (1706.5, -44.4),
}

# Largeurs (mm de part et d'autre de l'axe), pour la vue de face.
LARGEURS = {
    'hanche': 77.3,
    'genou': 75.5,
    'cheville': 1.8,
    'epaule': 170.0,
    'coude': 90.0,
    'poignet': 75.0,
}

# Rayons de l'enveloppe, en px, pour cette premiere ebauche d'habillage.
RAYONS = {
    'cuisse': 6.5,
    'tibia': 5.0,
    'tronc_bas': 9.0,
    'tronc_haut': 11.0,
    'cou': 4.0,
    'bras': 4.5,
    'avant_bras': 4.0,
    'pied': 4.5,
    'tete': 8.0,
}

# L'ancien mannequin, pour la comparaison a hauteur identique (px du cadre).
ANCIEN = {
    'hanche': (108.0, 0.0),         # cheville 207 moins jambe 99
    'genou': (158.0, 0.0),
    'cheville': (207.0, 0.0),
    'orteils': (215.0, 30.0),
    'lombaire': (108.0, 0.0),       # l'ancien modele n'a pas de segment lombaire
    'epaule': (67.0, 0.0),          # 41 px au-dessus de la hanche
    'coude': (95.0, 0.0),
    'poignet': (121.0, 0.0),
    'main': (121.0, 0.0),
    'sommet': (28.0, 0.0),
}


def x(avant_mm):
    return CENTRE + avant_mm * ECHELLE


def y(hauteur_mm):
    return SOL - hauteur_mm * ECHELLE


def point(cle):
    return (x(NOUVEAU[cle][1]), y(NOUVEAU[cle][0]))


def trait(a, b, largeur, couleur='#e8e8e8', contour='#12100e'):
    """Un segment epais avec un contour sombre : c'est ce qui separe les
    volumes sans changer la geometrie."""
    return ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
            'stroke-width="%.1f" stroke-linecap="round"/>'
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
            'stroke-width="%.1f" stroke-linecap="round"/>'
            % (a[0], a[1], b[0], b[1], contour, largeur + 2.0,
               a[0], a[1], b[0], b[1], couleur, largeur))


def cercle(p, r, couleur):
    return ('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>'
            % (p[0], p[1], r, couleur))


def _entete():
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240" '
            'viewBox="0 0 320 240">'
            '<rect width="320" height="240" fill="#201c1a"/>'
            '<path d="M60 %.1fH260" stroke="#514943" stroke-width="2"/>' % SOL)


def _tete(centre_x, sommet_y):
    """La tete : une ellipse dont le HAUT touche le sommet.

    Le cou doit ensuite relier l'epaule au BAS de cette ellipse, sinon la tete
    flotte — c'est le defaut qu'avait la premiere version de cette planche.
    """
    ry = RAYONS['tete'] * 1.15
    return ('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="#e8e8e8" '
            'stroke="#12100e" stroke-width="2"/>'
            % (centre_x, sommet_y + ry, RAYONS['tete'], ry))


def bas_de_la_tete(sommet_y):
    return sommet_y + RAYONS['tete'] * 1.15 * 2



def profil_nouveau():
    m = {cle: point(cle) for cle in NOUVEAU}
    corps = [
        trait(m['hanche'], m['genou'], RAYONS['cuisse'] * 2),
        trait(m['genou'], m['cheville'], RAYONS['tibia'] * 2),
        trait(m['cheville'], m['metatarses'], RAYONS['pied'] * 2),
        trait(m['hanche'], m['lombaire'], RAYONS['tronc_bas'] * 2),
        trait(m['lombaire'], m['epaule'], RAYONS['tronc_haut'] * 2),
        trait(m['epaule'], m['coude'], RAYONS['bras'] * 2, '#bdbab7'),
        trait(m['coude'], m['poignet'], RAYONS['avant_bras'] * 2, '#bdbab7'),
        trait(m['poignet'], m['main'], RAYONS['avant_bras'] * 1.8, '#bdbab7'),
    ]
    cou = (m['epaule'][0], bas_de_la_tete(m['sommet'][1]))
    corps.append(trait(m['epaule'], cou, RAYONS['cou'] * 2))
    corps.append(_tete(m['sommet'][0], m['sommet'][1]))
    centres = ''.join(cercle(p, 1.8, '#d8b06f') for p in m.values())
    return _entete() + ''.join(corps) + '<g class="centres">' + centres \
        + '</g></svg>'


def face_nouveau():
    m = {cle: point(cle) for cle in NOUVEAU}
    corps = [
        trait(m['hanche'], m['lombaire'], RAYONS['tronc_bas'] * 2.6),
        trait(m['lombaire'], m['epaule'], RAYONS['tronc_haut'] * 3.2),
    ]
    for signe in (-1, 1):
        ep = (CENTRE + signe * LARGEURS['epaule'] * ECHELLE, m['epaule'][1])
        co = (CENTRE + signe * LARGEURS['coude'] * ECHELLE, m['coude'][1])
        po = (CENTRE + signe * LARGEURS['poignet'] * ECHELLE, m['poignet'][1])
        ha = (CENTRE + signe * LARGEURS['hanche'] * ECHELLE, m['hanche'][1])
        ge = (CENTRE + signe * LARGEURS['genou'] * ECHELLE, m['genou'][1])
        ch = (CENTRE + signe * LARGEURS['cheville'] * ECHELLE, m['cheville'][1])
        corps.append(trait(ep, co, RAYONS['bras'] * 2, '#bdbab7'))
        corps.append(trait(co, po, RAYONS['avant_bras'] * 2, '#bdbab7'))
        corps.append(trait(ha, ge, RAYONS['cuisse'] * 2))
        corps.append(trait(ge, ch, RAYONS['tibia'] * 2))
        # Le pied, de face : vu en raccourci, de la cheville au sol.
        corps.append(trait(ch, (ch[0], y(0.0)), RAYONS['pied'] * 2.6))
    cou = (CENTRE, bas_de_la_tete(m['sommet'][1]))
    corps.append(trait((CENTRE, m['epaule'][1]), cou, RAYONS['cou'] * 2))
    corps.append(_tete(CENTRE, m['sommet'][1]))
    # Les centres articulaires se placent sur les LARGEURS, pas sur les
    # coordonnees de profil : c'etait le defaut de la premiere version.
    centres = ''
    for cle in ('epaule', 'coude', 'poignet', 'hanche', 'genou', 'cheville'):
        for signe in (-1, 1):
            centres += cercle((CENTRE + signe * LARGEURS[cle] * ECHELLE,
                               y(NOUVEAU[cle][0])), 1.8, '#d8b06f')
    centres += cercle((CENTRE, y(NOUVEAU['sommet'][0])), 1.8, '#d8b06f')
    return _entete() + ''.join(corps) + '<g class="centres">' + centres \
        + '</g></svg>'


def profil_ancien():
    """L'ancien mannequin, ramene a la MEME hauteur de dessin.

    L'ancien fait 187 px du sol au sommet ; le nouveau 183. On met les deux a la
    meme hauteur pour que l'oeil compare les PROPORTIONS et non l'echelle.
    """
    facteur = 183.0 / (215.0 - 28.0)

    def px(couple):
        return (CENTRE + couple[1] * facteur,
                SOL - (215.0 - couple[0]) * facteur)

    m = {cle: px(v) for cle, v in ANCIEN.items()}
    corps = [
        trait(m['hanche'], m['genou'], 11),
        trait(m['genou'], m['cheville'], 7.5),
        trait(m['cheville'], m['orteils'], 8),
        trait(m['hanche'], m['lombaire'], 10),
        trait(m['lombaire'], m['epaule'], 15),
        trait(m['epaule'], m['coude'], 7.5, '#bdbab7'),
        trait(m['coude'], m['poignet'], 7, '#bdbab7'),
        trait(m['poignet'], m['main'], 6, '#bdbab7'),
    ]
    haut_cou = m['sommet'][0], m['sommet'][1] + 20
    corps.append(trait(m['epaule'], haut_cou, 8))
    corps.append('<ellipse cx="%.1f" cy="%.1f" rx="8" ry="9" fill="#e8e8e8" '
                 'stroke="#12100e" stroke-width="2"/>'
                 % (m['sommet'][0], m['sommet'][1] + 10))
    centres = ''.join(cercle(p, 1.8, '#d8b06f') for p in m.values())
    return _entete() + ''.join(corps) + '<g class="centres">' + centres \
        + '</g></svg>'



def ecrit(nom, contenu):
    chemin = os.path.join(SORTIE, nom)
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write(contenu)
    return nom


def page():
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    # On ecrit les SVG sur disque (utiles pour les relire ou les transmettre)...
    svg_profil = profil_nouveau()
    svg_face = face_nouveau()
    svg_ancien = profil_ancien()
    ecrit('planche_profil.svg', svg_profil)
    ecrit('planche_face.svg', svg_face)
    ecrit('planche_ancien.svg', svg_ancien)
    # ...mais on les INCLUT AUSSI DANS LA PAGE, en clair. POURQUOI : un SVG
    # charge par <img> est isole, le CSS de la page ne peut pas atteindre ses
    # elements internes — le bouton « masquer les centres » ne faisait donc rien
    # (defaut signale par ChatGPT). En inline, il fonctionne. Nos SVG n'ont pas
    # de <style> interne, donc aucun risque de conflit entre eux.

    intro = (
        'Trois vues, sans animation. Les proportions viennent du modele OpenSim '
        '(femur 43,9 px, tibia 42,9, tronc 57,2 en projection sagittale, '
        'epaule-poignet 57,8), avec un facteur d echelle unique de 0,107237 '
        'px/mm pour une hauteur de 183 px. La tete et le cou sont estimes : le '
        'modele n a pas de corps tete.')
    legende_nouveau = ('Jambes 86,8 px, tronc 57,2, bras 57,8. Les centres '
                       'articulaires sont en ambre.')
    legende_face = ('Epaules 36,5 px entre les centres, bassin 16,6. Les pieds '
                    'sont presque joints : c est la posture neutre du modele.')
    legende_ancien = ('Jambes 99 px, tronc 41, bras 54. Meme hauteur de dessin, '
                      'pour comparer les proportions et non l echelle.')

    return '''<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<title>NIMM — planche du mannequin</title>
<style>
body{background:#121010;color:#e8e8e8;font-family:system-ui,sans-serif;
     margin:0;padding:24px;line-height:1.5}
h1{font-size:1.15rem;margin:0 0 4px}
p.intro{color:#888;font-size:.85rem;margin:0 0 18px;max-width:78ch}
.rangee{display:flex;gap:16px;flex-wrap:wrap}
figure{margin:0;background:#1a1614;border:1px solid #3a3530;
       border-radius:12px;padding:12px}
figcaption{font-weight:600;margin-bottom:8px;font-size:.9rem}
img,svg{display:block;border-radius:8px;background:#201c1a}
.legende{color:#777;font-size:.75rem;margin:8px 0 0;max-width:44ch}
button{background:#2a2422;color:#e8e8e8;border:1px solid #4a423d;
       border-radius:8px;padding:8px 14px;font-size:.85rem;cursor:pointer;
       margin-bottom:16px}
button:focus{outline:2px solid #d8b06f;outline-offset:2px}
.masque .centres{display:none}
</style></head><body>
<h1>NIMM — le mannequin du coach, planche statique</h1>
<p class="intro">''' + intro + '''</p>
<button id="bouton" type="button">Masquer les centres articulaires</button>
<div class="rangee" id="rangee">
<figure><figcaption>Nouveau, profil</figcaption>
''' + svg_profil + '''
<p class="legende">''' + legende_nouveau + '''</p></figure>
<figure><figcaption>Nouveau, face</figcaption>
''' + svg_face + '''
<p class="legende">''' + legende_face + '''</p></figure>
<figure><figcaption>Ancien, profil</figcaption>
''' + svg_ancien + '''
<p class="legende">''' + legende_ancien + '''</p></figure>
</div>
<script>
const b = document.getElementById("bouton");
const r = document.getElementById("rangee");
b.addEventListener("click", () => {
  const masque = r.classList.toggle("masque");
  b.textContent = masque ? "Afficher les centres articulaires"
    : "Masquer les centres articulaires";
});
</script>
</body></html>
'''


def main():
    chemin = os.path.join(SORTIE, 'planche_mannequin.html')
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write(page())
    print('Page : ' + chemin)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())

