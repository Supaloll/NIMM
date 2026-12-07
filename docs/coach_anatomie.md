# Provenance des données anatomiques — décision du 06/12/2026

> Note courte, **décision** et non étude. Elle dit d'où viennent les chiffres du
> gabarit, comment ils ont été obtenus, et ce qu'on n'a pas le droit d'en faire.
> Validée par Laurent : **piste B — extraire les données, pas le moteur.**

## 1. La décision en une phrase

**On extrait une fois, hors ligne, les valeurs anatomiques du modèle
RajagopalLaiUhlrich2023, et on les recopie dans notre gabarit avec leur source.**
Aucun moteur externe n'entre dans NIMM, aucune dépendance n'est ajoutée, et le
fichier `.osim` (900 Ko) ne rejoint jamais le dépôt.

## 2. La source exacte

| | |
|---|---|
| Modèle | **RajagopalLaiUhlrich2023.osim** |
| Où | `opensim-org/opensim-models`, dossier `Models/Rajagopal` |
| Références | Rajagopal et al. (2016), *IEEE Trans. Biomed. Eng.* 63(10):2068-2079 ; Lai, Arnold & Wakeling (2017) pour la grande flexion ; Uhlrich et al. (2022) pour les courbes passives |
| Pourquoi celle-là | c'est la version **conçue pour les grandes flexions de genou et de hanche** (genou 140° au lieu de 120°, cheville ±50° au lieu de −40/+30°) — donc celle qui correspond à un squat |
| Contenu | 22 corps rigides, 20 articulations, 39 coordonnées, 66 markers, 80 muscles |
| Consulté le | 06/12/2026, fichier de 922 865 octets |

**Convention de mesure retenue (décision de Laurent)** : distances entre
**centres articulaires**. Les ratios anthropométriques (Drillis & Contini)
serviront éventuellement aux **contours extérieurs**, jamais aux longueurs du
squelette. On ne mélange plus les deux.

## 3. Ce que j'ai vérifié, point par point

| Question de Laurent | Réponse mesurée |
|---|---|
| **Position neutre** | `default_value = 0` pour **toutes** les coordonnées, et ce zéro correspond au neutre anatomique : hanche debout, genou tendu, cheville à 90°, dos droit. **Compatible avec notre champ `neutre`** |
| **Sens des rotations** | flexion de hanche autour de l'axe **Z** (`0 0 1`), genou autour de **X** (`1 0 0`), dos et épaule autour de Z/X/Y. Le signe se lit dans les bornes : hanche **−30 / +120** ⇒ flexion positive. On le reporte dans notre `sens` |
| **Unités** | **radians** et SI. Le fichier ne le déclare pas (`units` absent), mais les bornes (`−0.8726`, `2.0944`) ne laissent aucun doute. **On convertit en degrés** et on le note |
| **Nature des limites** | ⚠️ **corrigé le 07/12/2026 (vérifié avec OpenSim 4.5.2)** : l'ancienne phrase « aucun attribut `locked`, `clamped` ni `prescribed` » était **fausse**. Il existe bien `<clamped>true</clamped>` (borné) et `<locked>` ; la plupart des coordonnées sont `locked=false`, mais **`subtalar_angle_r` et `mtp_angle_r` sont `locked=true`**. Les bornes restent des **plages admissibles documentées par les auteurs**, pas des butées dynamiques du moteur. Détail dans `docs/coach_opensim.md` |
| **Couplages** | ⚠️ **le genou est un mécanisme** : une seule coordonnée (`knee_angle_r`) pilote **3 rotations et 3 translations** (genou « gait », avec glissement et `knee_angle_r_beta` interne). Dos et épaule ont **3 degrés de liberté** chacun. Notre charnière 2D est une **simplification assumée** |

**Conséquence** : que notre squat passe avec la nouvelle cheville ne prouve rien
d'anatomique (tu as raison). Ce qu'on peut dire, c'est que nos valeurs deviennent
**cohérentes avec une source publiée**, que le neutre et le sens concordent. C'est
un progrès de **traçabilité**, pas une validation clinique.

## 4. Les valeurs extraites

Longueurs en **millimètres**, distance entre centres articulaires, telles que les
sort `outils/coach/importer_anatomie.py` :

| Segment | Modèle (mm) | × 0,107237 = px |
|---|---|---|
| fémur (hanche → genou) | **409,6** | 43,9 |
| tibia (genou → cheville) | **396,5** | 42,5 |
| humérus (épaule → coude) | **286,7** | 30,7 |
| avant-bras (coude → poignet) | **252,5** | 27,1 |
| bassin, entre les deux hanches | **154,5** | 16,6 |
| épaules, entre les deux centres | **340,0** | 36,5 |
| hanche → épaule | **541,1** (3D) | 58,0 |
| hanche → cheville | **806,1** | 86,4 |
| cheville → tête des métatarses | **137,6** | 14,8 |

