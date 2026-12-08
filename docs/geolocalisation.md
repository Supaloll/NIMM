# Géolocalisation — où on en est, où on repart

_Note de reprise du 08/12/2026. Le chantier A est **décidé**, rien n'est encore
codé. Aucune urgence : le test vraiment probant ne peut se faire qu'en
déplacement, et Laurent reste à Colmar une semaine de plus._

Documents liés : `ARCHITECTURE.md`, section « [EN COURS] Géolocalisation
mobile » (état au 09/09/2026) et `docs/BACKLOG.md`, entrée 8.

---

## 🎯 La demande de fond

NIMM doit savoir **qui** je suis, **où** je suis, et **quand** on est.

- **Qui** : déjà couvert — profils (`data/users.json`), identité du profil dans
  le prompt, mémoire durable par profil.
- **Quand** : déjà couvert, et calculé **côté serveur**, jamais deviné par le
  modèle. `core/hub.py:1214` injecte `[Contexte temporel : …]` avec le jour, la
  date et l'heure (`lundi 8 décembre 2026, 14h30`), plus une consigne explicite :
  « ne jamais les inférer ou les estimer ».
- **Où** : c'est le seul des trois qui reste fragile. C'est l'objet de cette
  note.

---

## ✅ Ce qui existe déjà, et qui marche

| Maillon | Emplacement | État |
|---|---|---|
| Acquisition GPS | `frontend/app.js:4119` `_getLocation()` | présent |
| GPS → ville | `main.py:7721` `GET /api/geoloc/reverse` (Nominatim, UA `NIMM/1.0`, cache 120 s) | présent |
| Transmission | `location` accepté par `ChatRequest` (`main.py:453`), transmis lignes 580 (flux) et 756 (non flux) | présent |
| Injection prompt | `core/hub.py:1231-1233`, bloc `[Position actuelle : …]` | présent |
| Raccord au prompt | `core/hub.py:5622` et `6014` passent `location=` | présent |

**Preuve que ça a déjà fonctionné** — `nimm.log`, ligne 342 :

```
100.83.216.103:0 - "GET /api/geoloc/reverse?lat=48.0806455&lon=7.361351 HTTP/1.1" 200 OK
[PERF] moderation: 0.00s
[PERF] settings: 0.02s
```

L'adresse `100.83.216.103` est celle du téléphone via Tailscale, et la requête
est immédiatement suivie du traitement du message. Nominatim a ensuite été
interrogé directement avec ces coordonnées : `commune = Colmar`,
`county = Haut-Rhin`, `state = Grand Est`. La chaîne complète fonctionne donc.

---

## 🧐 Les trois défauts de l'embryon

Tous les trois sont dans `_getLocation()` et dans son appel.

1. **Le délai est trop court.** `{timeout: 3000, maximumAge: 30000}`. Un GPS
   froid demande 5 à 20 secondes. Au-delà de 3 s le navigateur appelle le
   rappel d'erreur, et le code fait `resolve(null)` : le message part **sans**
   position, sans le dire.
2. **Rien n'est mémorisé.** Aucun cache de la dernière position connue. Un
   échec ponctuel efface donc toute information, et il faut une acquisition
   fraîche à *chaque* message.
3. **Ça bloque l'envoi.** `frontend/app.js:4161` fait
   `const _location = await _getLocation();` **avant** le `fetch` de 4164.
   Résultat : jusqu'à 3 secondes ajoutées à chaque message sur le téléphone,
   pour une information qui, en cas d'échec, ne sert à rien.

Conséquence d'usage, la plus grave : **aucune visibilité**. Rien n'indique si
NIMM dispose d'une position, et à Colmar sa réponse est indiscernable d'un
souvenir — d'où l'impression tenace de panne.

---

## ❌ Doute levé : « la position pourrait être celle du PC »

Réponse : **non**, et c'est vérifiable de quatre façons.

1. `_getLocation()` s'exécute dans le navigateur **du client**. Le serveur ne
   possède aucun chemin de code qui demande une position à son propre système :
   `location` ne peut venir que du corps de la requête (`main.py:453`), et la
   route `geoloc_reverse` ne fait que convertir des coordonnées **déjà reçues**.
