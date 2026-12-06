# Mannequin articulé et fabrique d'animations — analyse et décisions

> Note du 06/12/2026. Réponse à la proposition de ChatGPT transmise par Laurent
> (« un mannequin humain articulé universel, capable de reproduire des mouvements
> dans le respect de contraintes biomécaniques »). Ce document fige les décisions
> **avant** d'écrire une ligne de code.

---

## 1. Verdict d'ensemble

**J'accepte l'architecture.** Elle est juste, et elle répond exactement au défaut
de mes deux tentatives : je dessinais des positions, donc chaque exercice était
un travail nouveau, avec ses propres erreurs. Une fabrique change l'échelle du
problème.

Trois raisons précises :

1. **La séparation en quatre couches** (squelette / moteur / définitions /
   rendu) est ce qui rend les 80 exercices tenables : ajouter un exercice devient
   écrire un JSON, pas redessiner un personnage.
2. **« Le JSON ne contient aucune instruction de dessin SVG »** est la phrase la
   plus importante de la proposition. Sans elle, on obtient 80 fichiers
   incompatibles au bout de six mois.
3. **Les points d'appui fixes** (les pieds ne glissent pas pendant un squat)
   attaquent le défaut le plus visible de mon dessin, que je n'avais même pas
   identifié : mon pied bougeait en position accroupie.

## 2. Un point où ChatGPT a raison contre moi

La proposition corrige une règle que j'avais écrite dans le brief :

> « la règle selon laquelle le genou ne doit jamais dépasser la pointe du pied
> pendant un squat est incorrecte. Ce dépassement peut être parfaitement
> naturel. »

**C'est exact, et je retire ma règle.** Le genou qui avance au-delà des orteils
est une position normale du squat, et les travaux sur le sujet ne montrent pas de
risque accru pour des genoux sains. C'était une croyance de salle de sport, pas
de la biomécanique — je l'avais recopiée sans la vérifier, ce qui est exactement
le défaut que ce projet doit éviter.

**Ce qui reste vrai**, et qui n'est pas la même chose : dans mon dessin, le
**tibia repartait vers l'arrière** depuis un genou placé absurdement en avant,
ce qui produisait une jambe dont la flexion était inversée. L'invariant à coder
n'est donc pas « le genou reste derrière le pied », mais :

- **la longueur d'un segment ne change jamais** ;
- **le sens de flexion d'une articulation est respecté** (le genou plie dans un
  seul sens, le coude dans un seul sens) ;
- **les appuis déclarés fixes ne glissent pas**.

Ces trois invariants sont mesurables. La règle du genou ne l'était pas.

## 3. Ce que je tempère (trois points)

### 3.1 L'ambition esthétique est le vrai risque du projet

« Mannequin athlétique stylisé, volumes corporels, courbes de Bézier, accents
ambrés sur les muscles sollicités » : c'est atteignable, mais c'est **là** que le
chantier peut s'enliser, pas dans la cinématique. Un moteur parfait avec un
rendu en bâtons ne conviendra pas ; un rendu superbe avec une cinématique fausse
sera pire que les photos actuelles.

**Décision** : valider le **style sur une image statique** avant de construire
quoi que ce soit d'autre. C'est l'étape 1 de ChatGPT, et elle est bien vue.

### 3.2 L'équilibre et le centre de masse : bonus, pas invariant

« Estimation simplifiée du centre de masse » et « vérification approximative de
l'équilibre » peuvent devenir un puits sans fond, pour un gain pédagogique
faible : l'utilisateur regarde un pictogramme à deux mètres, il ne vérifie pas
que le polygone de sustentation contient le centre de masse.

**Décision** : le centre de masse est **calculé et affiché dans l'outil de
diagnostic**, jamais utilisé comme contrainte bloquante. Le squelette doit
pouvoir produire une posture bancale sans refuser de la dessiner.

### 3.3 Le squelette 3D projeté : pas maintenant

La proposition l'ouvre comme option. C'est effectivement la bonne réponse à
terme pour les vues de face et les membres asymétriques, mais c'est un
investissement qui double le travail avant d'avoir prouvé quoi que ce soit.

**Décision** : squelette **2D par vue déclarée** (`profil` ou `face` dans le
JSON). La vue de face traite la symétrie par un miroir ; la vue de profil gère
l'asymétrie (fentes) en décalant légèrement les membres arrière, avec un
assombrissement pour la profondeur. On passera en 3D seulement si un exercice du
banc d'essai s'y casse les dents.

## 4. Architecture retenue

Quatre couches, avec une règle de dépendance **strictement descendante** :
les données ne connaissent pas le moteur, le moteur ne connaît pas le rendu.

```
outils/coach/                     outil de fabrication (hors application)
  gabarit.json                    proportions universelles, en pixels
  squelette.py                    segments, hiérarchie, longueurs, limites
  cinematique.py                  cinématique directe et inverse (2 segments)
  contraintes.py                  invariants vérifiables, violations listées
  rendu_svg.py                    géométrie -> SVG autonome
  generer.py                      CLI : un JSON d'exercice -> un SVG + un rapport
  demo.py                         page de démonstration et outil de diagnostic

modules/coach/mouvements/         définitions, versionnées, sans dessin
  squat.json

frontend/coach_anim/              SVG produits, versionnés (texte, léger)
  squat.svg

tests/test_coach_mannequin.py     invariants : longueurs, appuis, sol, poids, XML
docs/coach_mannequin.md           ce document
```

