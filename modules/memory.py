# ============================================
# NIMM — modules/memory.py
# Extraction et rappel mémoire
# ============================================

import json
import re
import threading
import uuid
from datetime import datetime
from typing import Optional

from core.engine import call_llm
from core.database import save_memory, get_all_memory, delete_memory, update_memory_value

# ══════════════════════════════════════════
# EMBEDDINGS — chargement lazy
# ══════════════════════════════════════════

_embed_model = None   # modèle chargé en mémoire une seule fois
_embed_error  = None  # message d'erreur si le chargement a échoué

# Modèle d'embeddings utilisé. Son nom est enregistré avec chaque vecteur : si
# l'on change de modèle un jour, les anciens vecteurs sont détectés comme
# incompatibles et recalculés par le worker, au lieu de produire des
# similarités erronées (deux modèles ne sont pas comparables).
_EMBED_MODEL_NAME = 'paraphrase-multilingual-MiniLM-L12-v2'


# ══════════════════════════════════════════
# INSTALLATION SILENCIEUSE DU PAQUET EMBEDDINGS
# ══════════════════════════════════════════
#
# Chantier F de l'audit mémoire du 09/06/2026, dernier de la liste à être
# livré. Jusqu'ici, si `sentence-transformers` n'était pas installé, la
# recherche par sens ne fonctionnait simplement pas : le chargement échouait,
# le repli par mots-clés prenait le relais sans rien dire, et personne
# n'apprenait qu'il manquait un paquet. Sur une machine neuve — celle d'Éric,
# celle de Nando — le défaut était invisible : NIMM répondait, un peu moins
# bien, voilà tout.
#
# Le paquet s'installe désormais tout seul, en arrière-plan, et NIMM reste
# utilisable pendant ce temps.

_install_etat   = None            # None | 'installing' | 'ready' | 'failed'
_install_detail = ''
_install_lock   = threading.Lock()
_INSTALL_DELAI_NOUVEL_ESSAI_H = 24
_INSTALL_TIMEOUT_S = 1800         # torch pèse lourd, et les lignes lentes existent


def _chemin_temoin_install() -> str:
    """`data/embeddings_install.json` — hors du dépôt, propre à la machine.

    Le témoin ne va PAS en base : `get_setting`/`set_setting` sont propres à
    chaque profil, alors qu'un paquet Python est installé une fois pour la
    machine entière. Le ranger par profil aurait été faux — et ce fil ne
    porte de toute façon aucun contexte utilisateur (voir le correctif du
    warmup, 06/08/2026).
    """
    import os
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(racine, 'data', 'embeddings_install.json')


def paquet_embeddings_present() -> bool:
    """Le paquet est-il importable ? `find_spec` regarde sans importer."""
    import importlib.util
    try:
        return importlib.util.find_spec('sentence_transformers') is not None
    except Exception:
        return False


def _lire_temoin_install() -> dict:
    try:
        with open(_chemin_temoin_install(), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _ecrire_temoin_install(etat: str, detail: str = ''):
    import os
    try:
        chemin = _chemin_temoin_install()
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, 'w', encoding='utf-8') as f:
            json.dump({'etat': etat, 'detail': detail[:2000],
                       'horodatage': datetime.now().isoformat()},
                      f, ensure_ascii=False)
    except Exception as e:
        print(f"[EMBEDDINGS] Témoin d'installation non écrit : {e}")


def _echec_trop_recent() -> bool:
    """Un échec de moins de 24 h met les nouveaux essais en pause.

    Sans ce garde-fou, une machine sans réseau relancerait pip à CHAQUE
    démarrage : plusieurs minutes de tentative inutile, à chaque fois, pour
    le même résultat.
    """
    temoin = _lire_temoin_install()
    if temoin.get('etat') != 'failed':
        return False
    try:
        quand = datetime.fromisoformat(temoin.get('horodatage', ''))
    except Exception:
        return False
    return (datetime.now() - quand).total_seconds() < _INSTALL_DELAI_NOUVEL_ESSAI_H * 3600


def etat_installation_embeddings() -> dict:
    """État lisible par l'interface : ready / installing / failed / absent."""
    if paquet_embeddings_present():
        return {'etat': 'ready', 'detail': ''}
    if _install_etat == 'installing':
        return {'etat': 'installing', 'detail': 'Installation en cours'}
    temoin = _lire_temoin_install()
    if _install_etat == 'failed' or temoin.get('etat') == 'failed':
        return {'etat': 'failed',
                'detail': _install_detail or temoin.get('detail', '')}
    return {'etat': 'absent', 'detail': ''}


def _installer_maintenant():
    """Corps du thread : lance pip, note le résultat, ne lève jamais."""
    global _install_etat, _install_detail
    import subprocess, sys
    # `sys.executable -m pip` et NON « pip » : cette machine a deux versions de
    # Python installées, et le pip du PATH n'est pas forcément celui qui fait
    # tourner NIMM. Installer dans le mauvais interpréteur donnerait un paquet
    # bien présent — et que NIMM ne verrait jamais.
    commande = [sys.executable, '-m', 'pip', 'install', '--quiet',
                'sentence-transformers']
    print('[EMBEDDINGS] Installation de sentence-transformers en arriere-plan...')
    try:
        r = subprocess.run(commande, capture_output=True, text=True,
                           timeout=_INSTALL_TIMEOUT_S)
        if r.returncode == 0 and paquet_embeddings_present():
            _install_etat, _install_detail = 'ready', ''
            _ecrire_temoin_install('ready')
            print('[EMBEDDINGS] Installe. La recherche par sens sera active au '
                  'prochain demarrage.')
        else:
            sortie = ((r.stderr or '') + (r.stdout or '')).strip()
            _install_etat = 'failed'
            _install_detail = sortie[-500:] or ('code de retour %d' % r.returncode)
            _ecrire_temoin_install('failed', _install_detail)
            print('[EMBEDDINGS] Installation echouee : %s' % _install_detail[:200])
    except subprocess.TimeoutExpired:
        _install_etat = 'failed'
        _install_detail = 'delai depasse (%d s)' % _INSTALL_TIMEOUT_S
        _ecrire_temoin_install('failed', _install_detail)
        print('[EMBEDDINGS] Installation abandonnee : delai depasse.')
    except Exception as e:
        _install_etat = 'failed'
        _install_detail = str(e)
        _ecrire_temoin_install('failed', _install_detail)
        print('[EMBEDDINGS] Installation impossible : %s' % e)


def installer_embeddings_en_fond(force: bool = False) -> str:
    """Lance l'installation sans bloquer. Rend l'état atteint immédiatement.

    'ready'      le paquet est déjà là, rien à faire
    'installing' un thread vient de partir, ou tournait déjà
    'en_pause'   un échec récent met les essais en pause (force=True passe outre)
    """
    global _install_etat
    if paquet_embeddings_present():
        return 'ready'
    with _install_lock:
        if _install_etat == 'installing':
            return 'installing'
        if not force and _echec_trop_recent():
            print('[EMBEDDINGS] Installation en pause apres un echec recent — '
                  'nouvel essai dans moins de %d h, ou a la demande.'
                  % _INSTALL_DELAI_NOUVEL_ESSAI_H)
            return 'en_pause'
        _install_etat = 'installing'
        _ecrire_temoin_install('installing')
    threading.Thread(target=_installer_maintenant, daemon=True).start()
    return 'installing'

def _is_embeddings_enabled() -> bool:
    """Vérifie si la recherche par sens est activée dans les settings."""
    try:
        from core.database import get_setting
        return get_setting('embeddings_enabled', 'false').lower() == 'true'
    except Exception:
        return False

# Le chargement du modèle prend plusieurs secondes et peut être demandé par
# DEUX côtés à la fois : le préchauffage lancé au démarrage, et le premier
# message si l'utilisateur écrit avant qu'il ait fini. Sans verrou, le second
# appelant voit `_embed_model` encore à None et lance un SECOND chargement du
# même modèle, en parallèle : les deux se disputent le disque et le
# processeur, et le message attend le sien jusqu'au bout. Avec le verrou, il
# attend simplement la fin du premier.
_embed_lock = threading.Lock()


def _get_model():
    """Charge le modèle sentence-transformers à la demande, UNE seule fois.

    Retourne None si désactivé ou en erreur. Double vérification autour du
    verrou : le cas courant (modèle déjà chargé) ne coûte rien du tout, seuls
    les appels concurrents du tout premier chargement s'attendent.
    """
    global _embed_model, _embed_error
    if not _is_embeddings_enabled():
        return None
    if _embed_model is not None:
        return _embed_model
    with _embed_lock:
        # Relecture SOUS le verrou : pendant l'attente, un autre fil a pu
        # terminer le chargement.
        if _embed_model is not None:
            return _embed_model
        if not paquet_embeddings_present():
            # Le paquet manque : on lance l'installation en arrière-plan et on
            # rend None tout de suite. NIMM continue en mode mots-clés —
            # l'utilisateur ne voit pas d'erreur, seulement une recherche moins
            # fine en attendant. Appeler cette fonction en boucle ne relance
            # rien : elle rend 'installing' tant que le thread tourne.
            etat = installer_embeddings_en_fond()
            _embed_error = 'paquet sentence-transformers absent (%s)' % etat
            return None
        try:
            from sentence_transformers import SentenceTransformer
            print("[MEMORY] 🔄 Chargement du modèle embeddings...")
            _embed_error = None
            _embed_model = SentenceTransformer(_EMBED_MODEL_NAME)
            print("[MEMORY] ✅ Modèle embeddings chargé.")
        except Exception as e:
            print(f"[MEMORY] ⚠️ Modèle embeddings non disponible : {e}")
            _embed_model = None
            _embed_error = str(e)
        return _embed_model

def _embed(text: str):
    """Retourne le vecteur embedding d'un texte, ou None si indisponible."""
    model = _get_model()
    if model is None:
        return None
    try:
        import numpy as np
        vec = model.encode(text, normalize_embeddings=True)
        return vec
    except Exception as e:
        print(f"[MEMORY] ⚠️ Erreur embedding : {e}")
        return None

def _cosine(a, b) -> float:
    """Similarité cosinus entre deux vecteurs numpy normalisés."""
    try:
        import numpy as np
        return float(np.dot(a, b))
    except Exception:
        return 0.0

# Seuil de similarité minimal pour qu'un souvenir devienne candidat « par le sens ».
VECTOR_CANDIDATE_MIN = 0.45

def _serialize_embedding(vec) -> str:
    """Sérialise un vecteur avec le nom du modèle (pour détecter un changement)."""
    import json as _json
    return _json.dumps({'model': _EMBED_MODEL_NAME, 'vec': vec.tolist()})

def _parse_embedding(raw):
    """Parse un embedding stocké. Retourne (vecteur np ou None, nom_modèle ou None).
    Rétro-compatible : l'ancien format est une simple liste JSON (modèle inconnu)."""
    if not raw:
        return None, None
    import json as _json
    import numpy as np
    try:
        data = _json.loads(raw)
    except Exception:
        return None, None
    if isinstance(data, dict):
        vec, model = data.get('vec'), data.get('model')
    else:
        vec, model = data, None  # ancien format : liste nue, modèle inconnu
    if not vec:
        return None, None
    try:
        return np.array(vec, dtype='float32'), model
    except Exception:
        return None, None

