# Backlog NIMM 🥨

_État au 08/12/2026, en fin de session. Ici, ce qui **reste** à faire ; dans
`ARCHITECTURE.md`, ce qui **est** (le journal). Une ligne = une chose, avec son
pourquoi et la façon de vérifier. Rien n'est urgent sauf mention contraire._

---

## ✅ Fait les 03 et 04/12/2026

- `read_file` : le chat peut lire un fichier de code, par passages numérotés
  (commit `a160135`).
- **OCR local réparé** : binaire Tesseract cherché, pack français dans
  `data/tessdata/`, `INSTALLER_OCR_LOCAL.bat` pour vérifier en double-clic.
- **Clés partagées** : une seule cascade (profil → globales → environnement),
  l'écran dit d'où vient chaque clé.
- **Politique des clés par fonction** : l'administrateur décide, les profils
  héritent, et ne peuvent pas y toucher.
- **Vision sur DeepSeek** : `call_vision` acceptait tout sauf lui et retombait en
  silence sur Gemini — corrigé, testé.
- **Texte joint 5 fois plus long, et la coupe enfin dite** : 4 000 →
  **20 000** caractères (`_MAX_TEXTE_JOINT`, `main.py`), avec la taille réelle
  annoncée dans le message. Un PDF de quatre pages tenait à moitié, en silence.
- **Suite de tests utilisable en console** : `reconfigure(encoding='utf-8')` en
  tête de `tests/test_coanimm_agentique.py` — **126 scénarios au vert** sans
  `PYTHONIOENCODING`.
- **Cinq routes de la politique des clés réparées** : onze `_db` lus sans
  import local — Pylance le voyait, `py_compile` non. Un test permanent les
  surveille désormais, et l'écran de la politique s'affiche enfin.
- **Micro : un seul appui pour parler, sur mobile aussi.** Une ligne de
  juillet (`997ca66`, « me souviens plus quoi ») ouvrait un panneau au lieu
  de démarrer l'écoute. Retirée ; le panneau survit dans le code mais son
  en-tête dit qu'il est inutilisé, et la dette est notée plus bas.
- **OCR DeepSeek câblé, et par défaut sur tous les profils** : mode
  `rich_layout_recognition` (le mode texte part en boucle et se tronque),
  jetons de position et étiquettes de bloc nettoyés, réponse vide traitée
  comme une erreur. Mesuré meilleur que Tesseract sur un scan dégradé.
  0,225 $ les 1 000 pages ; `local` reste disponible pour qui préfère que
  rien ne sorte.
- **OCR local des PDF réparé pour de vrai** : `pypdfium2` (déjà présent)
  remplace poppler, rendu à 300 dpi. `documents` d'abord basculé sur `local`,
  puis sur `deepseek` le même soir. Et un
  refus de fournisseur (budget, clé, quota) est enfin dit clairement au lieu
  de « Impossible de lire ce fichier ».
- **Consentement cloud des documents (option C)** : la question n'est posée
  qu'UNE fois. Le chat mémorise l'accord au premier « oui » et le dit ; une
  case dans ⚙️ Paramètres (« 📄 Documents et OCR cloud ») montre l'état et
  permet de le retirer. Réglage par profil ; le mode local reste prioritaire.
- **Trois sauvegardes de `data/` supprimées** (elles contenaient les clés en
  clair), après vérification du fichier en place.

---

## ⏳ À faire bientôt (déjà décidé, pas encore fait)

1. **Tester avec Nadia**, demain quand elle aura son code. Rien à préparer : la
   politique s'applique à son **premier message**. (Les routes de la politique
   viennent d'être réparées le 04/12 : c'est exactement ce qui aurait bloqué.)
   Vérifier : son chat part sur
   DeepSeek, ses champs de clés sont grisés, et la fenêtre « Nouveau fil »
   annonce « Réglé par l'administrateur » si elle essaie de changer un modèle.
2. **Lot 2 de CoaNIMM** : `search_in_files(dossier, motif)` et
   `edit_file(chemin, ancien, nouveau)` avec comptage des occurrences. Pourquoi :
   sans eux, « lis et corrige ce fichier » reste un travail de script généré.
   Vérifier : « cherche `def ocr_local` dans modules/ » et « remplace ces trois
   lignes » passent par les outils, sans écrire de Python.
3. **Lot 3 de CoaNIMM** : `enregistrer_bond(...)` depuis la conversation.
   Pourquoi : graver une méthode validée en skill sans passer par le panneau.
   Règle à conserver : rien ne s'écrit sans demande explicite.
