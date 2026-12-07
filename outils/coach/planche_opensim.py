# -*- coding: utf-8 -*-
"""Nouvelle planche statique, pilotee par les VALEURS DEFINITIVES OpenSim.

USAGE
    python outils/coach/planche_opensim.py

Ecrit frontend/coach_anim/planche_opensim.html (+ les SVG), ouvrable d'un
double-clic. NE TOUCHE PAS au gabarit du moteur : c'est un jeu de positions en
dur, pour REGARDER les proportions et valider les chiffres.

POURQUOI UNE NOUVELLE PLANCHE
    Les valeurs ci-dessous sortent du modele OpenSim lui-meme (outil
    verif_opensim.py), pas de notre extracteur XML. Elles corrigent surtout la
    vue de FACE, dont plusieurs largeurs etaient restees fausses (cheville 1,8 mm,
    coude 90, poignet 75) alors que le modele donne cheville 77,0, coude 160,4,
    poignet 200,1 mm.

PROVENANCE (a reporter dans le rapport)
    Modele RajagopalLaiUhlrich2023.osim, SHA-256 8f30d0b6...d22ec,
    OpenSim 4.5.2, posture par defaut (initSystem), valeurs en mm.
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
SORTIE = os.path.join(RACINE, 'frontend', 'coach_anim')

ECHELLE = 0.107237      # px par mm (183 px / 1706.5 mm) — inchange
SOL = 222.0
CENTRE = 160.0

# [M] = MESURE OpenSim ; [E] = ESTIME (le modele n'a pas de corps tete).
# hauteur = y au-dessus du sol (mm) ; avant = x relatif a la hanche (mm, + = avant)
PROFIL = {
    'hanche': (861.5, 0.0),            # [M]
    'genou': (451.9, -4.5),            # [M]
    'cheville': (55.4, -6.4),          # [M]
    'sous_astragalienne': (13.5, -55.2),   # [M]
    'metatarses': (11.5, 123.6),       # [M]
    'lombaire': (1021.5, -44.4),       # [M]
    'epaule': (1393.0, -41.3),         # [M]
    'coude': (1106.7, -28.1),          # [M]
    'poignet': (857.9, -43.6),         # [M]
    'main': (817.9, -48.6),            # [E] bout de main, ~40 mm sous le poignet
    'sommet': (1706.5, -44.4),         # [E] C7 + 250 mm
}

# Largeur [M] depuis l'axe du corps (mm), pour la vue de FACE (corrigees OpenSim).
LATERAL = {
    'hanche': 77.3,
    'genou': 75.5,
    'cheville': 77.0,
    'epaule': 170.0,
    'coude': 160.4,
    'poignet': 200.1,
    'metatarses': 86.0,
}

RAYONS = {
    'cuisse': 6.5, 'tibia': 5.0, 'tronc_bas': 9.0, 'tronc_haut': 11.0,
    'cou': 4.0, 'bras': 4.5, 'avant_bras': 4.0, 'pied': 4.5, 'tete': 8.0,
}


def x(avant_mm):
    return CENTRE + avant_mm * ECHELLE


def y(hauteur_mm):
    return SOL - hauteur_mm * ECHELLE


def pt(cle):
    return (x(PROFIL[cle][1]), y(PROFIL[cle][0]))


def trait(a, b, largeur, couleur='#e8e8e8', contour='#12100e'):
    return ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
            'stroke-width="%.1f" stroke-linecap="round"/>'
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
            'stroke-width="%.1f" stroke-linecap="round"/>'
            % (a[0], a[1], b[0], b[1], contour, largeur + 2.0,
               a[0], a[1], b[0], b[1], couleur, largeur))


def cercle(p, r, couleur):
    return '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (p[0], p[1], r, couleur)


def entete():
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240" '
            'viewBox="0 0 320 240">'
            '<rect width="320" height="240" fill="#201c1a"/>'
            '<path d="M60 %.1fH260" stroke="#514943" stroke-width="2"/>' % SOL)


def tete(centre_x, sommet_y):
    ry = RAYONS['tete'] * 1.15
    return ('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="#e8e8e8" '
            'stroke="#12100e" stroke-width="2"/>'
            % (centre_x, sommet_y + ry, RAYONS['tete'], ry))


def bas_tete(sommet_y):
    return sommet_y + RAYONS['tete'] * 1.15 * 2


def profil():
    m = {c: pt(c) for c in PROFIL}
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
    cou = (m['epaule'][0], bas_tete(m['sommet'][1]))
    corps.append(trait(m['epaule'], cou, RAYONS['cou'] * 2))
    corps.append(tete(m['sommet'][0], m['sommet'][1]))
    centres = ''.join(cercle(p, 1.8, '#d8b06f') for p in m.values())
    return entete() + ''.join(corps) + '<g class="centres">' + centres + '</g></svg>'


def face():
    m = {c: pt(c) for c in PROFIL}
    corps = [
        trait(m['hanche'], m['lombaire'], RAYONS['tronc_bas'] * 2.6),
        trait(m['lombaire'], m['epaule'], RAYONS['tronc_haut'] * 3.2),
    ]
    for s in (-1, 1):
        ep = (CENTRE + s * LATERAL['epaule'] * ECHELLE, m['epaule'][1])
        co = (CENTRE + s * LATERAL['coude'] * ECHELLE, m['coude'][1])
        po = (CENTRE + s * LATERAL['poignet'] * ECHELLE, m['poignet'][1])
        ha = (CENTRE + s * LATERAL['hanche'] * ECHELLE, m['hanche'][1])
        ge = (CENTRE + s * LATERAL['genou'] * ECHELLE, m['genou'][1])
        ch = (CENTRE + s * LATERAL['cheville'] * ECHELLE, m['cheville'][1])
        corps.append(trait(ep, co, RAYONS['bras'] * 2, '#bdbab7'))
        corps.append(trait(co, po, RAYONS['avant_bras'] * 2, '#bdbab7'))
        corps.append(trait(ha, ge, RAYONS['cuisse'] * 2))
        corps.append(trait(ge, ch, RAYONS['tibia'] * 2))
        corps.append(trait(ch, (ch[0], y(0.0)), RAYONS['pied'] * 2.6))
    cou = (CENTRE, bas_tete(m['sommet'][1]))
    corps.append(trait((CENTRE, m['epaule'][1]), cou, RAYONS['cou'] * 2))
    corps.append(tete(CENTRE, m['sommet'][1]))
    centres = ''
    for cle in ('epaule', 'coude', 'poignet', 'hanche', 'genou', 'cheville'):
        for s in (-1, 1):
            centres += cercle((CENTRE + s * LATERAL[cle] * ECHELLE,
                               y(PROFIL[cle][0])), 1.8, '#d8b06f')
    centres += cercle((CENTRE, y(PROFIL['sommet'][0])), 1.8, '#d8b06f')
    return entete() + ''.join(corps) + '<g class="centres">' + centres + '</g></svg>'


def tables():
    lp = []
    for cle, (h, av) in PROFIL.items():
        tag = '[E]' if cle in ('main', 'sommet') else '[M]'
        lp.append('<tr><td>%s</td><td>%s</td><td>%.1f</td><td>%+.1f</td>'
                  '<td>%.1f</td><td>%+.1f</td></tr>'
                  % (cle, tag, h, av, h * ECHELLE, av * ECHELLE))
    ll = ''.join('<tr><td>%s</td><td>%.1f</td><td>%.1f</td></tr>'
                 % (k, v, v * ECHELLE) for k, v in LATERAL.items())
    return ''.join(lp), ll


def page():
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    sp = profil()
    sf = face()
    with io.open(os.path.join(SORTIE, 'planche_opensim_profil.svg'), 'w',
                 encoding='utf-8') as f:
        f.write(sp)
    with io.open(os.path.join(SORTIE, 'planche_opensim_face.svg'), 'w',
                 encoding='utf-8') as f:
        f.write(sf)
    lp, ll = tables()
    css = ('body{background:#121010;color:#e8e8e8;font-family:system-ui,sans-serif;'
           'margin:0;padding:24px;line-height:1.5}'
           'h1{font-size:1.15rem;margin:0 0 4px}'
           'h2{font-size:.95rem;margin:22px 0 6px;color:#d8b06f}'
           'p.intro{color:#888;font-size:.85rem;margin:0 0 18px;max-width:80ch}'
           '.rangee{display:flex;gap:16px;flex-wrap:wrap}'
           'figure{margin:0;background:#1a1614;border:1px solid #3a3530;'
           'border-radius:12px;padding:12px}'
           'figcaption{font-weight:600;margin-bottom:8px;font-size:.9rem}'
           'svg{display:block;border-radius:8px;background:#201c1a}'
           'table{border-collapse:collapse;font-size:.82rem;margin:4px 0 8px}'
           'th,td{border:1px solid #3a3530;padding:3px 9px;text-align:right}'
           'th{color:#d8b06f}td:first-child,th:first-child{text-align:left}'
           'button{background:#2a2422;color:#e8e8e8;border:1px solid #4a423d;'
           'border-radius:8px;padding:8px 14px;cursor:pointer;margin-bottom:16px}'
           'button:focus{outline:2px solid #d8b06f;outline-offset:2px}'
           '.masque .centres{display:none}')
    intro = ('Valeurs lues dans le modele OpenSim lui-meme (OpenSim 4.5.2, '
             'RajagopalLaiUhlrich2023, posture par defaut). [M] = mesure, '
             '[E] = estime (le modele n a pas de corps tete). Echelle unique '
             '0,107237 px/mm pour 183 px. Ne touche pas au gabarit du moteur : '
             'c est une planche de controle.')
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
            '<title>NIMM - planche OpenSim</title><style>' + css + '</style></head><body>'
            '<h1>NIMM - planche OpenSim, valeurs definitives</h1>'
            '<p class="intro">' + intro + '</p>'
            '<button id="bouton" type="button">Masquer les centres articulaires</button>'
            '<div class="rangee" id="rangee">'
            '<figure><figcaption>Profil (sagittal)</figcaption>' + sp + '</figure>'
            '<figure><figcaption>Face (largeurs corrigees)</figcaption>' + sf + '</figure>'
            '</div>'
            '<h2>Centres articulaires - profil (mm et px)</h2>'
            '<table><tr><th>articulation</th><th></th><th>haut (mm)</th>'
            '<th>avant (mm)</th><th>haut (px)</th><th>avant (px)</th></tr>'
            + lp + '</table>'
            '<h2>Largeurs de face, depuis l axe du corps</h2>'
            '<table><tr><th>articulation</th><th>largeur (mm)</th>'
            '<th>largeur (px)</th></tr>' + ll + '</table>'
            '<script>var b=document.getElementById("bouton"),'
            'r=document.getElementById("rangee");'
            'b.addEventListener("click",function(){'
            'var m=r.classList.toggle("masque");'
            'b.textContent=m?"Afficher les centres articulaires":'
            '"Masquer les centres articulaires";});</script>'
            '</body></html>')


def main():
    chemin = os.path.join(SORTIE, 'planche_opensim.html')
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write(page())
    print('Page : ' + chemin)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