Pourquoi `outils/` et pas `modules/` : le générateur **n'est pas exécuté pendant
une séance**. NIMM affiche un SVG déjà produit. C'est une machine-outil, pas un
service — la même distinction que `bonds/` (outils de préparation) face à
`modules/` (services appelés par le Hub).

Les SVG produits sont **versionnés** : ce sont des fichiers texte de quelques
kilo-octets, ils se relisent dans un diff, et surtout l'application n'a pas
besoin de Python pour les afficher.

## 5. Conventions mathématiques (à figer avant tout code)

Sans elles, chaque exercice inventera son propre vocabulaire et le moteur
deviendra illisible.

- **Repère** : celui du SVG — origine en haut à gauche, `x` vers la droite,
  `y` vers le **bas**, unité = pixel du cadre 320×240.
- **Angles** : en degrés, **mesurés dans le repère du segment parent**, `0°` =
  segment qui pointe vers le bas (le long de `+y`), sens **horaire positif** à
  l'écran. C'est le sens qui rend un squat lisible : `+` fait partir la cuisse
  vers l'arrière, `−` vers l'avant.
- **Segment** : `{nom, parent, longueur, angle_repos, angle_min, angle_max}`.
  La longueur est **constante** et n'existe qu'à un seul endroit : le gabarit.
- **Hiérarchie** (racine = bassin) :
  - bassin → tronc → cou → tête ;
  - tronc → épaule G/D → bras → avant-bras → main ;
  - bassin → cuisse G/D → tibia → pied.
- **Vue** : `profil` ou `face`, déclarée par l'exercice. Elle ne change pas le
  squelette, seulement la projection et l'habillage.
- **Contacts** : `{segment, point, fixe: true/false}`. Un contact fixe ne bouge
  pas pendant tout le cycle : c'est l'invariant le plus important du projet.

## 6. La méthode de calcul retenue (et ce que je refuse de faire)

**Le bassin est le paramètre du mouvement ; les membres sont résolus par
cinématique inverse.**

Concrètement, pour chaque exercice, les images-clés décrivent la **position et
l'orientation du bassin** et du tronc. Les pieds et les mains sont soit libres,
soit déclarés fixes. Le moteur :

1. place le bassin et le tronc (**cinématique directe**) ;
2. pour chaque membre qui doit atteindre un point fixe, calcule les angles par
   **IK à deux segments** — résolution analytique par la loi des cosinus, avec
   choix explicite de la solution (genou vers l'avant, coude vers l'arrière) ;
3. vérifie les invariants sur **toutes** les positions interpolées, pas seulement
   sur les images-clés.

Pourquoi cette répartition : une IK globale à quatre contacts (les pompes)
demande une résolution de chaîne fermée, qui est instable et difficile à
expliquer quand elle échoue. En paramétrant le bassin, chaque membre redevient un
problème à deux segments — donc une formule, pas une optimisation. Si un exercice
ne rentre pas dans ce cadre, on l'ajoutera **au moteur**, jamais au dessin.

**Ce que je refuse** : ajuster une longueur de segment, déplacer un contact fixe
ou ajouter un décalage visuel pour « faire passer » une posture. Si une position
est impossible, le générateur doit le dire et refuser. C'est la règle que
ChatGPT pose et c'est la bonne.

## 7. Plan, avec un critère d'arrêt

| Étape | Livrable | Validation |
|---|---|---|
| **1** | Gabarit + squelette + cinématique directe. Une page de démo montre le mannequin **debout de profil, debout de face, mi-squat, squat bas**, en mode « squelette » et en mode « rendu ». | Laurent regarde. **Si le style ne plaît pas, on s'arrête ici** et on garde les photos. |
| **2** | IK jambe + `squat.json` + le SVG animé du squat. | Pieds qui ne glissent pas, genou qui plie dans le bon sens, lisible à deux mètres. |
| **3** | Banc d'essai : pompes (appuis multiples), jumping jack (face, symétrie), fentes (asymétrie), dips (objet), étirement des quadriceps (position tenue). | Chaque exercice passe les tests automatiques **et** l'œil de Laurent. |
| **4** | Intégration : un champ `animation` dans le catalogue, le lecteur affiche l'animation si elle existe, les photos sinon. | Une séance réelle, sans régression. |
| **5** | Les 80, par lots, en commençant par ceux que NIMM propose le plus. | — |

**Critère d'arrêt global** : si l'étape 1 ne convainc pas, on n'insiste pas. Le
fondu de 0,45 s sur les photos reste un état acceptable, et c'est déjà en place.

## 8. Difficultés prévisibles (écrites d'avance)

1. **Le pied n'est pas un point** : c'est une surface avec un talon et une
   pointe. Un contact « fixe » doit préciser lequel des deux reste au sol, sinon
   le pied glissera visuellement même si le point de contact, lui, est stable.
2. **Les keyframes CSS ne connaissent pas l'IK** : l'IK est résolue **au
   précalcul**, puis on écrit dans le SVG les angles déjà calculés, à N instants.
   Compromis à mesurer : 12 à 20 positions par cycle, au-delà le fichier grossit
   pour un gain invisible.
3. **Les quatre appuis des pompes** : mains et pieds fixes, le tronc bouge. Ce
   sera le test le plus dur du banc d'essai, et c'est pour ça qu'il y est.
4. **La vue de face** d'un corps en 2D est plate : les épaules doivent être
   dessinées plus larges qu'en profil, ou le mannequin paraîtra filiforme.
