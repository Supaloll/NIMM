# Brief d'analyse — la posture du mannequin du coach (pompes)

> **Document fabriqué par `python outils/coach/brief.py` le 06/12/2026.** Les fichiers sont lus sur le disque et les mesures sont recalculées à chaque exécution : ce document ne peut pas être périmé par rapport au code. Ne pas le corriger à la main.

## Ce qu'on demande

Ce moteur produit des **pictogrammes animés** d'exercices de sport (SVG autonomes de quelques kilo-octets) pour une application de coach à domicile. Deux mouvements existent : un **squat** (un seul appui au sol, décrit par des angles) et des **pompes** (deux appuis fixes, décrites par la position du bassin).

Le rendu des pompes n'est pas encore juste à l'œil de l'utilisateur. On veut savoir **où est le défaut**, en séparant trois responsabilités qui n'ont pas le même correctif :

1. **Anatomie / proportions** — le squelette (longueurs, hauteurs, chaîne d'articulations) : § 1 et le tableau ci-dessous.
2. **Moteur** — le choix des solutions (IK, bornes, répartition des degrés de liberté) : § 2, § 3 et § 3 bis.
3. **Rendu** — les formes dessinées (épaisseurs, contours, tête, pied) : § 6.

## La règle absolue de ce projet

Consigne de l'utilisateur, qui vaut pour toute correction : *« ce que je ne voudrais surtout pas, c'est que tu corriges simplement les angles du squat pour que le résultat soit visuellement meilleur. C'est le moteur qu'on cherche à améliorer. »*

Autrement dit : **on ne retouche pas un dessin pour cacher un défaut de moteur**. Une correction doit dire dans quelle couche elle se place, et pourquoi. Les invariants ci-dessous ne doivent pas être cassés.

## Le piège de nommage, à lire avant le code

Dans le code, un point porte le nom du **segment** dont il est l'extrémité distale, pas le nom de l'articulation : c'est le plus gros risque de contresens pour un relecteur.

| Dans le code | Ce que c'est en réalité |
|---|---|
| `points['pied']` | la **cheville** (origine de la chaîne) |
| `points['tibia']` | le **genou** |
| `points['cuisse']` | la **hanche** |
| `points['tronc']` | l'**épaule** |
| `points['cou']` | le sommet du cou |
| `points['tete']` | le sommet de la tête (forme dessinée autour) |
| `points['bras']` | le **coude** |
| `points['avant_bras']` | la **main** |

## Ce qui est déjà mesuré et tenu — ne pas le reproposer

- **Les appuis fixes tiennent au pixel** : orteils (104, 210) et main (264, 202) atteints à **0,00 px** sur 7 images, et encore sur 15 (l'interpolation porte sur les positions, pas sur les angles).
- **Les longueurs de segments sont constantes** (écart < 1e-6 px) : aucun segment ne s'allonge pour toucher une cible. Une cible hors de portée **lève une erreur** au lieu d'être dessinée.
- **Le centre de masse est pondéré** par des fractions de masse anthropométriques (somme = 1) et **vérifié** : sur une planche, la base d'appui est le segment entre les deux appuis.
- **Les bornes articulaires sont déjà à l'amplitude anatomique** : cheville −20/+65°, genou −130/+5°, tronc −25/+130°, bras −180/+90°, avant-bras −150/0°. Les élargir encore demande une justification anatomique.
- **Le squat est validé à l'usage** : toute proposition qui le modifie doit être signalée comme telle.

## Les proportions du dessin, comparées aux ratios usuels

Stature réelle du dessin (sol au sommet de la tête, debout) : **184.0 px**. Ratios attendus : Drillis & Contini, moyennes adultes, en fraction de la stature — des ordres de grandeur, pas une vérité au pixel.

| Segment | Dessin (px) | Ratio du dessin | Ratio attendu | Attendu (px) | Écart |
|---|---|---|---|---|---|
| jambe (hanche → cheville) | 99.0 | 0.538 | 0.53 | 97.5 | **+1.5** |
| cuisse (hanche → genou) | 50.0 | 0.272 | 0.245 | 45.1 | **+4.9** |
| tibia (genou → cheville) | 49.0 | 0.266 | 0.246 | 45.3 | **+3.7** |
| tronc (hanche → épaule) | 41.0 | 0.223 | 0.288 | 53.0 | **-12** |
| bras (épaule → coude) | 28.0 | 0.152 | 0.186 | 34.2 | **-6.2** |
| avant-bras (coude → main) | 26.0 | 0.141 | 0.146 | 26.9 | **-0.9** |

Tête : 24 × 28 px, soit **15.2 %** de la stature (référence ~13 %). Cou : 8 px.

Ces écarts sont un **candidat sérieux** pour expliquer un rendu « massif » : à cette échelle, 10 px font 5 % de la hauteur du personnage.

## Les images de référence

Fabriquées par `python outils/coach/captures.py <mouvement>` ; elles photographient **le SVG livré**, sans rien recalculer.

| Fichier | Ce qu'on y voit |
|---|---|
| `docs/captures/pompes_t0.00.png` | pompes, position haute (bras presque tendu) |
| `docs/captures/pompes_t1.00.png` | pompes, position basse (coude plié de 42°) |
| `docs/captures/squat_t0.00.png` | squat, debout |
| `docs/captures/squat_t1.00.png` | squat, position basse — mouvement validé à l'usage |

Sur les deux mouvements, on voit ce qui gêne : la jambe, le bassin et le tronc sont de la même couleur et sans contour, donc **le corps se lit comme une seule masse**. Le pied paraît très gros, et la tête est ronde sans cou visible.

---

## Les fichiers demandés

Chacun est donné **intégralement**, tel qu'il est sur le disque. Ce sont des fichiers de fabrication : ils ne tournent pas pendant une séance, ils produisent le SVG une fois pour toutes.

### 1. Définition du squelette (proportions, articulations, hiérarchie)

C'est la SEULE source des longueurs de segments. Aucun mouvement ne peut en modifier une. Les bornes articulaires vivent ici aussi.

`outils/coach/gabarit.json`

```json
{
  "version": 1,
  "source": "mesures relevees dans docs/squat_nimm.svg (maquette ChatGPT, 06/12/2026)",
  "unite": "pixel du cadre 320x240",
  "note": "La racine est la CHEVILLE de la jambe d'appui, au sol. Toute la chaine remonte depuis ce point fixe : c'est ce qui garantit que le pied ne glisse jamais.",

  "repere": {
    "origine": "coin superieur gauche du cadre",
    "x": "vers la droite",
    "y": "vers le bas",
    "angle": "degres, positif = sens horaire a l'ecran, mesure dans le repere du segment parent (les angles se cumulent)"
  },

  "convention": {
    "version": 2,
    "date": "06/12/2026",
    "pourquoi": "Les anciennes bornes (angle_min/angle_max) etaient des butees dans une convention maison : on ne pouvait ni les sourcer ni les comprendre sans lire le code. Elles sont remplacees par une position neutre, un axe, un sens et une AMPLITUDE ANATOMIQUE, lisibles independamment du moteur de rendu.",
    "neutre": "Direction du segment quand son articulation est en POSITION NEUTRE, dans le repere du parent. L'angle 0 du fichier de mouvement correspond toujours a cette position : c'est ce qui rend les fichiers lisibles.",
    "axe": "Axe de rotation. 'z' = perpendiculaire au plan de la vue (le seul possible en 2D) ; les axes 'x' et 'y' viendront avec la 3D.",
    "sens": "+1 ou -1. C'est la SEULE conversion entre l'angle anatomique et l'angle moteur : angle_anatomique = sens * angle_moteur. Il depend du membre (le genou et le coude flechissent en sens opposes).",
    "amplitude": "{min, max, source} en degres ANATOMIQUES, signes autour du neutre : flexion positive, extension negative. `source` est obligatoire : une limite sans source n'est pas une limite, c'est un reglage.",
    "regle": "Une amplitude ne s'elargit JAMAIS pour faire passer un exercice. Si un mouvement depasse, c'est le mouvement qui est revu, ou l'amplitude qui est sourcee autrement, avec sa reference."
  },

  "segments": {
    "pied": {
      "parent": null,
      "neutre": [1, 0],
      "longueur": 41,
      "hauteur": 15,
      "bas_du_pied": 8,
      "cheville_depuis_talon": 11,
      "points_contact": { "talon": [-7, 8], "pointe": [24, 8] },
      "masse": 0.04,
      "centre": 0.5,
      "commentaire": "Le pied pointe vers l'avant (+x). C'est la racine : en mode 'angles' il ne recoit aucun angle, donc il ne tourne jamais. En mode 'appuis' on le pose sur sa POINTE avec une orientation. Ce n'est PAS une articulation : il n'a ni axe, ni sens, ni amplitude."
    },
    "tibia": {
      "parent": "pied",
      "neutre": [0, -1],
      "longueur": 49,
      "epaisseur": 15,
      "articulation": "cheville",
      "axe": "z",
      "sens": 1,
      "amplitude": {
        "min": -20,
        "max": 65,
        "source": "PROVISOIRE, NON SOURCEE. La cheville ne pourra etre bornee correctement qu'apres le chantier du pied a deux segments : aujourd'hui la racine EST le pied, donc l'angle du tibia depend de l'orientation du pied. Une meme valeur ne veut pas dire la meme chose au squat (pied a plat) et en pompe (pied pose sur la pointe). On garde donc les bornes historiques, en le disant."
      },
      "masse": 0.09,
      "centre": 0.43,
      "commentaire": "Monte depuis la cheville. Position neutre : le tibia est vertical, le pied horizontal, soit 90 deg entre les deux."
    },
    "cuisse": {
      "parent": "tibia",
      "neutre": [0, -1],
      "longueur": 50,
      "epaisseur": 22,
      "articulation": "genou",
      "axe": "z",
      "sens": -1,
      "amplitude": {
        "min": -5,
        "max": 135,
        "source": "AAOS, Joint Motion (1965), valeurs usuelles : flexion 135, hyperextension 5. Ordre de grandeur NON reverifie a la source le 06/12/2026."
      },
      "masse": 0.20,
      "centre": 0.5,
      "commentaire": "Monte depuis le genou. Position neutre : jambe tendue, tibia et cuisse alignes. Flexion = genou qui plie, et elle va dans le sens NEGATIF du moteur (d'ou sens = -1)."
    },
    "tronc": {
      "parent": "cuisse",
      "neutre": [0, -1],
      "longueur": 41,
      "largeur_epaules": 30,
      "articulation": "hanche",
      "axe": "z",
      "sens": 1,
      "amplitude": {
        "min": -30,
        "max": 120,
        "source": "AAOS, Joint Motion (1965), valeurs usuelles : flexion 120, extension 30. Ordre de grandeur NON reverifie a la source le 06/12/2026."
      },
      "masse": 0.50,
      "centre": 0.5,
      "commentaire": "Monte depuis la hanche. C'est l'articulation de la HANCHE : elle mesure l'ecart entre la cuisse et le buste. Position neutre : debout, buste et cuisse alignes (0 dans le moteur, 180 deg en anatomie). Flexion = buste qui vient vers la cuisse, et elle va dans le sens POSITIF du moteur (sens = +1)."
    },
    "cou": {
      "parent": "tronc",
      "neutre": [0, -1],
      "longueur": 8,
      "masse": 0.0,
      "centre": 0.5,
      "commentaire": "Monte depuis les epaules. Ce n'est pas une articulation de notre modele : le cou ne plie pas."
    },
    "tete": {
      "parent": "cou",
      "neutre": [0, -1],
      "longueur": 0,
      "largeur": 24,
      "hauteur": 28,
      "masse": 0.08,
      "centre": 0.5,
      "commentaire": "Ellipse posee au sommet du cou : pas de longueur propre, donc pas d'articulation."
    },
    "bras": {
      "parent": "tronc",
      "neutre": [0, 1],
      "longueur": 28,
      "epaisseur": 10,
      "articulation": "epaule",
      "axe": "z",
      "sens": -1,
      "amplitude": {
        "min": -60,
        "max": 180,
        "source": "AAOS, Joint Motion (1965), valeurs usuelles : flexion 180, extension 60. Ordre de grandeur NON reverifie a la source le 06/12/2026."
      },
      "masse": 0.05,
      "centre": 0.5,
      "commentaire": "PEND vers le bas (+y) quand l'angle vaut 0 : c'est la position neutre. Flexion = le bras monte devant, et elle va dans le sens NEGATIF du moteur (sens = -1)."
    },
    "avant_bras": {
      "parent": "bras",
      "neutre": [0, 1],
      "longueur": 26,
      "epaisseur": 10,
      "articulation": "coude",
      "axe": "z",
      "sens": -1,
      "amplitude": {
        "min": 0,
        "max": 150,
        "source": "AAOS, Joint Motion (1965), valeur usuelle : flexion 150, pas d'hyperextension. Ordre de grandeur NON reverifie a la source le 06/12/2026."
      },
      "masse": 0.04,
      "centre": 0.5,
      "commentaire": "Pend aussi. Position neutre : bras tendu (0 en anatomie). La flexion va dans le sens NEGATIF du moteur (sens = -1)."
    }
  },

  "couleurs": {
    "fond": "#201c1a",
    "sol": "#514943",
    "corps": "#e8e8e8",
    "membre_arriere": "#a8a6a4",
    "contour": "#201c1a",
    "contour_bras": "#bdbab7"
  },

  "enveloppe": {
    "note": "Le VOLUME reellement occupe par le corps, en demi-epaisseur (rayon). Il sert aux contraintes physiques (sol, collisions), JAMAIS au dessin : l'habillage n'a pas le droit de le lire. Decouple de `epaisseur` (qui est une valeur de trace) : ici, c'est de la matiere. Le rayon du bras vaut 7.5 parce que le contour dessine 15 px de large, meme si l'interieur en fait 10.",
    "rayon_unite": "pixel du cadre 320x240",
    "capsules": {
      "pied": { "type": "semelle", "rayon": 0,
                "commentaire": "Le pied n'est PAS un tube : c'est une PLAQUE dont la face inferieure touche le sol. Son enveloppe est donc sa semelle, du talon a la pointe, sans rayon. Avec un rayon de 7.5 (le premier essai), le pied inclinait a 42 deg s'enfoncait de 5.57 px des la premiere execution du verificateur, alors que le contact declare etait juste : le volume et le point de contact se contredisaient." },
      "tibia": { "type": "segment", "rayon": 7.5 },
      "cuisse": { "type": "segment", "rayon": 11 },
      "tronc": { "type": "multi", "commentaire": "Trois capsules empilees (bassin, taille, poitrine), choisies par ChatGPT et Laurent le 06/12/2026 plutot qu'une capsule unique ou un rectangle. Le CHEVAUCHEMENT des trois est normal : c'est la meme matiere. Le tronc n'est pas un tube, une seule capsule autoriserait un coude a entrer dans le ventre.",
        "fractions": [
          { "nom": "bassin", "debut": 0.0, "fin": 0.30, "rayon": 12 },
          { "nom": "taille", "debut": 0.25, "fin": 0.70, "rayon": 9 },
          { "nom": "poitrine", "debut": 0.60, "fin": 1.0, "rayon": 15 }
        ] },
      "cou": { "type": "segment", "rayon": 5 },
      "tete": { "type": "sphere", "rayon": 14, "decalage": [0, -14],
                "commentaire": "Une ellipse 24x28 : on prend une sphere de rayon 14, decalee de 14 px vers le haut dans le repere local (le crane est au-dessus du sommet du cou). Le decalage appartient a l'ENVELOPPE, pas au dessin : c'est une donnee anatomique." },
      "bras": { "type": "segment", "rayon": 7.5 },
      "avant_bras": { "type": "segment", "rayon": 7.5 }
    }
  },

  "hauteur_totale": 179,
  "commentaire_hauteur": "Cheville 207 moins le sommet de la tete : ~179 px. Le brief de ChatGPT annoncait 200-210 ; la maquette est plus petite. A trancher a l'etape 1 : on garde la maquette ou on remonte a 200 ?"
}
```

### 2. Moteur de cinématique inverse (comment il choisit ses solutions)

Deux segments, resolution analytique par la loi des cosinus (pas d'optimisation, donc reproductible). `plier_vers` choisit entre les deux solutions symetriques : c'est la seule liberte de choix. `ik_vers` convertit la convention de repos (le bras pend, le tibia monte).

`outils/coach/cinematique.py`

```python
# -*- coding: utf-8 -*-
"""Cinematique du mannequin : directe (FK) et inverse (IK a deux segments).

CONVENTION (figee le 06/12/2026, voir docs/coach_mannequin.md §5)
  - repere SVG : x vers la droite, y vers le BAS ;
  - angle en degres, positif = sens HORAIRE a l'ecran ;
  - l'angle d'un segment est mesure dans le repere de son PARENT, donc les
    angles se cumulent le long de la chaine ;
  - chaque segment a un vecteur de REPOS (`repos` dans le gabarit) : la direction
    dans laquelle il pointe quand son angle vaut 0. Le tibia monte (0,-1), le
    bras pend (0,+1). C'est ce detail qui manquait dans la maquette et qui
    rendait les signes incomprehensibles.

POURQUOI ON PART DE LA CHEVILLE
La cheville est le point de contact fixe. En construisant la chaine DEPUIS ce
point, le pied ne peut pas glisser : c'est une propriete de la construction, pas
une correction apres coup. L'IK ne servira que pour les exercices a plusieurs
appuis (les pompes : deux mains ET deux pieds).
"""

import math

# Chaine principale, de la racine vers la tete.
CHAINE = ('tibia', 'cuisse', 'tronc', 'cou', 'tete')
# Membres greffes sur le tronc.
GREFFES = (('bras', 'tronc'), ('avant_bras', 'bras'))


def rotation(dx, dy, angle_deg):
    """Fait tourner un vecteur. Angle positif = horaire (repere SVG)."""
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return (dx * c - dy * s, dx * s + dy * c)


def positions(gabarit, cheville, angles, rotation_racine=0.0):
    """Points de toutes les articulations, et angles cumules.

    gabarit  : contenu de gabarit.json
    cheville : (x, y) du contact fixe
    angles   : {nom_segment: angle en degres}
    rotation_racine : orientation du PIED en degres (0 = a plat). Sert au mode
               « appuis » : en pompe, le pied est pose sur sa pointe, donc
               tourne. La rotation se propage dans toute la chaine, puisque
               chaque angle est mesure dans le repere de son parent.

    Rend (points, cumuls) :
      points  : {nom: (x, y)} — pour 'pied' c'est la cheville, pour 'tibia' le
                genou, pour 'cuisse' la hanche, pour 'tronc' l'epaule, etc.
      cumuls  : {nom: angle absolu par rapport au vertical du monde}
    """
    segments = gabarit['segments']
    points = {'pied': (float(cheville[0]), float(cheville[1]))}
    cumuls = {'pied': float(rotation_racine)}


    def pose(nom, parent):
        seg = segments[nom]
        cumuls[nom] = cumuls[parent] + float(angles.get(nom, 0.0))
        rx, ry = seg['neutre']
        dx, dy = rotation(rx, ry, cumuls[nom])
        px, py = points[parent]
        long = float(seg.get('longueur', 0.0))
        points[nom] = (px + dx * long, py + dy * long)

    for nom in CHAINE:
        pose(nom, segments[nom]['parent'])
    for nom, parent in GREFFES:
        pose(nom, parent)

    return points, cumuls


def point_du_bout(gabarit, points, cumuls, nom):
    """Extremite distale d'un segment (le bout des orteils, la main...).

    `points[nom]` est l'articulation PROXIMALE ; ceci ajoute la longueur.
    """
    seg = gabarit['segments'][nom]
    rx, ry = seg['neutre']
    dx, dy = rotation(rx, ry, cumuls[nom])
    long = float(seg.get('longueur', 0.0))
    x, y = points[nom]
    return (x + dx * long, y + dy * long)


def bornes(seg):
    """Les bornes de l'angle MOTEUR, deduites de l'amplitude ANATOMIQUE.

    L'amplitude est donnee en degres **anatomiques**, signes autour de la
    position neutre : flexion positive, extension negative. Le moteur, lui,
    tourne dans un sens qui depend du membre, d'ou `sens` (+1 ou -1) : c'est la
    seule conversion, et elle vit ici, a un seul endroit.

    Rend (min, max), ou (None, None) si l'articulation n'a pas d'amplitude
    declaree (le pied et la tete, par exemple : ce ne sont pas des articulations).
    """
    amplitude = seg.get('amplitude')
    if not amplitude:
        return (None, None)
    sens = float(seg.get('sens', 1))
    a = float(amplitude['min']) * sens
    b = float(amplitude['max']) * sens
    return (min(a, b), max(a, b))


def anatomique(seg, angle_moteur):
    """L'angle ANATOMIQUE (flexion positive) correspondant a un angle moteur."""
    return float(seg.get('sens', 1)) * float(angle_moteur)


def moteur(seg, angle_anatomique):
    """L'angle MOTEUR correspondant a un angle anatomique. Une multiplication."""
    return float(seg.get('sens', 1)) * float(angle_anatomique)


def dans_les_bornes(gabarit, angles):
    """Rend la liste des articulations hors limites (vide si tout va bien).

    Le message donne les DEUX lectures : l'angle moteur (celui du fichier de
    mouvement) et l'angle anatomique (celui qu'un humain comprend). Sans les
    deux, on ne sait jamais de quoi on parle.
    """
    fautes = []
    for nom, valeur in (angles or {}).items():
        seg = gabarit['segments'].get(nom)
        if not seg:
            fautes.append('%s : articulation inconnue' % nom)
            continue
        mini, maxi = bornes(seg)
        if mini is not None and valeur < mini:
            fautes.append(
                '%s = %.1f < min moteur %.1f  (soit %.1f deg d amplitude '
                'anatomique, minimum %.1f)'
                % (nom, valeur, mini, anatomique(seg, valeur),
                   seg['amplitude']['min']))
        if maxi is not None and valeur > maxi:
            fautes.append(
                '%s = %.1f > max moteur %.1f  (soit %.1f deg d amplitude '
                'anatomique, maximum %.1f)'
                % (nom, valeur, maxi, anatomique(seg, valeur),
                   seg['amplitude']['max']))
    return fautes



def centre_de_masse(gabarit, points, cumuls):
    """Centre de masse du corps : un barycentre des segments.

    Chaque segment porte une `masse` (la somme vaut 1 : ce sont des fractions de
    la masse corporelle) et un `centre` (la fraction de sa longueur ou se trouve
    son propre centre de masse). Additionner ces points ponderes donne le centre
    de gravite du bonhomme — c'est le chiffre qui decide s'il tient debout.

    Les valeurs viennent des tables anthropometriques classiques (Dempster,
    reprises par Winter) : tronc ~50 %, cuisses 20 %, tibias 9 %, tete 8 %.
    """
    segments = gabarit['segments']
    total, sx, sy = 0.0, 0.0, 0.0
    for nom, seg in segments.items():
        masse = float(seg.get('masse', 0.0))
        if masse <= 0:
            continue
        parent = seg.get('parent')
        if parent is None:
            # Le pied : centre a mi-longueur depuis le talon, en suivant
            # l'ORIENTATION du pied. A plat (0 deg), cela redonne exactement
            # `longueur*0.5 - cheville_depuis_talon` en x et la cheville en y.
            pied = gabarit['segments']['pied']
            dx, dy = rotation(float(pied['longueur']) * 0.5
                              - float(pied['cheville_depuis_talon']),
                              0.0, cumuls.get(nom, 0.0))
            cx = points['pied'][0] + dx
            cy = points['pied'][1] + dy
        else:
            x0, y0 = points[parent]
            x1, y1 = points[nom]
            f = float(seg.get('centre', 0.5))
            cx = x0 + f * (x1 - x0)
            cy = y0 + f * (y1 - y0)
        sx += masse * cx
        sy += masse * cy
        total += masse
    if total <= 0:
        return (points['pied'][0], points['pied'][1])
    return (sx / total, sy / total)


def equilibre(gabarit, points, cumuls, cheville):
    """Le centre de masse tombe-t-il au-dessus du pied ?

    En 2D, la base de sustentation est le segment talon-pointe. Un centre de
    masse en arriere du talon fait basculer le corps en arriere : c'est
    exactement ce qu'on voit sur une position de squat mal construite.
    """
    cx, cy = centre_de_masse(gabarit, points, cumuls)
    pied = gabarit['segments']['pied']
    talon = float(cheville[0]) - float(pied.get('cheville_depuis_talon', 11))
    pointe = talon + float(pied.get('longueur', 41))
    return {
        'cm': (cx, cy),
        'talon': talon,
        'pointe': pointe,
        'marge_arriere': cx - talon,
        'marge_avant': pointe - cx,
        'equilibre': talon <= cx <= pointe,
    }


def ik_deux_segments(racine, cible, longueur_a, longueur_b, plier_vers=1):
    """Cinematique inverse pour un membre a deux segments.

    Sert quand une extremite doit atteindre un point precis (les mains au sol
    dans une pompe). Resolution analytique par la loi des cosinus : pas
    d'optimisation, donc un resultat reproductible et verifiable.

    Rend (angle_a, angle_b) en degres, dans la convention du projet — ou leve
    ValueError si la cible est hors de portee, ce qui doit etre DIT et non
    contourne en allongeant un segment.
    """
    x0, y0 = racine
    x1, y1 = cible
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)
    if distance > longueur_a + longueur_b + 1e-9:
        raise ValueError(
            'cible hors de portee : %.1f px demandes, %.1f px possibles'
            % (distance, longueur_a + longueur_b))
    if distance < abs(longueur_a - longueur_b) - 1e-9:
        raise ValueError('cible trop proche : le membre ne peut pas se replier')

    # Angle du segment A par rapport a la verticale du monde, vers la cible.
    vers_cible = math.degrees(math.atan2(dx, -dy))   # 0 = tout droit vers le haut
    cos_a = (longueur_a ** 2 + distance ** 2 - longueur_b ** 2) / (
        2 * longueur_a * distance)
    ecart = math.degrees(math.acos(max(-1.0, min(1.0, cos_a))))
    angle_a = vers_cible - plier_vers * ecart

    # Angle relatif du segment B (loi des cosinus dans le triangle).
    cos_b = (longueur_a ** 2 + longueur_b ** 2 - distance ** 2) / (
        2 * longueur_a * longueur_b)
    angle_b = plier_vers * (180.0 - math.degrees(
        math.acos(max(-1.0, min(1.0, cos_b)))))
    return angle_a, angle_b


def normalise(angle):
    """Ramene un angle dans ]-180, 180].

    Indispensable pour l'animation : passer de 350 deg a 10 deg ferait faire un
    tour complet au membre en CSS, alors que le mouvement est de 20 deg.
    """
    a = (float(angle) + 180.0) % 360.0 - 180.0
    if a <= -180.0 + 1e-9:
        a += 360.0
    return a


def ik_vers(gabarit, racine, cible, nom_a, nom_b, plier_vers=1):
    """IK qui respecte le vecteur de REPOS de chaque segment.

    `ik_deux_segments` raisonne pour des segments qui pointent vers le HAUT au
    repos (tibia, cuisse) : son angle 0 veut dire « tout droit vers le haut ».
    Le bras, lui, PEND (repos (0,+1)) : son angle 0 veut dire « vers le bas ».
    Il y a donc 180 deg d'ecart entre les deux conventions, et c'est le genre
    d'ecart qui produit un bras a l'envers pendant six mois sans qu'on sache
    pourquoi. La conversion vit ICI, a un seul endroit.

    Rend (cumul_a, cumul_b) : angles ABSOLUS normalises, dans la convention de
    chaque segment — ceux que `positions()` attend comme cumuls.
    """
    seg = gabarit['segments']
    long_a = float(seg[nom_a].get('longueur', 0.0))
    long_b = float(seg[nom_b].get('longueur', 0.0))
    a, b = ik_deux_segments(racine, cible, long_a, long_b, plier_vers)
    bas_a = list(seg[nom_a]['neutre']) == [0, 1]
    bas_b = list(seg[nom_b]['neutre']) == [0, 1]
    cumul_a = normalise(a + (180.0 if bas_a else 0.0))
    cumul_b = normalise(a + b + (180.0 if bas_b else 0.0))
    return cumul_a, cumul_b
```

### 3. Moteur biomécanique (contraintes et limites articulaires)

Centre de masse pondere, base d'appui reelle du pied, zone preferentielle a 40 % de la base, et solveur qui avance le bassin jusqu'a rentrer dans la zone. Il ne touche jamais aux longueurs ni a la profondeur.

`outils/coach/equilibrage.py`

```python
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
```

### 3 bis. Résolution d'une pose à appuis fixes (le cerveau des pompes)

Les orteils et la main sont fixes ; le bassin est le parametre du mouvement ; la jambe est resolue par IK depuis la cheville, le bras depuis l'epaule jusqu'a la main.

`outils/coach/poses.py`

```python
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
```

### 4. JSON des pompes (les instructions données au moteur)

Aucun angle dans ce fichier : deux appuis fixes et deux positions de bassin.

`modules/coach/mouvements/pompes.json`

```json
{
  "id": "pompes",
  "nom": "Pompes",
  "view": "profil",
  "mode": "appuis",
  "duration": 2400,
  "loop": "pingpong",
  "muscles": ["pectoraux", "triceps"],

  "appuis": {
    "pointe": { "position": [104, 210], "angle": 42 },
    "main": { "position": [264, 202] }
  },

  "images": 7,
  "plier_genou": -1,
  "plier_coude": -1,
  "tronc_monde": 78,

  "convention": "Mode 'appuis' : aucune valeur de ce fichier n'est un angle de dessin. Les ORTEILS (104, 210) et la MAIN (264, 202) sont fixes, et chaque position-cle donne uniquement la position du BASSIN (la hanche) et l'orientation du tronc. Le moteur resout la jambe par cinematique inverse depuis la cheville (deduite de l'appui du pied) et le bras depuis l'epaule jusqu'a la main. Voir outils/coach/poses.py et docs/coach_mannequin.md section 6.",

  "note": "Valeurs trouvees par balayage, pas choisies a l'oeil : la methode et les mesures sont decrites dans docs/brief_analyse_pompes.md. Seules ont ete gardees les poses ou la main est atteinte, ou les angles restent dans leurs bornes et ou la jambe reste quasi tendue. Mesure : la main est atteinte a 0,00 px, l'avant-bras passe de -54,6 a -96,5 deg (le coude se plie de 42 deg), la cuisse reste entre -6 et -13 deg, le tibia entre 46 et 59 deg (extension plantaire, sous la borne de 65). L'epaule descend de 21 px et le tronc s'incline de 74 a 82 deg : le corps se couche un peu en descendant, comme sur une pompe reelle. La main est declaree 8 px AU-DESSUS des orteils : le bout du bras est un trait arrondi de 7,5 px de rayon, qui touche donc le sol sans le traverser — defaut vu sur la premiere capture.",

  "keyframes": [
    { "time": 0, "bassin": [190, 180], "tronc_monde": 74 },
    { "time": 1, "bassin": [190, 195], "tronc_monde": 82 }
  ]
}
```

### 6. Générateur SVG (dessin, pour distinguer anatomique et rendu)

Il ne decide RIEN : il recoit des positions et des angles et il dessine. Les formes sont dans `FORMES`, en haut du fichier. Un defaut vu a l'ecran vient donc soit de la geometrie, soit d'ici.

`outils/coach/rendu_svg.py`

```python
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
```

---

## 5. JSON du squat « corrigé » — pour comparer les deux logiques

Le fichier source `squat.json` donne des **angles** ; le moteur les corrige en avançant le bassin, puis recalcule la jambe par IK. Voici les deux côte à côte, angles et positions, pour comparer avec la logique des pompes (positions du bassin, aucun angle).

```json
{
  "note": "Produit par le moteur, PAS ecrit a la main. Le fichier source donne les angles d'origine ; equilibrage.equilibrer() avance le bassin jusqu'a ce que le centre de masse entre dans la zone, puis la jambe est recalculee par IK.",
  "angles_demandes_dans_le_json": [
    {
      "time": 0,
      "tibia": 0,
      "cuisse": 0,
      "tronc": 0,
      "bras": 0
    },
    {
      "time": 0.5,
      "tibia": 12,
      "cuisse": -45,
      "tronc": 35,
      "bras": -45
    },
    {
      "time": 1,
      "tibia": 24,
      "cuisse": -94,
      "tronc": 100,
      "bras": -90
    }
  ],
  "racine_px": {
    "cheville": [
      161.0,
      207.0
    ],
    "angle_deg": 0.0
  },
  "keyframes": [
    {
      "time": 0,
      "angles_deg": {
        "tibia": 0.0,
        "cuisse": 0.0,
        "tronc": 0.0,
        "bras": 0.0
      },
      "positions_px": {
        "cheville": [
          161.0,
          207.0
        ],
        "genou": [
          161.0,
          158.0
        ],
        "hanche": [
          161.0,
          108.0
        ],
        "epaule": [
          161.0,
          67.0
        ],
        "sommet_du_cou": [
          161.0,
          59.0
        ],
        "sommet_de_la_tete": [
          161.0,
          59.0
        ],
        "coude": [
          161.0,
          95.0
        ],
        "main": [
          161.0,
          121.0
        ],
        "centre_de_masse": [
          161.4,
          108.5
        ]
      }
    },
    {
      "time": 0.5,
      "angles_deg": {
        "tibia": 23.74,
        "cuisse": -49.56,
        "tronc": 35.0,
        "bras": -45.0
      },
      "positions_px": {
        "cheville": [
          161.0,
          207.0
        ],
        "genou": [
          180.7,
          162.1
        ],
        "hanche": [
          159.0,
          117.1
        ],
        "epaule": [
          165.5,
          76.7
        ],
        "sommet_du_cou": [
          166.8,
          68.8
        ],
        "sommet_de_la_tete": [
          166.8,
          68.8
        ],
        "coude": [
          181.9,
          99.4
        ],
        "main": [
          197.1,
          120.5
        ],
        "centre_de_masse": [
          166.8,
          115.9
        ]
      }
    },
    {
      "time": 1,
      "angles_deg": {
        "tibia": 36.99,
        "cuisse": -99.96,
        "tronc": 100.0,
        "bras": -90.0
      },
      "positions_px": {
        "cheville": [
          161.0,
          207.0
        ],
        "genou": [
          190.5,
          167.9
        ],
        "hanche": [
          145.9,
          145.1
        ],
        "epaule": [
          170.6,
          112.4
        ],
        "sommet_du_cou": [
          175.5,
          106.0
        ],
        "sommet_de_la_tete": [
          175.5,
          106.0
        ],
        "coude": [
          193.0,
          129.3
        ],
        "main": [
          213.7,
          144.9
        ],
        "centre_de_masse": [
          166.5,
          141.1
        ]
      }
    }
  ]
}
```

## Les pompes telles que le moteur les dessine, image par image

Les positions sont données avec les **noms anatomiques** (genou, hanche, épaule…), pas les noms de segments du code. `fraction_de_la_base` vaut 0,5 si le centre de masse est pile au milieu du segment entre les deux appuis.

```json
{
  "note": "Produit par poses.resoudre() a partir du JSON des pompes : aucun de ces angles n'est ecrit a la main.",
  "racine_px": {
    "cheville": [
      91.5,
      188.0
    ],
    "angle_deg": 42.0
  },
  "appuis_fixes_px": {
    "pointe": [
      104.0,
      210.0
    ],
    "main": [
      264.0,
      202.0
    ]
  },
  "ligne_de_sol_y": 210.0,
  "alertes": {
    "coude_le_plus_bas_y": 215.1,
    "coude_sous_le_sol_px": 5.1
  },
  "keyframes": [
    {
      "time": 0.0,
      "angles_deg": {
        "tibia": 46.98,
        "cuisse": -7.17,
        "tronc": -7.81,
        "bras": -93.92,
        "avant_bras": -54.51
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.5,
          187.1
        ],
        "hanche": [
          190.0,
          180.0
        ],
        "epaule": [
          229.4,
          168.7
        ],
        "sommet_du_cou": [
          237.1,
          166.5
        ],
        "sommet_de_la_tete": [
          237.1,
          166.5
        ],
        "coude": [
          239.0,
          195.0
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          192.7,
          178.9
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.554
      }
    },
    {
      "time": 0.1667,
      "angles_deg": {
        "tibia": 49.77,
        "cuisse": -9.83,
        "tronc": -6.61,
        "bras": -93.08,
        "avant_bras": -65.15
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.5,
          189.5
        ],
        "hanche": [
          190.0,
          182.5
        ],
        "epaule": [
          229.7,
          172.1
        ],
        "sommet_du_cou": [
          237.4,
          170.1
        ],
        "sommet_de_la_tete": [
          237.4,
          170.1
        ],
        "coude": [
          238.2,
          198.8
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          192.8,
          181.5
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.555
      }
    },
    {
      "time": 0.3333,
      "angles_deg": {
        "tibia": 51.91,
        "cuisse": -11.19,
        "tronc": -6.05,
        "bras": -93.5,
        "avant_bras": -73.93
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.4,
          191.3
        ],
        "hanche": [
          190.0,
          185.0
        ],
        "epaule": [
          229.9,
          175.5
        ],
        "sommet_du_cou": [
          237.7,
          173.7
        ],
        "sommet_de_la_tete": [
          237.7,
          173.7
        ],
        "coude": [
          238.0,
          202.3
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          192.8,
          184.0
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.555
      }
    },
    {
      "time": 0.5,
      "angles_deg": {
        "tibia": 53.63,
        "cuisse": -11.71,
        "tronc": -5.92,
        "bras": -94.96,
        "avant_bras": -81.35
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.3,
          192.8
        ],
        "hanche": [
          190.0,
          187.5
        ],
        "epaule": [
          230.1,
          179.0
        ],
        "sommet_du_cou": [
          237.9,
          177.3
        ],
        "sommet_de_la_tete": [
          237.9,
          177.3
        ],
        "coude": [
          238.3,
          205.8
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          192.9,
          186.5
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.556
      }
    },
    {
      "time": 0.6667,
      "angles_deg": {
        "tibia": 54.97,
        "cuisse": -11.49,
        "tronc": -6.15,
        "bras": -97.39,
        "avant_bras": -87.64
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.2,
          193.9
        ],
        "hanche": [
          190.0,
          190.0
        ],
        "epaule": [
          230.3,
          182.4
        ],
        "sommet_du_cou": [
          238.2,
          180.9
        ],
        "sommet_de_la_tete": [
          238.2,
          180.9
        ],
        "coude": [
          239.0,
          209.0
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          193.0,
          188.9
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.556
      }
    },
    {
      "time": 0.8333,
      "angles_deg": {
        "tibia": 55.92,
        "cuisse": -10.49,
        "tronc": -6.76,
        "bras": -100.73,
        "avant_bras": -92.92
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.1,
          194.7
        ],
        "hanche": [
          190.0,
          192.5
        ],
        "epaule": [
          230.5,
          185.9
        ],
        "sommet_du_cou": [
          238.4,
          184.6
        ],
        "sommet_de_la_tete": [
          238.4,
          184.6
        ],
        "coude": [
          240.1,
          212.2
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          193.1,
          191.3
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.557
      }
    },
    {
      "time": 1.0,
      "angles_deg": {
        "tibia": 56.33,
        "cuisse": -8.45,
        "tronc": -7.89,
        "bras": -104.97,
        "avant_bras": -97.22
      },
      "positions_px": {
        "cheville": [
          91.5,
          188.0
        ],
        "genou": [
          140.0,
          195.1
        ],
        "hanche": [
          190.0,
          195.0
        ],
        "epaule": [
          230.6,
          189.3
        ],
        "sommet_du_cou": [
          238.5,
          188.2
        ],
        "sommet_de_la_tete": [
          238.5,
          188.2
        ],
        "coude": [
          241.5,
          215.1
        ],
        "main": [
          264.0,
          202.0
        ],
        "centre_de_masse": [
          193.2,
          193.6
        ]
      },
      "equilibre": {
        "entre_les_deux_appuis": true,
        "fraction_de_la_base": 0.558
      }
    }
  ]
}
```

---

## Les questions à trancher

Dans l'ordre d'impact supposé, du plus fort au plus faible.

1. **Le tronc est-il trop court ?** 41 px pour une stature de 184.0 px. Le ratio attendu donnerait ~51 px, soit **10 px de plus**. Est-ce la cause principale du rendu « massif » ? Et si oui, faut-il changer le gabarit (donc TOUS les mouvements, squat compris) ou seulement assumer un personnage trapu ?
2. **Les jambes sont-elles trop longues ?** cuisse + tibia = 99.0 px contre ~87 px attendus, et chaque segment dépasse d'environ 4 px. Un raccourcissement déplacerait l'assise au sol : à faire ensemble avec le point 1, jamais tout seul.
3. **Le bras est-il trop court ?** épaule → main = 54.0 px, soit 29 % de la stature (référence ~33 %). Conséquence directe sur les pompes : avec un bras court, la main est proche de l'épaule, donc le corps est tassé et le coude se plie peu. C'est peut-être **le** défaut des pompes.
   Mesure qui enfonce le clou : en position basse, le **coude tombe à y = 215.1** alors que la ligne de sol est à 210.0, soit **5.1 px sous le sol** — et le trait du bras fait 15 px de large. Remonter le bassin pour le sauver réduirait l'amplitude du mouvement à presque rien : c'est la longueur du bras qui bloque, pas le réglage de la pose.
4. **Le pied est-il trop grand ?** 41 px, soit 22 % de la stature (référence ~15 %). En appui sur la pointe, il devient une masse très visible. Faut-il le raccourcir, ou seulement le dessiner plus fin ?
5. **La tête est-elle trop grosse ?** 28 px de haut, soit 15 % de la stature (référence ~13 %).
6. **Le rendu : faut-il séparer les segments ?** En planche, jambe, bassin et tronc s'alignent ; comme ils ont la même couleur et aucun contour, le corps devient une seule masse. Un liseré sombre par segment suffirait-il, ou faut-il une silhouette unique avec des articulations marquées ?
7. **Question de fond** : ce modèle 2D par vue déclarée (une seule jambe, un seul bras, la symétrie traitée par miroir) est-il suffisant pour un catalogue d'exercices, ou faut-il dès maintenant des volumes distincts par membre ?

## Ce qu'on ne veut pas

- **retoucher les angles d'un fichier de mouvement à la main** pour que le dessin soit plus joli : c'est le moteur qui doit produire une posture juste à partir d'une intention ;
- **allonger un segment** ou **déplacer un appui** pour faire passer une posture : si c'est impossible, le générateur doit le dire ;
- **casser les invariants** listés plus haut (appuis au pixel, longueurs constantes, centre de masse vérifié) ;
- **modifier le squat sans le dire** : il est validé à l'usage, un changement de gabarit le change aussi.

## Comment la réponse sera jugée

- les **40 scénarios** de `tests/test_coach_mannequin.py` et les 64 de `tests/test_coach.py` doivent rester au vert ;
- une correction de **gabarit** doit être chiffrée (pixels, ratio avant/après) et assumée pour les deux mouvements ;
- une correction de **rendu** doit être montrable sur une image, sans toucher aux nombres ;
- une correction de **moteur** doit expliquer pourquoi la solution actuelle est fausse, pas seulement proposer une autre.