def _vector_candidate_keys(query_vec, limit: int = 50) -> list:
    """Candidats par similarité vectorielle : parcourt tous les souvenirs
    vectorisés et renvoie les clés les plus proches du SENS de la requête —
    y compris ceux qui ne partagent aucun mot avec elle. Force brute, adapté
    à quelques milliers de souvenirs ; au-delà, prévoir un index vectoriel."""
    if query_vec is None:
        return []
    try:
        from core.database import get_all_embeddings
    except Exception:
        return []
    sims = []
    for key, raw in get_all_embeddings():
        mem_vec, model = _parse_embedding(raw)
        if mem_vec is None:
            continue
        if model is not None and model != _EMBED_MODEL_NAME:
            continue  # vecteur d'un autre modèle : incomparable
        s = _cosine(query_vec, mem_vec)
        if s >= VECTOR_CANDIDATE_MIN:
            sims.append((s, key))
    sims.sort(key=lambda x: x[0], reverse=True)
    return [k for _, k in sims[:limit]]

def backfill_embeddings(user_id: str = None, batch: int = 50) -> int:
    """Recalcule les vecteurs manquants (souvenirs créés sans embedding) ou
    issus d'un autre modèle. Traité par lots pour borner le coût ; appelé par
    le worker dans un thread. Aucun effet de bord : seul l'embedding change."""
    if not _is_embeddings_enabled() or _get_model() is None:
        return 0
    if user_id:
        try:
            from core.database import set_user_context
            set_user_context(user_id)
        except Exception:
            pass
    from core.database import get_all_memory, save_memory
    done = 0
    for m in get_all_memory():
        if done >= batch:
            break
        raw = m.get('embedding')
        mem_vec, model = _parse_embedding(raw) if raw else (None, None)
        if mem_vec is not None and model == _EMBED_MODEL_NAME:
            continue  # déjà vectorisé avec le modèle courant
        vec = _embed(f"{m.get('sujet','')} {m.get('predicat','')} {m.get('valeur','')} {m.get('objet','')}")
        if vec is None:
            continue
        m['embedding'] = _serialize_embedding(vec)
        save_memory(m)
        done += 1
    if done:
        print(f"[MEMORY] 🧩 {done} vecteur(s) (ré)calculé(s) par le rattrapage.")
    return done

# Prédicats protégés — ne s'écrasent que sur signal de correction explicite.
# Liste volontairement courte : couvre les faits d'identité fondamentale.
# Les prédicats libres équivalents sont couverts par le matching partiel dans save_inline_memory.
PREDICATS_PROTEGES = {
    # Identité
    'prenom', 'nom', 'age', 'anniversaire', 'nationalite',
    # Vie personnelle stable
    'conjoint', 'epoux', 'epouse', 'partenaire', 'compagnon', 'compagne',
    'femme', 'mari', 'domicile',
    # Profession
    'metier', 'emploi', 'profession', 'employeur',
    # Famille directe
    'pere', 'mere', 'frere', 'soeur',
    'enfant_1', 'enfant_2', 'enfant_3', 'enfant_4',
    'fils', 'fille',
    # Valeurs
    'valeur_principale', 'croyance',
}

# ── Mots signalant une correction explicite ──
SIGNAUX_CORRECTION = (
    "en fait", "maintenant je suis", "je ne suis plus", "j'ai changé",
    "nouveau travail", "nouvelle situation", "depuis peu", "désormais",
    "j'ai quitté", "je viens de", "je suis devenu", "je suis devenue",
    "on s'est séparé", "on divorce", "on s'est marié",
)

# ── Taux de décroissance par RÉGIME (% par 24h) — phase 2 du 02/12/2026 ──
# L'oubli suit la nature du fait, plus son domaine de rangement : une grippe et
# un diabète sont tous deux en « santé », mais l'un s'efface et l'autre non.
# Barème doux retenu avec Laurent sur mesure : 0 fiche supprimée au démarrage,
# 43 poids ajustés, et les diplômes/domiciles mal rangés en « quotidien »
# remontent au lieu de s'effacer.
DECAY_PAR_REGIME = {
    'permanent':  0.0,      # jamais oublié
    'persistant': 0.003,    # 0,3 %/jour — diplôme, loisir, projet, domicile
    'episodique': 0.010,    # 1 %/jour   — anecdote, épisode, événement
}
POIDS_PERMANENT_SEUIL    = 2.5
REPETITIONS_PERMANENT_SEUIL = 3
POIDS_RECALL_MIN         = 0.1

# NOTE : l'ancienne constante CATEGORIES_PERMANENT = {famille, sante, croyances}
# a été retirée le 02/12/2026 : elle était définie et JAMAIS appelée, alors que
# ARCHITECTURE.md l'annonçait comme active. Le régime permanent vient maintenant
# du prédicat (PREDICATS_REGIME_FIGE + régime par défaut de l'ontologie).

# Prédicats forcés en memoire_type = activite — prédicats libres inclus.
PREDICATS_ACTIVITE = {
    'projet_principal', 'projet_secondaire', 'debut_activite',
    'activite_en_cours', 'formation_en_cours', 'objectif_actuel',
    # Formes libres courantes
    'projet', 'activite', 'formation', 'stage', 'objectif', 'mission',
}

# ── Alias de prénoms — Meï = Maïssane, etc.
ALIASES = {
    'meï':       'Maïssane',
    'mei':       'Maïssane',
    'meïssane':  'Maïssane',
}

# ── Relations horizontales (symétriques) — le retournement est valide
# Toute relation absente de cette liste est considérée verticale (chirale)
# et ne génère pas de réciproque automatique.
PREDICATS_SYMETRIQUES = {
    'conjoint', 'epoux', 'epouse', 'mari', 'femme',
    'compagnon', 'compagne', 'partenaire',
    'ami', 'amie', 'ami_proche', 'copain', 'copine',
    'collegue',
    'frere_ou_soeur',
}

# ── Relations symétriques — prédicat original → prédicat inverse
PREDICATS_INVERSES = {
    # Relations conjugales
    'conjoint':    'conjoint',
    'epoux':       'epouse',
    'epouse':      'epoux',
    'mari':        'femme',
    'femme':       'mari',
    'compagnon':   'compagne',
    'compagne':    'compagnon',
    'partenaire':  'partenaire',
    # Relations parent-enfant (sens parent -> enfant) — inverse toujours 'parent'
    'enfant_1':    'parent',
    'enfant_2':    'parent',
    'enfant_3':    'parent',
    'enfant_4':    'parent',
    'fils':        'parent',
    'fille':       'parent',
    'enfant':      'parent',
    'prenom_fils': 'parent',
    'prenom_fille':'parent',
    # Relations parent-enfant (sens enfant -> parent) — inverse toujours 'enfant'
    'parent':      'enfant',
    'enfant_de':   'enfant',
    'pere':        'enfant',
    'mere':        'enfant',
    'prenom_pere': 'enfant',
    'prenom_mere': 'enfant',
    # Fratrie
    'frere':       'frere_ou_soeur',
    'soeur':       'frere_ou_soeur',
    'frere_ou_soeur': 'frere_ou_soeur',
    # Amis
    'ami_proche':  'ami_proche',
    'ami':         'ami',
    'amie':        'amie',
    'copain':      'copain',
    'copine':      'copine',
    # Relations professionnelles
    'chef':        'subordonné',
    'patron':      'subordonné',
    'manager':     'subordonné',
    'superieur':   'subordonné',
    'subordonné':  'chef',
    'collegue':    'collegue',
    # Soins
    'medecin':     'patient',
    'kine':        'patient',
    'patient':     'soignant',
}

# ══════════════════════════════════════════
# TAXONOMIE CANONIQUE DES PRÉDICATS
# ══════════════════════════════════════════

# ══════════════════════════════════════════
# ONTOLOGIE — trois axes orthogonaux
# ══════════════════════════════════════════
# Un fait de mémoire combine trois informations indépendantes :
#   1. DOMAINE  — de quoi il parle         (sémantique : regroupement, index, lecture)
#   2. PRÉDICAT — quelle forme il a        (acceptation, déduplication, requête)
#   3. RÉGIME   — combien de temps il vit  (permanent / persistant / episodique)
#
# Ces trois axes étaient mélangés dans une seule liste de catégories : le domaine
# portait le taux de décroissance, ce qui rendait « famille/santé/croyances »
# permanents par coïncidence et non par nature (une grippe n'est pas le diabète).
#
# Ici le domaine n'est qu'une ÉTIQUETTE de classement attachée au prédicat : un
# treillis (prédicat → domaine), pas un arbre. Le « trieur à trois étages »
# (domaine → prédicat) reste une VUE DE NAVIGATION offerte au LLM pour réduire
# son espace de choix ; elle n'est pas stockée. Seul le prédicat va en base.
#
# Certains prédicats sont STRUCTURELS (date de naissance, enfant, metier…) : leur
# régime est FIGÉ en permanent et le LLM ne peut pas l'affaiblir, sinon un
# « enfant » mal étiqueté « episodique » s'oublierait en 7 jours.

DOMAINES = {
    'identite': {
        'permanent': ['prenom', 'nom', 'age', 'date_naissance', 'sexe',
                      'groupe_sanguin', 'nationalite', 'lieu_naissance', 'origine',
                      'langue_maternelle', 'culture_origine', 'orientation_sexuelle'],
        'persistant': ['taille_cm', 'poids_kg', 'langue_parlee'],
    },
    'famille': {
        'permanent': ['conjoint', 'enfant', 'parent', 'frere', 'soeur',
                      'frere_ou_soeur', 'grand_parent', 'petit_enfant', 'beau_parent',
                      'cousin', 'oncle', 'tante', 'neveu', 'niece',
                      'beau_frere', 'belle_soeur'],
        'persistant': ['statut_relation'],
    },
    'sante': {
        'permanent': ['handicap', 'allergie'],
        'persistant': ['probleme_sante', 'traitement', 'medecin', 'suivi_medical',
                       'addiction', 'regime_alimentaire'],
        'episodique': ['operation'],
    },
    'profession': {
        'permanent': ['metier', 'employeur', 'anciennete_debut'],
        'persistant': ['anciennete', 'horaire_travail', 'permis', 'recherche_emploi',
                       'identifiant_professionnel', 'tarif_consultation', 'competence'],
    },
    'etudes': {
        'permanent': ['diplome', 'ecole'],
        'persistant': ['etudes', 'lieu_etude', 'apprentissage'],
    },
    'loisirs': {
        'permanent': ['aversion_alimentaire'],
        'persistant': ['sport', 'lecture', 'jeu_video', 'cuisine', 'bricolage',
                       'jardinage', 'musique_instrument', 'danse', 'ecriture',
                       'photographie', 'art', 'loisir', 'anciennete_pratique',
                       'interet', 'personnage_jeu', 'progression_jeu', 'objet_jeu',
                       'guide_jeu', 'valeur_jeu',
                       # Goûts et préférences : ce sont des faits de loisir/plaisir
                       'aime', 'n_aime_pas', 'plat_prefere', 'boisson_preferee',
                       'musique_preferee', 'artiste_prefere', 'film_prefere',
                       'serie_preferee', 'livre_prefere', 'auteur_prefere'],
    },
    'croyances': {
        'permanent': ['valeur', 'croyance', 'religion', 'politique'],
        'persistant': ['engagement', 'questionnement', 'theorie', 'stance', 'opinion',
                       'trait', 'force', 'faiblesse', 'peur', 'qualite'],
    },
    'projets': {
        'persistant': ['objectif', 'reve', 'intention', 'projet', 'envie'],
    },
    'amities': {
        'persistant': ['ami', 'collegue', 'voisin', 'relation_sociale', 'mentor',
                       # Liens et rôles déjà reconnus par PREDICATS_LIEN_PERSONNE
                       # (le graphe de connaissances les utilisait alors qu'ils
                       # étaient rejetés à l'entrée — incohérence corrigée ici)
                       'copain', 'copine', 'connaissance', 'coequipier',
                       'chef', 'patron', 'manager', 'subordonne', 'associe',
                       'client', 'fournisseur', 'dentiste', 'kine', 'therapeute',
                       'avocat', 'notaire', 'banquier', 'coach', 'professeur',
                       'entraineur', 'encadrant'],
    },
    'quotidien': {
        'permanent': ['domicile'],
        'persistant': ['vehicule', 'logement', 'equipement', 'animal', 'abonnement',
                       'ordinateur', 'tel_portable', 'logiciel_prefere',
                       'reseau_social', 'habitude_num', 'habitude', 'rituel',
                       'sommeil', 'fumeur', 'bien_etre'],
        'episodique': ['moral', 'stress', 'humeur'],
    },
    'finances': {
        'persistant': ['budget', 'salaire', 'patrimoine', 'credit', 'epargne',
                       'compte_joint', 'mutuelle'],
    },
    'evenements': {
        'permanent': ['deuil'],
        'episodique': ['evenement_vie', 'accident', 'demenagement', 'anecdote'],
    },
}

