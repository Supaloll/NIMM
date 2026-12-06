# Fondations du moteur d'animation — décisions à valider

> Note du **06/12/2026**. Objet : figer les fondations **avant** de reprendre le
> code du mannequin. Ce document ne contient pas une ligne de code : ce sont des
> **définitions**, des **décisions** et un **ordre de travail**. Il est rédigé
> après trois échanges entre Laurent, ChatGPT et Cline, et il reprend les points
> d'accord comme les désaccords.
>
> **Règle de lecture** : « palabrer » d'abord — rien n'est adopté tant que tout
> le monde n'est pas d'accord. Chaque section se termine par ce qu'elle engage.

---

## 1. Le périmètre d'abord 🎯

Ce module est un **coach sportif dans NIMM**, pas un simulateur biomécanique.
C'est une contrainte de conception, pas un aveu de faiblesse : elle nous dit où
s'arrêter.

| On veut | On ne veut pas |
|---|---|
| des pictogrammes **crédibles** de 80 exercices | une simulation médicale (muscles, tendons, forces) |
| un moteur qui **refuse** une aberration anatomique | un moteur qui la dessine en silence |
| un style **beau et lisible à deux mètres** | un rendu photoréaliste |
| un coût de fabrication **borné** (un SVG, du texte) | un moteur graphique, une dépendance 3D |
| un modèle **minimal** qui couvre nos exercices | reproduire intégralement le corps humain |

**Le garde-fou de proportion**, proposé et à valider : *une contrainte ou une
articulation n'entre dans le modèle que si un exercice du catalogue l'exige.*
Pas de règle « au cas où ». C'est ce qui nous empêchera de glisser vers le
simulateur.

**Ce que ça engage** : l'auto-collision complète, les doigts, la colonne
segmentée et les muscles individuels sont **hors périmètre** au départ. On les
rouvrira seulement si un exercice précis les réclame.

---

## 2. Les cinq couches, et qui a le droit de parler à qui 🧱

C'est la décision structurante du document : **cinq responsabilités séparées, et
une dépendance strictement descendante**. Un étage ne connaît jamais celui du
dessus.

| # | Couche | Ce qu'elle contient | Ce qu'elle ne contient JAMAIS | Où |
|---|---|---|---|---|
| 1 | **Anatomie** | longueurs, masses, bornes, points de contact, largeurs | aucune règle, aucun dessin | `gabarit.json` |
| 2 | **Contraintes** | ce qui est interdit : sol, bornes, appuis, collisions | aucune intention de mouvement | `contraintes.py` (à créer) |
| 3 | **Cinématique** | chaîne, FK, IK, choix de solution | aucune notion de style | `cinematique.py` |
| 4 | **Intention** | ce que l'exercice demande (positions, orientations, appuis) | aucun angle de dessin | `mouvements/*.json` |
| 5 | **Rendu** | formes, couleurs, SVG, animations | aucune décision de géométrie | `rendu_svg.py` |

**La règle de dépendance** : 5 → 4 → 3 → 2 → 1, jamais l'inverse. Le rendu ne
calcule rien ; les contraintes ne dessinent rien ; les données ne décident rien.

**Ce que ça change tout de suite** : aujourd'hui, `rendu_svg.py` porte une
décision de géométrie (le sol est dessiné « 8 px sous la cheville ») et
`pompes.json` porte une valeur de dessin (la main remontée de 8 px pour ne pas
traverser le sol). **Les deux sont des violations de cette table**, et c'est
précisément ce que ChatGPT a repéré.

