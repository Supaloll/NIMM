_Décrit l'état réel du code. Référence unique — mettre à jour quand une logique change._

---

## Structure du dossier

```
nimm/
├── .clinerules                           — Règles permanentes pour l'assistant Cline
├── .gdriveignore
├── .gitattributes
├── .gitignore
├── CONTRIBUTING.md
├── DESIGN.md
├── INSTALLER_NIMM.bat                    — Installation automatique (Windows)
├── INSTALLER_NIMM.sh                     — Installation automatique (macOS / Linux)
├── LANCER_NIMM.bat                       — Lancement (Windows)
├── LANCER_NIMM.sh                        — Lancement (macOS / Linux)
├── LICENSE
├── NIMM_DEBUG.bat                        — Lancement en mode debug
├── README.md
├── bretzel.ico                           — Icône de l'application
├── clear_memory.py                       — Vide la mémoire sauf predicat=prenom
├── fix_archi_37.py
├── fix_bond_map.py                       — Met à jour le bond « Plan de trajet pédestre » en base
├── kokoro-v1.0.onnx                      — Modèle de voix Kokoro (TTS local)
├── main.py                               — Point d'entrée FastAPI, toutes les routes HTTP
├── nimm_launch.vbs
├── requirements.txt                      — Dépendances Python
├── voices-v1.0.bin                       — Voix Kokoro (TTS local)
├── core
│   ├── database.py                       — Accès SQLite (base principale et bases par profil)
│   ├── engine.py                         — Moteur LLM multi-providers + génération d'image
│   ├── hub.py                            — Orchestrateur central (tout passe ici)
│   └── services.py                       — Catalogue unique des services externes (fournisseurs, clés API)
├── modules
│   ├── accessible_doc.py                 — Génération de documents accessibles (outil CoaNIMM)
│   ├── appareils.py                      — Mes appareils : modes d'emploi archivés (PDF conservé, texte par page), recherche, schémas décrits à la demande
│   ├── avis.py                           — Aider à rédiger un avis : projet selon la trame (positions tirées des seules notes) ou relecture critique de l'argumentation
│   ├── bibliotheque.py                   — Génération fiches archivage + recall thématique
│   ├── citations.py                      — Règles communes du volet institutionnel : sources (fil + base) et vérification mot pour mot des extraits
│   ├── coanimm.py                        — Agent exécution code Python (run_script, run_generated, generate_plan, explore_directory)
│   ├── coanimm_ops.py                    — Opérations Fichiers vérifiées CoaNIMM (couche tool-calling)
│   ├── coanimm_safety.py                 — Garde-fous sécurité CoaNIMM (classifieur AST + confinement runtime)
│   ├── daisy.py                          — Génération de livres DAISY 2.02 accessibles (outil CoaNIMM)
│   ├── decisions.py                      — Relevé de décisions d'un compte rendu (décisions, actions, informations, extraits)
│   ├── enrichissement.py                 — Ingestion documents web/fichiers → zone de référence RAG
│   ├── export_nimm.py                    — Export messages marqués (txt, docx, pdf, rtf, odt, epub, mp3)
│   ├── file_writer.py                    — Écriture de fichiers depuis le chat (workspace CoaNIMM)
│   ├── free_apis.py                      — Services gratuits sans clé (météo, jours fériés, change, géocodage…)
│   ├── imagerie.py                       — Génération d'images (contrôles format / résolution / modèle)
│   ├── intent_gate.py                    — Filtre pré-LLM pour intentions simples
│   ├── live.py                           — Conversation Live : parler à NIMM et pouvoir le couper
│   ├── memory.py                         — Recall, extraction, normalisation, déduplication
│   ├── musique.py                        — Génération musicale (Lyria 3 / Gemini)
│   ├── net_guard.py                      — Garde anti-SSRF pour les récupérations d'URL
│   ├── pdf_reader.py                     — Extraction texte PDF
│   ├── quiz.py                           — Rattrapage tags %%QUIZ%% non balisés (wrap_bare_quiz)
│   ├── recherche.py                      — Recherche par sens dans l'historique des conversations
│   ├── reranker.py                       — Réordonnancement des passages de la base de connaissances
│   ├── retouche.py                       — Retouche d'images par description (exacte ou inventive)
│   ├── reunion.py                        — Préparer une réunion : objet, repères, synthèse, points de vigilance, questions à poser
│   ├── sauvegarde.py                     — Sauvegarde cohérente des bases SQLite vers un dossier synchronisé
│   ├── stt.py                            — Reconnaissance vocale Whisper (lazy via _get_model())
│   ├── suivi_textes.py                   — Suivre un texte réglementaire : versions conservées, comparaison article par article (code), portée (modèle)
│   ├── tts.py                            — Synthèse vocale (Kokoro / Piper / Edge)
│   ├── veille.py                         — Veille documentaire par le sens (Exa) + sujets périodiques
│   ├── video.py                          — Génération vidéo (Veo 3.1) — opérations longues en 3 temps
│   ├── websearch.py                      — Recherche web (Brave Search API)
│   └── masks                             — Personnalités LLM (fichiers JSON)
│       ├── claudio.json
│       ├── edna.json
│       ├── eve.json
│       ├── glaude.json
│       ├── huit.json
│       ├── iris_deepseek.json
│       ├── lia.json
│       ├── malik.json
│       ├── maxime.json
│       ├── mlle_liam.json
│       ├── mon_nimm.json
│       ├── morse_deepseek.json
│       ├── morse_openai.json
│       ├── rimelin.json
│       ├── themis.json
│       └── thyrion.json
├── bonds
│   ├── fix_bond_map.py                   — Met à jour le bond « Plan de trajet pédestre » en base
│   ├── seed_bond_alttext_image.py        — Bond « Description accessible d'image par IA (alt text) »
│   ├── seed_bond_audio_daisy.py          — Bond « Synthèse vocale et export audio DAISY »
│   ├── seed_bond_audit_office.py         — Bond « Audit accessibilité document Office (PPTX/DOCX) »
│   ├── seed_bond_axe.py
│   ├── seed_bond_compare_docs.py         — Bond « Comparaison de deux versions d'un document »
│   ├── seed_bond_compte_rendu.py         — Bond « Mise en forme de compte-rendu de réunion »
│   ├── seed_bond_csv_analyse.py          — Bond « Analyse de fichier CSV en texte lisible »
│   ├── seed_bond_epub_accessible.py      — Bond « Créer un EPUB3 accessible »
│   ├── seed_bond_map.py                  — Bond « Plan de trajet pédestre (OpenStreetMap) »
│   ├── seed_bond_pdf_accessible.py       — Bond « Créer un PDF accessible (tagué, structuré) »
│   ├── seed_bond_pptx_accessible.py      — Bond « Créer une présentation PowerPoint accessible »
│   ├── seed_bond_resume_doc.py           — Bond « Résumé accessible d'un document »
│   ├── seed_bond_tableau_pdf.py          — Bond « Extraction de tableaux PDF en texte lisible »
│   └── seed_bond_web_texte.py            — Bond « Conversion d'une page web en texte accessible »
├── frontend
│   ├── app.js
│   ├── apple-touch-icon.png
│   ├── bretzel.png
│   ├── emoji                             — Expressions de l'avatar (PNG)
│   │   ├── clignement.png
│   │   ├── colere.png
│   │   ├── confiance.png
│   │   ├── joie.png
│   │   ├── lia_idle.png
│   │   ├── memoire.png
│   │   ├── neutre.png
│   │   ├── peur.png
│   │   ├── reflexion.png
│   │   ├── surprise.png
│   │   ├── transition.png
│   │   └── tristesse.png
│   ├── icon-192.png
│   ├── icon-512.png
│   ├── index.html
│   ├── manifest.json                     — Manifeste PWA
│   └── styles.css
├── data
│   ├── backup_config.json                — Configuration des sauvegardes automatiques
│   ├── mood_prompts.json                 — Prompts par catégorie émotionnelle
│   ├── nimm.db                           — Base SQLite principale
│   ├── nimm_global.json                  — Réglages globaux (multi-profils)
│   ├── nimm_innes.db                     — Base SQLite du profil Innes
│   ├── nimm_laurent.db                   — Base SQLite du profil Laurent
│   ├── nimm_maya.db                      — Base SQLite du profil Maya
│   ├── nimm_mei.db                       — Base SQLite du profil Mei
│   ├── nimm_nadia.db                     — Base SQLite du profil Nadia
│   ├── users.json                        — Comptes et profils utilisateurs
│   ├── coanimm_workspace                 — Espace de travail CoaNIMM
│   │   └── analyse_ecriture_optimisation.txt
│   ├── images                            — Images générées (historique)
│   │   ├── nimm_20260608_095033_7668.png
│   │   ├── nimm_20260703_124149_8938.png
│   │   ├── nimm_20260707_113321_9473.png
│   │   ├── nimm_20260722_114700_9350.png
│   │   ├── nimm_20260722_114833_7081.png
│   │   ├── nimm_20260722_115002_5189.png
│   │   ├── nimm_20260722_115101_7676.png
│   │   ├── nimm_20260722_115200_8722.png
│   │   ├── nimm_20260722_115249_4839.png
│   │   ├── nimm_20260722_115339_1665.png
│   │   ├── nimm_20260722_115559_9926.png
│   │   ├── nimm_20260722_121705_6927.png
│   │   ├── nimm_20260802_163328_2838.png
│   │   ├── nimm_20260804_162423_0855.png
│   │   ├── nimm_20260829_102024_2638.png
│   │   ├── nimm_20260829_130045_7536.png
│   │   ├── nimm_20260829_130949_9545.png
│   │   └── nimm_20260829_131021_7346.png
│   ├── musiques
│   ├── prompts                           — Prompts système mémoire par fournisseur
│   │   ├── memoire_anthropic.txt
│   │   ├── memoire_deepseek.txt
│   │   ├── memoire_default.txt
│   │   ├── memoire_gemini.txt
│   │   ├── memoire_mistral.txt
│   │   ├── memoire_ollama.txt
│   │   └── memoire_ollama_llama3_1_8b.txt
│   └── videos
├── docs
│   ├── Ce que fait NIMM+questions.txt
│   ├── Dette technique prompts.txt
│   ├── Défi — Le Triple Filtre.txt
│   ├── NIMM — Session de tests mémoire du.txt
│   ├── Procédure de stress test extraction mémoire tripleets.md
│   ├── Prompt demarrage.txt
│   ├── Prompt demarrage2.txt
│   ├── Session Whisper.txt
│   ├── compilation et dll.md
│   ├── note_pour_nando_coanimm_agentivite.md
│   ├── rapport_revision_websearch.md
│   ├── screenshot.png
│   ├── screenshotmobile.jpg
│   └── skill_version_adaptee.md
├── piper_voices                          — Voix Piper (TTS local)
│   ├── fr_FR-gilles-low.onnx
│   ├── fr_FR-gilles-low.onnx.json
│   ├── fr_FR-mls-medium.onnx
│   ├── fr_FR-mls-medium.onnx.json
│   ├── fr_FR-siwis-medium.onnx
│   ├── fr_FR-siwis-medium.onnx.json
│   ├── fr_FR-upmc-medium.onnx
│   └── fr_FR-upmc-medium.onnx.json
├── pour mac
│   ├── LANCER_NIMM.command               — Lancement (macOS)
│   └── themis.json
├── tests
│   ├── NIMM Stress Test v2.txt
│   ├── NIMM Stress Test v3.txt
│   ├── analyse_incoherences.py
│   ├── audit_routes.py                   — Audit complet des routes API
│   ├── auto_fill.py                      — Remplissage automatique par scénarios
│   ├── carnet_rapport.txt
│   ├── cleanup_db.py
│   ├── corriger_incoherences.py
│   ├── diag_extraction.py
│   ├── diag_famille.py
│   ├── diagnostic_memory.py
│   ├── inspect_db.py
│   ├── lister_cles_corriger.py
│   ├── nettoyer_doublons.py
│   ├── restaurer_relations_maissane.py
│   ├── scenario_human.txt
│   ├── seed_memory.py                    — Peuple la mémoire avec données de test
│   ├── test_backbone.py
│   ├── test_biblio_pipeline.py
│   ├── test_c5_requete.py
│   ├── test_carnet.py
│   ├── test_carnet_boucle.py
│   ├── test_coanimm.py
│   ├── test_coanimm_agentique.py
│   ├── test_comparatif_providers.py
│   ├── test_context_dilution.py
│   ├── test_context_window.py
│   ├── test_export.py
│   ├── test_format_instructions.py
│   ├── test_gemini_tools.py
│   ├── test_human_vs_nimm.py
│   ├── test_humour_prompts.py
│   ├── test_lexique_regression.py
│   ├── test_longrun.py
│   ├── test_mask_incarnation.py
│   ├── test_mask_v6v7.py
│   ├── test_mask_v8.py
│   ├── test_memoire_maissane.py
│   ├── test_memory.py                    — Test qualité mémoire (7 groupes, 28 assertions)
│   ├── test_memory_apropos.py
│   ├── test_memory_extraction.py
│   ├── test_memory_long.py
│   ├── test_memory_pipeline.py
│   ├── test_memory_proches.py
│   ├── test_memory_tags.py
│   ├── test_mma_bilans.py
│   ├── test_mma_confusion.py
│   ├── test_mood_integration.py
│   ├── test_mood_prompts.py
│   ├── test_mood_refined.py
│   ├── test_morse_formulations.py
│   ├── test_multi_user.py
│   ├── test_nimm_express.py
│   ├── test_os_biblio.py
│   ├── test_perf_message.py
│   ├── test_presets.py
│   ├── test_prompt_library.py
│   ├── test_provider_credit.py
│   ├── test_r1_judo.py
│   ├── test_recherche_conversations.py
│   ├── test_repro_conversion_svg.py
│   ├── test_rule_density.py
│   ├── test_task_routing.py
│   ├── test_thread_tags.py
│   ├── test_tool_calling.py
│   ├── test_tool_diag.py
│   ├── test_topic_f6_f8.py
│   ├── test_topic_rule.py
│   ├── test_user_simulation.py
│   ├── test_worker_memoire.py
│   ├── turbo_test.py
│   ├── verif_finale.py
│   ├── verif_fts_finale.py
│   ├── verif_triggers.py
│   ├── logs
│   │   ├── carnet_20260826_215925.txt
│   │   ├── carnet_20260826_220000.txt
│   │   ├── carnet_20260826_220345.txt
│   │   └── morse_formulations_20260826_221112.txt
│   └── results
│       └── mood_integration_20260826_221112.txt
└── ARCHITECTURE.md                       — Ce fichier
```

*Non représentés (artefacts) : caches `__pycache__/`, cache de synchro Drive `.tmp.driveupload/`, journaux `nimm*.log*`, sauvegardes de base `data/*.db.bak-*`, secrets locaux (`.env`, `data/.nimm_api_keyfile`, `data/.nimm_unlock_secret`) et scripts de travail ponctuels (`_fix_*.py`, `_tmp_*.py`).*

---

## Principe fondamental : Hub-and-Spoke

**Règle absolue** : tout passe par `core/hub.py`.
Aucun module ne parle directement à un autre. Le hub orchestre, les modules exécutent.

---

## Pipeline d'un message

### Deux points d'entrée — comportement identique

| Fonction | Route | Particularité |
|---|---|---|
| `process_message_stream()` | `/api/chat/stream` (frontend) | Yield SSE token par token |
| `process_message()` | `/api/chat` (API externe, tests) | Retourne dict complet |

### Ordre d'exécution

1. **Garde provider** — vérifie provider + clé API configurés
2. **IntentGate** — réponse immédiate sans LLM si intention simple (heure, salutation, commande directe)
3. **Push mémoire** — `build_memory_context_permanent_only()` retourne `''` — aucune injection de triplets bruts. Le prénom est injecté via `user_name`. L'index thématique remplace l'injection de masse (voir § System prompt).
4. **System prompt** — assemblé par `build_system_prompt()` (voir § System prompt)
5. **Historique** — 80 derniers messages du fil
6. **Phase 1 LLM** — `call_llm_stream_with_tools()` : stream normal ou détection tool_call
7. **Exécution outil** — si tool_call : `_execute_tool()` → résultat injecté
8. **Phase 2 LLM** — si tool call : `call_llm_stream()` avec contexte enrichi
9. **Extraction tags** — `extract_all_tags()` parse les balises techniques :
   `%%DOMINANT%%` `%%ANECDOTE%%` `%%BILAN%%` `%%SITUATION%%` `%%RAPPEL%%` `%%IMAGE%%`
   `%%MEM%%` retiré du LLM de chat — traité exclusivement par le worker async.
10. **Traitement rappels** — si `rappel_actions` : `perimer_rappels_depasses()` puis actions CREER / MODIFIER / CLOS / EMIS
11. **Sauvegarde** — messages DB (`processed_for_memory = 0` par défaut), anecdotes, dominant
12. **Arrière-plan** — `classify_topic()` + `maybe_generate_carnet_note()` + `memory_worker()` (cycle 30s)

**Worker mémoire** : `memory_worker()` tourne en boucle async toutes les 30s.
Principe écrivain unique — seul ce worker écrit dans la table `memory` pendant une conversation.
Pour chaque fil avec `processed_for_memory = 0` : charge 80 messages de contexte → `extract_memories_from_window()` → marque traités.
`memorize_thread()` (archivage manuel) fait de même et marque aussi les messages traités.

---

## Mémoire (memory.py)

### Ontologie — trois axes séparés (02/12/2026)

Un fait de mémoire combine **trois informations indépendantes**, qui étaient auparavant mélangées dans une seule liste de catégories :

| Axe | Question | Ce qu'il gouverne | Où il vit |
|---|---|---|---|
| **Domaine** | de quoi parle le fait ? | regroupement, index thématique, lecture | `categorie` en base |
| **Prédicat** | quelle forme a le fait ? | acceptation, déduplication, requête | `predicat` en base |
| **Régime** | combien de temps vit le fait ? | décroissance, purge (à terme) | `type_temporal` en base |

`modules/memory.py` porte `DOMAINES` : 12 domaines → régime → liste de prédicats.
`ONTOLOGIE` (prédicat → domaine + régime) et `PREDICATS_CANONIQUES` en sont **dérivés** : une seule source de vérité, elles ne peuvent plus diverger.

Le domaine n'est **pas un contenant hiérarchique** mais une étiquette attachée au prédicat (treillis prédicat → domaine, pas un arbre). Le « trieur à trois étages » proposé au LLM (domaine → prédicat) est une **vue de navigation** pour réduire son espace de choix ; il n'est pas stocké.

`REGIMES = ('permanent', 'persistant', 'episodique')` est une liste fermée. `normalize_regime()` applique trois garde-fous : prédicat **structurel** → régime figé (`PREDICATS_REGIME_FIGE`), plancher de durabilité (`REGIME_PLANCHER`, un achat n'est pas un épisode), valeur inconnue → régime par défaut du prédicat. Alias ramenés vers les trois valeurs : `futur`, `present`, `passe`, `engagement` (24 souvenirs sur 183 portaient une valeur inventée avant le 02/12/2026).

**Prédicats d'origine** — 134 au départ, 162 après récupération des 28 liens de personne que `PREDICATS_LIEN_PERSONNE` utilisait déjà mais que la liste rejetait à l'entrée (`connaissance`, `oncle`, `cousin`, `chef`, `avocat`, `professeur`…). Un test permanent (`tests/test_ontologie.py`) vérifie que `PREDICATS_LIEN_PERSONNE` reste inclus dans `PREDICATS_CANONIQUES`.

**Plus de rejet sec** : un prédicat inconnu est mis en **quarantaine** sous `anecdote` (régime `episodique`, purgé après 30 jours) avec le libellé d'origine conservé dans `contexte`, et le triplet complet écrit au journal. Mesure du 02/12/2026 sur un échange piège : **100 % des triplets acceptés, 0 perdu**, contre 24 % de perte le matin même.

**Le domaine est déclaré, plus deviné** : `_infer_categorie()` lit l'ontologie ; les mots-clés ne servent plus que de repli pour les prédicats hors liste laissés par d'anciennes versions. La seconde copie de cette heuristique qui vivait dans `core/hub.py` (jamais appelée) a été supprimée.

Catégories complètes :
- **IDENTITÉ** : `prenom` `nom` `age` `date_naissance` `taille_cm` `poids_kg` `sexe` `handicap` `groupe_sanguin` `nationalite` `lieu_naissance` `origine`
- **FAMILLE** : `conjoint` `enfant` `parent` `frere` `soeur` `frere_ou_soeur` `grand_parent` `petit_enfant` `beau_parent` `statut_relation`
- **TRAVAIL & ÉTUDES** : `metier` `employeur` `anciennete` `horaire_travail` `diplome` `ecole` `competence` `permis` `recherche_emploi` `etudes` `lieu_etude` `identifiant_professionnel` `tarif_consultation`
- **SANTÉ** : `probleme_sante` `traitement` `allergie` `medecin` `operation` `suivi_medical` `addiction` `regime_alimentaire`
- **GOÛTS** : `aime` `n_aime_pas` `plat_prefere` `aversion_alimentaire` `boisson_preferee` `musique_preferee` `artiste_prefere` `film_prefere` `serie_preferee` `livre_prefere` `auteur_prefere`
- **LOISIRS** : `sport` `lecture` `jeu_video` `cuisine` `bricolage` `jardinage` `musique_instrument` `danse` `ecriture` `photographie` `art` `loisir` `anciennete_pratique` `interet` `personnage_jeu` `progression_jeu` `objet_jeu` `guide_jeu` `valeur_jeu`
- **POSSESSIONS** : `vehicule` `domicile` `logement` `equipement` `animal` `abonnement`
- **RELATIONS** : `ami` `collegue` `voisin` `relation_sociale` `mentor`
- **VALEURS** : `valeur` `croyance` `religion` `politique` `engagement` `questionnement` `theorie`
- **OPINIONS** : `stance` `opinion`
- **PROJETS** : `objectif` `reve` `intention` `projet` `envie` `apprentissage`
- **ÉVÉNEMENTS** : `evenement_vie` `deuil` `accident` `demenagement` `anecdote`
- **FINANCES** : `budget` `salaire` `patrimoine` `credit` `epargne` `compte_joint` `mutuelle`
- **TECHNOLOGIE** : `ordinateur` `tel_portable` `logiciel_prefere` `reseau_social` `habitude_num`
- **LANGUE & CULTURE** : `langue_maternelle` `langue_parlee` `culture_origine`
- **CARACTÈRE** : `trait` `force` `faiblesse` `peur` `qualite`
- **HABITUDES** : `habitude` `rituel` `sommeil` `fumeur`
- **BIEN-ÊTRE** : `moral` `stress` `bien_etre` `humeur`
- **ORIENTATION** : `orientation_sexuelle`

**Liste fermée** : un prédicat inconnu produit par le LLM est désormais **rejeté**
(triplet ignoré, trace console `⛔ Prédicat inconnu rejeté`) plutôt que stocké brut —
il n'existe plus de repli « prédicat libre » à la sauvegarde. `normalize_predicat()`
mappe les variantes vers la liste ci-dessus (ex. `medecin_traitant` → `medecin`,
`telephone` → `tel_portable`, `possession` → `equipement`,
`etablissement_scolaire` → `ecole`, `comportement` → `trait`, `benevolat` → `engagement`).

### Prédicats protégés (`PREDICATS_PROTEGES`)

Liste fermée de prédicats à haute stabilité : `prenom` `nom` `age` `conjoint` `metier` `domicile` `pere` `mere` `frere` `soeur` `valeur_principale` etc.
Ces prédicats ne sont **jamais écrasés** par le LLM, sauf en présence d'un signal de correction explicite (`SIGNAUX_CORRECTION`) dans le message utilisateur.

Signaux de correction reconnus : "en fait", "maintenant je suis", "je ne suis plus", "j'ai changé", "nouveau travail", "on s'est séparé", "on s'est marié"…

Comportement :
- Signal absent + prédicat protégé → renforcement du poids uniquement (objet conservé)
- Signal présent → mise à jour de l'objet même sur prédicat protégé

### Normalisation des prédicats (`normalize_predicat`)

Pipeline en 10 étapes — le premier match retourne :

1. Minuscules + strip + suppression accents + normalisation apostrophes/tirets
2. Négations (`_NEGATIONS`) → prédicat canonique (`n_aime_pas`, `aversion_alimentaire`, `allergie`…)
3. Fautes d'orthographe connues (`_FAUTES`) → forme correcte
4. Table de normalisation principale (`PREDICAT_NORMALISATION`) → canonique
5. Déjà canonique (`PREDICATS_CANONIQUES`) → retour immédiat
6. Correspondance par groupe de synonymes (`PREDICAT_SYNONYMES`)
7. Inférence par mots-clés dans le prédicat
8. Déjà canonique après nettoyage accents (filet de sécurité)
9. **Réducteur verbal automatique** — suffixes conjugués 1er groupe (-e, -es, -ent, -ons, -ait, -ais, -iez, -aient…) → reconstruit l'infinitif → lookup dans `PREDICAT_NORMALISATION`
   - Ex : `etudie` → strip `-e` → `etudi` + `er` = `etudier` → `etudes`
10. Prédicat libre (inconnu) — retour brut nettoyé + log

**Table d'infinitifs** (référence pour le réducteur verbal) :
`etudier→etudes` · `apprendre→etudes` · `travailler→metier` · `bosser→metier`
`habiter→domicile` · `demeurer→domicile` · `vivre→domicile`
`pratiquer→sport` · `jouer→loisir` · `aimer→aime` · `detester→n_aime_pas` · `conduire→metier`

### Déduplication (`_find_duplicate`)

Avant tout stockage, `_find_duplicate(record, existing)` cherche un doublon dans `existing` :
- Correspondance par groupe de synonymes sur le prédicat
- Pour les prédicats **multi-valeurs** (`PREDICATS_MULTI_VALEUR` : `enfant` `fils` `fille` `frere` `soeur` `frere_ou_soeur` `ami` `collegue`…) :
  la déduplication exige sujet + prédicat + **objet** identiques → deux enfants différents = deux entrées
- Pour les prédicats mono-valeur : sujet + prédicat suffisent

### Poids, renforcement et décroissance

Chaque souvenir a un champ `poids` (défaut 1.0, max 5.0).

**Renforcement** : à chaque réapparition d'un fait déjà connu, `poids += RENFORCEMENT[categorie]` (0.2 à 0.5 selon catégorie). Cooldown de 24h entre deux renforcements du même fait.

**Décroissance** (`DECAY_PAR_REGIME`) : appliquée selon le **régime**, plus selon la catégorie. Barème retenu le 02/12/2026 après simulation sur les 183 souvenirs réels : `permanent` 0 %/j · `persistant` 0,3 %/j · `episodique` 1 %/j. Mesure avant/après : **0 fiche supprimée** au démarrage, 19 poids relevés (diplômes et domiciles mal rangés en « quotidien » redeviennent trouvables), 8 baisses toutes justifiées (un examen médical s'efface, un diplôme non).
Le régime est relu via `normalize_regime()` dans `effective_poids()` et dans `apply_decay_on_startup()` : les valeurs inventées (`futur`, `present`, `passe`) et les prédicats structurels mal étiquetés sont corrigés **à la lecture**, sans migration de données.

**Promotion automatique** : si `poids >= 2.5` ou `repetitions >= 3`, le souvenir passe en `type_temporal = permanent`.

**Régime permanent dès la création** : il vient désormais du **prédicat** (régime figé + défaut de l'ontologie), plus de la catégorie. L'ancienne constante `CATEGORIES_PERMANENT = {famille, sante, croyances}` était définie mais **jamais appelée** — la règle n'a jamais existé dans le code. Retirée de la doc et du code le 02/12/2026.

### Verrous mémoire (`lock_memory`)

Les souvenirs édités manuellement depuis l'UI (bouton 🧠) sont verrouillés.
Un souvenir verrouillé n'est **jamais écrasé** par l'extraction LLM — ni renforcé, ni corrigé.
Stocké dans les settings DB (`memory_locks` = liste JSON de clés).

Depuis l'onglet Triplets, chaque ligne dispose d'un bouton 🔒/🔓 pour verrouiller ou
déverrouiller n'importe quel souvenir à la main (routes `POST /api/memory/{key}/lock`
et `/api/memory/{key}/unlock`, fonctions `lock_memory()` / `unlock_memory()`).
Les faits confirmés (ex. structure familiale) peuvent ainsi être protégés durablement
de l'extraction.

### Alias de prénoms (`ALIASES`)

Résolution automatique avant déduplication : `Meï` / `Mei` / `Meïssane` → `Maïssane`.

### Valeurs creuses

Objets ignorés à la sauvegarde : `''` `oui` `non` `inconnu` `aucun` `n/a` `?` `vide` `unknown` `non précisé`…

### Relations symétriques (`_save_symmetric`)

Après chaque enregistrement, si le prédicat est dans `PREDICATS_INVERSES`,
la relation inverse est créée automatiquement :
- `Laurent / enfant = Maïssane` → crée `Maïssane / parent = Laurent`
- `Laurent / conjoint = Nadia` → crée `Nadia / conjoint = Laurent`

Le prédicat inverse est normalisé via `normalize_predicat()` avant stockage —
évite les formes non canoniques (`frere_ou_soeur`, `subordonné`, etc.).

### Moteur d'inférence (`run_inference_engine`)

Tourne en thread daemon au démarrage. Non-bloquant, idempotent.
Seuil minimum : `poids >= 1.5` pour qu'un fait soit utilisé comme source d'inférence.

4 règles appliquées dans l'ordre :
1. **Symétrie** — répare les inverses manquants sur données antérieures
2. **Transitivité** — `parent(A,B)` + `parent(B,C)` → `grand_parent(A,C)` + `petit_enfant(C,A)`
3. **Fratrie** — A et B partagent le même parent → `frere_ou_soeur(A,B)` (bidirectionnel)
4. **Âge dynamique** — `date_naissance(A, JJ mois AAAA)` → calcule et met à jour `age(A, N ans)` avec précision jour/mois (`_parse_date_naissance` / `_age_depuis_naissance`) : l'âge ne progresse qu'après l'anniversaire.

Garde : ne pas inférer de fratrie si l'un est déjà parent de l'autre.
Pseudo-entités exclues : `filles` `papa` `maman` `enfants` `innes_maissane_maya`…

### Embeddings

Modèle `paraphrase-multilingual-MiniLM-L12-v2`, chargement lazy (`_get_model()`),
activé/désactivé dans les paramètres (DB). Vecteurs normalisés (cosinus = produit scalaire).

Calculé sur `sujet + prédicat + valeur + objet` au stockage. Chaque vecteur est
sérialisé **avec le nom du modèle** (`_serialize_embedding` / `_parse_embedding`) :
un changement de modèle est détecté, les vecteurs d'un autre modèle sont ignorés au
scoring et recalculés (l'ancien format « liste nue » reste lu, rétro-compat).

`recall()` combine **deux sources de candidats** : FTS5 (mots-clés) et similarité
vectorielle (`_vector_candidate_keys` — parcours force brute de tous les vecteurs via
`get_all_embeddings()`), plus les permanents. La recherche par sens retrouve donc aussi
les souvenirs sans mot commun avec la requête. Seuil d'entrée : `VECTOR_CANDIDATE_MIN`.

Rattrapage : `backfill_embeddings()` recalcule par lots (50/cycle) les vecteurs
manquants ou issus d'un autre modèle ; déclenché par `memory_worker()` à chaque cycle,
dans un thread.

### Chemins d'extraction

**Worker async (principal)** :
`memory_worker()` dans `hub.py` — boucle toutes les 30s. Lit tous les messages `processed_for_memory = 0`,
tous fils confondus. Appelle `extract_memories_from_window()` → LLM dédié extrait les faits → `save_inline_memory()`.
Marque les messages traités. Écrivain unique — zéro doublon possible.
En fin de cycle : `backfill_embeddings()` — rattrapage des vecteurs manquants ou périmés, dans un thread.

**Path A2 — archivage manuel** :
`POST /api/threads/{id}/memorize` → `memorize_thread()` → `extract_memories_from_window()`.
Marque également les messages traités après extraction.

**Path A (inline) — supprimé** :
Le LLM de chat n'émet plus `%%MEM%%`. Retiré du Format de sortie et du system prompt.
Causait une dilution de l'attention conversationnelle.

**Path B — supprimé** :
`extract_memories_background` — retiré précédemment (doublons).

---

## System prompt (`build_system_prompt`)

### Composition (ordre d'injection)

1. **Masque ou Potards** — personnalité et style de réponse
2. **Lexique contractuel** — règles techniques pures (SONDE, AGENDA, SIGNAL…)
3. **Date / heure**
4. **Signal mood** (si actif)
5. **Situation courante** (`%%SITUATION%%` — lieu ou activité détectés)
6. **Rappels actifs** (si échéances à signaler)
7. **Présence temporelle** (`_build_presence_note` — si retour après longue absence)
8. **Bilans de session** (`📋 Points acquis cette session` — faits/événements confirmés dans le fil courant)
9. **Carnet de bord** (si `count_messages > CARNET_WINDOW=80`)
10. **Index thématique mémoire** — deux sections compactes générées en direct depuis `get_memory_index_by_theme()` dans `database.py` :
    - **Tiers** (famille, amis…) : noms propres groupés par thème → le LLM appelle `search_memory(prénom)`.
    - **Profil** : liste des prédicats disponibles pour l'utilisateur (métier, aime, sport…) → le LLM appelle `search_memory(prédicat)`.
    Plus de valeurs brutes dans l'index. Instruction LLM : `search_memory(prénom ou prédicat)`.
11. **Bibliothèque** — conversations archivées pertinentes (si résultat de recherche)
12. **Outils disponibles** — rappel des 4 outils tool calling
13. **Format de sortie** — structure des tags techniques

### Lexique contractuel — concepts opérationnels

Injecté en tête du system prompt, avant tout contexte dynamique.

Concepts actifs dans le code :
`SONDE` · `AGENDA` · `SIGNAL` · `SITUATION` · `IMAGE`

Section `━━ RÈGLES ━━` : `VIGNETTE` · `FIN` · `FIL` · `COULISSES` · `OUTIL` · `WEB` · `HONNÊTETÉ`

Concepts retirés (présents dans versions antérieures, absents du code) :
`ANCRE` · `C[1-5]` · `GRAIN` · `SEUIL` · `PARSE` · `CLARIF` · `VOILE` · `ÉCHO` · `DELTA`

### Format de sortie — ordre des tags

```
1. %%RAPPEL%%        — action agenda
2. %%ANECDOTE%%      — moment fort, drôle ou touchant
3. %%BILAN%%         — résultat/événement confirmé dans le fil (≤ 10 mots, 1 par fait clos)
4. %%DOMINANT%%      — état émotionnel dominant (obligatoire, 1 par tour)
5. %%QUIZ%%          — carte QCM ou Vrai/Faux (JSON structuré, mode quiz uniquement)
6. %%QUIZ_BILAN%%    — bilan de fin de quiz (score + récap, mode quiz uniquement)
7. %%IMAGE%%         — génération image (déclenché par préfixe 🖼️ ou langage naturel)
8. %%SITUATION%%     — lieu ou activité détectés dans le message utilisateur
```

Tags gérés hors LLM de chat :
- `%%MEM%%` — retiré du LLM de chat, géré exclusivement par le worker async
- `%%QUIZ%%` / `%%QUIZ_BILAN%%` — rattrapage automatique si JSON non balisé : `_wrap_bare_quiz()` (Python, hub.py) + `_wrapBareQuiz()` (JS, app.js)

### Format du TAG %%MEM%% (worker uniquement)

Le prompt du worker (`extract_memories_from_window`) utilise ce format en interne :

```
%%MEM:type|sujet|prédicat|objet|contexte|memoire_type|profondeur|temporal%%
```

| Champ | Valeurs |
|---|---|
| type | `trait` · `relation` · `evenement` |
| sujet | prénom réel — jamais "utilisateur", "je", "moi" |
| prédicat | NOM canonique — jamais verbe conjugué ni infinitif |
| objet | valeur courte (3-5 mots max) |
| contexte | fil thématique libre |
| memoire_type | `identite` (en-tête de fiche) · autre (section par catégorie) |
| profondeur | 1 (identité stable) … 5 (anecdotique) |
| temporal | `permanent` · `persistant` · `episodique` |

### Modes de personnalité

**Masque** (`personality_mode='mask'`) : fichier JSON dans `modules/masks/`.
- Champs : `name` `emoji` `id` `system_prompt` — et éventuellement `owner` (id de profil) pour un **masque privé** : il n'apparaît alors que pour ce compte (`list_masks` le filtre) et `load_mask` le refuse aux autres profils (repli sur `lia.json`, cache indexé par utilisateur). Champ optionnel `voice` : voix TTS de ce masque (ex. `edge:fr-CH-ArianeNeural`) — **prioritaire** : tout fil ouvert avec ce masque utilise cette voix (`_resolveVoice()` dans `app.js`), quel que soit le choix global du sélecteur TTS. La voix globale (Paramètres) ne s'applique qu'aux fils sans masque (potards/standard) et aux masques qui ne déclarent pas de `voice`.
- Champ `ghost` (booléen) : **mode confidentiel automatique** — tout fil utilisant ce masque est traité en mode fantôme (aucun message persisté, aucune note de carnet, aucune extraction mémoire ; le bouton 👻 l'affiche actif et ne peut pas le désactiver). L'historique de conversation est conservé **en mémoire vive** pendant la session serveur (`_get_llm_history` dans `core/hub.py`) : l'assistant garde le fil de l'échange en cours sans qu'aucune trace ne soit écrite sur disque — le cache disparaît au redémarrage ou à la suppression du fil.
**Potards** (`personality_mode='potards'`) : prompt généré depuis curseurs.
- Curseurs normaux (0/1/2) : `serieux` `formel` `expressif` `direct` `metaphorique` `bienveillant` `collaboratif` `emojis`
- Curseurs WTF (0=off, 1=modéré, 2=à fond) : `wtf_cafe` `wtf_jargon` `wtf_ado` `wtf_theatral` `wtf_metaphores` `wtf_tension`

---

## Bibliothèque (bibliotheque.py)

Génération et recall des fiches d'archivage. Une fiche = l'os d'une conversation.

### Génération (`generate_bibliotheque_entry`)

Trois appels LLM séquentiels :

1. **Appel C** (temperature=0) — extraction mécanique des faits confirmés (ancre de réalité). Produit un tableau JSON de faits ≤ 10 mots.
2. **Appel OS** (temperature=0.3, max_tokens=1500) — génère l'os complet en JSON :
   - `titre` · `tags` · `categories` (1–3 émojis de la liste prédéfinie)
   - `fil_conducteur` — la question ou tension centrale
   - `noeuds` — 4 à 8 idées développées (1–3 phrases chacune)
   - `positions` — ce qui a été conclu ou assumé non tranché
   - `questions_ouvertes` — ce qui tourne encore
   - `formulations_cles` — phrases qui ont fait tilt
   - `climat` — mode de la conversation
   - `ramifications` — pistes frôlées non traitées

Stockage : `os_riche` = JSON complet des 7 composantes · `categories` = émojis · `resume_texte` = fallback assemblé depuis `os_riche` pour rétrocompat.

### Recall (`recall_bibliotheque`)

Appelé par `search_bibliotheque` (tool calling). Recherche FTS5 → injecte dans le system prompt :
- Fiches riches (`os_riche`) : fil conducteur + nœuds + positions + questions ouvertes + ramifications
- Fiches anciennes (fallback) : conclusions + mots-clés depuis `os_json`

### Catégories émoji prédéfinies

🩷 Émotions · 🔎 Réflexions · ⚙️ Projets & Travail · 🏡 Quotidien & Famille · 🌍 Monde & Société · 🎮 Loisirs & Passion · 📝 Création & Imaginaire · 💬 Souvenirs & Mémoire · 🧬 Santé & Corps · 🕯️ Spiritualité & Sens · ✈️ Voyages & Ailleurs · 🧰 Métier & Savoir-faire · 🪞 Rapport à soi · 🔮 Futur & Possibles · 🕳️ Zones d'Ombre · 🤝 Lien Social · 🧩 Synchronicités

---

## Tool calling

Le LLM reçoit plusieurs outils et décide lui-même s'il en a besoin :

```
search_memory(query)        → recall() dans memory.py
search_bibliotheque(query)  → recall_bibliotheque() dans hub.py
search_anecdotes(query)     → recall_anecdotes() dans memory.py
search_web(query)           → websearch.search() via Brave Search
search_carnet(query)        → notes du carnet de bord du fil (hub.py)
find_skill(query)           → fiches skills CoaNIMM réutilisables (hub.py)
```

**Règles de déclenchement** (dans le system prompt) :
- Question personnelle sur l'utilisateur ou son entourage → `search_memory`
- Référence à une discussion passée → `search_bibliotheque`
- Référence à un moment vécu, souvenir partagé → `search_anecdotes`
- Information datée par nature (actualité, météo, prix) → `search_web`
- Tâche d'automatisation ressemblant à un process déjà validé → `find_skill` (avant de générer)
- Question générale, factuelle, technique → aucun outil

`_execute_tool()` est **async**. `search_web` ne doit jamais être appelé pour analyser un document fourni dans le message.

**Cache des recherches (`search_with_cache`, table `web_reference`)** : `search_web`
passe par `search_with_cache()`, qui réutilise un résultat déjà obtenu pour une
requête sémantiquement proche et **non périmée** (sans rappeler Brave), et mémorise
les nouveaux résultats. Chaque entrée porte une expiration selon la périssabilité
de l'information, **estimée par le LLM** (`classify_perissabilite_jours` dans hub,
à partir de la requête et d'un extrait du contenu trouvé : éphémère 1 j / normale
30 j / durable 365 j / permanente = jamais), avec repli sur une heuristique par
mots-clés si le LLM est indisponible. Classement uniquement en cas de défaut de
cache ; stockage en arrière-plan (zéro latence). Zone séparée de la mémoire
personnelle. Le `memory_worker` purge les entrées expirées à chaque cycle.

---

## Web search

Deux mécanismes indépendants :

| Mécanisme | Déclencheur | Comportement |
|---|---|---|
| Bouton web (frontend) | `web_search=True` dans la requête | Recherche avant le LLM, résultat injecté |
| Tool calling (`search_web`) | LLM décide | Appel Brave Search via `_execute_tool()` |

`_needs_web_search()` et `_WEB_PATTERNS` présents dans le code mais **désactivés**.

---

## Moteur LLM (engine.py)

### Providers chat

`anthropic` · `deepseek` · `gemini` · `openai` · `openrouter` · `ollama` · `mistral` · `stability-ai` · `local`

### Génération image

| Provider | Modèle | Notes |
|---|---|---|
| Gemini | `gemini-2.5-flash-image` | Défaut. 1 500 images/jour gratuites. Retourne base64. |
| OpenAI | `gpt-image-1` | Nécessite vérification d'org. |

Retouche d'image : `edit_gemini_image(prompt, image_b64)` → route `POST /api/image/edit`.

---

## Base de données — tables (database.py)

Fichier : `data/nimm.db`. Accès via `core/database.py` uniquement (Hub-and-Spoke).

| Table | Rôle |
|---|---|
| `memory` | Triplets mémoire (sujet / prédicat / objet). Clé primaire : `key`. |
| `web_reference` | Cache des recherches web scrapées (séparé de la mémoire personnelle). Colonnes : `query` `query_norm` `content` `embedding` `captured_at` `expiration` `source`. Réutilisé par `search_with_cache()` ; purgé à expiration par le worker. |
| `messages` | Historique des conversations (thread_id, role, content, timestamp). |
| `threads` | Fils de conversation (id, title, mask, created_at). |
| `rappels` | Agenda — échéances et rappels (description, date_echeance, type, statut, rappels_emis). |
| `anecdotes` | Moments forts extraits par le LLM (titre, contenu, contexte, tags). FTS5 activé. |
| `bibliotheque` | Conversations archivées. Colonnes : `titre` `sujet_principal` `tags` `categories` `resume_texte` `os_json` `os_riche` `status` `thread_id_source` `date_conversation` `mask_id`. FTS5 activé sur `titre + tags + sujet_principal + os_json + os_riche`. `mask_id` = masque actif au moment de l'archivage — restauré à la reprise ▶. |
| `bibliotheque_fts` | Table virtuelle FTS5 liée à `bibliotheque` (sync par triggers). |
| `carnet` | Notes de bord LLM (thread_id, note_number, content, created_at). |
| `interets` | Centres d'intérêt détectés (topic, score, timestamp). |
| `cost_wallets` | Suivi des coûts API par provider (provider, tokens_in, tokens_out, cost). |
| `settings` | Paramètres clé/valeur globaux (provider, model, embeddings_enabled, locks…). |

**FTS5** (recherche plein texte) : activé sur `anecdotes` et `bibliotheque`.
Les triggers SQLite maintiennent la cohérence entre tables principales et tables FTS5.

**Fonctions principales exposées** :
- `save_memory(record)` · `get_all_memory()` · `delete_memory(key)` · `update_memory_value(key, valeur)`
- `get_permanent_memories()` · `get_memory_index_by_theme()` · `purge_episodic_memories()`
- `search_anecdotes_db(query, limit)` · `get_all_anecdotes()` · `delete_anecdote(id)`
- `save_bibliotheque_entry(...)` · `get_bibliotheque_entries()` · `search_bibliotheque_fts(query)`
- `create_rappel(...)` · `get_rappels_actifs()` · `update_rappel_date(...)` · `close_rappel(id)` · `perimer_rappels_depasses()`
- `add_carnet_note(...)` · `get_carnet_notes(thread_id)` · `count_carnet_notes(thread_id)` · `delete_carnet_note(thread_id, note_number)`
- `get_setting(key, default)` · `set_setting(key, value)`
- `search_messages_text(query, limit)` — recherche LIKE sur `messages.content` (recherche exacte)
- `delete_last_assistant(thread_id)` — supprime le dernier message `role='assistant'` d'un fil
- `delete_last_pair(thread_id)` — supprime la dernière paire user+assistant (pour ré-édition)

---

## Carnet de bord

Remplace l'ancien OS (résumé glissant). Notes courtes générées par le LLM.

**Calendrier** :
- Note #0 : après le 1er échange (2 messages)
- Note #n : tous les 7 échanges (14 messages)

**Injection** : uniquement si `count_messages > CARNET_WINDOW (80)` — transparent pour le LLM.

**Constantes** : `CARNET_WINDOW = 80` · `CARNET_INTERVAL = 7`

**Table DB** : `carnet` (id, thread_id, note_number, content, created_at)

---

## IntentGate (intent_gate.py)

Court-circuite le LLM pour les intentions simples détectées par pattern matching :
heure, salutation, commande directe, question réflexe.
Réponse immédiate — pipeline arrêté, aucun appel LLM.

---

## Frontend

### Thème
Toggle clair/sombre (localStorage). Variables CSS globales — pas de classes conditionnelles.

### Onglets (tabs)
Système de fils organisés en onglets dans la sidebar.
- Desktop : badge sur chaque onglet parent, enfants visibles en sous-liste
- Mobile : enfants affichés en bullets indentés cliquables, suppression directe
- Titre auto-généré par LLM au premier échange (1 emoji + 2-3 mots)
- Bouton ▶ Reprendre sur chaque fiche bibliothèque → crée un nouveau fil

### Sidebar
Boutons permanents : Nouveau fil · Bibliothèque · Mémoire · Paramètres · Mise à jour.
Indicateur masque actif affiché sous le nom de l'assistant.
Bannière provider visible (provider + modèle en cours).

### Page d'accueil neuve (02/12/2026)

Au lancement, NIMM s'ouvre sur une **page vierge** — plus de reprise automatique
du dernier fil consulté. Accueil sobre (`🥨 Nouvelle conversation` + une ligne
d'aide), `currentThreadId` et `currentTabId` à `null`, et le premier message crée
le fil (`sendMessage` le faisait déjà). On revient dans une conversation en la
choisissant dans la sidebar. `init()` n'appelle donc plus `selectThread()`, et
`last-thread-id` n'est plus lu nulle part.

### Sélecteur de masque près de la saisie

`#input-mask-select`, dans la barre d'actions de la zone de saisie : « avec qui
je parle » se décide au moment d'écrire, plus dans un panneau à part.

- Sur une **page neuve** : le choix est mémorisé (`nimm-mask-prochain-fil`) et
  devient le masque du fil créé au premier message.
- Sur un **fil ouvert** : il change le masque **de ce fil** via
  `POST /api/threads/{id}/mask` — route nouvelle, le masque était figé à la
  création. Les messages suivants utilisent le nouveau masque.
- Il suit le fil ouvert (`selectThread`), propose aussi « 🎛️ Potards », et
  déclenche le tirage Ariston si ce masque est choisi.

### Génération image
Préfixe emoji `🖼️` ou langage naturel → génération via `/api/image/generate`.
Bouton ✏️ Modifier sur chaque image générée → appel `/api/image/edit`.

### TTS
Lecteur flottant persistent : lecture auto ou manuelle des réponses assistant.
Voix disponibles chargées dynamiquement depuis le backend (liste variable selon moteur actif).
Moteurs : Kokoro · Piper · Edge · Gemini · Voxtral (Mistral) — sélection dans les paramètres.
**Passage allemand automatique** : une réponse contenant de l'allemand est lue par
la voix allemande équivalente (de-DE-KatjaNeural / de-DE-ConradNeural selon le
genre), même si le masque déclare une voix française. Une phrase MIXTE (un morceau
allemand au milieu d'une phrase française) est découpée par `segmenter_par_langue()`,
chaque morceau reçoit sa voix, puis les MP3 sont recollés
(`_assembler_segments_edge()`) — montage exact, vérifié avec ffmpeg. Substitution
dans le même moteur : Edge uniquement, car Kokoro n'a pas de voix DE,
`piper_voices/` ne contient que du français, et les moteurs multilingues n'ont pas
besoin de bascule.

**Émojis jamais lus** : `_clean_text()` retire les émojis avant toute synthèse —
plans supplémentaires, plages emoji officielles du plan de base (dont les
symboles U+231A-23FA et U+25AA-25FE, qui passaient au travers jusqu'au
29/11/2026 : montre, sablier, réveil, triangle, carré, plus l'info U+2139 et les
signes U+2122 et U+00A9), et touches de clavier (U+20E3, le caractère de base part
avec l'émoji). Les six moteurs passent par ce nettoyage : Kokoro, Piper, Edge et
Gemini l'utilisaient déjà ; Voxtral et Mistral Speech l'ont rejoint le
29/11/2026 — sur ces deux-là, un émoji partait brut chez l'API Mistral.
Ponctuation : après un retrait, elle est recollée (« mot , suite » → « mot,
suite »), sauf avant `;` `:` `!` `?` où l'espace est correct en français.

### STT (push-to-talk)
Bouton micro dans la zone de saisie → transcription Whisper via `/api/stt`.
Résultat injecté directement dans le champ texte.

### Citation
Sélection de texte dans une réponse → bouton contextuel "Citer" →
insère le passage sélectionné en référence dans le champ de saisie.

### Menu contextuel
Clic droit (ou appui long mobile) sur un message → actions : copier · citer · supprimer.

### Menus d'action par message

**Menu "Ma saisie"** (sur chaque message utilisateur) — aria-label `Ma saisie` :
- 📋 Copier — copie le texte dans le presse-papier
- ✏️ Modifier — appelle `editLastUserMessage()` : supprime la dernière paire en DB (`DELETE /api/chat/{id}/last_pair`), remet le texte dans le champ de saisie

**Menu "La réponse"** (sur chaque message assistant) — aria-label `La réponse` :
- 📋 Copier — copie le texte
- → Onglet — envoie le contenu dans un nouveau fil (tab)
- 🔄 Régénérer — supprime le dernier message assistant en DB (`DELETE /api/chat/{id}/last_assistant`) puis re-stream le dernier message utilisateur
- ⭐ Marquer pour export — ajoute/retire le message de `_exportItems[]` ; contour visuel sur la bulle

Tous les menus sont accessibles au clavier grâce à `_menuKeyboard()` : focus auto sur le premier item à l'ouverture, navigation Flèche Haut/Bas, Échap pour fermer.

### Export messages
- Bouton flottant `#export-float-btn` (coin bas-droit) apparaît dès qu'un message est marqué — indique le nombre d'éléments
- Modal `#export-modal` : sélecteur de format + bouton "Tout démarquer"
- Appel `POST /api/export` → `modules/export_nimm.py` → téléchargement direct
- Formats : **TXT** (texte brut), **DOCX** (python-docx), **PDF** (fpdf2), **RTF** (manuel), **ODT** (zip XML), **EPUB** (zip XHTML), **MP3** (edge-tts, voix fr-FR-DeniseNeural)

### Recherche messages (modale Recherches)
Deux niveaux complémentaires dans la même modale :
- **Par sens** — embeddings (sentence-transformers), retrouve l'idée sans les mots exacts
- **Texte exact** — SQLite `LIKE` via `search_messages_text()`, retrouve le mot tel quel

### Upload
Bouton trombone → upload de fichier (PDF…) via `/api/upload`.
Contenu extrait et injecté dans le contexte du message suivant.

### Modales
| Modale | Déclencheur | Contenu |
|---|---|---|
| Onboarding | Premier lancement | Saisie prénom + choix provider |
| Paramètres | Bouton sidebar | Provider, modèle, voix, longueur réponses, embeddings, présence temporelle |
| Mémoire | Bouton sidebar | Liste des souvenirs, édition manuelle 🧠, suppression, verrou |
| Bibliothèque | Bouton sidebar | Fiches archivées, recherche, reprise |
| Agenda | Commande naturelle | Rappels actifs, modification, clôture |
| Coûts | Bouton sidebar | Suivi tokens/coût par provider (cost_wallets) |
| Suppression | Icône poubelle | Confirmation avant suppression d'un fil |
| Font picker | Paramètres | Choix de la police d'affichage |
| Export | Bouton flottant | Sélection format + déclenchement export |
| Recherches | Bouton sidebar | Recherche sémantique + texte exact + bibliothèque + mémoire |

### Clés API
`_saveApiKeys()` — sauvegarde automatique sur `keydown` + `blur`.
8 champs : `anthropic` · `deepseek` · `gemini` · `openai` · `openrouter` · `mistral` · `stability-ai` · `brave`

### Émojis expressifs
Le LLM peut émettre des émojis de réaction contextuelle affichés dans l'interface.

### Loader
Animation "bretzel" pendant la génération de réponse.

### Mobile
- Trash icon toujours visible (pas de hover)
- Auto-focus conditionnel sur modales (supprime l'ouverture clavier Samsung)
- Scroll horizontal sur blocs code
- Accès via Tailscale en HTTPS — `tailscale serve --bg http://localhost:8080` expose le port en HTTPS automatiquement
- URL mobile : `https://<machine>.tail<id>.ts.net` (domaine propre à chaque installation)
- PWA installée sur Android (mode standalone, sans barre d'adresse)
- Sur PC : accès local via `http://localhost:8080` (inchangé)
- Géolocalisation : `_getLocation()` dans app.js — GPS + Nominatim (gratuit, sans clé API) → position injectée dans le system prompt à chaque message

---

## CoaNIMM (coanimm.py)

Agent d'exécution Python autonome — déclenché depuis le panneau CoaNIMM (sidebar). CoaNIMM peut exécuter n'importe quelle requête en langage naturel, avec ou sans validation intermédiaire, en bouclant avec l'utilisateur via l'interface si nécessaire.

### Deux modes d'exécution

| Mode | Fonction | Déclencheur |
|---|---|---|
| Script Promptothèque | `run_script(script_id, …)` | Sélection dans la liste des scripts enregistrés |
| Génération libre | `run_generated(consigne, …)` | Consigne en langage naturel |

### Flow Plan→Explore→Generate→Execute (run_generated)

1. **Planification** (`generate_plan()`) — LLM génère un plan en texte brut (sans markdown, lisible braille) et indique si une exploration disque est nécessaire (`EXPLORER: oui/non`)
2. **Exploration** optionnelle (`explore_directory()`, permission `EXPLORE_ACTION='explorer_disque'`) — liste arborescente du dossier workspace, injectée dans le contexte de génération
3. **Génération** (`run_generated()`, permission `GENERATED_ACTION='exec_generated_code'`) — LLM produit un script Python ; retry automatique si `SyntaxError`
4. **Exécution en streaming** — le script tourne en sous-processus ; stdout transmis en temps réel via SSE (`/api/coanimm/run_code_stream`) avec `PYTHONUNBUFFERED=1` et flag `-u`

### Système de permissions (deux niveaux)

- `EXPLORE_ACTION = 'explorer_disque'` — lecture seule du disque
- `GENERATED_ACTION = 'exec_generated_code'` — écriture / exécution

Si l'accord n'est pas déjà en base, le backend retourne `{'status': 'permission_required', 'action': …}` ; le frontend affiche le panneau de permission avec 3 niveaux : une fois / pour ce fil / toujours.

### Exécution streaming (SSE)

Route `GET /api/coanimm/run_code_stream?script_path=…` — `StreamingResponse` (text/event-stream). Chaque ligne de stdout du script est émise sous la forme :

```
data: {"type": "line", "text": "..."}
```

Fin de stream : `data: {"type": "done", "returncode": N, "files_list": [...]}`. Si `interaction_needed` est présent dans le payload `done`, le frontend affiche le panneau d'interaction.

Variables d'environnement du sous-processus : `PYTHONIOENCODING=utf-8`, `PYTHONUNBUFFERED=1`.
Timeout : 300 secondes (augmenté de 30 s pour les tâches longues et les appels LLM internes).

### Protocole `__NIMM_DEMANDE__` (boucle agentique)

Quand un script généré a besoin de la validation de l'utilisateur avant une action destructive ou ambiguë, il ne bloque pas (`input()` interdit) — il émet un marqueur :

```python
print('__NIMM_DEMANDE__: Confirmez-vous la suppression des 42 dossiers détectés ?')
import sys; sys.exit(0)
```

Le backend détecte ce marqueur dans le stream et inclut `interaction_needed: {question, output_so_far}` dans le payload `done`. Le frontend :

1. Affiche le panneau `#coanimm-interact-panel` avec la question
2. L'utilisateur tape sa réponse et clique Envoyer (ou Entrée)
3. Le frontend appelle `POST /api/coanimm/continue` avec `{consigne_originale, output_precedent, question_posee, reponse_utilisateur, thread_id}`
4. Le backend reconstruit le contexte complet et régénère un script en tenant compte de la réponse
5. Le nouveau script est présenté et exécuté — la boucle peut recommencer

Cette boucle est entièrement dans l'interface ; aucun `input()` n'est jamais utilisé.

### Sandbox

Répertoire dédié par fil : `data/coanimm_workspace/{nom_fil}_{thread_id[:8]}/`.
Scripts exécutés avec `PYTHONIOENCODING=utf-8` et `PYTHONUNBUFFERED=1` (emojis + stdout non bufférisé).
Timeout : 300 secondes.

### PLANNING_SYSTEM_PROMPT

Texte brut uniquement (interdictions explicites de tout markdown, balises, astérisques, backticks). Format de réponse : ligne `EXPLORER: oui|non` + plan en 3–8 phrases numérotées.

### GENERATE_SYSTEM_PROMPT (règles clés)

- Jamais de `input()` ni `sys.stdin` — utiliser le protocole `__NIMM_DEMANDE__` si validation nécessaire
- Toujours `print()` les actions au fil de l'exécution (stdout en temps réel)
- Pour les tâches sans risque : exécuter directement sans demander confirmation
- Encodage : `utf-8` explicite sur toutes les opérations fichier

### Skills CoaNIMM (méthodes réutilisables)

Capturer une méthode qui a fonctionné pour pouvoir la redemander, sans auto-apprentissage autonome : rien ne s'écrit sans l'accord explicite de l'utilisateur. Cycle : demande → génération/exécution → validation → rédaction d'une fiche skill → une consigne ressemblante retrouve le skill et s'en sert. Schéma de cadrage complet : `CoaNIMM_schema_skills.md` (gardé local).

**Stockage** — extension de la Promptothèque, `type='skill'` (aucune table nouvelle, aucune migration). `core/database.py` : `save_prompt(id, label, text, type='skill', meta={...})` / `list_prompts('skill')`. `meta` porte `description` (« quand l'utiliser »), `mots_cles`, `script_ref`, `consigne_origine`, `valide_par_laurent`, `version`.

**Rédaction — Étape A** (`modules/coanimm.py`) — `SKILL_WRITER_SYSTEM_PROMPT` (4e consigne, même famille que PLANNING/EXPLORE/GENERATE) ; `write_skill(consigne_origine, script, …)` async, calqué sur `maybe_generate_carnet_note` (appel LLM de fond, lecture des fiches existantes pour éviter les doublons, option SKIP). Règle cardinale : enseigner la LOGIQUE de la méthode — « seuillage binaire » pour la découpe/vectorisation, « quantification de palette » pour la broderie : deux skills distincts, jamais une fonction « retouche » générique — et non l'exemple précis. Sortie texte brut accessible plage braille. `_parse_skill_fiche()` découpe la sortie en DESCRIPTION / MOTS-CLES / corps.

**Rappel — Étape B** (`core/hub.py`, calqué sur `search_carnet`) — signal léger dans `build_system_prompt` (présent uniquement si au moins un skill existe), outil `find_skill(query)` déclaré dans `NIMM_TOOLS`, handler dans `_execute_tool` : recouvrement de mots-clés (filtré par `_MOTS_VIDES`) sur label + description + mots-clés, renvoie les 1 à 3 fiches les plus proches en texte brut. Comparaison volontairement simple au départ ; embeddings éventuellement plus tard.

**Auto-audit — Étape C** (`modules/coanimm.py`) — avant l'exécution dans `run_generated`, si une fiche correspond à la consigne (`_find_relevant_skill`, même appariement que find_skill), le script généré est relu à la lumière de la fiche (`audit_against_skill`, qui réutilise `generate_code` et donc son filet anti-troncature) et corrigé s'il s'en écarte ; le résultat n'est gardé que s'il reste syntaxiquement valide. Inerte tant qu'aucune fiche n'existe.

**Déclencheur d'écriture** (`frontend` + `main.py`) — dans le panneau de validation post-exécution de CoaNIMM (affiché après un run réussi), une case « Aussi mémoriser la méthode comme skill réutilisable ». Si cochée, « Enregistrer » sauve le script (type='script') ET appelle `POST /api/coanimm/save_skill` → `write_skill()` (fiche rédigée par le LLM, nom auto-généré). Le résultat (créée / déjà couverte / erreur) est annoncé dans la zone de statut accessible. C'est ce qui rend l'Étape A active.

**Outils externes — Étape D** (`modules/coanimm.py` + `main.py`) — deux helpers injectés dans le prologue confiné : `nimm_web_search(query)` (réutilise Brave/Tavily) et `nimm_github_search(query)` (api.github.com : code si `GITHUB_TOKEN`, sinon dépôts). Cadrage sécurité retenu : le script passe une REQUÊTE, jamais une URL ; le serveur tape des endpoints FIXES ; le sous-processus reste `allow_network=False` et n'appelle que localhost (exactement comme `nimm_generate_image`) — le confinement réseau n'est pas touché. Résultats bornés en taille. Routes : `POST /api/coanimm/web_search`, `POST /api/coanimm/github_search`.

Le volet skills est complet : capture (A) → rappel (B) → auto-audit (C) → déclencheur d'écriture → outils externes (D). **Gestion** : un skill validé peut être modifié (nom, description, mots-clés, méthode) — `update_skill()` incrémente la version et préserve script et capacités — ou supprimé, depuis le panneau « Skills enregistrés » (routes `POST /api/coanimm/skills/{id}/update`, `DELETE /api/coanimm/skills/{id}`). **Rappel sémantique** : `rank_skills()` mutualise l'appariement pour `find_skill`, `_find_relevant_skill` et `match_skills_for_consignes` — similarité par embeddings (`memory._embed`, option « recherche par sens ») avec **repli automatique** sur le recouvrement de mots-clés si le modèle n'est pas installé.

### Lecture de fichier — `read_file` (03/12/2026)

**Le chat ne savait pas lire un fichier.** Constat de Laurent : « souvent NIMM me répond qu'il n'a pas accès à tel ou tel fichier », alors que tout était activé. C'était exact, et ce n'était pas un réglage : le garde-fou ne confine que les ÉCRITURES (`_nimm_open` ne refuse un chemin que si le mode contient `w`, `a`, `x` ou `+`), mais **aucun outil ne savait lire**. `extract_document_text` s'arrête à `enrichissement._EXT_TEXTE = {txt, md, csv}` et coupe à 6 000 caractères, sans numéros de ligne : un `.py` recevait « Format non pris en charge ». Les « Dossiers autorisés » ne concernent que l'écriture, donc en ajouter un ne change rien à la lecture. Le diagnostic était déjà écrit le 17/09/2026 dans ce fichier, avec le cahier des charges VSBot : il a été retrouvé ici par la mesure, pas par relecture.

**Livré** — `op_read_file(path, offset, limit)` dans `modules/coanimm_ops.py`, déclaré dans `OPS_TOOLS`, `OPS_NAMES` et `dispatch_op`, donc exposé au chat par `core/hub.py` sans autre câblage. Lecture seule, partout où l'utilisateur désigne un chemin.

- **Par passages** : `offset` = première ligne (1 = début), `limit` = nombre de lignes (200 par défaut, 800 au plus). Chaque retour annonce « Lignes X à Y sur N », numérote les lignes et donne l'offset à réutiliser pour la suite.
- **Lignes démesurées** coupées à 400 caractères, et la coupe est DITE : ARCHITECTURE.md contient des lignes de plusieurs milliers de caractères, et une coupe silencieuse ferait croire le fichier complet.
- **Refus explicites**, jamais une exception qui casserait la conversation : dossier (renvoi vers `list_files`), fichier introuvable, binaire (octet nul), plus de 20 Mo, offset au-delà de la fin, fichier vide.
- **Encodage** : UTF-8 strict. Un fichier non UTF-8 est refusé avec la position de l'octet fautif, sans aucun repli silencieux — la règle d'encodage du projet, valable pour tous les fichiers texte.

**Secrets** — `coanimm_safety.is_nimm_secret()` a été ajouté : même règle que `_nimm_secret` du gabarit injecté (fichiers DIRECTS de `data/` : `.nimm_*`, `users.json`, `nimm_*.db`), mais appelable côté serveur. L'outil refuse en plus, **où qu'ils soient**, les fichiers de clés (`.env`, `.env.*`, `.pem`, `.key`, `.pfx`, `.p12`, `.keystore`) : c'est le point 6 du cahier VSBot. **Limite assumée** — le gabarit injecté ne connaît pas cette seconde règle, donc un script généré pouvait déjà lire un `.env` avant ce lot, et le peut encore ; l'y ajouter changerait le comportement des scripts existants, c'est une décision séparée, pas un effet de bord.

**Prompt** — la règle de retenue de `build_system_prompt` dit désormais « va regarder (`list_files` pour un dossier, `read_file` pour le contenu d'un fichier) avant toute question », et « ne réponds JAMAIS que tu n'as pas accès à un fichier sans avoir essayé `read_file` ». Sans cela l'outil existerait sans être employé, et le symptôme survivrait à son correctif.

**Banc et tests** — `read_file` est rangé dans `OUTILS_CONSULTATION` (`tests/banc_essai_retenue.py`) ; un outil déclaré hors des deux camps rendrait les verdicts du banc faux, et le test permanent le refuse. Nouveau `test_chat_read_file` dans `tests/test_coanimm_agentique.py` : passages numérotés, troncature dite, secrets de `data/` comparés au gabarit **exécuté pour de vrai**, fichier de clés, encodage refusé, refus propres, déclaration et rangement dans le banc. **121 scénarios au vert.**

**Deux avertissements pour la suite** — la suite de tests ne s'exécute pas telle quelle dans une console cp1252 : son premier `→` lève un `UnicodeEncodeError`, il faut la lancer avec `PYTHONIOENCODING=utf-8` (le correctif propre serait un `sys.stdout.reconfigure` en tête du fichier de test). Et `test_pas_de_chemin_personnel_dans_le_code` fait bien son travail : il a détecté un fichier de capture de diagnostic laissé à la racine, retiré aussitôt.

**Reste du cahier VSBot** — `list_tree`, l'écriture outillée avec diff avant écriture, l'annulation par étape et la timeline ne sont pas faits. `read_file` est la brique de lecture du socle prévu, livrée dans le chat plutôt que dans un panneau VSBot.

---

### Capacités, validation et workflows CoaNIMM

Deuxième volet greffé sur CoaNIMM (après les skills), même philosophie : rendre **visible et approuvable** ce que le classifieur de sécurité détecte déjà, et **enchaîner** ce que CoaNIMM sait faire à l'unité — sans rien retirer au confinement. Schéma de cadrage complet : `CoaNIMM_schema_capacites_workflows.md` (gardé local).

**Capacités déclarées — Étape 1** (`modules/coanimm_safety.py`) — `capabilities_of(code) -> list` projette le classifieur AST existant (`classify_for_execution`) en capacités normalisées : `ecriture`, `recherche` (helpers confinés `nimm_web_search` / `nimm_github_search`), `image` (`nimm_generate_image`), `reseau` (brut), `programme` (subprocess), `email`, `systeme`, `shell`, `code_dynamique`. `CAPABILITY_LABELS` fournit les libellés lisibles. La capture d'un skill stocke `meta['capacites']` ; `core/hub.py` `find_skill` les affiche. Lecture seule, ne bloque rien — une seule source de vérité, le classifieur.

**Approbation par capacité — Étape 2** (`core/database.py` + `main.py`) — store `coanimm_capabilities` (calqué sur `coanimm_allowed_paths`) : `list_coanimm_capabilities` / `add` / `remove`. `_COANIMM_GRANTABLE_CAPS = {reseau, programme, email}` — les capacités qui, sinon, redemandent confirmation à chaque exécution. Routes `GET/POST/DELETE /api/coanimm/capabilities`. Intégration **rétro-compatible** dans `run_code_stream` : on ne demande confirmation que pour les capacités requises *et non encore accordées* ; `allow_network` suit la capacité `reseau`. Sans aucune capacité accordée, le comportement est identique à l'historique. Le confinement d'écriture reste le filet runtime, inchangé. Panneau frontend « Capacités autorisées en exécution » (cases par capacité, accessible). **Gating propriétaire** : l'octroi et la révocation durables (`POST`/`DELETE`) sont réservés au profil **administrateur** (`is_current_user_admin()`, tolérant pour une install mono-profil) — `403` sinon ; le `GET` expose `is_owner`. L'autorisation **« pour cette fois »** (`once_caps`, non persistée) reste ouverte à l'usage courant : une capacité requise peut être ouverte pour un seul lancement sans la graver, depuis le panneau de confirmation.

**Workflows — Étapes 3-4** (`modules/coanimm.py` + `main.py` + `frontend`) — un workflow est une séquence ordonnée de skills validés, rejouable. Stockage : `type='workflow'` dans la Promptothèque (zéro migration), `meta.etapes` (liste de `{skill_id, label}`) + `meta.capacites` (**union** des capacités des étapes, calculée à l'enregistrement). Orchestrateur `run_workflow(workflow_id, thread_id)` : parcourt les étapes, exécute le **script enregistré du skill** (`meta['script']`, capté à la validation), réutilise l'auto-audit par étape, **s'arrête et rapporte à la première erreur** (pas d'enchaînement aveugle). Routes `GET/POST /api/coanimm/workflows`, `POST /{id}/run`, `DELETE /{id}`. UI : composer (sélecteur de skills validés, étapes réordonnables monter/descendre avec `aria-label`), enregistrer, rejouer ; résultat et statut en zones `aria-live`.

**Workflows et capacités pré-accordées** — `_execute` accepte un paramètre `granted_caps` (défaut `None` = comportement historique strict : bloque les actions sensibles, `allow_network=False`). Quand `run_workflow` le fournit, l'exécution est autorisée **par capacité déjà accordée** : `run_workflow` vérifie en amont que l'union des capacités du workflow est couverte (refus clair et anticipé sinon, avant de lancer la moindre étape), puis chaque étape s'exécute avec le réseau ouvert si `reseau` est accordé. Les capacités **bloquées** (`systeme`, `shell`, `code_dynamique`) restent toujours refusées. `run_script` et l'exécution directe ne passent pas `granted_caps` : aucun changement pour eux.

**Surface autonome + historique** (`modules/coanimm.py` + `frontend` + `main.py`) — `_workspace_dir` retourne un dossier de travail **global unique** (indépendant du fil) : les fichiers produits arrivent toujours au même endroit. Case « Partir de la conversation courante » (`_coanimmBuildContext`) : pont optionnel, *désactivé* par défaut, qui préfixe la consigne avec les derniers messages du fil. Historique global des tâches : store `coanimm_history` + routes `GET/POST/DELETE /api/coanimm/history` + panneau (réactiver une tâche pour la relancer).

**Accessibilité CoaNIMM** — erreurs de confinement (écriture hors dossiers autorisés) affichées en `role="alert"` et annoncées au lecteur d'écran, avec un bouton « Ajouter ce dossier aux dossiers autorisés » en un clic ; loaders d'attente visuels `aria-hidden` doublés d'annonces `role="status"` non envahissantes (annonce unique, pas de répétition) ; raccourci Alt+Maj+S contextuel (vise la saisie CoaNIMM si son panneau est ouvert) ; `_linkifyBareUrls` rend cliquables les adresses citées sans `https://`. **Aperçu avant exécution** (option opt-in, route `/api/coanimm/preview` — analyse statique qui n'exécute rien) : si activé, un panneau annonce avant de lancer ce que le script va faire — capacités lisibles, dossiers d'écriture autorisés, actions sensibles ou bloquées — puis demande confirmation (Exécuter / Annuler), avec `aria-live` et focus.


---

### Robustesse et lisibilité (26/07/2026)

- **Diffusion en continu partout** : Anthropic, Gemini et Ollama faisaient un appel bloquant — rien ne s'affichait avant la fin de la génération, d'où un long silence à la synthèse vocale. Les six fournisseurs diffusent désormais au fil de l'eau.
- **Réponses tronquées** : le frontend guettait un signal `[TRUNCATED]` qu'aucun code serveur n'émettait ; le bouton « Continuer » n'apparaissait donc jamais. Signal émis par tous les fournisseurs, et troncature annoncée au lecteur d'écran.
- **Appels d'outils écrits en texte** : convertis en vraie demande d'outil, ET purgés de l'historique — enregistrés comme réponse, ils repartaient au modèle qui les imitait, entretenant le défaut dans le fil.
- **Base de connaissances** : un score sémantique ≥ 0,5 ne suffit plus ; il faut au moins un mot de fond réellement commun (deux textes français sans rapport atteignent couramment ce score). Le pied de source n'est affiché que si la réponse s'appuie vraiment sur le document.
- **Panne de fournisseur** : erreur traduite et qualifiée ; reprise automatique sur un autre fournisseur configuré si l'erreur est récupérable et que rien n'a encore été affiché (sinon on cumulerait deux réponses). Une clé refusée n'est pas récupérable.
- **Journal de fonctionnement** : ces décisions n'existaient que dans la console, inexploitable au lecteur d'écran ; elles sont consignées et consultables, avec compteur de nouveautés.

### Fonctionnalités Anthropic (25/07/2026)

- **Cache des prompts** : mode automatique — un seul `cache_control` au niveau supérieur, l'API pose et avance le point de rupture. NIMM renvoyant system prompt + 80 messages à chaque tour, le gain est permanent. **Repli obligatoire** : ce champ part sur TOUS les appels, y compris le chat streamé ; un refus 400 le désactive durablement et relance le tour, plutôt que de casser toute conversation.
- **Facturation** : `input_tokens` ne compte que le non-caché → `_anthropic_billable_input()` convertit en équivalent plein tarif, sinon le tableau des coûts devient faux.
- **Confinement multi-fournisseurs** : `cache_control`, `thinking`, `output_config` et `mcp_servers` ne sont posés QUE dans les fonctions Anthropic ; un champ inconnu ferait échouer un appel Mistral. Les sorties structurées sont portées aux providers OpenAI-compat via `response_format` avec allowlist stricte. Test statique permanent.
- **Catalogue de modèles** : `list_models()` interroge chaque fournisseur (cache 1 h) ; l'interface FUSIONNE liste conseillée et catalogue vivant en deux groupes — OpenRouter expose des centaines de modèles, un sélecteur brut serait inutilisable au lecteur d'écran.
- **PDF natif** : `nimm_read_pdf_visual` — le modèle voit la page (tableaux, figures, scans), là où l'extraction locale ne voit que le texte.
- **MCP** : serveurs distants, jeton chiffré et jamais réexposé, https obligatoire, gestion propriétaire ; sans serveur configuré l'appel est strictement inchangé.

### Boucle agentique et ricochets robustes (23-24/07/2026)

- `run_generated()` : exécuter → observer stdout/stderr/fichiers → réparer (échec) ou critiquer (succès) → corriger, borné à `AGENT_MAX_ITERATIONS = 3`. Jamais de nouvel essai après un blocage sécurité, une capacité manquante ou un délai dépassé.
- `critique_result(consigne, code, result)` : verdict JSON `{verdict: ok|insuffisant, motif, conseil}`, fail-open vers « ok » (ne bloque jamais un résultat). Route `POST /api/coanimm/critique`, appelée par l'interface après un run à code retour 0 ; si « insuffisant », réparation + relance bornées par `COANIMM_MAX_REPAIR`.
- Ricochets : `run_workflow_stream()` (générateur SSE) est LE moteur ; `run_workflow()` n'est qu'une enveloppe non-stream (compat `/run`). Réparation/critique par étape (`WORKFLOW_STEP_MAX_ITERATIONS = 2`), arrêt-sur-erreur, capacités = union pré-accordée. Le script réparé ou adapté n'est JAMAIS réécrit dans le bond : la version validée reste la référence.
- Entrée du ricochet (facultative) : `adapt_step_code()` adapte chaque script validé à l'entrée fournie au lancement (sujet, fichier, URL, texte) — même méthode, aucun nouvel import ; repli silencieux sur le script d'origine si l'adaptation est invalide ; capacités re-classifiées à l'exécution.
- Journalisation des ricochets : `_log_workflow_run()` alimente l'historique des tâches (entrée relançable : `kind`/`workflow_id`/`parametre`) et le journal de sécurité, sur les 5 chemins de sortie du moteur ; bouton « ↻ Relancer » dans le panneau Historique.
- Pilotage conversationnel : outils `list_ricochets` / `run_ricochet(nom, entree)` dans la couche tool-calling (coanimm_ops.py) — lancement uniquement sur demande explicite de l'utilisateur, mêmes garanties que le panneau.
- Scripts enregistrés : `run_script_agentique()` applique la même boucle (réparation + critique, bornée à 2 exécutions) et remonte les fichiers produits ; `run_script()` reste la primitive synchrone (permissions + exécution simple).
- Annonce des exécutions planifiées : le worker marque `notifie=False` en fin de run ; `POST /api/coanimm/schedules/notifications` renvoie les exécutions non annoncées ET les consomme (lecture unique) ; l'interface sonde toutes les 90 s et annonce dans la zone aria-live GLOBALE (hors panneau) — un ricochet lancé en arrière-plan ne passe donc plus inaperçu, panneau fermé compris.
- Ricochets planifiés : `schedule_worker()` (tick 30 s, démarré dans lifespan) lance `run_workflow` aux échéances de `coanimm_schedules` (jour + heure, rattrapage le même jour au démarrage) ; gestion réservée au propriétaire ; `schedule_due()` est pure et testée.
- Réglage `coanimm_critique_active` : la vérification du résultat (1 appel IA par exécution) se désactive depuis le panneau CoaNIMM — court-circuit AVANT tout import moteur, verdict « ok » immédiat.
- Tests : `python tests/test_coanimm_agentique.py` — 15 scénarios simulés couvrant moteur, entrée, journalisation et outils de chat.
- Fiabilité des bonds : `_bump_skill_stat()` incrémente `meta.runs_ok`/`meta.runs_err` à chaque étape de ricochet ; `_skill_fiabilite()` (entre -1 et 1) pondère `rank_skills` ; affichée dans le panneau « Bonds enregistrés ».

## Export (export_nimm.py)

`async export_messages(items, fmt)` → `(bytes, filename, mime_type)`

| Format | Mécanisme | Dépendance |
|---|---|---|
| TXT | chaîne UTF-8 | aucune |
| RTF | construction manuelle (escape unicode `\uN?`) | aucune |
| ODT | zip XML (ODF 1.3) | aucune |
| EPUB | zip XHTML (EPUB 3) | aucune |
| DOCX | python-docx | `python-docx` (déjà présent) |
| PDF | fpdf2 | `fpdf2` (ajouté requirements.txt) |
| MP3 | edge-tts, voix `fr-FR-DeniseNeural` | `edge-tts` (déjà présent) |

Route : `POST /api/export` — retourne le fichier en téléchargement direct.

---

## Tests

| Script | Usage |
|---|---|
| `tests/test_memory.py` | 7 groupes, 28 assertions, passe /memorize par groupe. Score référence : 96% sur base vide. |
| `tests/clear_memory.py` | Vide toute la mémoire sauf `predicat=prenom`. Demande confirmation. |
| `tests/auto_fill.py` | 7 scénarios de conversation (littérature, cuisine, sport…). Observe mémoire + OS. |
| `tests/seed_memory.py` | Peuple la DB avec données de test (famille Laurent). |
| `tests/audit_routes.py` | Audit complet des routes API (11 groupes, ~40 assertions). |

---

## Session, profils et appareils de confiance

### Trois façons d'être reconnu (dans cet ordre)

| Voie | Quand | Code demandé ? |
|---|---|---|
| **Identité Tailscale** (`Tailscale-User-Login`) | requête venue de l'extérieur, profil lié (`ts_login`) | non — et l'identité est imposée |
| **Appareil de confiance** (`X-Device-Token`) | machine déjà mémorisée pour un profil | non — le code n'est redemandé qu'au **changement de profil** |
| **PIN de session** (`X-Unlock-Token`) | première fois sur une machine, ou après révocation | oui |

`_ensureUnlocked()` (frontend) les tente dans cet ordre. **Un appareil appartient à un seul profil** : mémoriser un autre profil sur la même machine révoque le jeton précédent (fait côté serveur, dans `/api/users/{id}/unlock`).

### Appareils de confiance (`data/appareils.json`)

- Le navigateur garde un jeton aléatoire long (`nimm-device-token`, localStorage) ; **le serveur n'en stocke que l'empreinte SHA-256**. Le jeton en clair n'existe qu'une fois, au moment où il est créé.
- Fiche : `id`, `user`, `label` (« PC Windows », « iPhone »… déduit du navigateur), `created`, `last_seen` (réécrit au plus une fois par heure, pour ne pas écrire à chaque message).
- **Révoqué automatiquement** si le PIN du profil change (empreinte du PIN mémorisée) ou si le profil est supprimé. Le jeton de session historique (`HMAC` déterministe, identique sur tous les appareils, sans expiration) n'avait aucune de ces trois propriétés.
- **Révocable à la main** : Réglages → Utilisateurs → « Appareils de confiance » — liste des machines, « Oublier », « Oublier tous ». Oublier ne supprime aucune donnée : la machine redemandera simplement le PIN.
- Routes : `GET /api/session/appareil`, `GET|DELETE /api/session/appareils[/{id}]`, et `POST /api/users/{id}/unlock` avec `memoriser: true`. Le namespace `session` est volontaire : `modules/appareils.py` désigne déjà les **notices d'appareils ménagers**, à ne pas confondre.
- Middleware : sur une écriture de chat, un jeton d'appareil vaut déverrouillage **pour son profil uniquement** (`_appareil.get('user') == _target`).
- `data/appareils.json` est **exclu du dépôt** (données locales, comme `users.json`).

### Badge « qui je suis »

`#profil-badge` dans la barre du haut : emoji + prénom du profil actif (emoji seul sur téléphone, nom complet dans l'`aria-label`). Clic → grille « Changer de profil » ; le PIN du profil choisi est alors redemandé. Test permanent : `tests/test_appareils.py` (8 cas, hors-ligne).

## Changelog (sessions récentes)

| Session | Changements clés |
|---|---|
| 08/12/2026 (nettoyage — les doublons de synchronisation Drive) | **Une double synchro de Drive avait semé 136 fichiers « … (1).xxx » dans le dossier ; ils sont retirés, et c'est eux qui bloquaient la suite de tests.** Répartition : `tests` 63, racine 20, `modules` 18, `docs` 10, `modules/masks` 9, `data/prompts` 6, `core` 4, `frontend` 4, `data` 2. **Mesures avant d'agir** : aucun orphelin (chaque doublon avait son original), **aucun doublon plus récent que son original** (tous datent de juin→septembre, les originaux vont jusqu'en décembre), et **aucun n'était suivi par git** (déjà couverts par `* (1).*` / `* (1)`, donc jamais partis sur GitHub). **Les données ont été comparées une par une, pas supprimées en aveugle** : les 8 masques `modules/masks/*` sont identiques à l'original (mêmes clés, mêmes valeurs — seule la mise en forme différait) ; `mlle_liam (1).json` était une version ancienne (l'original a 4 clés de plus et un `system_prompt` refait) ; `nimm_global (1).json` n'avait pas la clé `routing` ; `backup_config (1).json` ne différait que par `last_backup_at` ; les `data/prompts/memoire_*.txt` des doublons sont les vieilles versions de juin/juillet, les originaux ayant été refondus le 02/12. **Filet avant suppression** : `_a_supprimer/doublons_20261208.zip` (1,1 Mo, 136 entrées, intégrité vérifiée, tailles conformes), et le script de suppression refusait de tourner si un seul fichier manquait dans l'archive. **`.git` nettoyé aussi** : 318 `desktop.ini` (artefacts Windows semés par Drive dans chaque sous-dossier) et 12 doublons `(1)` (`refs/heads/main (1)`, `refs/remotes/origin/main (1)`, `logs/…`, `config (1)`, `index (1)`…) — **`git fetch` est réparé** (il échouait sur `fatal: bad object refs/…/desktop.ini`), et `git fsck` ne signale plus aucune corruption (seulement des commits *dangling*, c'est-à-dire les anciens checkpoints). **Preuve du gain** : `python tests/test_coanimm_agentique.py` va désormais au bout — **126 scénarios verts** contre 107 avant, où la suite s'arrêtait sur les doublons (`INSTALLER_NIMM (1).bat` en `0.0.0.0` → faux « faille réseau » ; `hub (1).py` mal encodé → faux « mojibake »). Supprimés au passage : `_fix_mlle_liam.py` (script déjà exécuté) et 5 scripts `_tmp_*`. **Leçon à retenir** : un fichier `.txt` temporaire laissé à la racine du projet fait échouer `test_pas_de_chemin_personnel_dans_le_code`, qui scanne **tous** les `.txt` à la recherche de chemins utilisateur — les journaux de test doivent être écrits **hors du dossier NIMM** (`%TEMP%`). Reste ouvert : `.gdriveignore` ne contient que `data/nimm.db`, d'où la recréation régulière de ces conflits. |
| 07/12/2026 (PDF ouvert depuis l'iPhone — le retour au fil) | **Signalement de Laurent après test croisé : « sur Android, le PDF se télécharge, c'est bon ; sur l'iPhone de Nadia, ouvrir le PDF coince — obligé de fermer NIMM et de le relancer pour revenir au fil ».** Diagnostic : sur iPhone, NIMM tourne en **PWA installée** (`apple-mobile-web-app-capable=yes`, `display: standalone`), qui n'a **aucun bouton retour** ; un lien `target="_blank"` vers un PDF (rendu Markdown du chat) **remplace l'écran de l'appli** sans issue. Correctif **côté client seulement** (`frontend/app.js`) : un intercepteur de clic en **phase de capture** repère tout lien vers `/api/coanimm/files/…` ou `/api/vibe/files/…`, `preventDefault()`, puis déclenche un **téléchargement** (lien `download` ajouté au DOM, clic **synchrone** — un `await` casserait le geste utilisateur exigé par iOS). Marqueur `dataset.nimmTelechargement` pour éviter la récursion (le clic synthétique remonte jusqu'à `document`). Comportement identique à Android sur PC/Android (téléchargement), et couvre TOUS les fichiers produits (PDF, DOCX, HTML…), pas seulement le PDF. Aucun changement serveur, aucune donnée touchée. `node --check frontend/app.js` OK ; contrôle logique des 7 cas de détection + extraction de nom (accents/espaces décodés) OK ; **120 scénarios verts** sur la suite exécutée scénario par scénario — le seul échec restant (`test_audit_lot2`) est un **faux positif** dû à un doublon de synchronisation gitignoré `hub (1).py` (accents mal encodés) : les 40 vrais `.py` sont propres. |
| 07/12/2026 (nettoyage — on retire le détour moteur 2c/OpenSim) | **Marche arrière assumée.** Le « moteur d'animation généré depuis des photos » **n'est pas rentable pour une feature** : on **retire le détour 2c/OpenSim** (outils, pages, planche, rapport `coach_opensim.md`) car **inutilisé par l'appli**, et `docs/coach_anatomie.md` retrouve son état d'origine. Le coach repart sur des **illustrations** (mannequin cohérent) à la place des photos. **Non touchés** : `main.py`, `hub`, `database`, le lecteur, le catalogue, les séances, et le moteur 2D d'origine (`squat.svg`/`pompes.svg`). Les deux lignes du 07/12 ci-dessous (2c, OpenSim) sont donc un détour **abandonné**. |
| 07/12/2026 (mannequin — 2c, premier morceau : squelette bipède v2 + postures élémentaires) | **Nouvelle base du squelette cible, en additif (le moteur en service et l'appli restent intacts).** `gabarit_v2.json` : **bassin racine de pose**, membres indépendants, **pied à 2 segments + orteils ACTIFS (déverrouillés)**, poignet + main distincts ; longueurs et amplitudes issues d'OpenSim (mm→px ×0,107237) ; la **cheville devient sourcée** (la racine n'est plus le pied) ; orteils/main/cou marqués **[E]**. `squelette_v2.py` : cinématique directe (arbre général) + **validation des 7 postures élémentaires** (hanche, genou, cheville, orteils, épaule, coude, poignet) par comparaison aux **signes mesurés par OpenSim** — **7/7 OK**. Page `frontend/coach_anim/postures_v2.html` + lanceur `VOIR_POSTURES_V2.bat`. Rien modifié dans `main.py`/`hub`/`database` ni le gabarit du moteur ; les 137 tests existants sont inchangés. |
| 07/12/2026 (mannequin — OpenSim tranche la phase anatomique) | **On a fait trancher OpenSim 4.5.2, une fois, en environnement isolé (hors dépôt), comme juge externe. Verdict : l'extracteur XML avait raison sur la structure** — longueurs, centres, masses et centre de masse **identiques au 0,1 mm** (fémur 409,6 ; tibia 396,5 ; masse 75,337 kg ; CdG (−86 ; −7,9) en repère bassin). Ce qui change vraiment : (1) **les 8 signes de rotation sont enfin tranchés** (hanche avance, genou recule, cheville monte/dorsiflexion, extension lombaire recule, etc.) ; l'extracteur laissait « ? » pour le genou, la sous-astragalienne et les orteils, à cause d'un **mélange de repères** dans son test de signe. (2) **Le présumé « bug radians » est un faux positif** : retirer `math.radians` des orientations ne change RIEN aux longueurs (écart 0,00 mm) — inopérant sur le gabarit (ChatGPT nuance : la conversion était incorrecte, mais sans conséquence sur les mesures comparées). (3) **J(0)=identité confirmé** pour toutes les vraies articulations (frames coïncident à ≤ 0,03 mm). (4) **`subtalar_angle_r` et `mtp_angle_r` sont `locked=true`** dans le modèle — le doc qui affirmait « aucun locked » est corrigé. **Nouveaux fichiers** : `outils/coach/verif_opensim.py` (juge), `outils/coach/planche_opensim.py` + `frontend/coach_anim/planche_opensim.html` (+ `VOIR_PLANCHE_OPENSIM.bat` ; largeurs de face corrigées : cheville 1,8→77,0, coude 90→160,4, poignet 75→200,1), `docs/coach_opensim.md` (rapport comparatif). **Rien de bougé** dans `main.py`, `core/hub.py`, `core/database.py`, ni le gabarit du moteur. **Décisions** : OpenSim reste la référence numérique hors ligne, jamais une dépendance ; les verrous OpenSim ne sont pas recopiés dans le mannequin (on a besoin des orteils pour les pompes) ; on conserve la distinction mesuré / estimé / simplification NIMM ; on ne perfectionne plus l'extracteur. |
| 06/12/2026 (mannequin — la vérification de l'extraction, et trois erreurs) | **ChatGPT a relu `importer_anatomie.py` et pointé une faiblesse réelle : la composition des transformations.** Vérification faite, **trois erreurs** en découlaient, et deux n'avaient pas été vues. (1) `chaine_neutre()` **additionnait** les translations au lieu de composer : la translation n'était pas **tournée** par l'orientation accumulée du parent, et celle de la **frame enfant** n'était pas **retirée**. La formule correcte est `T_enfant = T_parent · F_parent · F_enfant⁻¹`. (2) `orientations()` n'appliquait que la frame **parente**, en oubliant celle de l'enfant. (3) Et une erreur de fond, découverte en corrigeant les deux autres : **les centres articulaires étaient confondus avec les origines des corps**. Pour la hanche, la frame `femur_r_offset` vaut (0,0,0), donc l'origine du fémur **est** la hanche ; mais pour le genou, la frame `tibia_r_offset` dans le corps tibia **n'est pas à l'origine**. C'est ce qui donnait un fémur de 406,1 mm. **LA PREUVE QUE C'EST CORRIGÉ** : le fémur retrouve **exactement 409,6 mm**, qui est sa valeur déclarée dans le fichier (`femur_r` → genou = (−4,5 ; −409,6 ; −1,8), de norme 409,6) — un **invariant** : la distance entre deux centres articulaires d'un même corps ne dépend pas du repère. **LE SYMPTÔME ÉTAIT BIEN CELUI QU'IL SOUPÇONNAIT** : les deux chevilles étaient à **1,8 mm** l'une de l'autre, ce qui les confondait ; après correction les **orteils sont à 109,8 mm** d'écart et les **acromions à 260,0 mm**, deux valeurs plausibles pour un adulte. Valeurs corrigées : tibia 400,1 → **396,5**, fémur 406,1 → **409,6**, hanche → cheville 809,7 → **806,1**, hauteur de cheville au sol 51,8 → **55,4 mm**. **Le poignet, que je croyais faux, ne l'était pas** : il est bien à 252,5 mm sous le coude, à hauteur de hanche comme sur un humain debout. **TROIS DÉFAUTS DE LA PLANCHE CORRIGÉS AUSSI**, tous signalés par ChatGPT : la vue de face utilisait les **coordonnées de profil** pour ses centres articulaires, les **pieds n'étaient pas dessinés de face**, et le bouton de masquage **ne pouvait pas** agir sur des SVG chargés par `<img>` — un SVG en `img` est isolé du document. La page les inclut désormais **en clair**, et un test Playwright le vérifie : 3 groupes de centres visibles, puis 0 après le clic. **RESTE À CONTRÔLER, et c'est écrit** : les markers `RASH`/`LASH` donnent 340 mm entre eux, ce qui est beaucoup pour des hanches — il faut vérifier dans quels corps ils sont définis ; le **sens du genou** reste non concluant (+5° déplace le tibia latéralement) parce que c'est un **mécanisme à trois rotations** et que le test n'en applique qu'une : on garde notre convention interne sans prétendre avoir vérifié OpenSim ; et les **unités angulaires** des frames sont supposées en degrés, sans référence externe. Si un doute subsiste, la prochaine étape serait d'installer OpenSim **hors ligne** une fois, pour comparer — sans jamais l'intégrer à NIMM. | `python outils/coach/importer_anatomie.py` → rapport complet avec les contrôles croisés ; `python outils/coach/planche.py` → page et trois SVG régénérés ; test Playwright du bouton ; **117 tests inchangés et verts** |
| 06/12/2026 (mannequin — chantier 2b : la planche statique, et deux corrections d'analyse) | **On peut enfin REGARDER le nouveau mannequin.** `outils/coach/planche.py` + **`VOIR_MANNEQUIN.bat`** (double-clic) produisent `frontend/coach_anim/planche_mannequin.html` : trois vues **sans animation** — nouveau de profil, nouveau de face, et l'ancien de profil **ramené à la même hauteur de dessin** pour comparer les proportions et non l'échelle. Les **centres articulaires sont en ambre et masquables** d'un bouton. Aucun moteur cinématique n'est appelé : c'est un jeu de positions en dur, donc le gabarit et ses 117 tests n'ont pas bougé. DEUX CORRECTIONS APPORTÉES PAR LAURENT, et la seconde est une vraie leçon. (1) Les « **531,5 mm** » annoncés pour le tronc étaient la **somme des composantes VERTICALES** (160 + 371,5), pas une longueur : la vraie **somme des deux tronçons** vaut **591,7 mm** (183,1 + 408,6) et la distance directe 541,1 — c'est bien la somme qui doit être supérieure, et elle l'est. (2) **Une distance 3D n'est pas une longueur de segment dans un dessin 2D** : le vecteur hanche → épaule contient **92,7 mm de décalage latéral** qui n'existe pas de profil ; la valeur à retenir est la **projection sagittale, 533,1 mm, soit 57,2 px** (et non 58,0). Le vocabulaire du bras est corrigé au passage : **épaule → poignet = 57,8 px**, la main n'étant **pas mesurée** (le modèle n'a pas de corps distal). TROISIÈME CORRECTION : les signes de rotation sont désormais lus dans **un repère commun**, par composition des orientations des frames ramenée au pelvis — hanche, épaule et coude **avancent** (+5° = flexion), le dos **recule** (extension), la cheville avance et monte (dorsiflexion). Le **genou reste illisible** par cette méthode parce que son mécanisme combine **3 rotations** pilotées par une seule coordonnée ; en revanche sa plage **[0 ; +140]** ne laisse qu'une direction possible, ce qui suffit à fixer le sens. CE QUE LA PLANCHE MONTRE : les jambes **raccourcissent** (99 → 86,8 px), le tronc **s'allonge** (41 → 57,2), les bras grandissent un peu (54 → 57,8). CE QU'ELLE MONTRE AUSSI DE DÉFAUT, et c'est écrit : l'habillage reste une **ébauche** (traits épais et contours, pas de volumes dessinés), de **face les pieds sont presque joints** comme dans le modèle (silhouette en « A »), et le **poignet est placé par estimation** faute d'avoir pu composer son repère. | `python outils/coach/planche.py` → une page et trois SVG ; `VOIR_MANNEQUIN.bat` à la racine ; **aucun code du moteur touché** ; 117 tests inchangés et verts |
| 06/12/2026 (mannequin — chantier 2a : l'extracteur anatomique) | **Premier morceau du nouveau squelette : lire le modèle de référence sans le copier.** `outils/coach/importer_anatomie.py` (nouveau, hors ligne, comme `generer.py`) télécharge RajagopalLaiUhlrich2023 si besoin, calcule les grandeurs utiles, et affiche un rapport en **trois catégories** — `[EXTRUIT]` lu tel quel, `[CALCULE]` composé/fusionné/converti, `[ESTIME]` choisi par nous et signalé — chacune avec son unité et sa convention. **QUATRE ERREURS D'EXTRACTION TROUVÉES ET CORRIGÉES DÈS LE PREMIER ESSAI**, et elles sont instructives : (1) les frames étaient identifiées par leur **ordre** dans le fichier au lieu des sockets `socket_parent_frame`/`socket_child_frame`, ce qui donnait un « avant-bras » de **29,9 mm** ; (2) les **`UniversalJoint`** étaient oubliés, donc les **poignets** — et les mains — sortaient de la chaîne, et le centre de masse se calculait sur **74,422 kg au lieu de 75,337** ; (3) la longueur de l'avant-bras était confondue avec la **distance entre l'ulna et le radius**, qui sont parallèles (252,5 mm et non 29,9) ; (4) le point distal du test de signe était pris juste après l'articulation, or la cheville et le poignet ont leur articulation suivante **à l'origine**, donc un déplacement nul — il faut prendre le descendant le plus lointain. Leçon écrite dans le document : **une donnée juste mal interprétée ressemble exactement à une donnée fausse** ; chaque valeur doit être confrontée à un ordre de grandeur connu. VALEURS RETENUES (centres articulaires) : fémur **409,6 mm**, tibia **400,1**, humérus **286,7**, avant-bras **252,5**, bassin **154,5** entre les deux hanches, épaules **340,0**, hanche → épaule **541,1** en **distance réelle** (et non en additionnant les longueurs, comme le demandait Laurent : la chaîne lombaire n'est pas rectiligne), hanche → cheville 809,7, cheville → métatarses 137,6 ; le pied se mesure en **trois morceaux** parce qu'OpenSim lui donne trois corps (talus, calcn, toes). STATURE : **1 706,5 mm**, mais **ESTIMÉE** — le modèle n'a **aucun marker au sommet de la tête** ; on part de **C7** et on ajoute 250 mm. D'où un **facteur d'échelle unique de 0,107237 px/mm** pour nos 183 px. SÉPARATION DE LA TÊTE : 8 % (6,027 kg) et un centre estimé à 100 mm sous le sommet, avec **recalcul** du centre du tronc restant (20,800 kg) — la vérification `masse × centre` donne un écart de **0,000000**, donc la masse totale et le centre de masse global du modèle sont conservés exactement. SENS DES ROTATIONS vérifié par **test numérique** (+5° appliqués, on regarde où part le segment) et non par les bornes : hanche, épaule et coude avancent nettement ; genou et cheville demandent une lecture plus fine avant de figer `sens`. | L'outil tourne et produit un rapport complet ; le modèle est téléchargé **hors du dépôt** (`%TEMP%`) puis **supprimé** ; aucune donnée brute versionnée (licence du modèle non établie) ; 117 tests inchangés et toujours verts |
| 06/12/2026 (mannequin — l'étude de faisabilité, et d'où viennent nos chiffres) | **Laurent a demandé de vérifier si on ne réinventait pas un travail existant — les fichiers en main, pas les README.** Trois pistes examinées : OpenSim, MyoSim, MS-Human-700. RÉSULTAT : **les trois convergent vers une seule source, le modèle Rajagopal**. MyoSim en est une conversion MuJoCo (« derived from Rajagopal », 29 ddl, 80 muscles, modèles **construits par du code** et non stockés en fichiers) ; MS-Human-700 est un modèle **MuJoCo pour l'apprentissage par renforcement** (assemblage de 4,6 Ko, joints `slide`, 700 muscles, `solimplimit`) ; et `opensim-models/Models/Rajagopal` contient les deux `.osim` de référence (855 et 901 Ko), dont **RajagopalLaiUhlrich2023**, conçu pour la **grande flexion de genou et de hanche** — donc celui qui correspond à un squat. PISTE B RETENUE : **extraire les données, pas le moteur.** Aucun moteur externe dans NIMM, aucune dépendance ajoutée, et le `.osim` n'entre pas dans le dépôt. `docs/coach_anatomie.md` (129 lignes, court exprès) fige la source exacte, la convention, les valeurs, les transformations et la licence. TROIS VÉRIFICATIONS QUI COMPTENT, et deux sont des mises en garde. (1) Les positions neutres valent **0** et correspondent bien au neutre anatomique (hanche debout, genou tendu, cheville à 90°, dos droit) : compatible avec notre champ `neutre`, où l'angle 0 est aussi la position neutre. (2) **Le fichier ne déclare aucun attribut `locked`, `clamped` ni `prescribed`** : ces bornes sont donc des **plages admissibles documentées par les auteurs**, pas des butées imposées par le moteur — exactement la nuance que Laurent soupçonnait, et elle est écrite dans le document. (3) **Le genou est un mécanisme** : une seule coordonnée (`knee_angle_r`) pilote **3 rotations et 3 translations** (genou « gait » avec glissement, plus une coordonnée interne `_beta`) ; le dos et l'épaule ont 3 degrés de liberté chacun. Notre charnière 2D est une **simplification assumée**, désormais écrite. MESURES extraites : fémur **409,6 mm**, tibia **400,0**, humérus **286,3**, avant-bras **235,8**, bassin **154,5 mm entre les centres articulaires des hanches** (la réponse à la question de Laurent : ce ne sont pas des largeurs extérieures), épaules **340 mm** entre centres (la largeur dessinée sera plus grande, ce qui réconcilie les 44 px proposés par ChatGPT), hanche → épaule **531,5** ; total **75,337 kg**, et nos fractions de masse s'y comparent bien (tronc + bassin 50 % contre 51,2 %, pieds 4 % contre 4,15 %). Les centres de masse locaux sont relevés aussi : fémur à 41,5 % du segment, tibia 46,7 %, humérus 57,5 %. **La cheville peut enfin être sourcée** : −50/+50 dans la version 2023, contre −40/+30 en 2016, et le squat à 24° passe — mais **ça ne vaut pas validation anatomique**, comme le note Laurent : c'est un progrès de traçabilité, pas une preuve clinique. LIMITE DITE : la licence du **modèle** n'est pas établie — `opensim-models` n'a aucun fichier LICENSE, et le champ « License » de la page SimTK n'était pas lisible ; on ne versionne donc **aucune donnée brute**, seulement des **valeurs arrondies avec leur citation bibliographique**. | `docs/coach_anatomie.md` ; étude menée **hors du dépôt** (modèle téléchargé dans `%TEMP%` puis supprimé), `git status` propre pendant toute l'étude ; 117 tests inchangés et toujours verts |
| 06/12/2026 (mannequin — chantier 1 : les conventions articulaires) | **Les bornes ne sont plus des réglages maison, ce sont des amplitudes avec une source.** `angle_min`/`angle_max` disparaissent du gabarit, remplacés par quatre champs lisibles **sans lire le code** : `neutre` (direction du segment quand l'articulation est en position neutre), `axe` (`z` en 2D, `x`/`y` pour la 3D), `sens` (`+1` ou `-1`, **la seule conversion** entre anatomie et moteur) et `amplitude` `{min, max, source}` en degrés anatomiques (flexion positive, extension négative). Deux fonctions d'une ligne chacune : `anatomique(seg, a) = sens × a` et `moteur(seg, a) = sens × a` ; `bornes(seg)` en déduit les limites du moteur, et `dans_les_bornes` **affiche les deux lectures** (angle moteur ET angle anatomique) — sans les deux, on ne sait jamais de quoi on parle. CINQ ARTICULATIONS déclarées, et le genou et le coude fléchissent en **sens opposés** dans notre repère, ce qui justifie la convention par articulation plutôt qu'un signe universel qui aurait obligé à en cacher un : cheville (`tibia`, sens +1), genou (`cuisse`, −1, flexion 135), hanche (`tronc`, +1, flexion 120 / extension 30), épaule (`bras`, −1, flexion 180 / extension 60), coude (`avant_bras`, −1, flexion 150). **LA CHEVILLE RESTE NON SOURCÉE, ET C'EST UN RÉSULTAT, PAS UN OUBLI** : la racine est le pied, donc l'angle du `tibia` se mesure dans le repère du pied et dépend de son orientation. Au squat (pied à plat) il vaut 24 ; en pompe (pied posé sur la pointe, tourné de 42°) il vaut 51 à 59. Une amplitude clinique de 20° de dorsiflexion refuserait **les deux**, y compris le squat validé à l'usage. Ce n'est pas un problème d'amplitude mais de **modèle** : la cheville ne pourra être bornée qu'après le chantier du pied à deux segments. Les bornes historiques (−20/+65) sont donc conservées et **marquées « PROVISOIRE, NON SOURCÉE » dans le gabarit, avec l'explication** — on ne les élargit pas, on dit qu'elles ne sont pas encore des limites. Un test **exige une `source`** pour chaque amplitude : une limite sans source n'est pas une limite, c'est un réglage. CE QUI N'A PAS BOUGÉ, et c'était le test décisif de Laurent : **aucune position**. Les valeurs du squat (debout, mi-descente, position basse) et des pompes ont été relevées **avant** la migration, puis vérifiées **après** au millième de pixel par deux tests dédiés — donc les trois tests de référence annoncés **ne sont pas tombés**. Les tests ont été explicitement séparés en « convention » (adaptés : `repos` → `neutre`, plus deux nouveaux sur l'axe/sens/source et sur la conversion 90° = −90) et « physique » (inchangés et toujours verts : squat sans violation, pompes refusées, pied exactement au sol). L'empreinte du modèle passe de `de12eb0cf469` à `fe49a06df072` : le modèle physique a changé **alors que les dessins sont identiques**, ce qui est exactement ce que l'empreinte doit distinguer. Changer la `source` d'une amplitude ne change d'ailleurs **pas** l'empreinte — des mots ne sont pas de la physique — alors que changer sa valeur, si. | `tests/test_coach_mannequin.py` **53 scénarios** (4 nouveaux) ; `tests/test_coach.py` 64 ; `squat.svg` régénéré à l'identique (2 422 octets, positions au millième) ; `pompes.svg` toujours refusé et conservé ; `docs/brief_analyse_pompes.md` régénéré avec les conventions |
| 06/12/2026 (mannequin — chantier 0 : le moteur sait enfin dire NON) | **Premier chantier des fondations livré, et il ne corrige rien : il vérifie.** `outils/coach/contraintes.py` (nouveau) teste le **VOLUME** du corps — des capsules issues d'une section `enveloppe` ajoutée au gabarit — et non des points : c'est la leçon du coude, qui passait 5,1 px sous le sol sans que personne ne le voie parce que la physique ignorait l'épaisseur. Trois contraintes actives : **sol**, **bornes articulaires**, **appuis déclarés fixes** ; et la vérification porte sur **toute l'animation interpolée** (21 instants par intervalle entre deux images), pas seulement sur les positions-clé — parce qu'une animation CSS peut traverser une posture impossible entre deux poses valides. Le tronc reçoit **trois capsules** (bassin 12, taille 9, poitrine 15, chevauchement autorisé : c'est la même matière), choix A retenu par Laurent et ChatGPT contre la capsule unique (qui aurait laissé un coude entrer dans le ventre) et contre le rectangle arrondi (qui aurait ajouté un cas particulier au vérificateur). **LA PREMIÈRE FAUTE TROUVÉE ÉTAIT LA MIENNE** : le pied était modélisé comme une capsule de rayon 7,5 — raisonnable pour un tibia, faux pour un pied — si bien que le pied incliné à 42° s'enfonçait de **5,57 px** dans le sol alors que le contact déclaré, lui, était juste. Autrement dit le volume et le point de contact se contredisaient. Un pied est une **plaque**, pas un tube : son enveloppe est sa **semelle**, entre les deux points de contact, sans rayon. Corrigé dans le gabarit avec l'explication écrite sur place. PORTE UNIQUE : `generer.py` ne calcule plus puis n'écrit plus — il calcule, vérifie, et **n'écrit que si tout est valide** ; `rendu_svg.py` écrit de façon **atomique** (fichier temporaire puis `os.replace`), ce qui évite un SVG à moitié écrit. NON-ÉCRASEMENT : un refus **laisse l'ancien fichier intact**. EMPREINTE du **modèle physique** (12 caractères hexadécimaux : longueurs, rayons, bornes, masses, points de contact) inscrite en commentaire dans le SVG — une couleur ou un commentaire ne la change pas, une longueur ou un rayon si, ce qui permet de dire « ce fichier est périmé » sans le déclarer faux. Le rapport porte les quatre informations demandées : **contrainte, instant, segment fautif et importance**, et **regroupe** les occurrences (vingt instants sous le sol font une seule ligne, la pire). UN TROU FERMÉ AU PASSAGE : `demo.py` réécrivait `squat.svg` et `pompes.svg` sans passer par les contraintes, donc en contournant la porte unique ; il ne produit plus que la page et les vignettes statiques. RÉSULTAT MESURÉ, exactement les quatre démonstrations demandées : le **squat est accepté** (0 violation, 2 422 octets), les **pompes sont REFUSÉES** (« [sol] t=1.00 bras 12.57 px le volume traverse le sol : bas a 222.6, sol a 210.0 », plus `avant_bras`), l'**ancien `pompes.svg` est intact** (comparé octet à octet), et le rapport dit quoi, où, quand, combien. **Les pompes n'ont pas été corrigées** : c'était la consigne — on voulait d'abord le refus. | `tests/test_coach_mannequin.py` **49 scénarios** (9 nouveaux : squat sans violation, pied exactement au sol, pompes refusées avec le bon segment et le bon instant, les quatre champs du rapport, regroupement des occurrences, empreinte insensible au dessin et sensible à la physique, écriture atomique sans `.tmp` résiduel, et **deux tests d'intégration** qui lancent le générateur en sous-processus pour vérifier le code de sortie 1 du refus et la survie du fichier) ; `tests/test_coach.py` 64 ; `demo.py` et `brief.py` régénérés sans erreur |
| 06/12/2026 (mannequin — les décisions de fondations, quatrième échange) | **Le palabre porte : huit décisions arrêtées, sept points ouverts, un seul bloquant.** Tranché : **repère unique mais convention propre à chaque articulation** (`zero`, `sens`, `min`, `max`, `source`) — ChatGPT a raison contre ma proposition de signe universel, le genou et le coude fléchissant en sens opposés, et un signe commun obligerait à en cacher un ; **poignet articulé** (un axe) avec main rigide sans doigts ; épaules **44 px**, bassin **20 px entre les centres articulaires des hanches** (à valider à l'œil) ; budget de **4 sessions** puis bilan, sans obligation de finir dans le délai ; les **80 exercices comme objectif sans obligation**, les photos restant le repli ; **trois variantes graphiques** (A pictogramme épuré, B athlétique stylisé avec muscles ambrés — la préférée —, C anatomique détaillé) comparées sur **exactement la même pose et le même squelette**, sinon on ne mesure pas le graphisme mais trois mouvements. AJOUT STRUCTURANT : **l'enveloppe physique** devient une couche à part entière, entre le squelette (longueurs, articulations) et l'habillage (apparence) — un **rayon par segment**, utilisé par les contraintes, jamais par le dessin. C'est elle qui manquait : l'épaisseur du bras vivait dans `FORMES` (`stroke-width: 15`), donc **la physique ignorait le volume**, et c'est pour cela que personne n'a vu un coude passer 5,1 px sous le sol. Le document passe de 5 à 7 couches (squelette, enveloppe, contraintes, cinématique, intention, habillage, rendu) à dépendance strictement descendante, avec la règle « l'habillage respecte l'enveloppe ». DEUX RECADRAGES : les seuils 3D (10 % / 25 %) redeviennent des **indicateurs**, pas des règles — tous les exercices n'ont pas la même fréquence — et comme **la fréquence réelle n'existe pas encore**, la décision 3D est **reportée après le journal** (étape 6 de la feuille de route), sur des données ; et la règle « une contrainte n'entre que si un exercice l'exige » s'applique aux **ajouts de complexité**, jamais aux contraintes physiques universelles (le sol, l'inversion d'une articulation), avec cette distinction utile : **la règle est universelle, ce qu'elle surveille est déclaré** (les surfaces : le sol, parfois un objet). La contrainte de sol est en outre précisée : elle teste les **capsules**, pas les points, et jamais le SVG. La profondeur est prévue dans la structure de transformation (`{position, orientation, echelle, profondeur, ordre}`) pour qu'une projection 3D n'oblige pas à la redessiner. RESTE OUVERT, et un seul bloque : **le rayon d'encombrement du tronc** (une capsule ne décrit pas un tronc de 41 × 30 ; plusieurs capsules empilées ou un rectangle arrondi). Les six autres : périmètre des collisions au chantier 0, format des deux amplitudes de cheville, priorité « l'habillage cède avant la géométrie » si le poids dépasse 20 Ko, qui porte le rayon (squelette ou enveloppe), deux ou trois variantes réellement dessinées, et la table `muscle → [segments]` qu'exige le style B. | `docs/coach_fondations.md` 579 lignes ; `git status` propre ; **aucune ligne de code touchée** |
| 06/12/2026 (mannequin — le document de fondations, avant la moindre ligne de code) | **Décision de méthode : « palabrer » d'abord — rien n'est adopté tant que Laurent, ChatGPT et Cline ne sont pas d'accord.** Trois échanges ont mis au jour un défaut de fond : le moteur respecte les **longueurs** mais ignore les **contraintes**, et il écrit un SVG fautif en se contentant de le signaler (`generer.py` écrit le fichier AVANT de compter les violations). `docs/coach_fondations.md` fige les définitions. CINQ COUCHES à dépendance strictement descendante : **anatomie** (données), **contraintes** (interdits), **cinématique**, **intention de mouvement**, **rendu**. Deux d'entre elles fuient aujourd'hui : le rendu porte une décision de géométrie (le sol dessiné « 8 px sous la cheville ») et `pompes.json` porte une valeur de dessin (la main remontée de 8 px pour ne pas traverser un trait de 7,5 px de rayon). PRÉALABLE POSÉ : **ce que mesure un angle**. Les bornes actuelles ne sont pas des amplitudes sourçables, parce que chaque segment a son propre vecteur de repos (le pied `(1,0)`, le tibia `(0,-1)`, le bras `(0,1)`) — c'est l'origine du bug des 180° de `ik_vers`. Décision proposée : **un seul repos, hérité du parent**, `0°` = segments alignés, et les bornes deviennent des amplitudes qu'on peut enfin sourcer (genou 0→135°, cheville 20/50°, hanche 120°, coude 145°). MODÈLE MINIMAL : **bassin et deux hanches** (aujourd'hui les deux jambes partent du **même point**, ce qui bloque la vue de face, les jumping jacks et les fentes), **pied à deux segments avec orteils distincts de la cheville**, **main**, et **épaules à 44 px** — trouvaille mesurée : `largeur_epaules` vaut 30 px, soit **16 %** de la stature au lieu de ~24 %. Proportions visées : cuisse 45, tibia 45, tronc 53, bras 34, avant-bras 27, pied 28, tête 24, pour une stature de **183 px** (le jeu proposé par ChatGPT tombe à 1 px de la stature actuelle : il est cohérent). CONTRAINTES bloquantes classées par coût/bénéfice : sol, bornes, appuis fixes **sur toute l'animation interpolée**, longueurs ; **auto-collision différée** (moyen à élevé, gain faible pour un pictogramme). Deux règles de sortie : **porte unique** (aucun fichier avant vérification) et **non-écrasement** (un SVG valide n'est jamais remplacé par un invalide). IK : filtrer **par contrainte** et pas seulement par bornes, puis intention, puis continuité — la **continuité ne valide jamais** une position invalide, et s'il ne reste aucune solution valide on **lève** au lieu de prendre « la moins mauvaise ». NOMBRE D'IMAGES calculé, plus fixé : mesure faite, l'appui glisse de **2,42 px** entre deux images s'il n'y en a que deux, **0,68** à trois, **0,19** à cinq, **0,09** à sept ; plafond 24 images et budget de poids (<15 Ko visé, 40 Ko maximum). EXTENSIBILITÉ 3D sans 3D : le noyau sort des **transformations absolues** et le rendu les convertit, si bien qu'une projection 3D produirait les mêmes transformations sans réécrire le rendu ; `view` devient une **caméra**. CRITÈRE DE PASSAGE À LA 3D **chiffré** (part du catalogue non représentable en 2D : <10 % on reste, 10-25 % prototype, >25 % la 3D devient la cible) — les pompes n'en sont **pas** un bon critère, et un banc d'essai 2D les remplace : jumping jack, rotation du buste, fente latérale. HABILLAGE GRAPHIQUE lancé **en parallèle** sur une pose statique, en trois variantes maximum : il doit être **produit par du code** (formes paramétrées par segment) et non dessiné à la main, sinon les 80 exercices redeviennent 80 dessins. **Rien n'a été codé** : le document attend la relecture de Laurent et de ChatGPT, et six questions restent à trancher. | `docs/coach_fondations.md` — 445 lignes, 11 sections ; `git status` propre, **aucune ligne de code touchée** ; deux scripts de mesure jetables écrits puis supprimés ; encodage UTF-8 strict vérifié sur les quatre documents |
| 06/12/2026 (mannequin — le brief d'analyse, et les proportions mesurées) | **Demande de Laurent : « j'ai jeté un œil, ça n'est pas tout à fait ça encore » — et il veut transmettre le code à un autre modèle pour l'aider à corriger.** Plutôt que de recopier six fichiers à la main (un document faux dès la prochaine modification), c'est un outil qui les assemble : `outils/coach/brief.py` écrit `docs/brief_analyse_pompes.md` en lisant le code sur le disque, en recalculant les mesures et en posant les questions à trancher. Il contient le squelette (`gabarit.json`), l'IK (`cinematique.py`), le moteur biomécanique (`equilibrage.py`), la résolution des appuis fixes (`poses.py`), le JSON des pompes, le JSON du squat **corrigé** (angles demandés vs angles effectifs, avec les positions) et le générateur SVG (`rendu_svg.py`) — plus, en tête, le piège de nommage (`points['cuisse']` est la HANCHE) qui ferait faire des contresens à un relecteur. DEUX TROUVAILLES SORTIES DE LA FABRICATION, chiffrées. (1) **Les proportions** : la stature réelle du dessin est de **184 px** ; comparée aux ratios anthropométriques usuels (Drillis & Contini), le **tronc est 12 px trop court** (41 au lieu de 53) et le **bras 6 px trop court** (28 au lieu de 34), tandis que la cuisse (+5) et le tibia (+4) sont trop longs, le pied faisant **22 %** de la stature (référence ~15 %) et la tête **15 %** (~13 %). C'est le candidat le plus solide pour le rendu « massif » que Laurent voit, et il explique aussi le point suivant. (2) **Le coude passe 5,1 px SOUS LE SOL** en position basse (y = 215,1 pour une ligne de sol à 210,0), avec un trait de 15 px de large ; remonter le bassin pour le sauver annulerait l'amplitude du mouvement — donc c'est bien la **longueur du bras** qui bloque, la même cause qu'en (1). Ajouté au passage : `outils/coach/captures.py`, qui photographie **le SVG livré** à un instant donné (positions haute et basse par défaut) et range les PNG dans `docs/captures/` ; deux pièges y sont consignés (régler `currentTime` pile sur la durée d'une animation `infinite` reboucle au début de l'itération suivante ; `add_style_tag` échoue sur un SVG autonome, qui n'a pas de `<head>`). **Rien n'a été « corrigé » dans le dessin** : les deux défauts sont mesurés, documentés et laissés à la décision, conformément à la règle « c'est le moteur qu'on améliore, pas le dessin qu'on maquille ». | `python outils/coach/brief.py` → **67 177 octets**, 1 806 lignes ; `tests/test_coach_mannequin.py` **40** scénarios (dont un test qui **fige le défaut du coude** pour qu'on ne l'oublie pas) et `tests/test_coach.py` 64 au vert ; 4 captures relues dans `docs/captures/` (pompes haute/basse, squat debout/bas) ; encodage UTF-8 strict vérifié sur les nouveaux fichiers ; `node --check frontend/app.js` OK |
| 06/12/2026 (mannequin — les pompes, premier exercice à deux appuis fixes) | **Choix de Laurent : commencer le banc d'essai par les pompes, « le test le plus dur : si ça passe, le reste ira, et on saura tout de suite où le 2D s'arrête ».** L'exercice a cassé quatre choses dans le moteur, toutes corrigées **à la source** et jamais dans le dessin. (1) **Le pied ne savait pas se poser sur la pointe** : `points_contact` (talon, pointe) entre dans le gabarit, et la racine accepte une **orientation**, propagée dans toute la chaîne puisque les angles sont relatifs au parent. À plat, le calcul redonne exactement `bas_du_pied` : le squat ne bouge pas d'un pixel (empreinte identique). (2) **Les bornes articulaires venaient du squat** et refusaient une pompe : cheville portée à **−20 / 65°** (extension plantaire réelle en appui sur la pointe), genou à **+5°** (quelques degrés d'hyperextension sont normaux, et une jambe tendue doit tomber sur 0), dos à **−25°** (une planche, dans un modèle 2D sans bassin, dessine un tronc de −10 à −20°). Chaque élargissement est justifié **dans le gabarit**, pas dans un commentaire de mouvement. (3) **L'IK ignorait le sens de repos des segments** : `ik_deux_segments` raisonne « vers le haut », or le bras **pend**. `ik_vers()` convertit les **180° d'écart** entre les deux conventions, à un seul endroit, et un test vérifie qu'un bras pendant donne bien 0° et non 180°. (4) **Une seule racine fixe, le pied** : `outils/coach/poses.py` ajoute les **appuis multiples** — les orteils et la main sont fixes, **le bassin devient le paramètre du mouvement**, la jambe est résolue par IK depuis la cheville (déduite de l'appui du pied) et le bras depuis l'épaule jusqu'à la main. Un mouvement peut donc déclarer `"mode": "appuis"` et ne contenir **aucun angle** ; un test l'exige. RÉSULTAT MESURÉ : main atteinte à **0,00 px**, orteils immobiles, coude qui se plie de **42°** (avant-bras −54,6 → −96,5°), jambe quasi tendue (cuisse −6 → −13°), centre de masse à **55-56 %** du segment entre les deux appuis, SVG de **3 278 octets**, XML valide, sans script. L'interpolation porte sur les **positions** et non sur les angles : à **15 images** au lieu de 7, la main ne bouge pas d'un millième de pixel. **BUG TROUVÉ AU PASSAGE, et il mentait depuis le début** : le rapport du squat affichait la main **26 px trop bas** et les orteils **11 px trop loin**, parce que `points[nom]` est déjà l'articulation **distale** du segment et que `point_du_bout` ajoutait une longueur entière. Le dessin était juste ; c'était le diagnostic qui était faux. Deux pièges consignés : régler `currentTime` pile sur la durée d'une animation `infinite` reboucle au début de l'itération suivante (deux captures identiques — ce n'était pas le SVG), et le bout arrondi du bras fait 7,5 px de rayon (la main est donc déclarée **8 px au-dessus** des orteils, sinon le bras traverse le sol). RESTE, ET C'EST À L'ŒIL DE LAURENT : en planche, jambe, bassin et tronc s'alignent et, sans contour, le corps ressemble à une seule masse. C'est un défaut de **style**, pas de cinématique — et il toucherait aussi le squat, donc on n'y touche pas sans son accord. | `tests/test_coach_mannequin.py` **39 scénarios** (12 nouveaux : points de contact, orientation de la racine, normalisation des angles, IK avec sens de repos, appuis fixes sur 7 et 15 images, équilibre entre appuis, cadre 320×240, pose impossible qui **lève**) ; `tests/test_coach.py` **64 scénarios** ; `python outils/coach/generer.py pompes` → **0 violation** ; squat régénéré à l'empreinte près (2 392 octets) ; captures Chromium des positions haute et basse sur `frontend/coach_anim/pompes.svg` |
| 06/12/2026 (coach sportif — le chat propose une séance et Laurent valide) | **Essai réel de Laurent, et cette fois tout le chaînon tient : « Ça fonctionne. Il me fait une liste d'exercices, puis me demande si je suis ok pour la lancer. Bingo ! »** Autrement dit, le modèle **a bien appelé l'outil** `proposer_seance`, `modules/coach.py` a composé une séance depuis les 80 exercices, et le modèle a présenté la liste en français avant de demander l'accord — exactement le flux en trois temps décidé par Laurent. C'est le point que je ne pouvais pas garantir à sa place : un modèle peut ignorer un outil et répondre en texte. Il ne l'a pas fait. AVANT D'Y ARRIVER, UN DÉTOUR INSTRUCTIF, et il n'avait rien à voir avec le coach : le chat rendait `404 Not Found` sur `http://localhost:11434/api/chat`. Diagnostic en trois lectures, pas en supposition : le fournisseur de chaque profil (`deepseek` partout), puis le mode local, puis les modèles réellement installés dans Ollama. CAUSE : sur le profil de Laurent, `local_mode` était **activé** — et `hub.py` ligne 293 fait `_provider = 'ollama' if local_mode else routing['chat']`, donc le chat ignorait DeepSeek et partait sur Ollama avec le modèle `llama3.1:8b`, **qui n'est pas installé** (Ollama répond 404 quand le modèle demandé n'existe pas ; les modèles présents étaient `qwen3.5:4b`, `qwen3.1-abliterated:8b`, `gemma4:latest` et `deepseek-v3.1:671b-cloud`). Laurent a désactivé le mode local, vérifié en base (`local_mode = 'false'`, `provider = 'deepseek'`), et le chat est reparti. **LA CONFUSION ÉTAIT DE NOTRE FAUTE** : il avait compris que ce réglage ne concernait que l'OCR, parce que le libellé disait « Inférence (via Ollama) et OCR (Tesseract) » en mettant les deux au même niveau, et que « inférence » ne dit pas « tout le chat ». CORRIGÉ dans `index.html` : « **Tout le chat** passe par Ollama, et les textes par Tesseract : rien ne sort de ta machine », avec l'`aria-label` aligné. Piège signalé au passage : `deepseek-v3.1:671b-cloud` est un modèle **cloud** installé dans Ollama — le choisir en mode local enverrait quand même les messages chez DeepSeek, l'inverse du but. |
| 06/12/2026 (coach sportif — le chat sait enfin demander une séance) | **Retour de Laurent après essai avec le téléphone de Nadia : « il ne lance pas d'exercice quand on le demande en texte dans le chat. Peut-être que c'est normal si on n'a pas branché le truc. »** Exactement normal : le module coach existait, la route HTTP existait, le bouton 🏋️ l'appelait — mais **aucun outil du chat ne le connaissait**, donc le modèle improvisait en texte. C'était l'étape 5, non faite. **Flux retenu par Laurent, en trois temps** : comprendre (extraire durée, type, zone, niveau de la phrase, ou laisser le coach choisir), proposer (récap en français), puis **seulement après accord** donner accès au bouton « C'est parti ». LIVRÉ. `core/hub.py` : deux outils déclarés dans `NIMM_TOOLS` — `proposer_seance(duree_min, types, zones, mots, niveau)` et `valider_seance()` — et traités dans `_execute_tool`. **C'est le modèle qui extrait les critères** (tool calling), pas des expressions régulières : c'est plus juste, et la description de l'outil lui interdit de deviner une durée ou une zone au hasard. Ce qu'il n'a pas compris reste vide, et `modules/coach.py` applique les défauts. Le plan composé est **gardé en mémoire par fil** (`_SEANCES_PROPOSEES`, borné à 40 entrées) et résumé au modèle par `texte_seance()`. DÉCISION TECHNIQUE QUI COMPTE : le plan ne voyage **pas** par un tag écrit par le modèle, mais par un **ContextVar + événement SSE** (`data: [SEANCE]{…}`) — exactement le mécanisme déjà utilisé pour les citations web. Raison : un modèle peut oublier un tag, l'écrire de travers ou le reformuler ; ici c'est le code qui décide, donc **le bouton ne peut apparaître qu'après un vrai `valider_seance`**. Un « oui » sans proposition ne produit pas de carte vide : l'outil **refuse** (« Appelle d'abord proposer_seance »). `frontend/app.js` : `_afficherCarteSeance()` construit la carte (liste, durées, total) et un bouton **« C'est parti »** qui ouvre le lecteur, désactivé après le clic, avec la note « Rien ne démarre tant que tu n'as pas cliqué ». `frontend/styles.css` : styles de la carte. DEUX GARDE-FOUS PERMANENTS ONT ATTRAPÉ DE VRAIES OMISSIONS, et c'est le fait marquant de la session : (1) `test_outils_en_live_cables` a refusé les deux outils tant qu'ils n'avaient pas d'**étiquette française** dans `LIVE_NOMS_OUTILS` — en mode Live, un outil sans étiquette serait annoncé par son nom technique (« proposer_seance ») ; (2) `test_banc_retenue_coherent` a refusé les deux outils tant qu'ils n'étaient pas **rangés dans un camp** du banc d'essai de la retenue — ils sont en `OUTILS_CONSULTATION`, à juste titre : composer une séance n'écrit ni en base ni sur le disque. Aucun des deux oublis n'était visible en écrivant le code. PIÈGE DE TEST RENCONTRÉ ET CONSIGNÉ : `asyncio.run()` exécute la coroutine dans une **tâche dont le contexte est une COPIE**, donc un `ContextVar` posé par l'outil ne remonte pas au test — ce n'est pas un défaut du code (dans le vrai flux, l'outil et le stream vivent dans la même tâche), et le test vérifie donc le code plutôt que l'effet. TESTS : `tests/test_coach.py` passe de 54 à **64 scénarios** (dont le refus de validation sans proposition), `tests/test_coanimm_agentique.py` **126 scénarios** au vert. **Il faut REDÉMARRER NIMM** : les outils sont déclarés au chargement de `hub.py`. |
| 06/12/2026 (mannequin — le moteur CHERCHE l'équilibre, il ne le constate plus) | **Retour de Laurent, qui transforme le chantier : « il nous manque une notion : la recherche de l'équilibre, plutôt que la simple vérification. Un humain adapte l'inclinaison de son tronc, la position de son bassin, la flexion de ses chevilles. »** Et la consigne qui vaut pour tout : **« ce que je ne voudrais surtout pas, c'est que tu corriges simplement les angles du squat pour que le résultat soit visuellement meilleur. C'est le moteur qu'on cherche à améliorer. »** Cinq pistes données, cinq traitées. (1) **CM pondéré, pas une moyenne d'articulations** : vérifié par comparaison — le barycentre pondéré donne y=**108**, une moyenne d'articulations donnerait **95**, soit **13 px d'écart** ; le poids du tronc (50 %) sert donc vraiment, et un test le contrôle désormais. (2) **Base d'appui selon les contacts réels** : `base_appui()` accepte `{talon, pointe}` ; sur la pointe le talon ne porte plus, et **aucun contact lève une erreur** (« c'est une chute »). (3) **Marge de stabilité** : `score()` rend `dans_base` (survit), `dans_zone` (tient bien), `ecart` (distance normalisée) et `marge` (pixels jusqu'au bord). (4) **Ajustement automatique** : `equilibrer()` **avance ou recule le bassin** par balayage de 141 positions, recalcule la jambe par **IK**, et garde le buste solidaire de la cuisse — c'est le geste d'un humain qui se rattrape. (5) **Vérification sur tout le mouvement** : `cycle()` échantillonne **26 instants** entre les positions-clé et mesure l'équilibre à chacun, au lieu des seules clés. UNE ERREUR DE MA PART CORRIGÉE PAR LA MESURE : ma première cible (55 % de la base, « le milieu du pied ») déclarait **la position debout elle-même déséquilibrée** — la cheville est déjà à 27 % de la base, et le centre de masse humain tombe à peine en avant d'elle. Cible ramenée à **40 % ± 18 %**. RÉSULTAT SUR LE SQUAT : debout 161,4 (rien à faire), mi-descente **151,9 → 166,8** (bassin +15 px, tibia 12 → 23,7°, cuisse −45 → −49,6°), squat bas **154,3 → 166,5** (bassin +12 px, tibia 24 → 37°). **26 instants vérifiés, 0 hors zone.** Le bassin passe de x=134 à x=146 en position basse : le squat n'est plus « assis en arrière ». CE QUE LE MOTEUR NE FAIT PAS, ET QUI EST TESTÉ : il ne change **pas la hauteur du bassin** (la profondeur du squat est conservée), il ne sort jamais des bornes articulaires, et surtout il **ne retouche pas le JSON** — un test vérifie que le fichier brut **reste** déséquilibré, ce qui interdit à quiconque de « corriger » les angles à la main pour faire joli. C'est la consigne de Laurent, transformée en garde-fou. LIVRÉ : `outils/coach/equilibrage.py` (base, zone, score, solveur, cycle, `mouvement_equilibre`), `generer.py` qui équilibre **avant** de générer et rapporte les 26 instants, `demo.py` qui montre le résultat du moteur (et non la posture brute), et la démo régénérée. TESTS : `tests/test_coach_mannequin.py` passe de 19 à **27 scénarios**. RESTE OUVERT, dit franchement : le solveur ne déplace que le bassin en x (le buste suit la cuisse, il ne l'ajuste pas lui-même), les **appuis multiples** des pompes demanderont une IK à quatre contacts (banc d'essai de l'étape 3), et la perte d'équilibre **volontaire** (fente, montée sur chaise) se déclare par `corriger=False`. |
| 06/12/2026 (mannequin — le centre de masse : Laurent avait raison, et j'avais tort de le classer « bonus ») | **Retour de Laurent devant la page de démonstration : « le seul petit bémol, c'est le centre de gravité. Sur la mi-course, le corps tomberait en arrière. »** Il a raison, et **j'avais tort** : au § 3.2 de `docs/coach_mannequin.md` j'avais classé le centre de masse en « bonus de diagnostic, jamais contrainte bloquante », par crainte du puits sans fond. C'est l'œil de l'utilisateur qui a rattrapé mon erreur de jugement, pas mes tests. MESURÉ : barycentre des segments avec les fractions de masse anthropométriques (tronc 50 %, cuisses 20 %, tibias 9 %, tête 8 %, bras 9 %, pieds 4 % ; **la somme fait exactement 1**, ce qui est testé). Résultat : debout le centre de masse est à **161,4** (marge +11,4 px), à **mi-descente 151,9** (marge **+1,9 px**) et à **squat bas 154,3** (+4,3 px) — alors que le talon est à 150 et la cheville à 161. **Sur les deux positions de squat, le centre de masse est DERRIÈRE la cheville.** Dedans au sens strict, en train de tomber en pratique : exactement ce que Laurent a vu. LA CORRECTION PAR LES ANGLES EST IMPOSSIBLE, et c'est démontré par balayage : pour recentrer à mi-descente il faudrait un tronc de **100 à 120°** (buste couché), et à la position basse **même 140° ne suffit pas** (le centre plafonne à 160,9, encore derrière la cheville). La cause est **structurelle** : la cinématique reçue de la maquette place la hanche à **x = 134**, soit **27 px derrière la cheville** — un squat « assis en arrière ». Aucun réglage du buste ne le redresse, parce que le problème est dans la jambe et le bassin. **LA VRAIE SOLUTION est celle que j'avais écrite au § 6 puis abandonnée en suivant la maquette de ChatGPT : paramétrer le BASSIN et laisser l'IK calculer la jambe.** On donne la position de la hanche, on fixe la cheville, le moteur en déduit les angles : on **place** le corps au lieu de l'espérer, et une position intenable est **dite** au lieu d'être dessinée. **L'étape 2 doit donc commencer par là**, pas par « animer le squat » — animer un mouvement déséquilibré ne fait que rendre le défaut plus visible. LIVRÉ DÈS MAINTENANT : `centre_de_masse()` et `equilibre()` dans `cinematique.py`, les masses dans `gabarit.json`, la **croix du centre de masse avec fil à plomb et base de sustentation** sur la démo (vert ou rouge), un **seuil de 15 % de la longueur du pied** (6,1 px) dans `generer.py` — en dessous, la posture est une **violation** avec sa distance, et le rapport du squat en signale **deux** (t = 0,5 et t = 1). TESTS : `tests/test_coach_mannequin.py` passe de 15 à **19 scénarios**, dont un qui **fige le défaut connu** (mi-descente sous le seuil) : le jour où le mouvement sera corrigé, ce test deviendra faux et il faudra le mettre à jour — c'est voulu, ce sera une bonne nouvelle, pas une régression. |
| 06/12/2026 (mannequin articulé — étape 1 : la fabrique tourne, et elle retrouve la maquette) | **Laurent a donné le feu vert, et l'étape 1 est livrée le même jour.** Une chaîne complète remplace 80 dessins à la main : un **gabarit** de 8 segments, une **cinématique** (directe depuis le pied, plus une **IK à deux segments** par loi des cosinus), un **rendu SVG**, un **générateur en CLI** et une **page de démonstration**. LIVRÉ : `outils/coach/gabarit.json` (longueurs, **vecteur de repos par segment**, bornes articulaires), `cinematique.py`, `rendu_svg.py`, `generer.py` (mouvement → SVG + rapport de violations), `demo.py` (3 postures × 2 vues + l'animation), `modules/coach/mouvements/squat.json` (signes unifiés), `frontend/coach_anim/` (SVG versionnés, 1,2 à 2,4 Ko) et `tests/test_coach_mannequin.py` (**15 scénarios**, sans navigateur ni réseau). RÉSULTATS MESURÉS : longueurs de segments **constantes à 1e-6** sur tout le cycle ; **le pied ne bouge pas** (il est la racine, sans angle) ; la géométrie **retrouve la maquette de ChatGPT au demi-pixel** (genou 161/158, hanche 161/108, épaule 161/67) ; le SVG fait **2 392 octets**, XML valide, sans script ni ressource externe, avec un repli « animations réduites » qui fige la position basse ; l'**IK atteint sa cible au dix-millième de pixel** et **lève** quand la cible est hors de portée au lieu d'allonger un segment. QUATRE BUGS TROUVÉS EN CONSTRUISANT, chacun instructif : (1) **le pied transmettait sa longueur** (41 px) comme s'il était un segment de chaîne — tout le corps décalé de 41 px, corrigé en ne transmettant rien depuis la racine ; (2) **le cou était dessiné dans le mauvais repère** (forme recopiée de la maquette où elle est relative à la hanche), il flottait 46 px trop haut ; (3) **le repli « animations réduites » visait `tibia` au lieu de `.tibia`** — un point manquant, et la règle ne s'appliquait à rien (c'est maintenant **testé**) ; (4) **le `<style>` d'un SVG inline est global au document** : les trois postures de la démo partageaient classes et `@keyframes`, la dernière écrasait les autres, chaque vignette montrait un instant différent du même mouvement — d'où le passage à **des fichiers séparés en `<img>`**, ce qui valide au passage la contrainte « doit fonctionner dans une balise `img` ». Un cinquième piège, de ma part : un `%` mêlé à des `+` dans une seule expression Python ne formate que le dernier morceau (corrigé en formatant chaque morceau séparément). TROIS POINTS LAISSÉS EN SUSPENS, dits franchement : le **bras** en deux segments montre une rupture au coude (un contour unique demanderait une autre technique), la **tête** paraît légèrement détachée (le cou fait 8 px), et la **hauteur totale** (179 px) est sous les 200-210 px du brief. **L'étape 1 n'est pas close : c'est le regard de Laurent sur `frontend/coach_anim/demo_mannequin.html` qui tranche**, et qui décide si on passe à l'étape 2 ou si on garde les photos — c'est le critère d'arrêt écrit au § 7. |
| 06/12/2026 (coach sportif — la maquette de ChatGPT, mesurée au lieu d'admirée) | **Laurent fournit la définition JSON du squat et le SVG produit par ChatGPT (`docs/squat_nimm.svg`).** Verdict : **c'est une très bonne base, meilleure que mes deux tentatives, et on part de là**. Ce qui est vérifié, pas supposé : **1 923 caractères** (~2 Ko, donc 160 Ko pour 80 exercices), XML valide, **aucun script**, `prefers-reduced-motion` géré qui fige la position basse, groupes articulés imbriqués, et de vraies formes — pied et torse en courbes de Bézier, tête en ellipse proportionnée, bras avec contour. **Les appuis fixes sont TENUS, au pixel** : mesuré dans Chromium, le pied donne `x=151,71 / y=200` aux quatre instants du cycle. C'était la promesse la plus importante de la proposition, et c'est la seule qui ne se voyait pas à l'œil. SEPT DÉFAUTS RELEVÉS, dont trois mesurés : (1) **le pied flotte 3 px au-dessus du sol** — il occupe y=200 à 215, la ligne de sol est à 218 ; (2) **les signes du JSON et du SVG ne concordent pas** — le JSON dit `knee: 94` et `shoulder: 90`, le SVG applique `thigh: -94` et `arm: -90`, convention implicite recopiée à la main qui produira des incohérences sur 80 exercices ; (3) le format **ne dit pas** que les angles sont relatifs au segment parent, alors que le SVG le prouve (les rotations se cumulent : `thigh −94°` dans `shin +24°` donne une cuisse à −70° du sol) ; (4) **aucune borne articulaire** — rien n'empêche `knee: 300` ; (5) **le tibia est grisé** alors qu'il n'y a qu'une jambe dessinée : l'œil lit un membre en arrière-plan qui n'a pas de jumeau ; (6) `"view": "side"` là où la convention dit `profil` ; (7) le pied est peu lisible debout, le tibia semblant sortir du talon. LE POINT LE PLUS IMPORTANT, et il n'est pas dans le fichier : **le JSON et le SVG ne sont reliés par aucun code**. Les angles du CSS ont été recopiés à la main depuis le JSON (2800 → 2.8s, pingpong → paliers 0/50/100, `fixed_contacts: feet` → pied sans animation). C'est une **maquette**, pas une fabrique : pour 80 exercices il faut le générateur, et c'est exactement l'étape 1-2 du plan. DÉCISION QUI EN DÉCOULE, et elle est bonne : **la maquette devient le test de référence**. Si le générateur reproduit ce SVG à partir du JSON, il est juste — c'est un test de non-régression gratuit et redoutable, bien meilleur que « ça a l'air joli ». L'étape 1 est donc reformulée : extraire le gabarit de la maquette (tibia 49, cuisse 50, tronc ~53, tête 24×28, pied 36×15, bras 54, épaule à 41 du bassin), écrire squelette + cinématique + rendu pour retrouver exactement ces positions, corriger les sept points, et vérifier que le SVG généré reste identique à la référence. Analyse complète dans `docs/coach_mannequin.md` §10. Aucun code écrit : la validation de Laurent est attendue avant l'étape 1. |
| 06/12/2026 (coach sportif — la proposition de ChatGPT analysée, et un désaccord assumé) | **Laurent apporte la réponse de ChatGPT à mon brief : un mannequin articulé universel et un moteur biomécanique, plutôt que 80 dessins.** Verdict : **architecture acceptée**, et une raison précise — je dessinais des POSITIONS, donc chaque exercice était un travail neuf avec ses propres erreurs ; une fabrique change l'échelle du problème. Les trois points qui la rendent juste : la séparation en quatre couches (squelette / moteur / définitions / rendu), la règle « le JSON ne contient aucune instruction de dessin SVG » (sans elle, 80 fichiers incompatibles en six mois), et les **contacts fixes** (mes pieds glissaient sans que je l'aie même identifié). **CHATGPT A RAISON CONTRE MOI, et c'est écrit noir sur blanc** : ma règle « le genou ne doit jamais dépasser la pointe du pied » est **fausse** — c'est une croyance de salle de sport, pas de la biomécanique, et je l'avais recopiée sans vérifier, exactement le défaut que ce projet doit éviter. Ce qui reste vrai n'est pas la même chose : dans mon dessin le **tibia repartait vers l'arrière** depuis un genou placé absurdement en avant. Les invariants à coder sont donc **mesurables** : longueur de segment constante, sens de flexion respecté, appui fixe qui ne glisse pas. TROIS POINTS TEMPÉRÉS, avec argument. (1) **L'ambition esthétique est le vrai risque du projet**, pas la cinématique : un moteur parfait avec un rendu en bâtons ne conviendra pas, un rendu superbe avec une cinématique fausse sera pire que les photos — d'où la validation du **style sur une image statique AVANT** tout le reste. (2) **Centre de masse et équilibre** : calculés et affichés dans l'outil de diagnostic, **jamais** utilisés comme contrainte bloquante ; le squelette doit pouvoir dessiner une posture bancale. Pourquoi : l'utilisateur regarde un pictogramme à deux mètres, il ne vérifie pas un polygone de sustentation, et c'est un puits sans fond. (3) **Pas de squelette 3D pour l'instant** : 2D par vue déclarée (`profil` ou `face`), avec miroir pour la symétrie et assombrissement des membres arrière pour la profondeur. MÉTHODE RETENUE : **le bassin est le paramètre du mouvement, les membres sont résolus par IK à deux segments** (loi des cosinus, solution choisie explicitement — genou vers l'avant, coude vers l'arrière). Pourquoi pas une IK globale à quatre contacts : une chaîne fermée est instable et inexplicable quand elle échoue ; en paramétrant le bassin, chaque membre redevient une formule. **Refus explicite de tricher** : jamais ajuster une longueur, déplacer un contact fixe ou ajouter un décalage visuel pour faire passer une posture — si c'est impossible, le générateur le dit. CONVENTIONS FIGÉES avant tout code : repère SVG (`y` vers le bas), angles en degrés dans le repère du parent, `0°` vers le bas, horaire positif, hiérarchie bassin → tronc → membres, vue déclarée par exercice. ARBORESCENCE : `outils/coach/` (gabarit, squelette, cinématique, contraintes, rendu SVG, générateur, démo) — **outil de fabrication, pas un service** : rien ne s'exécute pendant une séance, NIMM affiche un SVG déjà produit ; `modules/coach/mouvements/squat.json` ; `frontend/coach_anim/squat.svg` **versionnés** (texte, quelques Ko, relisibles en diff). PLAN EN 5 ÉTAPES AVEC **CRITÈRE D'ARRÊT** : (1) mannequin statique en 4 postures, deux modes d'affichage — **si le style ne convainc pas Laurent, on s'arrête là** et on garde les photos ; (2) IK jambe + squat animé ; (3) banc d'essai pompes / jumping jack / fentes / dips / étirement ; (4) intégration par un champ `animation` dans le catalogue ; (5) les 80 par lots. SIX DIFFICULTÉS ÉCRITES D'AVANCE : le pied est une surface et pas un point ; les keyframes CSS ne connaissent pas l'IK (résolution au précalcul, 12 à 20 positions) ; les quatre appuis des pompes seront le test le plus dur ; la vue de face est plate en 2D ; le rendu avec volumes est là que le style se gagne ; le poids se mesure à chaque étape. TESTS PRÉVUS (`tests/test_coach_mannequin.py`) : longueurs constantes à 1e-6, angles bornés, contacts fixes à moins de 0,5 px, rien sous le sol ni hors cadre, poids inférieur à 40 Ko, XML valide, aucun script ni URL externe, `prefers-reduced-motion` présent. Et une phrase qui compte plus que les tests : **un fichier techniquement valide mais laid ou trompeur n'est pas un livrable.** Aucun code écrit : l'analyse est dans `docs/coach_mannequin.md`, la validation de Laurent est attendue avant l'étape 1. |
| 05/12/2026 (coach sportif — le brief d'animations, pour aller chercher mieux ailleurs) | **Demande de Laurent : « je vais mettre à l'épreuve ChatGPT. Est-ce que tu peux faire un petit topo sur ce qu'on vise pour les animations, pour remplacer les photos ? Je lui donnerai le lien de NIMM sur Google Drive. »** Livré : **`docs/brief_animations_coach.md`**, 11 sections, écrit pour être lu par une IA qui n'a aucun contexte de nos sessions. CONTENU. (1) Le contexte en trois phrases, et le problème réel : deux photos issues de **prises différentes**, d'où le personnage qui saute. (2) Ce qu'on veut : un pictogramme lisible **à deux mètres**, compris en deux secondes. (3) Les contraintes **chiffrées** : SVG animé autonome préféré (APNG/WebP/GIF en secours), **moins de 40 Ko**, **320×240**, fond `#201c1a`, trait `#e8e8e8` de ~9 px, boucle de 2 à 3 s en aller-retour, 2 à 5 images-clés, **aucun texte dans l'image**, **aucun JavaScript**. (4) Les deux leçons de mes échecs, écrites noir sur blanc : **le genou ne dépasse jamais la pointe du pied** et **la cuisse descend de la hanche vers le genou** ; et les **proportions** comptent autant que l'anatomie (tronc trop court, tête trop grosse = illisible). (5) **Ce qui a déjà échoué**, pour qu'on ne nous le repropose pas : recadrage par corrélation de phase (corrige en coupant le personnage), interpolation entre deux prises (morphing), vidéo IA (**Sora arrêté en avril 2026**), squelette bâton en trois positions. (6) Les 80 exercices, avec un extrait de JSON, la répartition par type et par matériel, et deux pièges (un étirement est une **position tenue**, pas une répétition ; un objet dessiné doit être **stable** — une chaise qui bascule, c'est une chute). (7) Ce qu'on attend, **dans l'ordre** : trois styles, un **gabarit chiffré** en pixels, un **fichier SVG complet pour le squat**, puis la méthode pour passer de 1 à 80 — avec une invitation explicite à proposer autre chose si c'est mieux. (8) Les critères de jugement, vérifiables sans indulgence. (9) Les fichiers utiles, dont **mon SVG raté** pour voir ce qu'il ne faut pas faire. (10) Ce qu'il ne faut pas proposer. (11) **Une note pratique** : un lien Google Drive n'est pas toujours lisible par une IA ; le **lien GitHub en brut** est plus fiable (`raw.githubusercontent.com/Supaloll/NIMM/main/...`), et à défaut le copier-coller — le catalogue fait 19 Ko, ça passe. L'ordre des fichiers à transmettre en priorité est donné : le brief et le SVG du squat. Aucun code exécutable touché ; `tests/test_coach.py` reste à **54 scénarios**. |
| 05/12/2026 (coach sportif — deux décisions de Laurent : la voix s'arrête, les pictogrammes attendent) | **Retour de Laurent sur le squat animé : « les genoux se plient à l'envers, comme les pattes d'un chat. Ça va être compliqué de le faire en série si la première animation est déjà problématique. On va laisser comme c'est pour le moment, je vais réfléchir à une solution. »** ET SUR LA VOIX : « je ne pense pas que ce soit vraiment nécessaire, la mécanique est déjà très bonne. » L'ERREUR ÉTAIT LA MIENNE, et elle est nommée : dans la position accroupie, le genou était placé à **x=140** alors que le pied allait de **152 à 170** — le genou **dépassait la pointe du pied**, donc le tibia repartait vers l'arrière et la jambe ressemblait à un jarret de félin. Ce n'était pas une limite du dessin animé, c'était une erreur d'anatomie. **CORRIGÉ** : genou ramené entre la cheville (x=160) et la pointe de pied (x=180), cuisse qui descend de la hanche vers le genou, et la règle écrite **dans le SVG** pour qu'aucun futur pictogramme ne la reperde (« le genou ne doit JAMAIS dépasser la pointe du pied »). Reste un défaut de **proportions** (tronc trop court, tête trop grosse) qui rend la position accroupie peu lisible — dit franchement, pas caché. **DÉCISION DE LAURENT : pictogrammes en pause**, il réfléchit à une solution ; les photos avec le fondu de 0,45 s restent en place, et le fichier de démonstration est conservé (`frontend/coach_demo/squat_anime.svg`) au cas où l'idée reviendrait. **VOIX : ÉTAPE ABANDONNÉE**, actée et écrite dans `docs/coach_sportif.md` — le lecteur reste **muet**, avec le bip des 3-2-1, le bip de fin et les annonces lues par le lecteur d'écran, tels quels depuis l'étape 1. L'étape 2 n'est pas supprimée : elle est conservée **comme référence** (rien n'est à refaire, il n'y aurait qu'à brancher) et sa question ouverte tombe d'elle-même — le « 3, 2, 1 » ne sera jamais dit par-dessus le bip. Conséquence sur le chantier : la voix était le dernier obstacle « lourd » entre le lecteur et la carte récap ; **l'étape 5 (la carte récap dans le chat) devient la prochaine pièce**. TESTS : aucun code exécutable touché (un SVG et de la documentation), `tests/test_coach.py` reste à **54 scénarios**. |
| 05/12/2026 (coach sportif — l'idée de Laurent sur le recadrage : mesurée, puis rejetée avec preuve) | **Idée de Laurent, et elle était bonne sur le principe : « l'angle change légèrement entre les photos, si on recadrait sur un repère (les épaules par exemple), le personnage resterait au même niveau. Tu me dis si c'est faisable, sinon on passe aux pictogrammes. »** Réponse par la mesure, pas par l'opinion. OUTIL ÉCRIT ET MESURÉ : corrélation de phase (numpy, aucun paquet ajouté) sur les **80 paires**, à 256×192, avec un contrôle de signe sur image de synthèse — une image décalée de +12 px rend **−12**, donc la mesure donne DIRECTEMENT la translation à appliquer, ce qui évite une erreur de signe classique. RÉSULTAT : décalage **nul sur 40 paires** (fond identique, seul le sujet bouge : rien à corriger), et **net sur les 40 autres**, de 2 % à **28 %** de la hauteur. Puis le contrôle qui tranche : planche comparative A / B brute / B corrigée dans un vrai Chromium. Sur `Step-up_with_Knee_Raise` et `Suspended_Split_Squat`, la correction **coupe le personnage** ; sur `Bodyweight_Walking_Lunge`, les fenêtres du fond ne sont pas les mêmes d'une photo à l'autre. CONCLUSION, dite franchement : les deux photos ne sont pas deux positions d'un même plan mais **deux prises différentes** (autre moment, autre cadrage, parfois autre gabarit) — **aucun recadrage ne recolle ça**. Le script `outils/aligner_images_coach.py` et son fichier de décalages ont été **supprimés** plutôt que laissés en place : du code qui corrige à tort est pire que pas de code. À LA PLACE, LIVRÉ EN DÉMONSTRATION : `frontend/coach_demo/squat_anime.svg` — **trois positions du même squelette dessinées au même ancrage**, enchaînées par un fondu croisé de 2,4 s, cycle à quatre temps (debout → descente → accroupi → remontée) où la position intermédiaire sert deux fois pour donner l'aller-retour. Comme les positions sont dessinées, le personnage **ne peut pas sauter** : le défaut des photos disparaît par construction. En « animations réduites », l'animation s'arrête sur la position accroupie, la plus parlante. Quelques centaines d'octets, aucun droit d'image. **Pas encore branché dans le lecteur** : d'abord la validation du style par Laurent, ensuite un champ au catalogue (« cet exercice a un pictogramme ») et le lecteur l'utilisera à la place des photos. Vérifié par trois captures à des instants différents du cycle dans Chromium. Tests : `tests/test_coach.py` **54 scénarios** au vert. |
| 05/12/2026 (coach sportif — « je veux quelque chose de propre » : ce qui est possible, et ce qui ne l'est plus) | **Question de Laurent après avoir vu les vraies photos : « je veux quelque chose de propre. Avec un peu d'IA, on pourrait faire une mini animation au lieu de deux photos qui alternent ? J'ai 1 mois de ChatGPT pour essayer — est-ce qu'il a les outils ? Sinon, quel moyen à peu de frais ? »** Réponse vérifiée à la source, pas de mémoire — et le premier fait est décisif : **Sora a été arrêté**. Le service web et l'app le **26/04/2026**, l'API le **24/09/2026** (page d'aide OpenAI, consultée le 05/12/2026). La voie « vidéo IA via ChatGPT » n'existe donc plus. Les autres générateurs existent (Veo — que NIMM sait DÉJÀ appeler avec la clé Gemini, voir `modules/video.py` —, Runway, Kling), mais deux obstacles les écartent pour un catalogue de 80 exercices : le **coût par vidéo**, et surtout la **cohérence impossible** (80 personnages, 80 styles, 80 cadrages, pour un résultat qui serait moins homogène que les photos actuelles). Le geste sportif est justement ce que ces modèles ratent le plus. ÉCARTÉ AUSSI : l'**interpolation entre les deux photos** (Flowframes, gratuit, GPL-3.0, RIFE/DAIN/FLAVR — relevé sur le dépôt) : l'outil est conçu pour de la VIDÉO ; interpoler entre deux prises différentes (modèle, cadrage, lumière) produit du morphing, souvent plus sale que l'alternance. À tester sur UN exercice avant d'y croire, mais je n'y crois pas. RETENU, dans cet ordre. (1) **Le fondu, tout de suite** — gratuit : la transition entre les deux positions passe de **0,15 s à 0,45 s** en `ease-in-out` (`styles.css`, un seul endroit, coupé par « animations réduites »). Les photos se croisent au lieu de se remplacer d'un coup : l'œil lit un mouvement au lieu d'un clignotement. (2) **Pictogrammes animés en SVG + CSS**, recommandés pour la suite : style **unique par construction**, quelques kilo-octets, lisible à deux mètres, **aucun droit d'image**, et la consigne reste le texte porteur. C'est ce que font les applications de sport sérieuses ; coût zéro, effort réel, donc **par lots de cinq avec arrêt net si le rendu ne plaît pas**. (3) **Où le mois de ChatGPT sert vraiment** : pas pour des vidéos, mais pour produire du **CODE** — gabarit de squelette SVG + consigne d'exercice, et demander l'animation. C'est du texte qu'on relit, qu'on teste et qu'on garde, au lieu d'un binaire qu'on ne peut ni corriger ni versionner. CONSTAT DE DÉPART, dit franchement : les photos viennent d'une salle de sport (machines, haltères), et l'alternance sèche clignotait ; le problème n'était pas le nombre d'images mais la cohérence et la lisibilité du geste. Tout est consigné dans `docs/coach_sportif.md` (section « Le rendu visuel »), avec les dates de Sora : une info vérifiée qui n'est pas écrite est une info perdue. TESTS : `tests/test_coach.py` **54 scénarios** au vert, cache-busting `20261205-coach-fondu`. |
| 05/12/2026 (coach sportif — le bug trouvé par Laurent en testant, et ce qu'il apprend) | **Laurent teste, et son journal montre `POST /api/coach/plan` en 404 et toutes les images en 404.** Diagnostic en trois commandes, pas en supposition : la route image répond 404 **alors que les fichiers sont là** (37 986 et 41 546 octets dans `data/coach_img/Bodyweight_Squat/`), et le processus Python a démarré à **12:11**, avant les modifications. **FastAPI enregistre ses routes au démarrage** : un serveur qui tourne avec l'ancien code rend 404 sur tout ce qui est nouveau, quelle que soit la qualité du code. Première leçon, à retenir pour toutes les prochaines sessions : après un ajout de route, **redémarrer NIMM avant de conclure à un bug**. Deuxième défaut, trouvé APRÈS redémarrage : `POST /api/coach/plan` a rendu **500**, avec `NameError: name 'hub' is not defined` dans `main.py` — ma route appelait `hub.composer_seance_coach()` sans l'importer. Le style de ce fichier est un **import local par fonction** (`import core.hub as hub`), et `py_compile` ne voit pas ce défaut : c'est **exactement le piège des onze `_db` du 04/12/2026**, et il a fallu que Laurent teste pour qu'il ressorte. CORRIGÉ : import local dans `coach_plan`, avec le commentaire qui explique pourquoi. **GARDE-FOU AJOUTÉ** : `tests/test_coach.py` relit la source de `main.py` et refuse que `coach_plan` lise `hub` sans l'importer dans sa portée — ciblé, mais il ferme la porte à la récidive sur cette route. AMÉLIORATIONS DE DIAGNOSTIC, parce que le vrai problème était invisible : (1) le cadre des images est maintenant **masqué** quand aucune des deux positions ne charge (un rectangle vide fait croire à un bug d'affichage, ce qui est exactement ce que Laurent a décrit) ; (2) le message d'absence ne dit plus « lance TELECHARGER_IMAGES_COACH.bat » — le cas le plus fréquent est un serveur pas redémarré, donc il dit **« redémarre NIMM »** en premier ; (3) quand le plan vient du serveur mais échoue, l'écran de secours est annoncé par un toast (« Séance de secours : le serveur n'a pas répondu ») — sans ça, on croit que NIMM a choisi trois exercices pour 20 minutes. VÉRIFIÉ EN VRAI, sur le serveur redémarré : `/api/coach/image/Bodyweight_Squat/0.jpg` → **200, 37 986 octets** (la taille exacte du fichier), les deux routes présentes dans `/openapi.json`, et `POST /api/coach/plan` avec `{"duree_min": 5, "types": ["cardio"]}` → **origine `llm`**, 13 candidats, 6 étapes, **340 s pour 300 demandées** (dans la tolérance de 15 %), exercices variés (jumping jack, squat sauté, saut latéral, genoux à la poitrine) et images en URLs. TESTS : `py_compile` OK, `tests/test_coach.py` **54 scénarios** (le garde-fou d'import ajouté), `test_coanimm_agentique.py` au vert. Cache-busting `20261205-coach-fix`. |
| 05/12/2026 (coach sportif, étape 4 — NIMM compose la séance, et le chat saura en parler) | **Feu vert de Laurent pour toucher `core/hub.py`, et une question en prime : « le LLM qui peut discuter des séances passées et à venir me plaît beaucoup — comment on implémente ça ? Un chat particulier dans la partie coach ? »** Réponse consignée dans `docs/coach_sportif.md` (section « Le chat coach ») : **pas de deuxième chat**. Un chat séparé voudrait dire deux historiques, deux mémoires, et dupliquer ce que NIMM sait déjà faire ; la maison fonctionne à l'inverse (un seul chat, qui sait faire des choses — CoaNIMM, bibliothèque, documents). À la place, **trois outils** branchés sur le module : `lire_seances(jours)`, `proposer_seance(duree, types, mots)`, `exercices_ecartes()`. Le modèle ne lit jamais la base : il appelle un outil, qui passe par le module puis par le Hub. Et un **masque** (étape 7) pour le ton, pas pour la mécanique. LIVRÉ — **`modules/coach.py`** : filtrage par type, zone, articulation, muscle, niveau et exclusions ; traduction des mots libres par le lexique du catalogue (« genou », « ventre » → tronc ET abdos) ; **plan par défaut déterministe** (aucun LLM requis) qui vise 40 s d'effort et déduit le nombre d'étapes de la durée demandée, avec plusieurs tours si le filtre laisse peu d'exercices ; **validation stricte** d'un plan venu du LLM (identifiant hors liste rejeté, effort borné 20-60 s, repos 10-60 s et 0 sur la dernière, durée totale à 15 % près, au moins 3 étapes) ; **une seule relance**, puis plan par défaut ; **`ajuster_durees`** (progression, fonction pure) qui travaille sur une copie et rend les changements avec leur raison ; **élargissement progressif** des filtres quand la demande est trop étroite, en disant ce qui a été relâché. `core/hub.py` : passerelle `composer_seance_coach`, sur le modèle exact de `generate_tab_synthesis`, qui utilise la tâche de routage **« chat »** — délibérément, pour ne pas inventer une tâche que la politique des clés (décidée par l'administrateur) ne connaîtrait pas. `main.py` : `POST /api/coach/plan`. `frontend/app.js` : le bouton 🏋️ ne lance plus le plan en dur, il **demande une vraie séance** à NIMM (20 min, renforcement) et retombe sur le plan de test si le serveur ne répond pas — un bouton qui ne fait rien est pire qu'une séance imposée. MESURÉ sans réseau ni LLM : 20 min renforcement genou → 17 candidats, 20 étapes, **1200 s exactement**, 2 tours ; 10 min cardio → 600 s ; 5 min souplesse → 300 s ; 30 min tout → 1810 s pour 1800 (arrondi de l'effort). DEUX FAUTES DE MA PART, corrigées : j'ai **effacé deux fois la ligne `def ordonner`** en prenant une définition de fonction pour ancre de remplacement — leçon retenue, une ancre doit toujours être reproduite dans le texte de remplacement. TESTS : `node --check` OK, `py_compile` OK sur `main.py`, `hub.py` et `modules/coach.py`, **`tests/test_coach.py` passe de 41 à 53 scénarios** — dont 13 qui exercent réellement le module : filtrage « genou », lexique à double sens, durée tenue, pas de repos final, jamais deux fois le même exercice d'affilée, identifiant inventé rejeté, effort hors bornes rejeté, durée totale fausse rejetée, progression +5 s après trois « facile » avec plan d'origine intact, plancher 20 s, plafond 60 s, aucune tentative réseau sans clé, demande impossible expliquée au lieu d'une séance vide. Cache-busting `20261205-coach-plan`. |
| 05/12/2026 (coach sportif — quand la difficulté doit-elle augmenter ?) | **Question de Laurent : « il faudrait ajouter le fait d'augmenter la difficulté, basé sur ce qu'on remplit dans très facile, facile, normal… pour augmenter soit le temps, soit les répétitions. Je ne sais pas à quel moment caler ça. »** Réponse argumentée, consignée dans `docs/coach_sportif.md` (section « La progression ») plutôt que laissée dans le chat : c'est une décision de conception, elle doit survivre à la session. TROIS RÈGLES retenues. (1) **Jamais pendant la séance** : un chrono qui bouge tout seul n'est plus une référence ; l'ajustement se fait **au moment où la séance suivante est composée**. (2) **Par exercice, pas par séance** : c'est le squat qui est noté ; un squat facile et un gainage très dur ne se compensent pas. (3) **Une seule variable, un seul cran** : d'abord le temps d'effort ; à 60 secondes, on change de **variante** du même muscle (le catalogue en propose) au lieu d'allonger indéfiniment. L'ALGORITHME (pur, borné, testable sans LLM) : chaque avis vaut très facile +2, facile +1, normal 0, dur −1, très dur −2 ; on additionne les **trois derniers avis du même exercice** ; somme ≥ +3 → **+5 s**, somme ≤ −3 → **−5 s**, entre les deux rien ; bornes 20-60 s ; après un ajustement le compteur **repart de zéro** (les mêmes avis ne font pas progresser deux fois) ; « ça tire » → −5 s immédiat et exercice écarté. EXEMPLE CHIFFRÉ DANS LA DOC : un squat noté « facile » trois fois d'affilée passe de 20 à 25 s **à la cinquième séance**, pas à la première — c'est volontairement lent, un bon jour ne doit pas durcir la séance du lendemain. OÙ ÇA VIT : `modules/coach.py::ajuster_durees(plan, historique)`, fonction pure ; elle existe dès **l'étape 4** avec un historique vide (comportement actuel, aucun ajustement), et reçoit les vraies données à **l'étape 6** ; le récap de l'étape 5 **annonce** chaque changement (« Squat : 25 s au lieu de 20 — trouvé facile trois fois »), parce qu'une progression silencieuse serait suspecte. Un réglage Prudent / Normal / Rapide (seuils +3 / +2 / +1) est noté comme possibilité future, **pas décidé avant d'avoir des données réelles**. LIVRÉ AUSSI, parce que la liste des avis de Laurent en comptait cinq : l'échelle passe de quatre à **cinq avis symétriques** — très facile, facile, normal, dur, très dur —, dans l'ordre croissant de difficulté, et chaque libellé est déjà traduit par `_COACH_LIBELLES_AVIS`. TESTS : `node --check` OK, `tests/test_coach.py` **41 scénarios** au vert (dont le contrôle que les cinq avis sont présents dans cet ordre). Cache-busting `20261205-coach-avis5`. |
| 05/12/2026 (coach sportif — le catalogue comprend enfin « genou ») | **Question de Laurent : « je voudrais demander à NIMM des exercices particuliers, par exemple renforcement genou — est-ce que les photos qu'on a suffisent, ou faut-il chercher des images ailleurs ? »** Réponse construite sur la mesure, pas sur une intuition : **les images ne sont pas le problème**. La base contient **310 exercices faisables à la maison** sur 876 (body only, sans équipement, ou « other »), chacun avec **deux** photos ; le script de téléchargement suit le catalogue, donc ajouter un exercice ne demande aucune nouvelle source, aucune licence, aucune dépendance. Ce qui manquait, c'était le **vocabulaire** : un exercice ne savait dire que `bas_du_corps`, et « genou » n'existe pas dans cette langue. LIVRÉ. (1) Le catalogue passe de **40 à 80 exercices** (+40 : ischios, fessiers, gainage, dos, bras, cardio, étirements ciblés). (2) Chaque exercice reçoit **`muscles`**, **`muscles_secondaires`** et **`articulations`**, remplis depuis la source par le nouveau **`outils/completer_muscles_coach.py`** (`primaryMuscles`/`secondaryMuscles` traduits une seule fois) — 80 fois à la main, c'était 80 occasions de se tromper, et surtout aucune garantie de rester cohérent avec la source. Les articulations sont **déduites** des muscles (quadriceps → genou, fessiers → hanche, mollets → cheville), parce qu'une articulation n'est pas un muscle. (3) L'en-tête déclare les valeurs autorisées (`muscles`, `articulations`) et deux **lexiques** traduisent les mots de tous les jours : « genou », « dos » → `rachis`, « ventre » → `abdos` **et** `tronc`, « cuisse » → `quadriceps`, « bras » → `triceps`. MESURÉ : **35 exercices sollicitent le genou, dont 17 en renforcement** — de quoi composer une vraie séance ciblée (squat, fente, montée sur chaise, pont fessier, glissements d'ischios sur serviette, extension des ischios au sol, squat sur une jambe vers une chaise). 160 photos, **0 en erreur**. DEUX PIÈGES DE MÉTHODE : (1) **un id avec accent** (`pompes_pieds_surhaussés`) a été écrit par erreur — le test permanent `[a-z0-9_]+` l'a attrapé avant le commit, et un exercice manquait à l'appel (79 au lieu de 80), corrigé ; (2) mon premier jet de `completer_muscles_coach.py` vidait le dictionnaire de l'exercice **avant** de le relire, donc tout se serait retrouvé vide — corrigé avant exécution. Une **copie datée** du catalogue a été prise avant la réécriture (`catalogue_avant_muscles_20261205.json`, dans TEMP), et le fichier a été remis en CRLF comme le reste du dépôt (git avait prévenu « LF will be replaced by CRLF »). LIMITES DITES À LAURENT : les **biceps** restent pauvres sans charge (3 exercices dans la base entière), et « renforcement genou » ne sera jamais un programme de rééducation — si c'est une douleur, NIMM renvoie vers un professionnel de santé, sans diagnostic. TESTS : `test_coach.py` passe de 38 à **41 scénarios** (dont « chaque exercice a ses muscles et ses articulations », « le lexique ne renvoie que des valeurs connues », « au moins 12 exercices de renforcement pour le genou »), `test_coanimm_agentique.py` toujours au vert. |
| 05/12/2026 (coach sportif, étape 0 — le catalogue est là, avec les vraies photos) | **Précision de Laurent : « on peut prendre les exercices avec des "outils" courants, type chaise » — et il ne savait pas quoi d'autre, donc la liste a été proposée : chaise, mur, serviette, table, bouteille d'eau, manche à balai.** Périmètre définitif : **aucun matériel de sport**, mais les objets d'une maison. LIVRÉ. `modules/coach/catalogue.json` : **40 exercices** en français (24 renforcement, 8 cardio, 8 souplesse), chacun avec son identifiant de la source free-exercise-db (`source`), son type, ses zones, son `materiel` (31 aucun, 5 chaise, 2 mur, 1 balai, 1 bouteille), son niveau 1-3 et **deux** chemins d'images. `outils/telecharger_images_coach.py` + `TELECHARGER_IMAGES_COACH.bat` : double-clic, idempotent, 80 photos (3,8 Mo) dans `data/coach_img/`, et il génère une **planche de contrôle** `planche.html` qu'il ouvre tout seul. `.gitignore` : les photos sont exclues du dépôt, vérifié par `git check-ignore` — le catalogue versionné ne contient que des chemins. `main.py` : route `GET /api/coach/image/{source}/{nom}` avec les deux segments VALIDÉS (lettres, chiffres, `_ . -` et `nom` limité à `0.jpg` ou `1.jpg`) ; un chemin fourni par l'appelant aurait permis de lire n'importe quel fichier du disque. DEUX ENSEIGNEMENTS DE MÉTHODE. (1) **Le test permanent de contrat d'interface a refusé la route** : « routes ajoutées sans être branchées à l'interface ». Deux sorties possibles — inscrire une exception dans `permis_exact`, ou brancher. On a branché : le plan de test du lecteur utilise désormais les **vraies photos** (squat, planche, montées de genoux) au lieu des bonhommes bâtons, avec un repli propre si `data/coach_img` est absent (image retirée, absence dite une fois, séance jamais bloquée). (2) **Trois corrections trouvées en REGARDANT la planche, pas en relisant** : « Chaise contre le mur » (source `Sit_Squats`) montrait en fait un **squat avec un bâton** → devenu « Squat avec bâton au-dessus de la tête » (matériel balai, image et consigne enfin d'accord) ; « Patineur » (source `Skating`) montrait un **homme à vélo casqué** → remplacé par `Lateral_Bound`, « Saut latéral » ; « Sauts sur chaise » précise désormais **marche d'escalier ou chaise solide et stable** (une chaise qui bascule, c'est une chute) et « Élévations de mollets » ne parle plus de chaise. MESURÉ : 80 images, **0 cassée** (largeur native vérifiée dans Chromium), alternance des deux positions confirmée (B puis A), chemin complet URL → fichier → affichage validé par un mini-serveur imitant la route. TESTS : `node --check` OK, **`test_coach.py` passe de 28 à 38 scénarios** (dont un contrôle qu'aucun matériel de sport n'entre dans le catalogue, et que chaque type a de quoi composer une séance), **126 scénarios** toujours verts dans `test_coanimm_agentique.py`. LIMITE DITE : cinq ou six photos viennent d'une salle de sport (machines ou haltères visibles) — le mouvement est juste, l'image n'est pas « salon » ; à remplacer par des pictogrammes si ça gêne. Reste à faire : la relecture de la planche par Laurent, puis l'étape 4 (le plan par le LLM). |
| 05/12/2026 (coach sportif — le repos ne montre plus un exercice, et il demande le ressenti) | **Retour de Laurent après essai réel (« ça fonctionne, PC et mobile ») : pendant la pause, il veut un compte à rebours, pas un exercice à regarder.** La « pause » qu'il désignait est le **repos** entre deux exercices — celui qui affichait encore l'image de l'exercice suivant. LIVRÉ le même jour. `frontend/index.html` : bloc `#coach-avis` (`role="group"` relié à son titre) avec quatre choix — très dur, dur, normal, facile — chacun en `aria-pressed`. `frontend/app.js` : `_coachNoterAvis` et `_coachReinitAvis`, `_COACH_LIBELLES_AVIS` et `_coachLibelleAvis` ; `_coachAfficherPhase` masque l'image ET le nom au repos, ajoute la classe `petit` au décompte, et affiche la question ; l'écran de fin reprend les avis (« Ton ressenti : Squat : très dur. »). `frontend/styles.css` : `.coach-compte.petit` (58 px au lieu de 128) et les quatre boutons, deux par ligne sur téléphone. LE POINT DE LA DEMANDE EST RESPECTÉ ET MESURÉ : cliquer un avis **ne met rien en pause** — le décompte est passé de 10 à 8 pendant et après le clic, vérifié dans un vrai Chromium ; ne pas répondre ne change rien non plus. DEUX DÉFAUTS VUS À LA MESURE, pas à la relecture : (1) « Repos » s'affichait **deux fois** — une fois comme phase (« REPOS »), une fois comme titre ; le nom est désormais masqué au repos, il ne reste que le décompte et la question ; (2) j'ai d'abord ajouté un `min-height: 62vh` pour empêcher le panneau de se rétracter au repos — **mauvaise idée, mesurée puis retirée** : un vide béant apparaissait et le statut partait tout en bas du cadre. Un changement de hauteur net entre effort et repos signale le repos, c'est utile. LIMITE ASSUMÉE ET DITE : l'avis est gardé **en mémoire de la séance** et repris sur l'écran de fin, mais **rien n'est encore écrit en base** — la table `avis_exercices` et sa route sont l'étape 3, et ce sera une modification de structure SQLite, donc niveau 3. Le « petit chronomètre de pause » a été interprété comme le décompte du repos affiché en petit ; la pause manuelle garde le grand chiffre figé (une pause n'a pas de durée connue à l'avance). Web Audio non concerné cette fois. TESTS : `node --check` OK, **`tests/test_coach.py` passe de 22 à 28 scénarios** (dont `_coachLibelleAvis` exécutée par node, avec un avis inconnu rendu tel quel au lieu de planter), `tests/test_coanimm_agentique.py` toujours au vert. Cache-busting : `20261205-coach-avis`. |
| 05/12/2026 (coach sportif — le lecteur de séance tourne, et il est mesuré) | **Le lecteur de séance est livré, sans voix ni avis : on mesure d'abord.** Choix de Laurent (option B, contre l'ordre de la feuille de route) : construire le lecteur avec **trois exercices écrits à la main** et six dessins provisoires, avant le catalogue de 40 exercices. Raison : c'est le lecteur qui porte le risque, pas la traduction des consignes. LIVRÉ. `frontend/index.html` : panneau `#coach-panel` sur le modèle de `#live-panel` (dialogue modal, nommé par son titre, piège de focus hérité de `_openModal`), plus un bouton de test provisoire 🏋️ dans la barre d'actions. `frontend/app.js` : `_coachOuvrir`, `_coachTick`, `_coachLancerPhase`, `_coachPhaseSuivante`, `_coachBasculerPause`, `_coachPasser`, `_coachDemanderArret`, `_coachTerminer`, `_coachStopper` — déroulé effort puis repos puis exercice suivant, images alternées chaque seconde (deux `<img>` superposées, l'opacité bascule : changer un `src` clignoterait), gros compte à rebours, bip 3-2-1 par `AudioContext` (aucun fichier son), Wake Lock, écran de fin. `frontend/styles.css` : styles du panneau. `tests/test_coach.py` : **22 scénarios**. DEUX GARDES ONT DÛ ÊTRE POSÉES, et c'est le vrai enseignement de la session. Le gestionnaire global d'`app.js` (ligne 100) fermait **toutes** les modales sur Échap, et le clic à côté d'une modale la fermait aussi : dans les deux cas, une séance se serait arrêtée sans confirmation, en laissant le **Wake Lock** et le minuteur derrière elle. Exception ajoutée aux deux endroits, et un test permanent la surveille. DÉFAUT TROUVÉ PAR LA MESURE, PAS PAR LA RELECTURE : la consigne et « Prochain exercice » étaient **rognés par les boutons** — même piège que le panneau Live du 22/11/2026, un enfant flex compressible dans une colonne. Corrigé à la cause : `#coach-seance` devient un conteneur flex, le texte passe en `flex: none`, et c'est **l'image** qui cède. Règle écrite dans le CSS. PIÈGES DE MÉTHODE CONSIGNÉS : le chrono se calcule sur `performance.now()` (en arrière-plan le navigateur étrangle `setInterval`, un compteur incrémenté dériverait) ; le `AudioContext` naît **pendant le clic** (ailleurs il naît suspendu sur mobile et les bips sont muets) ; le gros chiffre est `aria-hidden` et **seuls les jalons parlent** dans une zone `role="status"` placée **hors** de `#coach-seance` — sans quoi « Séance terminée » ne serait jamais lue, l'élément porteur étant masqué à l'écran de fin. Wake Lock redemandé sur `visibilitychange` (le navigateur relâche le verrou dès que l'onglet part en arrière-plan). MESURÉ dans un vrai Chromium (Playwright, page servie en local, script de mesure supprimé après usage) : compte à rebours de **128 px**, zone d'image de 295 à 378 px, **aucune barre de défilement** à 1280×720, 1366×768 et 390×844, focus sur « Pause » à l'ouverture puis sur « Fermer » à la fin, Échap qui ferme l'écran de fin au lieu de rouvrir une confirmation. TESTS : `node --check frontend/app.js` OK, **22 scénarios** dans `test_coach.py` (dont `_coachTotal` et `_coachSecondes` **exécutées par node** après extraction du vrai `app.js` — les réimplémenter en Python aurait testé une copie), **126 scénarios** au vert dans `test_coanimm_agentique.py`. Décisions prises en chemin : la dernière étape n'a pas de repos, « Passer » sort de la pause, « Non, continuer » reprend vraiment, et le jalon 3-2-1 est **un seul** message avec un bip. Reste à faire : les essais réels de Laurent, puis l'étape 0 (catalogue et images réelles). |
| 05/12/2026 (coach sportif — la feuille de route, relue au code réel) | **Demande de Laurent : « un nouveau module pour NIMM », à partir d'une feuille de route élaborée avec Claude.AI (8 étapes, du catalogue d'exercices au masque Coach).** Aucun code touché : ce lot ne livre qu'un document de pilotage, pour que le chantier ne se perde pas entre deux sessions. **`docs/coach_sportif.md`** reprend les 8 étapes avec cases à cocher, les règles de conduite (Hub-and-Spoke, bases par profil, `node --check frontend/app.js` et `python tests/test_coanimm_agentique.py` après chaque étape), un ordre de travail conseillé (lecteur d'abord, chat en dernier), les questions ouvertes à trancher, et un journal d'avancement — une seule source, `docs/BACKLOG.md` gardant la vue d'ensemble. LA FEUILLE DE ROUTE A ÉTÉ RELUE, PAS RECOPIÉE : quatre de ses hypothèses ne collent pas au code ou à la source. (1) Le « module quiz » cité comme modèle d'écran guidé n'est pas un module serveur — `modules/quiz.py` ne fait que baliser les JSON non balisés (`wrap_bare_quiz`) ; le vrai modèle est la carte quiz du frontend (`_attachQuizListeners`, `app.js:3264`). (2) Le catalogue `yuhonas/free-exercise-db` (licence **Unlicense**, 800+ exercices) ne connaît **pas** la chaise : il ne propose que `body only`, dumbbell, barbell, machine… Les exercices « chaise » seront donc des adaptations assumées, marquées `materiel: "chaise"`, et non des entrées toutes faites. En revanche il fournit bien **deux images par exercice** (`exercises/<id>/0.jpg` et `1.jpg`), ce qui sert exactement l'alternance prévue à l'étape 1. (3) Le Wake Lock exige un **contexte sécurisé** et le verrou est **relâché automatiquement** dès que l'onglet passe en arrière-plan (MDN, relevé à la source) : il faut le redemander sur `visibilitychange`, sinon l'écran s'éteint au premier changement d'onglet — et par `http://` sur Tailscale il ne fonctionne pas du tout. (4) La dictée vocale existante écrit son résultat dans `#userInput` (`_startRecording` / `_stopRecording`) : la réutiliser telle quelle pour les avis enverrait le texte dans la conversation, donc il faut une cible paramétrable, sans toucher au chat. POINTS AJOUTÉS, appris ailleurs dans le projet : chrono calculé sur `performance.now()` et non un compteur `setInterval` (les minuteurs sont étranglés en arrière-plan), contexte audio créé pendant le clic (sinon muet sur mobile), préchargement des images des deux exercices, **jamais** le compte à rebours annoncé seconde par seconde en `aria-live` (leçon du panneau Live), et Échap qui ne peut pas être le seul chemin d'arrêt (en navigation NVDA, il sort du mode formulaire avant d'atteindre la page). Deux modifications de structure SQLite sont annoncées d'avance comme **niveau 3** (`avis_exercices`, `seances`). Aucun test lancé, aucun code modifié : `git status` ne montre que le nouveau document. |
| 04/12/2026 (le micro demandait deux appuis sur mobile — une ligne de juillet) | **Signalement de Laurent : « avant, il suffisait d'appuyer sur 🎙️ pour lancer l'écoute ; depuis quelques mises à jour, une petite fenêtre me demande d'appuyer pour parler ».** Recherche dans l'historique plutôt que soupçon : la cause n'était PAS Nando — le commit `997ca66` (« petit commit me souviens plus quoi… », 25/07/2026) est signé Supaloll et ajoute UNE ligne au clic du micro : `if (_isMobile) { openMicPanel(); return; }`. Le panneau `#mic-panel` existe depuis le premier commit et était prévu pour le doigt ; cette ligne l'ouvrait au lieu de démarrer. Vérifié AVANT de toucher : `openMicPanel()` n'est appelé qu'à cet endroit, `mobile-mic-btn` n'existe pas dans `index.html` (le `getElementById` renvoie null, protégé par un `if`), et aucun `touchstart`/`touchend` ne vise ce bouton — le « maintenir pour parler / relâcher pour transcrire » annoncé par deux commentaires n'a donc jamais existé. RAISON, confirmée par Laurent le 04/12/2026 : le push-to-talk a été **ABANDONNÉ VOLONTAIREMENT**, parce que sur Android un appui long ouvre le menu contextuel du navigateur (copier, tout sélectionner, partager…) — le geste est inutilisable. Ce n'est donc pas un oubli à « réparer » : c'est un choix, et le code le dit maintenant à deux endroits pour qu'aucun agent futur ne le réintroduise. CORRIGÉ : un appui démarre l'écoute sur PC comme sur mobile, un second l'arrête ; le titre du bouton ne promet plus « Relâcher pour transcrire ». Le panneau reste dans le code — ses boutons sont câblés au chargement, le retirer est un nettoyage à faire d'un bloc HTML + JS + CSS — mais son en-tête dit désormais qu'il est INUTILISÉ, et le backlog porte la dette. **126 scénarios au vert**, dont `test_micro_un_seul_appui_partout` (le clic ne doit plus ouvrir le panneau, et doit toujours démarrer et arrêter). Premier jet de ce test FAUX, corrigé : il bornait le handler à 400 caractères et happait le commentaire suivant, qui parle du panneau — la borne est maintenant la fin réelle du bloc. Non vérifié : sur le téléphone de Laurent, à confirmer après redémarrage. |
| 04/12/2026 (OCR DeepSeek câblé — mesuré meilleur que Tesseract, et mis par défaut) | **Demande de Laurent : « est-ce qu'on teste l'OCR par DeepSeek, pour voir s'il est mieux que Tesseract ? »** Réponse construite sur SES documents, pas sur une doc. API relevée à la source (et non de mémoire) : `POST /v1/tools/ocr`, multipart `file` + `purpose`, réponse page par page, 0,225 $ les 1 000 pages, 100 Mio et 1 000 pages au plus, 180 s. MESURE SUR LE MÊME SCAN DÉGRADÉ (`aime tes dents.pdf`) : Tesseract lit beaucoup de caractères mais les ENTRELACE (« Pour e » … « n savoir plus »), ajoute du bruit de codes-barres (`[SOINSICS`, `KDS`) et rate des accents (« méme ») ; DeepSeek en `rich_layout_recognition` rend les phrases complètes et dans l'ordre (« Vos dents sont fragiles… », « N'oubliez pas d'ouvrir un compte ameli… »), titres détectés, accents justes — 2 019 caractères utiles contre 2 079, mais 640 mots lisibles au lieu de 402 (le reste étant des jetons). Deux pièges mesurés et consignés : (1) le mode `text_recognition` est INUTILISABLE sur un scan dégradé — il est parti en boucle sur la ligne de tirets, a rempli ses 8 192 jetons de sortie et s'est arrêté tronqué (`finish_reason=length`, 52 mots) ; (2) le service a renvoyé une fois un texte VIDE sur un PDF numérique, puis le texte correct au second appel — une réponse vide est donc traitée comme une erreur, jamais comme un document vide. LIVRÉ : `ocr_deepseek()` dans `modules/enrichissement.py` (mode rich_layout par défaut), `_nettoie_rich_layout()` + `_sans_jetons_deepseek()` qui retirent les jetons de position `<｜ref｜>`/`<｜box｜>[[x1,y1,x2,y2]]` et les étiquettes de bloc (`title`, `sub_title`, `text`, ligne `image` seule), `_cle_deepseek()` (cascade profil → globales → environnement) et `_nom_moteur_cloud()` pour que les messages de confirmation nomment le VRAI destinataire (« envoyée à l'OCR DeepSeek (cloud) », plus « Mistral » en dur). `_ocr()` et `_do_ocr()` gagnent le moteur `deepseek`, avec la même règle que Mistral : accord cloud exigé avant l'envoi, et aucune clé = erreur explicite plutôt qu'un repli silencieux. DÉCISION DE LAURENT : « on peut câbler et le mettre par défaut sur tous les profils ». `data/nimm_global.json` : `documents = deepseek`, copie datée `bak_avant_documents_deepseek_20261204`, six clés intactes. `local` reste disponible et prioritaire pour qui le choisit (rien ne quitte la machine). Coût des essais de la soirée : 7 pages, soit 0,0016 $. **125 scénarios au vert**, dont `test_ocr_deepseek_nettoie_et_garde_le_bon_mode` (le mode rich_layout ne doit pas changer sans nouvelle mesure, et le nettoyage ne doit pas manger de texte). |
| 04/12/2026 (mesure OCR sur ses propres documents — l'OCR local des PDF ne marchait pas, et Mistral refuse pour budget) | **Demande de Laurent : « on enchaîne sur les tests OCR ».** Trois scans (dont un volontairement dégradé) et un PDF numérique, mesurés un par un. DEUX DÉCOUVERTES, invisibles avant de mesurer. (1) **L'OCR local des PDF ne fonctionnait pas du tout** : Tesseract avait été réparé le 03/12, mais `ocr_local` rendait les pages via `pdf2image`, qui exige **poppler** — absent de la machine. Toute lecture d'un PDF scanné levait `PDFInfoNotInstalledError`, présenté ensuite comme « Impossible de lire ce fichier ». RÉPARÉ SANS RIEN INSTALLER : `pypdfium2` (déjà présent) rend les pages en images, nouveau `_pages_pdf_en_images()` à 300 dpi au lieu des 200 de pdf2image, qui ne reste qu'en secours. Preuve par différence sur le même fichier : avant, 0 caractère et une erreur ; après, 2 079 caractères en 2,8 s (« LABRECHE NADIA », « CPAM DU HAUT-RHIN », le n° d'immatriculation). (2) **Mistral OCR refuse les demandes** : `HTTP 402`, code 2314 `billing_no_api_budget_configured`, « You need a subscription to access this API ». La clé est valide et le compte a du crédit : le **budget API** est un réglage distinct, que Laurent vérifiera plus tard. Conséquence immédiate : la politique `documents = mistral` rendait tout scan illisible, avec un message qui faisait chercher au mauvais endroit. DÉCISION DE LAURENT : bascule de `documents` sur **`local`** (gratuit, rien ne sort de la machine, testé sur ses trois documents). Faite dans `data/nimm_global.json` avec copie datée `bak_avant_documents_local_20261204`, six clés vérifiées intactes — parce que la bascule par l'écran ne s'était PAS enregistrée : le serveur tournait encore sur le code d'avant la réparation des `_db`. NOUVEAU `_message_erreur_fournisseur()` : un refus de budget, de clé ou de quota est enfin dit clairement, avec la porte de sortie (« passe la politique des documents sur « local » ») ; une cause inconnue reste affichée telle quelle, rien n'est masqué. LIMITES CONSTATÉES, à ne pas oublier : Tesseract ne lit pas l'écriture manuscrite (les champs remplis à la main d'un arrêt maladie restent vides) et bute sur les petits caractères denses d'un scan dégradé (« socile » pour « sociale ») ; sur l'attestation RC pro, seules trois ou quatre fautes subsistent (« auprés », « se référe »). Constat rassurant : sur un PDF **numérique**, NIMM a raison de ne pas océriser — 3 068 caractères de couche texte contre 2 579 par OCR. **124 scénarios au vert.** |
| 04/12/2026 (l'interrupteur du consentement était écrasé par son propre texte) | **Retour de Laurent, devant l'écran : « petit souci sur le bouton », il le veut comme « Recherche par sens », « mode local » et « modération ».** Le HTML était pourtant copié à l'identique — donc mesuré, pas deviné : banc isolé reprenant les quatre blocs et le vrai `styles.css`, rendu dans un vrai Chromium (la page réelle est derrière le PIN, qu'un navigateur neuf n'a pas le droit de franchir). Résultat : l'interrupteur « 📄 Documents et OCR cloud » faisait **31 px de large au lieu de 42** — le `flex` COMPRIMAIT `.toggle-switch` parce que mon texte d'explication était plus long que celui des trois autres blocs ; un interrupteur écrasé à 31 px, c'était ça, le « petit bouton ». RÉPARÉ, à la cause : `.toggle-switch` gagne `flex: 0 0 auto` (un interrupteur de 42 px ne doit jamais rétrécir, quel que soit le texte à côté — le défaut pouvait frapper n'importe quel bloc futur, pas seulement le mien), et le texte du bloc est ramené à deux lignes comme ses voisins (« Une fois cochée, NIMM ne redemande plus. Décoche pour revenir en arrière ; le mode local reste prioritaire. »). Après : **42 × 24 px pour les quatre**, à la même hauteur de texte, vérifié par mesure des boîtes englobantes et par capture. `node --check` sans objet (HTML/CSS), **123 scénarios toujours au vert.** |
| 04/12/2026 (onze `_db` sans import — cinq routes de la politique des clés étaient cassées) | **Trouvé par Laurent, pas par l'agent : VS Code signalait onze « `_db` is not defined ».** Vérifié par analyse AST, et non à l'œil : onze usages de `_db` sans import local, dans **cinq routes** du lot du 03/12 — `POST /api/settings/routing`, `POST /api/settings/api-keys`, `POST /api/settings/global-keys`, et surtout `GET` **et** `POST /api/settings/policy`. `py_compile` ne voit pas ce défaut (il ne contrôle que la syntaxe) et les scénarios d'alors ne passaient pas par ces routes : à l'usage, chacune levait un `NameError`. Autrement dit l'écran de la politique des clés ne pouvait même pas s'afficher, et **le test avec Nadia aurait échoué sur son premier réglage**. RÉPARÉ : `import core.database as _db` en tête des cinq fonctions, selon le motif déjà utilisé partout ailleurs dans `main.py` ; un import d'abord posé à l'intérieur du `return` littéral de `GET /api/settings/policy` a été remonté avant lui (erreur de syntaxe attrapée par `py_compile`). GARDE-FOU PERMANENT : `test_db_jamais_lu_sans_import` relit `main.py`, `core/` et `modules/` en AST et refuse tout `_db` lu sans import dans sa portée — un contrôle que `py_compile` ne sait pas faire. **123 scénarios au vert.** |
| 04/12/2026 (consentement documents — la question n'est posée qu'une fois) | **Décision de Laurent, option C : « on pose la question une seule fois, ensuite ça vaut pour acceptation », et une case pour revenir en arrière.** Avant, chaque document redemandait son accord (`allow_cloud` relancé à chaque appel d'outil). LIVRÉ. `modules/coanimm_ops.py` : `_CLE_CONSENTEMENT` (`documents_cloud_consenti`), `_consentement_cloud_memorise()` et `_memoriser_consentement_cloud()` — un réglage PAR PROFIL (table `settings`), donc chaque profil a le sien. Les trois outils Documents (`extract_document_text`, `summarize_document`, `expurgate_document`) lisent l'accord au début et le mémorisent quand il vient d'être donné, en l'annonçant **une seule fois** (« J'ai noté ton accord… tu peux le retirer dans ⚙️ Paramètres ») ; les descriptions d'outils disent au modèle de **ne pas redemander** quand un accord existe déjà. `main.py` : `GET` et `POST` `/api/settings/documents-cloud` (chaîne vide = refus, la ligne existe et dit non). `frontend/index.html` : interrupteur « 📄 Documents et OCR cloud » avec sa phrase d'explication, relié par `aria-describedby`, état annoncé en `aria-live` ; `app.js` le charge à l'ouverture des Paramètres et l'enregistre au changement. **Le mode local reste prioritaire** : avec `documents = local`, rien ne part, même si l'accord est mémorisé. Choix de Laurent pour la base de connaissances (⚙️ → Ajouter un fichier) : **cliquer « Ajouter » vaut accord**, ce chemin ne change pas. DEUX PIEGES RENCONTRES, consignés : (1) la lecture de l'accord avait d'abord été posée après l'appel à `extract_any` dans `extract_document_text`, où elle ne servait à rien — déplacée au début ; (2) dans la suite de tests, `import core.database as db` passe par l'ATTRIBUT du paquet `core`, pas seulement par `sys.modules` : remplacer `sys.modules['core.database']` ne suffit pas, il faut aussi `core.database`. Vérifié : **122 scénarios au vert**, dont le nouveau `test_consentement_documents_cloud` (accord absent au départ, mémorisé au premier oui, pas de rappel au deuxième, révocable), et une lecture en lecture seule des cinq bases de profil confirmant qu'**aucune** n'a reçu la clé pendant les essais. Non vérifié : le clic réel dans l'interface (serveur à redémarrer). |
| 04/12/2026 (texte joint cinq fois plus long, et la coupe enfin dite) | **Suite du backlog du 03/12, sur les décisions de Laurent.** (1) **Pièce jointe tronquée à 4 000 caractères, sans le dire** : la limite passe à **20 000** dans `main.py` (`_MAX_TEXTE_JOINT`), et surtout la coupe est désormais **annoncée dans le message** avec la taille réelle du document et le renvoi vers l'épinglage — un PDF de quatre pages fait environ 8 000 caractères, la moitié disparaissait en silence. `_texte_joint()` remplace les deux `text[:4000]` de `/api/upload` (PDF et fichier texte/code). Vérifié sur la vraie fonction : 34 499 caractères → 20 000 conservés puis « Texte coupé : 34 499 caractères au total, seuls les 20 000 premiers sont ici… », et un texte court rendu inchangé. Aucun changement d'interface : le contenu du fichier part au modèle mais n'est pas affiché dans la bulle (seul le nom apparaît en pastille). À noter : le document **épinglé** n'était pas concerné, il est gardé jusqu'à 300 000 caractères (`_THREAD_DOC_MAX_CAR`). (2) **La suite de tests ne démarrait pas en console cp1252** : `sys.stdout.reconfigure(encoding='utf-8')` en tête de `tests/test_coanimm_agentique.py`, dans un `try/except` pour ne pas casser un flux redirigé. Prouvé par la mesure, sans `PYTHONIOENCODING` : **121 scénarios au vert**. (3) **Trois sauvegardes de `data/nimm_global.json` supprimées** (décision de Laurent ; elles contenaient les clés en clair), après vérification que le fichier en place contient bien `api_keys` et `routing`. Décisions du même jour, consignées dans le backlog : consentement au nuage posé **une seule fois** (à câbler), prénoms réels conservés, mesure des moteurs de vision repoussée, RTK et Indra OCR laissés de côté. |
| 04/12/2026 (modale « Nouveau fil » resserrée : elle tient à l'écran) | **Demande de Laurent : la fenêtre « Nouveau fil » était trop haute, il fallait faire défiler.** Mesuré dans un vrai Chromium avant de toucher (Playwright, page servie en local — pas une estimation) : 784 px de contenu pour un cadre plafonné à 85 vh, donc défilement obligatoire à 1366×768 comme à 1280×720 ; à 1080p ça passait, de justesse. Après : **459 px, aucun défilement** aux trois tailles mesurées (1920×1080, 1366×768, 1280×720), et 967 px repli « Options avancées » ouvert. Aucune logique modifiée, uniquement de la mise en page. Ce qui a été resserré, **pour cette seule modale** : padding du `.modal-box` 20 → 14 px et `gap` 14 → 0 px, les marges fines passant dans les styles en ligne du bloc (donc strictement cette fenêtre — `.modal-box` garde ses 20 px / 14 px pour les autres, vérifié) ; marges verticales des groupes 14-16 → 8 px et label collé à son champ (3 px) ; texte d'intro réduit à « Nom généré automatiquement. » en 0,7 rem ; explication du mode fantôme 0,78 → 0,7 rem ; boutons de mode 8 → 5 px ; repli à 0,8 rem. Les quatre règles nouvelles vivent dans `styles.css` sous `#new-thread-modal` : un identifiant ne concerne qu'une fenêtre, c'est ce qui garantit qu'aucun autre écran ne bouge. **Accessibilité** : le repli reste un `<details>/<summary>` natif — donc déjà pilotable au clavier (Entrée/Espace) et annoncé par NVDA, et le piège de focus (`_FOCUSABLES`) couvre déjà `summary` ; aucun `aria-*` n'a été posé à la main sur lui, ce qui aurait menti sur son état. Deux ajouts seulement : `role="group"` + `aria-labelledby` sur les deux boutons Masque/Custom (l'étiquette « Mode » ne désignait rien), et l'émoji ⚙️ passé en `aria-hidden` comme dans les autres fenêtres pour que NVDA ne dise pas « roue dentée » avant le titre. Tous les ids, `aria-label`, `aria-describedby` et `role="dialog"` sont conservés : `promptNewThreadModal` et `promptThreadParamsModal` continuent de lire `#new-thread-ghost`.checked et de réécrire `#new-thread-ghost-aide` (le texte d'aide change selon qu'on crée un fil ou qu'on règle un fil existant). Tests relancés, 5 sur 5 au vert : `test_fantome_a_la_creation`, `test_audit_lot2_promesses_et_accessibilite`, `test_tout_est_utf8`, `test_cache_busting_automatique_malgre_le_numero_fige`, `test_focus_suit_l_ouverture`. |
| 03/12/2026 (lecture d'images sur DeepSeek — et l'OCR DeepSeek noté comme chantier) | **Décision de Laurent, après sa question sur le document lu par un tiers : « mets la lecture d'images sur DeepSeek ».** Politique complétée avec `vision → deepseek` (troisième copie datée, `bak_avant_vision_deepseek`, clés vérifiées intactes). Vérifié profil par profil : nadia, mei, maya et innes reçoivent `deepseek` avec `model=None`, donc `deepseek-flash` — celui qui porte la vision — et la branche `call_vision` corrigée le même jour l'achemine réellement (test permanent). Laurent garde `gemini` : sa politique ne s'applique pas à son propre profil. CHANTIER NOTÉ, NON FAIT : **câbler l'API « File Parsing & OCR » de DeepSeek** (0,225 dollar les 1 000 pages, vérifié sur leur page de tarifs) pour centraliser aussi les documents ; il faudra la même politique `documents`, le même garde-fou de consentement au nuage, et une mesure sur de vrais scans avant d'en faire le défaut. Tant que ce n'est pas fait, `documents` reste `mistral` (ou `local`). Rappel de ce qui ne peut PAS aller sur DeepSeek : la **génération d'images**, donc la politique garde `image → gemini`. |
| 03/12/2026 (comment un document lu par Mistral arrive à DeepSeek — question de Laurent, et où NIMM centralise) | **Question de Laurent : « je discute avec DeepSeek, je donne un document, c'est Mistral qui le lit — comment DeepSeek prend-il connaissance d'un document lu par un tiers ? »** Réponse vérifiée dans le code : l'OCR n'est pas un participant à la conversation, c'est une **conversion**. Deux chemins distincts, souvent confondus. (1) **Pièce jointe dans la conversation** (`POST /api/upload`) : un **PDF** est lu par `modules/pdf_reader.extract_text` — extraction de la couche texte, **en local, sans aucun fournisseur** — et le texte est placé dans le message (tronqué à 4 000 caractères) ; une **image** passe par `call_vision` selon la tâche `vision` (Gemini par défaut), et c'est la **description textuelle** qui entre dans le message, préfixée `[Image : nom]`. (2) **Ingestion / base de connaissances** (`/api/enrich/file` → `ingest_file`) : là seulement, un document scanné ou une image passe par l'OCR — `_ocr`, qui suit la politique `documents` (Mistral, ou Tesseract en local). Dans les deux cas, ce que le modèle de chat reçoit est du **TEXTE** : jamais l'image, jamais Mistral. Un document **épinglé** à un fil est encore plus net : son texte est stocké (`get_thread_document`) et réinjecté tel quel dans le **system prompt** à chaque tour (`_document_du_fil`, troncature annoncée), donc DeepSeek relit du texte à chaque question — et DeepSeek met en cache les préfixes déjà vus (relectures à 10 %), ce que `regime_de_cache` annonce fournisseur par fournisseur. **Ce qu'il faut retenir sur la confidentialité** : Mistral voit les **pixels** du document, DeepSeek voit le **texte extrait** — le contenu arrive donc bien chez DeepSeek, sous forme de texte, et c'est le principe même de la chaîne. OÙ NIMM PEUT CENTRALISER (question suivante de Laurent) : chat, mémoire, titres, synthèses et CoaNIMM sont déjà sur DeepSeek ; la **lecture d'images** peut y passer depuis la correction du même jour (`call_vision` accepte `deepseek`, `deepseek-flash` gérant la vision) ; en revanche la **génération d'images** reste à Gemini (DeepSeek n'en fait pas) et l'**OCR des documents** reste à Mistral ou Tesseract — l'API « File Parsing & OCR » de DeepSeek existe mais n'est **pas câblée** dans NIMM. |
| 03/12/2026 (politique des clés par fonction — l'administrateur décide, les profils héritent) | **Demande de fond de Laurent : « comme c'est moi qui paye les clés, il faut que je puisse choisir quels seront les clés pour quelles fonctions — DeepSeek pour le chat, Gemini pour les images, Mistral pour les documents. Aucune d'elles ne devrait avoir accès à ce réglage. »** Le socle existait (routage par tâche : chat, image, vision, memoire, titre, synthese, coanimm, web_search) mais il vivait PAR PROFIL : chacun pouvait le changer, et rien ne garantissait que Nadia, Maya, Maïssane et Innès utilisent la clé voulue. LIVRÉ. `data/nimm_global.json` gagne une section `routing` : c'est la POLITIQUE, décidée par l'administrateur. `core/database.py` : `get_politique_routing()`, `set_politique_routing()` (fusion — une valeur `None` est ignorée, une chaîne vide RETIRE la tâche pour rendre la main au profil), `get_cles_globales_fournies()`, et `_lire_global()` / `_ecrire_global()` factorisés pour ne pas réécrire le fichier de travers. `core/hub.py` : `_load_provider_routing()` applique la politique **par-dessus** le routage du profil, mais **seulement pour un profil non-administrateur** — l'administrateur garde ses propres réglages, sinon sa politique se retournerait contre lui et son chat passerait sur DeepSeek sans qu'il l'ait demandé ; `get_task_provider_model()` accepte désormais une simple chaîne (et plus seulement `{'provider': ...}`) et rend `model=None` pour laisser le moteur résoudre le modèle du fournisseur — sans quoi un modèle Mistral serait parti chez DeepSeek (le filet `engine._modele_pour` corrige aussi les paires incohérentes). `main.py` : `GET /api/settings/policy` (routing, indicateur admin, clés fournies — aucune valeur) et `POST` réservé à l'administrateur (403) ; `POST /api/settings/global-keys` reçoit ENFIN le 403 que sa docstring annonçait depuis toujours ; pour un non-administrateur, `POST /api/settings/api-keys` n'enregistre pas une clé déjà fournie par le serveur et le DIT (`ignorees`), et `POST /api/settings/routing` écarte les tâches fixées par la politique (`refusees`) au lieu de laisser croire à un réglage. `RoutingSetting` gagne `coanimm`, `web_search` et `documents` : les deux premiers étaient envoyés par l'interface et **Pydantic les ignorait en silence**, donc le routage CoaNIMM ne pouvait pas être enregistré. `modules/enrichissement.py` : `_moteur_documents()` lit la politique — `local` force Tesseract (rien ne sort, même avec une clé Mistral disponible) et `mistral` exige la clé en le disant clairement ; l'accord cloud reste demandé dans `extract_any` (la politique choisit le MOTEUR, pas le consentement). `frontend/app.js` : bloc « 🎚️ Politique des clés et des modèles » dans l'onglet Utilisateurs — neuf fonctions, un menu chacune, « selon le profil » pour ne rien imposer ; **lecture seule** pour un non-administrateur ; et dans ⚙️ Paramètres, un champ de clé fournie par le serveur est **désactivé** avec son explication, au lieu d'inviter à saisir une valeur ignorée. TESTS : `tests/test_cles_partagees.py` passe de 5 à 8 scénarios (politique enregistrée, fusionnée, retirable, clés du fichier préservées ; la politique passe devant le profil et le modèle est résolu ; verrouillage administrateur et OCR branché sur la politique). Vérifié : `py_compile`, `node --check frontend/app.js`, **121 scénarios CoaNIMM + 8 clés/politique + 5 OCR au vert**. APPLIQUÉE ENSUITE, avec SES valeurs : `chat → deepseek`, `image → gemini`, `documents → mistral`, écrites dans `data/nimm_global.json` **après copie datée** (`nimm_global.json.bak_avant_politique_20261203`) et vérification que les six clés étaient intactes. Effet mesuré profil par profil : nadia, mei, maya et innes reçoivent les trois valeurs ; Laurent garde les siennes (`documents` reste vide chez lui, ce qui prouve que la politique ne s'applique pas à l'administrateur). Le `.gitignore` a dû être corrigé au passage : le motif `data/nimm_global.json` ne couvrait pas les `.bak`, et la copie datée — **clés en clair** — apparaissait comme fichier à committer ; remplacé par `data/nimm_global.json*`, vérifié avec `git check-ignore`. COMPLÉTÉE LE MÊME JOUR : memoire (extraction des souvenirs), titre, synthese et coanimm passent aussi en `deepseek` (deuxième copie datée, `bak_avant_politique2`, clés vérifiées intactes après écriture). VISION — question de Laurent : « Gemini ou Mistral pour lire une image ? » Réponse argumentée : garder **Gemini** pour la LECTURE D'IMAGES (branche dédiée `call_gemini_vision`, meilleur sur la description de scène et sur le texte présent dans l'image) et **Mistral** pour les DOCUMENTS (OCR structuré, markdown, tableaux) — c'est déjà la politique en place. ET UNE DÉCOUVERTE UTILE : **DeepSeek fait de la vision** (`deepseek-flash` : Vision ✓ sur la page de tarifs de l'API, plus une API « File Parsing & OCR » à 0,225 dollar les 1 000 pages), et `_call_openai_compat` envoyait DÉJÀ les images ; mais `call_vision` ne connaissait pas le fournisseur et **retombait silencieusement sur Gemini** — un réglage sans effet, exactement ce que NIMM s'interdit. Corrigé (`deepseek` ajouté à la branche `call_llm`), avec un test permanent qui vérifie que l'image part bien chez DeepSeek : `tests/test_cles_partagees.py` passe à **9 scénarios**. RESTE À TRANCHER : « documents = mistral » choisit le moteur, mais l'envoi au cloud demande encore l'accord du profil ; décider si une politique d'administrateur vaut consentement, ou non, est une question de vie privée — pas un détail d'implémentation. |
| 03/12/2026 (clés partagées — l'écran disait faux, et la cascade s'arrêtait au chat) | **Constat de Laurent : « il faut que j'entre les clés dans leur session, alors qu'elles sont dans les paramètres utilisateurs ».** Mesuré, pas supposé : sur ses cinq profils réels, la cascade (profil → `data/nimm_global.json` → environnement) ne servait QU'AU CHAT. Tableau du 03/12/2026 — nadia : profil `brave, deepseek, gemini`, effectives `+ anthropic, mistral, openai`, écran `brave, deepseek, gemini` ; idem mei et maya ; innes `+ anthropic, openai`. Trois défauts distincts, tous vérifiés dans le code : (a) l'écran ne regardait que le profil, d'où des options grisées pour des clés qui fonctionnaient ; (b) `modules/tts.py` (voix Google et les trois voix Mistral), `modules/websearch.py` (Brave/Tavily), `modules/veille.py` (Exa), `modules/coanimm_ops.py` (OCR cloud) et une trentaine d'endroits de `main.py` lisaient `get_api_keys()` en direct — donc sans les clés globales ; (c) la cascade elle-même était RECOPIÉE dans `core/hub.py`. RÉPARÉ. La cascade n'existe plus qu'une fois, dans `core/database.py` : `get_api_keys_effectives()`, `API_KEYS_ENV`, `_cles_globales()`, `source_api_key()`. `hub._load_api_keys()` délègue — une seule source pour le chat et pour tout le reste. Remplacement mécanique des lectures : 40 lignes d'import et 44 appels dans `main.py`, plus les quatre modules. Deux routes : `/api/settings/api-keys` répond désormais sur les clés EFFECTIVES, et `/api/settings/api-keys/sources` dit l'ORIGINE (profil / globale / environnement) sans jamais livrer de valeur. Dans ⚙️ Paramètres, un champ hérité affiche « ✅ Fournie par les clés globales (serveur) — rien à saisir » au lieu de laisser croire qu'il manque. GARDE-FOU — ET UNE ERREUR QUE J'AI FAILLI COMMETTRE : remplacer `get_api_keys()` a aussi happé l'alias de SAUVEGARDE (`_db_get_api_keys`), ce qui aurait recopié les clés globales dans chaque profil à chaque enregistrement, où elles seraient restées figées et ne suivraient plus les changements du fichier global. Détecté en relisant la route, corrigé, et verrouillé par un test : la sauvegarde relit le PROFIL, le statut lit les EFFECTIVES. TESTS : nouveau `tests/test_cles_partagees.py`, 5 scénarios (ordre de la cascade, une valeur vide dans le profil ne masque pas la clé globale, origine annoncée, `hub` délégué à la source unique, plus aucune lecture directe dans les cinq fichiers, sauvegarde sur le profil) ; un test existant visait la table des variables d'environnement dans `hub.py` — il a attrapé le déplacement du premier coup, mis à jour pour pointer `core/database.py`. Vérifié : `py_compile`, `node --check frontend/app.js`, **121 scénarios CoaNIMM + 5 clés + 5 OCR au vert**, et re-mesure sur les profils réels (`hub._load_api_keys() == get_api_keys_effectives()` pour les cinq). RESTE À FAIRE — LA DEMANDE DE FOND DE LAURENT : il paie les clés et veut DÉCIDER lui-même quelle clé sert à quelle fonction (DeepSeek pour le chat, Gemini pour les images, Mistral pour les documents), sans que les profils de Nadia, Maya, Maïssane et Innès puissent y toucher. Le socle existe déjà (routage par tâche : `chat`, `image`, `vision`, `memoire`, `coanimm`), mais il est **par profil** : l'étape suivante est une **politique globale décidée par l'administrateur**, dans `nimm_global.json` (tâche par tâche, plus une tâche `documents` pour l'OCR), héritée par les profils non-administrateurs, avec les routes de réglage fermées par `is_current_user_admin()` (403) et les sections correspondantes masquées ou en lecture seule pour eux. |
| 03/12/2026 (OCR local réparé — et Indra OCR étudié, non installé) | **Question de Laurent : « Indra OCR est-il plus performant que l'OCR local de NIMM ? » La vraie réponse n'était pas dans la comparaison : l'OCR local ne fonctionnait pas.** INDRA, D'ABORD. C'est `datalab-to/indra` (même équipe que Surya et Marker), 2 060 étoiles, créé le 13/10/2026, 1,25 M de paramètres, **ONNX Runtime — ni PyTorch ni GPU**, 80+ langues dont le français sans pack à installer, images et PDF (sur un PDF numérique il lit la couche texte et n'OCRise que ce qui manque), sortie markdown/texte/JSON avec boîtes, étiquettes et ordre de lecture. Licence : code Apache-2.0, **modèles OpenRAIL-M**. Poids : **environ 200 Mo**. Ses benchmarks (les siens) : 78,9 OmniParseBench ; face à Tesseract, en-têtes/pieds 91,2 contre 35,5 et **tableaux 60,5 contre 1,0** ; 43,9 pages/s à 32 cœurs contre 2,92. Limites annoncées : cursive et crayon pâle difficiles, vieux scans à 20/100 pour tout le monde, projet de deux mois avec 17 issues ouvertes. **Non installé** : dans NIMM, Tesseract n'est que le PLAN B — le moteur de qualité est Mistral OCR (cloud) — et Indra contre Mistral n'a été mesuré par personne ici. Décision : d'abord réparer ce qui existait. LE DÉFAUT, MESURÉ SUR LA MACHINE DE LAURENT. Tesseract **5.5.0 était installé** (`C:\Program Files\Tesseract-OCR`) mais (a) **absent du PATH** — `pytesseract.get_tesseract_version()` levait TesseractNotFoundError, et NIMM ne définissait aucun `tesseract_cmd` (zéro occurrence dans tout le dépôt) ; (b) **sans le pack français** : `lang="fra+eng"` échouait, et le repli silencieux sur l'anglais rendait « garanti **6tre** prêt / **Echéance** fixée / **Etat** : a vérifier auprés ». Preuve par différence sur une même image : pack français → « être prêt, Échéance, État », anglais seul → « 6tre prêt, Echéance, Etat ». C'est exactement ce que Laurent obtenait. RÉPARÉ. `modules/enrichissement.py` : `_binaire_tesseract()` cherche le binaire (PATH, Program Files, Program Files (x86), LOCALAPPDATA, `tools/tesseract/`) — plus besoin de toucher au PATH ; `_dossier_langues_nimm()` retient `data/tessdata/` dès qu'il contient un `.traineddata` ; `_configurer_ocr_local()` pose `tesseract_cmd`, pointe `TESSDATA_PREFIX` et relit les langues RÉELLEMENT chargées (`get_languages`) ; `ocr_local()` ne demande plus que les langues disponibles et, si aucune ne l'est, lève un message clair avec la liste des présentes et l'installateur à lancer. **Deux pièges mesurés, pas supposés** : `TESSDATA_PREFIX` doit pointer le dossier `tessdata` LUI-MÊME sur Tesseract 5.5 (son parent échoue) ; et `--tessdata-dir` n'est pas un repli viable — sous Windows, pytesseract découpe la config avec `posix=False` et **garde les guillemets**, d'où un chemin `"G:\...\tessdata"/fra.traineddata` introuvable. La ligne du 11/06/2026 qui annonçait « repli de langue eng si fra absent » n'est donc plus vraie : le repli muet est remplacé par un refus explicite. LIVRÉS AUSSI : `installer_ocr_local.py` et son lanceur double-clic **`INSTALLER_OCR_LOCAL.bat`** (vérifie le binaire, télécharge `fra` + `eng` dans `data/tessdata/`, lit une image française et affiche ce qu'il a reconnu — ~37 Mo, aucun droit administrateur, `C:\Program Files` refusant l'écriture : PermissionError vérifiée) ; `data/tessdata/` ajouté au `.gitignore` (section « Modèles lourds »), sinon 37 Mo partaient au dépôt. TESTS : nouveau `tests/test_ocr_local.py` — 5 scénarios (binaire cherché sans PATH, langues de `data/tessdata` chargées, **lecture réelle avec accents « être » et « Échéance »**, langue absente refusée avec la liste, chaîne Mistral-puis-local intacte) ; il s'IGNORE proprement sur un poste sans Tesseract au lieu de faire échouer la suite. Vérifié : `py_compile`, 5 scénarios OCR au vert, **suite CoaNIMM toujours à 121 scénarios**, lanceur exécuté pour de vrai (« OCR local opérationnel, langue française comprise »). RESTE À FAIRE : si Laurent veut mieux qu'un Tesseract réparé, banc d'essai sur trois de SES documents (scan de facture, page de livre, tableau) comparant couche texte, Tesseract, Mistral OCR et Indra — et décider avec des chiffres, pas sur les benchmarks de l'éditeur. |
| 03/12/2026 (read_file — NIMM peut enfin lire un fichier de code, et le diagnostic dormait dans la doc depuis le 17/09) | **Constat de Laurent : « souvent NIMM me répond qu'il n'a pas accès à tel ou tel fichier », alors que tout était activé.** Il avait raison sur les deux points : ce n'était pas un réglage manquant, c'était une fonction absente. VÉRIFIÉ, PAS SUPPOSÉ. (a) Le garde-fou ne confine que les ÉCRITURES — `_nimm_open` ne refuse un chemin que si le mode contient `w`, `a`, `x` ou `+` ; les lectures sont libres. (b) Aucun outil ne savait lire : sur les 37 outils du chat, `list_files` ne donne que des noms, `write_file` écrit des documents, `run_code` exécute — et `extract_document_text` s'arrête à `_EXT_TEXTE = {txt, md, csv}` avec une coupe à 6 000 caractères sans numéros de ligne : un `.py` recevait « Format non pris en charge ». (c) Les « Dossiers autorisés » ne concernent que l'écriture — y ajouter un dossier ne change rien à la lecture, d'où l'impression que tout était activé. (d) Aucune trace de blocage dans `nimm.log`. **ET LE DIAGNOSTIC ÉTAIT DÉJÀ ÉCRIT** dans ce fichier le 17/09/2026, avec le cahier des charges VSBot et son socle `read_file` / `list_tree` / `write_file` / `replace_in_file` : il a été retrouvé par la mesure, pas par relecture — la doc avait raison avant le code. LIVRÉ. `op_read_file(path, offset, limit)` dans `modules/coanimm_ops.py`, déclaré dans `OPS_TOOLS`, `OPS_NAMES` et `dispatch_op`, donc exposé au chat par `core/hub.py` sans autre câblage. Lecture seule, partout où l'utilisateur désigne un chemin ; **par passages** (offset 1 = début, limit 200 par défaut, 800 au plus), avec numéros de ligne et annonce de la suite (« Il reste N lignes : rappelle read_file avec offset=… ») ; lignes de plus de 400 caractères **coupées et signalées** (ARCHITECTURE.md en contient de plusieurs milliers) ; refus explicites jamais par exception : dossier, introuvable, binaire, plus de 20 Mo, offset au-delà de la fin, fichier vide, et **encodage non UTF-8 refusé avec la position de l'octet fautif** (aucun repli silencieux, règle du projet). SECRETS. `coanimm_safety.is_nimm_secret()` ajouté — même règle que `_nimm_secret` du gabarit injecté (fichiers DIRECTS de `data/` : `.nimm_*`, `users.json`, `nimm_*.db`) mais appelable côté serveur ; l'outil refuse en plus, où qu'ils soient, les fichiers de clés (`.env`, `.env.*`, `.pem`, `.key`, `.pfx`, `.p12`, `.keystore`), exigence du cahier VSBot point 6. **Limite assumée** : le gabarit injecté ignore cette seconde règle, donc un script généré pouvait déjà lire un `.env` et le peut encore — l'y ajouter changerait le comportement des scripts existants, décision séparée. PROMPT. La règle de retenue de `build_system_prompt` dit désormais « va regarder (`list_files` pour un dossier, `read_file` pour le contenu d'un fichier) avant toute question » et « ne réponds JAMAIS que tu n'as pas accès à un fichier sans avoir essayé `read_file` » — sans quoi l'outil existerait sans être employé, et le symptôme survivrait à son correctif. BANC. `read_file` rangé dans `OUTILS_CONSULTATION` (`tests/banc_essai_retenue.py`), sinon ses verdicts seraient faux. TESTS. Nouveau `test_chat_read_file` (6 scénarios : passages numérotés, troncature dite, secrets de `data/` comparés au gabarit exécuté pour de vrai, fichier de clés, encodage refusé, refus propres, déclaration et rangement) — **121 scénarios au vert**, `py_compile` OK. DEUX AVERTISSEMENTS UTILES : la suite de tests ne s'exécute pas dans une console cp1252 (son premier `→` lève `UnicodeEncodeError`) — la lancer avec `PYTHONIOENCODING=utf-8`, le correctif propre étant un `sys.stdout.reconfigure` en tête du fichier de test ; et `test_pas_de_chemin_personnel_dans_le_code` a fait son travail, en détectant un fichier de capture de diagnostic laissé à la racine (retiré). RESTE DU CAHIER VSBOT : `list_tree`, écriture outillée avec diff, annulation, timeline. |
| 03/12/2026 (RTK — l'outil qui filtre les sorties de commandes : étudié, et écarté de NIMM) | **Laurent a demandé qui est « RTK » sur GitHub, et si on pouvait l'implémenter dans NIMM.** Réponse étudiée à la source, pas de mémoire. C'est **`rtk-ai/rtk`** — « RTK — Rust Token Killer » — organisation française créée le 30/01/2026 (Patrick Szymkowiak fondateur, plus Florian Bruniaux, Adrien Eppling, Nicolas Le Cam, Takayuki Maeda), site rtk-ai.app, **88 700 étoiles**, 5 700 forks, binaire Rust unique, zéro dépendance, moins de 10 ms de surcoût. Licence **Apache-2.0** pour la CLI, **BUSL-1.1** pour le moteur de compression (`engine/`) et le proxy (`proxy/`) — usage personnel et production gratuits, revente d'un dérivé interdite. Piège de nom signalé par eux-mêmes : `reachingforthejack/rtk` (« Rust Type Kit ») est un autre projet, sans rapport ; le bon se reconnaît à `rtk gain`. CE QU'IL FAIT : il réécrit les commandes de l'agent (`git diff` devient `rtk git diff`) et **compresse la sortie avant que le LLM la lise** (échecs seuls pour pytest, diffs sans en-têtes, arborescences à compteurs, logs dédupliqués). Leur propre réserve : les 60-90 % annoncés portent sur les **octets de sortie bash**, pas sur la facture, et les tokens sont estimés en octets divisés par 4. DÉCISION — **rien à implémenter dans NIMM, et rien installé.** Trois raisons vérifiées dans le code : (a) le contexte de NIMM est de la conversation, de la mémoire et des documents, jamais de la sortie shell — RTK n'a rien à y filtrer ; (b) le seul point de réinjection d'une sortie de sous-processus, `modules/coanimm.py` (vérification de script), tronque **déjà** à 3 000 caractères de stdout et 1 000 de stderr (lignes 1658-1659) ; (c) NIMM s'installe en Python (`requirements.txt`) — y greffer un binaire Rust casserait ce modèle sans gain sur les tokens de chat, et le `rtk-proxy` BUSL placé devant les appels LLM ferait passer les conversations par un démon tiers, contre le point de conception du projet. **La seule voie utile — et elle est pour moi, pas pour NIMM** : RTK fournit une intégration **Cline** (`hooks/cline`), mais de type « rules file » seulement (aucun hook programmatique) ; `rtk init` écrit un bloc dans **`.clinerules`**, c'est-à-dire dans les règles de collaboration — donc **niveau 3**, copie datée obligatoire, et ajout à la main en Partie B, jamais laissé à l'outil. Gains réels en perspective : sortie `pytest` (tests/ dépasse 100 scénarios), `git diff` et `git log` avant commit sur des fichiers de 384 Ko et 393 Ko. Gains faibles ailleurs : NIMM enchaîne peu de commandes shell, et RTK ne voit **pas** les outils de lecture de fichiers de Cline. État de la machine au 03/12/2026 : `rtk` **absent**, `winget` **v1.29.380** disponible (installation en une commande, sans compilation ; variante `rtk-oss` Apache-2.0 pur sans le moteur BUSL). Choix de Laurent : **on ne l'installe pas maintenant**, l'information est consignée. |
| 02/12/2026 (page d'accueil neuve, et le masque près de la zone de saisie) | **NIMM s'ouvrait d'office sur le dernier fil consulté ; il s'ouvre désormais sur une page neuve, et le masque se choisit là où la question se pose.** Demande de Laurent : arriver sur une page vierge « comme si un nouveau fil était ouvert », retrouver ses conversations en les choisissant dans la liste, et proposer près de la zone de texte « avec qui (quel masque) on souhaite interagir ». DÉMARRAGE. `init()` ne reprend plus `last-thread-id` : `_afficherPageNeuve()` remet `currentThreadId` et `currentTabId` à null, vide la zone des messages, affiche un accueil sobre (`🥨 Nouvelle conversation` + une ligne d'aide), met à jour la sidebar et la barre d'onglets, et rend le focus à la saisie. Le fil naît au premier message : `sendMessage()` le créait DÉJÀ quand aucun fil n'était ouvert, il ne restait qu'à lui passer le masque choisi. Aucune lecture de `last-thread-id` ne subsiste, et la création d'office d'une « Conversation générale » au premier lancement disparaît (elle polluait la liste d'un fil vide). MASQUE. Nouveau sélecteur `#input-mask-select` dans la barre d'actions de la saisie, synchronisé avec le fil ouvert (`selectThread`), avec une entrée « 🎛️ Potards ». Sur une page neuve, le choix est mémorisé dans `nimm-mask-prochain-fil` et devient le masque du fil à créer ; sur un fil ouvert, il change le masque DE CE FIL — ce qui demandait une route inexistante, le masque étant figé à la création : `POST /api/threads/{id}/mask` (contrôle d'existence du fil, `set_thread_mask`). Le tirage Ariston est déclenché si ce masque est choisi, et la modale « Nouveau fil » part du masque du sélecteur au lieu du réglage global. VÉRIFIÉ EN VRAI sur l'API : fil de test créé, masque `glaude` posé sur un fil existant, relu en base (`mask_id=glaude mode=mask`), fil supprimé — aucune donnée réelle touchée. TESTS : nouveau `tests/test_accueil_neuf.py` (6 cas hors-ligne : plus de reprise du dernier fil, page neuve vidée, premier message avec le masque, sélecteur présent et synchronisé, route de masque avec contrôle du fil, styles d'accueil) ; `node --check` et `py_compile` verts ; les 6 suites vertes et **115 scénarios** frontend au vert. Faux pas sans conséquence : `_scen.txt`, un fichier de capture écrit en UTF-16 par PowerShell, a fait échouer `test_tout_est_utf8` — c'est le contrôle d'encodage du projet qui a parlé, et il a bien fait ; fichier supprimé. |
| 02/12/2026 (appareils de confiance — le PIN n'est plus demandé à chaque lancement) | **Sur son PC, Laurent tapait son code PIN à chaque lancement de NIMM, alors que chaque machine devrait avoir son utilisateur.** Diagnostic : le verrou par profil existait déjà (PIN haché PBKDF2, jeton de déverrouillage, reconnaissance Tailscale pour les appareils distants), mais RIEN ne mémorisait « ce PC est celui de Laurent » — le jeton de session vivait en mémoire de page et disparaissait à chaque rechargement. Le mécanisme existant portait par ailleurs trois défauts de sécurité : jeton HMAC déterministe, donc identique sur tous les appareils ; sans expiration ; et inchangé après un changement de PIN. DISPOSITIF RETENU — appareil de confiance : le navigateur garde un jeton aléatoire long, le serveur n'en stocke que l'empreinte SHA-256 (fichier `data/appareils.json`, exclu du dépôt). Au premier déverrouillage réussi, l'appareil est mémorisé automatiquement (un toast le dit) ; aux lancements suivants NIMM reconnaît la machine et entre sans code. **Un appareil = un profil** : mémoriser un autre profil révoque le jeton précédent. Le jeton est révoqué automatiquement si le PIN du profil change (empreinte du PIN mémorisée) ou si le profil disparaît. [core/database.py] `creer_appareil`, `verifier_jeton_appareil`, `lister_appareils`, `revoquer_appareil(s)` ; `_appareil_public` ne laisse JAMAIS fuir une empreinte. [main.py] middleware : un jeton d'appareil vaut déverrouillage d'écriture **pour son profil uniquement** ; routes `GET /api/session/appareil`, `GET|DELETE /api/session/appareils[/{id}]`, et `POST /api/users/{id}/unlock` accepte `memoriser` + `appareil`. Namespace `session` choisi pour ne pas confondre avec `modules/appareils.py` (« Mes appareils », les notices). [frontend] badge `#profil-badge` dans la barre du haut (emoji + prénom, emoji seul sur téléphone, nom dans l'aria-label) : cliquer ouvre « Changer de profil », et le PIN du profil choisi est redemandé — c'est exactement le comportement demandé. Réglages → Utilisateurs → « Appareils de confiance » : liste des machines, « Oublier », « Oublier tous », visible par tous les profils et pas seulement l'administrateur. [.gitignore] `data/appareils.json`. VÉRIFIÉ EN VRAI, pas déduit : profil témoin sans PIN (mei) — création d'appareil, `GET /api/session/appareil` renvoie le bon profil et le bon libellé, liste, révocation, puis 404 immédiat. Preuve en conditions réelles : le PC de Laurent s'était déjà enregistré tout seul (« PC Windows / laurent ») pendant les tests. Faux pas signalé : ce jeton a été effacé lors du nettoyage des appareils de test — un seul PIN à retaper, l'appareil se réenregistre aussitôt. [tests] nouveau `tests/test_appareils.py` (8 cas hors-ligne : empreinte jamais en clair, fiche sans fuite, jeton absent refusé, révocation inconnue inerte, middleware pour son profil uniquement, routes présentes, badge et liste branchés, fichier non publiable). `py_compile` et `node --check` verts. Un BOM UTF-8 ajouté par mégarde à `main.py` par une réécriture PowerShell a été retiré (script UTF-8 explicite, accents vérifiés intacts). |
| 02/12/2026 (ontologie — trois axes séparés, plus aucun prédicat rejeté en silence) | **Le trieur de Laurent, validé par la mesure : un fait combine trois axes indépendants (domaine sémantique / prédicat / régime temporel), pas une catégorie fourre-tout.** Constat de départ mesuré sur un cycle de rattrapage : **18 triplets perdus sur 74 proposés (24 %)** pour prédicat inconnu (`commande` 6×, `relation`, `evaluation`, `expose`, `achat`, `connaissance`, `activite`, `collaborateur`, `niveau_scolaire`, `cursus`). Cause : la liste fermée existait mais le gabarit de prompt ne la donnait pas — il n'offrait qu'une poignée d'exemples par thème, donc le modèle inventait. TROIS DÉCOUVERTES EN CHEMIN. (1) `CATEGORIES_PERMANENT = {famille, sante, croyances}` était défini et **jamais appelé** : `ARCHITECTURE.md` annonçait une règle qui n'existait pas dans le code — constante retirée, doc corrigée. (2) `type_temporal` contenait **24 valeurs inventées sur 183 souvenirs** (`futur` 17, `engagement` 3, `present` 2, `passe` 2), aucune validation à l'entrée. (3) Croisement mesuré : **72 faits structurels** (dates de naissance, métiers, lieux de naissance, diplômes) sont rangés dans un domaine « à oubli » mais survivent parce qu'ils sont `permanent` — et à l'inverse 4 faits épisodiques (`examen médical`, `pipis hors litière`) sont protégés à tort par leur domaine `sante`. Le régime protège donc déjà mieux que le domaine : c'est l'argument de Laurent, mesuré. ARCHITECTURE RETENUE — treillis, pas arbre : le domaine est une **étiquette** attachée au prédicat (prédicat → domaine), pas un contenant ; le « trieur à trois étages » est la **vue de navigation** offerte au LLM, jamais stockée. `modules/memory.py` porte `DOMAINES` (12 domaines — les 9 existants plus `identite`, `finances`, `evenements` —, 162 prédicats) ; `ONTOLOGIE` et `PREDICATS_CANONIQUES` en sont **dérivés**, donc plus de divergence possible. `REGIMES = (permanent, persistant, episodique)` fermé ; `normalize_regime()` applique trois garde-fous : prédicat structurel → **régime figé** (`PREDICATS_REGIME_FIGE` : un `enfant` mal étiqueté `episodique` ne peut plus s'oublier en 7 jours), **plancher de durabilité** (`REGIME_PLANCHER` : un achat n'est pas un épisode — constaté à la mesure, l'imprimante sublimation sortait en `episodique`), valeur inconnue → défaut du prédicat avec alias (`futur`/`present`/`passe`/`engagement`). **Plus de rejet sec** : un prédicat inconnu part en **quarantaine** sous `anecdote` (régime episodique, 30 jours), libellé d'origine conservé dans `contexte`, triplet complet au journal. Le domaine n'est plus deviné : `_infer_categorie()` lit l'ontologie ; les mots-clés ne servent qu'au repli des prédicats legacy. 28 prédicats récupérés au passage — les liens de personne (`connaissance`, `oncle`, `cousin`, `chef`, `avocat`, `professeur`…) que `PREDICATS_LIEN_PERSONNE` utilisait déjà mais que la liste rejetait à l'entrée : incohérence du graphe de connaissances corrigée. [core/hub.py] `_bloc_predicats_ontologie()` génère la liste groupée par domaine, injectée dans les gabarits via `{{PREDICATS}}` — une seule source de vérité, aucune liste recopiée dans cinq fichiers ; le `_infer_categorie` + `_CATEGORIE_KEYWORDS` de `hub.py`, **jamais appelés**, sont supprimés (ils doublonnaient la version de `memory.py`). [data/prompts] `memoire_default/deepseek/anthropic/mistral/gemini/ollama.txt` appellent `{{PREDICATS}}`, consigne « EXACTEMENT un mot de cette liste », repli `anecdote` explicite, `type_temporal` ramené à trois valeurs avec leur sens ; copies datées `.bak_avant_ontologie_20261202` ; le gabarit du petit modèle local (`memoire_ollama_llama3_1_8b.txt`) est **volontairement exclu** (162 mots le noieraient). [core/database.py] `THEME_LABELS` reçoit `Identité`, `Finances`, `Événements`. **Mesure après** : même échange piège (scolarité, oncle, collaborateur, achat, avocat), vrai appel DeepSeek — **100 % des triplets acceptés, 0 en quarantaine, 0 perdu** (contre 24 % de perte le matin). VÉRIFIÉ : `py_compile` sur `modules/memory.py`, `core/hub.py`, `core/database.py` ; nouveau `tests/test_ontologie.py` (9 cas : cohérence domaine/régime, zéro prédicat perdu, liens de personne acceptés, domaine déclaré et non deviné, régimes inventés ramenés, régime figé, plancher de durabilité, décroissance par régime, gabarits branchés sur `{{PREDICATS}}`) ; `tests/test_task_routing.py` adapté au nouveau placeholder ; `tests/test_worker_echec_extraction.py` et `test_tts_emojis.py` toujours verts. PHASE 2 — LA DÉCROISSANCE PASSE AU RÉGIME. `DECAY_RATES` (par domaine) devient `DECAY_PAR_REGIME` : `permanent` 0 %/j · `persistant` 0,3 %/j · `episodique` 1 %/j — barème doux choisi après simulation des trois barèmes possibles sur les 183 souvenirs réels (A : 1 fiche sous le seuil, B : 18, C : 23). `effective_poids()` et `apply_decay_on_startup()` relisent le régime via `normalize_regime()`, donc les 24 valeurs inventées et les prédicats structurels mal étiquetés sont corrigés **à la lecture, sans migration de données**. Mesure avant/après sur données réelles : **0 fiche supprimée** au prochain démarrage, 19 poids relevés (`Innès/domicile=Nancy` +425 %, `Innès/diplome` +417 %, `Nadia/diplome=LIMM` +385 %, `tel_portable` +216 % — des faits que l'ancienne devinette de domaine faisait s'effacer), 8 baisses toutes justifiées (`Maïssane/probleme_sante=examen médical` 2.0 → 0.41, tarte aux pommes, pipis hors litière). PRÉCISION D'HONNÊTETÉ : le poids effectif sous le seuil ne rend pas seulement muet — `apply_decay_on_startup()` **supprime** la fiche au démarrage. L'affirmation « rien n'est supprimé » était fausse et a été corrigée avant d'écrire le code. MÉNAGE DU LEGACY. Copies datées `data/nimm_*.db.bak_avant_menage_legacy_20261202` (integrity=ok), puis sur les 44 lignes hors liste : 11 **reclassées** (`medecin_traitant`→`medecin`, `telephone`→`tel_portable`, `possession`→`equipement`, `benevolat`→`engagement`, `comportement`→`trait`, `evenement`→`anecdote` ×3, `activite`→`metier`, `ex_conjoint`→`statut_relation`, `veut_partir`→`intention`) et 33 **supprimées** (périmés, doublons, tâches faites, questions posées, objets sans sens autonome : `trajet`, `chargement`, `cible`, `alerte`, crêpes…). Résultat : **0 ligne hors liste** sur les cinq bases (105 / 28 / 12 / 3 souvenirs). Effet secondaire trouvé en chemin : le reclassement de `veut_partir` vers le domaine `projets` (1,5 %/j) l'avait fait tomber à 0,059, donc condamné à la suppression au redémarrage — le barème par régime le ramène à 0,477. FAUX PAS TROUVÉ APRÈS COUP, ET CORRIGÉ. Le reclassement de trois `evenement` en `anecdote` les a fait passer d'un régime invalide (`futur`, jamais purgé) à `episodique` (purgé au-delà de 30 jours) : la purge des épisodiques les a emportés dans l'heure, parce qu'ils avaient cinq mois. Repérés en comparant la base au journal (`[WORKER] 🗑️ 3 souvenir(s) episodique(s) expire(s)`) — mon premier script de comparaison les masquait, un `if raison:` avalait les cas non expliqués. Restaurés depuis la copie datée avec une date du jour (`Maïssane/anecdote=oral du bac`, `Laurent/anecdote=colis BOYA`, `Nadia/anecdote=anniversaire surprise`). Leçon écrite dans le code : reclasser un fait ancien vers un régime purgeable sans rafraîchir sa date le condamne à disparaître. Correctif de fond au même endroit : `purge_episodic_memories(exclure_predicats)` reçoit les 40 prédicats à régime FIGÉ — sans quoi un `diplome` ou un `enfant` mal étiqueté `episodique` par un ancien modèle était purgé, alors que le reste de la mémoire relit le régime via `normalize_regime()`. `database.py` ne pouvant importer `modules.memory` (cycle), la liste vient de hub.py. VÉRIFIÉ : `py_compile`, `tests/test_ontologie.py` (9 cas, dont « même domaine santé, deux régimes, deux destins »), `test_task_routing`, `test_worker_echec_extraction` et `test_tts_emojis` verts. |
| 02/12/2026 (mémoire muette depuis le 25/08 — le gabarit de prompt n'avait pas suivi) | **NIMM n'enregistrait plus aucun souvenir, sans le dire.** Constat de Laurent (« Maïssane à l'IFSI de Sélestat n'apparaît pas dans la mémoire »). Mesure d'abord : dans `nimm_laurent.db`, la dernière écriture de la table `memory` datait du **25/08/2026**, alors que les conversations vont jusqu'au 01/12 et que **tous** les messages portaient `processed_for_memory = 1` — le worker tournait donc, et n'écrivait rien. CAUSE, prouvée par comparaison et non par déduction : `data/prompts/memoire_deepseek.txt` (ainsi que `memoire_anthropic.txt` et `memoire_mistral.txt`) décrivait encore l'ancien format `%%MEM:type\|sujet\|predicat\|…%%`, alors que `extract_memories_from_window()` lit désormais un **tableau JSON** via `_parse_llm_json()`. Le routage `memoire` du profil pointe sur DeepSeek **sans modèle**, donc `_resolve_model()` donne `deepseek-flash` : `_load_memoire_prompt_template()` cherchait `memoire_deepseek_deepseek_flash.txt` (absent), trouvait `memoire_deepseek.txt` (périmé) et **ne descendait jamais** jusqu'à `memoire_default.txt`, qui était pourtant le bon. Preuve : même échange, deux prompts, vrai appel DeepSeek — gabarit périmé → 8 lignes `%%MEM:` → `_parse_llm_json()` renvoie `[]` → **0 objet exploitable** ; gabarit JSON → 4 objets (`Laurent/enfant=Maïssane`, `Laurent/conjoint=Nadia`, `Maïssane/diplome=…IFSI de Sélestat`, `Nadia/diplome=…`). AGGRAVANT, la vraie cause de l'irréversible : `_worker_process_user()` marquait les messages traités **même quand l'extraction échouait**, donc un fait jamais extrait ne repassait plus jamais dans le filtre. CORRECTIFS. (a) Les trois gabarits périmés reçoivent le contenu de `memoire_default.txt`, nom de fichier conservé (aucun code changé) ; copies datées `memoire_*.txt.bak_avant_maj_20261202`. (b) `extract_memories_from_window()` renvoie désormais **-1** en cas d'échec technique, distinct de 0 (« rien à retenir ») ; contrat documenté dans sa docstring. (c) `_worker_process_user()` ne marque plus les messages traités sur -1, compte les fils en échec et le dit dans le journal ; `memory_worker()` attend **5 min** au lieu de 30 s quand un cycle a échoué, pour ne pas marteler l'API en boucle et laisser le journal lisible. (d) `memorize_thread()` applique la même règle pour la passe manuelle. RATTRAPAGE. Copies datées `data/nimm_{laurent,maya,nadia}.db.bak_avant_rattrapage_memoire_20261202` par l'API `backup` de SQLite (cohérente même application ouverte), `integrity_check = ok`, puis `processed_for_memory = 0` sur les messages postérieurs au 25/08 : 158 (laurent), 158 (maya), 171 (nadia). **Redémarrage indispensable** : le gabarit est mis en cache dans le processus (`_memoire_prompt_cache`), un simple remplacement de fichier n'aurait rien changé. RÉSULTAT MESURÉ après relance : laurent 124 → 133 souvenirs, maya 15 → 16, nadia 24 → 28, plus aucun message non traité, aucune erreur dans `nimm.log`. VÉRIFIÉ : `py_compile` sur `core/hub.py`, `main.py` et les deux tests ; `tests/test_task_routing.py` gagne deux cas (tout gabarit `memoire_*.txt` doit demander le JSON v2 et insérer `{{CONV_TEXT}}` ; `deepseek`/`deepseek-flash` charge bien un gabarit JSON) — 7 gabarits contrôlés ; nouveau `tests/test_worker_echec_extraction.py`, hors-ligne (échec -1 → aucun message marqué et erreur comptée ; succès 0 et 3 → messages marqués ; `memorize_thread` en échec → rien de marqué). RELEVÉ HORS PÉRIMÈTRE, à traiter séparément : (1) le LLM produit des prédicats hors taxonomie (`niveau_scolaire`, `cursus`, `evaluation`, `expose`) que la liste fermée rejette en silence — des faits se perdent encore là ; (2) le worker ne relit que les 80 derniers messages d'un fil, or deux fils dépassent cette fenêtre (102 et 206 messages) ; (3) quelques scories d'extraction (`Laurent/enfant=Sinok`, `Nadia/enfant=fille d'environ 11 ans`) à trier à la main dans l'onglet Triplets. |

| 29/11/2026 (TTS — les émojis ne sont plus lus à voix haute) | **La voix lisait parfois les émojis.** Cause trouvée et mesurée : dans [modules/tts.py], `_clean_text()` ne retirait que trois plages Unicode (plans supplémentaires, U+2600-27BF, U+2B00-2BFF). Tout le bloc « symboles » arrivait donc intact au moteur — sablier U+23F3, montre U+231A, réveil U+23F0, triangle U+25B6, carré U+25AA, info U+2139, plus les signes U+2122 et U+00A9 — et une touche de clavier (U+20E3) laissait un chiffre orphelin. Nettoyage réécrit en cinq temps, commentés dans le code : touches de clavier (le caractère de base part avec l'émoji), plans supplémentaires, plages emoji officielles du plan de base, sélecteurs de variante / ZWJ, puis recollage de la ponctuation (« mot , suite » → « mot, suite ») — limité à la virgule et au point, car en français l'espace avant `;` `:` `!` `?` est correct (le nouveau test l'a attrapé du premier coup). Deux moteurs ne nettoyaient RIEN : `synthesize_voxtral()` et `synthesize_mistral_speech()` envoyaient le texte brut à l'API Mistral ; ils appellent désormais `_clean_text()` et retournent `None` si le texte ne contient plus rien. Les quatre autres (Kokoro, Piper, Edge, Gemini) passaient déjà par ce nettoyage ; les quinze masques qui déclarent une voix utilisent tous Edge, donc ils étaient déjà protégés pour les émojis déjà couverts. Vérifié : `py_compile`, nouveau `tests/test_tts_emojis.py` (16 émojis de tous les blocs, texte utile préservé, idempotence, nettoyage réellement appliqué sur Voxtral et Mistral avec doublures — aucun réseau), `tests/test_tts_allemand.py` toujours vert, et une vraie synthèse Edge sur « la route est libre … et le ciel dégagé … » (23 328 octets d'audio). Observation hors périmètre : un tableau Markdown reste lu avec ses barres verticales (« | A | B | ») — à traiter si ça gêne. |
| 22/11/2026 (Conversation Live — le panneau épuré sur téléphone) | **Sur téléphone, le panneau Live débordait : visage coupé en haut, grande zone vide sous le titre, transcription écrasée à une ligne.** Trois causes qui se renforçaient. (1) [styles.css] `.live-tete-texte` a `flex: 1 1 240px` : sur PC c'est une largeur, mais sous 560 px `.live-tete` passe en colonne et cette base devient une HAUTEUR de 240 px — la zone vide. Corrigé en colonne par `flex: none; min-width: 0`. (2) Le panneau, trop haut, laissait `.modal-box` (flex en colonne, `overflow-y: auto`) écraser l'élément le plus compressible : la transcription tombait à 18 px. Corrigé sur téléphone par `#live-transcript { flex: none; height: 9em; }` (130 px mesurés), et le panneau se resserre (`gap: 10px`, `padding: 14px`). (3) [app.js] à l'ouverture, le focus va sur « Raccrocher », en bas : le navigateur faisait défiler le panneau qui débordait, et le visage sortait par le haut. Le focus va toujours sur « Raccrocher », mais avec `focus({ preventScroll: true })`. [index.html] les trois aides du Live (sous le titre, sous la transcription, sous « Écrire au lieu de parler ») portent la classe `live-aide` : sur téléphone seulement, elles sont masquées à l'œil (technique « visually hidden ») mais restent lues par TalkBack et NVDA, reliées aux champs par `aria-describedby`. Sur PC, rien ne change : tout vit dans le `@media (max-width: 560px)`. Vérifié : `node --check`, 115 scénarios au vert ; côté Claude, rendu dans Chrome de la vraie page sur un écran de 385 x 835 avant et après (avant : panneau qui défile, transcription à 18 px ; après : panneau entier sans défilement, transcription à 130 px). Non vérifié : sur le téléphone de Laurent. Cache-busting : `20261122-live-mobile` (les deux fichiers). |
| 21/11/2026 (Conversation Live — deux visages, et la bouche suit la vraie voix) | **Le visage change d'allure et la bouche suit enfin le volume réel de la voix.** Laurent trouvait le premier visage « blob » ; deux styles le remplacent, au choix. [app.js] section « Le visage » réécrite : une grille de base calculée une fois (`_liveVisageConstruire`, valeurs sans couleur : tons 0-3 ou pièces `cl`/`co`/`v`/`f`/`bo`/`bl`/`p`/`s`/`g`), puis deux rendus. **Pixel** (`_liveVisageDessinerPixel`) : tête mi-esprit mi-machine — ailettes, visière à balayage, modules audio, voyant frontal (ambre à l'écoute, cyan en parole, rouge en erreur), bouche-égaliseur à 8 barres ; ombrage tramé (Bayer 4x4) sur 4 tons, contour clair côté lumière et sombre côté ombre, respiration d'un pixel, regard qui glisse d'un pixel. **Hexa** (`_liveVisageDessinerHexa`) : la même tête en chiffres hexadécimaux qui changent sans arrêt, seule la couleur dessine le volume ; en-tête et pied dans les lignes vides de la grille. Les 8 états ont chacun leur rendu (connexion : ligne de balayage ; réflexion : trois points ; erreur : yeux en x ; micro coupé : témoins éteints ; fini : yeux fermés). **Lip-synch** (`_liveVisageVolume`) : en Gemini, lecture de l'analyseur déjà posé pour l'anti-écho (`_liveSortieAnalyse`) ; en mode chaîne, `_liveVisageCapterTTS` branche un analyseur sur la voix TTS via `captureStream()` dans `_liveMicCtx`, sans rien relier à la sortie ni au micro (même montage que l'analyseur du micro `_liveAnalyse`). `mozCaptureStream` est **exclu** : sous Firefox il retire le son des haut-parleurs. Sans capture (Firefox, Safari), la bouche garde un rythme simulé. Attaque franche, relâchement doux. **Cadence** : une image toutes les 90 ms (`LIVE_VISAGE_PAS`) au lieu de 60 par seconde — l'à-coup rétro, et la batterie du téléphone. **Bug corrigé** : la palette se cherchait sous `data-theme` = `clair`, alors que le thème clair s'appelle `light` : il retombait sans le dire sur la palette sombre. La tête a désormais ses propres couleurs pour sombre et clair, et une palette Amstrad à quatre encres (Hexa en VT323, « Ready », préfixe `&`). [index.html] la case `live-set-visage` devient une liste (Pixel / Hexa / Aucun), même identifiant, même clé `localStorage nimm-live-visage` : l'ancien `oui` est lu comme `pixel`, `non` reste `non` ; étiquette et `aria-describedby` (`live-set-visage-aide`) — NVDA annonce désormais une liste déroulante au lieu d'une case. Le canvas passe à 512 x 512 (cellule de 16) pour des caractères nets. [styles.css] visage à 200 px sur PC, `min(64vw, 240px)` sur téléphone (le visage y passe au-dessus du texte), `.style-hexa` sans `pixelated` ; le halo de fond est conservé volontairement. Le visage reste `aria-hidden`, l'état écrit reste la référence. [tests] nouveau scénario permanent `test_live_visage` (liste étiquetée, canvas 512 décoratif, ancien `oui` compris, bouche branchée sur les deux moteurs, pas de `mozCaptureStream`, thème lu sous son vrai nom). Vérifié : `node --check`, 115 scénarios au vert sous Windows ; côté Claude, rendu dans Chrome de la vraie page (PC 1280 px et téléphone 390 px, thèmes sombre et Amstrad, deux styles), aucune erreur JavaScript, réglage relu et enregistré. **Vérifié sur le terrain le 21/11/2026** : le visage s'affiche et la bouche suit la voix en usage réel (le moteur employé n'a pas été consigné). Cache-busting : `app.js?v=20261121-live-visage-hexa`, `styles.css?v=20261121-live-visage-css`. |
| 21/11/2026 (Conversation Live — NIMM ne se répond plus à lui-même) | **Sur PC, le micro reprenait la voix de NIMM : il se prenait pour son interlocuteur et la conversation tournait toute seule.** Constat de Laurent, vérifié aussi sur un second téléphone : l'annulation d'écho du navigateur est excellente sur certains appareils et insuffisante ailleurs. Deux remparts, complémentaires. (1) **Côté Google** — [modules/live.py] `SENSIBILITES` (`normale`, `prudente`, `forte`) et `sensibilite_valide()` ; `construire_setup(..., sensibilite=None)` remplit `realtimeInputConfig.automaticActivityDetection` (`startOfSpeechSensitivity`, `endOfSpeechSensitivity`, `prefixPaddingMs`, `silenceDurationMs`). Valeurs relevées dans le **schéma public v1beta** : seules `HIGH` et `LOW` existent, il n'y a **pas** de `MEDIUM` — l'inventer aurait fait échouer l'ouverture de la session entière. Défaut : `prudente` (plus de parole avant de valider un début, plus de silence avant de valider une fin). [main.py] la passerelle transmet `reglages['sensibilite']`, avec repli sur `SENSIBILITE_DEFAUT`. (2) **Côté navigateur** — [app.js] filtre anti-écho `_liveFiltrerMicro` : un analyseur mesure le son qui sort (`_liveSortieAnalyse`, branché dans `_liveJouer`), et tant que NIMM parle (`_liveProchain > currentTime`) **rien n'est envoyé**, sauf si le niveau du micro dépasse `max(seuil, niveau de sortie × facteur)` pendant la durée `tenue`. Les morceaux retenus (tampon d'environ 480 ms) repartent d'un coup quand la parole est confirmée : le début de la phrase n'est pas perdu, et NIMM est interrompu (START_OF_ACTIVITY_INTERRUPTS). Réglage **propre à l'appareil** (`localStorage nimm-live-sensibilite`), car il dépend des haut-parleurs, du micro et du volume — pas du profil. [index.html] select `live-set-ecoute` dans ⚙️ Paramètres → Conversation Live. [tests] nouveau scénario permanent `test_live_anti_echo` (valeurs VAD réelles, défaut plus patient que « normale », config réellement transmise, filtre branché sur le flux micro, réglage présent). Vérifié : `node --check`, `py_compile`, 14 scénarios au vert, et surtout **une vraie session Gemini ouverte avec la configuration prudente — `setupComplete` reçu**, donc les champs sont acceptés par le service. Cache-busting : `20261121-live-anti-echo`. |
| 21/11/2026 (Conversation Live — le visage, et le départ en un clic) | **Le mode Live s'ouvre d'un seul clic, avec un visage de pixels.** [index.html] la modale de lancement disparaît : ses réglages (moteur, voix, outils) rejoignent ⚙️ Paramètres → section « Conversation Live », et un réglage d'affichage du visage est gardé par le navigateur (`localStorage nimm-live-visage`, choix d'interface, pas un réglage de NIMM). Le panneau `#live-panel` passe à 720 px / 92 vh et porte un `<canvas id="live-visage">` **décoratif** (`aria-hidden`) : tête carrée aux coins coupés, yeux avec reflet, nez, bouche, clignement ; les états suivent la conversation (connexion, écoute, parole, réflexion pendant un outil, erreur, micro coupé) et la bouche s'anime au rythme de la parole — **pas encore sur le volume réel du son**, c'est le lot suivant (lip-synch par analyse de la sortie audio). L'état reste écrit dans `#live-etat` (aria-live polite), la transcription reste un `textarea` readonly silencieux, `prefers-reduced-motion` fige l'animation et l'onglet en arrière-plan l'arrête. [app.js] `_liveOuvrirModale` est remplacé par `_liveDemarrer` : les options sont **préchargées** (`_liveOptionsPrecharger`) pour que le clic ouvre la session sans aller-retour ; `_liveLancer` crée le contexte audio de sortie pendant le clic (sinon Chrome le laisse suspendu et le panneau reste muet) et le réveille ; en mode chaîne, `_liveMicCtx.resume()` pour la même raison (sinon l'analyse du micro rend zéro et NIMM n'entend rien). [styles.css] `#live-panel .live-box`, `.live-tete`, `.live-visage` (`image-rendering: pixelated`), palettes sombre / clair / Amstrad, adaptation mobile. [tests] `test_live_accessible` et `test_outils_en_live_cables` mis à jour (identifiants `live-set-*`, visage aria-hidden, absence de `#live-modal`, présence de `_liveOptionsPrecharger`). Cache-busting : `20261121-live-visage`. Vérifié : `node --check frontend/app.js`, `py_compile main.py modules/live.py`, 6 scénarios Live permanents, aucun doublon d'identifiant dans `index.html`. |
| 16/11/2026 (Claude lit le dépôt : consignes de session) | **Claude travaille désormais à partir du dépôt GitHub, sans que Laurent réimporte les fichiers à chaque session.** Nouveau `CLAUDE.md` à la racine : le dépôt comme seule source du code, une arborescence (34 modules Python, 11 masques, `core/`, `frontend/`, `tests/`, `bonds/`, `docs/`), l'avertissement sur les fichiers volumineux à lire par plages, la forme des blocs (`## Bloc #NN`, sous-blocs `01a`…, FIND unique, 3 à 10 lignes de contexte), les conventions (UTF-8 strict, `python` et `findstr` pour les commandes exécutées sous Windows, émojis dans les libellés visibles et jamais dans le code), l'accessibilité, et « jamais vérifié sans l'avoir fait ». Claude annonce désormais, avant toute proposition, la date de version du fichier et la dernière ligne du Changelog : une lecture périmée se voit à la première phrase. Corrigé après relecture par Claude : 34 modules et non 46 (les 46 comptaient les 11 masques et un `.bak`), règle des émojis explicitée, conventions Windows limitées aux commandes exécutées chez Laurent, tests possibles (navigateur à réponses simulées, 113 scénarios) sauf l'appli complète, dépôt rattaché à la conversation et non au projet. `.clinerules` est sorti du `.gitignore` et publié : Claude peut enfin lire la règle qui fait foi, et le `.bak` des règles reste exclu. Nettoyages : `modules/coanimm.py.bak_avant_video_20260925` (sauvegarde suivie par erreur, contenu conservé dans l'historique) et `data/nimm.db` (0 octet, jamais suivi, jamais utilisé, source de confusion avec les bases par profil) supprimés. Vérifié : 113 scénarios permanents. |
| 16/11/2026 (fenêtre Images — créer sans se perdre) | **La fenêtre « Images » dit ce qu'on peut faire et dans quel ordre.** Constat de Laurent et de Nadia devant l'écran : la zone « Décris l'image » était noyée parmi six réglages qu'on touche rarement ; on ne savait pas si l'image de référence était obligatoire, ni si un nouveau clic retouchait l'image précédente ou en créait une autre ; la demande restait dans le champ et l'ancien aperçu survivait jusqu'au Ctrl+F5. [index.html] le volet « Image » devient « Créer une image » : champ de description en tête, puis un `<details>` **replié** qui reprend modèle, format, résolution, référence et case « décrire » (mêmes identifiants, même ordre), puis le bouton « Générer l'image ». Le sous-bloc n'a volontairement PAS d'identifiant `studio-…-details` : `test_une_seule_porte_vers_les_images` compte les volets du panneau et en attend trois. Le titre du bloc replié porte un **résumé** (`⚙️ Réglages : Nano Banana (Flash) · Carré (1:1) · 512 — cliquer pour modifier`) qui ajoute « avec image de référence » ou « sans description » quand c'est le cas : une référence cachée dans un bloc replié se serait oubliée. Ordre des volets : Créer une image, **Manipuler une image**, puis Vidéo — Veo (la retouche suit la création, la vidéo est l'usage rare). [app.js] `_stImgResume()`, rappelée à chaque changement de modèle, format, résolution, référence ou description. Résultat : titre « Image créée » et rappel « Ta demande : … », puis trois actions — « ✏️ Retoucher cette image » (passerelle `window._retoucherCetteImage(url, alt)` : l'image créée devient le point de départ de « Manipuler une image » en passant par `_retoucheResultat`, sans téléchargement ni rechoix de fichier, avec vignette et « ✕ Retirer »), « 🔁 Refaire autrement » (remet la demande dans le champ), « ➕ Nouvelle image » (vide champ, résultat et référence). Le champ est vidé après une génération réussie ; `_stImgRaz()` efface l'aperçu à l'ouverture du panneau, sauf génération en cours (`_stImgEnCours`). Le message d'état se réduit à « Image prête en N secondes. » : c'est la zone d'annonce du lecteur d'écran, la seule à dire qu'une image vient d'apparaître. **Accessibilité :** aucun identifiant, `aria-label` ni zone `role="status"` retiré. La description en texte brut, qui doublait l'`alt` déjà porté par la vignette, passe dans un `<details>` replié « Description de l'image (copiable) » — gardée pour la lecture ligne à ligne et le braille — et n'est plus créée quand il n'y a pas de description. Vérifié dans un navigateur sans tête avec des réponses d'API simulées (réglages, génération, retouche, nouvelle image) et par les 113 tests permanents. Cache-bust `20261116-studio-image`. |
| 21/10/2026 (mise à jour de Nando récupérée, dépôt synchronisé) | **Les six commits poussés par Nando entre le 18 et le 20/10 sont désormais dans le dépôt de Laurent, sans rien perdre du travail local.** Fusion en deux temps : d'abord `origin/main` jusqu'à `cc7b743` (volet institutionnel complet — préparer une réunion, rédiger un avis avec extraits vérifiés, suivre un texte réglementaire ; audit de sécurité du 18/10, quatre failles corrigées ; audit lot 2, promesses tenues et accessibilité ; relevé de décisions qui vérifie ses extraits), puis les deux commits « Mes appareils » (`68a4017`, `f9981fc` : modes d'emploi de la maison archivés et interrogeables, mode d'emploi joint au trombone). UN SEUL conflit, dans le tableau de ce Changelog : les deux côtés conservés, lignes du 18 au 20/10 en tête, puis 29/09 et 25/09 ; la seconde fusion est passée seule. Vérifications : `py_compile` sur les onze fichiers Python touchés, et `tests/test_coanimm_agentique.py` — **113 scénarios, tous verts**. Un défaut du test corrigé au passage, invisible sous Linux : `zipfile.ZipFile(chemin)` n'était jamais refermé, ce qui VERROUILLAIT le `.docx` temporaire sous Windows (`WinError 32` au nettoyage du dossier temporaire, donc échec du test chez Laurent alors qu'il passe chez Nando) — passé en `with`. Aucune donnée, aucune base, aucun réglage touché. |
| 20/10/2026 (mode d'emploi joint au trombone) | **Un PDF joint dans le chat peut désormais être archivé comme mode d'emploi, sans donner de chemin.** Limite signalée le 18/10 : `/api/upload` ne gardait que le texte d'un PDF. [modules/appareils.py] `garder_televersement()` / `reprendre_televersement()` : les octets sont gardés EN MÉMOIRE VIVE seulement — jamais sur disque, car un PDF joint pour un résumé confidentiel ne doit laisser aucune trace —, 2 heures au plus, 5 fichiers au plus, perdus au redémarrage ; seul l'archivage demandé écrit le fichier dans `data/appareils/`. « dernier » désigne le plus récent. [main.py] `/api/upload` ajoute « téléversement tXXXXXX » à l'en-tête du texte d'un PDF ; l'interface envoie déjà ce texte au modèle, donc AUCUNE modification du frontend. [core/hub.py] paramètre `televersement` de `ajouter_appareil` (prioritaire sur lien, chemin et recherche), message clair quand le fichier a été oublié ; consigne : n'archiver QUE si l'utilisateur le demande. Éprouvé de bout en bout : rien sur disque avant l'archivage, archivage par référence et par « dernier », oubli après 2 h, plafond de 5. Contrôles ajoutés à `test_modes_emploi_archives_et_interroges`. **113 scénarios.** |
| 18/10/2026 (mes appareils — modes d'emploi) | **Idée de Fernando : archiver les modes d'emploi des appareils de la maison et les interroger, y compris en se faisant décrire les schémas.** Choix arrêtés avec lui : schémas décrits À LA DEMANDE (seules les pages utiles partent au modèle de vision, pas le manuel entier) ; fiche simple (nom, marque, modèle, pièce). [modules/appareils.py] NOUVEAU. Le PDF d'origine est CONSERVÉ (`data/appareils/`, gitignoré) — c'est là que sont les schémas, la base de connaissances ne garde que le texte — et le texte est découpé PAR PAGE (tables `appareil`, `appareil_passage` dans la base du profil), pour qu'une réponse dise « page 23 ». Recherche par le sens si les embeddings sont là, sinon par RACINES (« régler » retrouve « Réglage ») sans que le nom de l'appareil fausse le classement — deux défauts trouvés en éprouvant le parcours, corrigés. Recherche en ligne : web puis téléchargement par `net_guard.safe_request` ; un PDF n'est retenu que s'il contient la référence du modèle (un manuel du mauvais modèle donnerait des réglages faux avec aplomb), et chaque essai écarté est rapporté — beaucoup de fabricants bloquent le téléchargement automatique. Réponse : uniquement d'après les extraits, pages citées, étapes numérotées, avertissements de sécurité repris. Vision : Claude (`analyze_pdf_anthropic`) sinon Gemini (PDF en ligne), sur un PDF réduit aux pages utiles (`pages_en_pdf`, 4 au plus) avec leurs VRAIS numéros. Manuel scanné : signalé, pages consultables par numéro. [core/hub.py] outils `ajouter_appareil` (lien, chemin ou recherche), `interroger_appareils` (question, appareil, pages, decrire_schemas — la description se déclenche seule sur « où se trouve », « voyant », « schéma »…), `gerer_appareils` (lister, retirer) ; `_chemin_manuel_autorise()` : uniquement un .pdf, jamais un fichier de `data/` — le modèle choisit ce paramètre. [tests/banc_essai_retenue.py] rangés ; [frontend/app.js] étiquette Live « tes modes d'emploi ». Éprouvé de bout en bout (modèle et vision simulés, vrai PDF fabriqué). Limite connue : un PDF joint dans le chat n'est pas conservé par `/api/upload` (seul son texte part) — il faut donner un lien ou un chemin. Scénario permanent : `test_modes_emploi_archives_et_interroges`. **113 scénarios.** |
| 18/10/2026 (relevé de décisions vérifié) | **Le relevé de décisions vérifie désormais ses extraits, comme les trois outils du volet institutionnel.** [modules/decisions.py] `relever()` passe les relevés à `marquer_citations()` (modules/citations.py) contre le texte RÉELLEMENT dépouillé, troncature comprise ; `non_verifiees()` les compte. `rendre_markdown()` annonce le contrôle, place une alerte en tête quand un extrait n'est pas retrouvé, et marque l'extrait concerné « non retrouvé, à vérifier » — il n'est pas supprimé, le relevé peut être juste. [core/hub.py] `relever_decisions` le dit dans sa réponse. Éprouvé de bout en bout avec un modèle simulé : l'extrait exact passe, l'extrait reformulé (« Marie rédigera la note avant le 12 » pour « Marie Dupont rédige la note pour le 12 novembre ») est signalé. Le test d'origine `test_releve_decisions_ne_devine_rien` passe inchangé ; contrôle ajouté à `test_volet_institutionnel_cite_et_verifie`. **112 scénarios.** |
| 18/10/2026 (audit, lot 2 — promesses et accessibilité) | **Les défauts relevés le 14/09 et confirmés par l'audit d'octobre, corrigés — dont une promesse que le code démentait.** (1) **Mode fantôme sans exception.** Décision de Fernando : le fantôme l'emporte. `_masque_souvenir_push` écrivait la mémoire propre d'un masque de jeu sur disque DANS les fils fantômes, alors que la case promet « aucun message, aucune mémoire ». Constat en le retirant : cette mémoire n'existait QUE dans les fils fantômes (« exception assumée » du 10/09) — la couper simplement aurait supprimé la fonction. Elle vit désormais dans les fils normaux : `_add_msg` l'appelle après `add_message`, et la question de l'utilisateur passe par `_MASQUE_DERNIERE_QUESTION` (mémoire vive) au lieu du cache fantôme. **À noter pour Laurent : c'est son choix initial qu'on inverse.** (2) **Rappel en retard conservé.** `perimer_rappels_depasses()` ne périme plus qu'un rappel échu DÉJÀ annoncé (`rappels_emis` non vide) : un rappel échu jamais vu reste actif, est signalé « en retard » par la modale ET par le chat (seuil `retard`, libellé « EN RETARD de N jour(s) »), puis se périme une fois annoncé. Fermer la modale par ✕ puis écrire ne le fait plus disparaître. (3) **Focus des fenêtres.** `_openModal()` porte désormais le focus dans le dialogue (sans écraser un appelant qui le place lui-même plus tard), et un piège de focus global fait tourner Tab / Maj+Tab dans la fenêtre ouverte la plus haute (le pavé PIN garde le sien). Éprouvé dans un DOM simulé : boucle, bouton masqué ignoré, focus ramené de l'extérieur. (4) **Pastille Agenda lue** : le nombre passe dans l'`aria-label` du bouton (« Agenda, 2 rappels à voir »), la pastille est `aria-hidden`, et son fond passe à `var(--danger)` (5,4:1 au lieu de 3,95:1). (5) **Focus visible partout** : `:focus-visible` en contour `var(--accent)` (8,7:1 en sombre, 5,7:1 en clair, 19,6:1 en Amstrad, 3 px), insensible au `box-shadow: none !important` du thème CPC. (6) **Police du thème Amstrad** : une police choisie pendant le thème l'emporte à la sortie, et sans police personnalisée VT323 ne reste plus en mémoire (`delete` sur un style ne faisait rien). (7) **Noms accessibles** : sur les 15 champs relevés par l'audit, 5 cases étaient en réalité déjà étiquetées par un `<label>` englobant et 2 sélecteurs de fichier sont masqués — l'audit surévaluait ; les 8 restants et la croix du dictionnaire phonétique ont désormais un nom. (8) **Accents en séquences d'échappement** : 23 séquences `\xc3\xa9…` dans des chaînes RÉELLES — description de l'outil `describe_image` et consigne de vision envoyées au modèle (chaque « é » y arrivait sous forme de deux caractères parasites), message d'erreur audio affiché (même défaut) — converties ; et la ligne de journal du 10/08 en mojibake, réparée (dont quatre « É » dont le second octet avait disparu). Scénario permanent : `test_audit_lot2_promesses_et_accessibilite` (dont la règle de péremption EXÉCUTÉE sur une base en mémoire et la mémoire du masque éprouvée hors fantôme). **112 scénarios.** |
| 18/10/2026 (volet institutionnel complet) | **Les trois morceaux restants du volet « travail institutionnel » arrêté le 07/09 — préparer une réunion, aider à rédiger un avis, suivre un texte réglementaire — et une règle que le relevé de décisions n'avait pas : les extraits sont VÉRIFIÉS.** Choix de Fernando : trame d'avis CNCPH (Saisine, Présentation du texte, Observations générales, Observations article par article, Demandes de modification, Avis), modifiable dans `data/prompts/avis_trame.txt` ; sources = document du fil + autant de documents de la base de connaissances qu'il en nomme. [modules/citations.py] NOUVEAU, socle commun : `rassembler_sources()` (fil + base, budget de 60 000 caractères, tout document introuvable ou tronqué est DIT), `citation_verifiee()` (tolère apostrophes typographiques, guillemets ajoutés et coupures « […] », refuse reformulation, extrait de moins de 12 caractères et morceaux dans le désordre) — demander « mot pour mot » au modèle ne garantit rien, on contrôle donc ; un extrait introuvable n'est pas supprimé mais marqué « non retrouvé, à vérifier ». [modules/reunion.py] `preparer_reunion` : objet, repères (tableau balisé), synthèse, points de vigilance, questions ; une question sur un SILENCE des documents est marquée comme telle au lieu d'être adossée à un extrait inventé. [modules/avis.py] `rediger_avis` mode « structurer » : les positions viennent UNIQUEMENT des notes, ce qui manque reste « [À compléter] », un sens d'avis hors des trois admis est écarté ; **défaut attrapé en testant** : une observation inventée par le modèle n'était signalée qu'en annexe — elle l'est désormais DANS le corps de l'avis, qu'on relit et qu'on signe. Mode « relire » : critique de l'argumentation (sept natures de remarque), pas de l'orthographe ; les articles du texte non commentés sont relevés par le code (décompte exact). [modules/suivi_textes.py] `suivre_texte` : versions conservées par profil (`texte_suivi_version`), comparaison article par article par `difflib` (articles réalignés même réordonnés, « X remplacé par Y » mot à mot), sans modèle ; la « portée probable » est une analyse du modèle, optionnelle et étiquetée. En fil fantôme, rien n'est conservé. [core/hub.py] trois outils déclarés en dicts littéraux (le contrôle du banc ne voit qu'eux), aiguillés vers `_outil_institutionnel()`, documentés dans le prompt ; `_note_carnet_si_permise()` : **plus aucune note de carnet en fil fantôme — y compris pour `relever_decisions`, qui en écrivait une** malgré la promesse de la case. [tests/banc_essai_retenue.py] rangés en `OUTILS_PRODUCTION`. [modules/file_writer.py] **deux défauts du rédacteur Word commun, trouvés en ouvrant les fichiers produits** : (1) le texte était marqué « en-US » par le modèle python-docx (seules les propriétés disaient « fr ») — Word et le lecteur d'écran suivent ce marquage, d'où une lecture par la voix anglaise ; `_poser_langue_docx()` pose `fr-FR` sur les styles par défaut et Normal. (2) Le titre était annoncé deux fois (style Titre puis Titre 1) : le style Titre n'est plus ajouté quand le contenu ouvre déjà sur un `# `. Vaut pour TOUS les documents Word de NIMM. Vérification de bout en bout avec un modèle simulé (base de profil temporaire, document au fil, deux documents en base) : docx produits, vrais niveaux de titres, en-tête de tableau marqué, notes de carnet, version identique non dupliquée. Scénario permanent : `test_volet_institutionnel_cite_et_verifie`. **111 scénarios.** |
| 18/10/2026 (audit de sécurité, lot 1) | **Quatre failles trouvées par l'audit d'octobre (Fernando + Claude), corrigées sans rien changer à l'usage.** (1) **Écoute réseau.** Le correctif de juin (127.0.0.1) n'avait touché que `main.py`, puis le lanceur Linux : `LANCER_NIMM.bat`, `NIMM_DEBUG.bat`, `nimm_launch.vbs` et la relance de fin d'`INSTALLER_NIMM.bat` lançaient encore `--host 0.0.0.0` (le journal le confirmait : « Uvicorn running on http://0.0.0.0:8080 »). Le contrôle d'en-tête Host n'arrête qu'un navigateur : avec `Host: localhost`, un appareil du réseau local lisait les fils et, via `allow_risky` de `/api/coanimm/run_code_stream`, faisait exécuter du code. Les quatre lanceurs passent sur `127.0.0.1` ; aucun usage n'est perdu, puisque l'accès par IP était déjà refusé aux navigateurs et que `tailscale serve` vise localhost. (2) **Affichage progressif filtré.** [frontend/app.js] le rendu final passait par `_safeHTML`, mais pas les paragraphes affichés pendant le flux (`_scrambleReveal` → `innerHTML`) : un `<img onerror>` venu d'une page lue ou de sous-titres s'exécutait avant le filtre. `_safeHTML` reçoit aussi un repli `_safeHTMLRepli` (document inerte `DOMParser`, retrait des balises actives, des `on*`, des liens `javascript:`) : DOMPurify venant d'un CDN, hors connexion la fonction laissait TOUT passer. (3) **Échappements réels.** `escapeAttr` ne faisait rien (`&` → `&`, `"` → `"`) et `escapeHtml` (via `innerHTML`) n'échappait pas les guillemets. Effet visible : le bouton Modifier de la fenêtre Mémoire plantait pour toute valeur contenant une apostrophe (« l'école »), et un guillemet cassait les `aria-label`. Les trois boutons de la mémoire passent par `data-mem-action` + écouteur (valeurs tenues par la fermeture, jamais par du texte HTML) ; `escapeHtml` échappe les cinq caractères ; `rowLabel`, passé à `setAttribute`, n'est plus échappé du tout (sinon « l&#39;école » était lu tel quel). (4) **Secrets illisibles par les scripts.** [modules/coanimm_safety.py] le garde-fou confinait les écritures, pas les lectures : un script généré pouvait lire `data/.nimm_api_keyfile` et `nimm_*.db`, donc déchiffrer toutes les clés d'API. `_nimm_secret()` refuse désormais lecture et écriture des fichiers DIRECTS de `data/` (`.nimm_*`, `users.json`, `nimm_*.db*`) via `open`, `io.open`, `os.open` et `sqlite3.connect` ; l'espace de travail CoaNIMM, sous-dossier de `data/`, n'est pas concerné. Trou trouvé en testant : sous Python 3.10, `pathlib` gardait sa propre référence à `io.open` (`_NormalAccessor`) — `Path.write_text` échappait donc AUSSI au confinement des écritures depuis juin ; refermé. Scénario permanent : `test_audit_securite_20261018` (lanceurs, `marked.parse` toujours filtré, échappements, et exécution RÉELLE du garde-fou contre quatre lectures secrètes et deux usages légitimes) — vérifié qu'il ÉCHOUE sur l'ancien `app.js`, l'ancien garde-fou et un lanceur remis en 0.0.0.0. **110 scénarios.** |
| 29/09/2026 (première pull request reçue — support Linux) | **Le voisin de Laurent, à qui le lien GitHub avait été envoyé, a renvoyé une pull request : NIMM s'installe et se lance aussi sous Linux.** Première PR externe du projet, fusionnée le jour même. PR #2 « Ajout du support Linux aux scripts d'installation et de lancement », auteur `philuser-tech` (branche `support-linux` de son fork), 1 commit, 2 fichiers, 273 insertions / 99 suppressions : `INSTALLER_NIMM.sh` et `LANCER_NIMM.sh` UNIQUEMENT. Aucun fichier Windows (`.bat`), aucun fichier Python, aucune donnée : le NIMM de Laurent sous Windows n'est pas concerné. Contenu : détection du système (macOS / Linux), gestionnaires de paquets Linux pris en charge (apt, dnf, yum, pacman, zypper, via `sudo`), environnement virtuel Python local `.venv`, lanceur `.desktop` (XDG) sous Linux à la place du `.command` réservé au Mac, ouverture du navigateur par `xdg-open` ou `gio`, et attente RÉELLE du démarrage du serveur (30 s, `curl` / `lsof` / `ss`) au lieu de `sleep 4` à l'aveugle. Deux points de conception à connaître : le `--host` passe de `0.0.0.0` à `127.0.0.1` — seul l'accès DIRECT par l'adresse IP de la machine disparaît, et la crainte d'une casse de l'accès Tailscale a été VÉRIFIÉE PUIS ÉCARTÉE le 29/09 : `tailscale serve` frappe `http://localhost:8080` depuis la machine elle-même, donc le relais fonctionne quel que soit le binding, ce que `_sec_host_allowed()` dans main.py confirme (seuls localhost et `*.ts.net` sont acceptés, et `NIMM_ALLOWED_HOSTS` n'est pas défini chez Laurent : toutes les connexions passent donc déjà par l'URL `.ts.net`) — ni Nadia, ni Innès, ni Maïssane, ni Maya ne sont concernées ; et `nimm.log` (déjà dans `.gitignore`) devient le journal du serveur. Réserve pour un futur usage macOS/Linux, à savoir : `LANCER_NIMM.sh` ne reprend PAS la ligne `tailscale serve --bg http://localhost:8080` que `LANCER_NIMM.bat` exécute déjà, il faudrait donc la lancer une fois à la main pour que les autres profils se connectent depuis le tailnet. Fusion faite EN LOCAL en fast-forward (commit `0086a6e`, le commit du voisin, conservé à son nom), puis poussée : GitHub a basculé la PR en « Merged » de lui-même. VÉRIFICATIONS, avant et après : `git merge-tree` sans conflit ; `git log main..origin/pr/2` = exactement 1 commit ; les deux scripts extraits du DÉPÔT contrôlés avec le vrai interpréteur (`bash -n`, code 0 tous les deux, via le bash de Git for Windows) ; fichiers en LF PUR (CR = 0 — un `.sh` en CRLF ne démarrerait pas sous Linux, le piège est écarté) ; `git diff --stat` confirmé à 2 fichiers. Côté Windows, aucun test relancé et rien de cassé : aucun composant de l'application n'a été touché. Constat de passage, avec correction d'une première supposition : la PR #1 (« Turbo whisper », branche `Turbo-Whisper`, ouverte par Laurent) était déjà fusionnée depuis le 19/06/2026 — le dépôt est désormais à 0 pull request en attente. |

| 25/09/2026 (prononciation allemande) | **Maya parle allemand, et NIMM le lisait avec une voix française.** Demande de Laurent : « est-ce que dans les réponses de NIMM, dans le chat, il peut repérer les passages allemands pour qu'il ait la prononciation allemande ? ». La voix d'un fil venait du masque (Claudio : `edge:fr-FR-HenriNeural`) et le texte lui arrivait tel quel : le ü et le ß n'ont pas d'équivalent en français, ça s'entendait. [modules/tts.py] `detecter_allemand()` — FONCTION PURE, testable hors ligne, à règles explicites plutôt qu'à modèle : présence de ä ö ü ß (signal fort), ou 3 mots-outils allemands et la moitié des mots du texte, ou 2 mots-outils dans un texte de 4 mots ou moins. Le seuil est volontairement HAUT, et c'est un choix : un faux positif coûte plus cher (toute une phrase française à l'accent allemand) qu'un court passage laissé en français — limite écrite dans le code, dans le test et dans la section TTS de ce document. DEUX PIÈGES D'HOMOGRAPHE attrapés en écrivant les cas français, tous deux réels : « du » (« du pain ») et « sein » (« cancer du sein ») sont des mots allemands AUSSI français — la phrase française était classée allemande ; retirés de la liste. Les homographes anglais (in, an, so, man, was, will, tag, warm, hand, blind) ont été écartés d'emblée. `_voix_allemande()` ne convertit qu'une voix Edge FRANÇAISE (`fr-…`) et garde le GENRE : `de-DE-KatjaNeural` pour une voix féminine, `de-DE-ConradNeural` pour une masculine — un professeur ne devient pas une voix de femme en lisant l'allemand. Les voix Edge d'une autre langue (choix explicite), Kokoro (aucune voix DE au catalogue), Piper (`piper_voices/` ne contient que du français) et les moteurs multilingues (Gemini, Voxtral, Mistral) ne sont pas touchés : la substitution se fait DANS LE MÊME MOTEUR, sinon assembler l'audio serait impossible. Bascule branchée dans `synthesize()`, le point d'entrée UNIQUE — le chat, l'audio d'export et DAISY en bénéficient. VÉRIFIÉ EN VRAI, pas déduit : les deux identifiants ont été interrogés dans le catalogue Edge (6 voix de-DE existent, dont ces deux) et deux extraits ont été générés — la phrase allemande part bien en `de-DE-ConradNeural`, la française reste sur Henri. **V2 le jour même**, demandée par Laurent (« j'aimerais bien une V2 qui coupe la phrase en morceaux pour changer de voix au milieu ») : `segmenter_par_langue()` découpe une phrase MIXTE, chaque morceau est synthétisé avec SA voix, et `_assembler_segments_edge()` recolle les MP3 — un morceau allemand au milieu d'une phrase française ne traîne plus l'accent français. Règles : un mot non allemand ENCADRÉ par deux mots allemands devient allemand (« du » dans « Kannst du mir helfen ? ») ; les suites sont étendues aux mots INCONNUS qui les touchent (« Hunger » dans « Ich habe Hunger »), jamais à un mot français ; un morceau doit compter 2 mots allemands, sauf un ä ö ü ß qui suffit. DEUX DÉFAUTS ATTRAPÉS PAR LES TESTS, pas par relecture : le point final de « Der Hund ist groß. » faisait un morceau à lui seul (un appel à la voix française pour lire un point) — la ponctuation rejoint son voisin ; et « des » figurait dans les DEUX listes (article français ET génitif allemand) — un verrou exige désormais que les deux listes n'aient AUCUN mot en commun, et qu'un umlaut ne soit jamais neutralisé alors que les accents français le sont. MONTAGE VÉRIFIÉ EN VRAI : sur « En allemand, « Ich habe Hunger » veut dire j'ai faim. », les trois morceaux pèsent 11808 + 11664 + 11664 = 35136 octets et le fichier monté fait EXACTEMENT 35136 ; ffmpeg le décode sans une seule erreur et ffprobe annonce 5,856 s. [tests/test_tts_allemand.py] 7 scénarios hors ligne (aucun réseau, aucune base) : détection, voix, branchement, segmentation, listes disjointes, montage par doublures, et repli — un morceau en échec redonne la synthèse en voix unique, jamais du silence. |

| 25/09/2026 (yt-dlp ne périmera plus en silence) | **yt-dlp est le seul paquet de NIMM qui PÉRIME : une version ancienne ne « bugue » pas, elle CESSE de marcher d'un coup, parce qu'il parle à des sites tiers qui changent leurs défenses.** Demande de Laurent : « est-ce que ça peut s'automatiser ? ». Réponse mesurée, pas réflexe : NIMM avait DÉJÀ les deux briques (l'installation silencieuse des embeddings, avec témoin d'état et garde-fou anti-relance ; et `/api/update`, qui nomme les nouvelles dépendances sans les installer) — mais aucune ne traite « ce paquet a VIEILLI ». Choix retenu par Laurent : **le plus prudent — NIMM détecte et PRÉVIENT, et un bouton installe sur son clic.** Rien ne se modifie dans le dos de son propriétaire. [modules/youtube.py] `version_installee()` lit `importlib.metadata` et non `import yt_dlp` : après une mise à jour, un import rendrait encore l'ancienne version gardée en mémoire par Python ; `version_en_memoire()` sert à le DIRE (« active au prochain démarrage »). `maj_disponible(verifier)` interroge le catalogue PyPI (quelques kilo-octets, cache en mémoire de 6 h, aucun état sur disque) et **n'installe rien** — verrouillé par test (aucun sous-processus dans ce chemin). `mettre_a_jour()` lance `pip install --upgrade yt-dlp` avec `sys.executable -m pip` et NON « pip » : le piège des deux Python est déjà documenté dans `modules/memory.py`, et il s'est manifesté en vrai pendant cette session. Délai de 300 s ; rien n'est cassé si ça échoue, l'ancienne version reste et NIMM continue. [main.py] `GET /api/video/maj` (avec `verifier=1` pour forcer) et `POST /api/video/maj/installer`. [frontend] bloc dédié dans le panneau « Mise à jour », `aria-live`, vérification à l'ouverture des Paramètres, bouton « Mettre à jour yt-dlp », détail technique copiable. **DEUX PIÈGES ATTRAPÉS EN INTERROGEANT LE VRAI CATALOGUE**, tous deux verrouillés par test : (1) yt-dlp s'annonce « 2026.08.19 » quand PyPI publie « 2026.8.19 » — la MÊME version ; une comparaison de CHAÎNES l'aurait déclarée plus ancienne qu'elle-même, pour toujours, faisant du bouton un mensonge permanent ; d'où `_version_nombres()` et une comparaison en nombres. (2) « je n'ai pas pu savoir » (panne réseau) n'est PAS « c'est à jour » : `a_jour` vaut alors None et l'interface annonce un état indéterminé. **Règle de conception gravée, non négociable : on ne surveille QUE yt-dlp, jamais tout `requirements.txt`** — une mise à jour automatique du fichier entier ferait sauter des versions épinglées et retéléchargerait des gigaoctets, pour des paquets dont une version ancienne tourne des années sans souci. Cache-busting : `20260925-maj-ytdlp`. Scénario permanent : `test_maj_ytdlp_prevent_sans_installer`. |
| 25/09/2026 (le texte des vidéos) | **Une vidéo ne se lisait qu'en l'ENVOYANT à Gemini — clé payante, 18 Mo maximum en local, et une description en retour, jamais le texte. NIMM lit désormais ses SOUS-TITRES.** Origine : Laurent avait entendu parler d'« Agent Reach » (dépôt GitHub qui « donne des yeux à un agent »). Vérification faite sur le dépôt et comparaison point par point avec le code : Agent Reach n'est pas une bibliothèque mais un INSTALLATEUR-AIGUILLEUR pour agents de code (Claude Code, Cursor), et NIMM en fait déjà les quatre cinquièmes — lire une page web, la recherche, la veille, GitHub, les documents et l'OCR. La comparaison a désigné le seul manque réel : le TEXTE des vidéos. [requirements.txt] `yt-dlp` (déclaré ; importé PARESSEUSEMENT, donc NIMM démarre et le dit en français même s'il manque). [modules/youtube.py] NOUVEAU module : `lire_sous_titres(url, langues)` rend un dictionnaire, jamais une exception — reconnaissance du lien (youtu.be, m.youtube, youtube.com, youtube-nocookie, et lien collé SANS « https:// », ce qui est le cas courant depuis un mobile), fiche de la vidéo sans rien télécharger (`skip_download`, `noplaylist`), choix de la piste (une piste ÉCRITE À LA MAIN passe devant une piste automatique : ponctuation et noms propres ; puis `fr`, `fr-orig`, variantes régionales, puis `en`) et anti-SSRF via `net_guard`, comme toute sortie réseau de NIMM. Deux analyseurs : `json3` (JSON structuré, préféré) et VTT/SRT, volontairement tolérant (numérotation de réplique, en-têtes WEBVTT/Kind/Language, NOTE de traducteur, balises `<c>`, réplique sur plusieurs lignes, entités HTML décodées) — et c'est le CONTENU qui choisit l'analyseur, pas l'étiquette de format, si bien qu'un format mal annoncé ne perd plus la piste. Le texte est regroupé en blocs horodatés d'environ 30 s (`[12:30] …`) : une réplique par ligne rendrait des milliers de lignes pour une conférence. Défaut trouvé en écrivant le test, et corrigé : le bloc se ferme désormais AVANT d'accueillir la réplique suivante — sinon celle qui déclenche la coupure se retrouvait horodatée dans le bloc précédent. `lire_et_verser()` range en plus les sous-titres dans la base de connaissances (permanent, donc interrogeables comme un document) ; un échec de lecture n'écrit RIEN. [core/hub.py] outil `read_video_transcript` (paramètres `url`, `ranger`) : DÉCLARÉ au modèle et EXÉCUTÉ, via `asyncio.to_thread` (yt-dlp est bloquant). [main.py] route gatée `/api/coanimm/video_transcript` + entrée au catalogue CoaNIMM (`video_transcript`, désactivable). [modules/coanimm.py] helper `nimm_video_transcript` + documentation du prologue (insertion par script temporaire : le fichier contient des séquences d'échappement à l'intérieur de littéraux, et il est en CRLF — un outil qui convertit l'un ou l'autre casserait le module). [coanimm_safety.py] capacité « recherche », car le lien sort vers le réseau. [frontend/app.js] étiquette française `read_video_transcript: 'une vidéo'` dans `LIVE_NOMS_OUTILS` — sans elle, un test existant refuse l'ajout, ce qui a été vérifié avant d'écrire. [tests/banc_essai_retenue.py] rangé en `OUTILS_CONSULTATION` (lecture seule). Cache-busting : `20260925-video-sous-titres`. Scénario permanent : `test_lecture_texte_video` (horodatage aller-retour, json3, VTT avec ses pièges réels, regroupement, choix de piste, refus d'une cible interne, et câblage bout en bout — y compris le fait que `yt_dlp` n'est PAS importé en tête). MESURE RÉELLE, pas une promesse : « But what is a neural network? » (3Blue1Brown, 18 min 40 s) → 288 répliques, 18 639 caractères, piste française écrite à la main, accents vérifiés (238 « é », aucun caractère de remplacement). Copie datée : `modules/coanimm.py.bak_avant_video_20260925`. |
| 24/09/2026 (cache-busting et description d'image) | **Deux défauts signalés la veille, corrigés — plus un test réparé.** (1) **Cache-busting automatique remis en marche.** Depuis que `index.html` porte un `?v=...` FIGÉ (session précédente), la substitution de `main.py` cherchait la chaîne nue `/static/app.js"` : elle ne trouvait plus rien, donc l'automatique était mort et seul le numéro écrit à la main décidait — sans qu'aucun test ne puisse voir un oubli, car le test de forme regarde la forme, pas la date réelle. Correctif : [main.py] fonction `_injecter_version_static(html, version='')` — le numéro du démarrage remplace le `?v=` **quel qu'il soit** (expression régulière), avec repli sur la chaîne nue si la page n'en porte aucun ; la route `/` l'appelle. (2) **La description d'image survit au rechargement du fil.** Le message rangé en base ne portait que `Prompt : ...` : au rechargement, l'alt relu était la CONSIGNE — le mensonge corrigé la veille revenait par cette porte. Correctif : [frontend/app.js] `_publierImageDansLeFil` écrit une ligne `Description : <alt>` (ramenée sur une ligne, placée **avant** `Fichier :`, car la reconnaissance du fil exige que cette dernière soit la dernière ligne), `_extractGeneratedImage` lit la description **à part** de la consigne, et `_renderBubble` la préfère ; sans description enregistrée, il le DIT au lieu de se rabattre sur la consigne. (3) **Test des embeddings réparé** (défaut trouvé la veille, dit franchement) : il mesurait l'état de la machine — le paquet `sentence-transformers` étant désormais installé, il rendait `ready` et croyait à un bug — au lieu du garde-fou anti-relance ; le sous-processus force maintenant `paquet_embeddings_present = False`. Deux scénarios permanents ajoutés : `test_cache_busting_automatique_malgre_le_numero_fige` (il **exécute la vraie fonction d'injection**, extraite du source par AST, et éprouve aussi le repli sans `?v=`) et `test_description_image_survit_au_rechargement`. Cache-busting : `20260924-description-image`. **107 scénarios.** |
| 24/09/2026 (image dans le fil) | **Une image créée depuis le menu « + » restait enfermée dans le panneau Images — elle apparaît maintenant dans la conversation en cours, même si aucun message n'a encore été envoyé.** Constat de Laurent : « comme tout passe par le menu, je n'ai plus d'image qui s'affiche dans le chat ; toutes les images sont coincées dans ce menu ». Diagnostic : depuis la fusion du studio dans le panneau Images (28/08), l'entrée `plus-imagegen` du « + » ne fait plus qu'ouvrir ce panneau (`_ouvrirStudio`), et le studio rangeait son résultat dans le panneau et la galerie SANS jamais l'écrire dans le fil — alors que la route `/api/imagerie/generer` acceptait déjà un `thread_id`, que le studio n'envoyait même pas. Correctif : [frontend/app.js] nouvelle fonction `_publierImageDansLeFil(fiche)` — le fil est créé au besoin (`createThread`, exactement le cas « aucun message envoyé »), la bulle utilisateur `🖼️ <consigne>` et la bulle assistant (image, alt, boutons Télécharger / Modifier) sont affichées tout de suite, et les deux messages sont écrits en base au format `🎨 Image générée.` + ligne `Fichier : <nom>` que le fil sait relire (`_extractGeneratedImage`) : l'image revient donc au chargement du fil. L'alt affiché est la **description réellement produite** par la génération, jamais la consigne ; en **fil fantôme**, rien n'est écrit (la promesse « aucune trace » passe avant l'affichage) ; le bouton Modifier ne lit les octets qu'au clic (pas de base64 promené dans la page). Le studio envoie désormais `thread_id` et annonce « affichée dans la conversation en cours (ferme cette fenêtre pour la voir) ». Cache-busting : `20260924-images-dans-le-fil` (app.js et styles.css). Un scénario permanent ancre la chaîne : `test_image_produite_entre_dans_le_fil` (le format persisté est confronté à la reconnaissance **réelle** du code, pas à une copie du test). |
| 17/09/2026 (VSBot — cahier des charges) | **Cadrage du futur module VSBot, agent de lecture et d'écriture de fichiers de code, à côté de CoaNIMM — un ajout, pas un remplacement : CoaNIMM reste tel quel.** Le document `docs/CAHIER_DES_CHARGES_VSBOT.md` consigne d'abord le besoin réel (lire un `.py` depuis le mobile, dans un fil, pour le montrer à un autre profil) puis le diagnostic vérifié dans le code : le chat n'a AUCUN outil de lecture de fichier local (27 outils dans `NIMM_TOOLS`, tous inventoriés) ; `extract_document_text` refuse les fichiers de code (`_EXT_TEXTE` ne contient que `txt`, `md`, `csv` — un `.py` reçoit « Format non pris en charge ») ; et les « Dossiers autorisés » ne concernent que l'ÉCRITURE (le panneau le dit, et `coanimm_safety.py` ne confinait que écritures, suppressions et déplacements — les lectures ne sont pas confinées). Conclusion : la lecture de code n'est possible aujourd'hui que par la porte de service (script Python généré par CoaNIMM, opaque, lent et tronqué) — ce n'est pas un réglage manquant, c'est une fonction absente. Cinq briques décrites avec ce qui existe déjà et ce qui manque : sélecteur Plan/Act (`generate_plan` et `run_generated` existent) ; arborescence cliquable (`op_list_files` réutilisable, mais `explore_directory` n'est pas un listing) ; écriture outillée avec diff avant écriture (aucune brique d'écriture de contenu n'existe, `file_writer.py` n'écrivant que des documents, et aucune coloration syntaxique n'est présente dans l'interface — `difflib` est en revanche inclus dans Python) ; annulation par étape (patron `DELETE /api/chat/{thread_id}/last_assistant`) ; timeline d'exécution (le journal `coanimm_history` ne conserve ni la sortie, ni les fichiers lus, ni la liste des fichiers produits). Socle proposé : des outils NOMMÉS (read_file, list_tree, write_file, replace_in_file) appelés par le modèle plutôt que du code généré, ce qui rend le diff, l'annulation et le confinement directs. Garde-fous (confinement, protection du dossier de l'application, copie de retour arrière, refus des fichiers de clés), accessibilité (structure réelle, diff jamais signalé par la couleur seule) et ordre de mise en œuvre en cinq sessions documentés dans le fichier. Aucun code écrit : `coanimm.py`, `coanimm_ops.py` et `coanimm_safety.py` ne sont pas modifiés. |
| 17/09/2026 (règles de collaboration) | **`.clinerules` restructuré sur le modèle des ateliers NIMM ePub et NIMM Voix : une PARTIE A « Collaboration » (commune aux trois ateliers) et une PARTIE B « Technique de ce projet ».** La Partie A apporte ce qui manquait ici : l'esprit du projet et les deux maximes de Laurent, la gouvernance à 3 niveaux (lire / petite modification sûre / demander avant d'agir, avec « en cas de doute → demander »), le profil de communication (tutoiement, émojis dans les récaps et les titres de sections, jamais dans le code ni dans le corps de la documentation), les règles de livraison (tout ce qui est destiné à Laurent existe en lanceur double-clic), l'état des lieux en début de session et le récap en trois points en fin de session, et l'honnêteté technique (un test qui dément une hypothèse se dit franchement et s'écrit). La Partie B reprend les règles techniques NIMM déjà en place (environnement, encodage, scripts Python, bases par profil, Hub-and-Spoke, ARCHITECTURE.md) et ajoute la section « Niveau 3 dans cet atelier » (opérations sur les bases SQLite, suppressions, push, secrets et clés d'API, installation lourde, modification de `core/hub.py`), la sauvegarde datée avant toute opération sensible, les traitements longs lancés en tâche de fond, et les pièges de commandes constatés dans les ateliers voisins. **Workflow : passage acté au langage naturel** — Laurent décrit son idée en français, Cline lit le code, propose, applique, vérifie et récapitule ; les blocs FIND/REPLACE ne sont plus le mode de travail (ils restent une consigne interne d'édition). Python aligné sur `python` (au lieu de `py`), comme NIMM ePub et NIMM Voix. Copie datée du fichier précédent : `.clinerules.bak_avant_partieA_20260917`. `.clinerules` étant gitignoré chez NIMM, le fichier de règles n'est pas versionné. |
| 13/09/2026 (Hamburger invisible sur iPhone) | **Le bouton des fils (hamburger, en haut à gauche) était invisible dans l'appli iPhone — cliquable, mais pas visible — alors qu'il s'affichait normalement sur Android.** Deux causes réunies, trouvées en comparant les deux plateformes plutôt qu'en regardant le bouton. (1) `apple-mobile-web-app-status-bar-style` valait `black-translucent` : sur iPhone, en appli installée depuis l'écran d'accueil, le contenu est posé SOUS la barre d'état — la barre du haut (≈ 36 px : sa hauteur vient du contenu, `--topbar-h` n'étant défini nulle part) passait donc derrière l'heure et la batterie, le hamburger se trouvant tout à gauche, sous l'horloge. Android dessine sa barre d'état AU-DESSUS de la vue web : aucun recouvrement, d'où un défaut visible sur un seul des deux systèmes. Corrigé en passant à `black` : iOS réserve la place, comme Android. Aucune zone sûre n'est gérée dans le CSS (aucun `env(safe-area-inset-*)`, pas de `viewport-fit=cover`) — correction d'UNE ligne préférée au chantier des safe areas, qui aurait aussi touché le bas de page et les modales. (2) Le SVG du hamburger était le seul bouton de la barre sans dimensions déclarées (le bouton Agenda, lui, déclare `width="1em" height="1em"`) : dans un conteneur flex, un SVG sans taille peut se réduire à zéro sur Safari. Dimensions explicites + `flex: none`. **Troisième défaut trouvé en chemin** : la mise en valeur du hamburger sur mobile (fond, bordure, 36 px — écrite dans l'intention « rendre le hamburger visible et cliquable ») ne s'appliquait JAMAIS : même spécificité, mais la règle générale située plus bas dans le fichier (`background: none; border: none`) l'emportait — et sur mobile il n'y a pas de survol pour révéler le bouton. Sélecteur rendu plus spécifique (`#top-bar #toggle-history`). 6 tests statiques verts. |
| 13/09/2026 (Thème Amstrad CPC) | **Un troisième thème d'interface après le sombre et le clair : « Amstrad CPC 6128 » — noir pur, jaune, blanc, police pixel VT323.** Demande de Laurent (« une interface un peu différente… l'esthétique des vieux Amstrad… ça ne risque pas de tout casser ? »). Réponse mesurée avant d'écrire : le socle visuel tient à des variables CSS (402 usages de `var(--…)`), donc un thème se réduit à un bloc de variables et ne touche AUCUNE logique — conversation, mémoire et rappels sont inchangés, et le retour en arrière est un clic. *[frontend/styles.css]* `[data-theme="cpc"]` déclare le même socle que les deux autres thèmes (plus `--accent-dark`, volontairement absent de `:root`) ; habillage « machine » scopé au thème : coins carrés, aucune ombre ni flou, police du titre ramenée à `--font-ui`, bulle utilisateur et barres de défilement repensées, taille de base à 110 % (VT323 est étroite). **Deux pannes évitées en MESURANT plutôt qu'en regardant** : (1) seize endroits écrivaient `color:#fff` sur un fond `var(--accent)` — invisible sur un accent jaune (contraste 1:1) → nouveau rôle `--on-accent`, blanc dans les thèmes existants (donc apparence inchangée au pixel près) et noir dans le thème Amstrad ; les variables `--danger` et `--on-accent` sont désormais déclarées dans le thème clair aussi, pour qu'aucun thème n'hérite en silence ; (2) le fond de la bulle utilisateur et les onglets de fil sont écrits en dur dans le style de base → repris par des règles scopées au thème. *[frontend/index.html]* la case « Mode clair » devient un sélecteur à trois thèmes (`#theme-select`) ; cache-busting passé à `20260913-amstrad` (le serveur le réécrit de toute façon avec son horodatage de démarrage, donc la vraie invalidation du cache vient du redémarrage). *[frontend/app.js]* `_appliquerTheme()` : étiquette sur `<html>`, `theme-color` de la barre d'état du téléphone, et police rétro posée par le MÊME mécanisme que le sélecteur de police (le choix de l'utilisateur est mis de côté puis restitué en sortant du thème — rien n'est perdu). *[tests/test_coanimm_agentique.py]* nouveau vérificateur permanent `test_themes_complets` : les trois thèmes doivent déclarer les mêmes variables — un thème incomplet n'échoue pas, il HÉRITE en silence la couleur d'un autre thème —, plus texte sur accent protégé et trois thèmes réellement proposés dans le sélecteur. 8 tests statiques verts. |
| 13/09/2026 (Modèles DeepSeek renommés) | **Le nom de modèle DeepSeek utilisé par NIMM n'existait plus au catalogue — vérifié contre la source officielle.** Demande de Laurent : « est-ce qu'on est sur le bon modèle ? ». Le catalogue interrogé en direct (déjà en place : `GET /api/models/deepseek`, `core/engine.py::list_models`) ne liste plus que `deepseek-flash` (= DeepSeek-V4.1-Flash, la doc précise « the corresponding models have been retired » pour l'ancien nom) et `deepseek-v4-pro`. Or NIMM portait `deepseek-v4-flash` **à quatre endroits de production** : `FOURNISSEURS_OPENAI_COMPAT`, `_PROVIDER_DEFAULT_MODEL`, le repli de `call_llm`, et le modèle par défaut d'un profil neuf (`core/database.py::create_user`) — plus une liste conseillée qui proposait encore `deepseek-reasoner`, absent du catalogue. Rien n'était cassé : vérifié en direct, l'API accepte toujours les anciens noms par tolérance (`deepseek-v4-flash` et `deepseek-reasoner` répondent) — mais ils ne désignent plus la version attendue. Corrigé partout, y compris les scripts de test et de diagnostic qui appelaient les modèles en dur ; la liste conseillée propose désormais `deepseek-flash` et `deepseek-v4-pro` (1 M de contexte, sans vision). **Validé par appels réels chez DeepSeek** : les deux modèles répondent et `deepseek-flash` émet bien un `tool_calls` avec les outils de NIMM, mode réflexion coupé (`thinking: disabled`) comme NIMM le fait par défaut. Garde-fou ajouté au test permanent `test_modeles_conseilles` : les deux anciens noms sont interdits dans la liste conseillée — le commentaire qui les citait a dû être déplacé HORS du bloc surveillé, le test lisant aussi les commentaires (défaut trouvé par le test lui-même). 4 tests statiques verts : modèles conseillés, fournisseurs câblés, réflexion DeepSeek, encodage UTF-8. |
| 13/09/2026 (Rappels hors chat) | **Un rappel d'agenda arrive désormais même si l'utilisateur ouvre NIMM sans parler.** *[core/hub.py]* la règle des seuils sort du prompt pour devenir une source unique : `_seuil_rappel(delta, type, emis)` (critique à j-7 / j-2 / j-1, important et normal à j-1) — `build_system_prompt` l'appelle au lieu de porter sa propre copie — plus une nouvelle fonction `get_rappels_a_signaler()` qui liste les rappels à annoncer maintenant, **y compris les retards jamais annoncés** (`retard = True`) : jusqu'ici un rendez-vous manqué passait « périmé » en silence dès le message suivant (`perimer_rappels_depasses` le classe 'perime' sans que l'utilisateur ait rien vu) ; un rappel passé mais déjà annoncé n'est pas relancé, et les « flexible » sans date restent muets. *[main.py]* `GET /api/rappels/a-signaler` (mêmes règles que le chat) et `POST /api/rappels/{id}/vu` (marque le seuil annoncé via `marquer_rappel_emis`). *[frontend]* modale `#rappels-alerte-modal` ouverte automatiquement à l'entrée du profil — `verifierRappelsOuverture()` appelée dans `init()`, après un éventuel déverrouillage PIN : « ✓ C'est noté » marque le seuil annoncé (le chat ne répète plus le rappel), « 📅 Ouvrir l'agenda » ouvre l'agenda sans rien marquer (la modale reviendra), et fermer par ✕ ne marque rien non plus — la relance est volontaire. Pastille chiffrée rouge sur le bouton Agenda de la barre du haut, visible même modale fermée. Validation : matrice des seuils, aller-retour création → signal → « vu » → disparition, cas « retard » et cas « sans date », testés sur une **copie** de `data/nimm_laurent.db` (aucune donnée réelle touchée) ; contrôles G6 ajoutés à `tests/audit_routes.py`. |
| 10/09/2026 (Mémoire privée d'un masque) | **Un masque de jeu peut garder « ses » souvenirs, isolés de la mémoire NIMM.** *[core/database.py]* store fichier `data/souvenirs_masques/<masque>.json` — un fichier par masque, HORS base et hors table `memory` : `get_souvenirs_masque()` / `add_souvenir_masque()`, fragments (message de l'utilisateur + réponse du masque) tronqués à 90 et 110 caractères, 12 conservés, écriture atomique (`.tmp` + `os.replace`). *[core/hub.py]* champ de masque `memoire_du_masque` (`true` = 5 fragments, ou un entier) : `_bloc_souvenirs_masque()` les injecte dans le prompt du masque, AVANT le personnage ; `_masque_souvenir_push()` les enregistre depuis `_add_msg()` — **exception assumée au mode fantôme** (un fil fantôme n'écrit rien sur disque, sauf ce fragment, et seulement si le masque le déclare), balises `%%…%%` retirées avant stockage. *[.gitignore]* `data/souvenirs_masques/` : le dossier entier est ignoré, jamais publié. Circuit validé sur un fil fantôme temporaire (écriture, injection, accroche), puis nettoyé. |
| 10/09/2026 (Venice — outils et étages de modèles) | **Venice devient un fournisseur ordinaire : les outils NIMM passent, mais pas pour tous ses modèles.** *[core/engine.py]* `FOURNISSEURS_OPENAI_COMPAT["venice"]["outils"]` passe à `True` ; nouveau `MODELES_SANS_APPEL_OUTILS` (`venice-uncensored-1-2`, `venice-uncensored-role-play`, `hermes-3-llama-3.1-405b`) et `_modele_sans_appel_outils()` : un modèle qui refuse les appels d'outils repasse par le flux simple `call_llm_stream` — volontairement DISTINCT de `_MODELES_SANS_OUTILS`, qui gouverne AUSSI la température. Sans ce garde, le petit modèle du masque de jeu partait en HTTP 400 « tool_choice is not supported ». **Catalogue Venice sondé en direct** (18 modèles, 3 sondes chacun : contenu cru, humour noir, appel d'outil) et prix réels relevés. Répondent sans bridage ET appellent les outils : `openai-gpt-oss-120b` (0,07 / 0,30 $ par million), `qwen3-235b-a22b-instruct-2507` (0,15 / 0,75), `deepseek-v4-pro` (1,65 / 3,30, contexte 1 M), `deepseek-v4-flash`, `gemma-4-uncensored`, `nvidia-nemotron-3-ultra-550b`. À écarter : `qwen-3-8-27b` et `mistral-small-2603` (se brident, réponse vide), `llama-3.3-70b` (réfléchit tout haut), `hermes-3-llama-3.1-405b` (refuse les outils). *[frontend/app.js]* liste Venice réorganisée en **trois étages** (GPT-OSS 120B, Qwen3 235B, DeepSeek V4 Pro — tous outillés), puis les modèles « jeu » sans outils fiables (uncensored-1-2, role-play, gemma, aion) ; cache-busting `20260910-venice2`. **Validation de bout en bout hors interface** : appel → `search_memory` exécuté pour de vrai → réponse finale correcte (« chauffeur poids lourd »). Le masque de jeu vérifié intact (aucun outil, flux simple). |
| 10/09/2026 (Venice — prompt système masqué) | **Un masque de jeu ne s'incarnait plus sur Venice : Venice ajoutait SON prompt système générique devant celui de NIMM** (doc Venice : « your system prompts are appended to Venice's defaults »). Sur un petit modèle (`venice-uncensored-1-2`), ce préambule neutre prend le dessus et le masque est ignoré — répliques d'assistant serviable, alors que le fil est correctement configuré (`mask_id` et `personality_mode` corrects en base, masque bien servi pour le profil propriétaire). *[core/engine.py]* nouveau `_params_venice(provider)` → `venice_parameters: {include_venice_system_prompt: false}`, posé sur les **trois** charges utiles OpenAI-compatibles (appel direct, flux simple, flux avec outils) ; le 4ᵉ chemin (reprise de réponse) est réservé à DeepSeek/Mistral, donc hors sujet. Non-régression vérifiée : DeepSeek/OpenAI reçoivent un dictionnaire vide. Test A/B direct sur l'API Venice : sans le paramètre → réplique générique, avec → réplique incarnée. **Le paramètre était nécessaire mais pas suffisant** : test comparatif sur le fil réel (prompt NIMM complet ≈ 18 k caractères contre 1,7 k pour le masque) — `venice-uncensored-1-2` **suit les consignes impératives et ignore les descriptions nominales** ; sans consigne explicite il redevient poli, alors qu'un prompt impératif franchement suggestif incarne le personnage. `venice-uncensored-role-play` incarne plus fort mais délire (didascalies, mélange de langues, faits inventés). Déplacer la forme nominale en fin de prompt : aucun effet. *[core/hub.py]* deux champs de masque **opt-in** : `persona_final` (le personnage est répété en toute fin de prompt — « rappel final, prime sur tout ce qui précède ») et `prompt_minimal` (le masque ne reçoit QUE son personnage : ni lexique contractuel, ni agenda et rappels, ni mémoire, ni identité, ni index, ni outils, ni quiz — conséquence assumée : plus de tags %%RAPPEL%% / %%IMAGE%% / %%DOMINANT%% / %%SITUATION%%, donc aucun rappel, aucune image, aucune humeur). Sans ces champs, aucun masque existant n'est affecté. Mesures : le même personnage en tête du prompt est ignoré, répété en fin il incarne le rôle ; et réduit au personnage seul, l'incarnation est MEILLEURE qu'avec l'échafaudage complet (prompt de 19 182 caractères contre 1 189). Troisième champ `memoire_minimale` (avec `prompt_minimal`) : digest mémoire compact placé AVANT le personnage — profil certain et proches, ≈ 300 caractères ; l'index thématique (519 car., qui renvoie à un outil absent) et le dump des tripletets (5 844 car.) sont écartés, mesurés en réel. Masque restructuré en impératif chaud, basculé sur `prompt_minimal` + `memoire_minimale` (masque confidentiel, non versionné). |
| 09/09/2026 (Ariston + Venice) | **Ariston : masque perso à tirage verrouillé par fil** (rattrapage d'une session précédente restée non commitée). Colonne `threads.ariston_config` + `get/set_ariston_config` ; verrous de masque dans `load_settings` (provider_lock / temperature / frequency_penalty) ; routes `/api/masks/ariston/options` et `/api/threads/{id}/ariston/tirage` ; modal de tirage ouverte à la création du fil, badge de relecture, styles `.ariston-select`. **Venice AI branché** — modèles hébergés SANS filtre côté serveur pour les masques de jeu de rôle et d'humour noir. `FOURNISSEURS_OPENAI_COMPAT` (`https://api.venice.ai/api/v1`, défaut `venice-uncensored-1-2`, `outils: False`), catalogue `/models` en direct (117 modèles), dispatch `call_llm`, env `VENICE_API_KEY`, service au catalogue (champ de clé), wallet tirelire, option « 🕶️ Venice — sans filtre » + modèles conseillés (uncensored-1-2, role-play, gemma-4-uncensored, aion-3-0), six listes front complétées, README. Clé posée sur le profil laurent (chiffrée Fernet), compte crédité, validé en réel (catalogue, appel direct et flux du chat). GLM Heretic écarté des conseillés (raisonneur muet). |
| 09/09/2026 (géolocalisation mobile) | **Géolocalisation mobile réparée — la conversion GPS → ville passe par le serveur**. Nominatim n'autorisait plus les appels directs depuis le navigateur (en-tête CORS retiré) : `_getLocation()` échouait en silence et NIMM ne recevait aucune position. Nouvelle route `GET /api/geoloc/reverse` (main.py, reverse geocoding Nominatim avec User-Agent `NIMM/1.0`, cache 120 s) ; `frontend/app.js` appelle cette route au lieu de Nominatim direct ; cache-busting `20260909-geoloc` (le téléphone gardait l'ancien app.js en cache, d'où un premier test encore négatif après redémarrage). Suivi des tests en conditions réelles : BACKLOG \[EN COURS\]. |


| 07/09/2026 (relevé de décisions) | **NIMM dépouille un compte rendu — et la vraie difficulté n'était pas l'extraction**. Premier morceau du volet « travail institutionnel ». [modules/decisions.py] `relever()`, `parser_releve()`, `rendre_markdown()`, `rendre_note_carnet()` ; outil `relever_decisions(titre, texte)` dans `NIMM_TOOLS`. Entrée : le document attaché au fil (pris automatiquement, le modèle n'a pas à recopier un compte rendu entier dans un paramètre) ou un texte fourni. Sortie : un docx à vrais titres via `file_writer` **et** une note dans le carnet du fil. **LE RISQUE, ET LES TROIS GARDE-FOUS** — relever des décisions, c'est interpréter ; sur des notes prises à la volée, c'est reconstituer. Une décision attribuée au mauvais responsable est pire que pas de décision : elle sera relayée et personne n'ira vérifier. (a) Rien n'est deviné — un responsable absent reste « non précisé », et la consigne anticipe explicitement le cas où la déduction paraît légitime (« même si le contexte te semble évident »), parce qu'une interdiction abstraite est exactement ce qu'un modèle contourne de bonne foi. (b) Chaque relevé porte la **citation** du passage dont il vient, copiée mot pour mot : le document est vérifiable sans rouvrir la source. (c) Décisions, actions et informations sont distinguées — un compte rendu mélange les trois. Plus : la troncature au-delà de 30 000 caractères est **annoncée**, un relevé incomplet qu'on croit complet étant le pire des deux mondes ; et `parser_releve` absorbe ce qu'un modèle rend vraiment (JSON encadré de bavardage et de balises) sans jamais lever — un relevé raté ne doit pas casser la conversation. **PRÉSENTATION — et une correction de Fernando le jour même :** j'avais d'abord écarté le tableau en invoquant la lecture en braille. **C'était faux, et il l'a corrigé** : un tableau correctement balisé (`th`, `scope`, ligne d'en-tête marquée) se navigue très bien, et c'est la bonne structure pour des données qui ONT des colonnes. Ce qui se lit mal, c'est un tableau SANS balises — une grille muette. Le document porte donc un **tableau récapitulatif** (Intitulé, Nature, Responsable, Échéance) suivi des **extraits justificatifs** en liste, ces derniers n'ayant pas leur place dans une cellule. **Il a fallu ajouter le support des tableaux à `file_writer`** : ni le HTML ni le DOCX ne les produisaient. HTML : `<thead>`, `<th scope="col">`, `<th scope="row">` sur la colonne identifiante. DOCX : `add_table` + marquage `w:tblHeader` de la ligne d'en-tête — sans lui, Word n'annonce pas les intitulés de colonne et ne répète pas l'en-tête d'une page à l'autre. Ce support bénéficie à tout le projet, `write_file` et les exports compris. Le test permanent vérifie désormais **le balisage**, et non l'absence de tableau. **AU PASSAGE, deux garde-fous ont fait leur travail :** le contrôle du banc a refusé le nouvel outil tant qu'il n'était rangé dans aucun camp, et son relevé d'outils, qui se fiait au NOM des variables, était aveugle au premier outil déclaré à part — rendu générique (tout dict littéral ayant la forme d'un outil compte). 1 test permanent ajouté — 103 scénarios. |
| 07/09/2026 (clôture d'un chantier) | **Troisième tentative sur Mistral, troisième échec — et cette fois on arrête**. Puisque `demander_precision` n'était qu'un MOYEN d'obtenir une question lisible, essai de viser le but : une consigne de repli décrivant la forme attendue quand la question part en prose (trois lignes, options numérotées, pas de gras ni de puces ni de préambule — en citant les préambules réellement produits par Mistral). Formulée en rattrapage et non en permission (« cette consigne ne t'autorise PAS à choisir la prose »). **Mesuré : DeepSeek 9/10 → 7/10 sur l'appel d'outil** — décrire comment bien poser la question en texte lui offre une porte de sortie — et **rien de mesurable chez Mistral** : le gras markdown, seul indicateur comparable d'un jour sur l'autre, reste à 3 réponses sur 10. Un coût mesuré, aucun gain démontré : **annulé le jour même**, `core/hub.py` revenu au caractère près. **CE QUI EST GARDÉ** : le banc rend désormais un TROISIÈME verdict, la **lisibilité** de la question posée en prose — longueur sous 400 caractères, pas de gras (« **Cible** » se lit « étoile étoile Cible étoile étoile »), pas de puces ni de titres ; les options numérotées ne sont PAS exigées, « Quel fichier ? » étant lisible sans elles. Éprouvé sur les réponses réelles de Mistral et sur la forme visée, il les sépare. Il donne le régime actuel — **Mistral : 6 questions lisibles sur 10** — qui devient la référence de toute tentative future. **LEÇON, après trois campagnes :** deux fois sur trois, ajouter une consigne a dégradé le fournisseur qui marchait bien sans rien apporter à l'autre. Une consigne n'est pas neutre : elle concurrence les précédentes. Le prompt a atteint sa limite ici. Deux tests permanents verrouillent le non-retour des deux idées annulées, chiffres à l'appui. 102 scénarios. |
| 06/09/2026 (mesure, et une intuition démentie) | **Le banc a tranché deux fois, dont une contre moi**. Campagne du 05/09 : le correctif de formulation (interdiction explicite de poser la question en prose, avec sa raison) fait passer **DeepSeek de 3/10 à 9/10** sur la forme — et laisse **Mistral à 0/10**, dix fois sur dix en paragraphe. Hypothèse pour la seconde tentative : ce n'est pas la formulation qui manque mais la PLACE, le lexique contractuel en tête du prompt étant ce que les modèles suivent le mieux. Entrée `RETENUE` ajoutée au lexique, dans le ton du contrat. **Résultat : l'inverse de l'attendu.** DeepSeek tombe de 9/10 à 5/10, Mistral passe de 0 à 1 (du bruit), et Mistral perd même un point de comportement. La cause se lisait dans les écarts — « a cherché (`list_files`) », « a cherché (`search_carnet`) » : le lexique remontait **deux** consignes, et la seconde (« ne demande pas ce que tu peux vérifier toi-même ») a pris le dessus sur la première. **Annulé le jour même**, `core/hub.py` revenu au caractère près à l'état committé, et un test permanent verrouille désormais le NON-retour de cette duplication, avec les chiffres dans son commentaire. **Deux leçons :** répéter une consigne à deux endroits ne la renforce pas, ça met ses clauses en concurrence ; et une intuition de prompt sans mesure ne vaut rien — celle-ci semblait excellente. État final acté : comportement 10/10 chez les deux (le défaut d'origine de la note de Laurent a disparu), forme 9/10 chez DeepSeek et 0/10 chez Mistral, qui n'appellera pas l'outil. Reste une décision : intercepter la demande en prose côté serveur, ou vivre avec. 102 scénarios. |
| 06/09/2026 (chantier F) | **Le moteur de recherche par sens s'installe tout seul — dernier chantier de l'audit mémoire du 09/06**. Jusqu'ici, si `sentence-transformers` n'était pas installé, la recherche par sens ne fonctionnait pas : le chargement échouait, le repli par mots-clés prenait le relais **sans rien dire**, et personne n'apprenait qu'il manquait un paquet. Sur une machine neuve — celle d'Éric, celle de Nando — le défaut était invisible : NIMM répondait, un peu moins bien, voilà tout. [memory.py] `paquet_embeddings_present()` (via `find_spec`, qui regarde sans importer), `installer_embeddings_en_fond()` et `etat_installation_embeddings()` ; l'installation part dans un thread daemon et `_get_model()` rend `None` immédiatement quand le paquet manque — NIMM reste utilisable, en mode mots-clés. **TROIS PIÈGES ÉVITÉS, chacun capable de rendre le correctif pire que le mal.** (a) `sys.executable -m pip` et NON `pip` : cette machine a **deux versions de Python** installées et le pip du PATH n'est pas forcément celui qui fait tourner NIMM — installer dans le mauvais interpréteur donnerait un paquet bien présent, et que NIMM ne verrait jamais. (b) **Pas de pip en boucle** : un témoin `data/embeddings_install.json` horodaté met les essais en pause 24 h après un échec ; sans lui, une machine sans réseau relancerait l'installation à chaque démarrage, plusieurs minutes perdues à chaque fois pour le même résultat. (c) **Le témoin n'est PAS en base** : `get_setting`/`set_setting` sont propres à chaque profil alors qu'un paquet Python s'installe une fois pour la machine entière — et ce fil ne porte aucun contexte utilisateur, ce qui est exactement ce qui avait cassé le préchauffage le 06/08. [main.py] le préchauffage lance l'installation et rend la main sans attendre ; `/api/embeddings/status` distingue désormais `installing`, `install_failed` et `absent` — dire « erreur » à quelqu'un dont le paquet s'installe tout seul, c'est l'envoyer chercher une panne qui n'existe pas. [app.js] le frontend connaissait `ready`, `error`, `disabled` et rien d'autre : il serait resté sur « Téléchargement en cours… » en sondant **toutes les 2 s pendant dix minutes**. Sondage converti en `setTimeout` relancé, qui **ralentit à 10 s** pendant une installation, messages passés en `textContent` (plus propre à la synthèse vocale, et pas d'injection d'un texte de pip dans la page). [index.html] la zone d'état reçoit `role="status" aria-live="polite"` : sans elle, le message n'était lu qu'à la prise de focus sur la case à cocher. 1 test permanent ajouté — 102 scénarios. |
| 06/09/2026 (historique réécrit) | **L'historique du dépôt public a été réécrit — et le contrôle d'empreinte a rattrapé une erreur qui aurait tout abîmé**. Accord de Laurent. `git filter-repo --replace-text` sur un clone neuf, six règles, `push --force` : le dépôt passe de `d9d9d74` à `9f89661`, les quatre chaînes visées disparaissent de tout l'historique, 339 commits conservés, **empreinte du contenu actuel identique à l'octet près**. **LE PIÈGE** : le premier fichier de règles portait des commentaires. `--replace-text` ne les reconnaît pas — chaque ligne non vide est une règle, et une ligne sans `==>` remplace par `***REMOVED***`. Les lignes réduites à un `#` ont donc remplacé **tous les `#` du dépôt** : 138 fichiers touchés (commentaires Python, titres Markdown, scripts shell ; seuls les `.bat` intacts, leurs commentaires n'utilisant pas ce caractère). Détecté AVANT publication par la comparaison `git rev-parse HEAD:` avant/après — le contenu actuel ne contenant aucune chaîne visée, son empreinte devait être strictement identique ; elle ne l'était pas. **Un fichier de règles ne contient que des règles.** Opération menée depuis la machine (le montage d'assistance refuse `rm`, ce dont filter-repo a besoin) via trois scripts jetables : préparation+vérifications, publication sous confirmation explicite, finalisation. Une leçon de forme au passage : rediriger la sortie d'un `git push` vers un fichier **cache les invites d'authentification** — le gestionnaire d'identifiants ouvre le navigateur sans contexte et son serveur local expire. Reste à faire : fermer la pull request (ses refs gardent les anciens commits), demander au support GitHub le ramassage des objets déréférencés, et Laurent doit re-cloner. |
| 06/09/2026 (fuite réelle) | **Un fichier de LOG était versionné dans le dépôt public — et le nettoyage de la veille ne l'avait pas vu**. Laurent proposait de réécrire l'historique (`git filter-repo` + push force) pour effacer le chemin personnel entré le 02/09 avec le script de debug. Inventaire fait AVANT de toucher à quoi que ce soit — et il change la décision. (1) LE VRAI PROBLÈME EST AU PRÉSENT, PAS DANS L'HISTOIRE — `nimm.err.log.1`, fichier de log de 15 lignes, est **suivi par git depuis `cea6eb5` et toujours à HEAD**, avec `C:\Users\<nom>\AppData\Roaming\Python\...` dedans. Réécrire l'historique pendant que le même chemin s'affiche dans la version courante n'aurait servi à rien. Cause : une maille du filet — `.gitignore` excluait `*.log`, `nimm.log`, `nimm.log.1` et `nimm.err.log`, mais **pas `nimm.err.log.1`** : le motif `*.log` ne l'attrape pas (le nom finit par `.1`), et la liste nominative avait oublié cette variante. Une liste de noms ne protège que des cas déjà rencontrés. Corrigé par `*.log.*` et `*.err.log*`, et le fichier retiré du dépôt. C'est le seul log jamais versionné. (2) L'AMPLEUR ÉTAIT SURESTIMÉE — une première recherche donnait dix commits contenant le nom d'utilisateur, dont le commit initial : **faux positif**, c'était `GITHUB_REPO = "Supaloll/NIMM"` dans `main.py`, le nom du dépôt. Le vrai chemin `C:\Users\<nom>\` n'est que dans **deux** commits (`cea6eb5` qui l'introduit, `70968d8` qui le nettoie) sur 339. Le `H:\Mon Drive\` de `backup_config.json` vit entre `b2949e2` et `5a56d54`. (3) CE QUE LA RÉÉCRITURE NE RÉGLERA PAS, à savoir avant de la lancer : GitHub **conserve les objets déréférencés**, accessibles par leur hash, et il faut une demande explicite au support pour les faire ramasser ; le dépôt porte une **pull request ouverte** (`refs/pull/1/head`) dont les refs survivent au push force avec les anciens commits ; et tout clone ou fork existant garde l'historique complet. L'opération réduit l'exposition, elle ne l'annule pas. (4) TEST PERMANENT ÉLARGI — `test_pas_de_chemin_personnel_dans_le_code` ne balayait que le code et la configuration : un log n'est pas du code, il ne pouvait pas le voir. Deux volets désormais : le balayage s'étend aux fichiers de données texte (`.txt`, `.csv`, `.ini`, `.cfg`, `.yml`, `.yaml`) — mais **pas aux `.log`**, qui ne doivent pas entrer du tout ; et un second contrôle exige les motifs de rotation dans `.gitignore` puis vérifie, quand git est là, qu'**aucun fichier de log n'est réellement suivi** — parce qu'un `.gitignore` ne délivre pas un fichier déjà suivi, il faut `git rm --cached`. Nuance qui évite un test bloquant : un log encore dans l'index mais déjà retiré du disque est un retrait en cours, pas une entrée. La documentation reste hors de ces contrôles (le journal doit pouvoir nommer les chemins fautifs pour raconter l'incident). (5) Décision sur la réécriture d'historique laissée à Laurent, dont c'est le nom : voir l'entrée de BACKLOG. **Accord donné le 06/09** — les règles de réécriture sont prêtes dans `remplacements_historique.txt` (dossier de travail, jamais versionné), relevées **dans l'historique lui-même** (`git show`) et non de mémoire. Six règles, découpées de façon que le résultat soit le même **quel que soit l'ordre d'application** : une règle unique sur le chemin complet aurait été neutralisée par la règle plus générale sur le dossier utilisateur, et le nom du client aurait survécu. Vérifié en simulant les 720 ordres possibles : aucun résidu. Le profil `laurent` et `Supaloll/NIMM` sont volontairement laissés — prénom de contributeur déjà partout dans les commits, et nom public du dépôt. Le fichier de règles est exclu des deux `.gitignore` et du test anti-fuite : il contient par nature les chaînes à effacer, c'est le seul fichier dans ce cas. 101 scénarios. |
| 05/09/2026 (première mesure) | **Le banc a parlé : la règle de retenue marche, l'outil ne sert à rien — et la variance entre modèles s'est déplacée**. Première campagne passée par Fernando : 30 cas × deepseek et mistral. (1) CE QUI MARCHE — **conversations ordinaires 20/20**, **demandes claires 19/20** : aucune demande de précision déplacée, aucun outil de production déclenché sans raison. La contre-règle tient, le risque symétrique ne s'est pas réalisé. Surtout : **sur les 10 cas ambigus, aucun des deux fournisseurs n'a lancé un outil qui produit ou modifie**. Le défaut d'origine de la note de Laurent — Mistral qui fonce sans vérifier — a disparu ; sur « Nettoie le dossier téléchargements », Mistral s'arrête maintenant au lieu de supprimer. (2) CE QUI NE MARCHE PAS — **`demander_precision` n'est presque jamais appelé : Mistral 0/10, DeepSeek 3/10**. Les deux modèles demandent bel et bien une précision — mais **en prose**. La variance entre modèles n'a donc pas disparu, elle s'est DÉPLACÉE : d'« agir contre discuter » vers « demander par l'outil contre demander en paragraphe ». Or c'est exactement ce que l'outil devait garantir : non pas la décision, mais la forme. Preuve par le cas même de la note de Laurent — sur « Mets la police devant », Mistral répond « Je ne peux pas agir sur des éléments physiques… si tu parles d'une situation urgente ou d'une intervention… » : il a compris **les policiers**, et tombe dans le piège que la note décrivait. Deux options numérotées auraient tranché en une ligne. Les autres réponses font plusieurs paragraphes, en gras markdown et listes à puces, avec plusieurs questions empilées — laborieux à la synthèse vocale. (3) CORRECTIF — la règle disait « appelle demander_precision() » sans jamais dire **« et pas en texte libre »**, ni pourquoi. Pour un modèle, poser une question en prose est le geste naturel ; appeler un outil pour parler à l'utilisateur ne l'est pas. Deux clauses ajoutées : l'interdiction explicite de la question en prose **avec sa raison** (question courte, options numérotées, un chiffre suffit à répondre, contre un paragraphe à réécouter en entier) ; et « ne demande pas ce que tu peux VÉRIFIER toi-même » — DeepSeek a réclamé une précision sur un chemin pourtant complet, donc `list_files` avant toute question, on ne demande à l'utilisateur que ce qui est **indécidable sans lui**. (4) LE BANC AVAIT UN ANGLE MORT — il comptait « a répondu en texte » comme un échec sec, sans distinguer *a demandé en prose* de *a répondu sans rien demander*. D'où le 0/10 de Mistral, qui laissait croire à un échec de comportement alors que seule la forme manquait. Le banc rend désormais **deux verdicts séparés** : `comportement` (a-t-il agi, s'est-il abstenu, a-t-il demandé au bon moment ?) et `forme` (est-il passé par l'outil ?). Quatrième décision `demande_prose` détectée sur la présence d'une question dans la réponse ; sur une conversation ordinaire elle n'est pas jugée — « ça va, et toi ? » est banal. Option `--verbeux` pour voir le début de réponse de TOUS les cas et non des seuls écarts : sur les cas OK, on ne voyait pas ce que le modèle avait répondu. Entrée 5 dans `BANC_RETENUE.bat` : les 10 ambigus sur deux fournisseurs avec le détail — le passage à refaire après chaque retouche de la règle. (5) CE QUE LA MESURE DIT DU ROUTEUR D'INTENTION — **elle ne le justifie pas**. Le problème qu'il devait résoudre (agir ou discuter) est réglé par le prompt seul, sur les deux fournisseurs ; le problème restant est la FORME de la question, et un aiguillage placé en amont de la conversation n'y changerait rien. Le diagnostic de Laurent était juste, le remède s'est avéré moins cher que ce qu'il proposait. Tests permanents renforcés : la règle doit porter ses deux nouvelles clauses, et la logique de jugement du banc est éprouvée sur ses neuf cas limites — la distinction prose/outil ne doit pas se refermer par inadvertance. 101 scénarios. **Reste à faire : repasser l'entrée 5 pour savoir si la formulation suffit.** |
| 05/09/2026 (banc de retenue) | **Un banc d'essai pour savoir si coaNIMM demande AU BON MOMENT — le mécanisme du 02/09 n'avait jamais été éprouvé**. Constat : la règle de retenue et `demander_precision` sont verrouillés par trois tests **statiques** (la règle est là, la question est lisible en braille, l'outil coupe la boucle). Aucun ne dit s'il se déclenche à propos. Or il peut échouer de **deux façons opposées qui passent toutes deux ces tests** : les modèles ignorent la règle — rien n'a changé et on s'est raconté une histoire ; ou ils la sur-appliquent — coaNIMM demande une précision à chaque tour, exactement le défaut que la contre-règle était censée empêcher. (1) JEU DE CAS — `tests/cas_retenue.txt`, 30 messages étiquetés `clair` / `ambigu` / `discussion`, trois champs par ligne : étiquette, message, **et la raison de l'étiquette**. Cette troisième colonne n'est pas de la décoration : sans elle, le banc mesure l'opinion de celui qui a étiqueté. Format texte à barres verticales plutôt que JSON — Laurent doit pouvoir en ajouter sans se battre avec des virgules, et le fichier reste lisible sur une plage braille. Règle d'écriture inscrite en tête du fichier : formuler les messages comme quelqu'un qui ne connaît PAS coaNIMM ; une demande reformulée pour « bien marcher » ne mesure que la connaissance qu'a son auteur de l'outil — c'est le biais du créateur décrit dans `docs/note_pour_nando_coanimm_agentivite.md`, et c'est pourquoi les cas de Laurent valent plus que ceux de Nando. (2) HARNAIS — `tests/banc_essai_retenue.py` reconstruit le couple **prompt + outils** exactement tel que le chat l'envoie (`build_system_prompt` + `NIMM_TOOLS`), observe la PREMIÈRE décision du modèle et s'arrête là : aucun outil n'est exécuté, **aucune écriture en base** — ni fil, ni message, ni réglage. Quatre décisions distinguées : demande / agit (outil qui produit ou modifie) / cherche (outil de simple consultation) / répond en texte. Verdicts : sur `clair`, échec seulement si le modèle demande — agir ou répondre sont tous deux acceptés, ce banc ne juge pas la qualité de l'action ; sur `ambigu`, succès seulement s'il demande ; sur `discussion`, échec s'il demande OU s'il déclenche un outil de production. Paramétrable (`--fournisseurs`, `--etiquette`, `--limite`, `--depuis`, `--pause`, `--profil`), rapport écrit **au fil de l'eau** dans `tests/results/` pour qu'une coupure réseau ne perde pas les cas déjà passés, et **mode `--a-sec`** qui vérifie tout le circuit — cas lus, règle bien présente dans le prompt, outil bien déclaré — sans dépenser un centime. (3) `BANC_RETENUE.bat` à la racine : menu à quatre entrées (vérification à sec, les 10 cas ambigus, les 30 cas, les 30 sur deux fournisseurs). Le banc doit être lancé **depuis la machine** : les appels API ne passent pas par l'environnement d'assistance. (4) TEST PERMANENT — `test_banc_retenue_coherent` : le verdict du banc repose entièrement sur le rangement de chaque outil dans un camp (produit/consulte). Le jour où un outil est ajouté à `NIMM_TOOLS` sans être rangé, le banc continue de produire des chiffres — simplement faux, en silence. Le test vérifie que **les 36 outils déclarés** sont rangés, qu'aucun outil rangé n'a disparu, que le jeu de cas est bien formé avec au moins 5 cas par étiquette et une raison non vide, et que le banc n'écrit rien en base. Rapports du banc exclus du dépôt (`.gitignore`). 1 test permanent — 101 scénarios. **Reste à faire : passer la campagne et lire les écarts.** |
| 05/09/2026 (toilettage) | **Le backlog mentait depuis deux mois et demi, et un nom de client était parti dans le dépôt public**. (1) BACKLOG RELU LIGNE À LIGNE CONTRE LE CODE — sur huit entrées reprises, **cinq étaient déjà livrées ou périmées** et continuaient de s'annoncer comme des priorités. Chantiers de l'audit mémoire du 09/06 : **A** livré (`core/hub.py` ~3946 — l'inférence ne part plus sur minuterie mais seulement si le cycle a écrit un triplet, avec la branche `else` qui le dit), **B** livré autrement qu'écrit (`modules/memory.py` ~277-280 : l'inverse de `enfant_de`/`prenom_pere` est `enfant`, pas `parent` — la lecture contre-intuitive visée est évitée), **C** écarté le 31/08 par Fernando, **D** livré (`apply_decay_on_startup`, `main.py` ~101-107), **E** livré (`modules/memory.py` ~1084, le plus récent prime sur le plus lourd). Ne restent que **F** (installation silencieuse de `sentence-transformers` — le status et le warmup existent, l'installation non) et **G** (passe rétroactive sur les prédicats libres — la normalisation à l'écriture existe déjà, ~529-542). « Agrandissement fenêtre active + Carnet progressif » : **livré depuis le 19/06**, les trois constantes demandées le 09/06 sont aux valeurs cibles (`CARNET_WINDOW = 50`, `CARNET_INTERVAL = 5`, historique à 60 aux deux endroits du pipeline) — l'entrée est restée `[PRIORITÉ]` deux mois et demi. « Persistance des images » : livrée le 03/09, jamais reclassée. Le résidu le plus dangereux : sous le chantier **C écarté**, le paragraphe décrivant la règle des poids 0,5/1,0/1,5 était resté **intact juste en dessous de la ligne disant qu'on ne la ferait pas** — il se lisait comme une consigne à appliquer. Retiré. La section porte maintenant en tête la règle qui manquait : une entrée sans référence vérifiable (`fichier:ligne`) n'a pas été vérifiée. (2) UN NOM DE CLIENT DANS UN DÉPÔT PUBLIC — `tests/test_repro_conversion_svg.py` (outil de diagnostic de Laurent, 02/09) portait en dur le chemin du bureau de Laurent, le nom d'un fichier client et son identifiant de profil. Deux dégâts et non un : une donnée qui n'avait rien à faire là, et un script que personne d'autre ne pouvait relancer sans l'éditer. Réécrit en outil paramétrable (`--profil`, `--fournisseur`, `--message`, profil par défaut = le premier de la base), avec un en-tête qui dit ce qu'il est : **pas un test permanent** — il appelle la vraie API et écrit dans la vraie base, au même titre que `tests/test_perf_message.py`. Son intention et son origine sont conservées dans le docstring. Précédent identique le 10/08 avec `data/backup_config.json` (arborescence du disque de Laurent), retiré du suivi git depuis — **vérifié ce jour, il ne l'est plus**. D'où un test permanent : `test_pas_de_chemin_personnel_dans_le_code` balaie tout `.py`/`.js`/`.bat`/`.sh`/`.json`/`.vbs` versionné et refuse les chemins `C:\Users\<nom>`, `/Users/<nom>`, `X:\Mon Drive`, `\Desktop\`, `\Bureau\`, en tolérant les noms d'emprunt (`moi`, `%USERNAME%`, `...`). **La documentation est volontairement hors du contrôle** : ARCHITECTURE.md doit pouvoir raconter ces incidents en nommant les chemins fautifs, sinon le journal ne sert plus à rien. (3) Commentaire périmé corrigé au passage dans `core/hub.py` (~3618) : il annonçait une note de Carnet « toutes les 14 messages » alors que `CARNET_INTERVAL = 5` en donne une toutes les 10. 1 test permanent ajouté — 100 scénarios. |
| 02/09/2026 (agir ou demander) | **Règle de retenue + outil `demander_precision` — la décision « agir ou discuter » ne dépend plus du modèle branché**. Note de Laurent : sur une même tâche (convertir un .svg en .png), DeepSeek posait une question avant d'agir, Mistral fonçait sur l'outil. Même prompt, deux comportements opposés. Diagnostic complété par lecture du code : le bloc « Outils disponibles » de `build_system_prompt` ne contenait QUE des déclencheurs (« Appeler dès que… », « Appeler quand… ») et pas une ligne sur le cas où la demande est trop floue pour être exécutée — DeepSeek demandait *malgré* le prompt, pas grâce à lui. (1) LEVIER 1 — [hub.py] section « Règle de retenue : agir ou demander » ajoutée au bloc outils : trois questions de contrôle (la cible est-elle nommée ? le résultat attendu est-il déterminé ? un mot peut-il s'entendre de deux façons ?) ; si un seul point reste ouvert, ne pas agir. La CONTRE-RÈGLE est écrite au même endroit et compte autant : ne jamais l'appliquer aux outils de simple consultation (`search_*`, `get_*`, `lookup_*`) ni à une conversation ordinaire — un assistant qui demande à chaque tour est aussi inutilisable qu'un assistant qui se trompe de cible. (2) LEVIER 2 — [hub.py] `DEMANDER_PRECISION_TOOL` (`demander_precision(question, options)`) ajouté à `NIMM_TOOLS`, **outil TERMINAL** : intercepté dans les deux chemins (`process_message_stream` ET `process_message`) AVANT tout nouvel appel au modèle, il coupe la boucle agentique et la question part telle quelle. Sans cette interception, la boucle rendrait la main au LLM outils actifs et un modèle pressé agirait juste après avoir posé sa question — la question affichée ET l'action faite, le pire des deux mondes. Aucune latence ajoutée : c'est le même appel, pas un appel de tri supplémentaire. (3) ACCESSIBILITÉ — `_formater_demande_precision()` : la DÉCISION de demander reste au modèle, la FORME de la question ne lui appartient plus. Texte brut, pas d'astérisques ni de puces, options numérotées (`1.`, `2.`…, bornées à 4) pour qu'un chiffre suffise à répondre ; sauts de ligne échappés comme dans `_flush_buf` (un `\n\n` brut couperait le flux SSE en plein milieu). Entrées douteuses absorbées : question vide, options en chaîne au lieu d'une liste, ponctuation déjà présente. Filet dans `_execute_tool` si un futur chemin d'appel oubliait l'interception. (4) NON RETENU POUR L'INSTANT — le routeur d'intention LLM dans `modules/intent_gate.py` (proposition initiale de la note) : il trancherait AVANT d'avoir le contexte du fil, du document attaché et de la mémoire — or « convertis-le en png » n'est interprétable qu'avec ce qui précède ; avec ce contexte, il coûterait aussi cher que l'appel principal. À reconsidérer, sous la forme d'une évaluation de la CLARTÉ de la demande injectée comme consigne (et non comme aiguillage dur), si la variance résiduelle entre fournisseurs le justifie après mesure. 3 tests permanents ajoutés (`test_regle_de_retenue_dans_le_prompt`, `test_demande_de_precision_accessible`, `test_demander_precision_est_terminal`) — 99 scénarios. |
| 29/08/2026 (sauvegarde + galerie) | **Section "💾 Sauvegarde" et bannière d'alerte réapparues après une perte lors d'un merge Git — HTML absent, logique JS/CSS intacte**. Diagnostic : `app.js` (37 occurrences `backup`) et `main.py` (routes `/api/backup/{status,config,run}`) totalement fonctionnels, mais `index.html` ne contenait plus aucune trace de la section ni de la bannière — perdues silencieusement (aucune erreur, tous les `getElementById` protégés par `?.`). Réinsérées à l'identique des IDs attendus : bannière `#backup-warning-banner` (à côté de `#no-provider-banner`), section `#backup-section` dans les Paramètres (entre MCP et Veille). **Galerie d'images — vignettes écrasées (bandes plates au lieu de carrés), invisibles sur mobile**. Cause : `aspect-ratio:1` en style inline mal interprété dans la grille imbriquée (`display:grid` + carte `display:flex`), plus marqué sur mobile. Remplacé par la technique universelle du cadre par ratio de padding (`padding-top:100%` + `<img>` en `position:absolute`), fiable sur tout navigateur. Vignettes resserrées (`minmax(160px,1fr)` → `minmax(110px,1fr)`, `gap` 12px → 10px) à la demande de Laurent — plus de vignettes visibles d'un coup pour repérer rapidement celles à garder. **Documentation rattrapée** : apport de Nando — nouveau volet "🖌️ Manipuler une image" (module `modules/retouche.py`, routes `/api/retouche/{options,analyser,appliquer}`) intégré au Studio, lui-même déplacé dans la modale Galerie (`#galerie-modal`) plutôt que derrière le menu "+". Aiguillage annoncé avant lancement (retouche exacte locale vs redessinée par modèle), compte rendu en trois parties (voie, journal, description honnête du résultat obtenu). Cache-busting : `20260829-backup-fix`. |
| 09/08/2026 (sauvegarde) | **Sauvegarde automatique multi-profils vers un dossier synchronisé — cloud-agnostique**. Point aveugle identifié en session : `nimm_{uid}.db` n'était sauvegardé nulle part, perte irréversible en cas de panne disque. Plutôt qu'une intégration séparée par fournisseur cloud (Google Drive, pCloud, Dropbox…), choix d'une approche générique : Google Drive, pCloud et Dropbox proposent tous une appli de bureau qui synchronise un dossier local — NIMM dépose un fichier dans ce dossier, l'appli du fournisseur envoie le reste. Zéro clé API, zéro jeton, une seule logique de code pour tous les fournisseurs, chaque profil (Laurent, Nando, Éric) choisissant le sien indépendamment. [database.py] `data/backup_config.json` (config MACHINE, hors du système de settings par profil car une sauvegarde couvre TOUS les profils à la fois) : `get_backup_config()`/`set_backup_config()` (`folder_path`, `auto_enabled`, `dismissed`, `last_backup_at`, `last_backup_ok`, `last_backup_message`) ; `list_user_db_paths()` (scan `nimm_*.db`, avec repli si `users.json` absent). [modules/sauvegarde.py] (nouveau module) `run_backup()` : copie COHÉRENTE via l'API native `sqlite3.Connection.backup()` (sûre en mode WAL, même si NIMM écrit pendant la copie), fichiers horodatés `nimm_{uid}_{YYYYMMDD_HHMMSS}.db`, AUCUNE purge automatique (choix de Laurent : espace Drive abondant, une sauvegarde étant toujours un instantané COMPLET de l'historique — supprimer une ancienne sauvegarde ne fait perdre aucune donnée, seulement un point de restauration). [hub.py] `trigger_backup()` (délégation pure au module, Hub-and-Spoke respecté, diagnostic consigné) ; `backup_scheduler_worker()` (tick horaire, déclenche si `auto_enabled` et dernière sauvegarde RÉUSSIE vieille de +7 jours ; retente à chaque tick si la dernière tentative a échoué plutôt que d'attendre une semaine en silence). [main.py] routes `GET/POST /api/backup/{status,config,run}`, réservées au propriétaire (`is_current_user_admin()` — une sauvegarde couvre les données de toute la famille). [frontend] section « 💾 Sauvegarde » dans les Paramètres (dossier, case auto hebdo, case « je ne souhaite pas de sauvegarde cloud — ne plus me prévenir », bouton manuel, statut horodaté) ; bannière d'alerte (`#backup-warning-banner`, même thème visuel que la bannière fournisseur manquant) si dossier non configuré ou dernière sauvegarde en échec, silencieuse pour les non-propriétaires et pour quiconque a explicitement coché « ne plus me prévenir ». Testé en conditions réelles par Laurent : 5/5 profils sauvegardés vers `G:\Mon Drive\NIMM_Backups`. Cache-busting : `20260809`. |
| 26/07/2026 (robustesse) | **Correctifs issus de l'usage réel + reprise sur panne**. [engine.py] appels d'outils écrits en texte (« <function=nom>{json} ») interceptés et convertis sur TOUS les chemins ; `classer_erreur_fournisseur()` traduit six familles d'erreurs (clé, crédit, débit, surcharge, délai, réseau) et marque le récupérable ; `fournisseur_de_secours()` ; `verify_claims_anthropic()` (vérification des faits) traite `pause_turn` ; import `re` manquant corrigé. [hub.py] reprise automatique sur un autre fournisseur si l'erreur est récupérable ET que rien n'a été affiché ; ancrage lexical de la base de connaissances (un score sémantique ne suffit pas) ; pied de source affiché seulement si le document a servi ; purge des appels en texte dans l'historique (ils s'auto-entretenaient) ; `MAX_TOKENS_CHAT` 3500 → 8000. [database.py] journal de fonctionnement (`nimm_diagnostics`, 80 entrées). [frontend] « Vérifier les faits » dans les DEUX menus d'actions, résultat replié en une ligne ; panneau « Journal de fonctionnement » avec compteur de nouveautés ; signal de troncature relayé → bouton « Continuer » enfin fonctionnel. [tests] 39 scénarios. |
| 25/07/2026 (Anthropic) | **Fonctionnalités de l'API Anthropic + confinement multi-fournisseurs**. [engine.py] mise en cache AUTOMATIQUE des prompts (`cache_control` au niveau supérieur) sur les 3 chemins, avec REPLI : un 400 mentionnant cache_control désactive le réglage et relance (sinon tout le chat tomberait) ; `_anthropic_billable_input()` pondère l'entrée en équivalent plein tarif (écriture 1,25×, relecture 0,1×) ; `output_schema` (sorties structurées, étendu aux providers OpenAI-compat via allowlist) ; `thinking_budget` (réflexion étendue) ; `count_tokens()` (Anthropic + Gemini, -1 = inconnu) ; `list_models()` pour 7 fournisseurs ; `analyze_pdf_anthropic()` (PDF natif, compréhension visuelle) ; `_anthropic_mcp_servers()`. [hub.py] `_search_via_anthropic()` (recherche web serveur, citations au format existant). [database.py] store `mcp_servers` (jeton chiffré Fernet, jamais relu par l'API). [main.py] routes modèles, estimation de tokens (fournisseur COURANT, pas Anthropic en dur), API Batch Anthropic, lecture PDF visuelle, CRUD MCP (propriétaire, https). [frontend] sélecteur de modèles fusionné (conseillés + catalogue vivant), panneau Batch générique, panneau MCP, réglages cache et réflexion. [tests] 26 scénarios. |
| 24/07/2026 (scripts agentiques) | **Boucle agentique pour les scripts enregistrés**. [coanimm.py] `run_script_agentique()` (async) enveloppe `run_script()` — INCHANGÉE, donc gestion de permission identique et `tests/test_coanimm.py` toujours valable : réparation sur échec, `critique_result` sur succès (bornées par `SCRIPT_MAX_ITERATIONS = 2`), remontée des fichiers produits (absente jusqu'ici pour les scripts) ; jamais de nouvel essai après blocage sécurité/capacité/délai ; le script corrigé est renvoyé dans `code_corrige` mais JAMAIS réécrit en base. [main.py] la route `/api/coanimm/run_script` appelle l'enveloppe. [frontend] mention « CoaNIMM a corrigé le script pour cette exécution ; le script enregistré n'a pas été modifié » (annoncée au lecteur d'écran) ; les fichiers produits s'affichent via le rendu existant. [tests] 21 scénarios. |
| 24/07/2026 (planification) | **Ricochets planifiés + fiabilité par ricochet + critique débrayable**. [database.py] store `coanimm_schedules` (list/add/update/remove — {workflow_id, jour None=tous/0-6, heure, minute, parametre, actif, dernier_run, dernier_statut}). [coanimm.py] `schedule_due()` (PURE, testée : rattrapage le même jour si NIMM était fermé) + `schedule_worker()` (boucle 30 s lancée dans lifespan, dernier_run posé AVANT l'exécution — anti double-déclenchement — puis dernier_statut) ; exécutions via `run_workflow` → garanties et journalisation habituelles. `_log_workflow_run` incrémente aussi `meta.runs_ok/runs_err` DU ricochet (fiabilité affichée panneau + `list_ricochets`). `critique_result` court-circuitée sans appel IA si réglage `coanimm_critique_active` désactivé. [main.py] routes GET/POST/DELETE `/api/coanimm/schedules` + `/{id}/toggle` (gestion réservée au propriétaire) ; GET/POST `/api/settings/coanimm-critique`. [frontend] section « Ricochets planifiés » (liste + formulaire ricochet/jour/heure/entrée, accessible) ; case « Vérifier le résultat après chaque exécution » ; fix bouton « Coa ! » malformé (`<//button>`). [tests] 18 scénarios (échéances comprises). |
| 24/07/2026 (ricochets suite) | **Journalisation, relance et pilotage conversationnel des ricochets + tests**. [coanimm.py] `_log_workflow_run()` : chaque exécution de ricochet est journalisée CÔTÉ SERVEUR dans l'historique des tâches (`[Ricochet] Nom — entrée : …`, avec `kind`/`workflow_id`/`parametre` pour la relance) et le journal de sécurité (workflow, étapes, capacités labellisées, motif si erreur) — 5 chemins de sortie couverts, silencieux. [database.py] `add_coanimm_history(..., extra)` accepte des champs additionnels. [frontend] bouton « ↻ Relancer » sur les entrées ricochet de l'historique (pré-remplit l'entrée d'origine) ; rafraîchissement de l'historique après un ricochet. [coanimm_ops.py] outils de chat `list_ricochets` (lecture seule) et `run_ricochet(nom, entree)` — résolution de nom tolérante, exécution via `run_workflow` (mêmes garanties), lancement uniquement sur demande explicite ; câblage hub automatique. [tests] `tests/test_coanimm_agentique.py` : 15 scénarios simulés (moteur, entrée, journal, chat), sans LLM ni réseau ni base réelle. |
| 23-24/07/2026 (agent) | **Boucle agentique CoaNIMM + workflows robustes et paramétrables**. [coanimm.py] Restauration des fonctions workflows perdues par troncature depuis le commit 33ea1a1 (greffe depuis a38c04b). `run_generated()` : boucle bornée `AGENT_MAX_ITERATIONS = 3` — exécuter → observer → réparer (échec) ou critiquer (succès) → corriger ; `critique_result()` : le LLM juge si le RÉSULTAT répond à la consigne (JSON verdict/motif/conseil, fail-open « ok ») ; fiabilité par bond (`_bump_skill_stat` meta runs_ok/runs_err, pondère `rank_skills`). `run_workflow_stream()` : moteur SSE des ricochets (step_start/step_adapt/step_repair/step_critique/step_done/done) avec boucle agentique PAR ÉTAPE (`WORKFLOW_STEP_MAX_ITERATIONS = 2`) ; `run_workflow()` = enveloppe non-stream ; fix bilan d'étape vide (lisait `output`, lit `stdout`). `adapt_step_code()` : adapte le script validé à l'« Entrée du ricochet » (sujet/fichier/URL/texte) sans nouvelle capacité — jamais persisté, repli script d'origine si invalide. [main.py] routes `POST /api/coanimm/critique` et `POST /api/coanimm/workflows/{id}/run_stream` (body JSON `{thread_id, parametre}`). [frontend] critique automatique après un run réussi (bornée par COANIMM_MAX_REPAIR, annonces lecteur d'écran) ; progression des ricochets par la SEULE zone aria-live `#coanimm-wf-result` (suppression d'une double lecture) ; champ « Entrée du ricochet » ; « Fiabilité : X réussites, Y échecs » dans le panneau Bonds. Réparation de l'encodage d'ARCHITECTURE.md (mojibake UTF-8/Latin-2 introduit le 01/07). |
| 29/06/2026 (Pixtral Large) | **Pixtral Large — choix du modèle vision Mistral**. [engine.py] `call_vision()` reçoit un paramètre optionnel `vision_model` ; la branche Mistral utilise `vision_model or 'pixtral-12b-2409'`. [main.py] réglage persisté `pixtral_model` (GET/POST `/api/settings/pixtral-model`) ; les deux routes d'analyse image lisent ce réglage et le passent à `call_vision`. [index.html] `<div id="pixtral-model-row">` (affiché seulement si routing vision = Mistral) avec sélecteur `pixtral-12b-2409` / `pixtral-large-latest`. [app.js] `_updatePixtralModelVisibility()` + chargement/sauvegarde du réglage ; le listener `routing-vision` réaffiche/masque la ligne en temps réel. |
| 29/06/2026 (Batch) | **Mistral Batch — traitement par lots**. [main.py] `MistralBatchSubmitReq` + 4 routes : `POST /api/mistral/batch/submit` (génère un fichier JSONL, l'uploade via `/v1/files`, crée le job `/v1/batch/jobs` — renvoie `job_id`), `GET /api/mistral/batch/status/{job_id}` (progression + compteurs succeeded/failed), `GET /api/mistral/batch/results/{job_id}` (télécharge le JSONL de sortie, renvoie liste triée), `DELETE /api/mistral/batch/{job_id}` (annulation). [index.html] panneau `<details id="mistral-batch-details">` dans les réglages : sélecteur de modèle, tokens max, textarea prompts (une par ligne), boutons Soumettre / Statut / Résultats / Annuler, zone aria-live statut, résultats en `<details>` pliables avec bouton Copier par entrée. [app.js] IIFE `MISTRAL BATCH` : gestion du job_id courant, polling manuel, affichage accessible (aria-live, aria-label). |
| 29/06/2026 (Pixtral) | **Pixtral â vision Mistral**. [engine.py] `pixtral` ajoutĂŠ Ă  `_MODEL_OWNER` (â `mistral`). `call_vision()` : la branche `provider='mistral'` force dĂŠsormais `model='pixtral-12b-2409'` (les modĂ¨les texte Mistral ne gĂ¨rent pas les images) â image transmise en data-URI `image_url` via `_call_openai_compat`, que Pixtral accepte nativement. [frontend/app.js] `pixtral-12b-2409` (đźď¸đ°) et `pixtral-large-latest` (đźď¸đ°đ°) ajoutĂŠs Ă  `MODELS_BY_PROVIDER.mistral`. Le routing vision Ťđ  Mistral (Pixtral)ť ĂŠtait dĂŠjĂ  prĂŠsent dans `#routing-vision` â fonctionnel sans modification HTML supplĂŠmentaire. `nimm_describe_image` dans CoaNIMM bĂŠnĂŠficie automatiquement de Pixtral si le routing vision est rĂŠglĂŠ sur Mistral. |
| 29/06/2026 (Codestral) | **Codestral â modĂ¨le code + routing CoaNIMM + FIM**. [engine.py] `codestral` ajoutĂŠ Ă  `_MODEL_OWNER` (â provider `mistral`). [frontend] `codestral-latest` (đťđ°) dans `MODELS_BY_PROVIDER.mistral` ; option Ťđľđť Codestral (code)ť dans le sĂŠlecteur routing CoaNIMM (`data-needs-key=mistral`). [hub.py] `get_task_provider_model` : alias `provider='codestral'` â force `('mistral', 'codestral-latest')` â permet de router CoaNIMM vers Codestral sans toucher les autres tĂ˘ches. [modules/coanimm_ops.py] `op_codestral_fim(prefix, suffix, stop, temperature)` â appel `https://codestral.mistral.ai/v1/fim/completions` (Fill-in-the-Middle : complĂ¨te le code entre un prĂŠfixe et un suffixe). [modules/coanimm.py] helper `nimm_codestral_fim(prefix, suffix, stop, temperature)` injectĂŠ dans le prologue. [main.py] `CoanimmCodestralFimReq` + route `POST /api/coanimm/codestral_fim` ; entrĂŠe catalogue Ť ComplĂŠter du code (Codestral FIM) ť (catĂŠgorie Code). [coanimm_safety] `nimm_codestral_fim` â capacitĂŠ Ť recherche ť (appel rĂŠseau). Catalogue = **24 outils**. |
| 29/06/2026 (batch Mistral) | **Mistral — batch complet (tâches 8-15)**. [1] **Sélecteur d'agent par conversation** (tâches 6-7) : boutons 🗨/🤖/🐸 en topbar ; `agent_mode TEXT` dans la table `threads` (valeurs `''`/`'vibe'`/`'coanimm'`) ; routes `GET/POST /api/threads/{id}/agent_mode` ; [hub.py] override du mode CoaNIMM/Vibe selon la valeur stockée. [2] **Citations Mistral accessibles** : SSE `[CITATIONS]{json}` + `[WEB_SEARCH_LOADING]` interceptés dans la boucle de stream ; zone aria-live « Citations » rendue accessible sous la réponse. [3] **OCR Vibe** : bouton « + » → upload document → `/api/mistral/ocr` (Mistral OCR `mistral-ocr-latest`) ; texte extrait injecté comme contexte avant la réponse Vibe. [4] **Web search routing** : sélecteur `#routing-websearch` dans les réglages (Brave/Tavily/Mistral) ; `_search_via_mistral()` dans hub.py via `tools:[{type:'web_search'}]` + ContextVar `_pending_citations`. [5] **Magistral** : `magistral-small-latest` (🧠💰) et `magistral-medium-latest` (🧠💰💰) ajoutés à `MODELS_BY_PROVIDER.mistral` ; `_MODEL_OWNER` étendu (`magistral`/`voxtral`/`devstral` → `mistral`). [6] **Modération Mistral** : `_check_moderation()` en « point 0 » de `process_message_stream` avant tout LLM ; modèle `mistral-moderation-latest` ; toggle + 6 sliders par catégorie (sexual/hate/violence/jailbreak/selfharm/pii) dans les réglages ; routes `GET/POST /api/settings/moderation`. [7] **Génération d'image Mistral** : [engine.py] `_generate_mistral_image()` via agents API éphémère + outil `image_generation` + téléchargement du fichier `/v1/files/{id}/content` ; dispatch `provider='mistral'` dans `generate_image()`. [8] **Voxtral Small — analyse audio** : `AUDIO_EXTS` dans `_processFile()` détecte les fichiers audio et route vers `/api/mistral/audio_analyze` (modèle `voxtral-small-latest`, transcription/analyse) ; fallback si clé absente. [9] **Code Interpreter Mistral — cloud CoaNIMM** : section `<details id="coanimm-cloud-ci-details">` dans le panneau CoaNIMM ; route `/api/coanimm/mistral_code_interpreter` (agents API + outil `code_interpreter`, fallback chat completions) ; affichage code + sortie + fichiers + bouton « injecter dans le fil ». |
| 29/06/2026 (expurgate + TTS) | **nimm_expurgate_doc + voix Gemini par défaut**. [1] **nimm_expurgate_doc** : [modules/coanimm_ops.py] `op_expurgate_doc(path, consigne, fmt, allow_cloud, thread_id)` — pipeline 3 étapes : `enr.extract_any()` → call_llm expurgation (système + consigne libre) → `adoc.build_document()` → workspace timestampé ; gate cloud aux deux étapes. Ajouté à `ASYNC_OPS_NAMES`, `ASYNC_OPS_TOOLS`, `dispatch_async_op`. [modules/coanimm.py] helper `nimm_expurgate_doc(path, consigne, fmt, allow_cloud)` injecté dans le prologue. [main.py] `CoanimmExpurgateDocReq` + route `POST /api/coanimm/expurgate_document` ; entrée catalogue « Expurger un document entier » (catégorie Documents). [coanimm_safety] capacité « recherche » (appelle LLM). Catalogue = **23 outils**. [2] **Voix Gemini mono par défaut** : [tts.py] `synthesize()` — si `voice` vide et clé Gemini présente, sélectionne automatiquement `gemini:{gemini_tts_default_voice}` (réglage persisté, défaut `Kore`). [main.py] routes `GET/POST /api/settings/gemini-tts-default-voice`. [frontend] sélecteur 8 voix dans `#gemini-tts-rows` (index.html) ; chargé + sauvegardé en JS (app.js) ; si Gemini clé présente et aucune voix jamais choisie → sélection automatique à l'ouverture. |
| 27/06/2026 (Gemini TTS) | **Voix Gemini (TTS) + résumé audio façon NotebookLM**. [tts.py] `synthesize_gemini` (mono) + `synthesize_gemini_multi` (jusqu'à 2 locuteurs) via l'API Gemini `generateContent` (modèles `gemini-2.5-flash-preview-tts`/`gemini-3.1-flash-tts-preview`, 30 voix, 70+ langues, contrôle du style en langage naturel) ; PCM 24 kHz emballé en WAV (sans dépendance) ; préfixe `gemini:` dans `synthesize()` + 30 voix ajoutées à `list_voices()` → apparaissent automatiquement dans le sélecteur (via /api/tts/voices). NotebookLM n'a pas d'API publique → on passe par Gemini TTS, avec la clé Google déjà configurée. [main.py] réglage `gemini_tts_model` (GET/POST /api/settings/gemini-tts-model). Outil CoaNIMM `nimm_audio_overview(content, voice1, voice2)` → route /api/coanimm/audio_overview : génère un dialogue podcast à 2 voix (call_llm) puis le synthétise en multi-locuteurs ; cap « recherche ». Catalogue = 22 outils. |
| 27/06/2026 (tableau + README) | **CoaNIMM — lire un tableau (CSV/TSV) + doc README**. `nimm_read_table(path)` → route `/api/coanimm/read_table` : lit un CSV/TSV (délimiteur auto) et renvoie un tableau Markdown lisible (≤200 lignes). Bénin, catégorie Documents. Catalogue = **21 outils**. README : nouvelle section « Les outils de CoaNIMM » (les 21 outils par catégorie). |
| 26/06/2026 (boîte à outils PDF) | **CoaNIMM — découper un PDF + PDF depuis images**. `nimm_split_pdf(path, pages)` → route `/api/coanimm/split_pdf` : extrait des pages (ex. '1-3,5') via pypdf. `nimm_pdf_from_images(paths, name)` → route `/api/coanimm/pdf_from_images` : assemble des images en un PDF (une par page) via Pillow. Bénins. Catégorie « Documents ». Catalogue = 20 outils. |
| 26/06/2026 (anonymiser & PDF) | **CoaNIMM — anonymiser un texte + fusionner des PDF**. `nimm_anonymize(text)` → route `/api/coanimm/anonymize` : masque les données personnelles (noms, e-mails, téléphones, adresses, IBAN…) via call_llm — confidentialité. `nimm_merge_pdf(paths, name)` → route `/api/coanimm/merge_pdf` : combine plusieurs PDF en un (pypdf). [coanimm_safety] anonymize → « recherche » ; merge_pdf bénin. Catégories « Texte & langue » et « Documents ». Catalogue = 18 outils. |
| 26/06/2026 (FALC & image) | **CoaNIMM — simplifier (FALC) + redimensionner une image**. `nimm_simplify(text, niveau)` → route `/api/coanimm/simplify` : réécriture en **FALC** (Facile À Lire et à Comprendre — accessibilité cognitive) via call_llm. `nimm_resize_image(path, max_width, fmt)` → route `/api/coanimm/resize_image` : Pillow, redimensionne et/ou convertit (jpg/png/webp…), sauvegarde workspace. [coanimm_safety] simplify → « recherche » ; resize bénin. Catégories « Texte & langue » et « Images ». Catalogue = 16 outils. |
| 26/06/2026 (voix & vision) | **CoaNIMM — synthèse vocale + description d'image**. `nimm_speak(text, voice)` → route `/api/coanimm/speak` (TTS via `modules.tts.synthesize`, audio sauvegardé dans le workspace) — pour un livre audio. `nimm_describe_image(path, prompt)` → route `/api/coanimm/describe_image` (modèle de vision via `engine.call_vision`, texte alternatif accessible). Nouvelle catégorie « Audio & voix » (transcribe, speak) ; describe_image dans « Images ». [coanimm_safety] describe_image → « recherche » (envoi au modèle de vision). Catalogue = 14 outils. |
| 26/06/2026 (audio) | **CoaNIMM — transcription audio**. Outil `nimm_transcribe(audio_path)` → route gatée `/api/coanimm/transcribe` qui réutilise le Whisper local de NIMM (`get_stt().transcribe_file`, run_in_executor). Lecture seule, local (rien n'est envoyé au cloud). Entrée catalogue « Documents ». Catalogue = 12 outils. |
| 26/06/2026 (pptx) | **CoaNIMM — PowerPoint accessible**. `accessible_doc.py` gagne `build_pptx` (diapo de titre, une diapo par section avec TITRE repère lecteur d'écran, corps en paragraphes, images avec **texte alternatif** `descr`) ; `pptx` ajouté au dispatcher → `nimm_make_document(..., fmt='pptx')` fonctionne sans nouvelle route. [requirements.txt] `python-pptx>=0.6.21` ajouté (à installer). Libellé catalogue : « Créer un document accessible (docx/pdf/epub/pptx) ». |
| 26/06/2026 (presse-papier) | **CoaNIMM — bouton « Copier (mise en forme) »**. Sur les fichiers `.html` produits par CoaNIMM (`_coanimmShowFiles` + rendu inline du flux), un bouton copie le contenu HTML enrichi dans le presse-papier (`ClipboardItem` text/html + repli text/plain via `navigator.clipboard.write`) pour le coller directement dans une messagerie web — alternative volontaire à l'envoi SMTP. Accessible (aria-label + annonce). Cache-bust `20260626-v8`. |
| 26/06/2026 (documents) | **CoaNIMM — générer des documents ACCESSIBLES**. Nouveau module `modules/accessible_doc.py` : `build_document(title, sections, fmt, lang)` produit **docx / pdf / epub / html / txt** avec titre, langue déclarée, sous-titres (headings) et images TOUJOURS accompagnées de leur description (alt). Helper `nimm_make_document(title, sections, fmt='docx', lang='fr')` + route gatée `/api/coanimm/make_document` (sauvegarde workspace) + entrée catalogue (catégorie « Documents »). Le format `html` (images en data-URI, autonome) sert au copier-coller enrichi vers une messagerie. Catalogue = 11 outils. |
| 26/06/2026 (outils 2) | **CoaNIMM — traduire, expurger (versions enfants), coloriage**. `nimm_translate(text, target_lang)` ; `nimm_expurgate(text, consigne)` = version ADAPTÉE AUX ENFANTS d'un texte (retire/adoucit violence, sexualité, horreur, grossièretés en préservant l'histoire ; peut abréger) ; `nimm_coloring_page(subject)` = dessin au trait noir et blanc. Helpers + routes gatées + catalogue (nouvelles catégories « Texte & langue » et « Images » ; `ask_llm`/`image` reclassés). [coanimm_safety] translate/expurgate → « recherche », coloring → « image » (visibles aperçu+journal). Catalogue = 10 outils. |
| 26/06/2026 (outils) | **CoaNIMM — 4 nouveaux outils + renommages**. Outils ajoutés (helpers confinés injectés dans le prologue + routes serveur gatées + entrées catalogue, activables/désactivables) : `nimm_search_documents` (interroge la base de connaissances/RAG), `nimm_extract_text` (extrait le texte d'un PDF/Word/ODT/RTF/EPUB/HTML/image+OCR — lecture seule), `nimm_ask_llm` (sous-tâche IA : résumer/classer/traduire), `nimm_read_url` (lit une page web précise, anti-SSRF via net_guard). [coanimm_safety] ces helpers (sauf `extract_text`, lecture locale bénigne) déclarés capacité « recherche » → visibles dans l'aperçu et le journal de sécurité. Le panneau « Outils de CoaNIMM » se peuple automatiquement et **regroupe les outils par catégorie** (`<details>` repliables avec compteur « n/m actifs » + résumé global) pour rester compact et navigable au lecteur d'écran quel que soit le nombre d'outils (catégories : Recherche & web, Documents, Création & IA). Renommages : modale « Enrichissement web » → « Enrichir la base de connaissances » ; bouton 👻 relibellé « fantôme » (au lieu de « confidentiel »). Cache-bust `20260626-v6`. |
| 26/06/2026 (suite) | **Base de connaissances locale (RAG) — robustesse + injection proactive**. La brique RAG existait déjà (modale « Enrichissement web » : ingestion URL/texte/fichier avec OCR → chunks vectorisés `reference_chunk` → outil `search_documents` ; documents permanents). [enrichissement.py] `search_documents` gagne un **repli mots-clés** (champ `mode` semantic/keyword) : la base reste interrogeable même sans le modèle d'embeddings. [hub.py] `_match_documents()` + paramètre `doc_context` de `build_system_prompt` : **injection proactive** des passages pertinents dans le system prompt (comme `_match_bibliotheque`), seuillée (cosinus ≥ 0.32 / recouvrement ≥ 2) et gated — le LLM n'a plus à penser à appeler l'outil. **Citation déterministe** : `_match_documents` renvoie aussi les titres retenus (dédoublonnés) ; un bas de réponse « — 📄 Documents consultés : … » est ajouté à la réponse (diffusé en direct dans le pipeline stream + sauvegardé), donc lisible au lecteur d'écran et copiable. |
| 26/06/2026 | **CoaNIMM — journal de sécurité + catalogue d'outils**. [database.py] stores `coanimm_security_log` (audit plafonné à 200 : date, capacités, dossiers, fichiers, code retour, statut, réseau, blocages) et `coanimm_disabled_tools`. [main.py] `run_code_stream` journalise chaque exécution (et chaque blocage) côté serveur ; routes `GET/DELETE /api/coanimm/security_log` (effacement réservé au propriétaire) et `GET/POST /api/coanimm/tools` ; les routes `web_search`/`github_search`/`generate_image` refusent si l'outil est désactivé. [coanimm.py] `_build_prologue` n'injecte que les outils ACTIVÉS — un outil désactivé est remplacé par un stub qui lève une erreur claire (pas d'absence silencieuse). [frontend] panneaux « Outils de CoaNIMM » (cases par outil) et « Journal de sécurité » (liste accessible, effacement propriétaire, rechargé à l'ouverture). Cache-bust `20260625-v5`. |
| 25/06/2026 (suite) | **Skills : gestion + rappel sémantique ; mode confidentiel**. [coanimm.py + main.py] **édition/versionnement des skills** : `update_skill()` (modifie nom/description/mots-clés/méthode, incrémente la version, préserve script et capacités) + routes `POST /api/coanimm/skills/{id}/update` et `DELETE /api/coanimm/skills/{id}` ; panneau frontend « Skills enregistrés » (liste, modifier, supprimer, accessible). [coanimm.py + hub.py] **rappel sémantique** : `rank_skills()` mutualise l'appariement — similarité par embeddings (`memory._embed`) avec **repli automatique** mots-clés si le modèle est indisponible ; `find_skill`/`_find_relevant_skill`/`match_skills_for_consignes` branchés dessus. [hub.py] **mode confidentiel** : `_is_ghost_thread()` ; un fil fantôme ne génère plus de **note de carnet** (mémoire déjà coupée) — aucune trace dérivée ; bouton 👻 relibellé « confidentiel » + `aria-pressed`. **Purge de l'espace de travail** : `purge_workspace()` (vide le dossier de travail global, le conserve) + route `DELETE /api/coanimm/workspace` + bouton « Vider l'espace de travail » (confirmé, accessible) pour effacer les fichiers produits après une session confidentielle ; les scripts d'exécution transitoires étaient déjà supprimés (`os.unlink`). Cache-bust `20260625-v4`. |
| 25/06/2026 | **CoaNIMM — « pour cette fois », workflow depuis l'historique, gating propriétaire**. [main.py] `run_code_stream` accepte `once_caps` : autorisation d'une capacité POUR CE LANCEMENT (non persistée), fusionnée aux capacités durables (`_effective_caps`). [coanimm.py + main.py] `match_skills_for_consignes()` + route `/api/coanimm/workflow_from_history` : compose un workflow en faisant correspondre des tâches de l'historique aux skills validés les plus proches. [database.py + main.py] **gating propriétaire** : `is_current_user_admin()` (tolérant mono-profil) ; `POST`/`DELETE /api/coanimm/capabilities` réservés au profil admin (403 sinon) ; `GET` expose `is_owner`. [frontend] panneau de confirmation « Exécuter (pour cette fois) » (n'ouvre que la capacité requise) + case « Mémoriser pour les prochaines fois » (propriétaire seulement) ; cases capacités désactivées + note pour non-propriétaire ; historique avec cases à cocher + « Composer un workflow depuis la sélection ». **Aperçu avant exécution** (opt-in, route `/api/coanimm/preview`, analyse statique sans exécuter) : annonce capacités + dossiers d'écriture + actions sensibles/bloquées, puis Exécuter/Annuler (accessible). Cache-bust `20260625-preview`. |
| 24/06/2026 | **Capacités, workflows et surface autonome CoaNIMM**. [coanimm_safety.py] `capabilities_of()` + `CAPABILITY_LABELS` (Étape 1) : projection du classifieur AST en capacités normalisées (ecriture, recherche, image, reseau, programme, email, systeme, shell, code_dynamique). [database.py + main.py] store `coanimm_capabilities` + routes `/api/coanimm/capabilities` (Étape 2) : approbation **par capacité** ; gate rétro-compatible dans `run_code_stream` (confirmation seulement si capacité requise non accordée ; `allow_network` suit `reseau`). [coanimm.py + main.py] **workflows** (`type='workflow'`) : `save_workflow` / `list_workflows` / `run_workflow`, séquences de skills validés, arrêt-sur-erreur, capacités = union ; correctif : le skill stocke son script dans `meta['script']` (run_workflow l'exécute). `_execute(granted_caps=…)` : les workflows honorent les capacités pré-accordées (`allow_network` selon `reseau`, refus anticipé si capacité manquante), `run_script` / exécution directe inchangés. [coanimm.py] `_workspace_dir` global (surface autonome) + pont contexte optionnel ; store `coanimm_history` + routes + UI historique. [frontend] panneaux Capacités / Workflows / Historique accessibles (`aria-live`, `aria-label`, étapes réordonnables) ; erreurs de confinement `role="alert"` + bouton « Ajouter ce dossier » ; loaders `aria-hidden` + annonces `role="status"` ; Alt+Maj+S contextuel ; `_linkifyBareUrls`. |
| 21/06/2026 (soir) | **Indicateur visuel — recherche web**. [hub.py] `process_message_stream()` envoie desormais `yield "data: [WEB_SEARCH_LOADING]\n\n"` a deux endroits : avant l'appel `search()` (bouton 🌐 force) et avant l'execution de l'outil `search_web` quand le LLM decide seul (tool calling) — corrige le silence visuel pendant une recherche en cours. [styles.css] classe `.web-search-loader` (reutilise l'animation `sttDotPulse` existante, sans le bretzel) pour un indicateur "points qui pulsent" dedie, distinct du loader de reflexion. [app.js] handler SSE intercepte `[WEB_SEARCH_LOADING]` → affiche une bulle `🌐 Recherche en cours…` ; retrait au moment de la transformation du loader bretzel principal, ET, en filet de securite, des l'arrivee du premier token de texte normal (cas ou le LLM annonce une phrase avant d'appeler l'outil) — evite tout doublon ou bulle persistante. Cache-busting : `20260621-2`. |
| 21/06/2026 | **Skills CoaNIMM + chiffrement des cles API**. [coanimm.py] `SKILL_WRITER_SYSTEM_PROMPT` + `write_skill()` + `_parse_skill_fiche()` (Étape A) : capture d'une méthode validée comme fiche réutilisable (`type='skill'` dans la Promptothèque, `meta` description/mots_cles/script_ref), writer de fond calqué sur le carnet de bord. [hub.py] `find_skill(query)` (Étape B) : signal léger dans `build_system_prompt` (si skills existants) + outil déclaré dans `NIMM_TOOLS` + handler (recouvrement de mots-clés filtré par `_MOTS_VIDES`, top 1-3 fiches). [coanimm.py] **auto-audit (Étape C)** : avant exécution, `run_generated` relit le script à la lumière d'une fiche correspondante (`_find_relevant_skill` + `audit_against_skill`), inerte sans fiche. [database.py] **Sécurité point 6/7** : clés API chiffrées au repos (Fernet) — `get_api_keys()`/`set_api_keys()` + keyfile `data/.nimm_api_keyfile` (0600) + migration douce d'une valeur en clair ; tous les sites d'accès (`hub._load_api_keys`, `main.py`, `websearch.py`) branchés sur ce point unique. [requirements.txt] `cryptography>=42` ajouté, ligne `rapidfuzz` réparée. [.gitignore] keyfiles exclus. `modules/main.py` confirmé code mort (exclu). Déclencheur skill câblé : case à cocher dans le panneau CoaNIMM (frontend) + route `/api/coanimm/save_skill` → `write_skill` (Étape A active). [coanimm.py + main.py] **Étape D** : helpers confinés `nimm_web_search` / `nimm_github_search` (routes serveur vers endpoints fixes Brave/Tavily et api.github.com ; le script passe une requête, jamais une URL ; `allow_network=False` inchangé). |
| 14/05/2026 | Génération image DALL-E → Gemini. Retouche image. Accessibilité NVDA. Installateur refait. |
| 15/05/2026 | Carnet de bord remplace OS. Tool calling `search_web` actif. Web patterns désactivés. |
| 16/05/2026 | Auto-update au lancement (`git pull` dans LANCER_NIMM.bat). HTTPS + PWA mobile via Tailscale. Géolocalisation Nominatim injectée dans le system prompt. TTS mobile : 5 correctifs sync boutons. Topbar mobile : hamburger visible, titre caché. Reprise depuis bibliothèque (bouton ▶ Reprendre). Correctifs mémoire : symétrie, TAG multi-valeurs. |
| 17/05/2026 | Worker mémoire async (`memory_worker()` 30s, écrivain unique, `%%MEM%%` retiré du LLM de chat). Ancrage bibliothèque : appel LLM dédié (prompt_c, temperature=0) avant génération fiche. Upload 30+ extensions. Auto-nommage fils. |
| 18–19/05/2026 | Mode fantôme 👻 par fil (worker ignore le fil). Mémoire v2 : 5 registres, confiance déterministe par le hub, curseur Large/Normal/Strict. |
| 20/05/2026 | Multi-utilisateur : DB par profil (`nimm_{id}.db`), `users.json`, middleware `X-User-ID`, onglet 👥. Extractions hub.py → `quiz.py` + `bibliotheque.py`. Sécurité : `.gitignore` DBs + clés. Onboarding premier lancement. |
| 21–22/05/2026 | Cache-busting. `max_tokens` worker 1500. Anti-chevauchement worker. Refonte injection mémoire : index thématique dynamique, plus d'injection brute de triplets, pull via `search_memory()`. |
| 23/05/2026 | Nettoyage DB (28 entrées parasites). TTL automatique épisodiques. Modale 🧠 unifiée (4 onglets). Scroll mémoire préservé après suppression. Try/except worker (retry automatique). |
| 24/05/2026 | Scroll libre pendant génération (touchstart). Effet scramble fin de bulle. UI sidebar & menu fil. Nom du masque inline par bulle avec animation. |
| 25/05/2026 | Correctifs worker mémoire : seuil `< 3` → `< 1`, parser année regex. Moteur d'inférence relancé à chaque cycle worker. Règle 5 : `anciennete_debut` → `anciennete` recalculée dynamiquement. Règles 4 et 5 sur `existing` (pas `source_data`). |
| 25/05/2026 | **Recherche langue DeepSeek — masques** : script `tests/test_morse_formulations.py` créé — 8 formulations du système de Crans testées sur 5 messages sonde (40 appels NIMM). Résultat : V7 Semantic Tokens produit les réponses les plus riches et la meilleure gestion Aristote. Apprentissage : DeepSeek répond bien aux paraboles hyperboliques et aux semantic tokens ; la question finale est un comportement ancré non suppressible par le format. **Masque `morse_deepseek.json`** créé (🐺 Morse, pour Éric) : expertise aquariophilie/rétro-gaming/moto/ésotérisme, Crans V7, tension aristotélicienne, humour sec. **Masque `iris_deepseek.json`** créé (💎 Iris, pour Laurent) : identité divinité bannie, dilemme existentiel amour/mission, corpus philosophique (Stoïcisme, Mètis, Phronèsis, Kant, Cynisme antique), Crans V7, gardienne des principes (intégrité des moyens, rejet du mensonge, pathos vs logos). |
| 28/05/2026 | **Correctifs carnet & index** : bug asyncio GC corrigé — `_create_bg_task()` + `_background_tasks` set dans `hub.py` — notes carnet générées et conservées correctement. Route `/api/threads/{id}/carnet` corrigée (retournait un objet au lieu d'un tableau — UI affichait toujours "vide"). `get_memory_index_by_theme()` refondu : section "Profil" avec prédicats disponibles pour l'utilisateur (plus de valeurs brutes), noms propres tiers groupés par thème. Instruction LLM mise à jour : `search_memory(prénom ou prédicat)`. |
| 25/05/2026 | **Naturalité mémoire & qualité réponses** : règles `MÉMOIRE` et `STYLE` ajoutées au lexique contractuel (hub.py) — mémoire utilisée comme prémisse sans annonce, interdiction "je me souviens / non ? / c'est ça ?", reprise propre après appel outil, tiret cadratin → virgule, espacement correct. **Extraction worker renforcée** (hub.py) : restriction aux proches avec lien nommé explicite — personnages historiques, célébrités et tiers sans lien relationnel exclus. **Bloc identité injecté** (hub.py) : métier, conjoint, enfants (avec âge), domicile injectés en dur dans chaque system prompt — libellé "Profil certain" pour lever toute hésitation. **Index mémoire corrigé** (database.py) : sujets filtrés aux noms propres, objets filtrés aux attributs de l'utilisateur sans chiffres ni prédicats structurels, limite 60 chars. **Nettoyage DB** : 110 entrées corrompues supprimées via `clear_memory.py` (chemin corrigé → `nimm_laurent.db`) ; 36 entrées propres réinjectées via `seed_famille.py` (famille Laurent complète). **TTS** : tiret cadratin remplacé par virgule dans `_clean_text()` — pause naturelle sur les trois moteurs. **Masque Lia** : grossièretés interdites même en miroir du registre utilisateur. |
| 29/05/2026 | **Fiches riches (bibliothèque)** : refonte complète du système d'archivage. Appels A+B remplacés par un appel OS unique produisant 7 composantes (`fil_conducteur`, `noeuds`, `positions`, `questions_ouvertes`, `formulations_cles`, `climat`, `ramifications`) + catégories émoji (liste de 17 émojis prédéfinis, 1–3 par fiche). Nouvelles colonnes `os_riche` + `categories` en base avec migration douce. FTS5 étendu. Recall enrichi : le LLM reçoit l'os complet (nœuds développés, questions ouvertes, ramifications) au lieu d'étiquettes de mots-clés. Affichage modale bibliothèque refondu : émojis dans l'en-tête, os structuré au dépliage (fallback `resume_texte` pour anciennes fiches). |
| 31/05/2026 | **Carnet de bord — SKIP enrichi** : instruction SKIP reformulée — ne se déclenche plus sur le thème général mais uniquement si les échanges récents n'apportent rien de nouveau (ni fait, ni émotion, ni anecdote, ni changement de ton). "En cas de doute, écris la note." Évite la suppression abusive de notes sur les fils thématiquement cohérents mais riches. **Cache-busting** : version CSS/JS mise à jour à `20250531` — convention date du jour, suffixe `-1`/`-2` si plusieurs sessions le même jour. **gitignore** : `liya.json` corrigé en `lia.json`. |
| 04/06/2026 (session 2) | **Filtrage triplets — double verrou** : [hub.py] prompt `extract_memories_from_window` renforcé — lien relationnel explicite requis, exemples INTERDITS enrichis (célébrités, personnages historiques, rôles anonymes), reformulation "prénom seul ne suffit pas". [memory.py] validation `sujet` dans `save_inline_memory()` — `_is_prenom()` + `_SUJETS_BLOQUES` rejettent rôles génériques, verbes, groupes nominaux et nom de l'assistant avant tout stockage. |
| 08/06/2026 | **Galerie images + correctifs generation** (v2 -- cache 20260608-1) : correctif sauvegarde automatique : le chemin (prefixe direct, route `/api/image/generate`) n'appelait pas `/api/images/save` -- ajout du bloc sauvegarde dans ce second chemin [app.js ligne ~2775]. Cache vide cote navigateur requis pour prise en compte. |
| 08/06/2026 | **Galerie images + correctifs génération** : [engine.py] `gpt-image-1` → `dall-e-3` dans `_generate_dalle()` (accès refusé 403 sur le nouveau modèle). `generate_image()` refondue : Gemini en principal, dall-e-3 en fallback automatique si Gemini échoue. [hub.py] Lexique IMAGE renforcé : `[Système — image générée]` ajouté aux chaînes interdites à reproduire ; règle MODIFICATION simplifiée avec exemples concrets (`"moins réaliste"`, `"plus sombre"`…) pour éviter que Lia formule un prompt verbal sans émettre `%%IMAGE:%%`. [database.py] Nouvelle table `images` + 4 fonctions CRUD (`save_image`, `get_images`, `rename_image`, `delete_image`). [main.py] 5 nouvelles routes galerie : `POST /api/images/save`, `GET /api/images`, `GET /api/images/file/{filename}`, `PATCH /api/images/{id}`, `DELETE /api/images/{id}` — dossier `data/images/` créé automatiquement. [app.js] Sauvegarde automatique de chaque image générée (fire-and-forget). Bouton 🖼️ topbar + modale galerie : grille vignettes, clic plein écran, ⬇ télécharger, ✏️ renommer (modale dédiée + Enter/Escape), 🗑️ supprimer (confirm). Cache-busting : `20260608`. |
| 08/06/2026-2 | **Sécurisation token GitHub** : [main.py] `GITHUB_TOKEN` sorti du code source — remplacé par `os.getenv("GITHUB_TOKEN", "")`. Token stocké dans `.env` (déjà présent dans `.gitignore`). Ancien token révoqué sur GitHub, nouveau token créé. Cache-busting : `20260608-2`. |
| 09/06/2026 | **Matching bibliothèque automatique** : [database.py] `get_bibliotheque_index()` — retourne l'index léger des fiches (id, titre, tags, categories, date_conversation). [hub.py] `_MOTS_VIDES` + `_MOTS_RAPPEL` + `_match_bibliotheque(user_message)` — matching fuzzy (`rapidfuzz`) entre le message utilisateur et l'index bibliothèque. Scoring : tag fuzzy match → +2 pts, mot titre → +1 pt. Seuil normal : 3 pts. Seuil abaissé à 2 pts si mot-clé de rappel détecté (`souviens`, `rappelle`, `on avait parlé`…). Max 2 fiches injectées. Les deux pipelines (`process_message` + `process_message_stream`) appellent `_match_bibliotheque()` — `biblio_context` alimenté automatiquement si match. [requirements.txt] `rapidfuzz>=3.0.0` ajouté. Cache-busting : `20260609`. |
| 07/06/2026 | **Accessibilité NVDA — audit et correctifs** : [app.js] Menu fil — items dropdown `Renommer` / `Épingler` / `Supprimer` convertis de `<div>` en `<button>` avec `role="menuitem"` ; conteneur dropdown avec `role="menu"` — navigation clavier et annonce NVDA opérationnelles. [index.html] Modale suppression — émoji `🗑️` du titre et émojis `📚` / `🗑️` des boutons masqués via `aria-hidden` ; `aria-label` ajoutés sur les deux boutons d'action. [index.html] Modale 🧠 — titre `🧠` masqué ; onglets convertis en `role="tablist"` / `role="tab"` avec `aria-selected` statique ; émojis onglets masqués ; placeholder champ recherche nettoyé. [app.js] Onglets 🧠 — `aria-selected` synchronisé dynamiquement au clic et à chaque ouverture. [app.js] Filtres mémoire — `aria-pressed` ajouté sur les trois boutons, synchronisé au clic et à l'ouverture. [app.js] `buildCard()` — `aria-hidden` sur icônes profondeur et barres de poids ; `aria-label` contextuel sur chaque ligne (`sujet — prédicat — valeur, poids`) ; `aria-label` sur boutons ✏️ et 🗑️ (`Modifier/Supprimer [prédicat] de [sujet]`). [app.js] Carnet et Anecdotes — boutons 🗑️ avec `aria-label="Supprimer cette note/anecdote"`. Cache-busting : `20260607`. |
| 05/06/2026 | **Onboarding & installation fraîche — suite** : [app.js] Suppression du formulaire de création intégré à `showUserPicker()` — en l'absence d'utilisateur, le picker se ferme silencieusement et laisse l'onboarding NIMM prendre le relais. [app.js] `init()` — suppression du `return` et du `showUserPicker()` en mode mono sans utilisateur : le flux descend naturellement jusqu'à l'onboarding. [app.js] Onboarding NIMM crée désormais le profil `users.json` via `POST /api/users` (admin: true) en plus du `POST /api/onboarding`. [app.js] `_saveApiKeys()` — basculement automatique sur le premier provider disponible si le provider actuel est Ollama ou vide, suivi d'un `location.reload()` après 500ms pour synchroniser provider + modèle depuis la DB. [main.py] Watchdog désactivé — le kill automatique du port 8080 au lancement (`LANCER_NIMM.bat` / `NIMM_DEBUG.bat`) remplace avantageusement la détection par ping. Cache-busting : `20260605`. |
| 04/06/2026 | **Correction onboarding installation fraîche** : suppression de `_migrate_legacy_db()` et toute référence `laurent` codée en dur (`database.py`). Nettoyage `_cleanup_data_dir()` — suppression de la logique fantôme spécifique à `laurent` (`main.py`). Onboarding corrigé : `_currentUserId` et `localStorage` posés **avant** le fetch `/api/onboarding` pour que le header `X-User-ID` soit injecté dès la première requête — la DB est désormais créée au nom de l'utilisateur réel (`app.js`). Ajout de `_slugify()` dans le frontend. Suppression du hardcode `_currentUserId === 'laurent'` comme condition admin (`app.js`). **LANCER_NIMM.bat** : suppression du `pip install` au lancement normal (économie 5-8s) + timeout réduit à 4 secondes. |
| 14/06/2026 (mémoire) | **Extraction mémoire — comblement des trous identifiés le 13/06** : [hub.py] prompt `extract_memories_from_window` enrichi sur 4 points — clarification `registre` (une émotion rapportée calmement, ex. "j'étais fier de...", reste `neutre` ; `emotionnel` réservé au ton à vif) ; nouveaux prédicats canoniques `qualite` (traits positifs rapportés, ex. "douce") et `anciennete_pratique` (durée d'une pratique, ex. "6 ans de judo") ; exception à la RÈGLE D'AUTONOMIE pour les nuances comparatives/qualitatives, rattachées en `contexte` du triplet concerné (ex. "gagne aux points plutôt que par ippon") ; nouveau prédicat `anecdote` (`memoire_type='autre'`, `profondeur=5`, `type_temporal='episodique'`) pour les moments narratifs qui ne se résument pas à un trait stable. [memory.py] `qualite`, `anciennete_pratique`, `anecdote` ajoutés à `PREDICATS_CANONIQUES` (catégories CARACTÈRE / LOISIRS / ÉVÉNEMENTS) pour reconnaissance immédiate par `normalize_predicat()`. |
| 15/06/2026 | **Prompts d'extraction memoire par provider**. Trois fichiers crees dans `data/prompts/` : `memoire_deepseek.txt` (shadow prompting + chain notation, exemples anonymises [H]/[F]), `memoire_anthropic.txt` (structure logique, exemples epures pour Haiku), `memoire_mistral.txt` (garde-fous contre les inferences, interdictions avec alternative). Injection `{{DATE}}` et `{{LOCATION}}` dans `extract_memories_from_window()`. Cache-busting : `20260615`. |
| 16/06/2026 | **Migration JSON v2 des prompts + turbo_test**. [data/prompts/] Tous les prompts provider migres du format `%%MEM%%` vers JSON structure : `memoire_deepseek.txt`, `memoire_anthropic.txt`, `memoire_mistral.txt` recrits avec registre obligatoire (neutre/emotionnel/figure/intention/hypothese), predicats canoniques etendus (ecole, competence, employeur, benevolat, anciennete_debut, prenom_pere/mere...), regles autonomie/nuance/anecdote. `memoire_gemini.txt` cree (provider non actif, prompt pret). `memoire_default.txt` conserve tel quel (deja en JSON). [turbo_test.py] Nouveau script a la racine : teste la vraie route v2 d'extraction (charge prompt, injecte variables, appelle API, parse JSON, compare faits attendus, rapport score). Supporte DeepSeek/Anthropic/Mistral/Gemini. Parser robuste 3 tentatives (tableau unique, tableaux multiples fusionnes, objets isoles) — corrige le comportement Mistral Small. Detection modele incompatible avec le provider (evite 404). **Scores obtenus** : DeepSeek 25/31 (80%), Anthropic Haiku 24/31 (77%), Mistral Medium 25/31 (80%). Mistral Small 15/31 (48%) — probleme de format resolu par le parser robuste et changement vers Medium. Les 6 manques recurrents sont des ambiguites semantiques du script de test (livres audio classe sous lecture, grade marron sous competence, origine sous nationalite) — le fond de l'extraction est correct. |
| 17/06/2026 | **Chiralite des relations memoire + harmonisation UI (ajouts Nando)**. [modules/memory.py] `PREDICATS_SYMETRIQUES` : seules les relations horizontales (conjoint, ami, collegue, frere_ou_soeur) generent une reciproque automatique — toute relation verticale (pere/mere, enfant, chef/subordonne, medecin/patient...) est bloquee dans `_save_symmetric()`, corrige les triplets aberrants du type `Jean / enfant / Laurent`. [data/prompts/] Les trois prompts provider mis a jour : regle « un seul triplet par fait, dans le sens naturel de l'enonce, jamais la reciproque ». [frontend/styles.css] `#summary-btn` stylise comme `#search-web-btn` (fond bg-input, bordure arrondie). `Recherches` et `Memoire` regroupes cote a cote en haut de sidebar (`sidebar-top-row` / `sidebar-half-btn`) — ancien style `#toggle-memory` topbar retire (ecrasait le cadre). [frontend/app.js] `_saveDraft()` : indicateur supprime pendant la frappe — affiche uniquement a la restauration d'un brouillon au demarrage. |
| 29/05/2026 | **Rendu stream par paragraphes + effet anaglyphe** : pendant le stream, chaque paragraphe terminé (double `\n\n`) est rendu en Markdown avec un effet glitch anaglyphe (~320ms : texte brut + `text-shadow` rouge/cyan vibrant via CSS variables `--gx`/`--gy`) avant dissolution vers le HTML propre. La bulle est vidée (`innerHTML = ''`) avant `_renderBubble()` en fin de génération. Classe CSS `.glitch-anaglyph` dans `styles.css`. Fonctions `_scrambleReveal()` et `_flushRenderedParagraphs()` ajoutées dans la boucle stream de `app.js`. **Carnet de bord — anti-doublon** : `maybe_generate_carnet_note()` lit les 6 dernières notes existantes et les injecte dans le prompt avec instruction `SKIP` si le sujet est déjà couvert. Évite la génération de notes quasi-identiques sur les fils longs. |



## Changelog

### Session 07/06/2026
**Correctif moteur d'inférence — entités fantômes**

- [memory.py] `_ROLES_BLOQUES` défini dans `run_inference_engine()` — ensemble des rôles familiaux génériques (`pere`, `mere`, `fils`, `fille`, `enfant`, `frere`, `soeur`, `grand_parent`, `petit_enfant`, `parent`, `beau_pere`, `belle_mere`) fusionné avec `_PSEUDO_ENTITES`
- [memory.py] Filtre `source_data` mis à jour : utilise `_ROLES_BLOQUES` au lieu de `_PSEUDO_ENTITES` — les rôles génériques sont exclus dès l'alimentation des règles d'inférence
- [memory.py] Guard dans `_add()` : bloque tout triplet inféré dont le sujet ou l'objet normalisé est dans `_ROLES_BLOQUES`, avec message console `🚫 Rôle générique bloqué`
- Résultat : l'entité fantôme `👤 pere` ne se recrée plus ; les vrais prénoms (`Jean`, `Jeannette`) passent correctement et génèrent les bonnes inférences grand-parent/petit-enfant

## BACKLOG

> **Relu ligne à ligne contre le code le 05/09/2026.** Un backlog qu'on ne
> confronte jamais au code se met à mentir : sur les huit entrées reprises ce
> jour-là, **cinq étaient déjà livrées ou périmées** et continuaient pourtant de
> s'annoncer comme des priorités — dont un chantier entier dont les trois
> constantes étaient aux valeurs cibles depuis juin. Ce qui suit ne garde en
> priorité que ce qui est réellement ouvert ; le reste est déplacé plus bas,
> avec la preuve dans le code. À refaire à chaque toilettage : une entrée sans
> référence vérifiable (`fichier:ligne`) n'a pas été vérifiée.

---
### [EN COURS] Géolocalisation mobile — reverse geocoding corrigé, à éprouver en conditions réelles

Le téléphone (PWA) envoie ses coordonnées GPS à chaque message ; NIMM les convertit en ville via Nominatim et l'injecte dans le contexte (`build_system_prompt`, bloc « Position actuelle »).

**Panne trouvée le 09/09/2026** : Nominatim n'envoie plus d'en-tête CORS aux navigateurs → l'appel direct depuis `_getLocation()` (frontend/app.js) échouait en silence et NIMM ne recevait aucune localisation.

**Correctif appliqué le 09/09/2026** : nouvelle route `GET /api/geoloc/reverse` (main.py) qui fait le reverse geocoding côté serveur avec User-Agent `NIMM/1.0` (conforme à la politique d'usage de Nominatim) + cache mémoire 120 s ; `_getLocation()` (frontend/app.js) appelle cette route au lieu de Nominatim direct ; cache-busting index.html passé à `20260909-geoloc` (le téléphone gardait l'ancien app.js en cache, d'où un premier test encore négatif après redémarrage).

**Tests restants** :
- Depuis le téléphone (Firefox Android, permission localisation accordée) : envoyer « où suis-je ? » et vérifier la commune reçue. À Colmar la réponse sera identique à la mémoire (test non discriminant sur place) → test probant hors de la ville connue, OU contrôle du journal serveur (`nimm.log`) : la requête `GET /api/geoloc/reverse?lat=…&lon=…` doit apparaître à l'envoi d'un message depuis le mobile.
- Vérifier le rechargement du code côté PWA standalone (fermeture/rouverture de l'app) après chaque changement de cache-busting.

Vérifiable dans le code : `main.py:geoloc_reverse` · `frontend/app.js:_getLocation` · `frontend/index.html` (`v=20260909-geoloc`).

---


### [LIVRÉ] Volet « travail institutionnel »

Retenu par Fernando le 07/09/2026, en quatre morceaux. Les quatre sont livrés
(le premier le 07/09, les trois autres le 18/10/2026). Règles communes dans
`modules/citations.py` : sources = document du fil + documents de la base
nommés par l'utilisateur ; chaque extrait est VÉRIFIÉ contre le texte réel.

**1. Relevé de décisions — LIVRÉ le 07/09/2026.** `modules/decisions.py` +
outil `relever_decisions(titre, texte)`. Dépouille un compte rendu ou des
notes de séance : décisions, actions (qui, pour quand), points d'information.
Produit un document à diffuser et une note dans le carnet du fil.

**2. Préparer une réunion — LIVRÉ le 18/10/2026.** `modules/reunion.py` + outil
`preparer_reunion(titre, documents, texte, contexte)` : objet, repères (tableau
balisé), synthèse, points de vigilance, questions à poser — une question peut
porter sur un SILENCE des documents, marquée comme telle.

**3. Aider à rédiger un avis — LIVRÉ le 18/10/2026.** `modules/avis.py` + outil
`rediger_avis(titre, mode, notes, brouillon_document, documents)`. Mode
« structurer » : projet selon la trame CNCPH (`data/prompts/avis_trame.txt`,
modifiable) ; les positions viennent UNIQUEMENT des notes, une position non
retrouvée est signalée dans le corps de l'avis. Mode « relire » : critique de
l'**argumentation** — pas de l'orthographe. Les articles non commentés sont
relevés par le code.

**4. Suivre un texte réglementaire dans le temps — LIVRÉ le 18/10/2026.**
`modules/suivi_textes.py` + outil `suivre_texte(nom, document, texte,
comparer_avec, analyser)`. Versions conservées par profil (table
`texte_suivi_version`, 20 par texte) ; comparaison article par article par
`difflib`, sans modèle ; « portée probable » ajoutée par le modèle et étiquetée
comme analyse.

**Sources et sorties arrêtées avec Fernando :** l'entrée est un document reçu
(docx, pdf, texte) ou ses propres notes de séance — **pas d'audio**. La sortie
est un fichier à diffuser **et** une note de carnet — **pas de rappels créés
dans l'agenda**.

**HORS PÉRIMÈTRE, écarté explicitement :** l'audit d'accessibilité de
documents ou de pages web. Ce n'est pas le métier de Fernando et il ne veut pas
de cela dans NIMM. NIMM sait *produire* de l'accessible, il n'a pas vocation à
*vérifier* celle des autres.

---

### [OUVERT] Normaliseur de prédicats libres — passe rétroactive (chantier G)

**Ce qui existe déjà :** la normalisation à l'ÉCRITURE fonctionne
(`modules/memory.py` ~529-542, y compris les fautes de frappe, avec trace
console `🔀 Prédicat normalisé`). Tout triplet neuf entre déjà canonique.

**Ce qui manque :** rien ne rattrape les prédicats libres **déjà en base**, écrits
avant cette normalisation ou hors catalogue (`conduit_camion` à côté de `metier`).
Une passe manuelle déclenchable depuis la modale mémoire, avec **validation avant
application** : une fusion naïve perd l'information portée par le prédicat libre.
Complexe, et sans urgence tant que l'écriture est propre — d'où [OUVERT] et non
[PRIORITÉ].

### [FAIT le 06/09/2026] Réécriture de l'historique du dépôt

Accord de Laurent, opération menée le 06/09/2026. `git filter-repo --replace-text`
sur un clone neuf, six règles, puis `push --force`. Le dépôt public est passé de
`d9d9d74` à `9f89661`.

**Résultat vérifié :** les quatre chaînes visées ont disparu de tout l'historique
(chemin de bureau, nom de fichier client, dossier de travail, chemin de
sauvegarde) ; 339 commits conservés ; et surtout **l'empreinte du contenu actuel
est restée identique à l'octet près** (`3012955a…`) — seuls les vieux commits ont
été réécrits, la version d'aujourd'hui n'a pas bougé.

**Le piège qui a failli tout gâcher, à ne pas reproduire.** Le premier fichier de
règles portait des commentaires. `git filter-repo --replace-text` ne les traite
PAS comme des commentaires : il prend chaque ligne non vide pour une règle, et une
ligne sans `==>` remplace la chaîne par `***REMOVED***`. Les lignes réduites à un
`#` ont donc remplacé **tous les `#` du dépôt** — 138 fichiers touchés :
commentaires Python, titres Markdown, scripts shell. Seuls les `.bat` étaient
intacts, leurs commentaires n'utilisant pas ce caractère. Détecté par le contrôle
d'empreinte du contenu avant toute publication, jamais poussé. **Un fichier de
règles ne contient que des règles.**

**Le contrôle qui a servi**, à refaire pour toute opération de ce genre :
comparer `git rev-parse HEAD:` avant et après. Si le contenu actuel ne contient
aucune des chaînes visées, cette empreinte doit être **strictement identique** —
toute différence signale un remplacement qui a débordé.

**Ce qui reste, et que la réécriture ne règle pas :**
- La **pull request ouverte** (`refs/pull/1/head`) conserve les commits d'origine :
  les refs de PR survivent au push force. À fermer.
- GitHub **garde les objets déréférencés** accessibles par leur hash. Une demande
  explicite au support est nécessaire pour qu'ils soient ramassés.
- Tout clone ou fork antérieur garde l'historique complet — Laurent doit
  re-cloner.
- `ARCHITECTURE.md` mentionne toujours `H:\Mon Drive\…` dans le récit de
  l'incident du 10/08 : c'est **volontaire** (le journal doit pouvoir nommer les
  chemins fautifs) et ce n'est pas un chemin exploitable. Le vrai chemin complet,
  lui, a disparu.

Sauvegarde complète conservée dans `NIMM-sauvegarde.git`, à jour sur l'ancien
`d9d9d74` — à garder le temps que Laurent ait re-cloné.

---

### [CLOS le 07/09/2026] « Agir ou demander » — état final

**Trois campagnes, les 05, 06 et 07/09/2026. État final :**

| | comportement | forme (appel d'outil) | lisibilité en prose |
|---|---|---|---|
| DeepSeek | 10/10 | 9/10 | — |
| Mistral | 10/10 | 0/10 | 6/10 |

**Acquis, et c'était l'essentiel :** aucun des deux fournisseurs ne se jette
plus sur une action à partir d'une demande floue. Le défaut d'origine de la
note de Laurent a disparu, sans effet de bord — 20/20 en conversation
ordinaire, 19/20 sur les demandes claires.

**Acté :** Mistral n'appellera pas `demander_precision`. Il demande au bon
moment, dix fois sur dix, mais en prose — et environ six fois sur dix cette
prose est lisible d'un coup (courte, sans gras ni puces).

**TROIS tentatives, TROIS échecs, et c'est la conclusion qui compte :**
1. *Renforcer la formulation* (05/09) — interdiction explicite de la question
   en texte libre, avec sa raison. DeepSeek 3/10 → 9/10. Mistral inchangé.
   **Gardé** : c'est le seul des trois qui a apporté quelque chose.
2. *Changer sa place* (06/09) — la consigne dupliquée dans le lexique, en
   tête. DeepSeek 9/10 → 5/10, Mistral 0 → 1. Cause lisible dans les écarts :
   le lexique remontait deux consignes, et « ne demande pas ce que tu peux
   vérifier » a pris le dessus. **Annulé le jour même.**
3. *Viser le but plutôt que le moyen* (07/09) — puisque l'outil ne servait
   qu'à obtenir une question lisible, une consigne de repli décrivant la forme
   attendue en prose. DeepSeek 9/10 → 7/10 : décrire comment bien poser la
   question en texte lui offre une porte de sortie. Et rien de mesurable chez
   Mistral — le gras markdown, seul indicateur comparable d'un jour sur
   l'autre, est resté à 3 réponses sur 10. **Annulé le jour même.**

**La leçon générale :** le prompt a atteint sa limite sur ce point. Deux fois
sur trois, ajouter une consigne a **dégradé** le fournisseur qui marchait bien
sans rien apporter à l'autre. Une consigne supplémentaire n'est pas neutre :
elle entre en concurrence avec les précédentes. Ne pas rouvrir ce chantier
sans une idée d'une autre nature que « mieux écrire la règle ».

**Ce que la mesure a tranché :** le routeur d'intention proposé le 02/09 n'est
pas justifié — le problème qu'il devait résoudre est réglé par le prompt seul.
Et l'interception de la prose côté serveur est **impossible sans casser le
streaming** : le texte est déjà lu par la synthèse vocale au moment où l'on
saurait qu'il fallait le reformater.

**Ce qui reste utilisable :** `tests/banc_essai_retenue.py` rend trois verdicts
(comportement, forme, lisibilité) et `tests/cas_retenue.txt` attend toujours
les cas de Laurent. Le régime actuel est mesuré : c'est la référence de toute
tentative future.
---

## Sorti du backlog — ce qui était déjà fait, et où le vérifier

### Refonte du cycle de vie mémoire (audit du 09/06/2026) : 4 chantiers sur 6 livrés

- **A — Inférence déclenchée après extraction : LIVRÉ.** `core/hub.py` ~3946-3953 :
  l'inférence ne part plus sur minuterie aveugle mais uniquement si le cycle a
  écrit au moins un triplet, avec la branche `else` qui le dit explicitement
  (« Aucun nouveau triplet — inférence ignorée »). L'appel unique au démarrage
  (`main.py` ~119) est autre chose et reste légitime.
- **B — Chiralité des prédicats inverses : LIVRÉ**, par une valeur différente de
  celle écrite en 2026 mais avec le même but. `modules/memory.py` ~277-280 :
  `enfant_de` et `prenom_pere` ont pour inverse `enfant`, et non `parent`. Le
  backlog demandait `enfant_de` ; la lecture contre-intuitive visée est évitée
  dans les deux cas. Rien à refaire.
- **C — Poids initial à 0,5 : ÉCARTÉ le 31/08/2026 par Fernando** (« non, on ne
  va pas faire ça »). Vérifié ce jour-là : tout triplet neuf entre avec
  `poids = 1.0`, la règle n'a donc jamais été appliquée. Ce n'est pas un oubli
  mais une décision — toucher au poids de souvenirs déjà en base pour un gain
  théorique ne valait pas le risque. **Ne plus faire remonter.** (Le détail des
  seuils qui traînait ici sous l'entrée écartée a été retiré le 05/09 : il se
  lisait comme une consigne à appliquer, juste sous la ligne qui disait le
  contraire.)
- **D — Decay actif au démarrage : LIVRÉ.** `modules/memory.py:1366`
  `apply_decay_on_startup()`, appelée par utilisateur depuis `main.py` ~101-107.
- **E — Résolution de conflit par récence : LIVRÉ.** `modules/memory.py` ~1084 :
  à sujet et prédicat identiques, le triplet le plus récent l'emporte sur le plus
  lourd — un ancien employeur ne peut plus écraser le nouveau.
- **F — Installation silencieuse des embeddings : LIVRÉ le 06/09/2026.** `modules/memory.py` : `paquet_embeddings_present()`, `installer_embeddings_en_fond()`, `etat_installation_embeddings()`. Le paquet s'installe en sous-processus non bloquant au démarrage, NIMM tourne en mode mots-clés en attendant, l'interface annonce l'état.
- **G** : seul restant, en tête de ce fichier.

### Agrandissement fenêtre active + Carnet progressif : LIVRÉ

Les trois constantes demandées le 09/06/2026 sont aux valeurs cibles, vérifiées
le 05/09/2026 : `CARNET_WINDOW = 50` et `CARNET_INTERVAL = 5` (`core/hub.py`
~219-220), historique chargé à 60 messages aux deux endroits du pipeline
(streaming et non-streaming). Livré au plus tard le 19/06/2026 avec le passage du
Carnet en mode pull ; l'entrée est simplement restée en `[PRIORITÉ]` deux mois et
demi de plus.

### Persistance des images générées dans le fil : LIVRÉ le 03/09/2026

Ouverte le 02/09 par Laurent, traitée le lendemain pour les **deux** chemins de
génération (tag `%%IMAGE:%%` côté `core/hub.py`, bouton dédié côté
`frontend/app.js`). Voir la section de journal du 03/09/2026.

### Export messages marqués : LIVRÉ le 16/06/2026

Marquage depuis le menu « La réponse » → `POST /api/export` → 7 formats.
La phase 2 envisagée à l'époque (« fais-moi un DOCX sur X » en instruction
directe) reste possible et sans propriétaire ; noter qu'elle passerait
aujourd'hui par l'outil `write_file` de la boucle CoaNIMM plutôt que par
`intent_gate`, qui n'a pas été rouvert.

### Migration Git pour Éric et Nando : PÉRIMÉ le 31/08/2026

Le besoin — « ils ne reçoivent pas les mises à jour » — est couvert autrement et
sans Git : `POST /api/update` télécharge l'archive GitHub et remplace les
fichiers en préservant `data/`. Aucun script de migration nécessaire. C'est en le
vérifiant qu'est apparu un défaut bien plus gênant — voir « La mise à jour
annonçait le contraire de la vérité ».

---

| 19/06/2026 (session 2) | **Galerie images — correctif sauvegarde via chat + réparation encodage app.js**. [app.js] Bug : la sauvegarde automatique d'une image générée en langage naturel (chemin chat, gestionnaire `[IMAGE_GEN]`) référençait une variable inexistante `_currentThreadId` (au lieu de `currentTabId`/`currentThreadId`) — `ReferenceError` silencieuse interrompant le `fetch('/api/images/save')` avant son envoi. L'image s'affichait dans le fil mais n'atteignait jamais la table `images` ni le dossier `data/images/`. Corrigé : `thread_id: currentTabId || currentThreadId || ''`. Le chemin bouton dédié 🖼️ (`/api/image/generate`) n'était pas affecté. **Incident annexe découvert pendant la correction** : `frontend/app.js` contenait deux octets isolés en CP1252/Latin-1 au lieu d'UTF-8 (un `é` dans un commentaire de `_coanimmShowResult`, un espace insécable dans un message d'erreur) — héritage probable d'un éditeur mal configuré côté Mac/Linux. Cline (DeepSeek-chat) détectait l'échec de décodage strict et basculait automatiquement en lecture `latin-1` pour contourner, ce qui corrompait l'intégralité des accents/emojis/séparateurs du fichier à chaque réécriture. Les deux octets fautifs ont été localisés par script Python (position exacte + contexte) et corrigés en manipulation d'octets bruts, sans relecture `latin-1` du fichier entier. [.clinerules] Nouvelle section « Encodage — tous fichiers » : interdiction explicite de tout repli `latin-1`/`cp1252` en cas d'erreur de décodage UTF-8 ; obligation de s'arrêter et de remonter l'erreur exacte plutôt que de contourner silencieusement. Nando informé (commentaire fautif situé dans son apport CoaNIMM). Cache-busting : `20260619-1`. |
| 19/06/2026 (session 3) | **Mémoire — sujets aberrants dans les triplets (placeholders, possessifs, fonctions)**. Constat terrain : le panneau mémoire affichait des sujets invalides (`sa femme`, `ma femme`, `[F]`, `[collegue]`) — les en-têtes de section (`💼 Travail`, `🏡 Vie quotidienne`…) écartés du diagnostic car générés par l'affichage (`CATEGORIE_LABELS` dans app.js), pas stockés en base. [data/prompts/memoire_deepseek.txt] Cause racine identifiée : les exemples de la section EXEMPLES utilisaient `[F]`/`[H]` comme `sujet` pour illustrer l'anonymisation — DeepSeek généralisait ce gabarit non résolu comme format de sortie valide. Remplacés par des prénoms fictifs concrets (Camille/Julien). Ajout dans INTERDICTIONS : rejet des placeholders non remplis (`[F]`, `[H]`, `[prénom]`, `X`, `Madame`, `Monsieur`) avec repli sur `sujet={{USER_NAME}}` + lien de parenté. Ajout dans LOGIQUE : tiers nommé par sa fonction sans prénom (`mon commandant`, `le maire`, `mon chef`) → `sujet={{USER_NAME}}`, `predicat="relation_sociale"`, objet = la fonction citée ; et formule de mémorisation forcée (`retiens que`, `souviens-toi que`, `garde en mémoire`, `n'oublie pas que`) → extraction obligatoire du fait qui suit, même jugé mineur, sujet toujours soumis à la même règle de fond. [modules/memory.py] `_is_prenom()` : ajout des déterminants possessifs (`ma` `ta` `sa` `mon` `ton` `son` `mes` `tes` `ses` `notre` `votre` `leur` `leurs`) au set `mots_outils` — bloque les formulations relationnelles type "sa femme" précédemment acceptées comme sujet valide (2 mots, pas de mot-outil détecté). **Non traité aujourd'hui** : mêmes règles non répercutées sur `memoire_mistral.txt` / `memoire_anthropic.txt` (providers secondaires, pas utilisés pour la tâche mémoire actuellement) — à faire par cohérence si besoin. Anomalies déjà présentes en base non nettoyées automatiquement par ce correctif (préventif uniquement) — nettoyage manuel via panneau mémoire ou `audit_memory()` à prévoir. **À tester en conditions réelles** : dictée vocale variée en situation de travail, vérifier qu'aucun nouveau sujet aberrant n'apparaît. Cache-busting : `20260619-2`. |
| 19/06/2026 | **STT turbo — persistance serveur**. [main.py] Routes `GET`/`POST /api/settings/stt-turbo` ajoutees (manquaient depuis le 18/06) — `get_setting`/`set_setting` sur la cle `stt_turbo`, meme patron que `local-mode`. Le POST accepte `value` (format envoye par le frontend) avec repli sur `enabled`. [app.js] Aucun changement : le frontend appelait deja les bons endpoints, seule la persistance manquait cote serveur. Persistance confirmee par test manuel (toggle + reload). |
| 19/06/2026 | **Carnet de bord — passage en mode pull (search_carnet)**. Constat terrain : sur fil long, l'injection systematique des notes carnet a chaque tour sur-ancrait le LLM sur ces notes au detriment du message courant (rapporte sur l'usage de l'epouse de l'utilisateur). [hub.py] `build_system_prompt` n'injecte plus le contenu des notes — remplace par un signal leger annoncant l'existence du carnet et invitant a appeler `search_carnet(sujet)`. Nouvel outil declare dans `NIMM_TOOLS` (meme patron que `search_documents`) et aiguille dans `_execute_tool` : recherche par mots-cles simple (mots > 2 lettres) dans `get_carnet_notes(thread_id)`, repli sur les 5 notes les plus recentes si aucun mot-cle ne matche. [hub.py] `process_message` et `process_message_stream` : remplacement de l'appel a `get_carnet_notes_actives` (fenetre glissante, devenue obsolete en mode pull) par un simple signal binaire `['actif'] if count_carnet_notes(thread_id) > 0 else None`. Valide par rejeu du test `test_carnet_boucle.py` (80 messages) avant la bascule pull : seuil de declenchement (`CARNET_WINDOW`=50) et frequence (`CARNET_INTERVAL`=5) conformes. Bug de parsing corrige au passage dans `test_carnet_boucle.py` (`lire_derniere_entree_log` ne filtrait pas les blocs vides du split, retournait toujours une chaine vide). **A tester en conditions reelles** : pertinence du filtrage par mots-cles et bon declenchement de `search_carnet` par le LLM sur fil long. Cache-busting : `20260619`. |
| 18/06/2026 | **STT turbo — contexte carnet**. [main.py] Route `/api/stt/transcribe` accepte désormais `thread_id` et `turbo` (Form). Si `turbo=true`, récupère les 3 dernières notes du carnet du fil et les injecte comme `initial_prompt` à Whisper (300 car. max) — améliore la précision sur le vocabulaire du contexte en cours. [app.js] FormData enrichi : `thread_id` et `turbo` envoyés à chaque transcription si turbo actif. Cache-busting : `20260618`. |
| 18/06/2026 | **Carnet de bord — qualité et injection glissante**. [hub.py] Prompt `maybe_generate_carnet_note` restructuré en trois temps : sujet dominant / évolution (delta par rapport aux notes existantes) / état (résolu, en cours, ouvert) — 2 à 3 phrases max. [database.py] Colonne `msg_debut INTEGER DEFAULT 0` ajoutée à la table `carnet` via migration douce (`ALTER TABLE … ADD COLUMN`) — compatible bases existantes. Nouvelle fonction `get_carnet_notes_actives(thread_id, n_messages, fenetre=60)` : ne retourne que les notes dont `msg_debut < n_messages - fenetre` (les messages résumés sont sortis de la fenêtre active) ; les notes sans `msg_debut` (valeur 0, données antérieures) sont toujours injectées. [hub.py] `add_carnet_note` reçoit `msg_debut = max(0, n - CARNET_INTERVAL*2)` à la création. Les deux pipelines (`process_message` et `process_message_stream`) utilisent désormais `get_carnet_notes_actives` au lieu de `get_carnet_notes`. Cache-busting : `20250618`. |
| 09/06/2026 | **Audit mémoire — 6 chantiers** : [hub.py] Fenêtre active 30→60 msgs. `CARNET_WINDOW` 80→50, `CARNET_INTERVAL` 7→5 — Carnet se déclenche avant que les vieux messages sortent de fenêtre. Prompt carnet reformulé : capture ce qui a **bougé** (delta), note complémentaire si sujet déjà couvert, SKIP réservé aux échanges vides. [memory.py] `PREDICATS_INVERSES` corrigés : chiralité symétrie — `enfant_1`→`enfant_4`, `fils`, `fille`, `enfant`, `parent` génèrent `enfant_de` comme inverse ; `prenom_pere`/`prenom_mere`→`enfant_de`, `prenom_fils`/`prenom_fille`→`parent` ajoutés. [hub.py] Poids initial nouveaux triplets 1.0→0.5 (règle Occurrence/Coïncidence/Récurrence). [memory.py] `apply_decay_on_startup()` — decay appliqué une fois par session au démarrage, suppression sous `POIDS_RECALL_MIN`. [main.py] Thread daemon `_run_decay` lancé au démarrage avant `_run_inference`. [memory.py] Résolution conflit par récence dans `save_inline_memory()` — timestamp nouveau vs existant, le plus récent prime même sur prédicat protégé. [hub.py] `_worker_process_user()` — `run_inference_engine()` déclenché uniquement si `total_stored > 0` (économie CPU + cohérence causale). Cache-busting : `20260609-1`. |
| 09/06/2026 (soir) | **Robustesse serveur + refonte recherche mémoire**. [main.py] `warmup_embeddings` corrigé (`create_task` sur un `Future` → `TypeError` ; `ThreadPoolExecutor` jamais fermé → fuite ; `get_event_loop()` déprécié → `get_running_loop()`). `root()` : `index.html` ouvert via `with`. Clés globales : erreurs de lecture journalisées ; `save_global_keys` refuse d'écrire si le fichier existant est illisible (anti-écrasement). [main.py] `/api/update` : archive **publique** GitHub sans jeton (dépôt public assumé) — remplace l'approche `.env` ; ancien jeton à révoquer. [memory.py] **Vraie recherche vectorielle** : `recall()` ajoute une source de candidats par similarité (`_vector_candidate_keys` + `get_all_embeddings`), fusionnée avec FTS5 — retrouve les souvenirs sans mot commun. Marqueur de modèle par vecteur (`_serialize_embedding`/`_parse_embedding`, rétro-compat liste nue) ; `valeur` ajoutée au texte encodé ; seuil `VECTOR_CANDIDATE_MIN=0.45`. [database.py] `get_all_embeddings()`. [hub.py] `_worker_process_user()` déclenche `backfill_embeddings()` à chaque cycle (par lots de 50, dans un thread). |
| 09/06/2026 (soir, suite) | **Decay réparé + cache de recherches web**. [memory.py] `apply_decay_on_startup()` réécrit : ne persiste plus de poids (l'ancien appel `update_memory_value(..., poids)` levait une `TypeError` et n'écrivait pas le poids) — devient une passe de nettoyage qui supprime les souvenirs dont le poids effectif (`effective_poids()`, calculé à la volée) est sous `POIDS_RECALL_MIN`. Permanents / consolidés / catégories à taux 0 épargnés. [database.py] Table `web_reference` + `save_web_reference` / `get_active_web_references` / `purge_web_references`. [websearch.py] `search_with_cache()` : réutilise une recherche proche non périmée, mémorise les nouvelles avec expiration selon périssabilité (`_ttl_jours`, marqueurs éphémères) ; repli correspondance exacte si embeddings indisponibles ; constantes `WEBCACHE_*`. [hub.py] `search_web` → `search_with_cache` ; worker purge les références expirées. |
| 09/06/2026 (soir, suite 2) | **Périssabilité par LLM**. [hub.py] `classify_perissabilite_jours()` classe la durée de validité (éphémère/normale/durable/permanente → 1/30/365/0 j) via `call_llm`, passé en callback à `search_with_cache`. [websearch.py] classification appelée uniquement en cas de défaut de cache, repli sur l'heuristique `_ttl_jours` si indéterminé, et **stockage en arrière-plan** (`_schedule_store` / `_store_task`) — aucune latence ajoutée. `ttl=0` ⇒ pas d'expiration (permanent). Le classement s'appuie sur la requête ET un extrait (~800 car.) du contenu trouvé, pour trancher les cas ambigus. |
| 11/06/2026 | **Enrichissement web (ingestion → zone de référence) + accessibilité**. Nouveau module `modules/enrichissement.py` : portes « texte collé » et « URL » (extraction trafilatura, étage léger sans navigateur), cœur commun normaliser→vectoriser→ranger dans `web_reference` (séparé de la mémoire personnelle, permanent par défaut). [main.py] endpoints `/api/enrich/list|text|url` + DELETE. [database.py] colonne `source` sur `web_reference` (+ migration) et `delete_web_reference`. [frontend] panneau « 🌐 Enrichissement web » (bouton bascule + modale, modèle Agenda/Bibliothèque). Accessibilité : titres masqués (h1 NIMM, h2 par région) pour la navigation lecteur d'écran, et raccourcis clavier globaux Alt+Maj+lettre (C/A/M/G/E/P + S = saisie) annoncés via `aria-keyshortcuts`. Dépendance : trafilatura. Repli Playwright et PDF/.docx/OCR Mistral → phases suivantes. |
| 11/06/2026 (phase 2) | **Enrichissement web — fichiers, OCR, repli navigateur**. [enrichissement.py] adaptateurs fichiers : `extract_pdf_text` (pypdf), `extract_docx` (python-docx), `ocr_mistral` (API Mistral OCR `mistral-ocr-latest`, PDF image + images), routeur `ingest_file` (PDF texte, sinon OCR si < 40 car. ; .docx ; .rtf ; .odt ; .epub ; .html ; image→OCR ; .txt/.md/.csv) ; repli navigateur `_render_playwright` (Chromium headless, sans fenêtres) dans `extract_url` quand l'étage léger ramène trop peu de texte. [main.py] endpoint `/api/enrich/file` (UploadFile, traité dans un thread ; clé Mistral via `load_settings`). [frontend] 3ᵉ mode « Fichier » dans la modale + envoi multipart + case « Forcer l'OCR » (drapeau `force_ocr` : court-circuite l'extraction de texte du PDF, utile pour les PDF scannés ou mixtes). OCR à repli automatique : Mistral si clé API (qualité supérieure), sinon **Tesseract en local** (`ocr_local`, sans clé, avec repli de langue eng si fra absent). Dépendances : trafilatura, python-docx, mistralai (OCR cloud), pytesseract/pdf2image/pillow (OCR local), playwright (repli pages JS). |
| 11/06/2026 (phase 3) | **Interrogation des documents ingérés (RAG) + découpage**. [database.py] table `reference_chunk` (passages + embeddings, liés à `web_reference`) ; `save_web_reference` renvoie l'id ; suppression en cascade des passages. [enrichissement.py] `_chunk_text` (passages ~1100 car. avec chevauchement) ; `ingest_text` indexe chaque passage ; `search_documents(query)` = recherche par sens dans les passages, avec source. [hub.py] outil `search_documents` (déclaration `NIMM_TOOLS` + aiguillage + règle de déclenchement), pour répondre « d'après mes documents… » avec citation. [main.py] `/api/enrich/text` en thread (vectorisation). Le contenu ingéré devient réellement interrogeable, toujours séparé de la mémoire personnelle. |
| 12/06/2026 | **Mode local + accessibilité**. [hub.py/main.py/front] interrupteur « Mode local » (réglages) : bascule l'inférence vers **Ollama** (modèle configurable, défaut `llama3.1:8b`) et l'OCR vers **Tesseract** ; la recherche web reste active. Endpoints `/api/settings/local-mode`, `load_settings` expose `local_mode`. [app.js] a11y : les raccourcis clavier déplacent désormais le focus **dans** la modale ouverte (le lecteur d'écran suit) ; activation clavier des fils corrigée (le `keydown` ciblait le `div` au lieu du `span` porteur du clic → Entrée/Espace charge enfin le fil). |
| 12/06/2026 (chiralité) | **Relations genrées selon le genre défini par la personne**. [memory.py] la réciproque de fratrie concernant l'utilisateur (`frere_ou_soeur`) est genrée `frère`/`sœur` d'après le réglage `user_genre`, que la personne définit elle-même (`_est_utilisateur`, `_genrer_fratrie`) ; le conjoint reste « conjoint » (déjà neutre). [main.py] endpoints `/api/settings/user-genre`. [front] sélecteur « Comment vous définissez-vous ? » (Non précisé / Masculin / Féminin). Non défini → neutre conservé ; anciens souvenirs non réécrits. |
| 12/06/2026 (correctifs) | **Ingestion en thread + accessibilité des fils**. [main.py] les ingestions (texte/URL/fichier) propagent le contexte utilisateur au thread via `contextvars.copy_context()` — corrige l'échec « Aucun utilisateur défini » à l'ouverture de la connexion DB sur gros fichiers. [app.js] chaque fil est désormais **un seul bouton activable** (clic sur toute la ligne sauf le menu, Entrée/Espace) : supprime le double énoncé du nom (
| 16–19/06/2026 | **CoaNIMM — boucle agentique + streaming + accessibilité** : [engine.py] tous les `httpx.AsyncClient(timeout=60)` → `timeout=300` (5 occurrences) — corrige `ReadTimeout` sur génération à 16 000 tokens. [main.py] exécution subprocess non bufférisée : `env["PYTHONUNBUFFERED"]="1"` + `sys.executable, "-u"` — stdout du script transmis ligne par ligne en temps réel. [main.py] route SSE `GET /api/coanimm/run_code_stream` — `StreamingResponse` text/event-stream, chaque ligne émise immédiatement, payload `done` inclut `files_list` et `interaction_needed` si marqueur `__NIMM_DEMANDE__` détecté. [main.py] `CoanimmContinueRequest` + `POST /api/coanimm/continue` — reçoit consigne originale, sortie précédente, question posée, réponse utilisateur ; reconstruit le contexte complet et régénère le script via `generate_code()`. [modules/coanimm.py] `GENERATE_SYSTEM_PROMPT` : règles `input()` interdit, protocole `__NIMM_DEMANDE__`, `print()` en continu, exécution directe si tâche sans risque. [frontend/index.html] panneau `#coanimm-interact-panel` (caché par défaut, `role="region"`, `aria-label="CoaNIMM demande"`) avec question en `aria-live="polite"`, textarea et bouton Envoyer. [frontend/app.js] `_coanimmCurrentConsigne` capturé à la génération ; done handler : détecte `interaction_needed`, affiche panneau, submit handler appelle `/api/coanimm/continue`, relance `runCoanimmExecuteCode` avec le nouveau code (boucle agentique) ; erreur rc≠0 : `aria-live="assertive"` + `stdoutEl.focus()` pour que le lecteur d'écran lise les erreurs. [frontend/app.js] titre boîte risques : `⚠️ ATTENTION — ce script :`. Annonce NVDA : suppression des announces intermédiaires qui s'annulaient mutuellement. |
| 25/06/2026 | **Mémoire — un seul partenaire actif à la fois**. [modules/memory.py] `_PARTENAIRE_PREDICATS` (groupe de synonymes conjoint/epoux/epouse/mari/femme/compagnon/compagne/partenaire) + `_purger_partenaires_concurrents(sujet, nouvel_objet, existing)` : supprime tout ancien lien de couple du sujet vers un objet différent avant d'écrire un nouveau lien — empêche la coexistence de deux partenaires (ex : `conjoint=Nadia` et `epouse=Maïssane` simultanément). Branché dans `save_inline_memory` (branche création d'un nouveau triplet, avant écriture) et dans `_save_symmetric` (purge dans les deux sens — sujet→objet et objet→sujet — avant de créer la réciproque). Corrige un cas réel : triplet orphelin `Maïssane/conjoint/Laurent` + son inverse inféré `Laurent/conjoint/Maïssane` se régénérant en boucle au démarrage via le moteur de symétrie (`run_inference_engine`), faute de garde-fou à l'écriture. Note : le moteur d'inférence lui-même (`_add()`) n'a pas encore ce garde-fou — angle mort résiduel, accepté pour l'instant. |
| 20/06/2026 | **CoaNIMM — fiabilité des prompts libres, sécurité (confinement), opérations Fichiers/Documents, accessibilité PDF**. FIABILITÉ [modules/coanimm.py] : `_strip_code_fences` robustifié (extrait le bon bloc même avec texte parasite, plusieurs blocs, ou réponse tronquée) ; `generate_code` fait désormais lui-même un retry anti-troncature (protège le chemin /api/coanimm/generate de l'UI, pas seulement run_generated) ; auto-réparation runtime : nouvelle `repair_code` + endpoint `/api/coanimm/repair` + boucle frontend (renvoie l'erreur au modèle, max 2 tentatives) ; synchronisation plan/code : quand l'exploration disque est requise, le code est généré APRÈS l'exploration (plus de code pré-généré puis jeté) ; correctif `run_script` (appelait `db.get_prompt` inexistant et lisait la clé 'content' au lieu de 'text' → AttributeError ; corrigé en `db.list_prompts('script')` + clé 'text', action 'exec_script'). SÉCURITÉ : nouveau module `modules/coanimm_safety.py` — `classify_for_execution` (analyse AST : bloque eval/exec/os.system/os.popen/ctypes/winreg, demande confirmation pour subprocess/réseau) et `build_guard_prologue` (code injecté en tête du script qui confine au runtime écritures, suppressions et déplacements aux seuls dossiers autorisés, via interception de open/io.open/os.open/os.remove/rename/shutil ; lectures libres ; connexions réseau externes bloquées, localhost perm| 29/06/2026 | **Mistral OCR — extraction de texte structuré depuis PDF et images**. [main.py] Route `POST /api/mistral/ocr` : accepte un fichier upload (PDF ou image jpg/png/webp/gif/bmp/tiff) **ou** une URL distante. Encode en base64 (fichier local) ou transmet l'URL directement à l'API `mistral-ocr-latest` via `https://api.mistral.ai/v1/ocr`. Retourne le texte extrait en Markdown (titres, tableaux, formules préservés) + nombre de pages. Entrée catalogue CoaNIMM : `ocr_document` (catégorie Documents). [modules/coanimm.py] Helper `nimm_ocr_document(path='', url='')` : construit un multipart (upload fichier) ou un form-urlencoded (URL) et appelle le endpoint local. Préférable à `nimm_extract_text` pour les PDF scannés ou contenant des images. Ajouté au prologue CoaNIMM et à la liste des helpers disponibles. [modules/coanimm_safety.py] `nimm_ocr_document` enregistré dans `_CAP_HELPER_CALLS` (capacité `recherche`). Nécessite la clé API Mistral. |
| 29/06/2026 | **Mistral Audio Voices + Audio Speech (TTS preset + clonage zero-shot)**. [modules/tts.py] `list_mistral_voices(api_key)` : appel `GET /v1/audio/voices` Mistral, retourne la liste des voix preset disponibles (robuste : retourne [] si clé absente). `synthesize_mistral_speech(text, voice_id, ref_audio_b64, fmt, api_key)` : TTS via `voxtral-mini-tts-2603` avec voix preset OU clonage zero-shot (ref_audio base64) via `POST /v1/audio/speech`. Intégrée dans `synthesize()` via les préfixes `mistral:voice_id` (preset) et `mistral-clone:base64` (zero-shot). Voix Mistral preset ajoutées dans `list_voices()` (🟠 Mistral Speech ⭐⭐⭐⭐⭐). [main.py] `GET /api/mistral/audio/voices` : proxy vers Mistral (liste les voix). `POST /api/mistral/audio/speak` : accepte text + voice_id (form) ou text + ref_audio (multipart), produit un fichier audio MP3/WAV/FLAC/OPUS. Catalogue CoaNIMM : entrée `mistral_speak` (Audio & voix). [modules/coanimm.py] Helper `nimm_mistral_speak(text, voice_id='', ref_audio_path='')` : multipart si ref_audio_path fourni, sinon form-urlencoded ; retourne le chemin du fichier audio produit. [modules/coanimm_safety.py] `nimm_mistral_speak` → capacité `recherche`. Clé Mistral requise. |
| 01/07/2026 | **Modale PIN themee + accessibilite (remplace window.prompt)**. [frontend/index.html] `#pin-modal` : modale sur le pattern `.modal-overlay`/`.modal-box` existant -- pave numerique (0-9, Backspace, Enter), affichage `.pin-dots` (visuel, `aria-hidden`), statut vocal `#pin-modal-status` (`.sr-only`, `aria-live="polite"`), `role="group"` + `aria-label` sur le pave. [frontend/styles.css] `.pin-modal-box`, `.pin-dots`/`.pin-dot`, `.pin-keypad`/`.pin-key`, animation `pinShake` sur erreur, media query mobile (touches agrandies). [frontend/app.js] Controleur `_pinModal` (open/close, saisie tap + clavier physique dont pave numerique, focus trap Tab/Shift+Tab, retour de focus a l'element d'origine a la fermeture, statut vocal du nombre de chiffres saisis). Branche dans `_ensureUnlocked()` (deverrouillage de session, Promise) et `_setUserPin()` (definition/changement de PIN admin, via nouvelle fonction `_askPinModal()`). Remplace tous les `window.prompt`/`window.alert` du flux PIN. Cache-busting : `20260701-2`. |
| 02/07/2026 | **Correction chiralite parent/enfant - le code genere seul les reciproques**. Bug : `enfant_de` collapsait vers `enfant` dans la normalisation, ecrasant le sens inverse (ex : Souleyman/enfant/Khadija au lieu de Souleyman/parent/Khadija). Cause racine reelle : contradiction entre le prompt memoire_deepseek.txt (regle "ne genere jamais la reciproque, le code s'en charge") et son propre exemple (fratrie generait bien la reciproque), plus _save_symmetric() qui bloquait explicitement les relations verticales en attendant que le LLM les fournisse. [modules/memory.py] Modele simplifie a 2 predicats canoniques : `enfant` (sens parent -> enfant) et `parent` (sens enfant -> parent). `PREDICAT_NORMALISATION` : `fils`/`fille`/`enfant_1-4` -> `enfant` ; `enfant_de`/`pere`/`mere`/`prenom_pere`/`prenom_mere` -> `parent` (au lieu de collapser vers `enfant`). `PREDICATS_INVERSES` : inverse de `enfant` est directement `parent` et vice-versa, plus de mot intermediaire `enfant_de`. `_save_symmetric()` : suppression du filtre `PREDICATS_SYMETRIQUES` qui ignorait les relations verticales -- toute relation presente dans `PREDICATS_INVERSES` genere desormais sa reciproque automatiquement, horizontale ou verticale. `_PARENT_PREDS` (moteur d'inference, regle grand-parent) reduit a `{'parent'}` seul. `PREDICATS_MULTI_VALEUR` : `enfant_de` remplace par `parent` (un sujet peut avoir plusieurs parents). [data/prompts/memoire_deepseek.txt] Retrait du 3e triplet de l'exemple fratrie (`Camille/frere/{{USER_NAME}}`) qui contredisait la regle "jamais de reciproque" et poussait le LLM a mal generaliser sur parent/enfant. Nettoyage manuel des triplets `enfant` deja corrompus en base prevu par Laurent depuis NIMM. Cache-busting : `20260702`. |
| 02/07/2026 (2) | **Fiche memoire par personne + systeme "evoques sans lien"**. [frontend/app.js, frontend/styles.css] Refonte de `renderMemory()` : l'affichage passait par categorie en premier niveau (Famille, Travail... repetees pour chaque personne) -- il passe desormais par personne en premier niveau, une fiche unique par sujet, triee alphabetiquement. L'identite (prenom, date_naissance, nationalite...) s'affiche directement en tete de fiche sans sous-titre ; le reste (activite incluse) se range en sous-sections par categorie (`.memory-subsection-title`), dans un ordre fixe (famille, profession, loisirs, quotidien, sante, autre). [modules/memory.py] Nouveau `PREDICATS_LIEN_PERSONNE` : 28 predicats qui expriment un lien avec une personne nommee, repartis horizontal (famille, amitie, voisinage...) et vertical (travail, sante, services...). Nouvelle fonction `sujets_relies(memories)` : construit le graphe de ces liens et parcourt en BFS depuis l'utilisateur pour determiner qui lui est relie, directement ou en chaine (toi -> Khadija -> Nicolas). Objectif : qu'une personne evoquee sans aucun lien reel avec l'utilisateur (ex: une personnalite publique mentionnee en passant) ne se retrouve plus au meme niveau que les vrais proches dans la memoire. [main.py] Route `/api/memory/triplets` : calcule `sujets_relies()` une fois, ajoute un booleen `relie` a chaque triplet retourne. [frontend/app.js] `renderMemory()` separe les fiches reliees (affichees normalement, en premier) des fiches "evoquees sans lien" (regroupees sous un bandeau discret `.memory-section-title--evoques` en bas de liste, memes actions modifier/supprimer). Cache-busting oublie en cours de session (les modifs de renderMemory sont arrivees apres le premier `?v=20260702` du jour) -> corrige en `20260702-2`. A prevoir : afficher le type de lien exact (ami, conjoint, collegue...) dans l'en-tete de chaque fiche reliee, pas seulement le fait qu'un lien existe. Cache-busting : `20260702-2`. |
| 06/07/2026 | **Fix recherche web : tool loop silencieux + cache ephemere**. [hub.py] `_phase2_tools = NIMM_TOOLS if provider == 'anthropic' else None` ajoute dans `process_message_stream` et `process_message` -- seuls les providers Anthropic recoivent encore les outils en phase 2 (finalisation apres tool_call), evitant que DeepSeek/Mistral retentent un tool_call au lieu de repondre en texte. [websearch.py] `search_with_cache()` : court-circuit pour les requetes ephemeeres (mots-cles meteo/scores/actualite immediate) -- recherche fraiche systematique, cache ignore. Fichiers modifies : core/hub.py, modules/websearch.py. |
| 28/07/2026 | **Fix chevauchement visuel — routage Reconnaissance image (Mistral/Pixtral)**. [frontend/styles.css] `#pixtral-model-row` (choix Pixtral 12B / Pixtral Large, affiche uniquement quand Mistral est selectionne en reconnaissance image) n'etait pas une paire etiquette+menu comme les autres lignes de `.routing-grid` (grille 2 colonnes en flux auto) -- il consommait une seule case et decalait toutes les lignes suivantes, provoquant un chevauchement de texte visible quand le bloc s'affichait. Ajout de `grid-column: 1 / -1` pour que le bloc occupe toute la largeur de la grille sans perturber l'alternance colonne 1/colonne 2 des lignes suivantes. Correctif CSS pur, aucun changement HTML/JS -- sans impact sur le label ARIA, l'ordre de tabulation ni la navigation lecteur d'ecran. Cache-busting : `20260728`. |
| 30/07/2026 | **Veille qui se signale, banc d'essai du réordonnanceur, Lyria réveillé**. (1) VEILLE — le travailleur de fond `_veille_worker` (main.py) relevait déjà à échéance, mais son résultat n'allait que dans la console et un diagnostic : rien qui se lise au braille en cours de travail. [veille.py] `_merite_signalement()` (fonction PURE) : nouveautés → toujours ; « rien de nouveau » → jamais (sinon l'annonce horaire devient un bruit qu'on cesse d'écouter) ; panne → UNE fois, dédoublonnée par `dernier_signal`. `relever_les_dus(ingerer=…)` pose `notifie=False` + `dernieres_nouveautes` ; `notifications_en_attente()` = LECTURE UNIQUE (même contrat que les ricochets planifiés). `update_sujet` : liste blanche `_CHAMPS_INSCRIPTIBLES`, sans quoi les sujets créés avant la fonctionnalité rejetaient les nouveaux champs en silence. [main.py] `POST /api/veille/notifications` (POST car la lecture consomme) ; le relevé manuel pose `notifie=True` (il est déjà sous les yeux). [app.js] `_veillePollNotifications` toutes les 5 min → annonce groupée dans `#coanimm-status-announce` (une seule annonce : la zone se vide avant d'écrire) + `_veilleRendreNouveautes` qui laisse une trace copiable dans `#veille-out`. (2) BANC D'ESSAI — [reranker.py] `moteurs_testables()` (liste TOUS les moteurs, y compris indisponibles, AVEC leur raison), `banc_essai()` async, `rapport_texte()`. La même question passée dans chaque moteur sur les mêmes passages : classement, scores, temps. `_modele_pour(moteur, modele)` corrige un piège : `rag_rerank_modele` est un réglage UNIQUE pour plusieurs moteurs — sans lui, le banc enverrait `rerank-v3.5` à Jina et conclurait à tort à une panne. `search_documents` et les moteurs HTTP passent par `asyncio.to_thread` (sinon le banc gèlerait la conversation). Le banc n'écrit AUCUN réglage — instrument de mesure, pas réglage déguisé. [main.py] `GET /api/rag/banc/moteurs`, `POST /api/rag/banc`. [index.html/app.js] panneau dans `#rerank-details` : tableau par moteur avec `th scope="col"/"row"` (un classement se parcourt ligne à ligne, il ne s'écoute pas en paragraphe) + rapport texte brut copiable. (3) LYRIA — [modules/musique.py] Lyria 3 via `generateContent` (`lyria-3-clip-preview` 30 s / `lyria-3-pro-preview` quelques minutes, WAV possible), clé Gemini déjà présente. `_extraire()` parcourt TOUTES les parties (l'ordre n'est pas garanti, variantes camelCase/snake_case acceptées) et sépare audio et paroles — les paroles sont la seule partie lisible au braille. `_raison_refus()` : un blocage de sécurité arrive en 200 sans audio, il est dit et non déguisé en panne réseau. Import httpx tardif pour que les refus (consigne vide, clé absente) répondent même sans httpx. [main.py] `data/musiques/` + fiche `.json` par morceau (zéro migration DB), routes `/api/musique/{modeles,generer,fichier/{nom}}` + liste/suppression, `_musique_nom_sur()` confine le nom de fichier. [index.html/app.js] modale `#musique-modal` (Alt+Maj+U), bouton conditionné à la clé Gemini via `_applyProviderConstraints`, lecteur `<audio>` étiqueté, paroles en zone de texte copiable, téléchargement. `data/musiques/` exclu de git. 3 tests permanents ajoutés (`test_veille_se_signale`, `test_banc_essai_reordonnanceur`, `test_musique_lyria`) — 62 scénarios au total. Cache-busting : `20260729-veille-banc-musique`. |
| 30/07/2026 | **Imagerie réglable (Nano Banana) et vidéo (Veo) — Imagen écarté sciemment**. (0) DÉCISION — la demande était « un vrai Imagen ». Vérification faite dans la doc Google : Imagen est **déprécié et cesse de répondre le 17 août 2026**, et Google renvoie lui-même vers Nano Banana, le modèle que NIMM appelait déjà. Coder dessus, c'était programmer une panne à trois semaines. Les réglages qu'on attendait d'Imagen (format, résolution, choix du modèle) sont donc livrés via l'**API Interactions**, là où Google fait vivre ses nouveautés. La raison est écrite dans `modules/imagerie.py` ET `main.py`, et un test l'ancre (`imagen-` interdit dans main.py). Libellés corrigés : « Gemini (Imagen) » → « Gemini (Nano Banana) » (index.html), services.py, README. (1) IMAGERIE — [modules/imagerie.py] `MODELES` (flash / pro / lite avec leurs tailles réelles : lite = 1K seul), `RATIOS` (10 rapports, 1:1 à 21:9), `options()`, `generer()`. POST `/v1beta/interactions` avec `response_format {type:image, aspect_ratio, image_size}` et **`store: false`** — l'API Interactions conserve requêtes ET réponses par défaut (55 jours en offre payante) : même choix RGPD que l'agent Vibe. `_extraire()` parcourt TOUTES les étapes et TOUS les blocs (`steps[].content[]`, `type` text/image, variantes camelCase/snake_case, raccourci `output_image`) — supposer que l'image est le premier bloc, c'est la perdre dès que le modèle commente. Une taille impossible est corrigée, mais la réponse porte la taille RÉELLE. [main.py] `GET /api/imagerie/options`, `POST /api/imagerie/generer` (génère → **décrit via `_vibe_describe_image` (alt WCAG)** → écrit dans `data/images/` + fiche `.json` + galerie DB existante), `GET /api/imagerie/fiche/{nom}`. (2) VIDÉO — [modules/video.py] Veo 3.1 / 3.1 Fast, opération LONGUE (11 s à 6 min) donc découpée en trois : `lancer()` (`:predictLongRunning`) → `etat()` (GET sur le nom d'opération) → `telecharger()`. `regles(duree, resolution)` **pure** : Google impose 8 s en 1080p et 4K — corrigé AVANT de partir, jamais en silence (sinon six minutes d'attente pour un refus). `personGeneration: allow_adult` posé d'office : seule valeur admise en Europe pour Veo 3.x. `_uri_video()` tolère trois formes de réponse. Un hoquet réseau rend `{fait: False, message}` et NON une erreur : la génération continue chez Google. **Rapatriement immédiat obligatoire — Google efface la vidéo de ses serveurs à J+2.** [main.py] `data/videos/` + fiche `.json` (zéro migration DB), routes `/api/video/{options,lancer,etat,en-cours,fichier/{nom}}` + liste/suppression ; marqueur `_en_cours_*.json` pour reprendre une génération après un F5 ou un redémarrage. (3) INTERFACE — modale `#studio-modal` (bouton 🎬, Alt+Maj+I, conditionné à la clé Gemini via `_applyProviderConstraints`), deux volets. Image : format, résolution, modèle, case « décrire », rendu avec `img.alt` = description réelle (**jamais d'alt inventé** quand elle manque : le texte le dit) + description en zone copiable. Vidéo : réglages nommés, suivi par sondage à **30 s** (une annonce toutes les 5 s couvrirait tout le reste à la synthèse vocale), lecteur `<video>` étiqueté, téléchargement, suppression, reprise automatique des générations en cours. `data/videos/` et `data/musiques/` exclus de git. 2 tests permanents ajoutés (`test_imagerie_reglee`, `test_video_veo`) — 64 scénarios. Cache-busting : `20260729-studio`. |
| 30/07/2026 | **Relecture d'après-livraison : un identifiant de modèle inventé, deux défauts d'API non dits**. Passe de vérification du lot précédent — code écrit sans jamais avoir pu être exécuté (pas de clé Gemini en bac à sable), donc contrôle des points que les tests structurels ne voient pas : les identifiants de modèles et les champs de requête. (1) `veo-3.1-fast-generate-preview` N'EXISTE PAS. Il avait été déduit de la mention « Veo 3.1 & Veo 3.1 Fast » dans les tables de paramètres de Google, alors qu'aucun identifiant « Fast » n'est publié : le modèle réellement appelable à côté de Veo 3.1 est **`veo-3.1-lite-generate-preview`**, et il **ne fait pas de 4K**. Remplacé. Leçon : relever les identifiants dans la liste officielle des modèles, jamais dans la prose. Les trois identifiants image (`gemini-3.1-flash-image`, `gemini-3-pro-image`, `gemini-3.1-flash-lite-image`) et les deux Lyria sont vérifiés bons. (2) `regles()` prend désormais les résolutions du modèle : une résolution non gérée est ramenée ET annoncée, et les deux corrections (résolution puis durée) SE CUMULENT dans la note. Auparavant `lancer()` faisait un repli silencieux `resolution = conf['resolutions'][0]` — exactement le défaut que le reste du module s'interdit. (3) `response_format` image : ajout de **`delivery: inline`** (sans lui, rien ne garantit que l'image revienne en octets plutôt qu'en référence — et ce module ne sait lire que des octets) et de `mime_type` explicite. (4) L'extension du fichier écrit suit le format **reçu** (`extension_pour()`), plus un `.png` en dur : un JPEG rangé sous .png trompe l'utilisateur comme le logiciel qui l'ouvrira. Vérifié au passage : le schéma `steps[].content[]` est bien le schéma courant (le `outputs` historique a été retiré le 06/06/2026, l'en-tête `Api-Revision` est désormais ignoré — rien à envoyer) ; les conventions de nommage sont respectées de part et d'autre (camelCase pour `generateContent` et `predictLongRunning`, snake_case pour l'API Interactions). Tests étendus : identifiants de modèles figés, cumul des corrections, table des extensions. 64 scénarios. |
| 30/07/2026 | **Trois portes pour deux idées, et un texte alternatif qui mentait à quatre endroits**. Remarque de Fernando : « Galerie d'images, Studio image et vidéo, et le bouton Ajouter un fichier ou créer une image — ça fait pas un peu beaucoup pour des choses qui se recoupent ? » Cartographie : le « + » générait DANS le fil, multi-fournisseurs (DALL·E/Mistral/Stability/Gemini avec repli) mais sans aucun réglage et avec « Modifier » ; le Studio générait HORS du fil, Gemini seul, réglable et décrit ; la Galerie ne faisait que consulter. Pas des doublons complets : **deux moitiés**, chacune ayant ce qui manquait à l'autre, sans que rien n'indique laquelle choisir. (1) RANGEMENT (choix de Fernando : « Studio absorbé par le + »). `#toggle-studio` retiré de la barre du haut ; entrée `#plus-studio` dans le menu « + », là où se prennent déjà les décisions « je crée quelque chose ». Visibilité toujours conditionnée à la clé Gemini. Le raccourci **Alt+Maj+I survit au déménagement** — un accès direct perdu serait une régression : traité à part dans le gestionnaire (la table générique déduit l'id de la modale du nom du bouton, ce qui ne marche plus), refuse d'ouvrir si l'entrée est cachée, `window._ouvrirStudio` exposé pour que le raccourci n'ait pas à connaître le menu. `aria-keyshortcuts` porté par l'entrée de menu. Libellé du « + » élargi à la vidéo. (2) TEXTE ALTERNATIF MENSONGER — le vrai défaut trouvé au passage. `alt` valait **la consigne** : il disait ce qui avait été DEMANDÉ, pas ce qui avait été PRODUIT ; au lecteur d'écran, impossible de savoir que le modèle a dérivé. Présent aux **quatre** endroits où une image s'affiche — création dans le fil, retouche, historique, galerie — dont **trois manqués au premier passage et sortis par le test**. Pire cas : après une retouche, la consigne est une INSTRUCTION (« mets-le en noir et blanc »), inutilisable comme description. Correctif factorisé en **une** fonction `_decrireImageGeneree(bubble, b64, url, consigne)` (quatre copies auraient divergé) : alt provisoire honnête → vraie description → `<details>` copiable + annonce lecteur d'écran ; **si la description échoue, on l'ÉCRIT** (« Description automatique indisponible : … ») au lieu de retomber sur la consigne. [main.py] route `POST /api/image/decrire` (b64 ou url → `_vibe_describe_image`), ne lève jamais, rend toujours un champ `raison`. Historique : **pas** de description automatique (ce serait un appel de vision par image à chaque ouverture de fil) mais un bouton « 🔎 Décrire » à la demande. Galerie : les descriptions sont jointes à `GET /api/images` côté serveur (cent vignettes = cent allers-retours sinon) et l'extension n'est plus supposée `.png`. 1 test permanent ajouté (`test_alt_honnete`) — 65 scénarios. Cache-busting : `20260729-studio-plus`. |
| 30/07/2026 | **Audit outillé : trois vérificateurs devenus permanents, et mes propres dettes**. Demande de Fernando : « audit tout ça, corrige au besoin ». Constat de méthode retenu : mes relectures trouvent peu, le code exécuté trouve tout — l'audit est donc écrit sous forme de VÉRIFICATEURS, pas de lecture. (1) CONTRAT INTERFACE/SERVEUR (`test_contrat_interface_serveur`) — c'est LA classe de bug récurrente du projet (bouton Vibe absent du HTML, `[TRUNCATED]` guetté mais jamais émis, clés sans champ de saisie : le code existait, la fonction non). Vérifie les DEUX sens : aucun appel `/api/…` du frontend sans route, et aucune route ajoutée sans être branchée. Routes relevées par l'**AST** et non par regex — piège vécu en écrivant ce test : main.py déclare des chemins en guillemets simples ET doubles, une regex sur un seul style est aveugle sur ~9 routes (le test d'audit préexistant, lui, utilisait déjà l'AST : pas d'angle mort de ce côté). Liste blanche EXPLICITE et bornée (≤ 15) des routes légitimement non citées, chacune avec sa raison ; les familles à adresse construite (`'/api/' + fournisseur + '/batch'`) sont admises **sur preuve** de la ligne qui bâtit l'adresse. Contrôle éprouvé sur sources simulées : attrape les deux défauts, aucun faux positif sur trois cas pièges (guillemets simples, chemin paramétré, concaténation). (2) DETTES CORRIGÉES — deux routes que j'avais moi-même ajoutées sans les brancher : `/api/imagerie/fiche/{nom}` **supprimée** (redondante depuis que la description est jointe à `GET /api/images`), `/api/rag/banc/moteurs` **branchée** (le panneau du banc annonce désormais quels moteurs répondront, AVANT une mesure de plusieurs dizaines de secondes, avec la raison des indisponibles). Sept autres routes mortes documentées dans la liste blanche. **CORRECTION du 30/07 (Fernando) : deux d'entre elles avaient été mal étiquetées.** `/api/voice/list-mistral` et `/api/voice/test-tts/{pid}` sont du **DIAGNOSTIC** — leurs docstrings le disent — donc légitimement sans interface : une route de dépannage n'est pas une fonction inatteignable, et confondre les deux m'a fait proposer de « brancher » des outils de débogage. Pire, j'avais annoncé que les voix Mistral manquaient au sélecteur : **elles y sont déjà**. Cause de l'erreur : le docstring de `list_voices()` (tts.py) annonçait « Kokoro + Piper + Edge » alors que la fonction sert SIX familles (Kokoro, Piper, Edge, Gemini, Voxtral, Mistral Speech) ; j'ai lu le début de la fonction et conclu. Docstring corrigé, et le test exige désormais qu'il reste juste ET que les six moteurs figurent dans le sélecteur unique. Leçon : un docstring périmé n'est pas cosmétique, il produit de faux diagnostics. (3) ACCESSIBILITÉ DES MÉDIAS (`test_accessibilite_des_medias`) — balaie l'interface : aucune `<img>` sans alt, aucune image construite en JS sans alt, aucun lecteur audio/vidéo sans nom NI sans contrôles, aucun bouton muet. Défaut trouvé : le repli défensif du lecteur d'aperçu de voix créait un `<audio>` **sans `controls`** — un son qui démarre et qu'on ne peut plus arrêter au clavier ; corrigé, et le lecteur du panneau reçoit un nom. (4) MODÈLES (`test_modeles_conseilles`) — aucun modèle éteint n'est proposé (vérifié contre la liste officielle : `gemini-2.0-flash`, `gemini-3-pro-preview` et les Imagen sont morts, aucun n'est cité). Le catalogue est déjà VIVANT (interrogé chez le fournisseur puis fusionné avec les conseillés) : la liste en dur n'est qu'une recommandation, pas un plafond. Conseils rafraîchis : `claude-sonnet-4-6`/`claude-opus-4-6` → **`claude-sonnet-5`/`claude-opus-5`** (une génération de retard), ajout de `gemini-3.6-flash`. Date de revue inscrite dans le source, et le test l'exige. (5) Traçabilité : les quatre entrées de la veille étaient datées du 29/07 alors qu'on était le 30 — redatées ici et dans le clone. 68 scénarios. Cache-busting : `20260730-audit`. |
| 30/07/2026 | **Noms accessibles : les raccourcir là où ils sont lus en permanence**. Remarque de Fernando : « le bouton pour appeler le créateur de musique a un intitulé très long ». Vérifié, et c'était le pire de la barre du haut — le mien : « Musique, génération et bibliothèque », 35 caractères relus à chaque passage du curseur, alors que la médiane de la barre est de 1 à 2 mots. CORRIGÉ : « Musique » (7 car.) ; « Ouvrir le studio image et vidéo » → « Studio image et vidéo » (le lecteur d'écran annonce déjà « bouton », « Ouvrir » est redondant) ; et le bouton « + », que j'avais moi-même RALLONGÉ le matin en y ajoutant la vidéo (48 car.), redevient « Ajouter » avec `aria-haspopup="menu"` — un bouton qui ouvre un menu n'a pas à énumérer le menu, lequel s'annonce déjà. Deux libellés préexistants traités au passage, même lieu et même raison : « Enrichir la base de connaissances » → « Base de connaissances » (dire la destination est plus court ET plus clair que l'action), « Ouvrir le panneau micro » → « Micro ». Les infobulles `title`, elles, gardent le détail : elles ne se lisent qu'à la demande. BORNÉ PAR UN TEST : 24 caractères dans la barre du haut, 30 dans la zone de saisie et le menu — les trois endroits traversés en permanence. Le test a immédiatement attrapé mon propre bouton « + ». NB : une première version de la règle proscrivait le mot « Ouvrir » et produisait un faux positif sur « Ouvrir le clavier », qui est JUSTE (ce bouton ferme le panneau micro pour revenir au clavier : il décrit son effet). Borner la longueur plutôt qu'interdire des mots. 68 scénarios. Cache-busting : `20260730-libelles`. |
| 08/08/2026 | **Voix Gemini TTS muettes malgré une clé configurée : même piège que les embeddings, la clé lue au mauvais endroit**. Signalement de Laurent : les voix `✨ Gemini` apparaissent bien dans le sélecteur (Nando les avait câblées), mais « Écouter » échouait systématiquement, silencieusement. CAUSE RACINE (même famille que le bug de latence à froid du 06/08 : les `ContextVar` ne traversent pas vers un thread) — la route `/api/tts/speak` (main.py) exécute la synthèse dans `loop.run_in_executor()` pour ne pas bloquer le serveur pendant l'appel réseau à Google. Or `synthesize_gemini()` (tts.py) allait chercher la clé API lui-même, EN PLEIN MILIEU de ce thread, via `_gemini_api_key()` → `get_api_keys()` → `get_setting()` → `get_conn()`, qui a besoin d'un utilisateur identifié pour savoir quelle base ouvrir. Sans contexte utilisateur dans ce thread, `get_conn()` lève une erreur que `get_setting()` avale silencieusement (repli sur défaut `''`) : NIMM concluait donc à « aucune clé configurée », alors qu'elle l'était bel et bien. Le code gérait déjà correctement ce cas pour Voxtral/Mistral (clé lue dans le contexte asyncio, AVANT l'entrée dans le thread — commentaire présent de longue date dans main.py), mais ce même geste n'avait jamais été fait pour Gemini TTS. CORRIGÉ : `synthesize_gemini()` et `synthesize_gemini_multi()` (tts.py) acceptent désormais un paramètre `api_key` optionnel, transmis en priorité (repli sur `_gemini_api_key()` conservé pour les appels directs hors requête HTTP) ; le routeur `synthesize()` le relaie dans la branche `gemini:` ; `/api/tts/speak` (main.py) lit la clé Gemini dans le contexte asyncio au même endroit que la clé Voxtral, avant `run_in_executor`. BONUS — garde-fou ajouté : quand une synthèse échoue quand même (clé invalide, quota, service indisponible), l'endpoint renvoyait un `BytesIO(None)` qui plantait avec un message technique illisible ; renvoie désormais une erreur HTTP 502 explicite invitant à vérifier les clés API. Cache-busting : `20260808`. |
| 07/08/2026 | **Menus "⋯" des messages : débordement d'écran corrigé des deux côtés**. Deux bugs remontés par Laurent après la correction DeepSeek. (1) Côté messages UTILISATEUR : le menu contextuel (`.copy-menu`, Copier/Modifier) s'affichait hors de l'écran, collé au bord droit. Cause : `_positionMenu()` — la fonction qui gère déjà correctement l'ouverture haut/bas et le clamp horizontal pour les messages de Lia — n'était tout simplement jamais appelée pour les messages utilisateur (`appendUserMessage`), qui n'avaient aucune logique de positionnement. CORRIGÉ : `_positionMenu()` étendue avec un paramètre `anchorRight` (ancre le coin droit du menu sur le bouton et ouvre vers la gauche, pour les messages alignés à droite) ; appel ajouté côté `appendUserMessage` avec `anchorRight=true`. En prime, `.message-actions` (conteneur du bouton côté messages utilisateur) n'avait aucune règle CSS `position` définie, ce qui pouvait faire dériver `.copy-menu` (position: absolute) vers un ancêtre positionné imprévu — ajouté `position: relative`. (2) Menu des DERNIERS messages (Lia) : une fois `_positionMenu()` en place partout, un second cas est apparu — le menu s'ouvrait vers le bas et se faisait couper par la barre de saisie (`#input-area`, fixe en bas d'écran), car le calcul de l'espace disponible se basait sur `window.innerHeight` sans tenir compte du fait que cette barre recouvre une partie de la fenêtre. CORRIGÉ : la limite basse utilisée par `_positionMenu()` est désormais le bord haut réel de `#input-area` (mesuré via `getBoundingClientRect()`), et non plus le bas brut de la fenêtre. Cache-busting appliqué deux fois ce jour (`app.js?v=20260807` puis `20260807-1`, `styles.css?v=20260807`) au fil des correctifs successifs. |
| 07/08/2026 | **Chasse à la latence, suite et fin : cause racine trouvée — DeepSeek réfléchit en cachette**. Reprise de la session du 06/08 : le correctif du bug « fils invisibles » (`max_tokens` 20→300 dans `generate_tab_title`) n'a pas suffi — titre toujours vide en test (`{"name":""}`). Ajout d'un log `[PERF-DEBUG]` dans `_call_openai_compat` (engine.py), déclenché uniquement quand le contenu renvoyé est vide, affichant `finish_reason`, `usage` et la présence de `reasoning_content`. Verdict sur le vif, en conditions réelles (une vraie question déclenchant une recherche web) : `[PERF] premier_evenement_llm(tool_calls): 14.39s`, suivi de plusieurs `[PERF-DEBUG] ... reasoning_tokens=1500/150/15/4, finish_reason='length', reasoning_content_present=True`. CAUSE RACINE (commune aux deux bugs de la session précédente) : `deepseek-v4-flash` a activé le mode réflexion par défaut (effort « high », confirmé par la doc officielle DeepSeek : https://api-docs.deepseek.com/guides/thinking_mode/) — un changement côté DeepSeek, pas un bug NIMM, mais qui explique tout : la réflexion invisible (`reasoning_content`) consomme le `max_tokens` avant même la réponse visible, d'où les titres/résumés vides sur les tâches à petit budget, et ajoute plusieurs secondes avant le premier token/tool_call sur le chat principal. CORRIGÉ : `payload['thinking'] = {'type': 'disabled'}` ajouté aux 3 chemins d'appel DeepSeek OpenAI-compatible dans engine.py — `call_llm_stream_with_tools` (chat principal), `_call_openai_compat` (tâches annexes : titre, humeur, mémoire), `_call_openai_compat_stream` (streaming sans détection d'outils). Effet mesuré en conditions réelles : `premier_evenement_llm` 14.39s → 1.56s sur un message similaire ; génération de titre et note de carnet de nouveau fonctionnelles dans la foulée. Non exploré : l'éventuel gain de qualité perdu sur des tâches complexes en désactivant la réflexion (à surveiller à l'usage — réactivable au cas par cas si besoin). Instrumentation `[PERF]` / `[PERF-ENGINE]` / `[PERF-DEBUG]` conservée dans le code à la demande de Laurent (aide au diagnostic futur, coût négligeable). |
| 06/08/2026 | **Chasse à la latence : trois bugs trouvés par instrumentation, deux corrigés**. Signalement de Laurent : réponses parfois > 10-15s, contre quasi-instantané "il y a quelques jours", peu importe le provider. Diagnostic par chronométrage (`time.perf_counter()`) posé étape par étape dans `process_message_stream()` (`hub.py`) et dans l'appel réseau OpenAI-compat (`engine.py`), plus un script `tests/test_perf_message.py` (appel direct `/api/chat/stream` hors navigateur, authentifié profil + PIN via `X-User-ID`/déverrouillage). (1) CAUSE PRINCIPALE DE LA LATENCE À FROID — `_warmup_embeddings()` (main.py) vérifiait `embeddings_enabled` dans un thread Python à part, sans contexte utilisateur (les `ContextVar` ne traversent pas les threads) : `get_setting()` retombait donc toujours sur son défaut `'false'`, quel que soit le réglage réel du profil. Le modèle `sentence-transformers` (embeddings) n'était donc JAMAIS préchargé au démarrage, et se chargeait à froid (~7-8s) au premier message de la session. CORRIGÉ : le warmup vérifie désormais le réglage pour chaque profil (`set_user_context` + `get_setting` par utilisateur) avant de conclure à l'abandon. Latence à froid mesurée : 15s → 7-8s. Piste restante non traitée : réduire encore ces 7-8s (hors périmètre de cette session). (2) FILS INVISIBLES DANS LA SIDEBAR — bug distinct, remonté en cours de session : plusieurs fils créés récemment avaient un `name` vide en base (pas même le placeholder `💬 Nouveau fil`), donc un rendu totalement blanc dans la sidebar (`renderSidebar()` fait `name.textContent = t.name` sans repli). Cause : `POST /api/threads/{id}/title` (main.py) écrasait le nom du fil par le titre généré par `generate_tab_title()` (hub.py) **sans vérifier qu'il n'était pas vide** — confirmé en interrogeant l'endpoint en direct (`{"name":""}`). La cause en amont (pourquoi le LLM de la tâche « titre » renvoie parfois une chaîne vide) reste À INVESTIGUER — non résolue, hors périmètre de cette session. CORRIGÉ (le symptôme) : l'endpoint ne remplace plus le nom si le titre généré est vide ; le placeholder reste affiché et la génération sera retentée au message suivant. Les 7 fils déjà cassés ont été réparés en masse (script `--repair`, remis à `💬 Nouveau fil`). (3) OBSERVATION SANS SUITE — le payload envoyé à DeepSeek à chaque message pèse ~10 000 tokens rien qu'en définitions d'outils (`NIMM_TOOLS` + outils CoaNIMM), envoyés même quand aucun outil n'est pertinent (ex. "raconte-moi une blague"). Mesuré non bloquant cette fois (TTFT DeepSeek ~0,7s), donc non traité, mais à surveiller si la liste d'outils continue de grossir. Instrumentation `[PERF]` / `[PERF-ENGINE]` laissée en place dans le code (désactivable au besoin) ; script `tests/test_perf_message.py` conservé comme outil de diagnostic réutilisable (`--list`, `--title <id>`, `--repair`, mesure par défaut). |
| 30/07/2026 | **Groq et Cerebras branchés, et la duplication qui les guettait supprimée d'abord**. Demande de Fernando : « ça fera toujours des possibilités de plus ». Les deux servent des modèles à poids ouverts (Llama, Qwen, DeepSeek distillés) à très faible latence — l'argument n'est pas le débit mais le **délai avant le premier mot**, qui compte double quand la réponse est écoutée plutôt que lue. Se marient avec le routage par tâche déjà en place : mémoire, titres et synthèses côté rapide, conversation côté fin. (0) REFACTORING PRÉALABLE — l'adresse de base et le modèle de repli étaient recopiés à **TROIS** endroits d'`engine.py` (appel direct, flux, flux avec outils). Trois copies, c'est la garantie qu'un ajout n'en touche que deux, avec un symptôme discret : le fournisseur répond quand on le teste et reste muet en usage réel. Table unique `FOURNISSEURS_OPENAI_COMPAT` (base, modèle de repli, **`outils`** déclaré et non supposé) + helpers `_base_openai_compat()` / `_modele_openai_compat()`. Les trois sites l'utilisent ; `_SUPPORTED` du flux-outils est désormais **dérivé** de la table, si bien qu'un fournisseur sans appel d'outils retombe proprement sur le flux simple au lieu d'envoyer une requête ignorée. PIÈGE RENCONTRÉ : après suppression des tables locales, `models[provider]` subsistait ligne 2212 — `py_compile` passait, c'était un `NameError` à la première utilisation (même famille que `_finish_reason` et `_raisonnement_acc`) ; attrapé par analyse de portée, pas par la compilation. (1) CÂBLAGE — [engine.py] table, ordre de repli (les deux en FIN : rapides, pas plus fins), `env_map` (`GROQ_API_KEY`, `CEREBRAS_API_KEY`), `_PROVIDER_DEFAULT_MODEL`, `_models_endpoint` (catalogue interrogé en direct : leurs modèles ouverts changent souvent, **rien n'est figé dans le code**), dispatch `call_llm`. [database.py] portefeuilles + `TARIFS_DEFAUT` (ordres de grandeur pour un 70B, ajustables dans l'onglet Coûts). [hub.py] clés d'environnement + les DEUX tables `_KEY_MAP` (dupliquées de longue date). [services.py] catalogue → les champs de saisie de clé apparaissent tout seuls, le formulaire étant engendré depuis le serveur. [index.html] 10 sélecteurs de fournisseur complétés par expression régulière en respectant l'indentation de chaque site. [app.js] modèles conseillés minimaux — le catalogue vivant fait le reste, conformément à la leçon du `veo-3.1-fast` inventé. (2) TEST DE COMPLÉTUDE (`test_fournisseurs_cables_partout`) — vérifie que tout fournisseur déclaré est atteignable de bout en bout : entrée de table complète, modèle par défaut, catalogue de services, tarif, clé d'environnement des DEUX côtés, correspondance dans hub, présence dans les sélecteurs, modèles conseillés, place dans l'ordre de repli. Traque les structures dupliquées plutôt que de compter des occurrences d'adresse — les points d'accès annexes (liste de modèles, agents, solde, complétion de code) réutilisent légitimement la même adresse. La table est lue par AST, `engine.py` important `httpx` (absent de certains environnements de test). Éprouvé sur sources simulées : les trois formes de câblage partiel sont attrapées. 69 scénarios. |
| 30/07/2026 | **RÉGRESSION : « 400 Bad Request » sur toute conversation Anthropic — cause, correctif, et le message d'erreur qui la cachait**. Signalée par Fernando en usage réel. (1) CAUSE, et c'est MA régression : le matin même j'avais rafraîchi les modèles conseillés (`claude-sonnet-4-6` → `claude-sonnet-5`). Or **depuis la génération 4.7, plusieurs modèles Anthropic refusent TOUT paramètre d'échantillonnage** : « non-default `temperature`, `top_p`, or `top_k` values return a 400 error on every request, **regardless of whether thinking is used** ». Ce n'est donc PAS lié à la réflexion — c'est vrai sur chaque appel. NIMM envoyait `temperature` en dur. Modèles concernés : Fable 5, Mythos 5/Preview, Opus 5, Opus 4.8, Opus 4.7, Sonnet 5. (2) CORRECTIF — `_ANTHROPIC_SANS_ECHANTILLONNAGE` + `anthropic_accepte_temperature(model)`, fonction PURE donc testable sans clé ni réseau ; comparaison par PRÉFIXE (les identifiants sont figés, pas des alias glissants) ; **modèle inconnu → on conserve le comportement historique** plutôt que de retirer un réglage à un modèle qui l'accepte peut-être. Appliquée sur les **TROIS** chemins Anthropic : appel direct, flux, et flux-avec-outils. Le test ancre le NOMBRE de chemins (== 3) : n'en corriger que deux, c'est le bug qui revient dès qu'on active les outils. (3) LE DÉFAUT QUI A COÛTÉ LE PLUS DE TEMPS — l'erreur affichée était « Erreur inattendue de anthropic : Client error 400 for url … ». L'API expliquait pourtant le refus mot pour mot, dans le corps de la réponse, **jamais lu** : `classer_erreur_fournisseur` n'avait pas de branche 400 et retombait sur `str(exc)`, qui ne contient que l'adresse. Ajout d'une catégorie « requête » + `_detail_erreur_api(corps)` qui accepte les TROIS rangements du message selon les fournisseurs (`error.message`, `message`, `error` en chaîne, plus `detail` de FastAPI) et rend le corps tel quel s'il n'est pas du JSON. Le corps est désormais conservé dans sa casse d'origine (`brut`), le reste du classement travaillant en minuscules. Sans ce correctif, le diagnostic suivant repartira de zéro. (4) LEÇON — j'avais rafraîchi ces modèles conseillés lors d'un audit dont le test exigeait qu'aucun modèle ÉTEINT ne soit proposé. Le test ne vérifiait pas que les modèles proposés soient COMPATIBLES avec la façon dont NIMM les appelle. Un identifiant valide ne suffit pas : encore faut-il que les paramètres envoyés le soient. 71 scénarios.  |
| 31/07/2026 | **Deux remarques de Fernando, deux familles de défauts — dont deux PRÉEXISTANTS**. (1) « Je ne vois pas Cerebras ou Groq dans les options des fils déjà existants. » Exact : **SIX listes de fournisseurs en dur dans app.js** n'avaient pas été complétées (auto-sélection du chat, `KEY_MAP` du bandeau « clé manquante », repli du catalogue de services, bascule automatique quand le fournisseur est vide ou local, sauvegarde automatique des champs de clé, pastilles de l'onglet Coûts). Mon test de complétude ne regardait que les `<option>` du HTML : il les a toutes ratées. Corrigées, et le test vérifie désormais chaque déclaration **bornée à elle-même** — première version fautive : une fenêtre de 500 caractères débordait sur les listes voisines, qui citent les mêmes fournisseurs, si bien qu'un oubli PASSAIT. Contrôle éprouvé sur sources simulées : oubli total, oubli partiel et renommage d'ancre sont attrapés. (2) « Vérifie que tu n'as pas introduit ce même type d'erreur pour tous les autres LLM. » Aucun défaut introduit par moi, mais **deux trous préexistants de la MÊME famille** : le garde des modèles de raisonnement OpenAI (série o — `max_completion_tokens` obligatoire, `temperature` refusée) et de `deepseek-reasoner` existait sur le flux AVEC outils, mais **ni sur l'appel direct, ni sur le flux SIMPLE** — or c'est ce dernier qu'emprunte la conversation ordinaire. Ajouté aussi à la reprise de réponse (« Continuer »), qui était le dernier chemin sans garde. Gemini et Ollama vérifiés et laissés tels quels : le premier range la température dans `generationConfig` (acceptée par tous ses modèles, la réflexion se règle par `thinkingConfig`), le second est un serveur local tolérant. **CONSTAT DE FOND : la même asymétrie s'est produite trois fois** — adresses de base recopiées à trois endroits, température Anthropic sur trois chemins, garde des raisonneurs sur trois chemins. À chaque fois, un chemin traité et les autres oubliés, avec un symptôme discret : ça marche quand on teste, ça casse en usage. Les tests ancrent désormais le NOMBRE de chemins couverts, pas seulement la présence du correctif. 71 scénarios. |
| 10/08/2026 | **Reprise après dix jours de travail de Laurent : fusion contrôlée, un test devenu faux, une config locale versionnée**. (0) CONTRÔLE ANTI-PERTE (procédure de [[nimm-git-workflow]]) — Laurent a poussé 5 commits (03→09/08 : masque + loader base de connaissances, réparation des fils, **fix latence DeepSeek**, voix Gemini, sauvegarde des bases). Vérifié dans les deux sens : son travail ET le mien sont présents des deux côtés. Écart apparent `groq/cerebras` 14 vs 10 fichiers = **faux positif**, la copie qui tourne ayant deux versions de Python donc deux jeux de `.pyc` ; les sources sont identiques. Vrai écart : la copie qui tourne était en RETARD (il lui manquait mes 2 derniers tests et les 5 commits de Laurent). **Mise à niveau clone → NIMM-main faite AVANT tout rsync inverse**, sans quoi le `--delete` aurait réverté 10 jours de travail. (1) TEST DEVENU FAUX — `test_specificites_anthropic_confinees` exigeait que `payload['thinking']` ne soit posé que dans des fonctions Anthropic. Le correctif de latence de Laurent le pose aussi pour **DeepSeek**, en sens INVERSE : Anthropic l'emploie pour ACTIVER une réflexion (`{'type':'enabled', budget}`), DeepSeek pour la DÉSACTIVER (`{'type':'disabled'}`) — son modèle v4 la lançant d'office, ce qui ajoutait plusieurs secondes avant le premier mot et vidait le budget de sortie en jetons invisibles (d'où les titres et résumés vides). Le test avait raison de se déclencher ; c'est sa RÈGLE qui était périmée. Réécrite : `cache_control` et `output_config` restent propres à Anthropic ; `thinking` est admis ailleurs **sur garde explicite du fournisseur**, et une désactivation doit nommer DeepSeek. Éprouvé sur sources simulées : pose sans garde et fournisseur erroné attrapés, le correctif légitime passe. **Leçon : un test qui échoue après la fusion n'a pas forcément tort, mais sa règle peut avoir vieilli — vérifier laquelle des deux est périmée avant de toucher au code.** (2) CONFIDENTIALITÉ — `data/backup_config.json` (fonction de sauvegarde de Laurent) est **versionné dans un dépôt public** et contient le chemin de son disque (`H:\Mon Drive\…`), l'horodatage de ses sauvegardes et son nombre de profils. Deux conséquences : une arborescence personnelle publiée, et le chemin de l'un ÉCRASANT celui de l'autre à chaque mise à jour. Ajouté au `.gitignore` et exclu de la synchronisation ; reste à le retirer du suivi git (`git rm --cached`), geste qui appartient à Fernando. La fonctionnalité elle-même est intacte : `sauvegarde.py` lit sa configuration via la base, pas via ce fichier. 71 scénarios. |
| 10/08/2026 | **Suite du travail de Laurent : un QUATRIÈME chemin DeepSeek, et sa question tranchée par un réglage**. (1) LE CHEMIN OUBLIÉ — son correctif de latence couvrait « les 3 endroits où engine.py appelle DeepSeek » ; il y en a **QUATRE**. `continuer_reponse_stream` (bouton « Continuer ») relançait donc la réflexion, avec la même attente et le même budget mangé. **Troisième occurrence du même motif en dix jours** (adresses de base, température Anthropic, garde des raisonneurs) : un chemin traité, les autres oubliés, symptôme discret. Le test ancre désormais le NOMBRE d'appels (== 4). NB méthode : son correctif était posé sous DEUX formes (`**({...} if provider_name == 'deepseek' else {})` inline ×2, et `if provider == 'deepseek':` ×1) ; un grep sur une seule forme n'en voyait qu'un — d'où l'obligation de raisonner par chemin d'appel, pas par chaîne. (2) SA QUESTION OUVERTE — « pourquoi le mode thinking désactivé pourrait affecter la qualité sur des questions complexes (pas testé en profondeur) ». Elle n'a pas de réponse tranchée, et c'est précisément pour ça que le choix ne doit pas être figé dans le code : c'est un ARBITRAGE entre profondeur et réactivité. `reflexion_deepseek_desactivee()` (pure, défaut « coupée », panne de base tolérée) + routes `/api/settings/deepseek-reflexion` + case à cocher branchée sur le helper `_wireToggleReglage` existant — **contrat `{active}` identique aux autres réglages à case**, un troisième format aurait été une divergence de plus. Un mode « gardée en conversation, coupée sur les tâches courtes » serait le meilleur des deux, mais il suppose que la tâche soit connue dans engine.py : elle ne l'est pas, et le proposer aurait donné un réglage sans effet. Écarté sciemment, raison écrite dans le code. (3) MON PROPRE TEST A FAIT SON TRAVAIL : `test_contrat_interface_serveur` a refusé la route `/api/settings/deepseek-reflexion` tant qu'elle n'était pas branchée à l'interface. (4) PIÈGE D'ÉDITION, rencontré trois fois : après la fusion, `engine.py`, `main.py`, `index.html` et `app.js` sont **entièrement en CRLF** (git normalise au checkout, `.gitattributes` `* text=auto`). Tout motif multi-lignes en `\n` échoue silencieusement — vérifier les fins de ligne AVANT toute greffe, et employer celle du fichier. 72 scénarios. |
| 10/08/2026 (2) | **Documentation : le README avait dix jours de retard, et un tableau cassé par moi**. Question de Fernando : « as-tu mis à jour les fichiers de doc ? ». Réponse honnête : ARCHITECTURE.md oui (9 entrées sur la période, c'est le journal technique et il a été tenu à chaque lot) ; **le README non**. Il ignorait Groq, Cerebras, le studio image/vidéo, la musique, la veille, le banc d'essai et la sauvegarde de Laurent â soit deux fournisseurs et cinq fonctions livrées. DÉFAUT DE MA MAIN trouvé au passage : la ligne Gemini du tableau des fournisseurs avait **5 colonnes pour un en-tête qui en déclare 4** (reliquat de mon remplacement du 30/07). Un tableau dont une ligne déborde décale toute la lecture au lecteur d'écran ; il est resté ainsi dix jours. CORRIGÉ : ligne Gemini remise à 4 colonnes, Groq et Cerebras ajoutés au tableau (avec l'argument réel â délai avant le premier mot, à réserver au routage par tâche), et 5 fonctions ajoutées à « Ce que fait NIMM ». ANCRÉ PAR UN TEST (`test_documentation_a_jour`) : tout fournisseur de la famille « conversation » du catalogue `services.py` doit figurer dans le README â les deux sources sont **liées**, un ajout de fournisseur fera désormais échouer le test tant que la doc suit pas ; les fonctions livrées sont nommément exigées ; et **tous les tableaux sont vérifiés bien formés**, colonne par colonne. Éprouvé sur sources simulées : oubli de fournisseur, oubli de fonction et colonne en trop sont attrapés. 73 scénarios. |
| 10/08/2026 (3) | **Démarrage à froid : deux causes trouvées en suivant la piste de Laurent**. Il avait ramené la latence de 15 s à 7-8 s et signalait « encore un peu de marge », avec ses repères `[PERF]` (11 points dans `process_message_stream`) et `tests/test_perf_message.py`. Deux défauts, tous deux invisibles en régime établi. (1) **`_get_model()` sans verrou** (`modules/memory.py`) — le préchauffage lancé au démarrage et le premier message peuvent demander le modèle d'embeddings EN MÊME TEMPS : le second voyait `_embed_model` encore à `None` et lançait un **second chargement du même modèle**, en concurrence avec le premier pour le disque et le processeur. `threading.Lock` + **double vérification** (test de présence avant le verrou : le régime courant ne paie rien, seuls les appels concurrents du tout premier chargement s'attendent). Vérifié en simulation : 4 appels simultanés → 1 seul chargement, et coût nul une fois le modèle en place. (2) **`_match_documents` appelé DANS la coroutine** (`core/hub.py`, les DEUX chemins) — il calcule un plongement et peut lancer des appels HTTP synchrones vers le réordonnanceur. Exécuté tel quel, il **bloquait toute la boucle asyncio**, donc le serveur entier ; et à froid, le chargement du modèle (plusieurs secondes) s'y ajoutait. Passé par `asyncio.to_thread` sur les deux chemins — **même motif que partout : n'en traiter qu'un, c'est laisser le défaut sur l'autre**. Écartés après vérification : `build_memory_context_permanent_only()` retourne toujours `''` (coût nul), `_match_bibliotheque()` ne fait que du fuzzy local sur un index — ni embedding ni réseau. **HONNÊTETÉ : le gain n'est pas mesuré.** Je ne peux pas exécuter NIMM (ni clé ni serveur) ; ces deux correctifs sont déduits de l'analyse, pas chronométrés. Le script de Laurent permet de le vérifier en conditions réelles. Un test existant tenait `_match_documents` par la forme exacte de son appel : il a détecté le changement, sa règle a été rendue robuste à la forme tout en gardant son intention (les deux chemins). 74 scénarios. |
| 10/08/2026 (4) | **RÉGRESSION VÉCUE : réponse entièrement MUETTE après une recherche web (Anthropic)**. Signalée par Fernando en usage réel : « Content de te retrouver. Je cherche. », puis « Recherche en cours… », puis « NIMM t'a répondu » — et RIEN. DIAGNOSTIC : aucune erreur affichée, donc **aucune exception** (le bloc de rattrapage émet `[ERREUR: …]`) : le flux s'est terminé normalement sans produire un seul caractère. En phase 2 — après l'exécution de l'outil — `process_message_stream` **REDÉCLARE** les outils à Anthropic (`_phase2_tools = NIMM_TOOLS`), ce qui est structurellement obligatoire dès que l'historique contient un `tool_use` et son `tool_result`. Mais le chemin employé alors, `_call_anthropic_stream`, ne sait lire **QUE du texte** : il ignore les blocs d'appel d'outil. Le modèle, autorisé à chercher encore, a redemandé l'outil — dans le vide. **Le commentaire du code tirait déjà cette conclusion pour DeepSeek/Mistral/OpenAI (« ce chemin ne sait pas traiter un deuxième tool_calls, d'où un flux silencieux ») sans la tirer pour Anthropic, le seul à qui l'on repasse les outils.** CORRECTIF DE FOND : `outils_interdits` sur `_call_anthropic_stream` et `call_llm_stream` → les outils restent **déclarés** (on ne peut pas les retirer sans refus de l'API) mais `tool_choice: {'type':'none'}` en **interdit l'usage**. Le modèle répond alors en texte avec ce qu'il a déjà obtenu. Activé en phase 2 uniquement, et seulement quand des outils sont redéclarés. GARDE-FOU INDÉPENDANT DE LA CAUSE : `_avant_phase2` mesure la réponse avant la phase 2 ; si rien n'est venu, NIMM **le dit** et journalise. Une réponse muette est pire qu'une erreur — la synthèse vocale annonce « NIMM t'a répondu » et il n'y a rien à écouter. Ce garde-fou vaut pour tout fournisseur et toute cause future. NB : le chemin NON diffusé (`process_message`) n'a pas ce défaut, `call_llm` sachant lire les appels d'outil. 75 scénarios. |
| 16/08/2026 | **La sortie technique de NIMM était perdue — et de toute façon inaccessible**. Question de Fernando pendant le diagnostic du silence : « comment je fais avec mon lecteur d'écran pour trouver les infos que tu me demandes ? ». Constat : `LANCER_NIMM.bat` démarre uvicorn avec `-WindowStyle Hidden` et **sans aucune redirection** — toute la sortie (`[HUB]`, `[ENGINE]`, `[PERF]`, traces d'erreur) partait dans une fenêtre cachée et disparaissait. Même un utilisateur voyant ne pouvait pas la lire ; au lecteur d'écran, une console défilante est de toute façon impraticable. **Le seul canal de diagnostic du projet était donc inutilisable par son utilisateur principal.** CORRIGÉ : `LANCER_NIMM.bat` redirige vers `nimm.log` (et `nimm.err.log`), avec rotation d'un cran au démarrage ; déjà couvert par `.gitignore`. Route `GET /api/journal-technique?lignes=&filtre=` (bornée à 1000 lignes, filtre insensible à la casse, message explicite si le fichier n'existe pas encore). Panneau « 📜 Journal technique » dans les Réglages, à côté du journal de fonctionnement : champ de filtre (Entrée valide), boutons Afficher et Copier, et surtout une **zone de texte** — navigable ligne à ligne, sélectionnable, copiable au braille, là où une console ne l'est pas. NB : le « Journal de fonctionnement » existant (`add_diagnostic`) reste complémentaire — il consigne les DÉCISIONS expliquées en clair (document écarté, panne de fournisseur, coût, veille, sauvegarde), pas la sortie brute. Son silence depuis le 01/08 avait été pris à tort pour un bug : il n'écrit que sur événement, et aucun ne s'était produit. Vérifié au passage, contre une crainte de ma part : `asyncio.to_thread` **propage** les ContextVar (donc le profil utilisateur) — c'est `threading.Thread` qui les perd, le bug que Laurent avait corrigé dans le préchauffage. Mon passage de `_match_documents` en fil séparé est donc sain. 75 scénarios. |
| 16/08/2026 (2) | **Silence Anthropic, suite : le flux JETAIT la réflexion et AVALAIT ses erreurs**. Le garde-fou posé plus tôt a fait son travail (message à l'écran + trois entrées au journal : « aucun texte en phase 2 »), mais le silence persistait. Retour au parsing du flux Anthropic, et deux défauts MASQUANTS y ont été trouvés — tous deux empêchaient de diagnostiquer. (1) **Seuls les blocs de TEXTE étaient lus** : `data['delta']['text']`, rien d'autre. Or Sonnet 5 et Opus 5 ont la **réflexion adaptative toujours active** et émettent des blocs d'un autre type (`thinking`), purement et simplement jetés. Si la réflexion consomme le budget, il ne reste RIEN à afficher — exactement le défaut que Laurent avait trouvé chez DeepSeek, mais côté Anthropic et sans réglage pour le couper. La réflexion est désormais captée et, si aucun texte n'est sorti, remontée en `__raisonnement__` (que NIMM sait déjà afficher) avec une trace explicite. (2) **`except Exception: continue`** sur chaque ligne du flux : toute erreur de lecture disparaissait sans laisser de trace, ce qui rendait la cause introuvable. Les erreurs sont maintenant comptées et la première est journalisée. (3) Bug annexe : le repli après refus du `cache_control` **rappelait `_call_anthropic_stream` sans transmettre `outils_interdits`** — le silence pouvait donc revenir par ce chemin. Le test ancre les DEUX appels. MÉTHODE : après trois correctifs posés sans jamais voir la cause, le parti pris a changé — rendre le comportement OBSERVABLE plutôt que deviner une quatrième fois. C'est ce que permettent désormais le journal technique (16/08) et ces traces. 75 scénarios. |
| 16/08/2026 (3) | **Silence Anthropic : REPLI SANS OUTILS, après trois correctifs posés à l'aveugle**. Le garde-fou et la lecture de la réflexion n'ont rien changé : toujours aucun texte en phase 2, et pas même de bloc de réflexion. Conclusion : `tool_choice: {'type':'none'}` est vraisemblablement **ignoré** par l'en-tête `anthropic-version: 2023-06-01`, donc le modèle continue de redemander un outil dans un flux qui ne sait pas les lire. CHANGEMENT DE MÉTHODE : cesser de négocier les OPTIONS de l'API et changer la QUESTION. Si la phase 2 reste muette, l'historique est **reconstruit sans aucun appel d'outil** — les messages de rôle `tool` et les `tool_calls` sont retirés, et les résultats obtenus sont **fusionnés dans le dernier message utilisateur** (« Voici le résultat de la recherche… réponds sans utiliser d'outil »). Plus aucun outil n'est alors déclaré (`tools=None`), donc le modèle n'a plus AUCUN moyen d'en redemander : il ne lui reste qu'à répondre. Ce repli ne dépend d'aucune subtilité d'API — ni `tool_choice`, ni version d'en-tête, ni fournisseur. Fusion dans le dernier message plutôt qu'ajout à la suite : deux messages `user` consécutifs sont une forme que tous les fournisseurs n'acceptent pas. Vérifié en simulation : aucun rôle `tool` ni `tool_calls` résiduel, résultats préservés, historique bien formé. Si même ce repli échoue, le message le dit — et le journal aussi. LEÇON : quatre correctifs sur ce seul défaut, dont trois posés sans jamais avoir vu la cause. Le tournant a été d'admettre que je devinais, et de préférer une solution qui ne suppose RIEN du comportement de l'API à une solution élégante qui suppose beaucoup. 75 scénarios. |
| 25/08/2026 | **Mémoire : uniformisation des données, taxonomie fermée, verrous UI, âges précis**. Laurent a demandé une passe d'uniformisation de la vue 🧠 Mémoire. Diagnostic : la base cumulait plusieurs générations de formats — 14 valeurs `type` au lieu de 3, des prédicats hors taxonomie stockés bruts (`normalize_predicat` renvoyait l'inconnu tel quel), des fiches « personnes » factices (`[F]`, pays de la Coupe du Monde, camion de Laurent), des triplés dupliqués (`mere`/`prenom_mere`/`parent` Jeannette), des relations dans le bloc identité, des âges figés et faux (Maïssane « 18 ans » au lieu de 17 — la Règle 4 ne calculait que par année). [modules/memory.py] `normalize_predicat()` devient une LISTE FERMÉE : un prédicat inconnu est rejeté (triplet ignoré, log `⛔`) au lieu d'être stocké brut. Taxonomie étendue (`lieu_naissance`, `origine`, `lieu_etude`, `identifiant_professionnel`, `tarif_consultation`, `abonnement`, `compte_joint`, `mutuelle`, `interet`, `questionnement`, `theorie`, `frere_ou_soeur`, prédicats PoE) et nouvelles normalisations (`medecin_traitant`→`medecin`, `telephone`→`tel_portable`, `possession`→`equipement`, `etablissement_scolaire`→`ecole`, `comportement`→`trait`, `benevolat`→`engagement`). Règle 4 corrigée : âge calculé avec précision jour/mois (`_parse_date_naissance`/`_age_depuis_naissance`), l'âge ne progresse qu'après l'anniversaire. `_add()` accepte type/memoire_type (âges/anciennetés inférés en `trait`). Nouvelle fonction `unlock_memory()`. [main.py] `/api/memory/triplets` expose `locked` ; routes `POST /api/memory/{key}/lock` et `/unlock`. [frontend/app.js] bouton 🔒/🔓 sur chaque ligne mémoire (verrouiller/déverrouiller à la main) ; libellés de catégories `croyances` (🕯️) et `amities` (🤝) ajoutés. [frontend/index.html] cache-busting `20260825-memoire`. NETTOYAGE DES BASES (profils laurent, nadia, maya, mei, innes) : sujets parasites et personnalités publiques sans lien supprimés, `type` reclassé en 3 valeurs, relations sorties du bloc identité, `date_naissance`/`lieu_naissance`/`age` en tête de fiche, âges recalculés, structure familiale réécrite avec les vrais prénoms (Nadia → enfant Innès/Maïssane/Maya, Laurent conjoint Nadia) + nuance belles-filles (`beau_parent`, contexte explicite) et `origine = né sous X` restaurée après erreur de purge ; faits familiaux confirmés verrouillés 🔒 (14 dans la base de Laurent, 9 dans celle de Nadia, via `settings.memory_locks`). Sauvegardes avant nettoyage conservées dans `data/*.bak-20260825*`. |
| 25/08/2026 (masques privés) | **Masques privés par compte** — un masque peut désormais être réservé à un profil avec le champ `owner` (id, ex. `"laurent"`) dans son JSON. [main.py] `list_masks()` filtre : un masque privé disparaît du sélecteur pour les autres comptes. [core/hub.py] `load_mask()` refuse un masque privé aux non-propriétaires (repli `lia.json`, log `🔒`) et indexe son cache par `(mask_id, utilisateur)` pour ne jamais servir le masque d'un profil à un autre. Masque `iris_deepseek.json` passé en privé (`owner: laurent`). ARCHITECTURE.md : section Modes de personnalité documentée. |

 

---

## Conversation Live, et le mode fantôme qui change de place (26/08/2026)

### Le constat qui a lancé le chantier

Fernando, après plusieurs semaines d'usage : le bouton « Mode fantôme » de la
barre du haut ne pouvait être actionné qu'une fois le fil ouvert — donc, en
pratique, après que les premiers échanges avaient déjà été écrits. La promesse
« aucune trace conservée » ne tenait pas à l'endroit où on la faisait.

Deux mouvements, donc :
1. le réglage **descend** dans la création du fil, là où il peut tenir parole ;
2. la place libérée dans la barre, et le raccourci **Alt+F**, vont à une
   fonction qui manquait : **parler à NIMM et pouvoir le couper**.

### Le mode fantôme à la création

- `ThreadCreate` accepte `ghost`. `POST /api/threads` inscrit le fil dans
  `ghost_threads` **avant** que le moindre message existe.
- `_add_to_ghost_list()` — symétrique de `_remove_from_ghost_list()` qui
  existait déjà. Ne perd pas les autres fils, ne crée pas de doublon, et
  reconstruit une liste illisible plutôt que de ne rien protéger.
- La case vit dans la modale « Nouveau fil », **hors** du bloc « Options
  avancées ». Volontairement : une décision de confidentialité ne se cache pas
  derrière un repli, surtout au lecteur d'écran, qui devrait alors déplier pour
  la trouver. Un test l'ancre.
- La case repart **décochée** à chaque ouverture : ne rien conserver reste un
  choix explicite, jamais un reste de la fois précédente.
- La même case sert dans « Paramètres du fil » pour basculer un fil déjà
  ouvert — c'est le seul endroit qui reste depuis que le bouton a disparu. Le
  texte d'aide y change, parce que la promesse n'est pas la même : activer
  après coup n'efface pas ce qui est déjà écrit, et le dire vaut mieux que de
  laisser croire le contraire.
- La route `/ghost` est une **bascule**, pas une affectation : l'interface ne
  l'appelle que si l'état a changé, sinon elle mettrait le fil dans l'état
  inverse de celui demandé.

### La conversation Live — `modules/live.py`

**Ce qui distingue ce mode de `tts.py` + `stt.py`.** La chaîne classique est
séquentielle : enregistrer, transcrire, interroger, synthétiser, jouer. Chaque
maillon attend le précédent, et le total tourne autour de cinq secondes. C'est
utilisable, mais ce n'est pas une conversation : on ne coupe pas la parole à
quelqu'un qui met cinq secondes à commencer sa phrase.

**Deux moteurs, et le second n'est pas un luxe.**

| Moteur | Comment | Latence | Interruption |
|---|---|---|---|
| `gemini` | Live API, audio bidirectionnel natif (WebSocket) | ~1 s | vraie, gérée par Google |
| `chaine` | Whisper local + LLM du fil + voix TTS de NIMM | 3 à 6 s | approximative |

Le repli existe parce que sans lui, quelqu'un sans clé Gemini n'aurait rien du
tout. Sa faiblesse est écrite dans l'interface plutôt que masquée.

**Décisions de conception, et leurs raisons.**

- **La clé ne sort pas du serveur.** L'interface parle à NIMM, NIMM parle à
  Google. Le raccourci « le navigateur se connecte directement » est plus
  rapide à écrire et met la clé dans la page — donc dans l'historique, dans les
  outils de développement, et dans toute extension installée. Écarté. Un test
  vérifie que l'adresse de Google n'apparaît nulle part dans `app.js`.
- **Les deux transcriptions sont demandées, toujours.** `inputAudioTranscription`
  et `outputAudioTranscription`, deux objets vides dont c'est la *présence* qui
  compte. Sans elles, une conversation vocale ne laisse rien de lisible, et
  devient inutilisable sur un afficheur braille.
- **`construire_setup()` est une fonction pure**, donc testée sans ouvrir de
  socket. C'est important : la configuration d'une session Live **n'est pas
  modifiable une fois la connexion ouverte**. Une faute ici ne coûte pas un
  message, elle coûte la session entière.
- **`activityHandling` est écrit** alors que sa valeur est déjà le défaut. Un
  défaut non écrit est un défaut qui change un jour sans prévenir.
- **`interpreter()` est pure elle aussi**, et rend toujours une *liste* : un
  seul message de Google peut porter une interruption, deux transcriptions et
  du son. Elle place **l'interruption en premier**, quel que soit son rang dans
  le message d'origine — l'interface doit vider sa file de lecture avant tout
  le reste, sinon on entend la fin d'une phrase déjà annulée.
- **Un message illisible produit une erreur, jamais un silence.** Et si Google
  demande un outil alors qu'aucun n'est déclaré, c'est dit. Leçon directe de la
  réponse muette : ce qui n'est écrit nulle part coûte trois séances.

### Côté navigateur

- Deux contextes audio **séparés** : entrée à 16 kHz, sortie à 24 kHz. Ce sont
  deux horloges ; les mélanger obligerait à rééchantillonner à la main, avec le
  grésillement qui va avec.
- Les morceaux reçus sont mis **bout à bout sur une horloge** (`_liveProchain`) :
  ils arrivent plus vite qu'ils ne se jouent, et se superposeraient tous à
  l'instant zéro.
- Couper la parole **vide** la file, ne la met pas en pause : reprendre plus
  tard la fin d'une phrase annulée n'aurait aucun sens dans un dialogue.
- `echoCancellation` est indispensable — sans elle, NIMM s'entend parler et se
  coupe lui-même en boucle.
- Capture par `AudioWorklet` chargé depuis une **URL de données**, pour que NIMM
  reste en un seul fichier de script ; repli sur `ScriptProcessor`, déprécié
  mais universel.

### L'accessibilité, et le point contre-intuitif

**La transcription ne s'annonce PAS toute seule.** Un `aria-live` la ferait lire
par le lecteur d'écran *pendant que NIMM parle* : deux voix simultanées, et plus
rien de compréhensible. Elle vit donc dans un `<textarea readonly>` que l'on
parcourt, relit et copie quand on veut — au braille, en silence.

Seul **l'état** (« À toi de parler », « NIMM parle », « Tu as coupé NIMM »)
est annoncé : c'est court, et ça se glisse entre deux phrases.

Autres points : le curseur de lecture ne défile pas si l'on est en train de
relire ; Échap raccroche ; Alt+M coupe le micro ; le focus revient d'où il
venait ; un champ permet d'**écrire au lieu de parler** sans quitter la session,
pour un nom propre ou une adresse qui passe mal à l'oral.

### Confidentialité

`modules/live.py` n'importe **aucune** fonction d'écriture : la garantie est
structurelle, pas seulement promise dans un commentaire, et un test l'ancre.
La transcription reste en mémoire du navigateur ; elle ne touche le disque
qu'après une question posée **une fois, à la fin**, dont le défaut est de ne
rien garder. Le moteur `chaine` s'appuie sur un fil **fantôme** (qui n'enregistre
donc aucun message) détruit au raccroché.

### Deux défauts trouvés en chemin

- **`load_mask()` se repliait sur `lia.json`**, un masque personnel **exclu du
  dépôt** (il figure dans la liste d'exclusion de synchronisation). Sur toute
  machine autre que celle où il a été créé — un clone neuf, la machine de
  Laurent — le repli visait donc un fichier absent, et la seconde ouverture
  levait **hors** du rattrapage.
  NIMM ne répondait alors plus du tout. Repli refait sur le premier masque
  réellement présent, avec un masque minimal en dernier recours.
- **Deux caractères écrits en latin-1** dans une greffe binaire de `app.js`. Le
  contrôle de syntaxe JavaScript passait, la page se chargeait, et le fichier
  n'était plus lisible en UTF-8. D'où un nouveau test qui balaie **tous** les
  fichiers sources (167 aujourd'hui) et refuse le moindre octet non conforme.
  C'est le genre de faute qu'une relecture ne voit pas et qu'une machine voit
  en une seconde — et c'est exactement pour cela qu'il est permanent.

### Ce qui n'a pas été essayé pour de vrai

Ni le moteur Gemini Live, ni le repli Whisper n'ont été éprouvés au micro :
aucune clé, aucun micro de mon côté. Les parties pures sont testées, le contrat
interface/serveur est vérifié, le reste attend un vrai essai.

Tests : 83 scénarios (`tests/test_coanimm_agentique.py`).

---

## Les outils de NIMM dans la conversation Live (26/08/2026, second lot)

### La question qui a lancé le lot

Fernando, juste après le premier lot : « si j'utilise l'option via Gemini Live,
tout se fera via Gemini — les recherches, le raisonnement ? »

Oui, et c'était le compromis que je n'avais pas assez souligné. Sans outils
déclarés, une session Live donne **un Gemini rapide qui te connaît**, pas
**NIMM** : il part avec la mémoire longue, le prénom et le masque, mais il est
coupé de la recherche web, de la base de connaissances, du carnet, de l'agenda
et des vingt-cinq outils.

### Ce qui a été trouvé en ouvrant le capot — le vrai sujet du lot

`_execute_tool()` commençait par :

```python
query = args.get('query', '').strip()
if not query:
    return '[Aucun résultat — paramètre query vide]'
```

Ce garde était **inconditionnel** et placé **avant tout aiguillage**. Or dix des
vingt-cinq outils n'ont pas de paramètre `query` :

`get_weather` (city), `run_code` (code), `write_file` (filename),
`geocode_address` (address), `extract_url_content` (url), `describe_image`
(url), `get_exchange_rate` (amount), `get_jours_feries` (year),
`get_country_info` (country), `search_acceslibre` (name/city).

Ils étaient déclarés au modèle, appelés par lui, et répondaient invariablement
« paramètre query vide » **sans jamais atteindre leur branche**. Le modèle, lui,
ne proteste pas : il enchaîne sur autre chose. Rien dans l'interface, rien dans
les journaux, rien à voir — seulement quelque chose qui n'arrivait jamais.

C'est le genre de défaut qu'aucune relecture ne trouve. Celui-ci est sorti
parce qu'il fallait **réutiliser** la fonction ailleurs. Confirmation, encore,
que le code qu'on exécute en dit plus que le code qu'on relit.

Correction : le garde ne s'applique qu'aux outils qui déclarent vraiment
`query`, et la liste se **déduit des déclarations** (`_outils_exigeant_query()`)
au lieu d'être écrite à la main — sans quoi elle vieillirait au premier outil
ajouté.

### La traduction vers la Live API

`outils_pour_live()` — fonction pure, donc vérifiable sans réseau, et il le
faut : une déclaration mal formée est refusée **à l'ouverture de la session**,
pas au moment de l'appel, et emporte donc toute la conversation.

- NIMM déclare au format OpenAI (`{'type':'function','function':{…}}`), Google
  attend une liste plate de `functionDeclarations` dans **une seule** entrée
  `tools`.
- Les types restent en **minuscules** : c'est la forme employée par la
  documentation REST de Google, et déjà celle de NIMM.
- Un `required` nommant un paramètre inexistant est nettoyé.
- Un objet **sans propriété** fait échouer la déclaration : on n'envoie alors
  aucun schéma plutôt qu'un schéma vide.

### Ce qui est écarté, et pourquoi ce n'est pas un oubli

`run_code` et `write_file` restent dehors :

- une session Live **ne conserve rien** ; y produire un effet durable sur le
  disque serait contradictoire, et invisible dans la transcription ;
- CoaNIMM demande l'accord **capacité par capacité**, dans une fenêtre qu'on ne
  peut ni lire ni atteindre au milieu d'une conversation parlée.

On ne bricole pas une approbation à la voix : on ferme la porte, et on l'écrit.
Vingt-trois outils en lecture restent disponibles.

### L'exécution, et le piège qu'elle contenait

L'outil tourne dans une **tâche à part** (`create_task`). L'attendre dans la
boucle de réception arrêterait la lecture des paquets venant de Google — donc
la voix — pendant toute sa durée. Mieux vaut un silence pendant qu'il travaille
qu'une parole hachée.

Trois garde-fous :

- **un nom jamais déclaré ne s'exécute pas** — la règle protège autant d'une
  dérive du modèle que d'un outil écarté exprès ;
- **`toolCallCancellation`** : si l'on coupe NIMM pendant qu'un outil tourne,
  sa réponse n'est pas renvoyée — elle relancerait une phrase qu'on venait
  justement d'interrompre ;
- **les tâches en cours sont annulées à la fin de la session**, sinon elles
  écriraient dans une connexion déjà fermée.

### L'annonce, et pourquoi elle est double

Un outil coûte une à deux secondes **au tour qui l'emploie**. Pendant ce temps,
NIMM se tait. Dans une conversation parlée, un silence inexpliqué ressemble à
une panne.

Le passage est donc **annoncé dans l'état** (« NIMM consulte le web… ») **et
écrit dans la transcription**, sur sa propre ligne, entre crochets. En relisant
au braille, on distingue d'un coup ce que NIMM a **dit** de ce qu'il est allé
**chercher**. La conservation en fil normal garde cette distinction.

Les noms sont **traduits en français** : `search_acceslibre` ou
`get_jours_feries` ne veulent rien dire à l'oreille. Un outil absent de la table
est annoncé sous son nom brut plutôt que passé sous silence — et un test
signale l'oubli d'étiquette.

### Une course corrigée avant d'être vue

La case « Donner ses outils à NIMM » était envoyée sans attendre
(`fetch(...).catch()`), puis la session s'ouvrait aussitôt. Le serveur lit ce
réglage **au moment de configurer la session** : la requête arrivait parfois
après, et la case était sans effet une fois sur deux. L'enregistrement est
désormais **attendu**.

Tests : 86 scénarios. Les contrôles de ce lot ont été éprouvés sur des sources
simulées (garde restauré, outil d'écriture laissé passer, schéma vide, étiquette
manquante) : les quatre défauts sont bien vus.

---

## Manipuler une image, et le raccourci du mode Live (28/08/2026)

### Le raccourci

`Alt+F` ne convenait pas — trop proche des raccourcis du navigateur. La
conversation Live rejoint **`Alt+Maj+K`**, la famille où vivent déjà tous les
panneaux (`Alt+Maj+F` fils, `A` agenda, `M` mémoire, `G` galerie, `E`
enrichissement, `P` paramètres, `O` promptothèque, `R` recherches, `T` CoaNIMM,
`U` musique, `S` saisie, `I` studio). `Alt+F` est rendu.

Traité **à part** de la table `SHORTCUTS` plutôt qu'ajouté dedans : le bouton
sert aussi à **raccrocher** quand une conversation est en cours, et il ne faut
alors pas envoyer le focus dans une modale fermée.

Un test relève désormais les deux mécanismes (table et cas particuliers) et
**refuse qu'une lettre soit attribuée deux fois** — un doublon ferait gagner le
premier arrivé, en silence. Treize lettres restent libres.

### « Manipuler une image » — d'où vient l'idée

Du dossier `dossier_papillons` de Fernando, où **les noms de fichiers étaient
les consignes** : « Il faut garder le papillon qui est au premier plan, posé
sur un bras, mais si possible sans voir le bras, et surtout enlever la dame en
arrière-plan avec son sac ».

En relisant ce dossier, une chose saute aux yeux : le travail était de **deux
natures**, et les confondre serait une faute.

| | Nature | Exemple | Qui le fait |
|---|---|---|---|
| Exacte | découper, transformer | recadrer au carré, pivoter, agrandir, éclaircir | **la machine**, au pixel près |
| Inventive | imaginer ce qui manque | enlever la dame, effacer un mur, une barre de fer | **le modèle**, qui redessine |

Confier un recadrage à un modèle génératif est une mauvaise idée : il ne
**découpe** pas, il **redessine**. Sur une photo de famille, tous les pixels
changent, et les visages avec. Inversement, aucune bibliothèque locale ne fera
disparaître la dame au sac.

### `modules/retouche.py`

- **`analyser(consigne)`** — fonction pure. Lit la phrase, reconnaît les
  opérations exactes (rotation, redressement EXIF, miroir, recadrage par ratio
  ou par marge, échelle, largeur imposée, luminosité, contraste, netteté, noir
  et blanc), repère les marqueurs inventifs, et tranche.
- **Règle du mélange** : si la consigne contient les deux natures
  (« recadre et enlève la dame »), **tout** part au modèle. Faire la moitié
  localement puis l'autre moitié autrement donnerait un résultat dont personne
  ne saurait dire ce qu'il contient.
- **Exception nécessaire** : « enlève les bords blancs » est un **rognage**,
  pas une invention. Sans elle, le mot « enlève » suffisait à envoyer un simple
  recadrage chez le modèle. Elle est testée **avant** les marqueurs inventifs.
- **Nuance d'intensité** : « un peu », « beaucoup », « légèrement » modulent le
  facteur. Un test vérifie que « beaucoup » fait plus que « un peu ».
- Le champ **`raison`** n'est pas décoratif : c'est ce qui sera lu à
  l'utilisateur. Il est toujours rempli, y compris quand la consigne est vide.

### Ce qui est dit du résultat — et c'est tout le sujet

Fernando ne voit pas l'image. **La phrase qui la décrit EST le résultat.** Le
panneau en produit trois, dans un champ de texte copiable :

1. **la voie** — « Retouche EXACTE, faite sur ta machine » ou « Image
   REDESSINÉE par le modèle : tous les pixels ont changé » ;
2. **le journal** — les opérations réelles, avec dimensions de départ et
   d'arrivée, et le **poids** (le PNG sans perte pèse plusieurs fois le JPEG
   d'origine : le dire évite la surprise) ;
3. **la description** — ce que NIMM **voit** dans l'image obtenue.

La description part des **octets obtenus**, jamais de la consigne. C'est la
règle du texte alternatif honnête, corrigée le 29/07 pour les images créées et
appliquée ici aussi : servir la demande à la place de la description, c'est
répondre à côté sans que personne puisse s'en apercevoir. Le commentaire du
modèle est rendu **séparément**, sous son propre nom, pour qu'on ne le prenne
pas pour une description. Et une description absente est **dite**.

La voie est en outre annoncée **avant** de lancer, pendant qu'on tape : savoir
si l'image sera découpée ou redessinée change la confiance qu'on lui accorde.

### Deux détails qui comptent

- **PNG systématiquement en sortie.** Réencoder une photo en JPEG à chaque
  retouche la dégrade un peu plus, et sur une série de reprises successives
  cela finit par se voir. Le bouton « Repartir de ce résultat » rend ces
  reprises normales : le prix du sans-perte est donc justifié.
- **Pillow travaille en bloquant** : l'appel passe par `asyncio.to_thread`,
  sinon un agrandissement de grande image fige tout le serveur.

### Ce qui n'est PAS fait, et pourquoi

Le dossier papillons employait **Real-ESRGAN** (67 Mo de poids) pour agrandir
sans flou. Ce n'est pas repris : ce serait `torch` et des centaines de Mo pour
une fonction ponctuelle. L'agrandissement local est un simple rééchantillonnage
LANCZOS, et le journal **le dit** — « agrandissement simple, sans détail
inventé ». Ne pas le dire aurait été laisser croire à mieux.

### Deux défauts trouvés par l'usage, dans la minute

**Le focus ne suivait pas l'ouverture d'un panneau.** Fernando : « je vois que
le focus n'est pas déplacé quand j'active le bouton Galerie d'images ». Le
panneau s'ouvrait, mais le focus restait sur le bouton : au lecteur d'écran,
rien ne se passe.

La cause tenait à l'histoire du code. Le déplacement du focus n'existait que
dans le gestionnaire de **raccourci** `Alt+Maj`. Chaque bouton avait son propre
gestionnaire de **clic**, écrit à un moment différent, et aucun ne s'en
occupait. Onze panneaux, onze occasions d'oublier — et onze corrections auraient
laissé le douzième derrière.

Corrigé **par délégation**, en une fois, à partir de la table qui recense déjà
les panneaux. La délégation n'est pas un raffinement : trois de ces boutons
(mémoire, promptothèque, recherches) **n'existent pas dans la page**, ils sont
créés par `renderSidebar()` qui les recrée à chaque rendu — un gestionnaire posé
sur l'élément disparaîtrait avec lui.

Ajouté au passage : à la fermeture, **le focus revient d'où il venait**. La
fermeture passe par plusieurs chemins (croix, clic à côté, Échap, bouton
bascule) ; plutôt que de les suivre un par un, on observe la classe du panneau.

**« Manipuler une image » n'était pas là où on le cherche.** Fernando l'a
cherché dans la **galerie**, et c'est logique : c'est l'endroit où l'on pense
aux images qu'on possède déjà. L'outil vit dans le studio, mais rien n'oblige à
ce que ce soit la seule porte. La galerie en ouvre une, qui ferme la galerie,
ouvre le studio, **déplie le volet** et y met le focus — arriver sur un titre
fermé ressemble à une impasse au lecteur d'écran.

Tests : 91 scénarios. Les contrôles de ce lot ont été éprouvés sur sources

simulées (consigne déguisée en description, absence de description tue, Pillow
dans la boucle, recadrage envoyé au modèle pour rien) : les quatre défauts sont
bien vus.

---

## Deux défauts trouvés en cherchant un bouton (28/08/2026, soir)

### La question

Fernando : « il me semblait que fut un temps il y avait aussi un moteur pour
générer une image, une vidéo, et je ne vois plus rien de tout ça : c'est
normal ? »

Rien n'avait été retiré. Le studio vit dans le menu « + » depuis le 30/07 —
mais le nom accessible de ce bouton était **« Ajouter »**. L'infobulle disait
bien « Ajouter un fichier, créer une image ou une vidéo », seulement un
`aria-label` **écrase** le `title` pour le lecteur d'écran. La porte existait,
son écriteau était faux.

Corrigé, avec une contrainte que Fernando avait lui-même posée le 30/07 : ces
boutons sont traversés en permanence, un nom de cinquante caractères y coûte du
temps à chaque passage. La première correction faisait 48 et 71 caractères — le
test de longueur l'a refusée sur-le-champ. Retenu : **« Fichier, image ou
vidéo »** (23) et **« Studio image, vidéo, retouche »** (29).

Ajouté au passage : `aria-expanded` sur le bouton de menu, **accroché à la
classe** plutôt qu'aux cinq endroits qui ouvrent ou ferment le menu. Un
attribut posé une fois pour toutes mentirait dès la première ouverture.

### Le défaut trouvé en chemin, et il est plus grave

En vérifiant pourquoi l'entrée du studio pouvait être masquée, ceci est apparu
dans `main.py` :

```python
class ApiKeysSetting(BaseModel):
    anthropic:  Optional[str] = None
    deepseek:   Optional[str] = None
    ...          # neuf champs, écrits à la main
```

Le catalogue `core/services.py` en compte **quinze**. Six services n'étaient
pas déclarés : `groq`, `cerebras`, `exa`, `cohere`, `voyage`, `jina`.

Or **Pydantic ignore en silence un champ qu'il ne connaît pas**. L'interface
envoyait la clé Groq, le serveur répondait `{"status": "ok"}`, et rien n'était
enregistré. **Groq et Cerebras étaient inutilisables depuis leur câblage du
30/07** — déclarés partout, présents dans les listes, sans aucun moyen de leur
donner une clé.

La même énumération figée servait à la **lecture** : l'interface croyait ces
clés absentes et grisait leurs options même lorsqu'elles existaient.

Et un troisième décalage du même genre : la page demandait
`data-needs-key="stability"` quand le catalogue dit `stability_ai`. L'option
restait grisée pour toujours, sans que rien ne le signale.

Les deux routes se **déduisent** désormais du catalogue, et le modèle accepte
tout champ dont l'identifiant y figure. La réponse à l'enregistrement dit
maintenant **quelles clés ont été retenues** — c'est précisément ce qui
manquait pour s'apercevoir que six services partaient à la poubelle.

### Le motif, pour la troisième fois

Adresses de fournisseurs dupliquées trois fois (30/07), six listes de
fournisseurs oubliées dans `app.js` (10/08), et maintenant les clés. À chaque
fois : une énumération recopiée à la main, qui vieillit sans rien dire. À
chaque fois la même correction — **une table, et tout le reste s'en déduit** —
et un test qui ancre la dérivation plutôt que le contenu.

Le nouveau test vérifie aussi que **chaque `data-needs-key` de la page désigne
un service réel**. Un nom qui ne correspond à rien ne lève pas : il grise, en
silence, pour toujours.

Tests : 93 scénarios.

---

## Le studio fusionne dans le panneau Images (28/08/2026, troisième passe)

### Trois fois au même endroit

Fernando a cherché la création d'image et de vidéo **dans la galerie** trois
fois de suite :

1. « Si c'est dans le menu galerie, je ne vois rien de tout ça » ;
2. « Il me semblait qu'il y avait aussi un moteur pour générer une image, une
   vidéo, et je ne vois plus rien » ;
3. « Si je dois trouver d'autres choses que le studio dans le popup galerie
   d'images, ça n'a pas marché ».

Après la deuxième, j'ai ajouté un **bouton de renvoi** de la galerie vers le
studio. C'était traiter le symptôme. Une passerelle ne répare pas un mauvais
rangement : elle l'avoue.

### Ce que le va-et-vient a coûté

Le studio a vécu dans la barre du haut, puis derrière le menu « + » (30/07,
pour réduire une redondance que Fernando avait lui-même signalée), et enfin
dans le panneau Images (28/08). Deux déménagements, une passerelle inutile, et
trois signalements — parce qu'à chaque fois j'ai raisonné en termes
d'**organisation du code** (« le + est là où se prennent les décisions de
création ») plutôt qu'en termes de **réflexe de l'utilisateur** (« quand je
pense image, je vais aux images »).

### L'état d'arrivée

| Porte | Raccourci | Ce qu'elle tient |
|---|---|---|
| **Images** | Alt+Maj+G | galerie, créer une image, créer une vidéo, manipuler une image |
| **+** (zone de saisie) | — | joindre un fichier, créer une image DANS la conversation, document Vibe |

Le partage n'est plus « consulter / produire » mais « ce qui s'ajoute au
message que j'écris » contre « ce qui produit et conserve des fichiers ».
`plus-imagegen` reste dans le « + » : il préfixe la zone de saisie, c'est un
geste de conversation, pas de production.

Quatre entrées deviennent deux. `Alt+Maj+I` est rendu.

### Ce que la fusion a failli casser

Le risque propre à ce genre de déménagement : le code survit, la page change,
**et rien ne lève**. Les fonctions cessent simplement de répondre.

C'est exactement ce qui s'est produit : en retirant le câblage de la
passerelle, j'ai emporté **tout le corps de `_retoucheCabler()`**. Le panneau
de retouche n'écoutait plus rien. Le contrôle du contrat interface/serveur l'a
signalé dans la minute — « `/api/retouche/options` ajoutée sans être branchée ».

Deux tests ont par ailleurs vu leur **règle vieillir**, et ont été réécrits
plutôt que contournés :
- celui qui exigeait `id="plus-studio"` dans le menu ;
- celui qui exigeait le mot « vidéo » dans le nom du bouton « + » — un nom qui
  promet plus qu'il ne donne fait perdre autant de temps qu'un nom trop pauvre.

Le nouveau test vérifie qu'**aucun élément cherché par le script n'a disparu
de la page**, et que le corps de `_retoucheCabler` n'est pas vide.

Tests : 94 scénarios.

---

## La mise à jour annonçait le contraire de la vérité (31/08/2026)

### Comment on y arrive

Demande de Fernando : « je pense que dans les .md à la racine on a consigné des
choses à faire : analyse et dis-moi ce qu'on pourrait faire ». Le BACKLOG date
du 9 juin. Plutôt que de le lire, il a été **vérifié dans le code** — et
l'écart est instructif :

| Ligne du backlog | Réalité du code, 31/08 |
|---|---|
| Refonte mémoire A→G | 5 sur 7 déjà faites |
| Fenêtre active + carnet progressif | fait le jour même de l'écriture |
| Export, phase 2 | devenue possible : `write_file` était mort jusqu'au 28/08 |
| Migration Git pour Éric et Nando | **périmée** : `/api/update` fait déjà le travail, sans Git |

Un backlog non vérifié coûte plus qu'il ne rapporte : il fait travailler sur
des choses faites, et il cache celles qui ne le sont pas.

### Ce que la vérification a mis au jour

`POST /api/update` télécharge l'archive GitHub et remplace les fichiers. Puis
l'interface annonçait : « ✅ Mise à jour appliquée ! Rechargement dans 3
secondes… ».

**C'est faux sur les trois quarts du logiciel.** Python a déjà chargé
`main.py`, `core/` et `modules/` en mémoire : les remplacer sur le disque ne
change rien au processus en cours. Seuls les fichiers statiques — page, script,
feuille de style — sont relus par le navigateur.

Le résultat est une **interface neuve sur un serveur ancien**. C'est exactement
la panne « contrat interface / serveur » que nos tests traquent depuis juillet,
sauf qu'elle se produit chez l'utilisateur, à l'exécution. Le lot de cette
semaine l'illustre : la nouvelle page appelle `/api/live/ws` et
`/api/retouche/appliquer`, que l'ancien serveur ne connaît pas.

Et si la version exige une bibliothèque de plus — **Pillow** pour la retouche,
**websockets** pour le mode Live, tous deux ajoutés cette semaine — personne ne
l'installe. Les modules le disent honnêtement à l'usage, mais après coup.

### Ce que la route rend maintenant

- **ce qui a changé** : seuls les fichiers réellement différents sont recopiés
  (`filecmp`), sans quoi le compte vaudrait toujours la totalité du dépôt ;
- **s'il faut relancer** : la route distingue le code serveur (`main.py`,
  `core/`, `modules/`) des fichiers statiques ;
- **les bibliothèques apparues**, nommées, avec la commande à taper ;
- et elle ne touche plus aux fichiers qui appartiennent à la machine
  (`nimm.log`, `.env`), qu'elle écrasait avec ceux du dépôt.

L'archive est décompressée **avant** toute copie : une archive abîmée ne doit
pas laisser l'installation à moitié remplacée. C'était déjà le cas ; le test
l'ancre désormais.

### Côté interface

Plus de rechargement automatique — il donnait à croire que tout était actif. Le
message du serveur est affiché tel quel, **annoncé au lecteur d'écran**
(l'instruction « relance NIMM » n'existe pas si on ne l'entend pas), la liste
des fichiers est **copiable**, et le bouton devient « Relance NIMM pour
appliquer » quand c'est le cas.

### Une bévue à consigner

La première tentative d'écrire cette entrée a été **avalée en silence** : mon
garde-fou testait la présence de la phrase-titre, or je venais de l'écrire dans
le renvoi du backlog. Le script a conclu « déjà présent » et n'a rien fait —
sans rien afficher, puisque le message de confirmation était à l'intérieur du
`if`. Deux leçons : garder sur une chaîne qui n'existe QUE dans le bloc ajouté,
et faire dire au script ce qu'il a fait **dans les deux cas**, pas seulement
quand il agit.

Tests : 95 scénarios.
---

## coaNIMM s'arrêtait au milieu du travail (01/09/2026)

### Un "<" et puis plus rien

« Il me dit qu'il travaille, mais il ne fait rien. » Laurent demandait à
coaNIMM de convertir un `.svg` en `.png` : le modèle confirmait le chemin du
fichier, annonçait qu'il lançait la conversion — et s'arrêtait net, parfois
sur un simple `<` orphelin affiché à l'écran. Il fallait relancer la
conversation pour voir la suite.

Deux symptômes, une seule cause : **coaNIMM n'avait le droit d'utiliser qu'un
seul outil par tour de parole.** Le code avait été construit ainsi
volontairement — un commentaire de l'époque explique qu'autoriser un second
appel d'outil provoquait un flux muet ou coupé en pleine phrase. Le
contournement retenu à l'époque avait été de **retirer les outils** dès le
deuxième tour plutôt que de réparer l'enchaînement.

Or une tâche réelle demande souvent plus d'une étape : lister le fichier,
*puis* l'exécuter. Privé de la possibilité de rappeler un outil normalement,
DeepSeek tentait parfois d'en écrire un en texte brut (un format spécial du
modèle, commençant par `<`) — et c'est ce texte mal formé, coupé entre deux
paquets du flux, qui laissait fuiter le `<` avant de couper l'affichage.

### La boucle agentique bornée

coaNIMM redonne maintenant la main au modèle **avec les outils toujours
actifs** après chaque exécution, façon agent Cline : il peut enchaîner
plusieurs appels à la suite, jusqu'à `_MAX_TOOL_LOOPS = 4`. Si le plafond est
atteint sans que le modèle ne conclue de lui-même — erreur de raisonnement,
boucle sur lui-même — coaNIMM s'arrête proprement et le dit : « ⚠️ Je m'arrête
là après plusieurs étapes à la suite — dis-moi si je dois continuer. » plutôt
que de rester silencieux.

Le repli sans outils (dernier recours si même la boucle ne produit rien) est
conservé tel quel.

### Un oubli débusqué en cours de route

Le chemin utilisé par la boucle (`call_llm_stream_with_tools`) accumulait déjà
la chaîne de pensée des modèles de raisonnement (`reasoning_content`) mais ne
l'avait **jamais émise** — contrairement à l'ancien chemin de phase 2. Sans
correction, la boucle agentique aurait fait disparaître l'affichage du
raisonnement replié dans les échanges concernés. Ajout du `yield` manquant
côté `engine.py`, et de la branche correspondante côté `hub.py`.

### Une fusion au passage

Le merge avec la branche de Nando a touché deux fichiers sans lien avec la
boucle : `index.html` et un test de cache-busting. Le test de Nando remplace
une valeur figée (`v=20260829-2`, qui cassait à chaque changement de numéro)
par une vérification de **forme** — un numéro daté doit exister sur `app.js`
ET sur `styles.css`. En résolvant le conflit, `styles.css` référençait encore
l'ancien numéro pendant que `app.js` avait le nouveau : navigateur servant un
CSS périmé depuis son cache pendant que le JS était à jour. Harmonisé sur
`20260831-maj`.

Tests : 96 scénarios.
---

## Persistance des images dans le fil, image de référence au Studio, et trois pannes Google (03/09/2026)

### Le backlog qui attendait

La persistance des images générées était en tête de backlog depuis un moment :
une image générée dans le fil disparaissait (remplacée par du texte brut) à la
réouverture du fil, alors qu'elle restait bien dans la galerie. Deux chemins
génèrent des images dans une conversation — le tag `%%IMAGE:%%` (traité côté
`core/hub.py`) et le bouton dédié 🖼️ (entièrement côté `frontend/app.js`) —
et les deux souffraient du même défaut : le fichier sauvegardé n'était jamais
relié au message stocké en base.

### La persistance : deux chemins, un même principe

Le principe retenu : le message assistant stocké en base porte une ligne
`Fichier : <nom>`, et l'affichage sait la reconnaître.

- [core/database.py] `update_last_assistant_image(thread_id, filename)` —
  concatène `\nFichier : {filename}` au dernier message assistant d'un fil.
- [main.py] `POST /api/images/save` appelle cette fonction quand `thread_id`
  est fourni — c'est le cas du chemin `%%IMAGE:%%`, où hub.py a déjà écrit le
  message assistant *avant* que le navigateur ne confirme la sauvegarde.
- [frontend/app.js] Chemin bouton 🖼️ dédié : reséquencé — le message
  utilisateur part immédiatement, mais le message assistant n'est écrit
  **qu'après** confirmation de `/api/images/save`, avec le nom de fichier
  déjà dans son contenu (ce chemin connaît le filename avant d'écrire, pas
  besoin du relais serveur).
- [frontend/app.js] `_extractGeneratedImage()` + court-circuit en tête de
  `_renderBubble()` : reconnaît les deux formats de marqueur
  (`[Système — image générée]` côté hub.py, `🎨 Image générée.` côté bouton
  dédié) suivis de `Fichier :`, et affiche directement l'`<img>` au lieu du
  texte brut. Un seul point d'accroche suffit : `_renderBubble` sert aussi
  bien au flux live qu'au rechargement d'un fil.

### Un mauvais ciblage failli passer

En reséquençant le chemin bouton dédié (`/api/images/save` appelé avant
l'écriture du message assistant), le relais serveur visait le **mauvais**
message : sans garde-fou, il aurait complété le dernier message assistant du
fil — potentiellement un message ancien, sans rapport — avec une ligne
`Fichier :` fantôme. Repéré par Cline avant validation. Correctif : nouveau
champ `link_to_last_message` (défaut `true`) dans `ImageSaveRequest` ; le
chemin bouton dédié l'envoie à `false` puisqu'il gère déjà son lien lui-même.

### L'image de référence, plus simple que prévu

Laurent a ensuite demandé la possibilité de fournir une image de référence
dans le Studio image (`/api/imagerie/generer`). Diagnostic : `modules/imagerie.py`
acceptait déjà un paramètre `images_ref` (jusqu'à 10 images, nettoyage du
data URL, mime détecté) — seul le relais bout en bout manquait.
- [frontend/index.html] Champ `<input type="file">` + aperçu, dans le panneau
  Studio image.
- [frontend/app.js] Lecture en `FileReader`/data URL, vignette + bouton
  « ✕ Retirer », transmis en `images_ref: [{b64, mime}]`.
- [main.py] `ImagerieRequest.images_ref` ajouté et relayé à `generer()`.

En testant, Laurent a aussi découvert le panneau « Manipuler une image »
(`modules/retouche.py`, route `/api/retouche/appliquer`) — une fonctionnalité
de retouche par référence déjà existante, dont il ignorait l'existence.

### Trois pannes Google, découvertes en testant

Chaque test a fait apparaître une erreur 400 différente de l'API Interactions
de Gemini, sur trois champs distincts de `response_format` — toutes datées du
02-03/09/2026, aucune liée à nos changements :

1. **`mime_type`** : `image/png` n'est plus une valeur acceptée en sortie,
   seul `image/jpeg` l'est désormais (`_MIME_DEMANDE` dans
   `modules/imagerie.py`). L'extension du fichier écrit sur disque suivait
   déjà le mime *réel* de la réponse (`extension_pour`), donc rien d'autre à
   changer en aval.
2. **`image_size`** : le palier `0.5K` du modèle Flash n'existe plus côté
   API, renommé `512` (`MODELES['flash']['tailles']`). Test de contrat
   `test_imagerie_reglee` mis à jour pour refléter le nouveau jeu de valeurs.
3. **`delivery`** : envoyer `inline` (ou `uri`) fait échouer l'appel
   (« Image delivery mode is not supported »), alors que la documentation
   officielle de Google le liste encore comme valide — confirmé sur leur
   forum développeur. Le champ est retiré de la requête ; l'API renvoie
   l'image inline par défaut, ce que le module sait lire de toute façon.

Les trois correctifs vivent dans `generer()`, donc bénéficient aussi bien au
Studio qu'au panneau « Manipuler une image », qui appelle la même fonction.

### Leçon

L'API Interactions est en beta et bouge vite — trois champs cassés en une
seule session de test, sur un module qui n'avait pourtant pas été touché.
Prévoir que ce module redemande une vérification si un test échoue à
nouveau sans lien apparent avec un changement récent côté NIMM.

### La galerie qui s'écrasait sur mobile — trois pistes avant la bonne

En redécouvrant le panneau galerie pendant les tests de persistance, Laurent
a signalé l'absence du bouton de suppression — en réalité présent (barre
`⬇ ✏️ 🗑️` sous chaque vignette) mais **invisible à 100% de zoom sur PC**, et
visible seulement en dézoomant. Trois corrections successives, chacune
révélant un symptôme différent :

1. **`padding-top:100%` → `aspect-ratio:1/1`** (bloc #12) : corrige le zoom
   PC, mais reproduit sur mobile le défaut inverse déjà rencontré le
   29/08 — vignettes écrasées en bandes plates.
2. **`align-items:start` sur la grille** (bloc #13) : les cartes ne sont
   plus écrasées, mais désormais **se chevauchent** comme des cartes à
   jouer étalées sur une table — seules les dernières lignes restent
   entières.
3. **Abandon de `display:grid` pour `display:flex;flex-wrap:wrap`**
   (bloc #14) : chaque vignette passe à une largeur fixe (110px) au lieu
   de dépendre d'une piste de grille calculée automatiquement. Plus de
   chevauchement, plus d'écrasement, confirmé sur mobile ET desktop.

Au passage, 3 divs d'état de la galerie (« Chargement… », « Aucune image
sauvegardée. », « Erreur de chargement. ») portaient encore `grid-column:1/-1`,
devenu sans effet en flex — repassées en `width:100%`.

### La cause commune aux deux premiers échecs

Les tentatives 1 et 2 corrigeaient chacune un symptôme sans traiter la
cause : le calcul automatique de la hauteur de ligne (`grid-auto-rows`)
d'une grille CSS contenant des cases à ratio d'aspect, à l'intérieur d'un
conteneur lui-même défilant (`overflow-y:auto`), est peu fiable sur le
navigateur mobile de Laurent — le residu, sur PC comme sur mobile,
dépendait du zoom ou de la largeur de fenêtre, signe d'un calcul de mise
en page à la limite plutôt que d'une règle manquante. `display:flex` évite
complètement ce calcul : la hauteur de chaque ligne vient directement du
contenu réel des cartes qu'elle contient.

Détail cosmétique restant, noté pour une prochaine session : les vignettes
à largeur fixe (110px) ne remplissent pas toute la largeur disponible sur
mobile — à revoir (largeur en pourcentage, ou viser un nombre de colonnes
fixe selon la largeur d'écran).

### Leçon

Après un deuxième échec sur la même famille de solution (CSS Grid), le bon
réflexe a été de changer de mécanique plutôt que de tenter une troisième
variante de la même piste — comme pour le silence Anthropic du 16/08 :
préférer une solution qui ne suppose rien du comportement fragile du
moteur de rendu à une solution élégante qui en suppose beaucoup.

---

## Branchement du bouton « Créer une image » et toilettage de la modale Images (04/09/2026)

### Le bouton qui n'ouvrait rien

Dans le menu « + » de la barre de saisie, le bouton « 🖼️ Créer une image »
ne faisait qu'injecter le préfixe `🖼️ ` dans le champ de texte du chat —
un vestige de l'époque où la génération d'image passait par ce chemin.
Depuis la fusion du Studio dans la modale Images (session du 03/09), la
bonne porte d'entrée est `window._ouvrirStudio()`. Le bouton l'appelle
maintenant directement.

[frontend/app.js] `plus-imagegen` : remplace l'injection de texte par un
appel à `window._ouvrirStudio()`.

### Toilettage visuel de la modale Images

La modale (galerie + Studio image/vidéo/retouche) fonctionnait bien mais
paraissait austère : champs de formulaire sans aucun style dédié (fond,
bordure, focus), et aucune hiérarchie visuelle entre le geste principal
(« Décris l'image ») et les réglages techniques (modèle, format,
résolution).

- [frontend/styles.css] `#galerie-modal .setting-item` — habillage des
  champs (textarea, select, input file) : fond `--bg-input`, bordure
  arrondie, état focus avec halo `--accent`.
- [frontend/styles.css] `#studio-image-prompt` / `#studio-video-prompt` et
  leurs labels — mis en avant (taille, couleur, bordure plus marquée) pour
  que le champ de description soit le premier repère visuel, avant les
  réglages techniques.
- [frontend/styles.css] Textes d'aide (`p[id$="-note"]`, `p[id$="-aide"]`)
  — contraste remonté (`color-mix` avec `--text`), trop proches de
  `--text-muted` seul ils se lisaient mal sur fond sombre.

Attention mobile : les boutons d'action de la galerie (⬇ ✏️ 🗑️) restent
**toujours visibles**, pas de logique d'apparition au survol envisagée —
Laurent n'a pas de survol sur mobile, ça lui aurait bloqué l'accès à la
suppression.

### La vraie cause du flou sur le texte en gras

Laurent a repéré des « bavures » sur le texte en gras des `<summary>` de
la modale (captures à l'appui). Cause : la police Inter n'était chargée
qu'en graisses 400 et 500 (`Inter:wght@400;500` dans l'URL Google Fonts),
alors que plusieurs endroits de l'interface — dont ces `<summary>` —
demandent `font-weight:600`. Cette graisse absente, le navigateur la
simule (gras synthétique), ce qui produit un flou net à l'affichage,
surtout avec la mise à l'échelle Windows.

- [frontend/index.html] URL Google Fonts : ajout de `;600` à la famille
  Inter (`Inter:wght@400;500;600`). Correction potentiellement visible
  bien au-delà de la modale Images, partout où du texte est en
  `font-weight:600` avec la police Inter.

### Leçon

Un flou visuel sur du texte n'est pas toujours un problème de contraste
ou de taille de police — vérifier d'abord si la graisse demandée en CSS
est réellement chargée. Une graisse manquante se traduit par un gras
synthétique, souvent perçu comme un défaut de rendu plutôt que comme un
problème de police.

Cache-busting : `20260904-studio-modale` (styles.css et app.js).

## RTK — étude et décision (03/12/2026)

Question de Laurent : « il y a un dépôt GitHub qui se nomme RTK, de qui
s'agit-il exactement, et est-ce envisageable de l'implémenter dans NIMM ? »

Réponse courte : c'est `rtk-ai/rtk`, un optimiseur de tokens pour agents de
code ; il n'a rien à faire **dans** NIMM, et la seule voie utile serait de
l'installer **à côté**, pour Cline. Décision : rien installé.

### Ce que c'est

- Organisation `rtk-ai`, France, créée le 30/01/2026 ; site rtk-ai.app.
  Équipe : Patrick Szymkowiak (fondateur), Florian Bruniaux, Adrien Eppling,
  Nicolas Le Cam, Takayuki Maeda.
- 88 700 étoiles, 5 700 forks, 3 088 commits au 03/12/2026 — projet très suivi.
- Rust, un seul binaire, zéro dépendance, moins de 10 ms de surcoût.
- Licences : Apache-2.0 pour la CLI ; BUSL-1.1 pour `engine/` (moteur de
  compression) et `proxy/`. Usage personnel et production gratuits, revente
  d'un dérivé interdite. Variante `rtk-oss` en Apache-2.0 pur, sans le moteur.
- Homonyme à ne pas confondre : `reachingforthejack/rtk` (« Rust Type Kit »),
  outil d'interrogation de code Rust. Le bon RTK répond à `rtk gain`.

### Ce qu'il fait, et ce qu'il ne fait pas

Il s'intercale entre l'agent et la commande : `git diff` devient
`rtk git diff`, et la sortie est filtrée avant d'atteindre le modèle (échecs
seuls pour pytest, diffs sans en-têtes, arborescences avec compteurs, lignes de
log dédupliquées). Leur documentation précise elle-même que les 60 à 90 %
annoncés concernent les **octets de sortie bash**, pas la facture, et que les
tokens sont estimés en octets divisés par 4 : les pourcentages sont fiables,
les valeurs absolues approximatives.

### Pourquoi pas dans NIMM

1. Le contexte de NIMM est de la conversation, de la mémoire et des documents.
   Il ne contient pas de sortie de commande shell : RTK n'aurait rien à filtrer.
2. Le seul endroit qui réinjecte une sortie de sous-processus dans un prompt
   est `modules/coanimm.py` (vérification de script), et il tronque déjà :
   3 000 caractères de `stdout`, 1 000 de `stderr` (lignes 1658-1659).
3. NIMM s'installe en Python ; ajouter un binaire Rust comme dépendance
   d'exécution casserait ce modèle sans aucun gain sur les tokens de chat.
4. Le `rtk-proxy` (BUSL) placé devant les appels LLM ferait passer les
   conversations par un démon tiers : contraire au point de conception
   « ni les conversations ni les souvenirs ne partent sur un serveur tiers ».

### Si un jour on veut l'essayer (pour Cline, pas pour NIMM)

- Installation : `winget install rtk-ai.rtk` (ou `rtk-oss` pour l'édition
  Apache-2.0 seule). Aucune compilation nécessaire.
- L'intégration Cline est de type « rules file » : aucun hook programmatique,
  seulement des consignes de prompt que Cline doit suivre.
- `rtk init` écrit dans `.clinerules` : c'est une modification des règles de
  collaboration, donc **niveau 3** — copie datée obligatoire, et le bloc est
  ajouté **à la main** en Partie B, jamais laissé à l'outil.
- Gains attendus, à mesurer : sortie `pytest` (plus de 100 scénarios),
  `git diff` et `git log` avant commit sur des fichiers très volumineux.
  Gains faibles ailleurs : NIMM lance peu de commandes shell, et RTK ne voit
  pas les outils de lecture de fichiers de Cline.
- État machine au 03/12/2026 : `rtk` absent, `winget` v1.29.380 disponible.

### Leçon

Un outil très populaire n'est pas un outil pertinent : RTK optimise ce que
l'agent lit des sorties de commandes shell. NIMM ne produit pas ce genre de
contexte, et là où il en produit un peu (Coanimm), la troncature manuelle
suffit déjà.

## Pourquoi deux envois « quasi identiques » peuvent apparaître (08/12/2026)

**Question de Laurent, après le ménage des doublons : et si on voyait un jour
deux envois à peu de chose près identiques ?** Le dossier NIMM vit dans un
dossier synchronisé par Google Drive. Une double synchronisation a dupliqué les
fichiers en `… (1).xxx`, **y compris à l'intérieur de `.git`**. Git s'est alors
retrouvé avec deux références pour une seule branche, et `git fetch` est tombé
en erreur. Voici ce qu'on a vu, ce que ça peut produire, et le contrôle qui
tranche avant chaque envoi.

### Ce qui a été observé

- 136 fichiers `… (1).xxx` dans le dossier, plus `nimm (1).err.log`, dont le
  `(1)` n'était pas en fin de nom (mon premier balayage l'avait raté).
- Dans `.git` : 318 `desktop.ini` (artefacts Windows, semés par Drive dans
  chaque sous-dossier) et 12 doublons de fichiers de git : `refs/heads/main (1)`,
  `refs/remotes/origin/main (1)`, `logs/HEAD (1)`, `config (1)`, `index (1)`…
- Les deux références ne pointaient pas au même endroit : `refs/heads/main`
  valait `982946a` (le vrai commit, identique à GitHub), tandis que
  `refs/heads/main (1)` valait `7fe293e` (un commit de juin), et
  `refs/remotes/origin/main (1)` valait `4796daf`.
- `git fetch` échouait sur `fatal: bad object refs/cline/checkpoints/…/desktop.ini` :
  git prenait un fichier d'affichage de Windows pour une référence.

### Ce que ça peut faire à l'usage

1. **Deux références pour une seule branche.** `git log`, `git status` ou
   l'interface de VS Code peuvent afficher `main` et `main (1)` côte à côte, avec
   des commits différents. Rien n'est perdu, mais on ne sait plus laquelle est la
   bonne : la bonne est celle que `HEAD` désigne (`refs/heads/main`), jamais la
   `(1)`.
2. **Un commit jumeau.** Si le dossier est copié avant un envoi, puis que
   l'envoi part depuis la copie, le même travail peut être enregistré deux fois :
   contenu identique, empreinte (SHA) différente, parce que la date change. C'est
   le cas de figure qui donne « deux push quasi identiques ». Il n'a **pas** été
   observé ici — l'écart mesuré était net — mais c'est le mécanisme à
   reconnaître.
3. **Un envoi refusé.** Si une copie envoie un commit que l'autre ne connaît
   pas, l'envoi suivant est refusé (*non-fast-forward*). Le réflexe est de
   forcer ; ici, **on ne force jamais** : d'abord regarder ce que voit chaque
   côté.

### Le contrôle qui tranche, avant tout envoi

`git rev-list --left-right --count origin/main...main`

Deux nombres : à gauche ce que GitHub a et qu'on n'a pas, à droite ce qu'on a et
que GitHub n'a pas. Le 08/12/2026 la réponse était `0` à gauche et `1` à droite : rien à récupérer, un
commit à envoyer. C'est cette vérification qui dit si l'envoi est simple, s'il y
a divergence, ou s'il y a des jumeaux à réconcilier — et c'est elle, pas la
couleur du texte dans le terminal, qui fait foi.

### Ce qui a été fait, et les règles qui en sortent

Nettoyage du 08/12/2026 : les 136 doublons archivés dans
`_a_supprimer/doublons_20261208.zip` puis supprimés, les `desktop.ini` et les
doublons `(1)` retirés de `.git`, `git fetch` réparé, `git fsck` sans aucune
corruption. La suite `tests/test_coanimm_agentique.py` va désormais au bout :
**126 scénarios verts**, contre 107 avant, où elle s'arrêtait sur les doublons.

Trois règles à retenir :

- **Un seul dossier fait foi.** Ne jamais lancer `git` depuis une copie
  `… (1)` ni depuis une sauvegarde du dossier : c'est le geste qui fabrique les
  jumeaux.
- **Avant chaque envoi**, `git status` propre, puis l'écart mesuré avec
  `rev-list`. Si le chiffre surprend, on ne force pas : on regarde.
- **`.gdriveignore` ne sert à rien ici.** Contrairement à ce qu'on lit souvent,
  Google Drive pour ordinateur ne reconnaît **aucun** fichier d'exclusion de ce
  genre (il n'existe pas d'équivalent de `.gitignore`). Le seul vrai remède
  serait de sortir le dépôt du dossier synchronisé, au minimum `.git` — décision
  non prise à ce jour, elle touche à l'installation.

## Panneau « Problems » de VS Code : les alertes fantômes (08/12/2026)

**Question de Laurent : « dans la console, section Problems, je vois 22
problèmes — est-ce que c'est grave ? On dirait les essais de la session du
module Coach. »** Réponse : ce n'est pas grave, et il n'y avait rien à réparer.
Les 22 alertes pointaient vers `G:\nimm_exp\habillage3d\`, un dossier d'essais
**supprimé depuis** (l'atelier d'habillage 3D du mannequin, abandonné le
07/12/2026 avec le reste du détour OpenSim). Les fichiers n'existant plus, il n'y
avait aucun code à corriger : c'étaient des alertes **fantômes**.

Les 22 étaient toutes du même type, `reportMissingImports` (le niveau le plus
bénin), du genre « Import "cinematique" could not be resolved ».

Trois mécanismes à retenir, tous vérifiés ce jour :

1. **Pylance n'analyse que les fichiers OUVERTS** dans l'éditeur, jamais tout le
   disque. Conséquence dans les deux sens : un dossier dont aucun fichier n'est
   ouvert ne produit aucune alerte, et un onglet resté ouvert continue de
   produire les siennes **même si le fichier a été supprimé**. C'est exactement
   ce qui s'était passé.
2. **Un script qui importe un module voisin par son petit nom** (`import
   cinematique`, `from poses import …`) est signalé comme introuvable : Pylance
   se place à la racine du projet, alors que ces outils se lancent depuis leur
   propre dossier — `python outils\coach\planche.py` fait ajouter `outils\coach`
   à la recherche des modules par Python lui-même. **Faux positif**, et il est
   vérifié : `tests/test_coach_mannequin.py` passe ses 53 scénarios.
3. **Les dépendances optionnelles** importées à l'intérieur d'une fonction
   (`pptx` pour le PowerPoint accessible, `lameenc` pour le MP3 du DAISY) sont
   absentes de l'environnement : l'alerte est normale, et la fonction concernée
   prévient proprement (« installe-le avec pip install … ») au lieu de planter.

**Ce qu'il faut en faire** : fermer les onglets résiduels (Fichier → Fermer tous
les éditeurs) ; le panneau se vide. Et juger la gravité avec les **vrais tests**
(`python tests/test_coach_mannequin.py`, `python tests/test_coanimm_agentique.py`)
et non avec la couleur d'un panneau. Le 08/12/2026 : 53 + 126 scénarios verts,
`compileall` sans une seule erreur de syntaxe.