2. Sur le PC, la géolocalisation est **interdite par conception** :
   `main.py:324-327` envoie `Permissions-Policy: geolocation=()` quand l'hôte
   est `localhost`. Le PC ne peut donc pas produire de position, même s'il le
   voulait.
3. Le journal montre l'appel venant de `100.83.216.103` (IP Tailscale du
   téléphone), et non de `127.0.0.1`.
4. Les coordonnées `48.0806 / 7.3614` sont celles du téléphone à Colmar.

Autrement dit : si NIMM lit un jour une position, elle vient forcément du
téléphone. Le PC ne peut pas « prêter » sa position.

## ❌ Doute levé : « il me dit toujours Colmar, c'est en dur »

Réponse : **oui pour la source, non pour un champ en dur.** Colmar ne vient pas
d'un réglage « ville », il vient de la **mémoire durable**.

Vérifié le 08/12/2026 en lecture seule (`mode=ro`, aucune écriture ; cinq bases
de profil trouvées, dont `nimm_laurent.db`, 10,3 Mo) :

- `data/users.json` et `data/nimm_global.json` : **aucune** occurrence de
  « Colmar » → aucun champ de ville codé en dur.
- `nimm_laurent.db`, table `memory` : « tient un stand de body pour bébés au
  marché de Colmar », « Selarl au capital de 8000€ RCS Colmar »,
  « club Colmar Judo ».
- `nimm_laurent.db`, table `settings` : situation enregistrée le 02/12/2026 —
  `{"text": "Chez le kiné avec Maya, Colmar", "saved_at": "2026-12-02T17:51:27"}`.
- Également présents dans `carnet`, `interets`, `messages`, `bibliotheque`.

C'est donc la mémoire qui répond, et la consigne du prompt
(« utilise-la directement, sans la nommer ») l'y encourage. **À Colmar,
position réelle et mémoire donnent la même phrase : le test n'est pas
discriminant.** C'est exactement ce que la note du 09/09/2026 annonçait.

**Le vrai remède est donc double** : rendre la mesure *visible* (badge) et lui
donner un *âge* que la mémoire ne peut pas produire — voir l'étape 3 du
chantier.

---

## 🛰️ La piste FLP : ce qu'elle donne, et sa limite

FLP (`FusedLocationProviderClient`) mutualise GPS, Wi-Fi, réseau mobile et
capteurs, côté **Google Play Services**. Laurent en a retenu trois mécanismes.

| Idée (FLP, natif Android) | Équivalent navigateur | Verdict |
|---|---|---|
| `getLastLocation()` — position déjà calculée, sans acquisition | `getCurrentPosition` avec `maximumAge` grand : on accepte le cache | faisable |
| `getCurrentLocation()` — réutilise une position récente, sinon en calcule une | `getCurrentPosition` avec `maximumAge` moyen et `timeout` réaliste | faisable |
| `PRIORITY_PASSIVE` — recevoir les positions calculées pour d'autres applis | aucun équivalent web | **impossible depuis une PWA** |

Trois points d'honnêteté, à ne pas perdre :

1. **FLP est une API native Android** (SDK des Play Services, Kotlin/Java). Une
   page web ne peut pas l'appeler. Ce n'est pas un réglage à trouver : c'est une
   frontière de plateforme.
2. **Mais l'idée est bonne un étage plus bas** : le `navigator.geolocation` du
   navigateur **est déjà** alimenté par FLP sous Android. La mutualisation
   souhaitée, NIMM en profite donc déjà, gratuitement.
3. **Le passif n'existe pas sur le web.** `maximumAge` permet d'*accepter* une
   position en cache, jamais d'*interdire* une acquisition. Et `watchPosition`
   est un abonnement **actif** (radio GPS maintenue chaude) : c'est précisément
   le gourmand en batterie à éviter, il est donc écarté.

---

## 🧩 Chantier A — décision retenue : « position opportuniste »

Principe : NIMM ne demande **jamais** au téléphone une acquisition pour pouvoir
répondre. Il travaille sur une position **déjà connue**, et l'entretient en
arrière-plan tant que l'interface est active. C'est la traduction exacte de la
logique FLP dans ce qu'une PWA sait faire.

