# Coach sportif — feuille de route

> Note du 05/12/2026, **mise à jour le 06/12/2026 au soir**. Feuille de route
> élaborée par Laurent avec Claude.AI, puis relue par Cline et transposée au code
> réel de NIMM (noms de fichiers, routes et fonctions vérifiés dans le dépôt, pas
> supposés). Chaque étape se valide avant de passer à la suivante, et
> l'application reste fonctionnelle après chaque étape.
> **Livré et validé** : le lecteur (étape 1), le chat (étape 5), les **chantiers 0
> et 1** des fondations. **Livré, pas encore jugé** : la planche du mannequin
> (2b). Voir « Où on repart » juste après.

---

## Où on repart — état au 06/12/2026, au soir 🚩

_À lire en premier à la prochaine session. Cinq documents : ce fichier (feuille
de route et journal), **`docs/coach_fondations.md` (les décisions de fond — le
document de référence depuis le 06/12/2026)**, **`docs/coach_anatomie.md` (la
provenance des données anatomiques : fichier OpenSim utilisé, valeurs extraites,
transformations, licence)**, `docs/coach_mannequin.md` (moteur d'animation, état
et mesures) et le Changelog d'`ARCHITECTURE.md` (le détail de chaque session)._

### Ce qui tourne, validé par Laurent

- le **lecteur de séance** : chrono, pause, arrêt confirmé, Wake Lock, photos
  avec fondu, et la question de ressenti pendant le repos ;
- le **catalogue de 80 exercices** avec muscles, articulations et lexique
  (« genou », « ventre », « cuisse »…) ;
- **NIMM compose une séance** : filtrage puis LLM, ou plan par défaut sans réseau ;
- **la demande en langage naturel dans le chat** : « 10 minutes pour les jambes »
  → NIMM propose la liste → accord → carte → bouton. **Essai réel réussi** ;
- **le moteur d'équilibrage** : le squat est équilibré (CM de 151,9 à 166,8 px),
  sur 26 instants du cycle ;
- **le vérificateur de contraintes (chantier 0, validé)** : il teste le **volume**
  du corps et non des points, refuse les pompes (« bras 12,57 px sous le sol »)
  et accepte le squat, sans jamais écraser un SVG valide ;
- **les conventions articulaires (chantier 1, validé)** : position neutre, axe,
  sens, amplitude **sourcée**, et une conversion en une multiplication ;
- **les données anatomiques extraites d'OpenSim (piste B)** : l'outil lit le
  modèle de référence et sort un rapport en trois catégories ;
- **la planche statique du nouveau mannequin (chantier 2b)** : livrée, **pas encore
  jugée par Laurent**.

### À confirmer avant tout (30 secondes)

1. **Le clic sur « C'est parti »** n'a toujours pas été vu fonctionner. Le chemin
   a été relu dans le code : le bouton appelle `_coachOuvrir(plan)` et le plan
   porte tous les champs attendus. Rien ne bloque — il manque l'essai à l'écran.
2. **Le regard de Laurent sur la planche** : `VOIR_MANNEQUIN.bat` (double-clic).
   Trois vues, centres articulaires masquables. Les proportions changent
   franchement : jambes 99 → **86,4 px**, tronc 41 → **57,2**.
3. **ChatGPT relit la version corrigée de l'extracteur.** Il avait trouvé trois
   erreurs de composition ; il faut son avis sur la version corrigée **avant de
   figer le gabarit**.

### La suite, dans l'ordre

1. **Faire relire `importer_anatomie.py` corrigé** par ChatGPT. C'est deux minutes
   et ça évite de bâtir le squelette sur une base qu'on retoucherait après.
2. **Le 2c — le contact comme racine, et le remplacement du gabarit** : bassin et
   deux hanches, deux membres, pied à deux segments avec orteils, poignet, main,
   avec les valeurs de `docs/coach_anatomie.md`. **Ce qui tombera, et ce sera
   légitime** : l'empreinte du modèle, `squat.svg`, et plusieurs tests de
   référence (la géométrie change vraiment, cette fois).
   ⚠️ Le nouveau squelette doit aussi **sourcer la cheville** : elle était
   « provisoire, non sourcée » parce que la racine est le pied. Avec un pied à
   deux segments, l'amplitude OpenSim (−50/+50) devient utilisable.
3. **L'habillage** : ChatGPT prépare une bibliothèque de **formes vectorielles
   anatomiques réutilisables**, avec des volumes sculptés et des zones
   musculaires indépendantes. La séparation **squelette / habillage** est
   maintenue : une retouche esthétique ne doit jamais faire recalculer un
   mouvement.
4. Puis, dans l'ordre de la feuille de route : **l'étape 6** (le journal, tables
   `avis_exercices` et `seances`, **niveau 3**), les **puces modifiables** de la
   carte, et le **masque Coach**.

### Décisions à ne pas rouvrir

- **La voix est abandonnée** : le lecteur reste muet, avec les bips et les
  annonces du lecteur d'écran.
- **Les photos restent** (fondu de 0,45 s). Les pictogrammes animés sont **en
  pause** sur décision de Laurent.
- **Le squat ne se retouche pas à la main** : c'est le moteur qui corrige, et un
  test exige que le JSON brut reste déséquilibré.
- **Piste B : on extrait les données, pas le moteur.** Aucun moteur externe dans
  NIMM, aucune dépendance ajoutée, le `.osim` n'entre jamais dans le dépôt.
- **Convention de mesure : distances entre centres articulaires**, jamais des
  repères osseux. Les ratios anthropométriques serviront aux **contours**, pas au
  squelette. On ne mélange plus les deux.
- **Une distance 3D n'est pas une longueur de segment en 2D.** Le vecteur
  hanche → épaule contient 92,7 mm de décalage latéral : la valeur du dessin est
  la **projection sagittale** (533,1 mm, 57,2 px).
- **Le genou garde notre convention interne** (flexion positive), **sans
  prétendre** avoir vérifié le signe d'OpenSim : c'est un mécanisme à trois
  rotations et le test n'en applique qu'une.
- **Les tests se séparent en deux familles** : ceux de **convention** (ils peuvent
  changer) et ceux de **propriété physique** (ils ne doivent pas). Quand un test
  tombe, dire dans quelle famille il est.


### Les huit pièges de ce chantier (appris à la dure)

1. **Après toute modification de `hub.py` ou de `main.py` : redémarrer NIMM.**
   Routes et outils sont enregistrés au démarrage — sinon 404, même avec un code
   juste. C'est arrivé deux fois.
2. **Le mode local force TOUT le chat sur Ollama** (`hub.py`, ligne 293) et
   ignore DeepSeek. Activé avec un modèle absent d'Ollama → 404. Vérifier
   `local_mode` avant de chercher ailleurs.
3. **Le `<style>` d'un SVG inline est global au document**, et un SVG chargé en
   `<img>` est **isolé** : le CSS de la page ne peut pas l'atteindre. Les deux
   pièges se complètent — en inline, ne jamais mettre de `<style>` dans le SVG
   (attributs seulement) ; en `<img>`, aucune interaction n'est possible. C'est
   ce qui rendait le bouton « masquer les centres » totalement inopérant.
4. **`asyncio.run()` copie le contexte** : un `ContextVar` posé par un outil ne
   remonte pas au test. Ce n'est pas un défaut — tester le code, pas l'effet.
5. **Les tests permanents attrapent ce qu'on ne voit pas** : étiquette Live
   (`LIVE_NOMS_OUTILS`), rangement dans le banc d'essai (`OUTILS_RETENUE`). On
   les satisfait, on ne les contourne pas.
6. **Composer les transformations, jamais additionner les translations.**
   `T_enfant = T_parent · F_parent · F_enfant⁻¹` : la translation se **tourne**
   par l'orientation accumulée du parent, et la frame **enfant** se **retire**.
7. **Un centre articulaire est une FRAME, pas l'origine du corps.** Pour la
   hanche les deux coïncident, pour le genou non — et ça fausse toutes les
   longueurs d'un coup.
8. **Une donnée juste mal interprétée ressemble exactement à une donnée fausse.**
   Chaque valeur se vérifie contre un ordre de grandeur connu : un fémur fait
   ~400 mm, pas 4 ni 4 000 ; deux chevilles ne sont pas à 1,8 mm l'une de
   l'autre.

### Les commandes utiles

```
python tests/test_coach.py               # 64 scenarios
python tests/test_coach_mannequin.py     # 53 scenarios
python tests/test_coanimm_agentique.py   # 126 scenarios
node --check frontend/app.js

python outils/coach/generer.py squat      # regenere le SVG et verifie
python outils/coach/generer.py pompes     # => REFUS, c'est voulu
python outils/coach/demo.py               # page de demonstration (squat)
python outils/coach/importer_anatomie.py  # rapport anatomique OpenSim
python outils/coach/planche.py            # planche du mannequin
VOIR_MANNEQUIN.bat                        # la planche, en double-clic
```



---

## Ce que c'est

Un coach de séance à la maison : NIMM construit un plan d'exercices selon la
durée, le type et la zone du corps demandés, puis le déroule seul — image, nom,
consigne, gros compte à rebours, voix, bips — pendant que Laurent fait ses
exercices, loin de l'écran. Les avis donnés pendant la séance nourrissent la
séance suivante.

## Où vit quoi — architecture retenue 🧭