# Régimes admis — liste fermée. Le LLM en inventait d'autres (« futur »,
# « present », « passe », « engagement ») : 24 souvenirs sur 183 en portaient.
REGIMES = ('permanent', 'persistant', 'episodique')
REGIME_DEFAUT = 'persistant'

# Prédicats STRUCTURELS : régime figé en permanent, non modifiable par le LLM.
# Sans cela, un fait familial mal étiqueté « episodique » serait purgé en 7 jours.
PREDICATS_REGIME_FIGE = {
    'prenom', 'nom', 'date_naissance', 'sexe', 'groupe_sanguin',
    'nationalite', 'lieu_naissance', 'origine', 'langue_maternelle',
    'culture_origine', 'orientation_sexuelle',
    'conjoint', 'enfant', 'parent', 'frere', 'soeur', 'frere_ou_soeur',
    'grand_parent', 'petit_enfant', 'beau_parent',
    'cousin', 'oncle', 'tante', 'neveu', 'niece', 'beau_frere', 'belle_soeur',
    'metier', 'employeur', 'diplome', 'ecole',
    'handicap', 'allergie', 'domicile', 'deuil', 'aversion_alimentaire',
    'valeur', 'croyance', 'religion', 'politique',
}

# Table dérivée : prédicat → (domaine, régime par défaut)
ONTOLOGIE = {}
for _domaine, _regimes in DOMAINES.items():
    for _regime, _predicats in _regimes.items():
        for _p in _predicats:
            ONTOLOGIE[_p] = (_domaine, _regime)

# Liste fermée des prédicats acceptés — DÉRIVÉE de l'ontologie, pour qu'elles ne
# puissent jamais diverger (une seule source de vérité).
PREDICATS_CANONIQUES = set(ONTOLOGIE)


def domaine_de(predicat: str):
    """Domaine sémantique d'un prédicat canonique, ou None s'il est inconnu."""
    if not predicat:
        return None
    return ONTOLOGIE.get(predicat.lower().strip(), (None, None))[0]


def regime_de(predicat: str) -> str:
    """Régime par défaut d'un prédicat (permanent si inconnu)."""
    if not predicat:
        return REGIME_DEFAUT
    return ONTOLOGIE.get(predicat.lower().strip(), (None, REGIME_DEFAUT))[1]


def regime_est_fige(predicat: str) -> bool:
    """Vrai si le régime de ce prédicat ne peut pas être affaibli par le LLM."""
    return (predicat or '').lower().strip() in PREDICATS_REGIME_FIGE


# Alias produits par les modèles → nos trois régimes. Constaté en base :
# « futur » (17), « engagement » (3), « present » (2), « passe » (2).
REGIME_ALIAS = {
    'permanent': 'permanent', 'permanente': 'permanent', 'durable': 'permanent',
    'persistant': 'persistant', 'persistante': 'persistant',
    'episodique': 'episodique', 'épisodique': 'episodique',
    'ponctuel': 'episodique', 'ponctuelle': 'episodique',
    'futur': 'persistant', 'present': 'persistant', 'présent': 'persistant',
    'engagement': 'persistant', 'passe': 'episodique', 'passé': 'episodique',
}


# Plancher de durabilité : le LLM peut rendre un fait PLUS durable, jamais moins.
# Constaté à la mesure du 02/12/2026 : « j'ai commandé une imprimante » sortait en
# 'episodique' — le souvenir aurait été purgé en 7 jours. Les faits de possession
# et d'argent ne descendent donc pas sous 'persistant'. Les faits naturellement
# passagers (probleme_sante, sport essayé une fois…) restent libres.
REGIME_PLANCHER = {
    'equipement': 'persistant', 'vehicule': 'persistant', 'logement': 'persistant',
    'animal': 'persistant', 'abonnement': 'persistant', 'ordinateur': 'persistant',
    'tel_portable': 'persistant', 'consommable': 'persistant',
    'budget': 'persistant', 'patrimoine': 'persistant', 'credit': 'persistant',
    'epargne': 'persistant', 'salaire': 'persistant', 'compte_joint': 'persistant',
    'mutuelle': 'persistant', 'statut_relation': 'persistant',
}

_DURABILITE = {'episodique': 0, 'persistant': 1, 'permanent': 2}


def normalize_regime(valeur: str, predicat: str = None) -> str:
    """Ramène un régime proposé par le LLM vers les trois valeurs admises.

    Trois garde-fous, dans cet ordre :
      1. prédicat structurel → régime FIGÉ (un « enfant » ne s'oublie pas) ;
      2. plancher du prédicat → jamais moins durable que ce que la nature du
         fait impose (un achat n'est pas un épisode) ;
      3. valeur inconnue → régime par défaut du prédicat.
    """
    if predicat and regime_est_fige(predicat):
        return regime_de(predicat)
    defaut = regime_de(predicat) if predicat else REGIME_DEFAUT
    v = str(valeur or '').strip().lower()
    obtenu = REGIME_ALIAS.get(v, defaut)
    # Par défaut, pas de plancher : une grippe peut rester un épisode.
    plancher = REGIME_PLANCHER.get((predicat or '').lower().strip(), 'episodique')
    if _DURABILITE.get(obtenu, 1) < _DURABILITE.get(plancher, 1):
        return plancher
    return obtenu

# Prédicats qui expriment un LIEN avec une personne nommée (pas un simple fait).
# Sert à construire le graphe de connaissance de l'utilisateur : une personne
# n'apparaît en fiche normale que si elle est reliée à lui par au moins un de
# ces prédicats, en chaîne directe ou indirecte (ex: toi → Khadija → Nicolas).
# Volontairement exclus : 'statut_relation' (objet = un statut, pas un nom)
# et 'membre_association' (objet = le nom de l'association, pas une personne).
PREDICATS_LIEN_PERSONNE = {
    # Horizontal — famille et pairs
    'conjoint', 'enfant', 'parent', 'frere', 'soeur', 'grand_parent', 'petit_enfant',
    'beau_parent', 'cousin', 'oncle', 'tante', 'neveu', 'niece', 'beau_frere', 'belle_soeur',
    'ami', 'copain', 'copine', 'connaissance', 'voisin', 'coequipier',
    # Vertical — rôle ou hiérarchie
    'collegue', 'chef', 'patron', 'manager', 'subordonne', 'associe', 'client', 'fournisseur',
    'medecin', 'dentiste', 'kine', 'therapeute', 'avocat', 'notaire', 'banquier',
    'coach', 'professeur', 'entraineur', 'encadrant', 'mentor', 'relation_sociale',
}

# Table de normalisation : prédicat libre → prédicat canonique.
# Le LLM peut inventer n'importe quelle variante — elle est ramenée ici.
PREDICAT_NORMALISATION = {
    # Métier
    'emploi': 'metier', 'travail': 'metier', 'boulot': 'metier',
    'profession': 'metier', 'poste': 'metier', 'fonction': 'metier',
    'job': 'metier', 'activite_professionnelle': 'metier',
    'conducteur': 'metier', 'chauffeur': 'metier',
    'est': 'metier',
    # Infinitifs — table de référence pour le réducteur verbal (step 9)
    'etudier': 'etudes', 'apprendre': 'etudes', 'se_former': 'etudes',
    'travailler': 'metier', 'bosser': 'metier',
    'habiter': 'domicile', 'demeurer': 'domicile',
    'pratiquer': 'sport', 'jouer': 'loisir',
    'aimer': 'aime', 'detester': 'n_aime_pas',
    'conduire': 'metier', 'vivre': 'domicile',
    # Conjoint
    'femme': 'conjoint', 'mari': 'conjoint', 'epoux': 'conjoint',
    'epouse': 'conjoint', 'partenaire': 'conjoint', 'compagnon': 'conjoint',
    'compagne': 'conjoint', 'marie_a': 'conjoint', 'en_couple_avec': 'conjoint',
    # Enfant (sens parent -> enfant)
    'fils': 'enfant', 'fille': 'enfant',
    'enfant_1': 'enfant', 'enfant_2': 'enfant', 'enfant_3': 'enfant', 'enfant_4': 'enfant',
    'a_une_fille': 'enfant', 'a_un_fils': 'enfant', 'a_des_filles': 'enfant',
    # Parent (sens enfant -> parent) — ne jamais collapser vers 'enfant' : direction opposee
    'enfant_de': 'parent', 'pere': 'parent', 'mere': 'parent',
    'prenom_pere': 'parent', 'prenom_mere': 'parent',
    # Domicile
    'adresse': 'domicile', 'ville': 'domicile', 'residence': 'domicile',
    'habitation': 'domicile', 'maison': 'domicile', 'habite': 'domicile',
    'vit_a': 'domicile', 'lieu_habitation': 'domicile',
    # Santé
    'diagnostic': 'probleme_sante', 'pathologie': 'probleme_sante',
    'sante': 'probleme_sante', 'maladie': 'probleme_sante',
    'probleme_de_sante': 'probleme_sante',
    'medecin_traitant': 'medecin', 'medecin_generaliste': 'medecin',
    # Taille / poids
    'taille': 'taille_cm', 'poids': 'poids_kg',
    # Téléphone / équipement
    'telephone': 'tel_portable', 'portable': 'tel_portable', 'smartphone': 'tel_portable', 'gsm': 'tel_portable',
    'possession': 'equipement',
    # École
    'etablissement': 'ecole', 'etablissement_scolaire': 'ecole', 'college': 'ecole',
    # Caractère / comportement
    'comportement': 'trait',
    # Engagement
    'benevolat': 'engagement',
    # Loisirs
    'hobby': 'loisir', 'passion': 'loisir', 'loisir_principal': 'loisir',
    'activite_principale': 'loisir', 'pratique_sportive': 'sport',
    'type_de_velo': 'sport', 'cyclisme': 'sport',
    # Ami
    'ami_proche': 'ami', 'amie': 'ami', 'copain': 'ami', 'copine': 'ami',
    # Projet / objectif
    'projet_principal': 'projet', 'projet_secondaire': 'projet',
    'activite_en_cours': 'projet', 'objectif_actuel': 'objectif',
    'reve_de': 'reve', 'envie_de': 'envie', 'projet_durable': 'objectif',
    'objectif_durable': 'objectif',
    # Valeurs
    'philosophie': 'valeur', 'principe': 'valeur', 'valeur_principale': 'valeur',
    # Opinions
    'conviction': 'stance', 'position': 'stance',
    # Habitudes
    'habitude_alimentaire': 'habitude', 'rituel_quotidien': 'rituel',
    # Goûts génériques
    'apprécie': 'aime', 'apprecie': 'aime', 'adore': 'aime',
    'preference': 'aime', 'gout': 'aime',
    # Caractère
    'personnalite': 'trait', 'caractere': 'trait',
    # Possessions
    'possede': 'equipement', 'a_recupere': 'equipement',
    # Résidence
    'compagne': 'conjoint',
    # Divers
    'pratique': 'sport', 'frequence_de_pratique': 'habitude',
    'contrainte': 'habitude', 'usage_du_velo': 'sport',
    'participation': 'evenement_vie', 'a_participe_a': 'evenement_vie',
    'a_celebre': 'evenement_vie', 'a_visite': 'evenement_vie',
    'a_voyage': 'evenement_vie',
}

