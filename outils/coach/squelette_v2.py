# -*- coding: utf-8 -*-
"""Nouveau squelette (2c) : cinematique directe + validation des POSTURES ELEMENTAIRES.

USAGE
    python outils/coach/squelette_v2.py

Lit `gabarit_v2.json` (bassin racine, membres independants, pied a 2 segments +
orteils, poignet + main), calcule la cinematique directe depuis le bassin, et
genere une page `frontend/coach_anim/postures_v2.html` qui montre :
    - la posture NEUTRE (debout) ;
    - chaque articulation ISOLEE a un angle de test (hanche, genou, cheville,
      orteils, epaule, coude, poignet).

Et surtout, il VERIFIE que chaque articulation tourne DANS LE BON SENS, en
comparant le deplacement du point distal au signe mesure par OpenSim
(docs/coach_opensim.md, section 6). Une posture qui va du mauvais cote est
signalee ERR : c'est la validation qu'on veut, avant toute animation.

CE MODULE NE TOUCHE PAS au moteur en service (cinematique.py, poses.py,
contraintes.py, generer.py). Il est additif : l'application reste fonctionnelle.
"""
import io
import json
import math
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
GABARIT = os.path.join(RACINE, 'outils', 'coach', 'gabarit_v2.json')
SORTIE = os.path.join(RACINE, 'frontend', 'coach_anim')

# Origine du bassin dans le cadre 320x240 (place pour que les pieds tombent bas).
BASSIN = (150.0, 130.0)
SOL = 218.0


def charge(chemin):
    with io.open(chemin, 'r', encoding='utf-8') as f:
        return json.load(f)


def rotation(dx, dy, angle_deg):
    """Angle positif = sens horaire a l'ecran (repere y vers le bas)."""
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return (dx * c - dy * s, dx * s + dy * c)


def ordre_topologique(segments):
    """Les segments, parents AVANT enfants (le bassin d'abord)."""
    ordre = []
    restants = dict(segments)
    while restants:
        progres = False
        for nom in list(restants):
            parent = restants[nom].get('parent')
            if parent is None or parent in ordre:
                ordre.append(nom)
                del restants[nom]
                progres = True
        if not progres:
            raise ValueError('cycle dans la hierarchie : ' + ', '.join(restants))
    return ordre


def fk(gabarit, origine, angles=None):
    """Cinematique directe depuis le bassin.

    angles : {nom_segment: angle en degres de la COORDONNEE (positif = sens + du
    modele OpenSim)}. La conversion vers la rotation a l'ecran se fait par
    `signe` (un facteur par segment), au seul endroit ou elle vit.

    Rend (points, cumuls) : points[nom] = extremite DISTALE du segment ;
    cumuls[nom] = angle absolu dans le monde.
    """
    segments = gabarit['segments']
    angles = angles or {}
    points = {'bassin': (float(origine[0]), float(origine[1]))}
    cumuls = {'bassin': 0.0}
    for nom in ordre_topologique(segments):
        if nom == 'bassin':
            continue
        s = segments[nom]
        parent = s['parent']
        local = float(angles.get(nom, 0.0))
        cumuls[nom] = cumuls[parent] + float(s.get('signe', 1)) * local
        rx, ry = s['neutre']
        dx, dy = rotation(rx, ry, cumuls[nom])
        long = float(s.get('longueur', 0.0))
        px, py = points[parent]
        points[nom] = (px + dx * long, py + dy * long)
    return points, cumuls


def point_contact_pied(gabarit, points, cumuls, nom):
    """Un point de contact du pied (talon/pointe), dans le repere du monde."""
    pied = gabarit['segments']['pied']
    lx, ly = pied['points_contact'][nom]
    dx, dy = rotation(float(lx), float(ly), cumuls.get('pied', 0.0))
    ax, ay = points['tibia']          # points[tibia] = la cheville
    return (ax + dx, ay + dy)


# ══════════════════════════════════════════
# 2. LE RENDU D'UNE POSTURE
# ══════════════════════════════════════════

EPAISSEUR = {
    'tronc': 20, 'cuisse': 15, 'tibia': 11, 'bras': 9, 'avant_bras': 8,
    'cou': 6, 'pied': 8, 'orteils': 6, 'bassin': 0, 'main': 7,
}
COULEUR = {'bras': '#bdbab7', 'avant_bras': '#bdbab7', 'main': '#bdbab7',
           'poignet': '#bdbab7'}


def _ligne(a, b, w, couleur):
    return ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
            'stroke-width="%.1f" stroke-linecap="round"/>'
            % (a[0], a[1], b[0], b[1], couleur, w))