| Morceau | Emplacement | Rôle |
|---|---|---|
| Catalogue traduit | `modules/coach/catalogue.json` (nouveau) | ~40 exercices en français, versionné |
| Images | `data/coach_img/` (nouveau, **exclu du dépôt**) | 2 images par exercice, téléchargées à la demande |
| Logique du coach | `modules/coach.py` (nouveau) | filtrage du catalogue, plan, validation, statistiques |
| Passerelle | `core/hub.py` | une fonction d'entrée qui délègue à `modules/coach.py` |
| Routes | `main.py` | plan de séance, avis, séances, journal |
| Tables | `core/database.py` → `init_db()` | `avis_exercices`, `seances` (bases **par profil**) |
| Lecteur de séance | `frontend/index.html` + `frontend/app.js` + `frontend/styles.css` | panneau plein écran type `#live-panel` |
| Masque | `modules/masks/coach.json` (nouveau) | voix, encouragements, conseils |
| Ce document | `docs/coach_sportif.md` | avancement (une seule source, pas deux journaux) |

**Pourquoi pas un simple module Python** : la partie serveur est petite (filtrer,
appeler le LLM, valider, compter). L'essentiel du travail est dans le navigateur :
un chrono juste, une image qui alterne, un écran qui ne s'éteint pas, une voix qui
part au bon moment. Les deux vivent séparément, et le lecteur ne dépend pas du
réseau une fois la séance lancée.

## Règles de conduite du chantier

- Avant toute modification : lire `.clinerules`, puis le haut du Changelog
  d'`ARCHITECTURE.md`. Ne jamais lire `frontend/app.js` (16 966 lignes),
  `index.html` (2 664 lignes) ni `ARCHITECTURE.md` en entier : chercher d'abord,
  puis lire la plage utile.
- Architecture Hub-and-Spoke : aucun module n'appelle un autre module
  directement ; tout ce qui est commun passe par `core/hub.py`.
- Bases SQLite **par profil** : `data/nimm_<profil>.db`. Le fichier
  `data/nimm.db` est vide et ne doit jamais servir.
- Réutiliser l'existant, jamais réinventer : TTS (`modules/tts.py`,
  `POST /api/tts/speak`), STT (`modules/stt.py`, `POST /api/stt/transcribe`),
  appels LLM (`core/engine.py`), carte guidée du quiz
  (`_attachQuizListeners`, `frontend/app.js`), panneau de confirmation
  `#coanimm-confirm-panel`, notification accessible `_notify()`
  (`frontend/app.js`).
- Accessibilité non négociable : tout au clavier, chaque bouton avec un nom
  accessible, annonces dans une zone `role="status"`, jamais de `confirm()` du
  navigateur (il bloque NVDA et le clavier).
- Modifications ciblées, jamais de réécriture d'un fichier existant ; UTF-8
  strict, aucun repli d'encodage.
- Après chaque étape : `node --check frontend/app.js`, `python -m py_compile`
  sur les fichiers Python touchés, `python tests/test_coach.py` (à créer) et
  `python tests/test_coanimm_agentique.py` (le filet de non-régression, 126
  scénarios au vert au 04/12/2026).
- Une étape validée = une proposition de commit, pas d'accumulation.

---

## Étape 0 — Le catalogue 📚

**But** : disposer de ~40 exercices en français, **sans matériel de sport — poids
du corps et objets courants d'une maison** (précision de Laurent, 05/12/2026 :
« type chaise, ce qu'on trouve dans une maison en gros »), répartis entre
renforcement, cardio et souplesse.

**Le « kit maison » retenu** (à compléter si besoin) :

| Objet | Ce qu'on en fait |
|---|---|
| Chaise ou tabouret stable | dips entre deux chaises, step-up, fentes bulgares, pont fessier, gainage incliné |
| Mur | chaise contre le mur, pompes au mur, gainage debout, élévations |
| Serviette | tirage horizontal, glisse au sol (ischio), appui pour la souplesse |
| Table ou plan de travail | pompes inclinées, gainage incliné |
| Bouteille d'eau (1,5 L) | petit lest pour les élévations et les rotations |
| Manche à balai | bâton au-dessus de la tête, rotations, équilibre |

Le champ `materiel` du catalogue prend donc `aucun`, `chaise`, `mur`,
`serviette`, `table`, `bouteille` ou `balai`.

**Précisions vérifiées à la source** (dépôt `yuhonas/free-exercise-db`,
licence **Unlicense**, 800+ exercices) :

- fichier combiné : `dist/exercises.json` ; images par exercice :
  `exercises/<id>/0.jpg` et `exercises/<id>/1.jpg` — **deux positions**, ce qui
  sert directement à l'alternance prévue à l'étape 1 ;
- champs disponibles : `id`, `name`, `force`, `level`, `mechanic`, `equipment`,
  `primaryMuscles`, `secondaryMuscles`, `instructions`, `category`, `images` ;
- `level` = `beginner` / `intermediate` / `expert` → mappé sur 1 / 2 / 3 ;
- `category` = `strength` / `stretching` / `cardio` / `plyometrics`… → mappé sur
  `renforcement` / `souplesse` / `cardio` ;
- `equipment` = `body only` (ou absent) pour le sans-matériel. **Périmètre
  resserré le 05/12/2026 : poids du corps uniquement, pas de chaise.** Les
  exercices qui demandent un appui ou un meuble sont donc écartés, même quand
  ils seraient faciles à adapter. Dans notre catalogue, tous portent
  `materiel: "aucun"` ;
- la traduction des noms et des consignes est faite **une fois**, ici, et
  versionnée : aucun appel LLM au lancement d'une séance. Le fichier source
  anglais n'est pas commité, seul notre catalogue traduit l'est.

**Livrables** : `modules/coach/catalogue.json`,
`outils/telecharger_images_coach.py` (double-clic possible, télécharge dans
`data/coach_img/`, ne retélécharge pas ce qui existe déjà), `data/coach_img/`
ajouté au `.gitignore`.

**Vérification** : les 40 exercices sont lisibles en JSON, chaque `id` est
unique, chaque `images` pointe vers un fichier réellement présent après le
script, et chaque consigne tient en deux phrases.

- [x] Catalogue écrit (40 exercices) — la relecture par Laurent reste à faire
- [x] Script de téléchargement + `.gitignore`
- [x] Images téléchargées et vérifiées sur une planche de contrôle

**Livré le 05/12/2026** :

- `modules/coach/catalogue.json` : **40 exercices** — 24 renforcement, 8 cardio,
  8 souplesse ; 31 sans matériel, 5 avec une chaise, 2 au mur, 1 au manche à
  balai, 1 avec une bouteille. Chaque exercice porte son identifiant de la
  source (`source`), un nom et une consigne en français, son type, ses zones,
  son matériel, son niveau (1 à 3) et **deux** chemins d'images.
- `outils/telecharger_images_coach.py` + **`TELECHARGER_IMAGES_COACH.bat`** :
  double-clic, idempotent (ne retélécharge pas ce qui existe), et il écrit une
  **planche de contrôle** (`data/coach_img/planche.html`) qu'il ouvre tout seul.
- `data/coach_img/` : 80 photos, 3,8 Mo, **exclues du dépôt** (vérifié par
  `git check-ignore`). Le catalogue versionné ne contient que des chemins.
- Route **`GET /api/coach/image/{source}/{nom}`** dans `main.py` : les deux
  segments sont validés (lettres, chiffres, `_`, `.`, `-` uniquement) et
  `nom` doit valoir `0.jpg` ou `1.jpg` — un chemin fourni par l'appelant
  permettrait de lire n'importe quel fichier du disque.
- Le **plan de test du lecteur** utilise maintenant les vraies photos (squat,
  planche, montées de genoux) : il reste branché si `data/coach_img` est
  absent, l'image est alors retirée de l'écran et l'absence est dite une fois.

**Trois corrections trouvées en regardant la planche, pas en relisant** :

1. « Chaise contre le mur » (source `Sit_Squats`) : la photo montre en réalité un
   **squat avec un bâton tenu devant**. Devenu « Squat avec bâton au-dessus de
   la tête », matériel `balai` — l'image et la consigne disent maintenant la
   même chose.
2. « Patineur » (source `Skating`) : la photo montre un **homme à vélo**, casque
   sur la tête. Remplacé par `Lateral_Bound` → « Saut latéral ».