# Mapping des accents courants → ASCII
_ACCENTS = str.maketrans(
    'àâäéèêëîïôöùûüçæœÀÂÄÉÈÊËÎÏÔÖÙÛÜÇÆŒ',
    'aaaeeeeiioouuucaoAAAEEEEIIOOUUUCAO'
)

# Négations → prédicat canonique
_NEGATIONS = {
    "n'aime_pas":              'n_aime_pas',
    "naime_pas":               'n_aime_pas',
    "n_aime_pas":              'n_aime_pas',
    "aime_pas":                'n_aime_pas',
    "deteste":                 'n_aime_pas',
    "ne_supporte_pas":         'n_aime_pas',
    "ne_mange_pas":            'aversion_alimentaire',
    "n'aime_pas_le_poisson":   'aversion_alimentaire',
    "n'aime_pas_manger":       'aversion_alimentaire',
    "intolerante_a":           'allergie',
    "intolerant_a":            'allergie',
    "ne_boit_pas":             'n_aime_pas',
    "n'aime_pas_le":           'n_aime_pas',
    "n'aime_pas_les":          'n_aime_pas',
    "ne_joue_pas":             'n_aime_pas',
    "ne_regarde_pas":          'n_aime_pas',
    "ne_lit_pas":              'n_aime_pas',
}

# Fautes d'orthographe courantes → forme correcte puis canonique
_FAUTES = {
    'practique':      'sport',
    'pracique':       'sport',
    'metiers':        'metier',
    'profésion':      'metier',
    'profesion':      'metier',
    'profestion':     'metier',
    'conjoit':        'conjoint',
    'conjointe':      'conjoint',
    'enfents':        'enfant',
    'allegie':        'allergie',
    'allergie':       'allergie',
    'domicil':        'domicile',
    'addresse':       'domicile',
    'adresse':        'domicile',
    'hobbie':         'loisir',
    'hobbies':        'loisir',
    'objetif':        'objectif',
    'objectifs':      'objectif',
}

def normalize_predicat(predicat: str) -> str:
    """Normalise un prédicat libre vers sa forme canonique.
    Étapes : accents → apostrophes → espaces → négations → fautes → table → canoniques.
    """
    # 1. Minuscules + strip
    p = predicat.lower().strip()
    # 2. Supprimer les accents
    p = p.translate(_ACCENTS)
    # 3. Normaliser apostrophes et tirets
    p = p.replace("'", '_').replace("'", '_').replace('-', '_').replace(' ', '_')
    # 4. Supprimer les doubles underscores
    while '__' in p:
        p = p.replace('__', '_')
    p = p.strip('_')

    # 5. Négations
    if p in _NEGATIONS:
        canon = _NEGATIONS[p]
        print(f"[MEMORY] 🔀 Prédicat normalisé : '{predicat}' → '{canon}'")
        return canon

    # 6. Fautes d'orthographe
    if p in _FAUTES:
        canon = _FAUTES[p]
        print(f"[MEMORY] 🔀 Prédicat normalisé (faute) : '{predicat}' → '{canon}'")
        return canon

    # 7. Table de normalisation principale
    if p in PREDICAT_NORMALISATION:
        canon = PREDICAT_NORMALISATION[p]
        if canon != p:
            print(f"[MEMORY] 🔀 Prédicat normalisé : '{predicat}' → '{canon}'")
        return canon

    # 8. Déjà canonique (après nettoyage accents)
    if p in PREDICATS_CANONIQUES:
        return p

    # 9. Réduction verbale — tente de reconstruire l'infinitif 1er groupe (-er)
    # Couvre toutes les formes conjuguées sans les lister explicitement.
    # ex : 'etudie' → strip 'e' → 'etudi' + 'er' = 'etudier' → 'etudes'
    _VERB_SUFFIXES = ['aient', 'iez', 'ions', 'ait', 'ais', 'ent', 'ons', 'ez', 'es', 'e']
    for suffix in _VERB_SUFFIXES:
        if p.endswith(suffix) and len(p) > len(suffix) + 2:
            candidate = p[:-len(suffix)] + 'er'
            if candidate in PREDICAT_NORMALISATION:
                canon = PREDICAT_NORMALISATION[candidate]
                print(f"[MEMORY] 🔀 Verbe reduit : '{predicat}' -> '{candidate}' -> '{canon}'")
                return canon
            if candidate in PREDICATS_CANONIQUES:
                print(f"[MEMORY] 🔀 Verbe reduit : '{predicat}' -> '{candidate}'")
                return candidate

    # 10. Inconnu — rejeté : la taxonomie est une liste fermée. Un prédicat non
    #     reconnu polluerait l'index thématique et le rappel — mieux vaut refuser
    #     le triplet (le log permet d'étendre la liste si besoin).
    print(f"[MEMORY] ⛔ Prédicat inconnu rejeté : '{predicat}' -> '{p}'")
    return None

# ── Groupes de synonymes — déduplication résiduelle après normalisation ───────
PREDICAT_SYNONYMES = {
    'metier':          {'emploi', 'travail', 'boulot', 'profession', 'poste', 'fonction'},
    'conjoint':        {'femme', 'mari', 'epoux', 'epouse', 'partenaire', 'compagnon', 'compagne'},
    'enfant':          {'fils', 'fille', 'enfant_1', 'enfant_2', 'enfant_3', 'enfant_4'},
    'domicile':        {'maison', 'logement', 'residence', 'adresse', 'habitation', 'ville'},
    'loisir':          {'loisir_principal', 'hobby', 'passion', 'activite_principale'},
    'probleme_sante':  {'sante', 'diagnostic', 'traitement', 'pathologie', 'maladie'},
    'valeur':          {'valeur_principale', 'croyance', 'philosophie', 'principe'},
    'projet':          {'projet_principal', 'projet_secondaire', 'activite_en_cours', 'objectif'},
    'ami':             {'ami_proche', 'copain', 'copine', 'amie'},
    'stance':          {'opinion', 'conviction', 'position'},
    'sport':           {'pratique_sportive', 'cyclisme', 'activite_sportive'},
}

# Table de lookup inverse : predicat → nom du groupe canonique
_SYNONYME_GROUPE: dict[str, str] = {}
for _canon, _syns in PREDICAT_SYNONYMES.items():
    _SYNONYME_GROUPE[_canon] = _canon
    for _s in _syns:
        _SYNONYME_GROUPE[_s] = _canon

# Prédicats pouvant avoir plusieurs valeurs distinctes pour un même sujet.
# Pour ces prédicats, sujet+prédicat ne suffit pas à identifier un doublon :
# l'objet doit aussi correspondre.
PREDICATS_MULTI_VALEUR = {
    # Enfants / parents — un sujet peut avoir plusieurs enfants ET plusieurs parents
    'fils', 'fille', 'enfant', 'parent',
    'enfant_1', 'enfant_2', 'enfant_3', 'enfant_4',
    # Fratrie
    'frere', 'soeur', 'frere_ou_soeur',
    # Amis
    'ami', 'amie', 'ami_proche', 'copain', 'copine',
    # Professionnel
    'collegue',
}

# Bonus de renforcement par catégorie
RENFORCEMENT = {
    'famille':    0.5,
    'sante':      0.5,
    'croyances':  0.5,
    'profession': 0.3,
    'loisirs':    0.3,
    'projets':    0.4,
    'quotidien':  0.2,
    'etudes':     0.3,
    'amities':    0.3,
}

def effective_poids(m: dict) -> float:
    """Poids effectif d'un souvenir : c'est le RÉGIME qui gouverne l'oubli.

    Le régime est relu via normalize_regime() plutôt que lu brut : une valeur
    inventée par un ancien modèle (« futur », « present », « passe ») et un
    prédicat structurel mal étiqueté sont corrigés à la lecture, sans migration.
    """
    regime = normalize_regime(m.get('type_temporal'), m.get('predicat'))
    if regime == 'permanent':
        return float(m.get('poids', 1.0))
    rate = DECAY_PAR_REGIME.get(regime, DECAY_PAR_REGIME['persistant'])
    if rate == 0.0:
        return float(m.get('poids', 1.0))
    try:
        from datetime import datetime
        ts = m.get('timestamp', '')
        if ts:
            dt = datetime.fromisoformat(ts)
            jours = (datetime.now() - dt).total_seconds() / 86400
            poids = float(m.get('poids', 1.0)) * ((1 - rate) ** jours)
            return round(poids, 4)
    except Exception:
        pass
    return float(m.get('poids', 1.0))

# ══════════════════════════════════════════
# VALIDATION + DÉDUPLICATION
# ══════════════════════════════════════════

_SUJETS_INTERDITS = {'utilisateur', 'user', 'je', 'moi', 'tu', 'il', 'elle', ''}

def _is_valid(s: dict) -> bool:
    sujet = (s.get('sujet') or '').strip().lower()
    return bool(
        sujet and
        sujet not in _SUJETS_INTERDITS and
        s.get('predicat') and
        (s.get('objet') or s.get('valeur'))
    )

def _find_duplicate(new: dict, existing: list) -> Optional[dict]:
    """
    Cherche un doublon dans existing.
    Deux souvenirs sont dupliqués si :
      - même sujet (après résolution d'alias)
      - même prédicat exact OU prédicats dans le même groupe de synonymes
    Pour les prédicats MULTI_VALEUR (fille, ami, collègue…),
    l'objet doit aussi correspondre — fille=Maïssane ≠ fille=Maya.
    """
    ns = _normalize(_resolve_alias(new.get('sujet', '')))
    np = _normalize(new.get('predicat', ''))
    no = _normalize(new.get('objet', ''))
    np_groupe = _SYNONYME_GROUPE.get(np)
    is_multi = np in PREDICATS_MULTI_VALEUR

    for e in existing:
        es = _normalize(_resolve_alias(e.get('sujet', '')))
        ep = _normalize(e.get('predicat', ''))
        if es != ns:
            continue
        # Match exact prédicat
        if ep == np:
            if is_multi:
                if _normalize(e.get('objet', '')) == no:
                    return e
            else:
                return e
        # Match par groupe de synonymes
        if np_groupe and _SYNONYME_GROUPE.get(ep) == np_groupe:
            if is_multi:
                if _normalize(e.get('objet', '')) == no:
                    return e
            else:
                return e
    return None

def _normalize(text: str) -> str:
    return text.lower().strip()


def _resolve_alias(name: str) -> str:
    """Résout les alias de prénoms : Meï → Maïssane."""
    return ALIASES.get(name.lower().strip(), name.strip())