**Ce que ça engage** : tout ce qui relève du dessin (épaisseur du trait, rayon
d'un bout arrondi) sort de la géométrie et devient la responsabilité du rendu.

## 3. Ce que mesure un angle — le préalable oublié 📐

**Constat.** Aujourd'hui, chaque segment a son propre « vecteur de repos » : le
pied pointe vers l'avant `(1,0)`, le tibia monte `(0,-1)`, le bras **pend**
`(0,1)`. Donc un angle de `0°` ne veut pas dire la même chose selon le segment.
C'est de là que venait le bug des 180° de la conversion IK : deux conventions
cohabitent, et personne ne peut les comparer.

**Conséquence directe** : nos bornes actuelles ne sont **pas** des amplitudes
articulaires. Ce sont des butées dans une convention maison. On ne peut donc pas
les sourcer dans un tableau clinique — il faut d'abord définir ce qu'elles
mesurent, ce que ChatGPT a demandé, et c'est l'objet de cette section.

**Décision proposée : un seul vecteur de repos, hérité du parent.**

> L'angle d'une articulation est la rotation du segment **distal** par rapport au
> **prolongement** du segment proximal. `0°` = les deux segments sont alignés
> dans le même axe. Le signe indique le sens de la flexion, défini une fois par
> articulation.

Ce que ça donne concrètement :

| Articulation | `0°` signifie | Sens positif | Amplitude à sourcer |
|---|---|---|---|
| genou | jambe tendue, alignée | flexion (talon vers la fesse) | 0 → ~135° |
| cheville | pied dans l'axe du tibia | dorsiflexion (orteils vers le tibia) | ~20° / ~50° |
| hanche | cuisse dans l'axe du bassin | flexion (genou vers la poitrine) | ~120° |
| coude | bras tendu | flexion (main vers l'épaule) | ~145° |
| épaule | bras le long du tronc | flexion (bras vers l'avant) | ~180° |

**Pourquoi c'est la bonne décision, et pas seulement une simplification** :

- les bornes deviennent **des amplitudes réelles**, donc sourçables ;
- la convention devient **unique**, donc la classe de bug des 180° disparaît ;
- un mouvement se décrit par des angles qu'un humain peut relire
  (« genou 90° » veut dire 90°, pas « −94 dans le repère d'un parent ») ;
- le rendu n'a plus à connaître de `repos` : il applique des rotations.

**Coût, à assumer** : migration du gabarit et des deux mouvements existants, et
**tous les tests de référence changent de valeurs**. C'est le bon moment : il n'y
a que deux mouvements. Dans six mois, il y en aurait vingt.

**Ce que ça engage** : on ne source aucune amplitude avant cette migration. On
garde les valeurs actuelles comme ordres de grandeur provisoires, clairement
marquées « non sourcées ».

## 4. Le modèle anatomique minimal 🦴

**Ce qui manque aujourd'hui, et ce que ça coûte** :

| Manque | Conséquence mesurée |
|---|---|
| **Un bassin** | les deux jambes partent du **même point** : impossible de représenter sa largeur, donc pas de vue de face correcte, pas de jumping jack, pas de fente crédible |
| **Deux hanches distinctes** | même cause. C'est le bassin qui bloque une famille entière d'exercices |
| **Un pied à deux segments** | le pied est la racine et ne peut pas tourner : l'appui sur la pointe est une **rotation de racine bricolée**, et l'articulation de la cheville est confondue avec le contact |
| **Des orteils distincts de la cheville** | demandé par ChatGPT, et c'est juste : ce sont deux articulations (cheville = pilon, orteils = métatarso-phalangienne) |
| **Une main** | le bras se termine par un trait arrondi, d'où la rustine des **8 px** de la main |
| **Une largeur d'épaules juste** | **trouvaille du 06/12/2026** : `largeur_epaules` vaut 30 px pour une stature de 184, soit **16 %** (référence ~23-25 %, donc **~44 px**). Des épaules trop étroites, c'est un tiers du côté « filiforme puis massif » |

### La décision structurante : la racine devient un CONTACT, pas un segment

Aujourd'hui, la racine est le segment « pied », et sa position est la cheville. Ça
marche pour un squat et ça casse pour tout le reste : on a inventé un **second
mode** (« appuis ») pour les pompes, avec sa propre mécanique. **Deux modes, c'est
déjà un signe que le modèle est faux.**

Proposition : **un seul modèle**, où la racine est un **point de contact** (le
talon, les orteils, la paume, ou un objet comme une chaise). Le premier segment
part de ce contact. Conséquences :

- le squat, les pompes, les dips et les fentes deviennent **le même cas** ;
- le contact peut être **n'importe quel point du corps**, pas seulement le pied ;
- le mode « angles » et le mode « appuis » **fusionnent** : un mouvement déclare
  des contacts fixes et une pose, c'est tout.

### Le squelette cible

Stature visée **183 px** (voir le tableau ci-dessous et le § 10, question 2).
Longueurs en pixels du cadre 320×240.

| Segment | Parent | Longueur | Évolution |
|---|---|---|---|
| bassin | — (racine de pose) | largeur 20, hauteur 14 | **nouveau** |
| tronc | bassin | 53 | **+12** (était 41) |
| cou | tronc | 8 | — |
| tête | cou | 24 de haut, 22 de large | **−4** (était 28) |
| cuisse G/D | hanche G/D | 45 | **−5** (était 50) |
| tibia G/D | cuisse | 45 | **−4** (était 49) |
| pied G/D | tibia | 28 | **−13** (était 41) |
| orteils G/D | pied | 10 | **nouveau**, articulation distincte |
| bras G/D | épaule G/D | 34 | **+6** (était 28) |
| avant-bras G/D | bras | 27 | +1 (était 26) |
| main G/D | avant-bras | 9 | **nouveau** |

**Ce qui n'entre pas** : doigts, colonne vertébrale segmentée, muscles
individuels, visage, cheveux, vêtements. Aucun exercice du catalogue ne les
exige (règle du § 1).

**Ce que ça engage** : le nombre de segments passe de 8 à ~20, et le calcul est
fait deux fois (gauche/droite) — négligeable en temps machine, mais le **rendu**
double son arborescence, donc les **formes doivent être mutualisées** (une
fonction de dessin, deux instances).

## 5. Les contraintes — bloquantes, et par une seule porte 🚧

Aujourd'hui elles sont **informatives** : `poses.resoudre()` renseigne
`hors_bornes` et rend quand même la pose, et surtout **`generer.py` écrit le SVG
avant de compter les violations**. Un fichier fautif peut donc être livré.

### Le tableau des contraintes, classées par rapport coût / bénéfice

| Contrainte | Définition mesurable | Coût | Bénéfice | Décision |
|---|---|---|---|---|
| **Sol** | aucun point de la géométrie sous la ligne de sol | faible | **élevé** — aurait attrapé le coude à 5,1 px | **bloquant, 1er chantier** |
| **Bornes articulaires** | chaque angle dans son amplitude | nul (déjà écrit) | élevé | **bloquant** |
| **Appuis fixes** | un contact déclaré fixe ne bouge pas, **sur toute l'animation interpolée** | faible | élevé — 0,09 px aujourd'hui, 2,42 px avec 2 images | **bloquant**, seuil 0,5 px |
| **Longueurs constantes** | chaque segment garde sa longueur | nul (vrai par construction) | élevé | test de non-régression |
| **Auto-collision** | deux parties du corps ne s'interpénètrent pas | **moyen à élevé** (volumes, paires voisines à exclure) | moyen pour un pictogramme | **différé** — cas grossiers seulement, à rouvrir si un exercice l'exige |

Deux précisions qui comptent :

**Ce que teste la contrainte « sol ».** Elle doit porter sur la **géométrie**
(points d'articulation + extrémités + un rayon d'encombrement déclaré dans le
gabarit), **jamais sur le SVG**. Sinon on fait dépendre la physique du dessin — la
faute qu'on veut corriger. Le rayon de trait sera pris en compte comme une donnée
d'anatomie (« le bras fait 15 px d'épaisseur »), pas comme une valeur de style.

**Violations et avertissements sont deux choses.** Une violation est
*physiquement impossible* : elle bloque. Un avertissement est une question de
*crédibilité* (un centre de masse trop près du talon) : il signale. Sans cette
distinction, on finit par bloquer sur du subjectif, et on désactive des règles.

### La porte unique de sortie, et la règle de non-écrasement

Trois règles, proposées telles quelles :

1. **Aucune écriture sans vérification.** Le SVG est produit **en mémoire**, ou
   dans un fichier temporaire, puis vérifié. Une violation → **pas de fichier**.
2. **On n'écrase jamais un fichier valide par un fichier invalide.** Si
   `pompes.svg` existe et est valide, une génération fautive **laisse l'ancien en
   place** et le dit. Ça protège les SVG livrés : le lecteur ne peut pas se
   retrouver avec un dessin cassé parce qu'on a relancé l'outil.
3. **Le code de sortie dit la vérité** : 0 = fichier écrit et valide, 1 =
   refusé, avec la liste des violations.

**Ce que ça engage** : ces trois règles sont peu coûteuses, et elles corrigent le
défaut le plus grave du moteur actuel — le silence.

## 6. La cinématique : choisir la bonne solution, et assez d'images 🎯

### Le choix de la solution

Principe proposé, dans cet ordre — et **jamais** dans un autre :

1. **Énumérer** les solutions géométriques de l'IK.
2. **Éliminer** toutes celles qui violent **une contrainte** — pas seulement les
   bornes articulaires, mais aussi le sol, les appuis et les longueurs.
3. Parmi les survivantes, prendre celle qui **exprime le mieux l'intention** du
   mouvement (le genou vers l'avant, le coude vers l'arrière).
4. À intention égale, prendre la plus **proche de l'image précédente**.

Et deux règles de sûreté, qui répondent à la remarque de ChatGPT :

- **La continuité ne valide jamais une position invalide.** Elle choisit *entre*
  des solutions déjà valides ; elle ne promeut rien.
- **S'il ne reste aucune solution valide, on lève.** On ne prend pas « la moins
  mauvaise » : c'est l'intention du mouvement qui est à revoir, et le
  générateur doit le dire à l'auteur.

Ce que ça supprime : les `plier_genou` / `plier_coude` écrits à la main dans les
fichiers de mouvement. Ils deviennent une **préférence**, jamais une obligation.

### Le nombre d'images : mesuré, pas fixé

Le `"images": 7` en dur est une marge, pas une garantie. Mesure du 06/12/2026 sur
les pompes : la main glisse de **2,42 px** entre deux images s'il n'y en a que
deux, **0,68** à trois, **0,19** à cinq, **0,09** à sept.

Règle proposée, appliquée automatiquement :

1. partir de **3 images** ;
2. ajouter des images tant que **les deux critères** ne sont pas tenus :
   glissement d'un appui **< 0,1 px**, et déplacement d'une articulation entre
   deux images **< 2 px** ;
3. **plafond à 24 images** — au-delà, le mouvement est déclaré « trop exigeant »
   et refusé, avec sa mesure (on n'empile pas les images pour compenser un
   mouvement mal posé) ;
4. **budget de poids** : viser **< 15 Ko**, refuser au-delà de **40 Ko**.

**Ce que ça engage** : le nombre d'images devient une **sortie** du moteur, plus
une entrée du fichier. Le champ `images` des JSON disparaît (ou devient une
simple borne).

## 7. La 3D : ne pas s'enfermer, ne pas se précipiter 🧊

### Ce qui nous enfermerait dans la 2D (et qu'il faut corriger tout de suite)

Aujourd'hui, le rendu consomme **des angles relatifs** et la hiérarchie du
squelette. Si on projetait demain un squelette 3D, il faudrait **réécrire le
rendu** — et c'est là que se joue l'enfermement, pas dans le calcul.

**Décision proposée** : le noyau ne produit plus des angles relatifs, mais **des
transformations absolues** — pour chaque segment, la position de son origine et
son orientation dans le plan.

- **Aujourd'hui** : le rendu 2D convertit ces transformations en la hiérarchie CSS
  actuelle. Visuellement, rien ne change, et le poids reste le même.
- **Demain, en 3D** : la projection produit **exactement les mêmes
  transformations**. Le rendu ne bouge pas d'une ligne.

Et pour la vue : `"view": "profil"` devient une **caméra** (`azimut`, `élévation`)
dont le profil et la face sont deux cas particuliers. En 2D, l'azimut est figé ;
en 3D, il devient un paramètre. On ne code pas la 3D, on laisse la porte ouverte.

### Le banc d'essai qui décidera (pas les pompes)

ChatGPT a raison : les pompes ne sont pas un bon critère. Une pompe peut rester
laide pour une raison de contrainte ou d'intention, sans que la 2D soit en cause —
et une pompe réussie ne prouverait rien pour les 80 exercices.

**Le banc d'essai 2D proposé, trois mouvements qui ne pardonnent pas** :

1. le **jumping jack** — vue de face, symétrie, deux membres qui s'écartent ;
2. la **rotation du buste** — une rotation axiale, impossible à rendre en 2D ;
3. la **fente latérale** — asymétrie et écartement des appuis.

**Le critère, chiffré** : on parcourt le catalogue des 80 et on compte ceux qui ne
sont **pas représentables** en 2D par vue (pas « mal », *pas représentables*).

| Part du catalogue non représentable | Décision |
|---|---|
| **< 10 %** | on reste en 2D par vue, et on exclut ces exercices du pictogramme |
| **10 à 25 %** | prototype 3D sur une pose, puis décision |
| **> 25 %** | la 3D devient la cible, le 2D n'est qu'un mode de rendu |

Ce critère a l'avantage de ne dépendre d'aucun avis : il se compte.

### Le prototype 3D, si le banc d'essai le réclame

Une seule pose, une seule vue, produite par la même chaîne. Ce qu'on mesure :
le poids du SVG, la lisibilité à deux mètres, et le **nombre de lignes de rendu
à réécrire**. Critère d'arrêt : si le prototype n'est pas plus juste que la 2D
pour un coût de rendu supérieur, on reste en 2D.

**Ce que ça engage** : le chantier « transformations absolues » (§ 7) fait partie
du socle, même si on ne fait jamais de 3D. Il rend le rendu plus simple à
vérifier, et il coûte une fonction de conversion.

## 8. L'habillage graphique — en parallèle, mais maintenant 🎨

Le style visé, tel que Laurent l'a exprimé : **un mannequin athlétique, épuré,
avec de vrais volumes, des formes anatomiques élégantes, un peu de profondeur, et
les muscles sollicités dans des tons ambrés.**

### La contrainte qui décide de tout

**Le style doit être produit par du code, jamais dessiné à la main.** Sinon les 80
exercices redeviendraient 80 dessins, et le projet s'arrête là. Concrètement :
l'habillage est un **jeu de formes paramétrées, une par segment**, dessinées dans
le repère local du segment — donc valables quelle que soit la position.

### Ce qui est faisable, et ce qui ne l'est pas

| Faisable | Comment |
|---|---|
| Des **volumes** (une cuisse effilée, un mollet, un torse) | courbes de Bézier dans le repère local du segment, déjà en place dans `FORMES` |
| **Séparer** les segments (fin de la « masse unique ») | un contour sombre de 1 à 2 px par segment |
| De la **profondeur** | membre du fond assombri et légèrement décalé. La couleur `membre_arriere` existe déjà dans le gabarit et **n'est pas utilisée** |
| Les **muscles sollicités en ambre** | un `fill` différent sur les segments concernés, piloté par le champ `muscles` du mouvement (déjà présent : `quadriceps`, `pectoraux`, `triceps`) |
| Un léger **modelé** | un dégradé SVG par segment, à mesurer en poids |

| Pas faisable (ou pas raisonnable) | Pourquoi |
|---|---|
| Des muscles qui **se déforment** avec la contraction | chaque forme vit dans le repère rigide de son segment : elle ne peut pas gonfler |
| Des plis, des textures, de la peau | poids et complexité sans gain à deux mètres |
| Des ombres portées réalistes | coût de calcul et de fichier |

### La démarche proposée, et son garde-fou

1. **Une seule pose statique** (le squat bas, ou la pompe basse), rendue dans
   **trois variantes d'habillage** au maximum : « bâton épais », « volumes simples
   avec contour », « volumes avec accents ambrés ».
2. Mesurer pour chacune : **le poids du SVG**, le nombre de formes, la lisibilité
   à deux mètres, et le rendu sur fond sombre comme sur fond clair.
3. **Laurent regarde et tranche.** Une seule variante retenue, pas d'itération
   infinie : c'est le garde-fou contre l'enlisement déjà signalé dans
   `docs/coach_mannequin.md`.
4. Seulement ensuite, l'habillage retenu devient l'unique `FORMES` du rendu.

**Pourquoi en parallèle et pas après** : parce que si le style retenu exige des
formes incompatibles avec le squelette (par exemple un torse qui déborde de son
segment), il faut le savoir **avant** de figer les longueurs. Un habillage qui
déborde change les rayons d'encombrement, donc les contraintes de collision et de
sol. **Le style n'est pas un décor : c'est une donnée d'entrée.**

**Ce que ça engage** : un petit chantier graphique séparé, qui ne touche ni le
moteur ni les mouvements, et qui se valide à l'œil avant tout branchement.

## 9. L'ordre des chantiers 🚦

Chaque chantier se termine par une vérification et, si possible, une proposition
de commit. On ne commence pas le suivant avant que le précédent soit vert.

| # | Chantier | Livrable | Vérification | Ce qui peut tomber |
|---|---|---|---|---|
| **0** | **La porte unique et les contraintes bloquantes** | `contraintes.py` ; sol, bornes, appuis ; écriture atomique ; non-écrasement | aucun SVG fautif ne sort ; `git status` propre après une génération refusée | rien : c'est purement additif |
| **1** | **La convention d'angle** | un seul vecteur de repos (hérité du parent) ; bornes = amplitudes | tests de convention, avant/après documenté | **les 3 tests de référence du squat** (maquette, bassin +15 px, 26 instants) — c'est normal et attendu |
| **2** | **Le squelette cible** | bassin, deux hanches, deux membres, pied/orteils, main, proportions 183 px | longueurs, stature, ratios à ±1 % | l'empreinte de `squat.svg` ; le test du centre de masse du squat |
| **3** | **Le contact comme racine** | fusion des modes « angles » et « appuis » en un seul | le squat et les pompes passent par **le même** chemin | le mode `"appuis"` disparaît du format |
| **4** | **L'IK qui choisit + l'échantillonnage adaptatif** | filtrage par contraintes, intention, continuité ; nombre d'images calculé | glissement d'appui < 0,1 px ; poids < 15 Ko | les `plier_*` des JSON disparaissent |
| **5** | **Le rendu : transformations absolues + caméra** | le rendu ne consomme plus d'angles relatifs | SVG identique au pixel près pour le squat | rien de visible : c'est une porte ouverte |
| **6** | **Le banc d'essai 2D** | jumping jack, rotation du buste, fente latérale | le critère chiffré du § 7 | — |
| **7** | **Les pompes refaites** | la preuve que la chaîne complète tient | 0 violation, `pompes.svg` crédible à l'œil | le test du coude devient **faux** — et c'est la bonne nouvelle attendue |
| **8** | **L'habillage** (en parallèle, dès maintenant) | 3 variantes d'une pose statique | poids, lisibilité, regard de Laurent | rien : chantier isolé |

**Deux principes de conduite pour tous ces chantiers** :

- **On ne retouche jamais un fichier de mouvement à la main pour faire passer une
  contrainte.** Si le mouvement est fautif, on corrige l'intention (ou le
  moteur), et on le dit.
- **Le squat se régénère et se compare**, il ne se réécrit pas. Si son empreinte
  change, on explique pourquoi et on l'assume dans le message de commit.

---

## 10. Ce qui reste à trancher ❓

Ces points ne bloquent pas le démarrage, mais il faut les avoir vus.

1. **La convention de signe** : `0° = aligné`, et le positif = flexion — pour
   **toutes** les articulations, ou un sens par articulation ? Je recommande
   **une règle unique** (positif = flexion dans le sens anatomique du membre),
   quitte à ce que le genou soit positif et le coude aussi. Un seul signe à
   retenir.
2. **Les largeurs** : bassin 20 px et épaules 44 px sont des propositions issues
   des ratios. À valider sur le dessin, pas dans un tableau.
3. **La main** : 9 px de segment suffisent-ils, ou faut-il un poignet articulé
   (ce qui ajoute un degré de liberté et une limite) ?
4. **Le budget** : je propose **4 sessions maximum** pour les chantiers 0 à 3,
   puis un point avec Laurent avant d'attaquer la suite. Si ça déborde, on
   réévalue au lieu de continuer.
5. **Les 80 exercices** : tous en pictogramme, ou seulement ceux qui s'y prêtent
   bien, les autres gardant les photos avec fondu ?
6. **Le niveau de détail graphique** : trois variantes suffisent-elles pour
   trancher, ou faut-il en prévoir une quatrième « avec dégradés » ?

---

## 11. Ce qui est explicitement hors périmètre 🚫

Pour éviter les débats de trottoir plus tard :

- la **voix** du lecteur (décision de Laurent, 05/12/2026) ;
- les **pictogrammes animés** en CSS pur comme substitut (décision déjà prise,
  remplacée par ce chantier) ;
- la **3D réelle**, avant le banc d'essai du § 7 ;
- l'**auto-collision complète** ;
- la **simulation de forces**, les muscles, les tendons ;
- la **modification du lecteur de séance** : il ne bouge pas, il affichera un SVG
  de plus.

---

## En une phrase

> On remplace un moteur qui dessine des **angles recopiés** par un moteur qui
> **connaît un corps** — ses longueurs, ses limites, ses appuis, ses contacts —
> et qui refuse ce qui est impossible, en laissant le dessin au dessin.

**Prochaine étape proposée** : Laurent et ChatGPT relisent ce document, on
tranche les six questions du § 10, et on attaque le chantier 0. Rien n'est codé
avant cet accord.

*Fichier fabriqué à la main, celui-là — il raconte des décisions, pas des
mesures. Il vivra dans le dépôt et sera mis à jour à chaque décision prise.*