3. « Élévations de mollets » et « Sauts sur chaise » : consignes ajustées (appui
   au mur ou à une table ; et pour les sauts, **marche d'escalier ou chaise
   solide et stable** — une chaise qui bascule, c'est une chute).

**Ce qu'il faut savoir avant de regarder** : cinq ou six photos viennent d'une
salle de sport, avec des machines ou des haltères visibles en fond ou dans les
mains. Le **mouvement** est le bon, mais l'image n'est pas « salon ». Si ça
gêne, on remplacera ces quelques photos par des pictogrammes maison.

**Élargissement et vocabulaire ciblé** (même jour — demande de Laurent : « des
exercices particuliers, genre renforcement genou ») :

- Le catalogue passe de **40 à 80 exercices**.
- Chaque exercice reçoit **`muscles`**, **`muscles_secondaires`** et
  **`articulations`**, calculés depuis la source par
  `outils/completer_muscles_coach.py` — 80 fois à la main, c'était 80 occasions
  de se tromper.
- Nouveau vocabulaire dans l'en-tête : `muscles` et `articulations` déclarent
  les valeurs autorisées, `lexique_articulations` et `lexique_muscles`
  traduisent les mots de tous les jours — « genou » → `genou`, « dos » →
  `rachis`, « ventre » → `abdos` et `tronc`, « cuisse » → `quadriceps`,
  « bras » → `triceps`.
- Résultat mesuré : **35 exercices sollicitent le genou**, dont **17 en
  renforcement** — de quoi composer une vraie séance ciblée.
- **Pas besoin d'autres images** : la même source propose **310 exercices
  faisables à la maison** sur 876, et le script télécharge tout ce qu'on ajoute
  au catalogue. Aucune nouvelle licence, aucune dépendance, rien à installer.
- Limites dites : les **biceps** restent pauvres sans charge (3 exercices dans
  la base entière), et « renforcement genou » ne sera **jamais** un programme de
  rééducation — si c'est une douleur, NIMM renvoie vers un professionnel de
  santé, sans diagnostic.

---

## Étape 1 — Le lecteur de séance ⏱️

**C'est l'étape qui compte le plus.** Tant que le lecteur ne tourne pas
parfaitement avec un plan écrit à la main, on ne passe pas à la suite.

**But** : un panneau plein écran qui reçoit un plan JSON et le déroule seul.

**Précisions techniques** (les pièges sont connus, autant les écrire) :

- **Panneau** : `#coach-panel`, sur le modèle de `#live-panel`
  (`frontend/index.html`) — `role="dialog"`, focus déplacé dedans, fermeture au
  clavier. Le récap de séance restera dans le fil de chat (étape 5), le panneau
  ne s'ouvre qu'au clic « C'est parti ».
- **Chrono** : calculé sur `performance.now()`, pas un compteur incrémenté par
  `setInterval`. En arrière-plan, le navigateur étrangle les minuteurs à une
  seconde ou plus : un compteur incrémenté dérive, et une pause mal placée fait
  perdre le fil. On calcule toujours l'écart sur l'horloge réelle.
- **Images** : précharger les deux images de l'exercice courant **et** du
  suivant au démarrage de la séance ; sinon la première seconde de chaque
  exercice affiche du vide. L'alternance (1 image par seconde) est une
  animation : elle doit se figer si `prefers-reduced-motion` est actif.
- **Bip 3-2-1** : généré par `AudioContext` (déjà utilisé ailleurs dans
  `app.js`), aucun fichier son. Sur mobile, un contexte audio créé sans geste
  utilisateur reste muet : on le crée pendant le clic « C'est parti ».
- **Wake Lock** : `navigator.wakeLock.request('screen')`. Trois pièges :
  contexte sécurisé obligatoire (localhost ou HTTPS), le verrou est **relâché
  automatiquement** dès que l'onglet passe en arrière-plan — il faut le
  redemander sur `visibilitychange` —, et son échec ne doit jamais empêcher la
  séance. Il est relâché explicitement à la fin, à l'arrêt et à la fermeture.
- **Annonces** : un changement d'exercice = une annonce dans une zone
  `role="status"`. **Jamais le compte à rebours seconde par seconde** : un
  lecteur d'écran en ferait une litanie. On annonce les jalons utiles (début
  d'effort, repos, prochain exercice, 3-2-1, fin).
- **Échap et arrêt** : ni `confirm()` ni `alert()`. Le panneau affiche lui-même
  « Arrêter la séance ? Oui / Non », sur le modèle de
  `#coanimm-confirm-panel`. Échap fait la même chose, mais ne doit pas être le
  seul chemin : en mode navigation NVDA, Échap sort du mode formulaire avant
  d'atteindre la page — le bouton « Arrêter » reste donc cliquable et tabulable.
- **Pause** : vrai gel — chrono, images, voix et bips s'arrêtent, et l'état
  « en pause » est annoncé.

**Livrable de test** : un bouton provisoire qui lance un plan écrit à la main
(trois exercices, durées courtes), pour mesurer sans dépendre du module coach.

**Vérification** : séance de 3 minutes menée en vrai, avec un chrono du
téléphone à côté ; pause de 30 s ; arrêt en plein effort ; changement d'onglet
en cours de séance ; écran qui reste allumé ; tout au clavier, NVDA allumé.

- [x] Panneau + déroulé (image, nom, consigne, compte à rebours)
- [x] Pause / Passer / Arrêter, avec confirmation dans la page
- [x] Wake Lock demandé, suivi, relâché
- [ ] Bouton de test et premiers essais réels

**Livré le 05/12/2026** (choix de Laurent : le lecteur d'abord, avec trois
exercices écrits à la main — voir « Ordre de travail conseillé ») :

- `#coach-panel` dans `frontend/index.html`, sur le modèle de `#live-panel` :
  dialogue modal, nommé par son titre, piège de focus hérité de `_openModal`.
- Le lecteur dans `frontend/app.js` : `_coachOuvrir`, `_coachTick`,
  `_coachLancerPhase`, `_coachPhaseSuivante`, `_coachBasculerPause`,
  `_coachPasser`, `_coachDemanderArret`, `_coachTerminer`, `_coachStopper`.
- Deux gardes posées dans `app.js`, parce que le code existant les rendait
  dangereuses : Échap fermait **toutes** les modales (séance abandonnée, écran
  resté allumé) et un clic à côté d'une modale la fermait aussi.
- Styles dans `frontend/styles.css`, dont une correction née de la mesure : la
  consigne et « Prochain exercice » étaient rognés par les boutons, même piège
  que le panneau Live (un enfant flex compressible). Règle posée : le texte ne
  cède jamais, l'image cède.
- Six images provisoires dans `frontend/coach_demo/` (deux positions par
  exercice), remplacées par `data/coach_img` à l'étape 0.
- `tests/test_coach.py` : 22 scénarios, dont l'exécution réelle de
  `_coachTotal` et `_coachSecondes` par node (extraites d'`app.js`, jamais
  réimplémentées en Python).

**Mesuré dans un vrai Chromium** (Playwright, page servie en local) :
compte à rebours de 128 px, aucune barre de défilement à 1280×720, 1366×768 et
390×844, focus sur « Pause » à l'ouverture et sur « Fermer » à la fin, Échap
qui ferme l'écran de fin au lieu de rouvrir une confirmation.

**Décisions prises en chemin** (elles ne sont pas dans la roadmap d'origine) :

- la **dernière étape n'a pas de repos** : une séance finit sur un effort ;
- **Passer** sort de la pause (on vient de demander explicitement à avancer) ;
- **« Non, continuer »** reprend vraiment la séance, sinon on croit à un bug ;
- le jalon **3-2-1 est un seul message** (« Trois, deux, un ») avec un bip,
  pas trois annonces séparées.

---

## Étape 2 — La voix 🔊

> **ABANDONNÉE le 05/12/2026 — décision de Laurent** : « pour ce qui est de la
> voix, je ne pense pas que ça soit vraiment nécessaire, la mécanique est déjà
> très bonne ». Le lecteur reste donc **muet** : le bip des 3-2-1, le bip de fin
> et les annonces lues par le lecteur d'écran suffisent, et c'est ce qui est en
> place depuis l'étape 1. Tout ce qui suit est **conservé comme référence** au
> cas où l'envie reviendrait : rien n'est à refaire, il n'y aurait qu'à brancher.
> Et ça évite une question restée ouverte : le « 3, 2, 1 » ne sera jamais dit
> par-dessus le bip.

**But** : le lecteur parle avec la voix de NIMM.

- Les annonces passent par `POST /api/tts/speak` (déjà en place, `main.py`),
  avec la voix résolue comme partout (`_resolveVoice()`, `frontend/app.js`).
- **Pré-génération** : toutes les annonces sont demandées au démarrage, en
  parallèle, **sans bloquer le départ** — la séance commence dès que la
  première annonce est prête, les suivantes arrivent au fil de l'eau.
- **Cache mémoire** : une annonce déjà synthétisée n'est jamais redemandée
  (le texte est la clé). Sinon, dix séances identiques = dix fois la facture
  et dix fois l'attente.
- **Déverrouillage audio** au clic « C'est parti » (politique d'autoplay des
  navigateurs mobiles) : un buffer muet joué pendant le geste suffit.
- **La pause coupe la voix, la reprise la relance.** Si le TTS échoue (clé,
  quota, réseau), la séance continue **en silence** et le dit une seule fois
  dans la zone `role="status"`.
- À trancher : le « 3, 2, 1 » est-il dit par la voix, ou seulement bipé ?
  Superposer les deux est pénible à l'oreille.

- [ ] Annonces pré-générées et jouées au bon moment
- [ ] Pause / reprise de la voix
- [ ] Repli silencieux vérifié (TTS coupé volontairement)

---

## Étape 3 — Les avis pendant la séance ✍️

**But** : recueillir le ressenti à chaud, sans jamais interrompre la séance.

- Barre toujours visible sous l'exercice : 👍, 👎, « Trop dur », « Trop
  facile », « Ça tire », plus un champ texte avec la dictée vocale.
- Un avis est rattaché à l'exercice **affiché au moment du clic** (pas à celui
  qui commence). Enregistrement **non bloquant** : l'interface ne gèle pas, la
  séance ne se met jamais en pause, et un échec réseau ne se voit qu'une fois
  (« Avis noté » ou « Avis non enregistré », dans la zone `role="status"`).