def _is_prenom(s: str) -> bool:
    """Retourne True si la chaîne ressemble à un prénom ou nom propre court.
    Rejette les descriptions longues utilisées comme objets de relation.
    """
    s = s.strip()
    if not s:
        return False
    # Trop long = description, pas un prénom
    if len(s) > 25:
        return False
    # Trop de mots = phrase descriptive
    mots = s.split()
    if len(mots) > 3:
        return False
    # Commence par un mot-outil = description
    mots_outils = {'qui', 'que', 'pour', 'avec', 'de', 'du', 'le', 'la',
                   'les', 'un', 'une', 'des', 'non', 'pas', 'très', 'trop',
                   'ma', 'ta', 'sa', 'mon', 'ton', 'son',
                   'mes', 'tes', 'ses', 'notre', 'votre', 'leur', 'leurs'}
    if mots[0].lower() in mots_outils:
        return False
    return True

# ── Identité de l'utilisateur et genre (défini par la personne elle-même) ──
_SELF_TOKENS = {'moi', 'je', 'utilisateur', 'user', 'soi', 'moi-meme', 'moi meme'}

def _est_utilisateur(nom: str) -> bool:
    """True si `nom` désigne l'utilisateur (jeton de soi, ou prénom déclaré)."""
    n = (nom or '').strip().lower()
    if n in _SELF_TOKENS:
        return True
    try:
        from core.database import get_setting
        un = (get_setting('user_name', '') or '').strip().lower()
        return bool(un) and un != 'utilisateur' and n == un
    except Exception:
        return False

def sujets_relies(memories: list) -> set:
    """Calcule l'ensemble des sujets reliés à l'utilisateur (directement ou en
    chaîne), via les prédicats de PREDICATS_LIEN_PERSONNE. Renvoie des noms
    normalisés (compatibles avec _normalize()) ; l'utilisateur y figure toujours.
    Une personne absente de cet ensemble est un "évoqué sans lien" (ex: une
    célébrité mentionnée en passant, sans rapport avec l'utilisateur)."""
    edges = {}
    for m in memories:
        if m.get('predicat', '') not in PREDICATS_LIEN_PERSONNE:
            continue
        sujet = (m.get('sujet') or '').strip()
        objet = (m.get('objet') or m.get('valeur') or '').strip()
        if not sujet or not objet or not _is_prenom(objet):
            continue
        s, o = _normalize(sujet), _normalize(objet)
        if not s or not o:
            continue
        edges.setdefault(s, set()).add(o)
        edges.setdefault(o, set()).add(s)

    try:
        from core.database import get_setting
        depart = (get_setting('user_name', '') or '').strip()
    except Exception:
        depart = ''
    depart_n = _normalize(depart) if depart else None
    if not depart_n:
        return set()

    relies = {depart_n}
    file_attente = [depart_n]
    while file_attente:
        courant = file_attente.pop()
        for voisin in edges.get(courant, ()):
            if voisin not in relies:
                relies.add(voisin)
                file_attente.append(voisin)
    return relies

def _genrer_fratrie(predicat_neutre: str) -> str:
    """Genre la réciproque de fratrie selon le genre que la personne a défini
    elle-même (réglage `user_genre`). Non défini → neutre conservé."""
    try:
        from core.database import get_setting
        g = (get_setting('user_genre', '') or '').strip().lower()
    except Exception:
        g = ''
    if g == 'masculin':
        return 'frere'
    if g == 'feminin':
        return 'soeur'
    return predicat_neutre

# Groupe de synonymes couvrant toutes les variantes du lien de couple.
# Un seul partenaire actif a la fois : epouse/epoux/mari/femme/compagnon/
# compagne/partenaire/conjoint sont la meme relation pour cette regle.
_PARTENAIRE_PREDICATS = PREDICAT_SYNONYMES.get('conjoint', set()) | {'conjoint'}

def _purger_partenaires_concurrents(sujet: str, nouvel_objet: str, existing: list):
    """Supprime tout ancien lien de couple de `sujet` vers un objet different
    de `nouvel_objet`. Garantit qu'un seul partenaire est enregistre a la fois
    (ex : on ne peut pas avoir 'conjoint' ET 'epouse' pointant vers deux
    personnes differentes en meme temps)."""
    ns = _normalize(_resolve_alias(sujet))
    no = _normalize(nouvel_objet)
    a_supprimer = [
        e for e in existing
        if _normalize(_resolve_alias(e.get('sujet', ''))) == ns
        and _normalize(e.get('predicat', '')) in _PARTENAIRE_PREDICATS
        and _normalize(e.get('objet', '')) != no
    ]
    for e in a_supprimer:
        print(f"[MEMORY] Ancien partenaire retire : {e.get('sujet')} / {e.get('predicat')} = {e.get('objet')} (remplace par {nouvel_objet})")
        delete_memory(e['key'])
        existing.remove(e)


def _retirer_anciens_reciproques(sujet: str, ancien: str, nouveau: str, existing: list):
    """Quand le partenaire de `sujet` change, l'ancien ne le désigne plus."""
    ns = _normalize(_resolve_alias(sujet))
    na = _normalize(_resolve_alias(ancien))
    if not na or na == _normalize(_resolve_alias(nouveau)):
        return
    for e in list(existing):
        if (_normalize(_resolve_alias(e.get('sujet', ''))) == na
                and _normalize(e.get('predicat', '')) in _PARTENAIRE_PREDICATS
                and _normalize(_resolve_alias(e.get('objet', ''))) == ns):
            delete_memory(e['key'])
            existing.remove(e)


def _save_symmetric(record: dict, existing: list):
    """Cree le souvenir symetrique d'une relation si applicable.
    Toute relation presente dans PREDICATS_INVERSES genere sa reciproque,
    horizontale (conjoint, ami...) comme verticale (parent/enfant...) —
    le LLM n'extrait plus jamais les deux sens, c'est le code qui s'en charge seul."""
    predicat = record.get('predicat', '')
    if predicat not in PREDICATS_INVERSES:
        return
    sujet = record.get('sujet', '').strip()
    objet = record.get('objet', '').strip()
    if not sujet or not objet:
        return
    # Ne créer la symétrique que si l'objet ressemble à un prénom réel
    if not _is_prenom(objet):
        print(f"[MEMORY] ⏭️ Symétrique ignorée : '{objet}' n'est pas un prénom")
        return

    # Purge des anciens partenaires concurrents avant de créer la symétrique
    if predicat in _PARTENAIRE_PREDICATS:
        _purger_partenaires_concurrents(sujet, objet, existing)
        _purger_partenaires_concurrents(objet, sujet, existing)

    pred_sym = normalize_predicat(PREDICATS_INVERSES[predicat])
    if not pred_sym:
        return
    # Réciproque de fratrie concernant l'utilisateur → genrer selon le genre défini par la personne.
    if pred_sym == 'frere_ou_soeur' and _est_utilisateur(objet):
        pred_sym = _genrer_fratrie(pred_sym)
    sym = {
        'key':             f"mem_{uuid.uuid4().hex[:8]}",
        'type':            'relation',
        'sujet':           _resolve_alias(objet),
        'predicat':        pred_sym,
        'objet':           sujet,
        'valeur':          sujet,
        'confiance':       record.get('confiance', 0.9),
        'valence':         0.0,
        'sensibilite':     'neutre',
        'cumulatif':       0,
        'categorie':       'famille',
        'profondeur':      record.get('profondeur', 3),
        'type_temporal':   'permanent',
        'expiration':      None,
        'timestamp':       datetime.now().isoformat(),
        'repetitions':     0,
        'poids':           record.get('poids', 1.0),
        'embedding':       None,
        'memoire_type':    'identite',
        'last_reinforced': None,
        'contexte':        record.get('contexte', ''),
        'registre':        record.get('registre', 'neutre'),
    }
    if not _find_duplicate(sym, existing):
        if est_oublie(sym):
            print(f"[MEMORY] 🚫 Symétrique oubliée : {sym['sujet']} / "
                  f"{sym['predicat']} = {sym['objet']}")
            return
        save_memory(sym)
        existing.append(sym)
        print(f"[MEMORY] 🔁 Symétrique : {sym['sujet']} / {sym['predicat']} = {sym['objet']}")

# ══════════════════════════════════════════
# RAPPEL CONTEXTUEL
# ══════════════════════════════════════════

def recall(query: str, limit: int = 20) -> list:
    from difflib import SequenceMatcher
    from core.database import search_memory_fts, get_memories_by_keys, get_permanent_memories

    # ── Résolution des alias dans la requête (Meï → maïssane, etc.)
    query_resolved = query.lower()
    for alias, canon in ALIASES.items():
        query_resolved = query_resolved.replace(alias, canon.lower())

    # ── Mots significatifs : > 1 char pour capturer les prénoms courts
    words = [w for w in re.split(r'\W+', query_resolved) if len(w) > 1]

    def _fuzzy(a: str, b: str) -> float:
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()

    # ── Embedding de la requête — calculé une seule fois (candidats ET scoring)
    query_vec = _embed(query_resolved) if _is_embeddings_enabled() else None

    # ── 1. Candidats FTS5 (pré-filtrage rapide par mots-clés côté SQLite)
    fts_keys  = set(search_memory_fts(query_resolved, limit=50))

    # ── 2. Candidats vectoriels (recherche par sens, même sans mot commun)
    vec_keys  = set(_vector_candidate_keys(query_vec, limit=50))

    # ── 3. Permanents — toujours injectés quelle que soit la requête
    permanents = get_permanent_memories()
    perm_keys  = {m['key'] for m in permanents}

    # ── 4. Récupérer uniquement les enregistrements utiles
    candidate_keys = list(fts_keys | vec_keys | perm_keys)
    if not candidate_keys:
        return []

    memories = get_memories_by_keys(candidate_keys)

    scored = []
    permanent_fallback = []

    for m in memories:
        ep = effective_poids(m)
        is_permanent = normalize_regime(m.get('type_temporal'),
                                        m.get('predicat')) == 'permanent'

        if ep < POIDS_RECALL_MIN and not is_permanent:
            continue

        sujet = m.get('sujet', '').lower()
        text  = f"{sujet} {m.get('predicat','')} {m.get('valeur','')} {m.get('objet','')}".lower()

        score = 0.0

        # Match exact mot-à-mot
        for w in words:
            if w in text:
                score += 1.0

        # Match flou sur le sujet (fautes d'orthographe sur noms propres)
        for w in words:
            if len(w) > 3:
                fs = _fuzzy(w, sujet)
                if fs > 0.75:
                    score += fs * 0.8

        # Bonus FTS5 (candidat confirmé par l'index)
        if m.get('key') in fts_keys:
            score += 0.5

        # Bonus cosinus (recherche par sens)
        raw_emb = m.get('embedding')
        if raw_emb and query_vec is not None:
            mem_vec, _emb_model = _parse_embedding(raw_emb)
            if mem_vec is not None and (_emb_model is None or _emb_model == _EMBED_MODEL_NAME):
                sim = _cosine(query_vec, mem_vec)
                if sim > 0.7:
                    score += sim * 1.5
                elif sim > 0.5:
                    score += sim * 0.8

        # Bonus poids effectif + confiance
        score += ep * 0.2
        score += float(m.get('confiance', 1.0)) * 0.1

        if score > 0:
            scored.append((score, m))
        elif is_permanent:
            permanent_fallback.append((ep * 0.1, m))

    scored.sort(key=lambda x: x[0], reverse=True)
    result = [m for _, m in scored[:limit]]

    # ── Compléter avec les permanents sans score
    result_keys = {m.get('key') for m in result}
    for _, m in sorted(permanent_fallback, key=lambda x: x[0], reverse=True):
        if len(result) >= limit:
            break
        if m.get('key') not in result_keys:
            result.append(m)
            result_keys.add(m.get('key'))

    return result