Quatre étages :

1. **Cache local** `nimm-position` = `{ville, lat, lon, ts}` (convention
   `localStorage` du projet : préfixe `nimm-`).
2. **À chaque message : zéro attente.** On joint la dernière position connue
   *avec son âge* — `Colmar, Haut-Rhin (mesurée il y a 12 min)`.
3. **Rafraîchissement périodique, piloté par l'activité** (idée de Laurent du
   08/12) : toutes les 10 minutes tant qu'il interagit, arrêt après 30 minutes
   sans interaction. Acquisition `{enableHighAccuracy: false,
   maximumAge: 600000, timeout: 20000}` — une position réseau/Wi-Fi suffit pour
   nommer une ville, et elle coûte bien moins cher qu'un point GPS.
4. **Acquisition franche sur demande seulement** : bouton « Ma position », avec
   indicateur visible. C'est le seul cas où l'on paie le coût complet.

### Découpage en étapes (une par une, l'appli reste utilisable)

**Étape 1 — cache + envoi non bloquant** (`frontend/app.js` seul)

- `_positionConnue()` : lecture pure du cache, 0 ms.
- `_rafraichirPosition()` : remplace `_getLocation()` ; `maximumAge: 600000`,
  `timeout: 20000`, `enableHighAccuracy: false`. En cas d'échec ou de refus,
  **on ne remplace pas le cache** : l'ancienne valeur survit.
- `_triggerStream()` : plus de `await` bloquant ; joint `_positionConnue()` et
  son âge au corps de la requête.

**Étape 2 — rafraîchissement piloté par l'activité** (`frontend/app.js` seul)

- `_demarrerSuiviPosition()` : `setInterval` de 10 min.
- Démarrage au premier message de la session (déclenché depuis
  `_triggerStream`), pas à l'ouverture de la page : rien ne tourne pour rien.