- **Table `avis_exercices`** dans la base du profil : `date`, `seance_id`,
  `exercice_id`, `avis`, `texte`. Création dans `core/database.py::init_db()` —
  c'est une **modification de structure SQLite**, donc validation explicite
  avant, et copie datée des bases concernées.
- Route dans `main.py`, passage par `core/hub.py`.
- **Point de vigilance** : la dictée actuelle (`_startRecording` /
  `_stopRecording`, `app.js`) écrit son résultat dans `#userInput` (la zone de
  saisie du chat). La réutiliser telle quelle enverrait le texte de l'avis dans
  la conversation. Il faut une cible paramétrable, sans toucher au comportement
  du chat.
- **Pratique** : pendant un gainage, on ne tient pas le téléphone. Un appui sur
  le micro lance un enregistrement de quelques secondes qui s'arrête tout seul
  est probablement le bon geste (à trancher).

- [ ] Table + route + hub (validation de Laurent, copie datée)
- [ ] Barre d'avis et enregistrement non bloquant
- [ ] Dictée vocale vers le champ d'avis, pas vers le chat

---

## Étape 4 — Le module coach (plan par le LLM) 🧠

**But** : transformer « 20 min, renforcement, bas du corps, niveau 2 » en plan
d'exercices.

- `modules/coach.py` reçoit durée, type(s), zone(s), niveau. Il **filtre
  d'abord le catalogue lui-même** (type, zones, exclusion des exercices marqués
  « Ça tire » et non réautorisés), puis n'envoie au LLM **que les identifiants
  restants**, avec la demande d'un plan JSON.
- **Validation stricte** : tout identifiant hors liste est rejeté ; effort borné
  à 20-60 s, repos à 10-60 s ; la durée totale doit coller à la demande
  (tolérance à préciser). En cas d'échec : **une seule** nouvelle demande, puis
  un plan par défaut construit sans LLM, déterministe et toujours valide.
- `core/hub.py` expose une fonction d'entrée qui délègue, sur le modèle de
  `generate_tab_synthesis()` (qui délègue à `modules/bibliotheque.py`) : la
  logique reste dans le module, pas dans le Hub.
- Route dans `main.py`.

- [ ] Filtrage du catalogue
- [ ] Appel LLM + validation + plan par défaut
- [ ] Route et test hors ligne (`tests/test_coach.py`)

---

## Étape 5 — Le déclenchement depuis le chat 💬

**But** : demander une séance en langage naturel, obtenir une carte récap,
puis lancer.

- Extraction de la durée, du type et de la zone **par règles d'abord**
  (expressions régulières françaises : « 20 minutes », « cardio », « les
  jambes »), avec les valeurs par défaut (20 min, renforcement, corps entier)
  sans poser de question. Le LLM ne sert qu'en repli : c'est gratuit, immédiat
  et testable hors ligne.
- Carte récap dans le fil : liste des exercices, durée, puces modifiables pour
  type et zone (qui régénèrent le plan), bouton « C'est parti ».
- **Jamais de démarrage sans ce clic** — le clic sert aussi de geste pour
  l'audio et le Wake Lock.
- **C'est l'étape la plus intrusive** : elle touche le flux de réponse du chat
  (mécanique des blocs `%%…%%` et rendu `renderMessage`). Elle vient donc après
  que le lecteur et le module tournent, et elle est testée sur une conversation
  normale avant d'être considérée comme acquise.
- Alternative plus simple, si le chat résiste : un bouton « Séance » dans la
  barre d'outils qui ouvre le choix durée / type / zone. Le chat n'est pas
  touché du tout.

- [x] Extraction des critères — **par le modèle, via tool calling**, et non par
      des expressions régulières (voir plus bas : c'est mieux, et c'est plus sûr)
- [ ] Puces modifiables pour type et zone — **pas fait** : pour changer, on
      redemande en langage naturel. À trancher plus tard.
- [x] Bouton « C'est parti » vers le lecteur

**Livré le 06/12/2026** — le flux retenu par Laurent, en trois temps :

1. **Comprendre.** Deux outils sont déclarés pour le chat
   (`core/hub.py` → `NIMM_TOOLS`) : `proposer_seance(duree_min, types, zones,
   mots, niveau)` et `valider_seance()`. Le modèle **remplit lui-même** les
   critères qu'il a compris dans la phrase — c'est le tool calling, pas des
   expressions régulières. Tout ce qu'il n'a pas compris reste vide, et c'est
   `modules/coach.py` qui applique les défauts. La description de l'outil lui
   interdit de deviner une durée ou une zone au hasard.
2. **Proposer.** Le plan est **gardé en mémoire par fil** (`_SEANCES_PROPOSEES`,
   borné à 40 entrées, sinon le dictionnaire grossirait sans fin) et résumé au
   modèle par `texte_seance()`. Le modèle présente la séance en français et
   demande l'accord.
3. **Confirmer.** `valider_seance` n'est appelé qu'après un « oui ». Il pose le
   plan dans un **ContextVar**, et le stream l'émet au navigateur en
   `data: [SEANCE]{…}` — **exactement le mécanisme déjà utilisé pour les
   citations web**.

**Pourquoi un événement serveur, et pas un tag écrit par le modèle** : un modèle
peut oublier un tag, l'écrire de travers ou le reformuler. Ici, c'est le code qui
décide de l'envoi — le bouton ne peut donc apparaître qu'après un vrai
`valider_seance`. Et si l'utilisateur dit « oui » sans qu'aucune séance n'ait été
proposée, l'outil **refuse** (« Appelle d'abord proposer_seance ») au lieu
d'afficher une carte vide.

**Côté écran** : `_afficherCarteSeance()` construit la carte (liste des
exercices, durées, durée totale) et un bouton **« C'est parti »** qui ouvre le
lecteur. Le bouton se désactive après le clic, et une note dit : « Rien ne
démarre tant que tu n'as pas cliqué ». C'est le seul chemin vers le lecteur.

**Ce qui a été attrapé par les tests permanents** : `test_outils_en_live_cables`
a refusé les deux nouveaux outils tant qu'ils n'avaient pas d'**étiquette
française** (« 🏋️ Préparation de la séance… »), parce qu'en mode Live un outil
sans étiquette serait annoncé par son nom technique. C'est le genre d'oubli
qu'on ne voit pas en écrivant le code.

---

## Étape 6 — Le journal et les conseils 📈

**But** : que la séance suivante tienne compte des précédentes.

- **Table `seances`** dans la base du profil : `date`, `plan`, `type`, `zones`,
  `statut` (terminée / partielle), `dernier exercice atteint`, `ressenti final`
  (Facile / Correct / Dur, proposé à l'écran de fin **et** après un arrêt).
  Même précaution que l'étape 3 : modification de structure SQLite, validation
  et copie datée.
- **Calculs sans LLM**, dans `modules/coach.py` : zones et types délaissés
  depuis 7/14 jours, exercices souvent notés « Trop dur » ou « Ça tire »,
  séances arrêtées et à quel exercice.
- Ces chiffres sont **donnés** au LLM pour formuler un conseil court sur la
  carte récap ; ils servent aussi à ajuster la difficulté (bornée au niveau 3).
- Si « Ça tire » revient sur une même zone, le coach le signale et conseille
  d'en parler à un professionnel de santé — **sans jamais poser de diagnostic**.
- Bouton dans la carte pour **réautoriser** un exercice écarté.

- [ ] Table `seances` (validation de Laurent, copie datée)
- [ ] Statistiques calculées et testées hors ligne
- [ ] Conseil sur la carte + ajustement de difficulté
- [ ] Signalement « Ça tire » et réautorisation

---

## La progression — quand et comment la difficulté augmente 📈

_Décision du 05/12/2026, à la demande de Laurent : « augmenter soit le temps
d'exercice, soit les répétitions, je ne sais pas à quel moment caler ça »._

### Le principe

On n'augmente pas parce qu'on a passé une bonne séance, mais parce qu'on a
**plusieurs fois de suite** trouvé le même exercice facile. C'est la surcharge
progressive : le corps s'adapte, on ajoute alors un petit cran, et un seul.

### Trois règles

1. **Jamais pendant la séance.** Le lecteur ne touche jamais aux durées pendant
   qu'on s'entraîne : un chrono qui bouge tout seul n'est plus une référence.
   L'ajustement se fait **au moment où la séance suivante est composée**.
2. **Par exercice, pas par séance.** C'est le squat qui est noté, pas la séance.
   Un squat facile et un gainage très dur ne se compensent pas.
3. **Une seule variable, un seul cran.** D'abord le **temps d'effort** (le plus
   simple à doser sans matériel). À 60 secondes, on ne peut plus allonger : on
   change alors de **variante** du même muscle (le catalogue en propose), au
   lieu de transformer un exercice en épreuve d'endurance.

### L'algorithme retenu (simple, borné, testable sans LLM)

Chaque avis vaut un score : **très facile +2, facile +1, normal 0, dur −1,
très dur −2**. On additionne les **trois derniers avis du même exercice** :

| Somme des 3 avis | Ce qui se passe |
|---|---|
| ≥ +3 | **+5 secondes** d'effort |
| entre −2 et +2 | rien ne change |
| ≤ −3 | **−5 secondes** d'effort |

- Bornes : effort entre **20 et 60 secondes**.
- Après un ajustement, **le compteur repart de zéro** : les mêmes avis ne font
  pas progresser deux fois.
- **« Ça tire »** : −5 secondes immédiat, et l'exercice est écarté des séances
  suivantes (avec le bouton de réautorisation de l'étape 6).

### Ce que ça donne en pratique

Un squat à 20 secondes, noté « facile » à chaque fois :

| Séance | Avis | Somme des 3 derniers | Effort |
|---|---|---|---|
| 1 | facile | +1 | 20 s |
| 2 | facile | +2 | 20 s |
| 3 | normal | +2 | 20 s |
| 4 | facile | +2 | 20 s |
| 5 | facile | +3 | **25 s** (compteur remis à zéro) |

C'est volontairement lent : **trois fois facile d'affilée**, pas une seule. Un
jour où tout va bien ne doit pas durcir la séance du lendemain.

### Où ça vit

- `modules/coach.py` : une fonction pure `ajuster_durees(plan, historique)` —
  entrée des avis, sortie des durées. Testable sans base et sans appel LLM.
- **Étape 4** : elle peut exister tout de suite avec un historique vide (aucun
  ajustement, comportement actuel). Le principe reste visible dès le départ.
- **Étape 6** : elle reçoit l'historique réel (tables `seances` et
  `avis_exercices`). C'est là que la progression devient effective.
- Le récap (étape 5) **annonce** chaque changement : « Squat : 25 s au lieu de
  20 — trouvé facile trois fois ». Une progression silencieuse serait suspecte.

### Plus tard, si c'est trop lent

Un réglage **Prudent / Normal / Rapide** ferait varier le seuil (+3 / +2 / +1).
À décider quand il y aura de vraies données — pas avant.

---

## Le chat coach — discuter des séances 🗣️

_Question de Laurent, 05/12/2026 : « le LLM qui peut discuter des séances passées
et à venir me plaît beaucoup. Comment on implémente ça ? Un chat particulier
quand on est dans la partie coach ? »_

### Réponse courte : pas de deuxième chat

Un chat séparé voudrait dire deux historiques, deux mémoires, deux endroits où
chercher — et, côté code, dupliquer ce que NIMM fait déjà très bien. Le principe
du projet est l'inverse : **un seul chat, qui sait faire des choses** (c'est
déjà comme ça que CoaNIMM, la bibliothèque et les documents fonctionnent).