*Valeurs corrigées le 06/12/2026 après la vérification demandée par ChatGPT : voir
le § 7 ter.* Les positions dans le plan sagittal, hanche = origine (mm) :

| Articulation | avant | haut |
|---|---|---|
| hanche | 0,0 | 0,0 |
| genou | −4,5 | −409,6 |
| cheville | −6,4 | −806,1 |
| sous-astragalienne | −55,2 | −848,0 |
| métatarses | +123,6 | −850,0 |
| lombaire | −44,4 | +160,0 |
| épaule | −41,3 | +531,5 |
| coude | −28,1 | +245,2 |
| poignet | −43,6 | −3,6 |


⚠️ **Une distance 3D n'est pas une longueur de segment dans un dessin 2D.** Le
vecteur hanche → épaule mesure 541,1 mm en 3D, mais il contient un décalage
**latéral de 92,7 mm** qui n'existe pas de profil. Ses composantes :
**avant −41,3 mm, haut +531,5 mm, latéral +92,7 mm.** La longueur à retenir pour
notre squelette 2D est la **projection sagittale** (avant + vertical) :

> **hanche → épaule en projection sagittale = 533,1 mm, soit 57,2 px.**

Et la **somme des deux tronçons** (hanche → lombaire 183,1 + lombaire → épaule
408,6) vaut **591,7 mm** : c'est elle qui doit être supérieure à la distance
directe, et elle l'est. Les « 531,5 mm » annoncés d'abord étaient en réalité la
somme des composantes **verticales**, pas une longueur — correction du 06/12/2026.


**Le pied se mesure en trois morceaux**, parce qu'OpenSim lui donne trois corps :
`talus` (cheville), `calcn` (sous-astragalienne) et `toes` (métatarses). Arrière-
pied **64,8 mm**, avant-pied **178,8 mm**. Un seul « pied » serait ambigu.

**Stature du sujet de référence : 1 706,5 mm.** Attention, c'est une valeur
**estimée** : le modèle n'a **aucun marker au sommet de la tête**. On part de
**C7** (le marker le plus haut du torse, 435 mm au-dessus de l'origine du torse)
et on ajoute **250 mm** de tête. Le facteur d'échelle en découle :
**183 / 1 706,5 = 0,107237 px/mm**, appliqué à **toutes** les dimensions.

Masses (kg) et centres de masse locaux :

| Corps | Masse | Centre local | Fraction du segment |
|---|---|---|---|
| pelvis | 11,777 | (−70,7 ; 0 ; 0) | — |
| fémur | 9,3014 | (0 ; −170,0 ; 0) | 41,5 % |
| tibia | 3,7075 | (0 ; −186,7 ; 0) | 46,7 % |
| torse (tête comprise) | 26,8266 | (−30,0 ; 320,0 ; 0) | — |
| humérus | 2,0325 | (0 ; −164,5 ; 0) | 57,5 % |
| ulna + radius | 1,215 | (0 ; −120,5 ; 0) | — |
| main | 0,4575 | (0 ; −68,1 ; 0) | — |
| calcanéum | 1,250 | (100,0 ; 30,0 ; 0) | — |
| orteils | 0,2166 | (34,6 ; 6,0 ; −17,5) | — |
| **total** | **75,337** | | |

Bornes de la version 2023, en degrés : hanche **−30 / +120**, genou
**0 / +140**, cheville **−50 / +50**, sous-astragalienne ±35, orteils (MTP)
**−45 / +30**.

**Après séparation de la tête** (voir § 5) : tête **6,027 kg** (8 % [ESTIME]),
tronc restant **20,800 kg** avec un centre **recalculé**. La vérification
`masse × centre` avant/après donne un écart de **0,000000** : la masse totale et
le centre de masse global du modèle sont conservés exactement.


## 5. Les transformations qu'on applique

1. **Échelle** : un seul facteur, `stature_cible / stature_modele`. La stature du
   modèle est **1 706,5 mm** (C7 + 250 mm, **estimée**). Facteur :
   **0,107237 px/mm**, appliqué à toutes les dimensions.
   ⚠️ On ne l'obtient **pas** en additionnant les longueurs de segments : la
   chaîne du tronc n'est pas rectiligne (l'articulation lombaire est en avant des
   hanches), et la tête n'existe pas comme corps. Ce sont trois choses distinctes,
   comme le demandait Laurent : la **stature du sujet**, les **distances entre
   centres articulaires**, et la **hauteur extérieure** de notre mannequin (183 px,
   cible graphique).