5. **Le rendu avec volumes** : chaque segment porte une forme dessinée dans son
   repère local (un muscle effilé, pas un rectangle). C'est là que le style se
   gagne ou se perd — d'où l'étape 1.
6. **Le poids** : à mesurer à chaque étape, pas à la fin.

## 9. Tests automatiques prévus

`tests/test_coach_mannequin.py`, sur les SVG produits et sur les calculs :

- longueurs de segments constantes sur tout le cycle (tolérance 1e-6) ;
- angles dans leurs limites déclarées ;
- contacts fixes : écart maximal < 0,5 px entre toutes les positions ;
- aucune coordonnée sous le sol ni hors du cadre 320×240 ;
- aucune discontinuité entre deux positions consécutives ;
- poids < 40 Ko ;
- XML valide ;
- aucun `<script>`, aucune URL externe, aucune police incorporée ;
- la règle `prefers-reduced-motion` est présente et fige une position lisible.

Et une phrase pour finir, parce qu'elle compte plus que les tests : **un fichier
techniquement valide mais laid ou trompeur n'est pas un livrable.** C'est l'œil
de Laurent qui tranche, pas la suite de tests.

## 10. La maquette de ChatGPT, mesurée (06/12/2026)

Laurent a fourni une définition JSON du squat et un SVG produit
(`docs/squat_nimm.svg`). Verdict : **c'est une très bonne base**, meilleure que
mes deux tentatives, et on part de là.

### Ce qui est juste, et vérifié

| Point | Constat |
|---|---|
| Poids | **1 923 caractères** (~2 Ko) pour 80 exercices : 160 Ko au total. Largement sous la limite. |
| Technique | XML valide, **aucun script**, `prefers-reduced-motion` géré (figé sur la position basse), groupes articulés imbriqués, animation CSS de 2,8 s. |
| Style | Le pied et le torse sont des **formes fermées en courbes de Bézier**, la tête est une ellipse proportionnée, le bras porte un contour. Ce n'est pas un bâton : c'est un mannequin. |
| **Appuis fixes** | **Mesuré** : le pied donne `x=151,71 / y=200` à tous les instants du cycle. Il ne glisse pas d'un pixel. C'est la promesse la plus importante, et elle est tenue. |
| Position basse | Crédible : cuisse horizontale, buste incliné, bras tendus devant, appui plantaire. |

### Ce qui doit être corrigé avant d'industrialiser

1. **Le pied flotte 3 px au-dessus du sol.** Mesuré : le pied occupe y=200 à
   215, la ligne de sol est à **218**. Visible à l'œil nu sur la position debout.
2. **Les signes du JSON et du SVG ne concordent pas.** Le JSON dit
   `knee: 94` et `shoulder: 90` ; le SVG applique `thigh: -94` et `arm: -90`.
   C'est une convention de signe implicite, recopiée à la main : sur 80
   exercices, elle produira des incohérences. **Une seule convention, écrite.**
3. **Le format ne dit pas que les angles sont relatifs au segment parent.** Le
   SVG le prouve (les rotations se cumulent : `thigh −94°` dans `shin +24°` donne
   une cuisse à −70° du sol). À écrire dans le format, sinon chaque auteur
   comprendra l'inverse.
4. **Aucune borne articulaire.** Rien n'empêche `knee: 300`. Il faut
   `angle_min` / `angle_max` par articulation, comme prévu au § 5.
5. **Le tibia est grisé** (`#a8a6a4`) alors qu'il n'y a **qu'une jambe dessinée** :
   l'œil lit un membre en arrière-plan. Incohérent — c'est le traitement de
   profondeur appliqué à un membre qui n'a pas de jumeau.
6. **`"view": "side"`** là où la convention dit `profil`. Détail, mais il faut
   trancher une fois pour toutes.
7. **Le pied est peu lisible en position debout** : petit, et le tibia semble
   sortir du talon.

### Le point le plus important : il n'y a pas encore de fabrique

Le JSON et le SVG **ne sont reliés par aucun code**. Les angles du CSS ont été
recopiés à la main depuis le JSON (`2800` → `2.8s`, `pingpong` → paliers 0/50/100,
`fixed_contacts: feet` → pied sans animation). C'est une **maquette**, pas une
chaîne de production.

Pour 80 exercices, il faut le générateur. Et la maquette devient alors un
**test de référence** : si le générateur reproduit ce SVG à partir du JSON, il
est juste.

### Conséquence sur l'étape 1

On ne dessine pas un mannequin de zéro : **on part de cette maquette**, et
l'étape 1 devient :

1. extraire le **gabarit** de la maquette (tibia 49, cuisse 50, tronc ~53, tête
   24×28, pied 36×15, bras 54, épaule à 41 du bassin) dans `gabarit.json` ;
2. écrire le squelette et la cinématique qui, à partir des angles du JSON,
   doivent **retrouver exactement** ces positions ;
3. écrire le rendu qui produit le **même SVG** (mêmes paths, mêmes styles) ;
4. corriger les sept points ci-dessus ;
5. vérifier par un test que le SVG généré reste visuellement identique à la
   maquette, aux corrections près.

La maquette validée devient la référence : c'est ce qui garantit que 80 exercices
se ressembleront.

## 11. Étape 1 — livrée (06/12/2026)

### Ce qui existe maintenant

