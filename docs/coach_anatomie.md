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
| **Nature des limites** | ⚠️ **aucun attribut `locked`, `clamped` ni `prescribed`**. On ne peut donc **pas** conclure que ces bornes sont imposées par le moteur. Ce sont des **plages admissibles documentées par les auteurs**, pas des butées absolues. **Exactement la nuance que tu soupçonnais** |
| **Couplages** | ⚠️ **le genou est un mécanisme** : une seule coordonnée (`knee_angle_r`) pilote **3 rotations et 3 translations** (genou « gait », avec glissement et `knee_angle_r_beta` interne). Dos et épaule ont **3 degrés de liberté** chacun. Notre charnière 2D est une **simplification assumée** |

**Conséquence** : que notre squat passe avec la nouvelle cheville ne prouve rien
d'anatomique (tu as raison). Ce qu'on peut dire, c'est que nos valeurs deviennent
**cohérentes avec une source publiée**, que le neutre et le sens concordent. C'est
un progrès de **traçabilité**, pas une validation clinique.

## 4. Les valeurs extraites

Longueurs en **millimètres**, distance entre centres articulaires :

| Segment | Modèle | Remarque |
|---|---|---|
| fémur (hanche → genou) | **409,6** | |
| tibia (genou → cheville) | **400,0** | |
| humérus (épaule → coude) | **286,3** | |
| avant-bras (coude → poignet) | **235,8** | |
| bassin, entre les deux hanches | **154,5** | répond à ta question : ce sont les **centres articulaires**, pas la largeur extérieure |
| épaules, entre les deux centres | **340,0** | la largeur **dessinée** sera plus grande (~44 px à notre échelle), ce qui réconcilie les deux chiffres |
| hanche → épaule | **531,5** | via l'articulation lombaire (160 + 371,5) |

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

## 5. Les transformations qu'on applique

1. **Échelle** : un seul facteur, `stature_cible / stature_modele`. La stature du
   modèle se déduit de la hauteur du bassin (0,94 m) et de la chaîne
   hanche → épaule → sommet de la tête : **environ 1 700 mm**. On la **recalcule**
   dans l'outil plutôt que de la recopier.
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

## 8. Ce qui reste ouvert

1. **La stature de référence du modèle** : à calculer dans l'outil (hauteur du
   bassin + chaîne jusqu'au sommet de la tête), pas à estimer à la main.
2. **La tête** : le modèle ne la sépare pas du torse. Il faudra choisir une
   fraction (~8 %, tables anthropométriques) et **le dire**.
3. **Le tronc** : la chaîne hanche → lombaire → épaule donne **531,5 mm**, bien
   plus que nos 41 px actuels. À vérifier à l'échelle avant de figer.
4. **La licence exacte** du modèle (point 7).

