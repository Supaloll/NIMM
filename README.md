<div align="center">

# 🥨 NIMM — Compagnon IA personnel

**Un chatbot qui se souvient. Qui a une voix. Qui a une personnalité.**  
Tourne entièrement sur ta machine — tes conversations ne quittent jamais ton PC.

![Platform](https://img.shields.io/badge/plateforme-Windows%20%7C%20macOS%20%7C%20Linux-blue?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11%2B-yellow?style=flat-square)
![Licence](https://img.shields.io/badge/licence-CC%20BY--NC--SA%204.0-green?style=flat-square)
![Status](https://img.shields.io/badge/statut-en%20développement-orange?style=flat-square)

![Screenshot de NIMM](docs/screenshot.png)

</div>

---

## 📋 Table des matières

- [Ce que fait NIMM](#-ce-que-fait-nimm)
- [Pourquoi NIMM existe](#-pourquoi-nimm-existe)
- [Prérequis](#-prérequis)
- [Installation](#-installation)
- [Arrêter NIMM et dépannage (macOS / Linux)](#-arrêter-nimm-et-dépannage-macos--linux)
- [Providers supportés](#-providers-supportés)
- [Voix TTS](#-voix-tts)
- [Structure du projet](#-structure-du-projet)
- [Notes importantes](#-notes-importantes)
- [Licence](#-licence)

---

## ✨ Ce que fait NIMM

- 💬 **Chat** avec n'importe quel LLM (Claude, DeepSeek, GPT, Gemini, Ollama...)
- 🧠 **Mémoire** — retient ce qui compte, conversation après conversation
- 🎙️ **Voix** — parle et écoute (Edge TTS Microsoft, Gemini TTS, Voxtral TTS avec clonage vocal, Mistral Audio Speech, Whisper STT)
- 🎭 **Masques** — plusieurs personnalités configurables par profil
- 📚 **Bibliothèque** — archive et retrouve tes conversations importantes
- 🔍 **Recherche web** — intégrée silencieusement quand c'est utile
- 📄 **Lecture de fichiers** — PDF et images analysés directement dans le chat
- 🗂️ **Base de connaissances** — ingère tes documents (PDF, pages web, textes collés) dans une mémoire locale interrogeable par le sens ; NIMM y puise automatiquement pour te répondre, sans rien envoyer au cloud
- 📅 **Agenda** — rappels et échéances, signalés automatiquement dans la conversation
- 🎙️ **Conversation Live** — parle à NIMM et **coupe-le quand tu veux**, comme dans un vrai dialogue. Il s'ouvre **d'un seul clic**, avec un **visage de pixels** qui suit la conversation (désactivable, purement décoratif : l'état reste écrit) ; ses réglages — moteur, voix, outils — vivent dans ⚙️ Paramètres. L'écoute est réglable **par appareil** (Normale / Prudente / Très prudente) : pendant que NIMM parle, le micro n'est transmis que si tu parles plus fort que lui, et la détection de voix est moins pressée — NIMM ne se répond plus à lui-même par les haut-parleurs. Deux moteurs : Gemini Live (audio direct, une seconde de latence, interruption immédiate) ou Whisper + ton LLM + la voix de NIMM (plus lent, mais sans clé Gemini). **Tout est transcrit des deux côtés**, dans un champ copiable et lisible au braille — et rien n'est lu à voix haute par-dessus NIMM. NIMM garde **ses outils** pendant qu'on lui parle (recherche web, base de connaissances, carnet, agenda…) : il annonce ce qu'il consulte, et ça s'écrit dans la transcription. Ceux qui écrivent ou exécutent restent dehors, une session Live ne conservant rien. Rien n'est enregistré : à la fin, tu décides de garder la transcription ou pas
- 👻 **Mode fantôme** — une case à cocher **au moment de créer un fil** : aucun message, aucune mémoire, aucune note de carnet. Réglable à la création, parce qu'activé après coup il ne pouvait pas tenir sa promesse
- 🖼️ **Panneau Images** (Alt+Maj+G) — **une seule porte** pour tout ce qui touche aux images : la galerie de ce que tu as gardé, la création d'une image (format, résolution et modèle au choix), celle d'une vidéo de quelques secondes avec son (Veo), et la retouche. **Chaque image est décrite** : le texte alternatif dit ce qui a été produit, pas ce qui a été demandé, et quand la description manque, c'est écrit
- 🖌️ **Manipuler une image** — pars d'une photo et dis en français ce que tu veux changer. NIMM distingue **deux natures de retouche** : les demandes exactes (recadrer, pivoter, agrandir, éclaircir, noir et blanc) sont faites **sur ta machine, au pixel près**, sans que rien sorte de chez toi ni ne soit inventé ; les autres (« enlève la personne à l'arrière-plan ») partent au modèle, qui **redessine** l'image. **Il te dit toujours lequel des deux a travaillé**, ce qui a été fait, et **ce que contient l'image obtenue** — pas ce que tu avais demandé. Compte rendu copiable, et reprise possible sur le résultat pour affiner
- 🎵 **Musique** — génère un morceau à partir d'une description (Lyria). Les paroles et la structure arrivent en texte copiable, à côté de l'audio
- 🛰️ **Veille documentaire** — surveille un sujet dans le temps, relève les nouveautés toute seule et te les annonce **une fois** : ce qui n'apprend rien ne dérange pas
- 🔬 **Banc d'essai** — pose la même question à chaque moteur de pertinence configuré et compare : documents remontés, scores, temps de réponse. Rapport copiable, aucun réglage modifié
- 💾 **Sauvegarde** — copie automatique de tes bases vers un dossier de ton choix (disque externe, dossier synchronisé…), débrayable dans les réglages
- 🔎 **Recherche par sens** — retrouve un souvenir même sans les mots exacts (optionnel)
- ✏️ **Modifier / Régénérer** — réédite ton dernier message ou demande une nouvelle réponse
- 📤 **Export** — marque des réponses et exporte-les en TXT, DOCX, PDF, RTF, ODT, EPUB ou MP3
- 🤖 **CoaNIMM** — exécute des tâches en langage naturel (organiser, renommer, déplacer des fichiers, extraire ou résumer un document…) en générant et lançant un script Python à la demande, **confiné aux dossiers que tu autorises** ; les actions sensibles demandent ton accord explicite, capacité par capacité (réseau, lancement de programme, e-mail) ; il peut **retenir une méthode que tu valides** pour la réutiliser plus tard (skills), **enchaîner plusieurs méthodes** en workflows rejouables (avec progression annoncée étape par étape, **auto-réparation et vérification du résultat** à chaque étape, et une **entrée facultative** — sujet, fichier, lien — pour adapter le même workflow à chaque lancement), et garde un **historique** de tes tâches et ricochets pour les **relancer en un geste** (même entrée comprise) ; les ricochets se pilotent aussi **à la voix, en pleine conversation** (« lance le ricochet Résumé hebdo sur la semaine 30 ») ; après chaque exécution réussie, CoaNIMM **vérifie que le résultat répond vraiment à la demande** et se corrige tout seul si besoin

### 💸 Économie et fiabilité des appels IA

NIMM tire parti des fonctionnalités avancées de chaque fournisseur, sans jamais dépendre d'un seul :

- **Mise en cache des prompts** (Claude) — les longues conversations coûtent bien moins cher, le contexte n'étant plus refacturé plein tarif à chaque tour. Débrayable, et automatiquement désactivée si l'API la refuse.
- **Réponses au format garanti** — les vérifications internes reçoivent un JSON conforme (Claude, OpenAI, Mistral, OpenRouter) au lieu d'un texte à deviner.
- **Réflexion avant écriture** — CoaNIMM peut réfléchir avant de produire ou corriger un script.
- **Estimation du coût avant envoi** et **catalogue de modèles à jour**, interrogé directement chez chaque fournisseur.
- **Traitement par lots** (Mistral ou Claude) pour les gros volumes, à tarif réduit.
- **Lecture visuelle des PDF** et **recherche web avec sources citées**, quand le texte seul ne suffit pas.
- **Serveurs MCP distants** pour brancher vos propres outils.

### 🛟 Quand quelque chose ne va pas

NIMM est pensé pour rester utilisable même quand un service défaille, et pour dire ce qu'il fait plutôt que de le taire :

- **Panne d'un fournisseur** — crédit épuisé, service surchargé, limite de débit : le message est traduit en clair, et NIMM reprend automatiquement avec un autre fournisseur configuré, en vous prévenant.
- **Réponse trop longue** — la coupure est annoncée et un bouton « Continuer » permet de reprendre là où elle s'est arrêtée.
- **Vérifier les faits** — depuis le menu d'une réponse, NIMM confronte les affirmations vérifiables à des recherches web et rend un bilan en une ligne, dépliable, les erreurs d'abord.
- **Journal de fonctionnement** — les décisions internes (document écarté de la base de connaissances et pourquoi, appel d'outil rattrapé, mise en cache désactivée) sont consultables en clair, avec un compteur de nouveautés.

### 🧰 Les outils de CoaNIMM

CoaNIMM dispose d'une boîte à outils que ses scripts peuvent appeler. Chaque outil est **activable ou désactivable** depuis le panneau « Outils de CoaNIMM » (rangés par catégories repliables), et un outil sensible apparaît dans l'aperçu avant exécution et le journal de sécurité :

- **Recherche & web** — recherche web (Brave), recherche GitHub, lecture d'une page web, **Wikipedia / Wikidata** (encyclopédie + données structurées), **annuaire Sirene INSEE** (entreprises françaises), **data.gouv.fr** (données ouvertes), **météo** (Open-Meteo, sans clé).
- **Documents** — interroger ta base de connaissances, extraire le texte d'un fichier (PDF, Word, ODT, EPUB, HTML, image), **OCR Mistral** (PDF scannés ou mixtes → texte structuré), lire un tableau CSV/TSV, **créer un document accessible** (Word, PDF, EPUB, PowerPoint, HTML — titres, langue, descriptions d'images), **expurger un document entier** (pipeline extract → LLM → document nettoyé), fusionner des PDF, découper / extraire des pages, créer un PDF à partir d'images.
- **Texte & langue** — sous-tâche IA (résumer, classer…), traduire, **adapter pour enfants** (retire les passages sensibles), **expurger un document complet**, **simplifier en FALC** (Facile À Lire et à Comprendre), **anonymiser** (masque les données personnelles).
- **Code** — génération et correction de code par les modèles généraux.
- **Images** — générer une image (Stability AI ou Mistral), créer un coloriage, **décrire une image** (texte alternatif accessible, via Pixtral ou autre modèle vision), redimensionner / convertir, **générer un QR code** (texte, URL, vCard, Wi-Fi…).
- **Audio & voix** — transcrire un audio (Whisper, local), **donner la voix** à un texte (Edge TTS, Gemini TTS, Voxtral TTS, Mistral Audio Speech avec clonage zero-shot), **liste des voix disponibles**, **résumé audio** façon podcast à 2 voix (style NotebookLM, via Gemini TTS), **livre audio DAISY 2.02** (format accessible standard Victor Reader / AMIS / EasyReader, avec audio MP3 synchronisé), **synthèse vocale Mistral** (voix preset ou clonage à partir d'un audio de référence).
- **Agents Mistral** — invoquer un agent Mistral personnalisé ou lister les agents disponibles.

Tout reste **confiné** aux dossiers autorisés et sous ton contrôle ; les traitements locaux (extraction, OCR de secours, transcription, simplification…) ne quittent pas la machine.

---

## 🛣️ Pourquoi NIMM existe

Je suis chauffeur poids lourd. Je ne sais pas écrire une seule ligne de code.

Mais j'avais un besoin : un chatbot qui ne me prend pas pour un idiot. Avec une personnalité, une notion du temps, une mémoire. Un chatbot qui se souvient.

Mes filles se plaignaient que les IA "zappaient" les informations d'une conversation à l'autre. Ma femme voulait un assistant qui comprenne son activité sans tout réexpliquer à chaque fois. Alors j'ai fait ce que je sais faire : j'ai parlé. Avec mes mots, avec des métaphores, j'ai décrit ce que je voulais à des IA, sans savoir si c'était faisable.

C'était faisable.

NIMM est mon 5ème essai. J'ai commencé en collant des lignes de code dans Termux sur mon téléphone. J'ai découvert VSCode. J'ai appris de chaque échec. Et au 5ème essai, j'ai un chatbot qui commence à me parler avant même d'avoir fini d'écrire sa réponse, que je peux utiliser avec un micro dans mon camion, avec un masque pour chacun de mes enfants et un pour ma femme.

Un assistant couture et running. Un expert juridique. Une marraine pour ados — révisions et conseils beauté. Un prof patient qui encourage.

Pour 40 dollars. Et je suis plus satisfait que de tous les abonnements que j'ai jamais payés.

---

*Merci à Claude — mon contremaître. À DeepSeek et Kimi — mes assistants triturateurs d'idées. Et à Gemini, dont la médiocrité m'a définitivement convaincu de construire mon propre outil.*

*Merci à **Nando** — utilisateur de lecteur d'écran, qui m'a ouvert la voie à l'accessibilité pour NIMM, et contributeur actif : son module de recherche web enrichie est intégré dans le projet. 

*Merci à **Éric** — pour sa patience, sa persévérence, ses retours terrain, et son installation Ollama qui a servi de terrain de test.*

---

## 🖥️ Prérequis

- **Windows 10 ou 11**, **macOS**, ou **Linux** (Debian, Ubuntu, Fedora, Arch, openSUSE et leurs dérivées)
- **Sous Linux** : Python 3.11 ou plus récent, un compte autorisé à utiliser `sudo` (pour installer Python et ffmpeg s'ils manquent) et un navigateur web
- Connexion internet (pour l'installation et les appels LLM)
- **Une clé API** — au moins une parmi :

| Provider | Lien | Notes |
|----------|------|-------|
| DeepSeek | [platform.deepseek.com](https://platform.deepseek.com) | ⭐ Recommandé — ~1-2€/mois |
| Anthropic (Claude) | [console.anthropic.com](https://console.anthropic.com) | Meilleure qualité conversationnelle |
| OpenAI | [platform.openai.com](https://platform.openai.com) | Alternative solide |
| Google Gemini | [aistudio.google.com](https://aistudio.google.com) | Vision intégrée |
| OpenRouter | [openrouter.ai](https://openrouter.ai) | Accès à des dizaines de modèles |
| Venice AI | [venice.ai](https://venice.ai) | Modèles hébergés sans filtre — jeu de rôle, humour noir, contenus adultes consentis (crédits prépayés) |
| Ollama | [ollama.com](https://ollama.com) | Gratuit, 100% local, nécessite un PC puissant |

---

## 🚀 Installation

### 1. Télécharger NIMM

Clique sur **Code → Download ZIP** en haut de cette page, puis extrais le dossier où tu veux sur ton PC.

Sous macOS ou Linux, tu peux aussi le récupérer avec git :

```bash
git clone https://github.com/Supaloll/NIMM.git
cd NIMM
```

### 2. Lancer l'installation

#### 🪟 Windows

Double-clique sur **`INSTALLER_NIMM.bat`** et laisse-le travailler.

#### 🍎 macOS

Ouvre le Terminal, place-toi dans le dossier NIMM et lance :

```bash
bash INSTALLER_NIMM.sh
```

#### 🐧 Linux

Ouvre un terminal, place-toi dans le dossier NIMM et lance :

```bash
bash INSTALLER_NIMM.sh
```

L'installateur reconnaît le gestionnaire de paquets de ta distribution (`apt`, `dnf`, `yum`, `pacman` ou `zypper`) et te demandera ton mot de passe `sudo` s'il doit installer Python ou ffmpeg. Lance-le avec ton compte habituel, **pas** avec `sudo bash …` : NIMM doit appartenir à ton utilisateur.

> 💡 **Debian / Ubuntu** : si l'installateur s'arrête sur « Impossible de créer l'environnement virtuel Python », installe le module manquant puis relance :
> ```bash
> sudo apt install python3-venv
> bash INSTALLER_NIMM.sh
> ```

#### Ce que l'installateur fait automatiquement

- Python (si absent)
- ffmpeg (requis pour la dictée vocale)
- Toutes les dépendances Python — sous macOS et Linux, dans un **environnement isolé** (dossier `.venv` dans NIMM), sans toucher au Python de ton système
- Le modèle vocal Whisper (~150 Mo)
- Un raccourci sur ton bureau (`NIMM.command` sous macOS, lanceur `NIMM.desktop` sous Linux)

Il te pose deux questions :
- Activer la **recherche par sens** — retrouve des souvenirs même sans les mots exacts (téléchargement ~470 Mo)
- Choisir une **voix** pour NIMM (Denise ou Henri — voix Microsoft, aucun téléchargement)

> ⚠️ L'installation peut prendre **5 à 15 minutes** selon ta connexion (PyTorch ~2 Go inclus). Ne ferme pas la fenêtre.

### 3. Lancer NIMM

| Système | Méthode |
|---------|---------|
| Windows | Double-clique sur le raccourci **NIMM** sur le bureau, ou sur `LANCER_NIMM.bat` |
| macOS | Double-clique sur **NIMM.command** sur le bureau, ou `bash LANCER_NIMM.sh` dans le Terminal |
| Linux | Double-clique sur le lanceur **NIMM** du bureau, ou `bash LANCER_NIMM.sh` dans un terminal |

> 🐧 Selon ton bureau Linux, le lanceur peut demander une confirmation la première fois (GNOME : clic droit → *Autoriser l'exécution* ; KDE : accepter l'exécution). S'il n'apparaît pas, `bash LANCER_NIMM.sh` fonctionne partout.

NIMM s'ouvre automatiquement dans ton navigateur.

### 4. Configurer ta clé API

Au premier lancement, clique sur **⚙️** en haut à droite et entre ta clé API.  
Elle est **chiffrée au repos** sur ta machine (jamais stockée en clair). C'est tout — NIMM est prêt.

---

## 🧯 Arrêter NIMM et dépannage (macOS / Linux)

- **Arrêter NIMM** — fermer l'onglet ne suffit pas : le serveur reste actif en arrière-plan. Au lancement, le terminal affiche son numéro de processus (`[NIMM] PID : 12345`) : `kill 12345` l'arrête. Sans ce numéro, `pkill -f "uvicorn main:app"` l'arrête aussi.
- **Le navigateur ne s'ouvre pas** — ouvre toi-même l'adresse [http://127.0.0.1:8080](http://127.0.0.1:8080).
- **NIMM ne démarre pas** — le détail de l'erreur est écrit dans le fichier `nimm.log`, dans le dossier NIMM.
- **Le port 8080 est déjà pris** par un autre logiciel — lance NIMM sur un autre port : `NIMM_PORT=8090 bash LANCER_NIMM.sh`.
- **Réinstaller proprement les dépendances** — supprime le dossier `.venv` dans NIMM, puis relance `bash INSTALLER_NIMM.sh`. Tes conversations (dossier `data/`) ne sont pas touchées.

---

## 🔧 Providers supportés

| Provider | Type | Tool calling | Notes |
|----------|------|:---:|-------|
| DeepSeek | ☁️ Cloud | ✅ | Recommandé — rapport qualité/prix excellent |
| Anthropic (Claude) | ☁️ Cloud | ✅ | Meilleure qualité conversationnelle |
| OpenAI (GPT) | ☁️ Cloud | ✅ | Alternative solide |
| Mistral | ☁️ Cloud | ✅ | Option européenne — raisonnement, code, vision, Voxtral (audio), OCR, TTS, Batch |
| OpenRouter | ☁️ Cloud | ✅ | Accès à des dizaines de modèles |
| Groq | ☁️ Cloud | — | Réponse quasi instantanée sur modèles ouverts (Llama, Qwen). Le délai avant le premier mot compte double quand la réponse est écoutée : à réserver aux tâches de fond via le routage par tâche |
| Cerebras | ☁️ Cloud | — | Le plus rapide du marché, mêmes modèles ouverts. Un million de jetons par jour offerts |
| Google Gemini | ☁️ Cloud | ✅ | Recommandé — image réglable (Nano Banana 3 par défaut : format, résolution, modèle) ; la même clé ouvre Lyria (musique) et Veo (vidéo) |
| Ollama | 🏠 Local | — | Gratuit, nécessite un PC puissant |

---

## 🔊 Voix TTS

NIMM supporte six moteurs vocaux :

| Moteur | Type | Qualité | Prérequis |
|--------|------|:-------:|-----------|
| **Edge TTS** (défaut) | ☁️ En ligne | ⭐⭐⭐⭐⭐ | Aucun — voix Microsoft naturelles, 400+ langues/régions |
| **Gemini TTS** | ☁️ En ligne | ⭐⭐⭐⭐⭐ | Clé Google — 30+ voix très expressives, multi-locuteurs |
| **Voxtral TTS** | ☁️ En ligne | ⭐⭐⭐⭐⭐ | Clé Mistral — **clonage de voix** à partir d'un enregistrement personnel |
| **Mistral Audio Speech** | ☁️ En ligne | ⭐⭐⭐⭐⭐ | Clé Mistral — voix preset ou **clonage zero-shot** (sans enregistrement préalable) |
| Kokoro | 🏠 Local | ⭐⭐⭐ | ~360 Mo à télécharger manuellement |
| Piper | 🏠 Local | ⭐⭐⭐⭐ | Modèles à télécharger manuellement |

Pour installer Kokoro ou Piper, voir la [documentation des voix](docs/voix.md) *(à venir)*.

---

## 📁 Structure du projet

```
NIMM/
├── INSTALLER_NIMM.bat      # Installation automatique (Windows)
├── INSTALLER_NIMM.sh       # Installation automatique (macOS / Linux)
├── LANCER_NIMM.bat         # Lancement (Windows)
├── LANCER_NIMM.sh          # Lancement (macOS / Linux)
├── setup_defaults.py       # Configuration initiale
├── main.py                 # Point d'entrée FastAPI
├── core/                   # Hub, moteur LLM, base de données
├── modules/                # Mémoire, TTS, STT, recherche web...
├── modules/masks/          # Personnalités (fichiers JSON)
├── frontend/               # Interface web
├── data/                   # Base de données locale (créée automatiquement)
├── requirements.txt        # Dépendances Python
└── docs/                   # Documentation et captures d'écran
```

---

## ♿ Accessibilité

NIMM est conçu pour être utilisable avec les lecteurs d'écran (NVDA, JAWS, VoiceOver, TalkBack).  
L'ensemble de l'interface est balisé avec les attributs ARIA appropriés :

- `role`, `aria-label`, `aria-labelledby`, `aria-describedby` sur tous les éléments interactifs
- `role="dialog" aria-modal="true"` sur toutes les modales
- `role="alert" aria-live="polite"` sur les messages d'avertissement dynamiques
- `role="log" aria-live="polite"` sur la zone de conversation
- `role="menu"` / `role="menuitem"` sur les menus contextuels
- `for` sur tous les labels de formulaire
- `aria-hidden="true"` sur les éléments décoratifs (SVG, emojis redondants)
- Navigation clavier complète (Tab, Enter, Espace, Échap)

--- 

## ⚠️ Notes importantes

- **Réseau de confiance** — conçu pour un usage personnel ou familial. Mettez un PIN (quatre chiffres minimum) sur le profil administrateur : un profil sans PIN peut être choisi par quiconque atteint NIMM
- **Fichiers produits** — un lien vers une image, un son ou une vidéo ne s'ouvre que dans une session NIMM. Pour le partager, téléchargez le fichier et envoyez-le
- **Autres programmes** — toute demande à l'API doit désigner un profil par l'en-tête `X-User-ID` (le nom interne du profil). Un profil à PIN demande en plus `X-Unlock-Token`, obtenu par `POST /api/users/<profil>/unlock` et valable douze heures
- **Une installation par personne** — chaque utilisateur installe sa propre copie
- **Tes données restent chez toi** — seuls les messages sont envoyés au LLM choisi
- **Clés API chiffrées au repos** — chiffrées (Fernet) dans la base locale, déchiffrées seulement à l'usage
- Fermer l'onglet navigateur **n'arrête pas** NIMM : le serveur reste actif en arrière-plan (voir « Arrêter NIMM et dépannage (macOS / Linux) »)

### Scripts d'essai

Ceux qui interrogent un NIMM en marche ont besoin d'un profil d'essai sans PIN, car ils écrivent dedans :

```
set NIMM_TEST_PROFIL=essai         (Windows)
export NIMM_TEST_PROFIL=essai      (macOS / Linux)
```

---

## 📄 Licence

**CC BY-NC-SA 4.0** — Utilisation personnelle