### Ce qu'il faut ajouter : des outils, pas un écran

Trois outils suffisent, branchés sur ce qui existe :

| Outil | Ce qu'il rend | Ce que ça permet de dire |
|---|---|---|
| `lire_seances(jours)` | les séances récentes, leurs avis, celles qui ont été arrêtées | « qu'est-ce que j'ai fait cette semaine ? », « pourquoi j'ai arrêté mardi ? » |
| `proposer_seance(duree, types, mots)` | un plan complet (étape 4) | « propose-moi 15 minutes pour le genou » |
| `exercices_ecartes()` | les exercices marqués « ça tire » | « pourquoi tu ne me mets plus de fentes ? » |

Le modèle ne lit **jamais** la base directement : il appelle un outil, qui passe
par `modules/coach.py` puis par le Hub. Même règle que pour tout le reste.

### Et un masque, pour le ton

Le **masque « Coach »** (étape 7) ne change pas la mécanique : il donne le ton
et la voix. C'est lui qui fait qu'on parle sport plutôt qu'administration. Un
fil sans masque fonctionne aussi, avec un ton neutre.

### Ce que ça donne à l'usage

- « Qu'est-ce que j'ai fait cette semaine ? » → NIMM lit les séances, résume.
- « Propose-moi une séance de 15 minutes pour le genou » → il compose et
  l'affiche (puis la carte récap de l'étape 5 pour démarrer d'un clic).
- « Mon genou me tire depuis mardi » → il regarde les avis « ça tire », propose
  d'écarter les exercices concernés, et **conseille un professionnel de santé**
  sans poser de diagnostic.

### L'ordre qui marche

1. **Étape 4** — composer un plan (fait : `modules/coach.py`). L'outil
   `proposer_seance` peut exister dès maintenant, il ne lit aucune donnée.
2. **Étape 6** — la table `seances` et les avis en base. Sans données,
   `lire_seances` n'aurait rien à lire : c'est pour ça qu'il vient après.
3. **Les outils du chat** — dans `_execute_tool` de `core/hub.py` (niveau 3,
   accord de Laurent à demander).
4. **Le masque** (étape 7), quand le reste tient.

---

## Étape 7 — Le masque Coach 🎭





**But** : une voix et un ton dédiés aux annonces, encouragements et conseils.

- Un fichier `modules/masks/coach.json`, sur le modèle des masques existants
  (18 fichiers dans `modules/masks/`, certains non publiés), avec son champ
  `voice` — c'est le masque qui porte la voix, comme partout dans NIMM.
- Utilisable aussi dans le chat pour parler de sport — mais l'usage premier
  reste la séance.

- [ ] Masque créé, relu, et voix vérifiée à l'oreille

---

## Le rendu visuel — photos, fondu ou pictogrammes ? 🎞️

_Question de Laurent, 05/12/2026 : « ce sont des photos, ça le fait, mais je
veux quelque chose de propre. Avec un peu d'IA, on pourrait faire une mini
animation au lieu de deux photos qui alternent ? »_

### Le constat

Les photos de free-exercise-db viennent d'une salle de sport (machines,
haltères visibles) et l'alternance sèche clignote plus qu'elle ne montre un
geste. Le problème n'est pas le nombre d'images : c'est la **cohérence** et la
**lisibilité du mouvement**.

### Ce qui a été fait tout de suite (gratuit)

Le fondu entre les deux positions passe de **0,15 s à 0,45 s** (`ease-in-out`,
un seul endroit dans `styles.css`). Les deux photos se croisent au lieu de se
remplacer d'un coup : l'œil lit un mouvement au lieu d'un clignotement. Coupé
si « animations réduites » est demandé.

### Les quatre pistes examinées

1. **Vidéo générée par IA — la voie est fermée chez OpenAI.**
   Vérifié à la source : **Sora a été arrêté**, web et app le 26/04/2026, API
   le 24/09/2026. Il reste d'autres générateurs (Veo — que NIMM sait déjà
   appeler via la clé Gemini, voir `modules/video.py` —, Runway, Kling), mais
   deux obstacles : le **coût par vidéo**, et surtout la **cohérence
   impossible** sur 80 exercices (80 personnages, 80 styles, 80 cadrages). Le
   geste sportif est justement ce que ces modèles ratent le plus. Bon pour une
   démonstration, pas pour un catalogue.
2. **Interpolation entre les deux photos** (Flowframes, gratuit, GPL-3.0,
   modèles RIFE/DAIN/FLAVR). L'outil est conçu pour de la **vidéo** :
   interpoler entre deux prises **différentes** (cadrage, lumière, modèle) donne
   du morphing, souvent plus sale que l'alternance. À tester sur **un** exercice
   avant d'y croire — je n'y crois pas beaucoup.
3. **Pictogrammes animés (SVG + CSS) — recommandé.** Un squelette dessiné, deux
   à quatre positions par exercice, animé par CSS. Style **unique** par
   construction, quelques kilo-octets, lisible à deux mètres, aucun droit
   d'image, `prefers-reduced-motion` respecté, et la consigne reste le texte
   porteur. C'est ce que font les applications de sport sérieuses. Coût : zéro.
   Effort : dessiner, par lots de cinq, en validant à l'œil avant d'étendre.
4. **Images générées par IA** (ChatGPT / GPT-image) : utiles comme **base** d'un
   pictogramme, mais 160 images à valider une par une et une cohérence à tenir
   entre elles. Le mois d'essai de Laurent sert mieux ailleurs (voir plus bas).

### Où le mois de ChatGPT sert vraiment

Pas pour les vidéos. En revanche il est très bon pour produire du **code** :
lui donner un gabarit de squelette SVG + une consigne d'exercice, et demander
l'animation. C'est du texte qu'on relit, qu'on teste et qu'on garde — au lieu
d'un fichier binaire qu'on ne peut ni corriger ni versionner proprement.

### L'alignement par recadrage : tenté, mesuré, **rejeté**

Idée de Laurent, et elle était bonne sur le principe : « l'angle change
légèrement entre les photos, si on recadrait sur un repère, le personnage
resterait au même niveau ». Mesure faite avec une corrélation de phase sur les
80 paires :

- décalage **nul** sur 40 paires (fond identique, seul le sujet bouge — il n'y
  a rien à corriger) ;
- décalage **net** sur les 40 autres, de 2 % à **28 %** de la hauteur.

Contrôle visuel sur cinq cas, et c'est là que l'idée tombe : sur
`Step-up_with_Knee_Raise` et `Suspended_Split_Squat`, appliquer la correction
**coupe le personnage**. Sur `Bodyweight_Walking_Lunge`, les fenêtres du fond ne
sont pas les mêmes d'une photo à l'autre. Autrement dit, les deux photos ne sont
pas deux positions d'un même plan, mais **deux prises différentes** : autre
moment, autre cadrage, parfois autre gabarit. Aucun recadrage ne recolle ça.

Le script et son fichier de décalages ont été **supprimés** plutôt que laissés
en place : du code qui corrige à tort est pire que pas de code.

### Le pictogramme animé : livré en démonstration

`frontend/coach_demo/squat_anime.svg` — **trois positions du même squelette**,
dessinées au même ancrage, enchaînées par un fondu croisé de 2,4 s. Comme les
positions sont dessinées, le personnage **ne peut pas sauter** : c'est le défaut
des photos qui disparaît par construction.