# ══════════════════════════════════════════
# VERROUS MÉMOIRE — éditions manuelles (🧠)
# ══════════════════════════════════════════

def _get_locks() -> set:
    """Retourne l'ensemble des clés verrouillées manuellement."""
    from core.database import get_setting
    raw = get_setting('memory_locks', '[]')
    try:
        return set(json.loads(raw))
    except Exception:
        return set()

def _add_lock(key: str):
    from core.database import get_setting, set_setting
    locks = _get_locks()
    locks.add(key)
    set_setting('memory_locks', json.dumps(list(locks)))

def is_locked(key: str) -> bool:
    return key in _get_locks()

def lock_memory(key: str):
    """Verrouille un souvenir — ne sera plus jamais écrasé par extraction."""
    _add_lock(key)
    print(f"[MEMORY] 🔒 Verrouillé : {key}")

def unlock_memory(key: str):
    """Déverrouille un souvenir — de nouveau renforçable/corrigeable par l'extraction."""
    from core.database import set_setting
    locks = _get_locks()
    if key in locks:
        locks.discard(key)
        set_setting('memory_locks', json.dumps(list(locks)))
        print(f"[MEMORY] 🔓 Déverrouillé : {key}")


# ══════════════════════════════════════════
# OUBLI — un souvenir supprimé à la main ne revient pas
# ══════════════════════════════════════════
# Pourquoi (22/12/2026) : le worker mémoire relit les 80 derniers messages
# d'un fil à chaque nouveau message. Un fait supprimé à la main — par exemple
# une parenté inventée par une extraction — pouvait donc être réappris depuis
# un vieux message, et le souvenir semblait « revenir » tout seul.
# La liste d'oubli garde la trace des triplets supprimés (réglage
# `memory_oublis`, même mécanique que `memory_locks`) et save_inline_memory
# refuse de les recréer. Supprimer un lien met aussi sa réciproque en oubli :
# pas de demi-couple qui repousse l'autre sens.

def _cle_oubli(sujet: str, predicat: str, objet: str) -> str:
    """Clé normalisée d'un triplet : 'sujet|predicat|objet' en minuscules."""
    return '%s|%s|%s' % (_normalize(sujet or ''), _normalize(predicat or ''),
                         _normalize(objet or ''))


def get_oublis() -> set:
    from core.database import get_setting
    raw = get_setting('memory_oublis', '[]')
    try:
        return set(json.loads(raw))
    except Exception:
        return set()


def _set_oublis(oublis: set):
    from core.database import set_setting
    set_setting('memory_oublis', json.dumps(sorted(oublis)))


def est_oublie(record: dict) -> bool:
    """True si ce triplet a été supprimé à la main et ne doit pas revenir."""
    return _cle_oubli(record.get('sujet'), record.get('predicat'),
                      record.get('objet')) in get_oublis()


def oublier_triplet(sujet: str, predicat: str, objet: str) -> list:
    """Inscrit un triplet supprimé à la main dans la liste d'oubli, avec sa
    réciproque quand le prédicat est symétrique. Rend les clés ajoutées."""
    sujet = (sujet or '').strip()
    predicat = (predicat or '').strip()
    objet = (objet or '').strip()
    if not sujet or not predicat or not objet:
        return []
    oublis = get_oublis()
    ajoutes = [_cle_oubli(sujet, predicat, objet)]
    inverse = PREDICATS_INVERSES.get(predicat)
    if inverse:
        inverse = normalize_predicat(inverse) or inverse
        ajoutes.append(_cle_oubli(objet, inverse, sujet))
    nouveaux = [c for c in ajoutes if c not in oublis]
    if nouveaux:
        _set_oublis(oublis | set(nouveaux))
        print(f"[MEMORY] 🚫 Oubli inscrit : {', '.join(nouveaux)}")
    return nouveaux


def lever_oubli(cle: str) -> bool:
    """Retire une clé de la liste d'oubli (un fait peut redevenir vrai).
    Rend True si elle y était."""
    oublis = get_oublis()
    if cle not in oublis:
        return False
    oublis.discard(cle)
    _set_oublis(oublis)
    print(f"[MEMORY] ♻️ Oubli levé : {cle}")
    return True


def save_inline_memory(record: dict, user_msg: str = '', existing: list = None):
    """Enregistre un souvenir et tout ce qui l'accompagne (réciproque, ancien
    partenaire) en une seule transaction."""
    from core.database import transaction
    with transaction():
        return _enregistrer_souvenir(record, user_msg, existing)


def _enregistrer_souvenir(record: dict, user_msg: str = '', existing: list = None):
    """
    Sauvegarde un souvenir issu du path inline (%%MEM%%).
    - Souvenir verrouillé (édition manuelle 🧠) → ignoré
    - Signal de correction explicite → met à jour objet/valeur même sur prédicat protégé
    - Sinon → renforce le poids uniquement si prédicat protégé
    - existing : liste pré-chargée (évite un SELECT * par appel si plusieurs tags %%MEM%%)
    """
    if existing is None:
        existing = get_all_memory()

    # Filtre valeurs creuses -- aucun interet semantique a stocker
    _VALEURS_CREUSES = {
        '', 'oui', 'non', 'non specifie', 'non_specifie', 'inconnu',
        'aucun', 'aucune', 'n/a', 'na', '?', 'vide', 'unknown',
        'non precise', 'non_precise', 'pas precise',
    }
    objet_brut = record.get('objet', '').strip().lower()
    if objet_brut in _VALEURS_CREUSES:
        print(f"[MEMORY] ⏭️ Valeur creuse ignoree : {record.get('sujet')} / {record.get('predicat')} = '{record.get('objet')}'")
        return

    # Validation du sujet — doit ressembler à un prénom réel
    # Bloque : groupes nominaux ('mon fils'), verbes ('mis_au_chomage'),
    # rôles génériques ('père', 'collègue non nommé'), nom de l'assistant ('NIMM')
    _sujet_brut = record.get('sujet', '').strip()
    _SUJETS_BLOQUES = {'nimm', 'assistant', 'ia', 'bot', 'pere', 'mere', 'fils', 'fille',
                       'enfant', 'collegue', 'voisin', 'medecin', 'ami', 'amie', 'chef', 'patron'}
    if not _is_prenom(_sujet_brut) or _sujet_brut.lower() in _SUJETS_BLOQUES:
        print(f"[MEMORY] ⛔ Sujet rejeté (non-prénom) : '{_sujet_brut}' / {record.get('predicat')} = {record.get('objet')}")
        return

    # Normalisation du prédicat vers la taxonomie canonique
    _pred_brut = record.get('predicat', '')
    record['predicat'] = normalize_predicat(_pred_brut)
    if not record['predicat']:
        # Quarantaine explicite, plus de perte sèche : le fait est conservé sous
        # 'anecdote' (régime episodique, purgé au bout de 30 jours) et le libellé
        # d'origine reste dans le contexte. Le journal dit tout, en clair.
        print(f"[MEMORY] ⚠️ Prédicat inconnu mis en quarantaine : "
              f"{record.get('sujet')} / '{_pred_brut}' = {record.get('objet')}")
        record['contexte'] = ((record.get('contexte') or '') +
                              f" [prédicat d'origine : {_pred_brut}]").strip()
        record['predicat'] = 'anecdote'
        record['profondeur'] = 3
    # Régime temporel ramené à la liste fermée ; figé pour les faits structurels
    record['type_temporal'] = normalize_regime(record.get('type_temporal'),
                                               record['predicat'])
    # Domaine : l'ontologie fait foi (le LLM ne le choisit plus)
    record['categorie'] = domaine_de(record['predicat']) or _infer_categorie(record['predicat'])
    # Garantie registre — valeur par défaut si absent (anciens chemins, %%MEM%% legacy)
    record.setdefault('registre', 'neutre')
    # Fait supprimé à la main : on refuse de le réapprendre (liste d'oubli).
    # Sans ce garde-fou, le worker relisant les 80 derniers messages d'un fil
    # pouvait recréer un souvenir effacé depuis une vieille conversation.
    if est_oublie(record):
        print(f"[MEMORY] 🚫 Oublié (supprimé à la main) : {record.get('sujet')} / "
              f"{record['predicat']} = {record.get('objet')}")
        return
    duplicate = _find_duplicate(record, existing)

    if duplicate:
        # Priorité absolue : édition manuelle
        if is_locked(duplicate['key']):
            print(f"[MEMORY] 🔒 Ignoré (verrouillé) : {duplicate['sujet']} / {duplicate['predicat']}")
            return

        now = datetime.now()
        last_reinforced = duplicate.get('last_reinforced')
        cooldown_ok = True
        if last_reinforced:
            try:
                delta = (now - datetime.fromisoformat(last_reinforced)).total_seconds()
                if delta < 86400:
                    cooldown_ok = False
            except Exception:
                pass

        categorie     = duplicate.get('categorie', 'quotidien')
        predicat_norm = _normalize(record.get('predicat', ''))

        if cooldown_ok:
            bonus         = RENFORCEMENT.get(categorie, 0.3)
            nouveau_poids = min(float(duplicate.get('poids', 1.0)) + bonus, 5.0)
            nouvelles_rep = int(duplicate.get('repetitions', 0)) + 1
        else:
            nouveau_poids = float(duplicate.get('poids', 1.0))
            nouvelles_rep = int(duplicate.get('repetitions', 0))

        # Correction naturelle : signal explicite, prédicat non protégé, ou nouveau plus récent
        correction_explicite = any(s in user_msg.lower() for s in SIGNAUX_CORRECTION) if user_msg else False
        # Résolution par récence — le triplet le plus récent prime sur le plus lourd
        try:
            ts_new = datetime.fromisoformat(record.get('timestamp', ''))
            ts_old = datetime.fromisoformat(duplicate.get('timestamp', ''))
            plus_recent = ts_new > ts_old
        except Exception:
            plus_recent = False
        if correction_explicite or predicat_norm not in PREDICATS_PROTEGES or plus_recent:
            nouvel_objet    = record.get('objet',  duplicate.get('objet', ''))
            nouvelle_valeur = record.get('valeur', duplicate.get('valeur', ''))
        else:
            nouvel_objet    = duplicate.get('objet', '')
            nouvelle_valeur = duplicate.get('valeur', '')

        type_temporal = duplicate.get('type_temporal', 'persistant')
        if nouveau_poids >= POIDS_PERMANENT_SEUIL or nouvelles_rep >= REPETITIONS_PERMANENT_SEUIL:
            type_temporal = 'permanent'

        updated = {
            **duplicate,
            'objet':           nouvel_objet,
            'valeur':          nouvelle_valeur,
            'poids':           nouveau_poids,
            'repetitions':     nouvelles_rep,
            'type_temporal':   type_temporal,
            'last_reinforced': now.isoformat() if cooldown_ok else duplicate.get('last_reinforced'),
            'timestamp':       now.isoformat(),
        }
        # Changement de partenaire : retirer les anciens liens, dans les deux
        # sens, AVANT d'écrire le nouveau.
        if _normalize(updated.get('predicat', '')) in _PARTENAIRE_PREDICATS:
            _retirer_anciens_reciproques(updated.get('sujet', ''), duplicate.get('objet', ''),
                                         updated.get('objet', ''), existing)
        # La liste doit refléter la base : remplacer l'entrée, pas en ajouter une
        # seconde sous la même clé (la purge effaçait alors la ligne neuve).
        existing[:] = [e for e in existing if e.get('key') != updated.get('key')]
        existing.append(updated)
        save_memory(updated)
        _save_symmetric(updated, existing)
        label = '✏️ Corrigé' if correction_explicite else '🔄 Renforcé'
        print(f"[MEMORY] {label} : {duplicate['sujet']} / {duplicate['predicat']} (poids={nouveau_poids:.2f})")
    else:
        # Un seul partenaire actif à la fois : purge avant d'écrire le nouveau lien
        if _normalize(record.get('predicat', '')) in _PARTENAIRE_PREDICATS:
            _purger_partenaires_concurrents(record.get('sujet', ''), record.get('objet', ''), existing)
        # Calcul embedding si disponible (sujet + prédicat + valeur + objet)
        vec = _embed(f"{record.get('sujet','')} {record.get('predicat','')} {record.get('valeur','')} {record.get('objet','')}")
        if vec is not None:
            record['embedding'] = _serialize_embedding(vec)
        record.setdefault('registre', 'neutre')
        save_memory(record)
        existing.append(record)
        _save_symmetric(record, existing)
        print(f"[MEMORY] ✅ {record['sujet']} / {record['predicat']} = {record['objet']} (poids={record['poids']:.2f})")


