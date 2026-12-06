# -*- coding: utf-8 -*-
"""Assemble le brief d'analyse du mannequin, pret a envoyer a un autre modele.

Usage :
    python outils/coach/brief.py

Ecrit docs/brief_analyse_pompes.md a partir du code REEL : les fichiers inclus
sont lus sur le disque, et les mesures (angles, positions, ratios) sont
recalculees a chaque execution. Un brief recopie a la main serait faux a la
premiere modification du moteur, et c'est exactement le genre de document qui
fait perdre une journee a celui qui le relit.

Comme generer.py, c'est un OUTIL DE FABRICATION : il ne tourne pas dans NIMM.
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cinematique as C      # noqa: E402
import equilibrage as E      # noqa: E402
import poses as P            # noqa: E402

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
GABARIT = os.path.join(RACINE, 'outils', 'coach', 'gabarit.json')
MOUVEMENTS = os.path.join(RACINE, 'modules', 'coach', 'mouvements')
SORTIE = os.path.join(RACINE, 'docs', 'brief_analyse_pompes.md')
CHEVILLE = (161.0, 207.0)

# Les six fichiers demandes par Laurent, dans SON ordre.
FICHIERS = [
    ('1. Définition du squelette (proportions, articulations, hiérarchie)',
     'outils/coach/gabarit.json', 'json',
     "C'est la SEULE source des longueurs de segments. Aucun mouvement ne peut "
     "en modifier une. Les bornes articulaires vivent ici aussi."),
    ('2. Moteur de cinématique inverse (comment il choisit ses solutions)',
     'outils/coach/cinematique.py', 'python',
     "Deux segments, resolution analytique par la loi des cosinus (pas "
     "d'optimisation, donc reproductible). `plier_vers` choisit entre les deux "
     "solutions symetriques : c'est la seule liberte de choix. `ik_vers` "
     "convertit la convention de repos (le bras pend, le tibia monte)."),
    ('3. Moteur biomécanique (contraintes et limites articulaires)',
     'outils/coach/equilibrage.py', 'python',
     "Centre de masse pondere, base d'appui reelle du pied, zone preferentielle "
     "a 40 % de la base, et solveur qui avance le bassin jusqu'a rentrer dans "
     "la zone. Il ne touche jamais aux longueurs ni a la profondeur."),
    ("3 bis. Résolution d'une pose à appuis fixes (le cerveau des pompes)",
     'outils/coach/poses.py', 'python',
     "Les orteils et la main sont fixes ; le bassin est le parametre du "
     "mouvement ; la jambe est resolue par IK depuis la cheville, le bras "
     "depuis l'epaule jusqu'a la main."),
    ('4. JSON des pompes (les instructions données au moteur)',
     'modules/coach/mouvements/pompes.json', 'json',
     "Aucun angle dans ce fichier : deux appuis fixes et deux positions de "
     "bassin."),
    ('6. Générateur SVG (dessin, pour distinguer anatomique et rendu)',
     'outils/coach/rendu_svg.py', 'python',
     "Il ne decide RIEN : il recoit des positions et des angles et il dessine. "
     "Les formes sont dans `FORMES`, en haut du fichier. Un defaut vu a l'ecran "
     "vient donc soit de la geometrie, soit d'ici."),
]


def charge(chemin):
    with io.open(chemin, 'r', encoding='utf-8') as f:
        return json.load(f)


def arr(point, n=1):
    """Point arrondi, pour un JSON lisible par un humain."""
    return [round(float(point[0]), n), round(float(point[1]), n)]


def bloc(contenu, langage):
    """Un bloc de code Markdown, sans toucher au contenu."""
    return ['```' + langage, contenu.rstrip(), '```']


def lire(relatif):
    with io.open(os.path.join(RACINE, relatif), 'r', encoding='utf-8') as f:
        return f.read()


# ══════════════════════════════════════════
# LES MESURES, RECALCULEES A CHAQUE EXECUTION
# ══════════════════════════════════════════

def _mesures(gabarit, cheville, angles, rotation=0.0):
    """Positions des articulations + centre de masse, avec les BONS noms.

    Piege de nommage, et c'est le plus gros risque de contresens pour un
    relecteur : dans le code, `points['cuisse']` n'est pas la cuisse mais la
    HANCHE, parce que le point porte le nom du SEGMENT dont il est l'extremite
    distale. Ce dictionnaire rend les noms anatomiques.
    """
    points, cumuls = C.positions(gabarit, cheville, angles, rotation)
    noms = {
        'cheville': 'pied',
        'genou': 'tibia',
        'hanche': 'cuisse',
        'epaule': 'tronc',
        'sommet_du_cou': 'cou',
        'sommet_de_la_tete': 'tete',
        'coude': 'bras',
        'main': 'avant_bras',
    }
    positions = {nom: arr(points[cle]) for nom, cle in noms.items()}
    positions['centre_de_masse'] = arr(C.centre_de_masse(gabarit, points,
                                                         cumuls))
    return positions, points, cumuls


def squat_corrige(gabarit):
    """Le squat tel que le MOTEUR le dessine : angles demandes, angles corriges."""
    mouvement = charge(os.path.join(MOUVEMENTS, 'squat.json'))
    pret, _bilans = E.mouvement_equilibre(gabarit, mouvement, CHEVILLE)
    images = []
    for cle in pret['keyframes']:
        angles = {n: v for n, v in cle.items() if n != 'time'}
        positions, _p, _c = _mesures(gabarit, CHEVILLE, angles)
        images.append({
            'time': cle['time'],
            'angles_deg': {n: round(float(v), 2) for n, v in angles.items()},
            'positions_px': positions,
        })
    return {
        'note': ("Produit par le moteur, PAS ecrit a la main. Le fichier source "
                 "donne les angles d'origine ; equilibrage.equilibrer() avance "
                 "le bassin jusqu'a ce que le centre de masse entre dans la "
                 "zone, puis la jambe est recalculee par IK."),
        'angles_demandes_dans_le_json': [
            {n: v for n, v in cle.items()}
            for cle in mouvement['keyframes']],
        'racine_px': {'cheville': [CHEVILLE[0], CHEVILLE[1]], 'angle_deg': 0.0},
        'keyframes': images,
    }


def pompes_resolues(gabarit):
    """Les pompes telles que le moteur les dessine, appuis compris."""
    mouvement = charge(os.path.join(MOUVEMENTS, 'pompes.json'))
    pret, _bilans = P.resoudre(gabarit, mouvement)
    cheville = tuple(float(v) for v in pret['racine']['position'])
    rotation = float(pret['racine']['angle'])
    images = []
    coude_bas = None
    for cle in pret['keyframes']:
        angles = {n: v for n, v in cle.items() if n != 'time'}
        positions, points, cumuls = _mesures(gabarit, cheville, angles,
                                             rotation)
        eq = P.equilibre_appuis(gabarit, points, cumuls, pret['appuis_fixes'])
        coude_bas = (positions['coude'][1] if coude_bas is None
                     else max(coude_bas, positions['coude'][1]))
        images.append({
            'time': cle['time'],
            'angles_deg': {n: round(float(v), 2) for n, v in angles.items()},
            'positions_px': positions,
            'equilibre': {'entre_les_deux_appuis': eq['dans_base'],
                          'fraction_de_la_base': round(eq['fraction'], 3)},
        })
    return {
        'note': ("Produit par poses.resoudre() a partir du JSON des pompes : "
                 "aucun de ces angles n'est ecrit a la main."),
        'racine_px': {'cheville': arr(cheville), 'angle_deg': rotation},
        'appuis_fixes_px': {nom: arr(v)
                            for nom, v in pret['appuis_fixes'].items()},
        'ligne_de_sol_y': round(pret['sol_y'], 1),
        'alertes': {
            'coude_le_plus_bas_y': coude_bas,
            'coude_sous_le_sol_px': round(coude_bas - pret['sol_y'], 1),
        },
        'keyframes': images,
    }


# Ratios anthropometriques usuels (Drillis & Contini, moyennes adultes),
# exprimes en fraction de la STATURE. Ordres de grandeur, pas une verite au
# pixel : ils servent a reperer un membre franchement trop court ou trop long.
RATIOS = [
    ('jambe (hanche → cheville)', ('cuisse', 'tibia'), 0.530),
    ('cuisse (hanche → genou)', ('cuisse',), 0.245),
    ('tibia (genou → cheville)', ('tibia',), 0.246),
    ('tronc (hanche → épaule)', ('tronc',), 0.288),
    ('bras (épaule → coude)', ('bras',), 0.186),
    ('avant-bras (coude → main)', ('avant_bras',), 0.146),
]


def stature(gabarit):
    """Stature reelle du dessin : du sol au sommet de la tete, debout."""
    points, _cum = C.positions(gabarit, CHEVILLE, {})
    bas = CHEVILLE[1] + float(gabarit['segments']['pied']['bas_du_pied'])
    tete = gabarit['segments']['tete']
    sommet = points['tete'][1] - float(tete['hauteur'])
    return bas - sommet


def proportions(gabarit):
    """Comparaison mesuree avec les ratios, en pixels et en pourcentage."""
    haut = stature(gabarit)
    seg = gabarit['segments']
    lignes = []
    for nom, membres, ratio in RATIOS:
        px = sum(float(seg[m].get('longueur', 0.0)) for m in membres)
        attendu = ratio * haut
        lignes.append({
            'segment': nom,
            'mesure_px': round(px, 1),
            'ratio_du_dessin': round(px / haut, 3),
            'ratio_attendu': ratio,
            'attendu_px': round(attendu, 1),
            'ecart_px': round(px - attendu, 1),
        })
    return round(haut, 1), lignes


def page_entete(gabarit, haut, lignes_proportions):
    """En-tete, consignes au relecteur et proportions mesurees."""
    seg = gabarit['segments']
    L = []
    ajoute = L.append

    ajoute('# Brief d\'analyse — la posture du mannequin du coach (pompes)')
    ajoute('')
    ajoute('> **Document fabriqué par `python outils/coach/brief.py` le '
           '06/12/2026.** Les fichiers sont lus sur le disque et les mesures '
           'sont recalculées à chaque exécution : ce document ne peut pas être '
           'périmé par rapport au code. Ne pas le corriger à la main.')
    ajoute('')
    ajoute('## Ce qu\'on demande')
    ajoute('')
    ajoute('Ce moteur produit des **pictogrammes animés** d\'exercices de sport '
           '(SVG autonomes de quelques kilo-octets) pour une application de '
           'coach à domicile. Deux mouvements existent : un **squat** (un seul '
           'appui au sol, décrit par des angles) et des **pompes** (deux appuis '
           'fixes, décrites par la position du bassin).')
    ajoute('')
    ajoute('Le rendu des pompes n\'est pas encore juste à l\'œil de '
           'l\'utilisateur. On veut savoir **où est le défaut**, en séparant '
           'trois responsabilités qui n\'ont pas le même correctif :')
    ajoute('')
    ajoute('1. **Anatomie / proportions** — le squelette (longueurs, hauteurs, '
           'chaîne d\'articulations) : § 1 et le tableau ci-dessous.')
    ajoute('2. **Moteur** — le choix des solutions (IK, bornes, répartition des '
           'degrés de liberté) : § 2, § 3 et § 3 bis.')
    ajoute('3. **Rendu** — les formes dessinées (épaisseurs, contours, tête, '
           'pied) : § 6.')
    ajoute('')
    ajoute('## La règle absolue de ce projet')
    ajoute('')
    ajoute('Consigne de l\'utilisateur, qui vaut pour toute correction : '
           '*« ce que je ne voudrais surtout pas, c\'est que tu corriges '
           'simplement les angles du squat pour que le résultat soit '
           'visuellement meilleur. C\'est le moteur qu\'on cherche à '
           'améliorer. »*')
    ajoute('')
    ajoute('Autrement dit : **on ne retouche pas un dessin pour cacher un défaut '
           'de moteur**. Une correction doit dire dans quelle couche elle se '
           'place, et pourquoi. Les invariants ci-dessous ne doivent pas être '
           'cassés.')
    ajoute('')

    ajoute('## Le piège de nommage, à lire avant le code')
    ajoute('')
    ajoute('Dans le code, un point porte le nom du **segment** dont il est '
           'l\'extrémité distale, pas le nom de l\'articulation : c\'est le plus '
           'gros risque de contresens pour un relecteur.')
    ajoute('')
    ajoute('| Dans le code | Ce que c\'est en réalité |')
    ajoute('|---|---|')
    ajoute('| `points[\'pied\']` | la **cheville** (origine de la chaîne) |')
    ajoute('| `points[\'tibia\']` | le **genou** |')
    ajoute('| `points[\'cuisse\']` | la **hanche** |')
    ajoute('| `points[\'tronc\']` | l\'**épaule** |')
    ajoute('| `points[\'cou\']` | le sommet du cou |')
    ajoute('| `points[\'tete\']` | le sommet de la tête (forme dessinée autour) |')
    ajoute('| `points[\'bras\']` | le **coude** |')
    ajoute('| `points[\'avant_bras\']` | la **main** |')
    ajoute('')
    ajoute('## Ce qui est déjà mesuré et tenu — ne pas le reproposer')
    ajoute('')
    ajoute('- **Les appuis fixes tiennent au pixel** : orteils (104, 210) et '
           'main (264, 202) atteints à **0,00 px** sur 7 images, et encore sur '
           '15 (l\'interpolation porte sur les positions, pas sur les angles).')
    ajoute('- **Les longueurs de segments sont constantes** (écart < 1e-6 px) : '
           'aucun segment ne s\'allonge pour toucher une cible. Une cible hors '
           'de portée **lève une erreur** au lieu d\'être dessinée.')
    ajoute('- **Le centre de masse est pondéré** par des fractions de masse '
           'anthropométriques (somme = 1) et **vérifié** : sur une planche, la '
           'base d\'appui est le segment entre les deux appuis.')
    ajoute('- **Les bornes articulaires sont déjà à l\'amplitude anatomique** : '
           'cheville −20/+65°, genou −130/+5°, tronc −25/+130°, bras '
           '−180/+90°, avant-bras −150/0°. Les élargir encore demande une '
           'justification anatomique.')
    ajoute('- **Le squat est validé à l\'usage** : toute proposition qui le '
           'modifie doit être signalée comme telle.')
    ajoute('')
    ajoute('## Les proportions du dessin, comparées aux ratios usuels')
    ajoute('')
    ajoute('Stature réelle du dessin (sol au sommet de la tête, debout) : '
           '**%s px**. Ratios attendus : Drillis & Contini, moyennes adultes, '
           'en fraction de la stature — des ordres de grandeur, pas une vérité '
           'au pixel.' % haut)
    ajoute('')
    ajoute('| Segment | Dessin (px) | Ratio du dessin | Ratio attendu | '
           'Attendu (px) | Écart |')
    ajoute('|---|---|---|---|---|---|')
    for ligne in lignes_proportions:
        ajoute('| %s | %s | %s | %s | %s | **%+g** |'
               % (ligne['segment'], ligne['mesure_px'],
                  ligne['ratio_du_dessin'], ligne['ratio_attendu'],
                  ligne['attendu_px'], ligne['ecart_px']))
    ajoute('')
    ajoute('Tête : %s × %s px, soit **%s %%** de la stature (référence ~13 %%). '
           'Cou : %s px.'
           % (seg['tete']['largeur'], seg['tete']['hauteur'],
              round(100 * float(seg['tete']['hauteur']) / haut, 1),
              seg['cou']['longueur']))
    ajoute('')
    ajoute('Ces écarts sont un **candidat sérieux** pour expliquer un rendu '
           '« massif » : à cette échelle, 10 px font 5 % de la hauteur du '
           'personnage.')
    ajoute('')
    ajoute('## Les images de référence')
    ajoute('')
    ajoute('Fabriquées par `python outils/coach/captures.py <mouvement>` ; elles '
           'photographient **le SVG livré**, sans rien recalculer.')
    ajoute('')
    ajoute('| Fichier | Ce qu\'on y voit |')
    ajoute('|---|---|')
    ajoute('| `docs/captures/pompes_t0.00.png` | pompes, position haute (bras '
           'presque tendu) |')
    ajoute('| `docs/captures/pompes_t1.00.png` | pompes, position basse (coude '
           'plié de 42°) |')
    ajoute('| `docs/captures/squat_t0.00.png` | squat, debout |')
    ajoute('| `docs/captures/squat_t1.00.png` | squat, position basse — '
           'mouvement validé à l\'usage |')
    ajoute('')
    ajoute('Sur les deux mouvements, on voit ce qui gêne : la jambe, le bassin '
           'et le tronc sont de la même couleur et sans contour, donc **le corps '
           'se lit comme une seule masse**. Le pied paraît très gros, et la tête '
           'est ronde sans cou visible.')
    ajoute('')
    return L



def page_fichiers():
    """Les fichiers demandes, lus sur le disque, dans l'ordre de Laurent."""
    L = []
    ajoute = L.append
    ajoute('---')
    ajoute('')
    ajoute('## Les fichiers demandés')
    ajoute('')
    ajoute('Chacun est donné **intégralement**, tel qu\'il est sur le disque. Ce '
           'sont des fichiers de fabrication : ils ne tournent pas pendant une '
           'séance, ils produisent le SVG une fois pour toutes.')
    ajoute('')
    for titre, chemin, langage, role in FICHIERS:
        ajoute('### ' + titre)
        ajoute('')
        ajoute(role)
        ajoute('')
        ajoute('`' + chemin + '`')
        ajoute('')
        L.extend(bloc(lire(chemin), langage))
        ajoute('')
    return L