| Fichier | Rôle |
|---|---|
| `outils/coach/gabarit.json` | les 8 segments, leurs longueurs, **leur vecteur de repos** et leurs bornes articulaires |
| `outils/coach/cinematique.py` | cinématique directe (chaîne depuis le pied) et **IK à deux segments** (loi des cosinus) |
| `outils/coach/rendu_svg.py` | le style et la génération du SVG autonome |
| `outils/coach/generer.py` | CLI : un JSON de mouvement → un SVG + un rapport de validation |
| `outils/coach/demo.py` | la page de démonstration (3 postures × 2 vues + l'animation) |
| `modules/coach/mouvements/squat.json` | la définition du squat, **signes unifiés** |
| `frontend/coach_anim/` | les SVG produits, versionnés (1,2 à 2,4 Ko chacun) |
| `tests/test_coach_mannequin.py` | **15 scénarios**, sans navigateur ni réseau |

**Page à regarder** : `frontend/coach_anim/demo_mannequin.html` (double-clic).

### Le résultat, mesuré

- les **longueurs de segments sont constantes** sur tout le cycle (écart < 1e-6) ;
- le **pied ne bouge pas** : c'est la racine, il n'a pas d'angle ;
- la géométrie **retrouve la maquette** de ChatGPT au demi-pixel près (genou
  161/158, hanche 161/108, épaule 161/67) ;
- le SVG fait **2 392 octets**, XML valide, sans script, sans ressource externe,
  avec un repli « animations réduites » qui fige la position basse ;
- l'IK atteint sa cible **au dix-millième de pixel**, et **lève** quand la cible
  est hors de portée au lieu d'allonger un segment.

### Les quatre bugs trouvés en construisant (et ce qu'ils apprennent)

1. **Le pied transmettait sa longueur** (41 px) comme s'il était un segment de
   chaîne. Tout le corps se retrouvait décalé de 41 px vers la droite. La racine
   ne transmet rien : son articulation distale est son origine.
2. **Le cou était dessiné dans le mauvais repère** : sa forme avait été recopiée
   de la maquette, où elle est exprimée par rapport à la hanche. Dans le repère
   local du cou, elle le plaçait 46 px trop haut.
3. **Le repli « animations réduites » visait `tibia` au lieu de `.tibia`** : il ne
   s'appliquait donc à rien du tout. Un point manquait.
4. **Le `<style>` d'un SVG inline est global au document.** Les trois postures de
   la page de démonstration partageaient les mêmes classes et les mêmes
   `@keyframes` : la dernière écrasait les autres, et chaque vignette montrait un
   instant différent du même mouvement. **C'est pourquoi la démo passe par des
   fichiers séparés en `<img>`** — ce qui valide au passage la contrainte « doit
   fonctionner dans une balise `img` ».

### Ce qui est encore imparfait, et qu'il faut trancher

- le **bras** est en deux segments (bras + avant-bras), chacun avec son contour :
  on voit une petite rupture au coude. Un contour unique demanderait une autre
  technique de dessin (forme continue), à faire si ça gêne ;
- la **tête** semble légèrement détachée : le cou fait 8 px, c'est peu à cette
  échelle ;
- la **hauteur totale** (179 px) est en dessous des 200-210 px du brief de
  ChatGPT. À trancher : on garde la maquette, ou on remonte le gabarit ?

### Ce qui reste à faire pour clore l'étape 1

**Le regard de Laurent.** Si le style convient, on passe à l'étape 2 (IK de la
jambe, squat animé propre). S'il ne convient pas, on s'arrête là et les photos
avec le fondu restent — c'est le critère d'arrêt écrit au § 7.

## Le moteur d'équilibrage — la recherche, pas la vérification (06/12/2026)

> Cette section est la **réponse** au constat décrit juste après
> (« Le centre de masse — Laurent avait raison »). L'ordre est inversé parce que
> les deux ont été écrites dans la même session : on lit ici le moteur, puis le
> défaut qu'il corrige.

### La demande

Laurent : « mathématiquement il tient encore debout, mais dans la réalité on ne
ferait pas un squat de cette façon. Il nous manque une notion : **la recherche de
l'équilibre, plutôt que la simple vérification**. Un humain adapte l'inclinaison
de son tronc, la position de son bassin, la flexion de ses chevilles. »

Et la consigne, qui vaut pour tout le chantier : **« ce que je ne voudrais surtout
pas, c'est que tu corriges simplement les angles du squat pour que le résultat
soit visuellement meilleur. C'est le moteur qu'on cherche à améliorer. »**

### Les cinq pistes, traitées une par une