4. **Reste du cahier VSBot** (`docs/CAHIER_DES_CHARGES_VSBOT.md`) :
   `list_tree`, écriture outillée **avec diff avant écriture**, annulation par
   étape, timeline. `read_file` est déjà la brique de lecture.
5. **Chantier « Coach sportif »** — **à reprendre en lisant
   `docs/coach_sportif.md`, section « Où on repart »** (tout y est : ce qui
   tourne, ce qui reste dans l'ordre, les décisions à ne pas rouvrir, et les cinq
   pièges du chantier). En résumé au 06/12/2026 : lecteur de séance **validé à
   l'usage**, catalogue de 80 exercices, module coach, **demande en langage
   naturel dans le chat validée**, moteur d'équilibrage du mannequin.
   **Il reste à confirmer le clic sur « C'est parti »** (30 secondes). Puis, dans
   l'ordre : le **banc d'essai du mannequin** (pompes à quatre appuis, jumping
   jack, fentes, dips, étirement), l'**étape 6** (tables `avis_exercices` et
   `seances` — niveau 3, validation requise), les puces modifiables de la carte,
   et le masque Coach. **La voix est abandonnée** (décision du 05/12).

---

## 🤔 Décidé, reste à câbler — ou repoussé

6. **Mesurer les moteurs de vision — REPOUSSÉ le 04/12** (« on fait ça plus
   tard »). Sur trois images à toi (photo de document, photo de la vie, capture
   d'écran) : Gemini (défaut historique), Pixtral
   (Mistral), DeepSeek. Aucune mesure n'existe — on ne peut donc affirmer que
   « c'est mieux » pour aucun des trois.
7. **Prénoms dans le dépôt — TRANCHÉ le 04/12/2026 : on garde les prénoms
   réels.** Nadia, Maya, Maïssane et Innès restent nommés dans `ARCHITECTURE.md`
   et dans les tests : Laurent n'y voit pas d'objection, donc rien à faire.
8. **Géolocalisation « opportuniste » — chantier A décidé le 08/12/2026, pas
   encore codé** (note complète : `docs/geolocalisation.md`, section « Où on
   repart »). Pourquoi : NIMM ne joint la position que si une acquisition GPS
   aboutit en moins de 3 s, sinon le message part sans rien et rien n'est
   mémorisé ; et à Colmar la mémoire contient déjà la ville, donc aucun test
   n'était discriminant. Décidé : cache local de la dernière position, envoi
   jamais bloquant, rafraîchissement périodique tant que l'interface est active
   (10 min, arrêt après 30 min sans interaction, jamais `watchPosition`),
   bouton de rafraîchissement, badge visible avec l'âge de la mesure, arrondi
   des coordonnées. **Aucune modification de `core/hub.py` prévue** : l'âge
   voyage dans la chaîne `location`, donc pas de niveau 3. Vérifier, sans même
   se déplacer : le message part instantanément, le badge affiche commune et
   âge, la permission coupée n'empêche plus l'envoi, et `nimm.log` montre
   `GET /api/geoloc/reverse` au rafraîchissement seulement. Test probant hors de
   Colmar, au prochain déplacement.

---

## 🧹 Petites dettes, à ramasser un jour de pluie

11. **Épingler un PDF joint au trombone, sans donner son chemin.** Un document
    long se lit en entier seulement par l'**épinglage** (⚙️ Paramètres →
    Document du fil), qui demande un chemin ; la pièce jointe, elle, est coupée
    à 20 000 caractères — coupe désormais annoncée. Pourquoi : éviter de faire
    recopier un chemin. Attention : les octets d'un téléversement ne vont
    JAMAIS sur disque (décision du 20/10), il faudrait épingler en mémoire.
12. **RTK** : étudié le 03/12, non installé (aucun intérêt pour NIMM, un peu pour
    l'assistant). À réévaluer si les sessions de code deviennent bavardes.
13. **Indra OCR** : étudié, non installé (~200 Mo, licence OpenRAIL-M, projet de
    deux mois). Candidat si l'OCR local ou Mistral déçoit sur de vrais documents.
14. **Panneau micro inutilisé** : `#mic-panel` (une quinzaine de lignes
    dans `index.html`, ~90 lignes de JS, du CSS) n'est plus ouvert par
    personne depuis le 04/12/2026 — le 🎙️ démarre l'écoute d'un seul appui.
    Pourquoi le retirer : du code mort qui fait croire à une fonction. À
    faire d'un bloc (HTML + JS + CSS ensemble), sinon les écouteurs câblés
    au chargement lèvent une erreur.