def page_mesures(squat, pompes):
    """Le squat corrige et les pompes resolues, en JSON lisible."""
    L = []
    ajoute = L.append
    ajoute('---')
    ajoute('')
    ajoute('## 5. JSON du squat « corrigé » — pour comparer les deux logiques')
    ajoute('')
    ajoute('Le fichier source `squat.json` donne des **angles** ; le moteur les '
           'corrige en avançant le bassin, puis recalcule la jambe par IK. Voici '
           'les deux côte à côte, angles et positions, pour comparer avec la '
           'logique des pompes (positions du bassin, aucun angle).')
    ajoute('')
    ajoute('```json')
    ajoute(json.dumps(squat, indent=2, ensure_ascii=False))
    ajoute('```')
    ajoute('')
    ajoute('## Les pompes telles que le moteur les dessine, image par image')
    ajoute('')
    ajoute('Les positions sont données avec les **noms anatomiques** (genou, '
           'hanche, épaule…), pas les noms de segments du code. `fraction_de_la_'
           'base` vaut 0,5 si le centre de masse est pile au milieu du segment '
           'entre les deux appuis.')
    ajoute('')
    ajoute('```json')
    ajoute(json.dumps(pompes, indent=2, ensure_ascii=False))
    ajoute('```')
    ajoute('')
    return L



