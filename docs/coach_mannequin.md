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