- le cycle fait quatre temps (debout → descente → accroupi → remontée), la
  position intermédiaire servant deux fois : c'est ce qui donne l'aller-retour ;
- en « animations réduites », l'animation s'arrête sur la position accroupie —
  la plus parlante ;
- un fichier de quelques centaines d'octets, aucun droit d'image.

**Pas encore branché dans le lecteur** : il faut d'abord que Laurent valide le
style à l'œil. Si oui, on ajoute un champ au catalogue pour dire « cet exercice
a un pictogramme animé » et le lecteur l'utilise à la place des photos.

### L'erreur d'anatomie, et la pause demandée par Laurent

Le premier squat animé avait **les genoux à l'envers** (retour de Laurent :
« on dirait les pattes d'un chat »). C'était une erreur de dessin, pas une
limite de la technique : dans la position accroupie, le genou était placé à
x=140 alors que le pied allait de 152 à 170 — le genou **dépassait donc la pointe
du pied**, et le tibia repartait vers l'arrière. Corrigé (genou entre la cheville
et la pointe du pied, cuisse qui descend de la hanche vers le genou), avec la
règle écrite dans le SVG pour qu'elle ne se perde pas.

Reste un défaut **de proportions** : le tronc est trop court et la tête trop
grosse, ce qui rend la position accroupie peu lisible.

**Décision de Laurent : on met les pictogrammes en pause.** Il réfléchit à une
solution de son côté, et les photos avec le fondu de 0,45 s restent en place en
attendant. Rien n'est branché, rien n'est cassé : le fichier de démonstration est
là si l'idée revient.

### Décision

1. **Fondu** : fait (gratuit, immédiat).
2. **Pictogrammes animés** : la suite, par lots de cinq, avec un arrêt net si le
   rendu ne plaît pas.
3. **Vidéo IA** : écartée pour le catalogue, réservée à une éventuelle
   démonstration.

---

## Ordre de travail conseillé 🚦



> **Décision de Laurent, 05/12/2026 : le lecteur d'abord** (option B). Le
> lecteur est construit avec trois exercices écrits à la main et des images
> provisoires, pour mesurer tout de suite le risque réel — chrono, pause, arrêt,
> écran allumé. Le catalogue (étape 0) vient après. L'ordre ci-dessous reste
> celui du chantier, une fois le lecteur validé à l'usage.

1. **Étape 0** (catalogue) — sans elle, rien à dérouler.
2. **Étape 1** (lecteur) — la plus importante, celle qui doit être parfaite.
3. **Étape 2** (voix) — juste après : c'est ce qui rend le lecteur utilisable
   les yeux ailleurs.
4. **Étape 3** (avis) — tôt exprès : les premiers essais produisent alors de
   vraies données pour l'étape 6.
5. **Étape 4** (module coach) — le plan automatique.
6. **Étape 5** (chat) — la plus intrusive, en dernier des grosses pièces.
7. **Étape 6** (journal et conseils) — quand les avis sont déjà accumulés.
8. **Étape 7** (masque) — peut se faire n'importe quand après l'étape 2.

## Questions ouvertes à trancher ❓

1. **« 3, 2, 1 »** : dit par la voix, ou seulement bipé ?
2. **Dictée d'un avis** : un appui lance un enregistrement de 5 secondes qui
   s'arrête seul, ou appui pour démarrer / appui pour arrêter ?
3. **Le panneau de séance** : plein écran dans le navigateur, ou une fenêtre
   plus petite laissant le chat visible derrière ?
4. **Téléphone** : la séance sera-t-elle lancée depuis le PC, le téléphone via
   Tailscale, ou les deux ? Le Wake Lock exige HTTPS — donc Tailscale en HTTPS
   sur le téléphone, sinon l'écran s'éteindra.
5. **Durée totale d'une séance** : effort + repos seulement, ou faut-il compter
   une transition (temps pour se mettre en position) entre les exercices ?

## Retours d'essai 👂

- **En pause, l'écran montrait encore l'exercice** (retour de Laurent,
  05/12/2026, sur le repos entre deux exercices). **Traité le même jour** :
  plus d'image, plus de nom (le mot « Repos » apparaissait deux fois, une fois
  comme phase et une fois comme titre), un décompte plus petit, et à leur place
  la question « Comment était ce mouvement ? » avec quatre choix (très dur /
  dur / normal / facile). **Ne pas répondre ne change rien** : le repos continue
  de décompter, et cliquer un avis ne met jamais la séance en pause. L'avis
  reste en mémoire de la séance et revient sur l'écran de fin ; son écriture en
  base arrive avec la table de l'étape 3.
- **Le « petit chronomètre de pause »** : interprété comme le décompte du repos
  affiché en petit (58 px au lieu de 128). La pause manuelle (bouton Pause)
  garde, elle, le grand chiffre figé : une pause n'a pas de durée connue à
  l'avance, un compte à rebours n'y aurait pas de sens. À confirmer par Laurent
  s'il voyait autre chose.
- **Le dernier exercice n'a pas d'avis possible** : une séance finit sur un
  effort, sans repos derrière, donc la question ne s'affiche jamais pour lui. Et
  cliquer « Passer » saute le repos, donc saute aussi la question. À régler avec
  l'étape 3 : proposer le ressenti sur l'écran de fin pour l'exercice resté sans
  réponse.

## Journal d'avancement