# ══════════════════════════════════════════
# EXTRACTION TAGS — parse %%MEM%% / %%DOMINANT%%
# ══════════════════════════════════════════

_CATEGORIE_KEYWORDS = {
    'profession': {
        'metier', 'emploi', 'travail', 'boulot', 'employeur', 'entreprise',
        'societe', 'poste', 'fonction', 'profession', 'projet', 'activite',
        'formation', 'stage', 'salaire', 'contrat', 'debut', 'carriere',
    },
    'famille': {
        'conjoint', 'femme', 'mari', 'epoux', 'epouse', 'partenaire',
        'compagnon', 'compagne', 'enfant', 'fils', 'fille', 'pere', 'mere',
        'frere', 'soeur', 'parent', 'grand', 'cousin', 'oncle', 'tante',
        'beau', 'belle', 'famille', 'neveu', 'niece',
    },
    'loisirs': {
        'loisir', 'sport', 'hobby', 'passion', 'cinema', 'musique',
        'lecture', 'jeu', 'cuisine', 'jardinage', 'bricolage', 'voyage',
        'collection', 'danse', 'art', 'dessin', 'photo',
    },
    'croyances': {
        'valeur', 'croyance', 'philosophie', 'religion', 'principe',
        'ethique', 'moral', 'foi', 'spirituel', 'conviction',
    },
    'sante': {
        'maladie', 'sante', 'medecin', 'traitement', 'handicap',
        'douleur', 'allergie', 'medicament', 'operation', 'kine',
        'therapie', 'regime', 'poids', 'fatigue',
    },
    'amities': {
        'ami', 'amie', 'copain', 'copine', 'collegue', 'chef', 'patron',
        'manager', 'superieur', 'voisin', 'connaissance',
    },
}


def _infer_categorie(predicat: str) -> str:
    """Domaine sémantique d'un prédicat.

    L'ontologie fait foi : le domaine est déclaré par le prédicat, il n'est plus
    deviné. Les mots-clés ne servent plus que de repli pour les prédicats hors
    liste laissés par d'anciennes versions (possession, telephone,
    medecin_traitant…), afin de ne pas les jeter dans « quotidien ».
    """
    dom = domaine_de(predicat)
    if dom:
        return dom
    p = (predicat or '').lower().strip()
    for cat, keywords in _CATEGORIE_KEYWORDS.items():
        if p in keywords:
            return cat
    for cat, keywords in _CATEGORIE_KEYWORDS.items():
        for kw in keywords:
            if kw in p or p in kw:
                return cat
    return 'quotidien'


def extract_bilan_tag(text: str) -> Optional[str]:
    """Extrait le contenu du tag %%BILAN%% s'il est présent, ou None."""
    m = re.search(r'%%BILAN:([^%]+)%%', text)
    return m.group(1).strip() if m else None


def extract_all_tags(text: str) -> tuple:
    """
    Extrait tous les tags de la réponse LLM.
    Retourne (texte_nettoyé, dominant, memories, anecdotes).

    Format MEM:      %%MEM:type|sujet|predicat|objet|memoire_type|profondeur|type_temporal%%
    Format ANECDOTE: %%ANECDOTE:titre|contenu|contexte|tags%%
    """
    mem_pattern = r'%%MEM:([^%]+)%%'
    mem_matches = re.findall(mem_pattern, text)

    memories = []
    for raw in mem_matches:
        try:
            parts = raw.split('|')
            if len(parts) == 8:
                type_val, sujet, predicat, objet, contexte, memoire_type, profondeur_str, type_temporal = parts
            elif len(parts) == 7:
                type_val, sujet, predicat, objet, memoire_type, profondeur_str, type_temporal = parts
                contexte = ''
            else:
                print(f"[MEMORY] Tag MEM ignore -- {len(parts)} champs (attendu 7 ou 8) : {raw}")
                continue
            type_val      = type_val.strip()
            sujet         = sujet.strip()
            predicat      = predicat.strip()
            objet         = objet.strip()
            contexte      = contexte.strip()
            memoire_type  = memoire_type.strip()
            type_temporal = type_temporal.strip()
            try:
                profondeur = int(profondeur_str.strip())
            except Exception:
                profondeur = 4
            categorie = _infer_categorie(predicat)
            memory_record = {
                'key':             f"mem_{uuid.uuid4().hex[:8]}",
                'type':            type_val,
                'sujet':           sujet,
                'predicat':        predicat,
                'objet':           objet,
                'valeur':          objet,
                'contexte':        contexte,
                'confiance':       0.9,
                'valence':         0.0,
                'sensibilite':     'neutre',
                'cumulatif':       0,
                'categorie':       categorie,
                'profondeur':      profondeur,
                'type_temporal':   type_temporal,
                'expiration':      None,
                'timestamp':       datetime.now().isoformat(),
                'repetitions':     0,
                'poids':           1.0,
                'embedding':       None,
                'memoire_type':    memoire_type,
                'last_reinforced': None,
            }
            memories.append(memory_record)
        except Exception as e:
            print(f"[MEMORY] Erreur parsing tag MEM: {e}, raw: {raw}")

    # ── Tags ANECDOTE ──
    anecdote_pattern = r'%%ANECDOTE:([^|]+)\|([^|]+)\|([^|]+)\|([^%]+)%%'
    anecdote_matches = re.findall(anecdote_pattern, text)

    anecdotes = []
    for match in anecdote_matches:
        try:
            titre, contenu, contexte, tags = match
            anecdotes.append({
                'titre':    titre.strip(),
                'contenu':  contenu.strip(),
                'contexte': contexte.strip(),
                'tags':     tags.strip(),
            })
        except Exception as e:
            print(f"[MEMORY] Erreur parsing tag ANECDOTE: {e}, match: {match}")

    _VALID_EMOTIONS_SET = {
        'joie', 'confiance', 'anticipation', 'tristesse', 'peur',
        'colere', 'degout', 'surprise', 'reflexion', 'neutre'
    }
    dominant_match = re.search(r'%%DOMINANT:([^%]+)%%', text)
    dominant = 'neutre'
    if dominant_match:
        raw = dominant_match.group(1).strip()
        if '|' in raw:
            # Nouveau format vectoriel : "joie:7|tristesse:3|surprise:2"
            vec_parts = raw.split('|')
            if len(vec_parts) == 3:
                validated = []
                ok = True
                for vp in vec_parts:
                    kv = vp.split(':')
                    if len(kv) == 2:
                        emo = kv[0].strip().lower()
                        try:
                            score = int(kv[1].strip())
                        except ValueError:
                            ok = False; break
                        if emo in _VALID_EMOTIONS_SET and 0 <= score <= 10:
                            validated.append(f"{emo}:{score}")
                        else:
                            ok = False; break
                    else:
                        ok = False; break
                dominant = '|'.join(validated) if ok else 'neutre'
            else:
                dominant = 'neutre'
        else:
            # Ancien format ou plain word — rétrocompatibilité
            word = raw.lower()
            dominant = word if word in _VALID_EMOTIONS_SET else 'neutre'

    situation_match = re.search(r'%%SITUATION:([^%]+)%%', text)
    situation = situation_match.group(1).strip() if situation_match else None

    # ── Tags RAPPEL ──
    rappel_actions = []

    for m in re.finditer(r'%%RAPPEL:CREER:(.+?):(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?|None|):(\w+)%%', text):
        rappel_actions.append({
            'action':      'creer',
            'description': m.group(1).strip(),
            'date':        m.group(2).strip() or None,
            'type':        m.group(3).strip().lower(),
        })

    for m in re.finditer(r'%%RAPPEL:MODIFIER:(\d+):(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?)%%', text):
        rappel_actions.append({
            'action': 'modifier',
            'id':     int(m.group(1)),
            'date':   m.group(2).strip(),
        })

    for m in re.finditer(r'%%RAPPEL:CLOS:(\d+)%%', text):
        rappel_actions.append({
            'action': 'clos',
            'id':     int(m.group(1)),
        })

    for m in re.finditer(r'%%RAPPEL:EMIS:(\d+):([^%]+)%%', text):
        rappel_actions.append({
            'action': 'emis',
            'id':     int(m.group(1)),
            'seuil':  m.group(2).strip(),
        })

    # ── Tag IMAGE ──
    image_match = re.search(r'%%IMAGE:([^%]+)%%', text)
    image_prompt = image_match.group(1).strip() if image_match else None

    text = re.sub(r'%%MEM:[^%]+%%', '', text)
    text = re.sub(r'%%ANECDOTE:[^%]+%%', '', text)
    text = re.sub(r'%%DOMINANT:[^%]+%%', '', text)
    text = re.sub(r'%%SITUATION:[^%]+%%', '', text)
    text = re.sub(r'%%RAPPEL:[^%]+%%', '', text)
    text = re.sub(r'%%IMAGE:[^%]+%%', '', text)
    text = re.sub(r'%%BILAN:[^%]+%%', '', text)
    text = text.strip()

    return text, dominant, memories, anecdotes, situation, rappel_actions, image_prompt


def recall_anecdotes(query: str, limit: int = 3) -> list:
    """
    Recherche des anecdotes par FTS5.
    Retourne une liste de dicts prêts à être formatés pour le LLM.
    """
    from core.database import search_anecdotes_db
    return search_anecdotes_db(query, limit=limit)


# ══════════════════════════════════════════
# MOTEUR D'INFÉRENCE MÉMORIELLE (tâche de fond)
# ══════════════════════════════════════════

