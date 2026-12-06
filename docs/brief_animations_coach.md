# Brief — des animations pour remplacer les photos d'exercices

> Note du 05/12/2026, pour Laurent. Destiné à être donné à une IA (ChatGPT) avec
> le dépôt NIMM ou des extraits. Décrit ce qu'on cherche, **ce qui a déjà
> échoué**, et comment on jugera le résultat. Tout ce qui est écrit ici a été
> mesuré dans le projet, pas supposé.

---

## 1. Le contexte en trois phrases

NIMM est une application personnelle (FastAPI + interface web locale) qui, entre
autres, **déroule des séances de sport à la maison** : une image de l'exercice,
un gros compte à rebours, un bip, et on enchaîne. Les exercices viennent d'un
catalogue de 80 entrées, chacune avec **deux photos** d'un jeu de données public
(`free-exercise-db`, domaine public).

Aujourd'hui, l'écran alterne ces deux photos toutes les secondes, avec un fondu.
Ça marche, mais ce n'est pas propre : fonds de salle de sport, cadrages
différents, et le personnage « saute » d'une photo à l'autre parce que les deux
prises sont différentes.

**Objectif : remplacer ces photos par de petites animations, homogènes, pour les
80 exercices.**

## 2. Ce qu'on veut obtenir

Une animation **courte, lisible à deux mètres, qui montre le geste** — pas une
vidéo de fitness léchée. Quelque chose qu'on comprend en deux secondes, du coin
de l'œil, en étant en train de faire l'exercice.

Le modèle visuel le plus proche : les pictogrammes des applications de sport
« 7 minutes », ou les panneaux de consignes de sécurité. Silhouette simple, fond
uni, aucune décoration.

## 3. Les contraintes techniques (elles ne se négocient pas)

| Contrainte | Valeur | Pourquoi |
|---|---|---|
| Format préféré | **SVG animé autonome** (CSS interne ou SMIL) | vectoriel, net à toute taille, un seul fichier, fonctionne dans un `<img src="...">` sans JavaScript |
| Formats acceptés en secours | **APNG, WebP animé, GIF** | si le SVG ne convient pas au geste ; mais c'est plus lourd |
| Poids | **moins de 40 Ko par exercice** | une photo JPEG pèse déjà ~40 Ko ; au-delà, on n'y gagne rien |
| Dimensions | **320 × 240** (4/3) | c'est la zone d'affichage actuelle |
| Fond | **uni, sombre : #201c1a** | thème sombre de l'application, et ça évite un cadre qui « flotte » |
| Trait | **clair : #e8e8e8**, épaisseur ~9 px dans un 320×240 | doit rester lisible à deux mètres et sur un téléphone |
| Durée et boucle | **2 à 3 secondes, en boucle**, aller-retour (A → B → A) | on ne regarde pas l'écran en continu : le geste doit être complet dans une boucle |
| Nombre de positions | **2 à 5 images-clés** suffisent | au-delà, le fichier grossit sans gagner en lisibilité |
| Texte dans l'image | **interdit** | la consigne est écrite à côté, et l'image est lue par des lecteurs d'écran |
| JavaScript | **interdit** | le fichier doit s'afficher tel quel |

## 4. Les contraintes de dessin (c'est là que j'ai échoué)

Deux règles ont été apprises à la dure, en regardant le résultat avec
l'utilisateur :

1. **L'anatomie d'abord.** Ma première version avait les **genoux à l'envers** —
   l'utilisateur a dit « on dirait les pattes d'un chat ». La cause : dans la
   position accroupie, le genou était placé **devant la pointe du pied**, donc le
   tibia repartait vers l'arrière. Règle à graver : **le genou ne dépasse jamais
   la pointe du pied**, et **la cuisse descend de la hanche vers le genou**.
   Même vigilance pour l'épaule (le coude ne part pas vers l'arrière quand la
   main pousse) et pour la cheville.
2. **Les proportions comptent autant que l'anatomie.** Mon deuxième essai était
   anatomiquement juste mais **illisible** : tronc trop court, tête trop grosse
   par rapport aux jambes. Il faut un **gabarit unique** — mêmes longueurs de
   tronc, de cuisse, de tibia, de bras, même taille de tête — réutilisé pour les
   80 exercices, avec seulement les angles qui changent.

Un squelette de 7 à 8 « têtes » de haut est un bon point de départ ; à toi de
proposer mieux, avec les mesures.

## 5. Ce qu'on a déjà essayé, et pourquoi ça a échoué

À ne pas reproposer tel quel :

| Piste | Résultat |
|---|---|
| **Recadrer les photos** pour aligner le personnage (corrélation de phase sur les 80 paires) | 40 paires ont un décalage réel (2 % à 28 %), mais appliquer la correction **coupe le personnage** : les deux photos viennent de **prises différentes**, pas de deux positions d'un même plan. Aucun recadrage ne recolle ça. |
| **Interpoler entre les deux photos** (RIFE, DAIN, Flowframes) | conçu pour la vidéo, où les images voisines se ressemblent. Entre deux prises différentes : **morphing** (le bras se dédouble). |
| **Vidéo générée par IA** | le générateur vidéo d'OpenAI (Sora) **a été arrêté** (avril 2026). Et même disponible, il produirait 80 vidéos avec 80 personnages et 80 styles : le contraire de l'homogénéité recherchée. |
| **Un squelette bâton en 3 positions** | c'est ma tentative : anatomie fausse puis proportions fausses. La bonne idée (dessiner plutôt que photographier) reste valable. |

## 6. Les 80 exercices à couvrir