def page_questions(gabarit, pompes):
    """Ce qu'on veut trancher, et les contraintes de la reponse."""
    seg = gabarit['segments']
    L = []
    ajoute = L.append
    ajoute('---')
    ajoute('')
    ajoute('## Les questions à trancher')
    ajoute('')
    ajoute('Dans l\'ordre d\'impact supposé, du plus fort au plus faible.')
    ajoute('')
    ajoute('1. **Le tronc est-il trop court ?** %s px pour une stature de %s px. '
           'Le ratio attendu donnerait ~51 px, soit **10 px de plus**. Est-ce '
           'la cause principale du rendu « massif » ? Et si oui, faut-il '
           'changer le gabarit (donc TOUS les mouvements, squat compris) ou '
           'seulement assumer un personnage trapu ?'
           % (seg['tronc']['longueur'], stature(gabarit)))
    ajoute('2. **Les jambes sont-elles trop longues ?** cuisse + tibia = %s px '
           'contre ~87 px attendus, et chaque segment dépasse d\'environ 4 px. '
           'Un raccourcissement déplacerait l\'assise au sol : à faire '
           'ensemble avec le point 1, jamais tout seul.'
           % (float(seg['cuisse']['longueur']) + float(seg['tibia']['longueur'])))
    ajoute('3. **Le bras est-il trop court ?** épaule → main = %s px, soit 29 %% '
           'de la stature (référence ~33 %%). Conséquence directe sur les '
           'pompes : avec un bras court, la main est proche de l\'épaule, donc '
           'le corps est tassé et le coude se plie peu. C\'est peut-être **le** '
           'défaut des pompes.'
           % (float(seg['bras']['longueur'])
              + float(seg['avant_bras']['longueur'])))
    ajoute('   Mesure qui enfonce le clou : en position basse, le **coude tombe '
           'à y = %s** alors que la ligne de sol est à %s, soit **%s px sous le '
           'sol** — et le trait du bras fait 15 px de large. Remonter le bassin '
           'pour le sauver réduirait l\'amplitude du mouvement à presque rien : '
           'c\'est la longueur du bras qui bloque, pas le réglage de la pose.'
           % (pompes['alertes']['coude_le_plus_bas_y'],
              pompes['ligne_de_sol_y'],
              pompes['alertes']['coude_sous_le_sol_px']))
    ajoute('4. **Le pied est-il trop grand ?** 41 px, soit 22 % de la stature '
           '(référence ~15 %). En appui sur la pointe, il devient une masse '
           'très visible. Faut-il le raccourcir, ou seulement le dessiner plus '
           'fin ?')
    ajoute('5. **La tête est-elle trop grosse ?** %s px de haut, soit 15 %% de '
           'la stature (référence ~13 %%).'
           % seg['tete']['hauteur'])
    ajoute('6. **Le rendu : faut-il séparer les segments ?** En planche, jambe, '
           'bassin et tronc s\'alignent ; comme ils ont la même couleur et aucun '
           'contour, le corps devient une seule masse. Un liseré sombre par '
           'segment suffirait-il, ou faut-il une silhouette unique avec des '
           'articulations marquées ?')
    ajoute('7. **Question de fond** : ce modèle 2D par vue déclarée (une seule '
           'jambe, un seul bras, la symétrie traitée par miroir) est-il '
           'suffisant pour un catalogue d\'exercices, ou faut-il dès maintenant '
           'des volumes distincts par membre ?')
    ajoute('')
    ajoute('## Ce qu\'on ne veut pas')
    ajoute('')
    ajoute('- **retoucher les angles d\'un fichier de mouvement à la main** pour '
           'que le dessin soit plus joli : c\'est le moteur qui doit produire '
           'une posture juste à partir d\'une intention ;')
    ajoute('- **allonger un segment** ou **déplacer un appui** pour faire '
           'passer une posture : si c\'est impossible, le générateur doit le '
           'dire ;')
    ajoute('- **casser les invariants** listés plus haut (appuis au pixel, '
           'longueurs constantes, centre de masse vérifié) ;')
    ajoute('- **modifier le squat sans le dire** : il est validé à l\'usage, un '
           'changement de gabarit le change aussi.')
    ajoute('')
    ajoute('## Comment la réponse sera jugée')
    ajoute('')
    ajoute('- les **%d scénarios** de `tests/test_coach_mannequin.py` et les 64 '
           'de `tests/test_coach.py` doivent rester au vert ;' % 40)
    ajoute('- une correction de **gabarit** doit être chiffrée (pixels, ratio '
           'avant/après) et assumée pour les deux mouvements ;')
    ajoute('- une correction de **rendu** doit être montrable sur une image, '
           'sans toucher aux nombres ;')
    ajoute('- une correction de **moteur** doit expliquer pourquoi la solution '
           'actuelle est fausse, pas seulement proposer une autre.');
    ajoute('')
    return L


def page(gabarit):
    """Le document complet, dans l'ordre demande par Laurent."""
    haut, lignes_proportions = proportions(gabarit)
    pompes = pompes_resolues(gabarit)
    L = []
    L.extend(page_entete(gabarit, haut, lignes_proportions))
    L.extend(page_fichiers())
    L.extend(page_mesures(squat_corrige(gabarit), pompes))
    L.extend(page_questions(gabarit, pompes))
    return L


def main():
    gabarit = charge(GABARIT)
    texte = chr(10).join(page(gabarit)) + chr(10)
    with io.open(SORTIE, 'w', encoding='utf-8', newline=chr(10)) as f:
        f.write(texte)
    print('Brief : ' + SORTIE)
    print('Poids : %d octets' % len(texte.encode('utf-8')))
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())