- Arrêt après 30 min sans interaction (compteur remis à zéro par chaque envoi).
- Pause sur `document.hidden`, reprise sur `visibilitychange` → visible (les
  minuteurs sont gelés de toute façon quand l'app passe en arrière-plan).
- **Jamais** `watchPosition`.

**Étape 3 — visibilité** (`frontend/index.html`, `app.js`, `styles.css`)

- Bouton « Ma position » : acquisition fraîche, `timeout: 20000`, indicateur
  pendant l'attente, et message clair en cas de refus de permission.
- Badge `Colmar · il y a 3 min` (précédé d'un repère de position) : c'est ce qui
  permet **enfin** de distinguer une mesure d'un souvenir.
- L'âge voyage **dans la chaîne `location`** envoyée au serveur. Conséquence
  importante : **aucune modification de `core/hub.py`**, donc pas de niveau 3.
  Le prompt affichera `[Position actuelle : Colmar, Haut-Rhin (mesurée il y a
  3 min). …]`, ce qui suffit au modèle.

**Étape 4 (option) — arrondi des coordonnées** (`main.py`, `geoloc_reverse`)

- Arrondir à deux décimales (environ 1 km) avant d'interroger Nominatim : même
  ville, moins de données personnelles confiées à un tiers. Fonction pure
  `_arrondir_coords()`, donc testable hors ligne.

**Étape 5 — clôture**

- Cache-busting de `index.html` : le téléphone garde l'ancien `app.js`, c'est
  déjà arrivé le 09/09/2026.
- Une ligne au Changelog d'`ARCHITECTURE.md`, et la ligne « [EN COURS] » de la
  section géolocalisation mise à jour.
- Relance des tests existants. **Aucun test ne couvre la géolocalisation
  aujourd'hui** (vérifié : pas de `tests/*geo*`), et il n'existe pas de banc
  d'essai JavaScript : la vérification passe par l'usage et par `nimm.log`.

### Réglages proposés (à valider)

| Réglage | Valeur proposée |
|---|---|
| Fraîcheur considérée comme « récente » | 10 min |
| Fréquence de rafraîchissement | 10 min |
| Arrêt du suivi sans interaction | 30 min |
| Délai maximal d'une acquisition | 20 s |
| Précision haute (GPS) | non (position réseau/Wi-Fi suffisante) |

---

## 🧪 Comment vérifier

**Tout de suite, sans bouger de Colmar** (le test le plus utile demain) :

1. Un message part **instantanément** — plus d'attente de 3 s avant l'envoi.
2. Le badge affiche la commune **et son âge**.
3. Couper la permission de localisation, puis envoyer un message : il part
   toujours, avec l'ancienne position et son âge. C'est le cache qui travaille.
4. `nimm.log` montre `GET /api/geoloc/reverse` au moment du rafraîchissement,
   et **pas** à chaque message.

**Au déplacement** (seul test vraiment probant) : hors de Colmar, la commune
change.

**Piège connu** : la PWA standalone garde l'ancien `app.js` en cache. Fermer et
rouvrir l'app après chaque changement de cache-busting, sinon on croit à un
échec.

---

## ⚠️ Limites assumées

- **Pas de passif** : `PRIORITY_PASSIVE` n'existe pas sur le web, `watchPosition`
  est écarté (batterie).
- **Page endormie = pas de rafraîchissement.** La position est « celle de la
  dernière fois que NIMM était ouvert ». C'est cohérent avec la demande (suivre
  l'activité), mais il faut le savoir.
- **Fenêtre d'activité** : 30 min après le dernier message, NIMM cesse de suivre.
- **Nominatim reçoit les coordonnées** (arrondies si l'étape 4 est faite). Seule
  la **ville** part ensuite au modèle, jamais les coordonnées.
- **Vrai passif en arrière-plan** : exigerait une application Android native ou
  Tasker + AutoLocation qui poste vers NIMM. Projet séparé, non engagé —
  « possible, mais pas ce soir ».

---

## 🤔 Questions à trancher demain

1. Fréquence de rafraîchissement : 10 min convient-il, ou 5 min ?
2. Arrêt après 30 min sans interaction : bon seuil ?
3. Badge visible en permanence, ou seulement dans un menu ?
4. Fait-on l'arrondi des coordonnées (étape 4), ou garde-t-on la précision brute ?
5. Au retour au premier plan (`visibilitychange`), rafraîchit-on tout de suite,
   ou seulement au message suivant ?

---

## 📝 Ligne de Changelog prête pour le commit

À coller en tête du tableau « ## Changelog (sessions récentes) »
d'`ARCHITECTURE.md` au moment du commit du chantier A :

> | 09/12/2026 (géolocalisation opportuniste) | **La position venait de la mémoire, pas d'une mesure : NIMM reçoit désormais une position datée, sans jamais bloquer l'envoi.** Diagnostic du 08/12/2026 : la chaîne existait et fonctionnait (`nimm.log` montre `GET /api/geoloc/reverse` venant du téléphone, `200 OK`, Nominatim rendant `Colmar, Haut-Rhin, Grand Est`), mais trois défauts la rendaient invisible à l'usage : `timeout: 3000` trop court pour un GPS froid, aucun cache de la dernière position, et un `await _getLocation()` placé **avant** le `fetch` du message, qui ajoutait jusqu'à 3 s d'attente pour rien. Cause de l'illusion : à Colmar, la mémoire durable contient déjà la ville (`memory`, `settings`, `carnet`) — position réelle et souvenir donnent la même phrase, aucun test n'était discriminant. `frontend/app.js` : cache `nimm-position` (`{ville, lat, lon, ts}`), `_positionConnue()` en lecture pure, `_rafraichirPosition()` (`maximumAge: 600000`, `timeout: 20000`, `enableHighAccuracy: false`), plus d'attente avant l'envoi ; `_demarrerSuiviPosition()` rafraîchit toutes les 10 min tant que Laurent interagit et s'arrête après 30 min sans interaction. L'âge de la mesure voyage **dans la chaîne `location`** — aucune modification de `core/hub.py`. Bouton de rafraîchissement et badge `Colmar · il y a 3 min`. Limites assumées : pas de passif (`PRIORITY_PASSIVE` n'existe pas sur le web), `watchPosition` écarté pour la batterie, page endormie = pas de rafraîchissement. |