| Date | Étape | Ce qui a été fait | Vérification |
|---|---|---|---|
| 05/12/2026 | — | Feuille de route créée, transposée au code réel | Lecture, aucun code touché |
| 05/12/2026 | 1 | Lecteur de séance livré : panneau, déroulé effort/repos, gros compte à rebours, images alternées, pause, passer, arrêt confirmé, Échap, bip 3-2-1, Wake Lock. Trois exercices écrits à la main, six images provisoires. | `node --check` OK, `tests/test_coach.py` 22 scénarios au vert, `tests/test_coanimm_agentique.py` 126 scénarios au vert, mesure Chromium : pas de défilement à 1280×720, 1366×768, 390×844 |
| 05/12/2026 | 1 | Retour de Laurent traité : au repos, plus d'image ni de nom (le doublon « Repos » disparaît), décompte en petit, et question « Comment était ce mouvement ? » (très dur / dur / normal / facile) qui ne bloque rien. L'avis revient dans le résumé de fin. | `tests/test_coach.py` 28 scénarios ; mesure Chromium : décompte qui continue pendant le clic (10 → 8), aucun défilement non plus en 390×844 |
| 05/12/2026 | 0 | Catalogue de 40 exercices (24 renforcement, 8 cardio, 8 souplesse) en français, sans matériel de sport : 5 avec une chaise, 2 au mur, 1 au balai, 1 à la bouteille. Script de téléchargement en double-clic, 80 photos, planche de contrôle. Le lecteur utilise désormais les vraies photos. | `tests/test_coach.py` 38 scénarios, `tests/test_coanimm_agentique.py` 126 scénarios, 80 images chargées et 0 cassée dans Chromium, `git check-ignore` confirme que les photos restent hors du dépôt |
| 05/12/2026 | 0 | Catalogue élargi de 40 à **80 exercices**, avec `muscles`, `muscles_secondaires` et `articulations` calculés depuis la source, plus un lexique qui traduit « genou », « dos », « ventre », « cuisse », « bras ». 35 exercices sollicitent le genou, dont 17 en renforcement. | `tests/test_coach.py` 41 scénarios ; 160 photos téléchargées, 0 erreur ; planche de contrôle régénérée |
| 05/12/2026 | 1 | Cinquième avis **« très facile »** ajouté (échelle symétrique : très facile, facile, normal, dur, très dur). Décision consignée sur la **progression** : ajustement au moment de composer la séance suivante, jamais pendant, par exercice, +5 s quand les trois derniers avis valent +3. | `node --check` OK, `tests/test_coach.py` 41 scénarios au vert |
| 05/12/2026 | 4 | **Module coach livré** : `modules/coach.py` (filtrage par type/zone/articulation/muscle/niveau, lexique, plan par défaut, validation stricte du plan du LLM, une seule relance, `ajuster_durees` pure), passerelle `composer_seance_coach` dans `core/hub.py`, route `POST /api/coach/plan`. Le bouton 🏋️ demande maintenant une **vraie** séance (20 min, renforcement) au lieu du plan en dur. | `tests/test_coach.py` 53 scénarios (13 nouveaux sur le module, sans réseau ni LLM) ; 20 min → 1200 s exactement, genou → 17 candidats |
| 05/12/2026 | — | **Rendu visuel** : Sora arrêté (26/04/2026, API 24/09/2026) donc pas de vidéo IA ; interpolation écartée ; fondu des deux positions porté à **0,45 s** ; pictogrammes SVG animés retenus pour la suite, par lots de cinq. | `tests/test_coach.py` 54 scénarios |
| 05/12/2026 | — | **Alignement par recadrage : mesuré puis rejeté.** 40 paires sur 80 ont un décalage net (2 % à 28 %), mais le contrôle visuel montre que les deux photos viennent de prises différentes : corriger **coupe le personnage**. Script et fichier supprimés. À la place, un **squat animé en SVG** (trois positions dessinées au même ancrage) sert de démonstration. | Mesure sur les 80 paires, contrôle visuel comparatif dans Chromium |
| 05/12/2026 | 2 | **Voix abandonnée** (décision de Laurent : « la mécanique est déjà très bonne »). Le lecteur reste muet : bip 3-2-1, bip de fin, annonces au lecteur d'écran. L'étape est conservée comme référence, rien à refaire si l'envie revient. | — |
| 05/12/2026 | — | **Pictogrammes en pause.** Anatomie du genou corrigée (il dépassait la pointe du pied : « pattes d'un chat »), mais les proportions restent imparfaites. Les photos avec le fondu de 0,45 s restent en place ; le fichier de démonstration est conservé. | 3 captures Chromium après correction |
| 05/12/2026 | — | **Brief d'animations rédigé** pour Laurent (il va le donner à ChatGPT) : `docs/brief_animations_coach.md`, 11 sections — contraintes techniques chiffrées, anatomie et proportions, ce qui a déjà échoué, les 80 exercices, ce qu'on attend, comment on jugera, et comment transmettre les fichiers. | Document relu, aucun code touché |
| 06/12/2026 | — | **Réponse à la proposition de ChatGPT** : `docs/coach_mannequin.md`, 9 sections. Architecture acceptée (squelette / moteur / définitions / rendu), **règle du genou retirée** (ChatGPT a raison : le genou peut dépasser la pointe du pied), trois points tempérés (esthétique = vrai risque, centre de masse en bonus, pas de 3D pour l'instant), conventions d'angles figées, méthode IK retenue, plan en 5 étapes **avec critère d'arrêt**. | Analyse seule, aucun code écrit |
| 06/12/2026 | — | **Maquette de ChatGPT mesurée** (`docs/squat_nimm.svg` + son JSON) : 1 923 caractères, XML valide, aucun script, `prefers-reduced-motion` géré, **pieds fixes au pixel** (x=151,71 / y=200 à tous les instants). Sept défauts relevés, dont le pied qui flotte 3 px au-dessus du sol et des signes d'angles incohérents entre le JSON et le SVG. **Le JSON et le SVG ne sont reliés par aucun code** : c'est une maquette, pas une fabrique. Décision : on part de cette maquette pour l'étape 1, et elle devient le test de référence du générateur. | Mesures dans Chromium (pied, sol, poids, XML) |
| 06/12/2026 | 1 | **Étape 1 du mannequin livrée** : `gabarit.json`, `cinematique.py` (FK + IK à deux segments), `rendu_svg.py`, `generer.py`, `demo.py`, `mouvements/squat.json`, et 15 scénarios de test. La géométrie retrouve la maquette de ChatGPT, les longueurs sont constantes, le pied ne bouge pas. | `tests/test_coach_mannequin.py` 15 scénarios au vert ; SVG 2 392 octets, XML valide, sans script |
| 06/12/2026 | 1 | **Reste à faire : le regard de Laurent** sur `frontend/coach_anim/demo_mannequin.html` — c'est le critère d'arrêt de l'étape 1 | — |
| 06/12/2026 | 2 | **Moteur d'équilibrage** (demande de Laurent : « la recherche de l'équilibre, pas la vérification ») : base d'appui selon les contacts réels du pied, zone préférentielle à 40 % de la base, score de stabilité, solveur qui avance le bassin (IK sur la jambe), et vérification sur **26 instants** du cycle. Le squat passe de 151,9 à **166,8** px de centre de masse, sans que le JSON soit retouché. | `tests/test_coach_mannequin.py` 27 scénarios ; 26 instants, 0 hors zone ; profondeur du squat conservée |
| 06/12/2026 | 5 | **Essai réel de Laurent : le flux du chat fonctionne.** « Il me fait une liste d'exercices, puis me demande si je suis ok pour la lancer. » Le modèle appelle bien l'outil, la séance est composée et l'accord est demandé avant la carte. **Point à confirmer** : le clic sur « C'est parti » et l'ouverture du lecteur. | Test terrain, profil de Laurent (après désactivation du mode local) |
| 06/12/2026 | — | **Document de fondations rédigé** (`docs/coach_fondations.md`, 445 lignes, 11 sections) après trois échanges avec ChatGPT : périmètre du projet, **cinq couches** à dépendance descendante (anatomie / contraintes / cinématique / intention / rendu), **ce que mesure un angle** (un seul vecteur de repos, pour que les bornes deviennent des amplitudes sourçables), modèle anatomique minimal (bassin, deux hanches, pied à deux segments avec orteils distincts, main, épaules à 44 px), **contraintes bloquantes** avec porte unique et non-écrasement d'un fichier valide, IK qui filtre **par contrainte** avant l'intention et la continuité, nombre d'images **calculé**, extensibilité 3D par les **transformations absolues**, critère de passage à la 3D **chiffré** (les pompes n'en sont pas un), habillage graphique **en parallèle** sur une pose statique, et ordre des chantiers. **Rien n'est codé** avant accord. Mesures faites au passage : le glissement d'un appui passe de **2,42 px** (2 images) à **0,09 px** (7 images) ; les épaules valent **30 px au lieu de ~44** (16 % de la stature). | Lecture seule : `git status` propre, aucune ligne de code touchée, scripts de mesure jetables supprimés |
| 06/12/2026 | 3 | **Brief d'analyse fabriqué pour un autre modèle** (`docs/brief_analyse_pompes.md`) : les six fichiers demandés par Laurent (squelette, IK, biomécanique, JSON des pompes, JSON du squat corrigé, générateur SVG), lus sur le disque, plus les mesures image par image et les questions à trancher. Le document est produit par `outils/coach/brief.py`, donc jamais périmé par rapport au code. **Trouvailles en le fabriquant** : pour une stature de 184 px, le **tronc est 12 px trop court** et le **bras 6 px trop court** (ratios anthropométriques usuels), et en position basse le **coude passe 5,1 px sous le sol** — ce n'est pas réglable par la pose, c'est la longueur du bras qui bloque. Captures de contrôle dans `docs/captures/` via le nouvel outil `captures.py`. | `python outils/coach/brief.py` → 67 177 octets ; `tests/test_coach_mannequin.py` 39 et `tests/test_coach.py` 64 scénarios au vert ; 4 captures Chromium vérifiées |
| 06/12/2026 | 3 | **Banc d'essai : les pompes livrées** (choix de Laurent : le test le plus dur d'abord, pour savoir tout de suite où le 2D s'arrête). Quatre manques comblés : le pied apprend à se **poser sur sa pointe** (`points_contact` + orientation de la racine propagée), les bornes articulaires passent à l'**amplitude anatomique réelle** (cheville −20/65°, genou +5°, dos −25°, justifié dans le gabarit), l'IK respecte le **sens de repos** de chaque segment (`ik_vers`, 180° d'écart entre un bras qui pend et un tibia qui monte), et `poses.py` fait du **bassin le paramètre du mouvement** avec **deux appuis fixes**. Un mouvement peut désormais déclarer `"mode": "appuis"` et ne contenir **aucun angle**. **Bug trouvé au passage** : le rapport du squat affichait une main 26 px trop bas et des orteils 11 px trop loin (`points[nom]` est déjà l'articulation distale) — le dessin était juste, le diagnostic mentait. | `tests/test_coach_mannequin.py` 40 scénarios (13 nouveaux), `tests/test_coach.py` 64 ; main atteinte à **0,00 px** sur 7 et 15 images ; squat inchangé (même empreinte) ; SVG pompes 3 278 octets, XML valide ; captures Chromium position haute et basse |
| 06/12/2026 | — | **Décisions de fondations arrêtées** au quatrième échange : repère unique mais convention **par articulation** (pas de signe de flexion universel), **poignet articulé** avec main rigide sans doigts, épaules 44 px et bassin 20 px entre les **centres articulaires** des hanches, budget de 4 sessions puis bilan, les 80 exercices comme objectif sans obligation (photos en repli), **trois variantes graphiques** comparées sur **la même pose et le même squelette**. Ajouts structurants : **l'enveloppe physique** (un rayon par segment) devient une couche à part entre le squelette et l'habillage — c'est elle qui aurait montré un bras traversant le sol, car la physique ignorait le volume ; les seuils 3D redeviennent des **indicateurs**, et faute de données de fréquence la décision 3D est **reportée après le journal** ; la règle de proportion vaut pour les ajouts de complexité, jamais pour les **contraintes universelles**. **Sept points restent ouverts**, dont un seul bloque le démarrage : le rayon d'encombrement du tronc. | `docs/coach_fondations.md` mis à jour (579 lignes) ; aucune ligne de code touchée |
| 06/12/2026 | — | **Chantier 0 livré : le moteur sait dire NON.** `outils/coach/contraintes.py` (nouveau) teste les **capsules** de l'enveloppe, pas les points : sol, bornes articulaires et appuis déclarés, sur **toute l'animation interpolée** (21 instants par intervalle). Le gabarit reçoit une section `enveloppe` avec **trois capsules pour le tronc** (bassin 12, taille 9, poitrine 15, chevauchement autorisé) et, pour le pied, une **semelle sans rayon** — la première version le modélisait comme un tube, et il s'enfonçait de **5,57 px** dès qu'il était incliné : c'est le vérificateur qui l'a trouvé, pas une relecture. `generer.py` passe par une **porte unique** (aucune écriture avant vérification) et `rendu_svg.py` écrit de façon **atomique** ; une **empreinte du modèle physique** est inscrite dans chaque SVG, et seuls les changements de longueur, de rayon, de borne ou de contact la font bouger — pas une couleur. **Un trou fermé au passage** : `demo.py` réécrivait les SVG animés sans passer par les contraintes, donc en contournant la porte. Résultat mesuré : **squat accepté** (0 violation), **pompes refusées** (bras et avant-bras, 12,57 px sous le sol à t=1.00), **l'ancien `pompes.svg` intact**. | `tests/test_coach_mannequin.py` **49 scénarios** (9 nouveaux, dont deux qui lancent le générateur en sous-processus et comparent les octets du fichier) ; `tests/test_coach.py` 64 ; `squat.svg` 2 422 octets avec son empreinte |
| 06/12/2026 | — | **Chantier 1 livré : les conventions articulaires.** Les bornes maison (`angle_min`/`angle_max`) sont remplacées par une **position neutre**, un **axe**, un **sens** et une **amplitude anatomique sourcée** `{min, max, source}`. Cinq articulations déclarées : cheville, genou, hanche, épaule, coude ; le genou et le coude fléchissent en sens opposés, d'où `sens = -1` pour l'un et `+1` pour l'autre. La conversion tient en une multiplication (`angle_anatomique = sens × angle_moteur`), et un test vérifie qu'une flexion de genou de 90° vaut bien −90 dans le moteur. **La cheville reste NON SOURCÉE, et c'est un résultat** : tant que la racine est le pied, l'angle du tibia dépend de l'orientation du pied (squat 24, pompes 51), et une amplitude clinique refuserait le squat validé. Les bornes historiques sont conservées, marquées « provisoire, non sourcée » dans le gabarit, à traiter avec le pied à deux segments. **Aucune position n'a bougé** : les valeurs du squat et des pompes ont été relevées avant la migration et sont vérifiées après au millième de pixel, par deux tests dédiés. Les trois tests de référence annoncés ne sont donc **pas** tombés. | `tests/test_coach_mannequin.py` **53 scénarios** (4 nouveaux) ; `tests/test_coach.py` 64 ; empreinte du modèle passée de `de12eb0cf469` à `fe49a06df072` ; squat régénéré à l'identique (2 422 octets) ; pompes toujours refusées |
| 06/12/2026 | — | **Étude de faisabilité : partir d'un modèle anatomique existant ?** Trois pistes examinées **fichiers en main**, pas sur README : OpenSim (`Models/Rajagopal`, deux `.osim` de 855 et 901 Ko), MyoSim et MS-Human-700. Verdict : **les trois convergent vers une seule source**, Rajagopal — MyoSim en est une conversion MuJoCo (« derived from Rajagopal », 29 ddl, 80 muscles, construite par du code), et MS-Human-700 est un modèle MuJoCo pour l'apprentissage par renforcement (4,6 Ko d'assemblage, joints `slide`, 700 muscles). **Piste B retenue par Laurent : extraire les données, pas le moteur.** `docs/coach_anatomie.md` (129 lignes) fige la source exacte, la convention (centres articulaires), les valeurs mesurées, les transformations et la licence. **Trois vérifications qui comptent** : les positions neutres valent 0 et correspondent au neutre anatomique ; **le fichier ne déclare aucun attribut `locked`/`clamped`**, donc ces bornes sont des **plages admissibles documentées, pas des butées imposées** ; et **le genou est un mécanisme** (une coordonnée pilote 3 rotations et 3 translations). **Mesures** : fémur 409,6 mm, tibia 400,0, humérus 286,3, avant-bras 235,8, bassin **154,5 mm entre centres articulaires**, épaules **340 mm**, hanche→épaule 531,5 ; total 75,337 kg. La cheville peut enfin être **sourcée** : −50/+50 (version 2023), et le squat à 24° passe. | Lecture seule : modèle téléchargé hors du dépôt puis **supprimé**, `git status` propre pendant toute l'étude ; document de décision seul ajouté |
| 06/12/2026 | — | **Chantier 2a livré : l'extracteur anatomique.** `outils/coach/importer_anatomie.py` (nouveau, hors ligne) lit le modèle de référence et affiche un rapport en **trois catégories** : `[EXTRUIT]` (lu tel quel), `[CALCULE]` (composé, fusionné, converti), `[ESTIME]` (choisi par nous, signalé comme tel). **Quatre erreurs d'extraction trouvées et corrigées dès le premier essai** : les frames étaient identifiées par leur ordre (d'où un « avant-bras » de 29,9 mm), les `UniversalJoint` étaient oubliés (les poignets sortaient de la chaîne, et le centre de masse se calculait sur 74,422 kg au lieu de 75,337), la longueur de l'avant-bras était confondue avec la distance entre l'ulna et le radius, et le point distal du test de signe était pris trop près de l'articulation. **Valeurs retenues** : fémur **409,6 mm**, tibia **400,1**, humérus **286,7**, avant-bras **252,5**, bassin **154,5 entre centres articulaires**, épaules **340,0**, hanche → épaule **541,1** (distance réelle, pas une somme de longueurs) ; **stature 1 706,5 mm**, **estimée** par C7 + 250 mm faute de marker au sommet, d'où un facteur unique de **0,107237 px/mm**. La **tête** (8 %, 6,027 kg) est séparée du torse avec **recalcul** du centre de masse restant : la vérification `masse × centre` donne un écart de **0,000000**, donc masse totale et centre global sont conservés. | L'outil tourne et produit un rapport complet ; modèle téléchargé **hors du dépôt** puis supprimé ; 117 tests toujours au vert |
| 06/12/2026 | — | **Chantier 2b livré : la planche statique du nouveau mannequin.** `outils/coach/planche.py` + **`VOIR_MANNEQUIN.bat`** (double-clic) : trois vues sans animation — nouveau de profil, nouveau de face, et l'ancien de profil **à la même hauteur de dessin** pour comparer les proportions. Centres articulaires en ambre, **masquables d'un bouton**. **Deux corrections d'analyse apportées par Laurent** : les « 531,5 mm » du tronc étaient la **somme des composantes verticales**, pas une longueur — la vraie somme des tronçons est **591,7 mm** et la distance directe 541,1 ; surtout, **une distance 3D n'est pas une longueur de segment en 2D** : le vecteur hanche-épaule contient **92,7 mm de décalage latéral**, et la valeur à retenir est la **projection sagittale de 533,1 mm (57,2 px)**. Le vocabulaire du bras est corrigé aussi : **épaule → poignet = 57,8 px**, la main n'étant pas mesurée. **Les signes sont désormais lus dans un repère commun** (composition des orientations des frames, ramenée au pelvis) : hanche, épaule et coude **avancent**, le dos **recule**, la cheville avance et monte ; le genou reste illisible par cette méthode car son mécanisme combine **3 rotations**, mais sa plage [0 ; +140] ne laisse qu'une direction possible. **Défauts connus de la planche, écrits** : habillage encore grossier, pieds presque joints de face (silhouette en « A »), poignet placé par estimation. | `python outils/coach/planche.py` → page + 3 SVG ; `VOIR_MANNEQUIN.bat` ; **aucun code du moteur touché**, 117 tests toujours verts |
| 06/12/2026 | — | **Vérification de l'extraction demandée par ChatGPT : trois erreurs trouvées.** (1) `chaine_neutre()` **additionnait** les translations sans composer les transformations — la translation n'était pas tournée par l'orientation du parent, et celle de la frame **enfant** n'était pas retirée. (2) `orientations()` ignorait la frame enfant. (3) **Les centres articulaires étaient confondus avec les origines des corps** : pour la hanche c'est pareil (frame à zéro), pour le genou non. **La preuve que c'est corrigé** : le fémur retrouve **exactement 409,6 mm**, sa valeur dans le fichier — un invariant. **Le symptôme était bien celui qu'il soupçonnait** : les chevilles étaient à **1,8 mm** l'une de l'autre ; après correction les **orteils sont à 109,8 mm** et les **acromions à 260,0 mm**. Valeurs corrigées : tibia 400,1 → **396,5**, hanche → cheville 809,7 → **806,1**, hauteur de cheville 51,8 → **55,4 mm**. **Trois défauts de la planche corrigés aussi** : la face utilisait les coordonnées de profil, les pieds n'étaient pas dessinés de face, et le bouton de masquage **ne pouvait pas** agir sur des SVG chargés en `<img>` — la page les inclut maintenant **en clair**, et un test Playwright confirme 3 groupes visibles puis 0. **Reste à contrôler** : markers `RASH`/`LASH` à 340 mm, sens du genou (mécanisme à 3 rotations), unités angulaires des frames. | `python outils/coach/importer_anatomie.py` ; `python outils/coach/planche.py` ; 117 tests inchangés et verts |
| 06/12/2026 | — | **Note de reprise à jour** en tête de ce fichier, à la demande de Laurent : ce qui est **livré et validé** (lecteur, chat, chantiers 0 et 1), ce qui est **livré sans jugement** (la planche 2b), les **trois choses à confirmer en 30 secondes** (le clic « C'est parti », le regard de Laurent sur la planche, la relecture de l'extracteur par ChatGPT), la suite dans l'ordre (relecture → 2c → habillage), les **décisions verrouillées** (piste B, convention de mesure, projection sagittale, convention du genou, séparation convention/physique) et les **huit pièges**, dont trois nouveaux : composer les transformations au lieu d'additionner, un centre articulaire est une frame et pas une origine de corps, et une donnée juste mal interprétée ressemble à une donnée fausse. | Document seul ; `git status` propre ; 117 tests inchangés |