Le catalogue est un fichier JSON : 80 entrées, chacune avec un identifiant, un
nom en français, une consigne, un type, des zones, un matériel et un niveau.
Extrait :

```json
{
  "id": "squat",
  "source": "Bodyweight_Squat",
  "muscles": ["quadriceps"],
  "articulations": ["genou", "hanche"],
  "nom": "Squat",
  "consigne": "Pieds écartés à la largeur des épaules, descends en gardant le dos droit...",
  "type": "renforcement",
  "zones": ["bas_du_corps"],
  "materiel": "aucun",
  "niveau": 1
}
```

Répartition : **47 renforcement, 13 cardio, 19 souplesse** ; 62 sans matériel,
9 avec une chaise, 4 au mur, plus une serviette, une table, une bouteille et un
manche à balai.

Deux points d'attention :

- **les étirements ne sont pas des répétitions** : ce sont des positions tenues.
  Une animation d'étirement peut se contenter d'une entrée lente dans la
  position, puis d'une tenue ;
- **certains exercices utilisent un objet** (chaise, mur, serviette) : l'objet
  doit être dessiné, reconnaissable, et **stable** (une chaise qui bascule, c'est
  une chute).

## 7. Ce qu'on attend de toi, concrètement

Dans cet ordre, et sans tout produire d'un coup :

1. **Trois propositions de style** (silhouette pleine ? trait épais ? contour
   clair + remplissage sombre ?), avec une justification en deux lignes chacune,
   et une image d'exemple pour **un seul exercice** : le squat.
2. **Un gabarit chiffré** : longueurs du tronc, du bras, de la cuisse, du tibia,
   diamètre de la tête, position du centre de gravité — en pixels d'un 320×240.
   C'est ce gabarit qui garantit que les 80 animations se ressemblent.
3. **Un fichier SVG complet et autonome pour le squat**, prêt à enregistrer et à
   ouvrir dans un navigateur, avec l'animation qui boucle.
4. **La méthode pour passer de 1 à 80** : est-ce un fichier par exercice ? un
   fichier unique avec un paramètre ? comment garantir qu'aucun ne dérive ? Si
   tu estimes qu'il faut un format plus simple (une liste de positions par
   exercice, et un moteur de rendu commun), dis-le : c'est peut-être la
   meilleure idée, et c'est à toi de la proposer.

Si tu penses qu'une autre approche (que je n'ai pas listée) serait meilleure,
propose-la **en expliquant comment elle respecte les contraintes du point 3**.
Une idée nouvelle vaut mieux qu'une conformité.

## 8. Comment on jugera

Sans indulgence, parce que c'est facile à vérifier :

- l'utilisateur regarde l'écran **à deux mètres**, sans lire la consigne : il
  doit savoir ce qu'il doit faire ;
- les positions sont **alignées** : le personnage ne « saute » pas d'une
  image-clé à l'autre (c'était le défaut des photos) ;
- **l'anatomie est juste** : pas de genou inversé, pas de coude qui se plie dans
  le mauvais sens ;
- le fichier fait **moins de 40 Ko** et s'affiche dans un `<img src="...">` sans
  JavaScript ;
- avec « animations réduites » demandé par le système, on voit **une image fixe
  lisible** — pas un écran vide.

## 9. Où sont les fichiers utiles

Dans le dépôt (ou le dossier partagé) :

| Fichier | Ce qu'il contient |
|---|---|
| `modules/coach/catalogue.json` | les 80 exercices complets |
| `docs/coach_sportif.md` | la feuille de route, dont la section « Le rendu visuel » |
| `frontend/coach_demo/squat_anime.svg` | **ma tentative ratée** (anatomie corrigée, proportions à revoir) — utile pour voir ce qu'il ne faut pas faire |
| `frontend/coach_demo/*.svg` | six premiers dessins, très grossiers |
| `frontend/app.js` | la fonction `_coachImages` montre comment les images sont affichées (deux `<img>` superposées, fondu) |

## 10. Ce qu'il ne faut pas proposer

- des photos, même retouchées — c'est justement ce qu'on remplace ;
- une vidéo (poids, format, cohérence) ;
- une image unique par exercice (il faut voir le geste, pas une position) ;
- quelque chose qui a besoin de JavaScript pour s'animer ;
- un style qui varie d'un exercice à l'autre, même légèrement : **l'homogénéité
  est le critère numéro un**.

## 11. Comment me transmettre les fichiers (note pour Laurent)

Un lien Google Drive **n'est pas toujours lisible** par une IA : ça dépend du
connecteur Google Drive activé dans la conversation et des droits de partage du
dossier. Trois solutions, de la plus fiable à la moins fiable :

1. **Le lien GitHub en brut — à condition d'avoir poussé** (`git push`). Les
   fichiers du coach sont pour l'instant commités **en local seulement** ; tant
   qu'ils ne sont pas poussés, l'adresse renvoie une erreur 404. Une fois
   poussés :
   `https://raw.githubusercontent.com/Supaloll/NIMM/main/modules/coach/catalogue.json`
   (même principe pour les autres). Une IA avec navigation web lit ça sans
   problème, et c'est la version exacte du code.
2. **Copier-coller les fichiers** dans la conversation : le catalogue fait 19 Ko
   (ça passe), le SVG du squat moins de 3 Ko, ce brief 8 Ko.
3. **Le lien Google Drive**, en dernier recours — et vérifier que le dossier est
   partagé « toute personne disposant du lien ».

Ce qui compte le plus, si tout ne peut pas être transmis : **ce brief** et
**`frontend/coach_demo/squat_anime.svg`** (pour qu'il voie ce qui ne va pas).
Le catalogue complet est utile mais pas indispensable pour un premier jet.