2. **Fusion des corps** : plusieurs corps OpenSim deviennent **un** segment NIMM.
   La masse est la **somme**, le centre de masse est le **barycentre pondéré** —
   jamais une moyenne simple. Trois fusions :
   * `ulna` + `radius` → `avant_bras` ;
   * `tête` + une part du torse → `tete` — attention, **le modèle n'a pas de corps
     tête** : il faudra lui attribuer une fraction, ce qui est **une estimation à
     documenter comme telle** ;
   * `talus` + `calcn` + `toes` → `pied` + `orteils`.
3. **Normalisation** : les fractions sont divisées par le **total** des corps
   retenus, pour sommer exactement à 1.
4. **Conversion** radians → degrés, et repère OpenSim (Y vers le haut, Z latéral)
   → notre repère 2D (Y vers le bas), avec un **miroir à documenter**.

## 6. Ce qu'on ne prend pas

- les **22 corps** et les **39 coordonnées** : on reste à notre modèle minimal ;
- les **80 muscles**, les **66 markers**, les **81 maillages** ;
- les **couplages du genou** : notre charnière 2D suffit pour un pictogramme ;
- le **fichier `.osim`** lui-même : il n'entre pas dans le dépôt.

## 7. Licence — et la limite de mon information

- **OpenSim** (le logiciel) est **Apache 2.0**. Cela ne dit **rien** de la licence
  des modèles.
- `opensim-models` n'a **aucun fichier LICENSE à la racine**.
- La page SimTK du projet (`simtk.org/projects/full_body`) affiche bien un champ
  « **License** », mais son contenu n'est pas lisible sans suivre le lien, et je
  **ne l'ai pas obtenu**. La publication, elle, dit seulement que le modèle est
  « freely available » et **encourage** sa réutilisation.