| Piste | Ce qui a été fait |
|---|---|
| 1. CM pondéré, pas une moyenne | Vérifié : le barycentre pondéré donne **108** en y, une moyenne d'articulations donnerait **95** — **13 px d'écart**, donc le poids du tronc (50 %) sert vraiment. Un test le contrôle. |
| 2. Base d'appui = contacts réels | `base_appui()` accepte `{talon: bool, pointe: bool}`. Pied à plat : toute la base. Sur la pointe : la base commence à la cheville. Aucun contact : **erreur**, c'est une chute. |
| 3. Marge de stabilité | `score()` rend quatre informations : `dans_base` (survit), `dans_zone` (tient bien), `ecart` (distance normalisée à la cible), `marge` (pixels jusqu'au bord). |
| 4. Ajustement automatique | `equilibrer()` **avance ou recule le bassin** par balayage de 141 positions, recalcule la jambe par IK, et garde le buste solidaire de la cuisse. |
| 5. Vérification sur tout le mouvement | `cycle()` échantillonne **26 instants** entre les positions-clé (interpolation linéaire des angles) et mesure l'équilibre à chacun. |

### La cible : 40 % de la base, pas 55 %

Premier essai avec le milieu du pied (50-55 %) : **la position debout elle-même
était déclarée déséquilibrée**, ce qui n'a aucun sens. La raison est simple : la
cheville est déjà à **27 %** de la base, et le centre de masse d'un humain debout
tombe à peine en avant d'elle — quelques centimètres, pas au milieu du pied.

Cible retenue : **40 % de la base**, tolérance **± 18 %**. Soit, ici, une zone de
159 à 174 px. Debout (CM = 161,4) y est ; le défaut d'origine (151,9) n'y est pas.

### Le résultat sur le squat

| Position | Avant | Après le moteur | Ce qu'il a fait |
|---|---|---|---|
| Debout | 161,4 (dans la zone) | **161,4** | rien : déjà équilibré |
| Mi-descente | 151,9 (hors zone) | **166,8** | bassin **+15 px**, tibia 12 → 23,7°, cuisse −45 → −49,6° |
| Squat bas | 154,3 (hors zone) | **166,5** | bassin **+12 px**, tibia 24 → 37°, cuisse −94 → −100° |

**26 instants vérifiés, 0 hors zone.** Le bassin est maintenant à x = 145,9 en
position basse, au lieu de 133,9 : le squat n'est plus « assis en arrière ».

### Ce que le moteur change, et ce qu'il ne change pas

- **Il change** : la position horizontale du bassin (donc les angles de hanche et
  de cheville, recalculés par IK).
- **Il ne change pas** : la **hauteur** du bassin (la profondeur du squat est
  conservée, un test le vérifie), ni les longueurs de segment, ni les bornes
  articulaires (testées).
- **Il ne retouche pas le JSON** : le fichier garde les angles demandés, le moteur
  comble l'écart à la génération. Un test vérifie que le JSON brut **reste**
  déséquilibré — si quelqu'un « corrige » le fichier à la main pour faire joli,
  le test échoue.

### Ce qui reste ouvert

- Le solveur ne déplace que le **bassin en x**. Il ne touche ni au tronc ni aux
  bras : c'est volontaire pour l'instant (le buste suit la cuisse), mais un
  humain ajuste aussi son buste. À étudier si un exercice le réclame.
- Les **appuis multiples** (pompes : deux mains et deux pieds) ne sont pas gérés :
  il faudra une IK à quatre contacts, et c'est le banc d'essai de l'étape 3.
- La **perte d'équilibre volontaire** (fente avant, montée sur chaise) se règle
  par `corriger=False` au niveau du mouvement : on mesure sans corriger, et on
  l'assume.

## Le centre de masse — Laurent avait raison (06/12/2026)


### Le constat

Laurent, devant la page de démonstration : « le seul petit bémol, c'est le centre
de gravité. Sur la mi-course, le corps tomberait en arrière. »

**Et j'avais tort de classer ce point en « bonus de diagnostic »** (§ 3.2). Je
l'avais fait par crainte du puits sans fond ; c'était une erreur de jugement, et
c'est l'œil de l'utilisateur qui l'a rattrapée, pas mes tests.

### La mesure

Barycentre des segments, avec des fractions de masse anthropométriques (tronc
50 %, cuisses 20 %, tibias 9 %, tête 8 %, bras 9 %, pieds 4 % — la somme fait 1) :

| Posture | Centre de masse | Marge avant le talon | Verdict |
|---|---|---|---|
| Debout | **161,4** | **+11,4 px** | équilibré |
| Mi-descente | **151,9** | **+1,9 px** | à 2 px du talon |
| Squat bas | **154,3** | **+4,3 px** | à 4 px du talon |

Le talon est à 150, la pointe à 191, la cheville à 161. **Sur les deux positions
de squat, le centre de masse est DERRIÈRE la cheville.** Techniquement dans la
base de sustentation, donc « équilibré » au sens strict — et pourtant en train de
tomber, exactement comme Laurent l'a vu.

### La correction par les angles est impossible — et c'est démontré

J'ai balayé l'angle du tronc de 20° à 140° :

- pour amener le centre de masse à 165 px à **mi-descente**, il faudrait un tronc
  de **100 à 120°** — le buste couché à l'horizontale ;
- à la **position basse**, **même 140° ne suffit pas** : le centre de masse
  plafonne à 160,9 px, encore derrière la cheville.

**La cause est structurelle** : la cinématique reçue de la maquette place la
hanche à **x = 134** à la position basse, soit **27 px derrière la cheville**.
C'est un squat « assis en arrière ». Aucun réglage du buste ne le redresse, parce
que le problème est dans la jambe et le bassin, pas dans le tronc.

### La vraie solution, et elle est déjà écrite au § 6

**Paramétrer le bassin et laisser l'IK calculer la jambe.** On ne donne plus
`cuisse` et `tibia` : on donne la **position de la hanche**, on fixe la cheville,
et le moteur en déduit les angles. Alors on **place** le corps de façon
équilibrée au lieu de l'espérer — et si la position demandée est intenable, le
générateur le dit au lieu de dessiner une chute.

C'est exactement le modèle que j'avais décrit, puis abandonné en suivant la
maquette de ChatGPT (qui donne des angles). **L'étape 2 doit donc commencer par
là**, pas par « animer le squat » : animer un mouvement déséquilibré ne fait que
rendre le défaut plus visible.

### Ce qui est en place dès maintenant

- `centre_de_masse()` et `equilibre()` dans `cinematique.py`, avec les masses dans
  le gabarit ;
- sur la démo : une **croix**, un **fil à plomb** jusqu'au sol et la **base de
  sustentation** en pointillés, en vert ou en rouge ;
- dans `generer.py` : un **seuil de 15 % de la longueur du pied** (6,1 px). En
  dessous, la posture est une **violation**, avec sa distance ;
- le rapport du squat signale aujourd'hui **deux violations** (t = 0,5 et t = 1) ;
- **4 scénarios de test** : somme des masses, équilibre debout, défaut de
  mi-descente figé, déséquilibre détecté. Le test du défaut est écrit pour
  devenir faux le jour où le mouvement sera corrigé — c'est voulu : il faudra le
  mettre à jour, et ce sera une bonne nouvelle.

---

## Étape 3 — le banc d'essai : les pompes 🏋️

**Choix de Laurent, 06/12/2026** : commencer par les pompes, l'ordre écrit dans
la feuille de route — « le test le plus dur : si ça passe, le reste ira, et on
saura tout de suite où le 2D s'arrête ».

### Ce que l'exercice a réellement demandé au moteur

Quatre choses manquaient. Aucune n'était cosmétique, et aucune ne pouvait se
contourner en dessinant mieux.

| Manque | Ce qui a été ajouté |
|---|---|
| Le pied était cloué à plat | `points_contact` (talon, pointe) et une **orientation de la racine**, propagée dans toute la chaîne |
| Les bornes articulaires venaient du squat | cheville élargie à −20 / 65° (extension plantaire), genou à +5°, tronc à −25°, avec la justification écrite dans le gabarit |
| L'IK ignorait le sens de repos de chaque segment | `ik_vers()` : le bras pend, le tibia monte — **180° d'écart entre les deux conventions**, converti à un seul endroit |
| Une seule racine fixe, le pied | `poses.py` : appuis multiples, **le bassin devient le paramètre du mouvement**, jambe et bras résolus par IK |

### Le format du fichier de mouvement

Deux modes, dits explicitement par un champ `mode` :

- **`angles`** (squat) : le fichier donne les angles, comme avant. Rien ne change.
- **`appuis`** (pompes) : le fichier ne donne **aucun angle**. Il déclare les
  appuis fixes et la position du bassin ; le moteur en déduit tout.

Un test vérifie que le fichier des pompes ne contient aucun angle. C'est la règle
du § 2 (« le JSON ne contient aucune instruction de dessin »), appliquée pour la
première fois.

### Le résultat mesuré

- **main atteinte à 0,00 px**, orteils immobiles — les deux appuis déclarés ;
- **7 images** (15 en test) : la main ne bouge pas d'un millième de pixel, y
  compris *entre* deux positions-clé, parce qu'on interpole les **positions** et
  non les angles ;
- coude qui se plie de **42°** (avant-bras −54,6 → −96,5), jambe quasi tendue
  (cuisse −6 → −13°), tibia 46 → 59° (sous la borne de 65) ;
- épaule qui descend de **21 px**, bassin de 15 px ;
- centre de masse à **55-56 %** du segment entre orteils et main ;
- SVG de **3 278 octets**, XML valide, sans script, racine tournée de 42°.

### Deux bugs trouvés en construisant

1. **Le rapport du squat mentait** : il affichait une main 26 px trop bas et des
   orteils 11 px trop loin. `points[nom]` est déjà l'articulation **distale** du
   segment, et `point_du_bout` ajoutait donc une longueur entière. Le dessin était
   juste, seul le diagnostic était faux — corrigé, et le rapport affiche
   maintenant main=(161, 121) au lieu de (161, 147).
2. **Deux captures identiques** : avec une animation `infinite`, régler
   `currentTime` pile sur la durée reboucle au début de l'itération suivante. Ce
   n'était pas un défaut du SVG, mais ça y ressemblait, et c'est écrit ici pour ne
   pas le rechercher deux fois.

### Ce qui reste imparfait — et que l'œil de Laurent doit trancher

- **Les segments se confondent.** En planche, jambe, bassin et tronc s'alignent ;
  comme ils ont la même couleur et aucun contour, le corps ressemble à une seule
  masse. Debout, les articulations pliées les séparaient d'elles-mêmes. C'est un
  travail de **style** (un liseré de séparation), pas de cinématique — et il
  toucherait aussi le squat.
- **Le pied paraît gros** par rapport au tibia, une fois tourné.
- **Le bout du bras** est un trait arrondi de 7,5 px de rayon : la main est donc
  déclarée 8 px au-dessus des orteils, sinon le bras traverse le sol.
- **Le coude passe sous le sol** en position basse : y = **215,1** pour une ligne
  de sol à **210,0**, soit **5,1 px**, alors que le trait fait 15 px de large. Ce
  n'est pas réglable par la pose : remonter le bassin annulerait l'amplitude du
  mouvement. C'est la **longueur du bras** qui bloque (voir ci-dessous).

### Les proportions, mesurées

Contrôle chiffré ajouté le 06/12/2026 (`outils/coach/brief.py`) : la stature
réelle du dessin est de **184 px**, comparée aux ratios anthropométriques usuels
(Drillis & Contini, moyennes adultes — des ordres de grandeur).

| Segment | Dessin | Attendu | Écart |
|---|---|---|---|
| tronc (hanche → épaule) | 41 px | 53 px | **−12 px** |
| bras (épaule → coude) | 28 px | 34 px | **−6 px** |
| cuisse | 50 px | 45 px | +5 px |
| tibia | 49 px | 45 px | +4 px |
| avant-bras | 26 px | 27 px | −1 px (juste) |

Le pied fait **22 %** de la stature (référence ~15 %) et la tête **15 %**
(référence ~13 %).

**Le tronc et le bras trop courts** sont les deux candidats les plus solides pour
expliquer un rendu « massif ». Les toucher change le gabarit, donc **tous** les
mouvements, squat compris : c'est une décision de Laurent, pas un réglage.

### Le brief transmis à un autre modèle

`docs/brief_analyse_pompes.md` est **fabriqué** par
`python outils/coach/brief.py` : les six fichiers demandés (squelette, IK,
biomécanique, JSON des pompes, JSON du squat corrigé, générateur SVG), les
mesures image par image avec les noms anatomiques, les proportions ci-dessus et
les questions à trancher. Il est régénéré à partir du code réel, donc il ne peut
pas être périmé. Les captures de référence sont dans `docs/captures/`, produites
par `python outils/coach/captures.py <mouvement>`.

### Ce qui reste du banc d'essai


Jumping jack (vue de face), fentes (asymétrie), dips (objet), étirement (position
tenue).





---

## Chantier 0 — les contraintes physiques 🚧

**Livré le 06/12/2026.** Le moteur sait maintenant dire **non**, et il le dit avec
des chiffres.

### Ce qui existe

| Fichier | Rôle |
|---|---|
| `gabarit.json` → `enveloppe` | le **volume** du corps : un rayon par segment, et **trois capsules** pour le tronc (bassin, taille, poitrine) dont le chevauchement est normal |
| `outils/coach/contraintes.py` | les capsules, le sol, les bornes, les appuis, le rapport, l'empreinte |
| `generer.py` → porte unique | **aucune écriture** avant vérification ; un refus ne touche pas au fichier existant |
| `rendu_svg.py` | écriture **atomique** (temporaire + `os.replace`) et **empreinte du modèle physique** inscrite dans le SVG |

### Les quatre démonstrations demandées, et où elles sont vérifiées

| Ce que Laurent voulait voir | Résultat mesuré | Test |
|---|---|---|
| le moteur refuse les pompes (pénétration du sol) | **REFUS**, deux violations : `bras` et `avant_bras`, **12,57 px** sous le sol à `t=1.00` | `contraintes : les pompes REFUSEES` et `porte unique` |
| le squat continue de fonctionner | **0 violation**, `squat.svg` régénéré, 2 422 octets | `contraintes : le squat ne viole AUCUNE` et `porte unique : squat accepte` |
| un SVG invalide n'écrase jamais un valide | l'ancien `pompes.svg` est **intact** après le refus (comparé octet à octet) | `porte unique : ... le SVG existant survit` |
| le rapport dit quoi, où, quand, combien | `[sol] t=1.00 bras 12.57 px le volume traverse le sol : bas a 222.6, sol a 210.0` | `contraintes : le rapport donne ...` |

### La première chose que le vérificateur a trouvée était... de moi

Au tout premier essai, le pied était modélisé comme une capsule de rayon 7,5 —
raisonnable pour un tibia, **faux pour un pied**. Résultat : pied incliné à 42°, il
s'enfonçait de **5,57 px** dans le sol, alors que le contact déclaré, lui, était
juste.

Autrement dit : **le volume et le point de contact se contredisaient**. Un pied
n'est pas un tube, c'est une **plaque** dont la face inférieure touche le sol. Son
enveloppe est donc sa **semelle**, entre les deux points de contact, sans rayon.
Corrigé dans le gabarit, avec l'explication écrite sur place.

C'est exactement le genre de faute que deux sessions de relecture n'avaient pas
attrapée, et qu'un vérificateur trouve en trois secondes.

### Un trou dans la porte unique, fermé au passage

`demo.py` réécrivait `squat.svg` et `pompes.svg` **sans passer par les
contraintes** : deux chemins de sortie, donc plus de porte unique. Il ne produit
désormais que la page et les vignettes statiques ; les SVG animés viennent du
générateur, et de lui seul.

### Ce qui n'est pas encore fait

- **les pompes ne sont pas corrigées** : c'était la consigne, on voulait d'abord le
  refus. Le fichier livré est l'ancien, et il est **périmé** ;
- l'**auto-collision** reste différée (coût moyen à élevé, bénéfice moyen) ;
- les **appuis** ne sont vérifiés que s'ils sont déclarés — mais un appui inconnu
  **lève** au lieu d'être ignoré en silence ;
- les **trois capsules du tronc** ne sont calibrées sur aucun dessin : les rayons
  12 / 9 / 15 sont des ordres de grandeur, à revoir avec l'habillage.

### Trois précisions de Laurent (06/12/2026), à ne pas perdre

- **La semelle sans rayon est une correction acceptable pour le modèle actuel**,
  mais lors de la construction du nouveau pied il faudra **distinguer la surface
  de contact et le volume physique du pied**. Ce sont deux choses, et les
  confondre est exactement ce qui a produit la faute du 5,57 px.
- **Les 21 instants par intervalle sont une approximation raisonnable**, pas une
  garantie mathématique. Un chevauchement très bref peut passer entre deux
  instants : on le sait, et on ne prétendra pas le contraire.
- **L'ancien SVG des pompes se conserve pour le développement, mais ne doit pas
  être présenté comme une animation valide à l'utilisateur final** : les photos
  restent la solution de repli. La page de démonstration l'affiche aujourd'hui
  avec un avertissement explicite, et le lecteur de séance ne le propose pas.


---

## Chantier 1 — les conventions articulaires 📐

**Livré le 06/12/2026.** Les bornes ne sont plus des « réglages maison » : ce sont
des **amplitudes anatomiques**, avec une position neutre, un axe, un sens et une
**source**.

### Ce que chaque articulation déclare maintenant

| Champ | Ce qu'il dit |
|---|---|
| `neutre` | la **direction du segment** quand l'articulation est en position neutre, dans le repère du parent |
| `axe` | l'axe de rotation (`z` en 2D, perpendiculaire au plan ; `x`/`y` viendront avec la 3D) |
| `sens` | `+1` ou `-1` : **la seule conversion** entre l'angle anatomique et l'angle moteur |
| `amplitude` | `{min, max, source}` en degrés **anatomiques**, signés autour du neutre : flexion positive, extension négative |

Deux fonctions font tout le travail, et elles tiennent en une ligne chacune :

- `anatomique(seg, angle)` → `sens × angle` ;
- `moteur(seg, angle)` → `sens × angle`.

Et `bornes(seg)` en déduit les limites du moteur. **L'angle 0 d'un fichier de
mouvement reste la position neutre** : les fichiers restent lisibles.

### Les cinq articulations

| Articulation | Segment | Position neutre | Sens | Amplitude (anatomie) | Bornes moteur | Source |
|---|---|---|---|---|---|---|
| **cheville** | `tibia` | tibia vertical, pied horizontal | +1 | **−20 / +65** | −20 / +65 | ⚠️ **provisoire, non sourcée** |
| **genou** | `cuisse` | jambe tendue | −1 | −5 / +135 | −135 / +5 | AAOS |
| **hanche** | `tronc` | debout, buste et cuisse alignés | +1 | −30 / +120 | −30 / +120 | AAOS |
| **épaule** | `bras` | bras pendant | −1 | −60 / +180 | −180 / +60 | AAOS |
| **coude** | `avant_bras` | bras tendu | −1 | 0 / +150 | −150 / 0 | AAOS |

Le genou et le coude fléchissent en **sens opposés** dans notre repère : c'est
pourquoi un signe universel aurait obligé à en cacher un.

### ⚠️ La cheville reste provisoire, et il faut le dire

**Je n'ai pas pu sourcer la cheville, et ce n'est pas un oubli.**

Aujourd'hui, **la racine du squelette est le pied**. L'angle du `tibia` se mesure
donc dans le repère du pied : il dépend de l'orientation de ce pied. Au squat
(pied à plat) et en pompe (pied posé sur la pointe, tourné de 42°), **une même
valeur ne veut pas dire la même chose**.

Conséquence mesurée : le squat demande `tibia = 24`, les pompes `tibia = 51` à
`59`. Avec une amplitude clinique de 20° de dorsiflexion, **les deux** seraient
refusés — le squat aussi, alors qu'il est validé à l'usage. Ce n'est pas un
problème d'amplitude, c'est un problème de **modèle** : la cheville ne pourra être
bornée proprement qu'après le chantier du **pied à deux segments** (le pied
deviendra un segment, la cheville une vraie articulation, et la racine un point de
contact).