def apply_decay_on_startup(user_id: str = None) -> int:
    """
    Passe de nettoyage, une fois par session au démarrage.

    La décroissance elle-même est calculée à la volée par effective_poids() au
    moment du rappel (poids × (1 - taux)^jours depuis le dernier renforcement).
    Cette passe ne réécrit donc AUCUN poids — elle se contente de supprimer
    définitivement les souvenirs non permanents dont le poids effectif est tombé
    sous POIDS_RECALL_MIN, pour éviter que la base se remplisse de souvenirs
    devenus invisibles. Réécrire le poids ici provoquerait un double comptage
    avec effective_poids() à chaque démarrage.

    Retourne le nombre de souvenirs supprimés.
    """
    if user_id:
        from core.database import set_user_context
        set_user_context(user_id)

    supprimes = 0
    try:
        for m in get_all_memory():
            # Permanents et souvenirs consolidés : immunisés
            if normalize_regime(m.get('type_temporal'), m.get('predicat')) == 'permanent':
                continue
            if float(m.get('poids', 1.0)) >= POIDS_PERMANENT_SEUIL:
                continue

            if effective_poids(m) < POIDS_RECALL_MIN:
                delete_memory(m['key'])
                supprimes += 1
                print(f"[DECAY] Oubli : {m.get('sujet','')} / {m.get('predicat','')} "
                      f"(poids effectif < {POIDS_RECALL_MIN})")

        print(f"[DECAY] Nettoyage terminé — {supprimes} souvenir(s) oublié(s).")
        return supprimes

    except Exception as e:
        import traceback
        print(f"[DECAY] Erreur : {e}")
        traceback.print_exc()
        return supprimes


# ── Aide au calcul d'âge dynamique (Règle 4) ──────────────────────────────
_MOIS_FR = {
    'janvier': 1, 'fevrier': 2, 'février': 2, 'mars': 3, 'avril': 4,
    'mai': 5, 'juin': 6, 'juillet': 7, 'aout': 8, 'août': 8,
    'septembre': 9, 'octobre': 10, 'novembre': 11, 'decembre': 12, 'décembre': 12,
}

def _parse_date_naissance(objet: str):
    """Extrait (jour, mois, annee) d'une date de naissance libre.
    Gère '24 mars 2004', '5 juillet' (sans année → ignoré), '1881' (année seule).
    Retourne None si aucune année exploitable."""
    if not objet:
        return None
    texte = objet.lower().strip()
    m = re.search(r'(\d{1,2})\s+([a-zà-ÿ]+)\s+(\d{4})', texte)
    if m:
        jour = int(m.group(1))
        mois = _MOIS_FR.get(m.group(2))
        annee = int(m.group(3))
        if mois and 1 <= jour <= 31 and 1900 <= annee <= 2100:
            return (jour, mois, annee)
    m = re.search(r'\b(\d{4})\b', texte)
    if m:
        return (None, None, int(m.group(1)))
    return None

def _age_depuis_naissance(objet: str):
    """Âge actuel depuis une date de naissance libre, ou None si inexploitable.
    Précision jour/mois : l'âge ne progresse qu'après l'anniversaire."""
    parsed = _parse_date_naissance(objet)
    if not parsed:
        return None
    jour, mois, annee = parsed
    now = datetime.now()
    age = now.year - annee
    if jour and mois and (now.month, now.day) < (mois, jour):
        age -= 1
    if not (0 < age < 130):
        return None
    return age


def run_inference_engine(user_id: str = None):
    """
    Parcourt les triplets existants et applique des règles logiques
    pour déduire de nouveaux faits. Tourne en thread daemon au démarrage.
    Non-bloquant, sans doublon, idempotent.

    Règles :
    1. Symétrie      — répare les inverses manquants (données antérieures)
    2. Transitivité  — parent(A,B) + parent(B,C) → grand_parent(A,C)
    3. Fratrie       — A et B partagent le même parent → frere_ou_soeur(A,B)
    4. Âge dynamique — date_naissance(A, YYYY...) → met à jour age(A, N ans)
    """
    if user_id:
        from core.database import set_user_context
        set_user_context(user_id)
    print("[INFERENCE] 🔍 Démarrage du moteur d'inférence…")
    try:
        existing = get_all_memory()
        added = 0

        # Entités agrégées ou alias à ne pas traiter comme de vraies personnes
        _PSEUDO_ENTITES = {
            'filles', 'papa', 'maman', 'fils', 'enfants',
            'innes_maissane_maya', 'ami_anonyme', 'projet',
        }

        # Rôles génériques interdits comme sujet ou objet d'un triplet inféré
        _ROLES_BLOQUES = {
            'pere', 'mere', 'fils', 'fille', 'enfants', 'enfant',
            'frere', 'soeur', 'grand_parent', 'petit_enfant',
            'parent', 'grands_parents', 'beau_pere', 'belle_mere',
        } | _PSEUDO_ENTITES

        # Seuil minimum : n'inférer qu'à partir de faits établis
        _POIDS_MIN = 1.5
        source_data = [
            r for r in existing
            if float(r.get('poids', 1.0)) >= _POIDS_MIN
            and _normalize(r.get('sujet', '')) not in _ROLES_BLOQUES
            and _normalize(r.get('objet', '')) not in _ROLES_BLOQUES
        ]

        # ── Index local (sujet_normalisé, predicat) → [objets] ──
        idx: dict = {}
        for r in existing:
            k = (_normalize(r.get('sujet', '')), r.get('predicat', ''))
            idx.setdefault(k, []).append(r.get('objet', ''))

        def _exists(sujet, predicat, objet):
            objs = idx.get((_normalize(sujet), predicat), [])
            return any(_normalize(o) == _normalize(objet) for o in objs)

        def _add(sujet, predicat, objet, src, mtype='relation', mmemoire='inferee'):
            nonlocal added
            if not sujet or not objet:
                return
            if _normalize(sujet) in _ROLES_BLOQUES or _normalize(objet) in _ROLES_BLOQUES:
                print(f"[INFERENCE] 🚫 Rôle générique bloqué : {sujet} / {predicat} → {objet}")
                return
            if _exists(sujet, predicat, objet):
                return
            rec = {
                'key':             f"inf_{uuid.uuid4().hex[:8]}",
                'type':            mtype,
                'sujet':           sujet,
                'predicat':        predicat,
                'objet':           objet,
                'valeur':          objet,
                'confiance':       round(float(src.get('confiance', 0.9)) * 0.85, 2),
                'valence':         0.0,
                'sensibilite':     'neutre',
                'cumulatif':       0,
                'categorie':       src.get('categorie', 'famille'),
                'profondeur':      src.get('profondeur', 3),
                'type_temporal':   'permanent',
                'expiration':      None,
                'timestamp':       datetime.now().isoformat(),
                'repetitions':     0,
                'poids':           1.0,
                'embedding':       None,
                'memoire_type':    mmemoire,
                'last_reinforced': None,
                'contexte':        '',
                'registre':        'neutre',
            }
            if est_oublie(rec):
                print(f"[INFERENCE] 🚫 Oublié (supprimé à la main) : {sujet} / {predicat} → {objet}")
                return
            save_memory(rec)
            idx.setdefault((_normalize(sujet), predicat), []).append(objet)
            existing.append(rec)
            print(f"[INFERENCE] ✨ {sujet} / {predicat} → {objet}")
            added += 1

        # ── Règle 1 : Symétrie ──
        for r in list(source_data):
            pred = r.get('predicat', '')
            if pred in PREDICATS_INVERSES:
                subj = r.get('sujet', '').strip()
                obj  = r.get('objet', '').strip()
                if subj and obj and _is_prenom(obj):
                    inv = PREDICATS_INVERSES[pred]
                    _add(obj, inv, subj, r)

        # ── Règle 2 : Transitivité parent → grand-parent ──
        # 'parent' est le seul predicat canonique (sens enfant -> parent) — pere/mere/enfant_de
        # sont deja rangés dedans par normalize_predicat() avant meme d'arriver ici.
        _PARENT_PREDS = {'parent'}
        parent_rels = [r for r in source_data if r.get('predicat', '') in _PARENT_PREDS]

        for r1 in parent_rels:
            A = r1.get('sujet', '').strip()
            B = r1.get('objet', '').strip()
            if not A or not B:
                continue
            for r2 in parent_rels:
                if _normalize(r2.get('sujet', '')) == _normalize(B):
                    C = r2.get('objet', '').strip()
                    if C and _normalize(C) != _normalize(A) and _is_prenom(A) and _is_prenom(C):
                        _add(A, 'grand_parent', C, r1)
                        _add(C, 'petit_enfant', A, r1)

        # ── Règle 3 : Fratrie (même parent commun) ──
        from collections import defaultdict
        parent_to_children: dict = defaultdict(set)
        for r in source_data:
            if r.get('predicat', '') in _PARENT_PREDS:
                parent = _normalize(r.get('objet', ''))
                child  = r.get('sujet', '').strip()
                if parent and _is_prenom(child) and _normalize(child) not in _PSEUDO_ENTITES:
                    parent_to_children[parent].add(child)

        for children in parent_to_children.values():
            kids = list(children)
            for i, c1 in enumerate(kids):
                for c2 in kids[i + 1:]:
                    n1, n2 = _normalize(c1), _normalize(c2)
                    if n1 == n2:
                        continue
                    # Garde : ne pas créer fratrie si l'un est déjà parent de l'autre
                    if _exists(c1, 'parent', c2) or _exists(c2, 'parent', c1):
                        continue
                    if _exists(c1, 'enfant', c2) or _exists(c2, 'enfant', c1):
                        continue
                    src = {'confiance': 0.85, 'profondeur': 3, 'categorie': 'famille'}
                    _add(c1, 'frere_ou_soeur', c2, src)
                    _add(c2, 'frere_ou_soeur', c1, src)

        # ── Règle 4 : Âge dynamique depuis date_naissance ──
        for r in list(existing):
            if r.get('predicat', '') != 'date_naissance':
                continue
            subj  = r.get('sujet', '').strip()
            objet = r.get('objet', '').strip()
            if not subj or len(objet) < 4:
                continue
            try:
                age_val = _age_depuis_naissance(objet)
                if age_val is None:
                    continue
                age_str = f"{age_val} ans"
                age_rec = next(
                    (x for x in existing
                     if _normalize(x.get('sujet', '')) == _normalize(subj)
                     and x.get('predicat', '') == 'age'),
                    None
                )
                if age_rec:
                    if age_rec.get('objet', '') != age_str:
                        save_memory({**age_rec, 'objet': age_str, 'valeur': age_str,
                                     'type': 'trait', 'memoire_type': 'identite',
                                     'categorie': 'quotidien'})
                        print(f"[INFERENCE] 📅 Âge recalculé : {subj} → {age_str}")
                else:
                    _add(subj, 'age', age_str, r, mtype='trait', mmemoire='identite')
            except Exception:
                pass

        # ── Règle 5 : Ancienneté dynamique depuis anciennete_debut ──
        for r in list(existing):
            if r.get('predicat', '') != 'anciennete_debut':
                continue
            subj  = r.get('sujet', '').strip()
            objet = r.get('objet', '').strip()
            if not subj or len(objet) < 4:
                continue
            try:
                _m = re.search(r'\b(\d{4})\b', objet)
                if not _m:
                    continue
                annee_debut = int(_m.group(1))
                duree_val   = datetime.now().year - annee_debut
                if not (0 < duree_val < 80):
                    continue
                duree_str = f"{duree_val} ans"
                anc_rec = next(
                    (x for x in existing
                     if _normalize(x.get('sujet', '')) == _normalize(subj)
                     and x.get('predicat', '') == 'anciennete'),
                    None
                )
                if anc_rec:
                    if anc_rec.get('objet', '') != duree_str:
                        save_memory({**anc_rec, 'objet': duree_str, 'valeur': duree_str, 'type': 'trait'})
                        print(f"[INFERENCE] ⏱️ Ancienneté recalculée : {subj} → {duree_str}")
                else:
                    _add(subj, 'anciennete', duree_str, r, mtype='trait')
            except Exception:
                pass

        print(f"[INFERENCE] ✅ Terminé — {added} triplet(s) ajouté(s).")
    except Exception as e:
        import traceback
        print(f"[INFERENCE] ⚠️ Erreur : {e}")
        traceback.print_exc()