**Décision prudente** : on **ne versionne pas de données brutes** extraites du
modèle. On garde uniquement des **valeurs retenues et arrondies**, avec la
**citation bibliographique**. Des nombres de ce genre (longueur d'un fémur,
amplitude d'une cheville) sont des **faits**, pas une œuvre. Si on voulait
redistribuer davantage, il faudrait d'abord **obtenir la licence exacte**.

## 7 bis. La vérification demandée par ChatGPT (06/12/2026)

ChatGPT a relu `importer_anatomie.py` et pointé une faiblesse **réelle** :
`chaine_neutre()` additionnait les translations des frames sans composer les
transformations. Vérification faite, **trois erreurs** en découlaient :

1. **La translation n'était pas tournée** par l'orientation accumulée du parent,
   et celle de la **frame enfant** n'était pas retirée. La formule correcte est
   `T_enfant = T_parent · F_parent · F_enfant⁻¹`.
2. **`orientations()` n'appliquait que la frame parente**, en oubliant celle de
   l'enfant.
3. **Les centres articulaires étaient confondus avec les origines des corps.**
   Pour la hanche, la frame vaut (0,0,0) donc c'est pareil ; pour le genou, la
   frame `tibia_r_offset` **n'est pas à l'origine** du tibia. C'est ce qui
   donnait un fémur de 406,1 mm.

**La preuve que c'est corrigé** : le fémur retrouve **exactement 409,6 mm**, qui
est sa valeur dans le fichier (`femur_r` → genou = (−4,5 ; −409,6 ; −1,8), de
norme 409,6). C'est un **invariant** : la distance entre deux centres
articulaires d'un même corps ne dépend pas du repère.

**Le symptôme était bien celui qu'il soupçonnait** : les deux chevilles étaient
à **1,8 mm** l'une de l'autre, ce qui les confondait. Après correction, les
**orteils sont à 109,8 mm** d'écart, et les **acromions à 260,0 mm** — deux
valeurs plausibles pour un adulte.

**Ce qui a changé dans les valeurs** : tibia 400,1 → **396,5**, fémur 406,1 →
**409,6**, hanche → cheville 809,7 → **806,1**, hauteur de la cheville au sol
51,8 → **55,4 mm**.

**Ce qui reste à contrôler**, et je ne le cache pas :

- les markers `RASH`/`LASH` et `RPSH`/`LPSH` donnent **340 mm** entre eux : ce ne
  sont **pas** les hanches, ils sont définis dans le **torse** (vérifié le
  06/12/2026). Deux markers thoraciques symétriques à ±170 mm, c'est cohérent —
  mon libellé initial « hanches » était faux, pas la mesure ;
- le **sens du genou** reste non concluant par le test numérique (+5° déplace le
  tibia latéralement, ce qui ne décrit pas une flexion) : c'est un **mécanisme à
  trois rotations** pilotées par une seule coordonnée, et le test n'en applique
  qu'une. On garde donc notre convention interne (flexion positive) **sans
  prétendre avoir vérifié le signe d'OpenSim**.
- les **unités angulaires** des frames sont supposées en **degrés** (convention
  OpenSim) ; ça n'a pas été vérifié contre une référence externe.

Si un doute subsiste, la prochaine étape serait d'**installer OpenSim hors ligne**
une seule fois pour comparer les coordonnées — sans jamais l'intégrer à NIMM.


## 7 ter. Ce que l'outil a corrigé dès son premier essai

Quatre erreurs d'extraction, trouvées en comparant les résultats à ce qu'on
attendait. Elles valent d'être écrites, parce qu'elles se reproduiraient :

1. **Les frames identifiées par leur ordre** dans le fichier → deux longueurs
   fausses (un avant-bras de 29,9 mm, un pied de « 178,8 mm »). Il faut les
   identifier par `socket_parent_frame` et `socket_child_frame`.
2. **Les `UniversalJoint` oubliés** → les poignets, donc les mains, sortaient de
   la chaîne, et le centre de masse se calculait sur **74,422 kg au lieu de
   75,337**.
3. **« La longueur de l'avant-bras »** confondue avec la distance entre les deux
   os — l'ulna et le radius sont **parallèles**. La bonne valeur est 252,5 mm,
   pas 29,9.
4. **Le point distal du test de signe** pris juste après l'articulation : la
   cheville et le poignet ont leur articulation suivante à l'origine, donc un
   déplacement nul. Il faut prendre le **descendant le plus lointain**.

Ces quatre erreurs sont de la même famille : **une donnée juste mal interprétée
ressemble exactement à une donnée fausse**. D'où la règle : vérifier chaque valeur
contre un ordre de grandeur connu — un fémur fait ~400 mm, pas 4 ni 4 000.

## 8. La planche statique

**`VOIR_MANNEQUIN.bat`** (double-clic) lance `outils/coach/planche.py` et ouvre
`frontend/coach_anim/planche_mannequin.html` : trois vues, sans animation.

| Vue | Ce qu'elle montre |
|---|---|
| Nouveau, profil | tête, tronc, jambe, pied, avec les **centres articulaires en ambre** (masquables d'un bouton) |
| Nouveau, face | épaules 36,5 px entre centres, bassin 16,6 |
| Ancien, profil | ramené **à la même hauteur de dessin**, pour comparer les proportions et non l'échelle |

**Ce qu'on y voit d'utile** : les jambes **raccourcissent** (99 → 86,8 px) et le
tronc **s'allonge** (41 → 57,2). C'est le changement attendu, et il se voit.

**Ce qui est encore faux ou laid, et qu'il faut dire** :

- l'habillage est une **ébauche** : des traits épais avec contour, pas des volumes
  dessinés. On distingue les segments, on n'a pas encore un mannequin élégant ;
- de **face, les pieds sont presque joints** dans le modèle (chevilles à ±1,8 mm),
  ce qui donne une silhouette en « A ». C'est fidèle, mais ce n'est peut-être pas
  ce qu'on veut montrer ;
- le **poignet** est placé par **estimation** : sa position réelle n'a pas pu être
  composée (repères particuliers des `UniversalJoint`). À corriger avant d'en
  tirer une conclusion sur la longueur du bras ;
- le **cou** et la **tête** sont dessinés à partir de valeurs estimées.

**Rien de tout cela ne touche le moteur** : la planche est un jeu de positions en
dur, sans cinématique. Le gabarit actuel et ses 117 tests n'ont pas bougé.



## 9. Ce qui reste ouvert


1. **La stature est ESTIMÉE, pas mesurée** : le modèle n'a aucun marker au sommet
   de la tête. On part de C7 (435 mm dans le torse) et on ajoute **250 mm**. Ce
   chiffre est un ordre de grandeur anthropométrique, **à vérifier** — et si une
   source donne la taille du sujet de référence du modèle, c'est elle qu'il faut
   prendre.
2. **La tête** : le modèle ne la sépare pas du torse. Sa masse (8 %) et son centre
   (100 mm sous le sommet) sont **estimés**. Le reste est recalculé exactement.
3. **Le tronc** : **533,1 mm** en projection sagittale entre la hanche et l'épaule
   (541,1 en 3D, mais avec 92,7 mm de décalage latéral). Soit **57,2 px** à notre
   échelle, contre 41 px aujourd'hui : le tronc va s'allonger de 16 px.
4. **La licence exacte** du modèle (point 7).
5. **Le sens des rotations** : ~~le test numérique donne des déplacements dans le
   repère du corps parent, pas dans le monde ; pour le genou et la cheville, il
   faudra une lecture plus fine avant de figer `sens`.~~ **Réglé le 07/12/2026 :
   les 8 signes sont mesurés par OpenSim lui-même (voir `docs/coach_opensim.md`
   § 6). Ils ne dépendent plus de notre extracteur.**