def svg_posture(gabarit, points, cumuls, joint_test=None):
    """Un squelette en trait epais, articulations en ambre. Style simple, lisible."""
    seg = gabarit['segments']
    p = ['<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240" '
         'viewBox="0 0 320 240">',
         '<rect width="320" height="240" fill="#201c1a"/>',
         '<path d="M40 %.1fH280" stroke="#514943" stroke-width="2"/>' % SOL]
    # Contour sombre sous le trait clair pour detacher les volumes.
    for nom, s in seg.items():
        if nom == 'bassin' or nom == 'tete':
            continue
        parent = s['parent']
        a, b = points[parent], points[nom]
        w = EPAISSEUR.get(nom, 8)
        coul = COULEUR.get(nom, '#e8e8e8')
        p.append(_ligne(a, b, w + 2, '#12100e'))
        p.append(_ligne(a, b, w, coul))
    # La semelle du pied : du talon a la pointe.
    talon = point_contact_pied(gabarit, points, cumuls, 'talon')
    pointe = points['pied']
    p.append(_ligne(talon, pointe, 4, '#12100e'))
    p.append(_ligne(talon, pointe, 2, '#e8e8e8'))
    # La tete : une ellipse posee au sommet du cou.
    tete = seg['tete']
    cx, cy = points['tete']
    h = float(tete.get('hauteur', 24))
    large = float(tete.get('largeur', 22))
    p.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="#e8e8e8" '
             'stroke="#12100e" stroke-width="2"/>'
             % (cx, cy - h / 2.0, large / 2.0, h / 2.0))
    # Les articulations.
    for nom, pos in points.items():
        if nom == 'bassin':
            continue
        r = 2.6 if nom == joint_test else 1.8
        coul = '#e0a94f' if nom == joint_test else '#d8b06f'
        p.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>'
                 % (pos[0], pos[1], r, coul))
    p.append('</svg>')
    return ''.join(p)


# ══════════════════════════════════════════
# 3. LES POSTURES ELEMENTAIRES, ET LEUR VERIFICATION
# ══════════════════════════════════════════

# Chaque posture isole UNE articulation. `axe` et `sens_attendu` viennent des
# signes mesures par OpenSim (docs/coach_opensim.md § 6) :
#   hanche+ -> jambe en avant (+x) ; genou+ -> tibia en arriere (-x) ;
#   cheville+ -> pied qui monte (-y) ; orteils+ -> orteils qui plongent (+y) ;
#   epaule+/coude+ -> main en avant (+x).
POSTURES = [
    {'seg': 'cuisse', 'angle': 60, 'cible': 'cuisse', 'axe': 'x',
     'sens_attendu': +1, 'titre': 'Hanche +60 (flexion)', 'attendu': 'genou vers l avant'},
    {'seg': 'tibia', 'angle': 60, 'cible': 'tibia', 'axe': 'x',
     'sens_attendu': -1, 'titre': 'Genou +60 (flexion)', 'attendu': 'tibia vers l arriere'},
    {'seg': 'pied', 'angle': 30, 'cible': 'orteils', 'axe': 'y',
     'sens_attendu': -1, 'titre': 'Cheville +30 (dorsiflexion)', 'attendu': 'pied qui monte'},
    {'seg': 'orteils', 'angle': 20, 'cible': 'orteils', 'axe': 'y',
     'sens_attendu': +1, 'titre': 'Orteils +20 (flexion plantaire)', 'attendu': 'orteils qui plongent'},
    {'seg': 'bras', 'angle': 60, 'cible': 'main', 'axe': 'x',
     'sens_attendu': +1, 'titre': 'Epaule +60 (flexion)', 'attendu': 'bras en avant'},
    {'seg': 'avant_bras', 'angle': 60, 'cible': 'main', 'axe': 'x',
     'sens_attendu': +1, 'titre': 'Coude +60 (flexion)', 'attendu': 'avant-bras en avant'},
    {'seg': 'poignet', 'angle': 30, 'cible': 'main', 'axe': 'x',
     'sens_attendu': +1, 'titre': 'Poignet +30 (flexion)', 'attendu': 'main en avant'},
]

DIR = {('x', 1): 'avant', ('x', -1): 'arriere', ('y', 1): 'bas', ('y', -1): 'haut'}