En attendant, les bornes historiques (−20 / +65) sont conservées, **marquées
« PROVISOIRE, NON SOURCÉE » dans le gabarit**, avec l'explication. On ne les
élargit pas : on dit qu'elles ne sont pas encore des limites.

### Ce qui n'a pas bougé

**Aucune position.** C'était le test décisif : changer les conventions ne doit
déplacer aucune articulation. Les valeurs ont été relevées **avant** la migration
et sont vérifiées après, au millième de pixel :

| | `tibia` | `cuisse` | `tronc` | `avant_bras` |
|---|---|---|---|---|
| squat, debout | (161, 158) | (161, 108) | (161, 67) | (161, 121) |
| squat, mi-descente | (180,7292, 162,1474) | (158,9557, 117,1372) | (165,5001, 76,6629) | (197,0994, 120,4520) |
| squat, position basse | (190,4821, 167,8617) | (145,9455, 145,1353) | (170,6397, 112,4061) | (213,7463, 144,9302) |

Les pompes non plus ne bougent pas d'un millième.

### La distinction demandée : convention ou physique ?

Les tests ont été séparés en conséquence.

| Test | Nature | Sort |
|---|---|---|
| « le bras pend, la jambe monte » | **convention** | adapté (`repos` → `neutre`), même intention |
| « axe, sens et amplitude sourcée pour les 5 articulations » | **convention** | **nouveau** |
| « flexion de genou 90° = −90 dans le moteur » | **convention** | **nouveau** |
| « les positions du squat sont identiques » | **physique** | **nouveau, et il ne doit jamais changer** |
| « le squat ne viole aucune contrainte » | **physique** | inchangé, toujours vert |
| « les pompes sont refusées » | **physique** | inchangé, toujours vert |
| « le pied repose exactement sur le sol » | **physique** | inchangé, toujours vert |

**Les trois tests de référence du squat annoncés ne sont pas tombés** : la
migration n'a pas touché la géométrie, donc les valeurs de la maquette de ChatGPT
sont toujours retrouvées. C'était l'objectif.

### Ce que ça engage

- une amplitude **sans `source`** fait échouer les tests : une limite sans source
  n'est pas une limite, c'est un réglage ;
- changer la **source** d'une amplitude ne change **pas** l'empreinte du modèle
  (les mots ne sont pas de la physique) ; changer la **valeur**, si ;
- l'empreinte est passée de `de12eb0cf469` à `fe49a06df072`, ce qui est exact :
  le modèle physique a changé, même si les dessins sont identiques.

