# Coach — valeurs anatomiques certifiées par OpenSim 🧭

> Note du **07/12/2026**. OpenSim a été installé **une fois**, dans un
> environnement totalement isolé, pour servir de **juge externe** : comparer ses
> propres calculs à ceux de notre extracteur, et fournir les signes de rotation
> que l'extracteur ne savait pas conclure. **Aucune dépendance n'a été ajoutée à
> NIMM** ; le fichier `.osim` ne rejoint pas le dépôt. Ce document remplace la
> question « je crois que » par des chiffres recoupés.

## 1. La décision en une phrase

**On a fait trancher OpenSim, une fois, hors ligne : il confirme au dixième de
millimètre les longueurs, centres articulaires, masses et centre de masse de
notre extracteur, et il fournit les 8 signes de rotation (dont 4 que
l'extracteur laissait « ? »).** On fige ces valeurs, on ne réimplémente plus
OpenSim.

## 2. Provenance — reproductibilité 🔖

| Élément | Valeur |
|---|---|
| Logiciel | **OpenSim 4.5.2** (paquet conda-forge, licence Apache-2.0/MIT) |
| Modèle | **RajagopalLaiUhlrich2023.osim** |
| Empreinte SHA-256 | `8f30d0b64750b87eb7f705907862590535212b4afd7e919faa3fd7d1683d22ec` |
| Taille | 922 865 octets (901,2 Ko) |
| Posture | **défaut du modèle** (`initSystem`), *pas* toutes les coordonnées à zéro |
| Environnement | isolé, `G:\opensim_mamba` (hors dépôt NIMM), Python 3.12 |
| Outil | `outils/coach/verif_opensim.py` (rapport `rapport_opensim.json` / `.txt`) |

Deux conventions tenues : **[M] = mesuré** par OpenSim, **[E] = estimé** par
nous (le modèle n'a pas de corps tête). `initSystem` donne la posture **par
défaut** ; la **configuration zéro** (toutes coordonnées à 0) et le **neutre
anatomique** sont trois choses distinctes — voir § 3.

## 3. Ce que dit OpenSim, en posture par défaut 📐

- **22 corps, 22 articulations, 39 coordonnées, 66 markers.**
- **Masse totale : 75,337 kg.** Somme des 22 corps = total, **écart 0,000000000**.
- **Centre de masse global** : `(−85,97 ; 932,08 ; 0,00)` mm dans le repère du
  sol ; soit `(−85,97 ; −7,92)` mm une fois ramené au bassin (bassin à 940 mm).
  L'ancien chiffre de l'extracteur `(−86,1 ; −7,9)` est donc juste.
- **Contrôle de cohérence du neutre** : les deux frames de chaque vraie
  articulation **coïncident à ≤ 0,03 mm** (le genou est à 0,029 mm). Les deux
  seuls écarts notables sont **légitimes** : `ground_pelvis` (940 mm = le bassin
  est 0,94 m au-dessus du sol) et `patellofemoral` (53,6 mm = la rotule est
  réellement devant le genou).
- **Configuration zéro ≠ neutre** : mettre toutes les coordonnées à 0 fait
  tomber le bassin au sol (le `pelvis_ty` vaut 0,94 m par défaut). C'était le
  piège signalé par Laurent : on ne met pas « tout à zéro ».

## 4. Longueurs et centres — identiques à l'extracteur ✅

Longueurs entre centres articulaires, en mm [M] :

| Segment | OpenSim | Coupe en px (×0,107237) |
|---|---|---|
| fémur (hanche → genou) | 409,6 | 43,9 |
| tibia (genou → cheville) | 396,5 | 42,5 |
| humérus (épaule → coude) | 286,7 | 30,7 |
| avant-bras (coude → poignet) | 252,5 | 27,1 |
| bassin, entre hanches | 154,5 | 16,6 |
| épaules, entre centres | 340,0 | 36,5 |
| hanche → épaule (3D) | 541,1 | 58,0 |
| hanche → cheville | 806,1 | 86,4 |
| cheville → tête des métatarses | 137,6 | 14,8 |

Positions dans le plan **sagittal**, hanche = origine (mm, avant / haut) [M],
identiques aux valeurs déjà retenues dans `docs/coach_anatomie.md` :

| Articulation | avant | haut |
|---|---|---|
| hanche | 0,0 | 0,0 |
| genou | −4,5 | −409,6 |
| cheville | −6,4 | −806,1 |
| sous-astragalienne | −55,2 | −848,0 |
| métatarses | +123,6 | −850,0 |
| lombaire | −44,4 | +160,0 |
| épaule | −41,3 | +531,5 |
| coude | −28,1 | +245,2 |
| poignet | −43,6 | −3,6 |

**Conclusion de cette section** : l'extracteur XML et OpenSim donnent **la même
chose au 0,1 mm près** sur toutes ces grandeurs. La partie « structure » de
l'extracteur est donc **exacte**.

## 5. Masses par segment (kg) — recoupées 📊

| Segment | Masse | Part |
|---|---|---|
| tronc (tête retirée) | 20,800 | 27,61 % |
| tête [E] | 6,027 | 8,00 % |
| cuisse (fémur + rotule) | 9,388 | 12,46 % |
| tibia | 3,708 | 4,92 % |
| pied (astragale + calcanéum) | 1,350 | 1,79 % |
| orteils | 0,217 | 0,29 % |
| bras (humérus) | 2,033 | 2,70 % |
| avant-bras (ulna + radius) | 1,215 | 1,61 % |
| main | 0,458 | 0,61 % |
| **total** | **75,337** | 100 % |

## 6. Les signes de rotation, tranchés par OpenSim ✍️

Méthode : on incrémente **la vraie coordonnée du modèle de +5°** et on laisse
OpenSim recalculer **les couplages** ; on mesure le déplacement du **centre de
masse du membre distal entier**. Relevé dans le repère sol (X avant, Y haut).
Ce tableau **remplace** l'ancien test de signe de l'extracteur.

| Coordonnée (+5°) | avant | haut | latéral | Sens physique |
|---|---|---|---|---|
| `hip_flexion_r` | +30,3 | +2,0 | −0,0 | **AVANCE** — la jambe part en avant |
| `knee_angle_r` | −21,9 | −0,8 | −1,4 | **RECULE** — le tibia part en arrière |
| `ankle_angle_r` | +0,9 | +5,5 | +1,1 | **MONTE** — le pied se relève (dorsiflexion) |
| `subtalar_angle_r` | +0,0 | −0,9 | −4,4 | **LATÉRAL−** — bascule du pied vers l'intérieur |
| `mtp_angle_r` | +0,4 | −1,6 | +0,3 | **DESCEND** — les orteils plongent |
| `arm_flex_r` | +26,2 | +1,4 | −0,0 | **AVANCE** — le bras part en avant |
| `elbow_flex_r` | +15,3 | −0,3 | −3,5 | **AVANCE** — l'avant-bras part en avant |
| `lumbar_extension` | −23,1 | −2,9 | −0,0 | **RECULE** — le tronc part en arrière |

⚠️ `subtalar_angle_r` et `mtp_angle_r` sont **verrouillées** dans le modèle
(`<locked>true</locked>`). On les a **débloquées le temps du test** puis
remises. C'est une correction à porter dans `docs/coach_anatomie.md`, qui
affirmait à tort « aucun attribut locked ».

## 7. Les cinq points de ChatGPT — verdicts 🧐

1. **Les radians (matrice_rotation).** *Théoriquement suspect, mais **inopérant***
   sur nos grandeurs. Preuve faite : en retirant `math.radians` des
   orientations, **toutes les longueurs restent identiques (écart 0,00 mm)**.
   Les orientations des frames qui comptent pour le gabarit n'affectent donc pas
   les centres articulaires. **Rien à corriger pour le gabarit.** *(Mon alerte
   « bug grave » du tour précédent était un faux positif — je le dis
   franchement.)*

2. **Le doublon `chaine_neutre`.** **Réel**, mais c'est du **code mort** : la
   version de la ligne 213 est écrasée par celle de la ligne 308 et jamais
   exécutée. Nettoyage **cosmétique**, sans effet sur les valeurs.

3. **J(0)=identité pour les CustomJoint.** **Vérifié et confirmé** : en posture
   par défaut, les deux frames de chaque vraie articulation coïncident à
   **≤ 0,03 mm** (genou 0,029 mm). Les seuls écarts (bassin/sol, rotule) sont des
   offsets **légitimes**, pas une transformation non-identité. **Pas de
   problème.**

4. **Le test de signe (mélange de repères).** **RÉEL — c'est le seul vrai
   défaut qui coûte.** L'extracteur donnait « ? » pour le genou, la
   sous-astragalienne et les orteils, et ratait la cheville : il tournait un
   point exprimé dans le repère du pelvis autour d'un axe exprimé dans le repère
   **local** du joint. OpenSim tranche les 8 signes (§ 6), tous cohérents
   physiquement.

5. **La méthode.** **On a bien fait d'installer OpenSim ponctuellement.** Il a
   joué le rôle d'arbitre et **clos la phase en une session** au lieu de
   réimplémenter OpenSim à la main sur plusieurs. Il n'entre pas dans NIMM.

## 8. Que devient notre extracteur XML ? 🧰

- **Sa partie « structure » est exacte** (identique à OpenSim). On la **garde**
  comme trace de provenance : elle sait reproduire les longueurs, centres,
  masses et centre de masse à partir du `.osim`, sans OpenSim.
- **Son test de signe est faux** (mélange de repères). On **ne le répare pas
  pour le plaisir** : les 8 signes sont désormais **figés** (§ 6), avec leur
  provenance. Si on garde `test_signe`, c'est à titre indicatif seulement, et il
  faut le dire en commentaire.
- **Nettoyage cosmétique** à faire un jour : supprimer le doublon mort
  `chaine_neutre` (ligne 213).
- **On ne réimplémente plus OpenSim.** La vérité pour le gabarit, ce sont les
  valeurs de ce document ; `verif_opensim.py` reste l'outil qui les a produites,
  à relancer si on doute, jamais un composant de NIMM.

## 9. Ce qui reste estimé, et ce qui reste ouvert 🔎

- **La stature** (`C7 + 250 mm = 1 706,5 mm`) est toujours **estimée** : le
  modèle n'a pas de marker au sommet de la tête. Si une source donne la taille
  du sujet de référence, c'est elle qu'il faudra prendre.
- **La tête** (masse 8 %, centre 100 mm sous le sommet) est **estimée** ; le
  reste du centre de masse est recalculé exactement.
- **La licence du modèle** reste distincte de celle du logiciel : OpenSim est
  Apache-2.0, mais on ne versionne **aucune donnée brute** extraite du `.osim` —
  seulement des valeurs arrondies, avec la citation bibliographique.

## 10. La nouvelle planche statique 🎨

- **`planche_opensim.html`** (double-clic), produite par
  **`outils/coach/planche_opensim.py`**, plus `planche_opensim_profil.svg` et
  `planche_opensim_face.svg`.
- Elle est pilotée par les **valeurs OpenSim définitives** et **corrige la vue
  de face**, dont trois largeurs étaient fausses dans l'ancienne planche :
  cheville **1,8 → 77,0**, coude **90 → 160,4**, poignet **75 → 200,1** mm.
- **Elle ne touche pas au gabarit du moteur** : c'est un jeu de positions en
  dur, pour **regarder les proportions** et valider les chiffres ensemble.

## 11. Fichiers de cette session 📁

| Fichier | État | Rôle |
|---|---|---|
| `outils/coach/verif_opensim.py` | nouveau | le « juge » OpenSim (valeurs de référence) |
| `outils/coach/planche_opensim.py` | nouveau | génère la planche de contrôle |
| `frontend/coach_anim/planche_opensim.html` (+ 2 SVG) | nouveaux | la planche à regarder |
| `docs/coach_opensim.md` | nouveau | ce rapport |

**Rien n'a bougé** dans `main.py`, `core/hub.py`, `core/database.py`, ni dans le
gabarit du mannequin du moteur. OpenSim vit dans `G:\opensim_mamba`, **hors du
dépôt**, et ne sera jamais une dépendance de NIMM.

## 12. Décisions figées (07/12/2026) 🔒

- **OpenSim est notre référence numérique hors ligne**, jamais une dépendance de
  NIMM. On le relance seulement si on doute d'un chiffre.
- **Les verrous d'OpenSim ne sont PAS recopiés dans notre mannequin.** Que
  `subtalar_angle_r` et `mtp_angle_r` soient `locked=true` dans le modèle ne nous
  engage pas : **nous avons besoin des orteils** (par exemple pour les pompes). Le
  mannequin de NIMM décide ses propres degrés de liberté.
- **On conserve la distinction à trois niveaux** : **[M] mesuré** (OpenSim),
  **[E] estimé** (tête, stature) et **simplifications propres à NIMM** (charnière
  2D au lieu d'un mécanisme, etc.). On ne les mélange jamais dans les données du
  gabarit.
- **On ne perfectionne plus l'extracteur XML.** Sa structure est exacte et suffit ;
  sauf nettoyage cosmétique du doublon mort `chaine_neutre`, on n'y touche plus.
  Les valeurs définitives sont celles de ce document.
- **La phase de recherche anatomique est terminée.** La suite : valider la planche,
  intégrer le squelette (2c), vérifier les mouvements, puis habiller le personnage.