def evalue(gabarit):
    """Joue chaque posture et verifie sens + amplitude + mouvement reel."""
    pts0, cum0 = fk(gabarit, BASSIN, {})
    resultats = []
    for post in POSTURES:
        s = gabarit['segments'][post['seg']]
        amp = s.get('amplitude') or {}
        ang = float(post['angle'])
        dans = (amp.get('min') is None or amp['min'] <= ang <= amp['max'])
        pts1, cum1 = fk(gabarit, BASSIN, {post['seg']: ang})
        cible = post['cible']
        b, a = pts0[cible], pts1[cible]
        d = (a[0] - b[0], a[1] - b[1])
        val = d[0] if post['axe'] == 'x' else d[1]
        bouge = math.hypot(d[0], d[1]) > 0.5
        signe_ok = (val * post['sens_attendu']) > 0
        ok = dans and bouge and signe_ok
        resultats.append({
            'post': post, 'points': pts1, 'cumuls': cum1, 'delta': d,
            'val': val, 'dans': dans, 'bouge': bouge,
            'signe_ok': signe_ok, 'ok': ok,
        })
    return pts0, cum0, resultats


def page(gabarit, pts0, cum0, resultats):
    svg_neutre = svg_posture(gabarit, pts0, cum0, None)
    figures = []
    for r in resultats:
        post = r['post']
        svg = svg_posture(gabarit, r['points'], r['cumuls'], post['seg'])
        badge = 'OK' if r['ok'] else 'ERR'
        coul = '#6fa86f' if r['ok'] else '#d06a5a'
        detail = ('deplacement %+.1f px (%s attendu : %s)%s'
                  % (r['val'], DIR[(post['axe'], post['sens_attendu'])],
                     post['attendu'],
                     '' if r['dans'] else ' - HORS AMPLITUDE'))
        figures.append(
            '<figure><figcaption>' + post['titre'] + '</figcaption>' + svg
            + '<p class="badge" style="color:%s">%s</p>' % (coul, badge)
            + '<p class="det">' + detail + '</p></figure>')
    css = ('body{background:#121010;color:#e8e8e8;font-family:system-ui,sans-serif;'
           'margin:0;padding:24px;line-height:1.5}'
           'h1{font-size:1.15rem;margin:0 0 4px}'
           'h2{font-size:.95rem;margin:20px 0 6px;color:#d8b06f}'
           'p.intro{color:#888;font-size:.85rem;margin:0 0 18px;max-width:82ch}'
           '.rangee{display:flex;gap:14px;flex-wrap:wrap}'
           'figure{margin:0;background:#1a1614;border:1px solid #3a3530;'
           'border-radius:12px;padding:10px}'
           'figcaption{font-weight:600;margin-bottom:6px;font-size:.85rem}'
           'svg{display:block;border-radius:8px;background:#201c1a}'
           '.badge{font-weight:700;margin:6px 0 0;font-size:.9rem}'
           '.det{color:#8a8a8a;font-size:.72rem;margin:2px 0 0;max-width:42ch}')
    intro = ('Squelette 2c : bassin racine, pied a 2 segments + orteils, poignet '
             '+ main. Valeurs et signes OpenSim (docs/coach_opensim.md). Chaque '
             'vue isole UNE articulation et verifie que le point distal part du '
             'bon cote. Vert = coherent avec OpenSim ; rouge = a corriger.')
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
            '<title>NIMM - postures elementaires v2</title><style>' + css
            + '</style></head><body>'
            '<h1>NIMM - squelette 2c, postures elementaires</h1>'
            '<p class="intro">' + intro + '</p>'
            '<h2>Posture neutre (debout)</h2>'
            '<div class="rangee"><figure><figcaption>Neutre</figcaption>'
            + svg_neutre + '</figure></div>'
            '<h2>Articulations isolees (test de sens)</h2>'
            '<div class="rangee">' + ''.join(figures) + '</div>'
            '</body></html>')


def main():
    gabarit = charge(GABARIT)
    pts0, cum0, resultats = evalue(gabarit)
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    chemin = os.path.join(SORTIE, 'postures_v2.html')
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write(page(gabarit, pts0, cum0, resultats))
    print('Postures elementaires du squelette 2c :')
    toutes = True
    for r in resultats:
        post = r['post']
        etat = 'OK ' if r['ok'] else 'ERR'
        print('  [%s] %-34s depl=%+6.1f px  %s'
              % (etat, post['titre'], r['val'],
                 'dans amplitude' if r['dans'] else 'HORS AMPLITUDE'))
        toutes = toutes and r['ok']
    print('')
    print('Page : ' + chemin)
    print('DONE' if toutes else 'ATTENTION : au moins une posture est ERR')
    return 0 if toutes else 1


if __name__ == '__main__':
    sys.exit(main())
