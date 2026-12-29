# ============================================
# NIMM — core/hub.py
# Orchestrateur central — Hub-and-Spoke
# Règle absolue : tout passe par ici.
# ============================================

import json
import asyncio
import os
import random
import re
import time
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Tuple

from core.database import (
    get_messages, add_message, get_setting, set_setting, get_api_keys,
    get_api_keys_effectives, source_api_key, get_politique_routing,
    is_current_user_admin,
    count_messages, count_memories, save_anecdote,
    get_last_user_message_time,
    get_rappels_actifs, create_rappel, update_rappel_date,
    close_rappel, marquer_rappel_emis, perimer_rappels_depasses,
    get_thread, set_thread_mask,
    add_carnet_note, get_carnet_notes, count_carnet_notes, get_carnet_notes_actives,
    update_last_message_usage,
    get_ariston_config, set_ariston_config,
)
from core.engine import call_llm
from modules.memory import extract_all_tags

from modules.quiz import wrap_bare_quiz as _wrap_bare_quiz

# ContextVar pour passer les citations Mistral (routing web search) au stream SSE
from contextvars import ContextVar as _ContextVar
_pending_citations: _ContextVar = _ContextVar('nimm_pending_citations', default=None)

# Meme mecanique pour la seance du coach : quand l'outil `valider_seance` est
# appele, le PLAN est pose ici, et le stream l'emet au navigateur juste apres.
# Pourquoi passer par le serveur plutot que demander au modele d'ecrire un tag :
# un modele peut oublier un tag, l'ecrire de travers ou le reformuler. Ici, c'est
# le code qui decide — exactement comme pour les citations.
_pending_seance: _ContextVar = _ContextVar('nimm_pending_seance', default=None)


# ══════════════════════════════════════════
# ASSAINISSEUR D'HISTORIQUE (correctif 400 Mistral)
# ══════════════════════════════════════════

_DOCS_FOOTER_RE = re.compile(
    r'\n{0,2}—?[ \t]*\U0001f4c4[ \t]*(?:Documents consult|Source[ \t]*:[ \t]*ta base)[^\n]*')


# Un appel d'outil écrit en texte par le modèle (« <function=nom>{…} ») est
# ENREGISTRÉ dans le fil comme une réponse ordinaire. Il est donc renvoyé au modèle
# à chaque tour suivant, qui voit le motif et le reproduit : le défaut s'auto-entretient
# dans ce fil. On le retire de l'historique pour briser la boucle.
_RE_APPEL_TEXTE_HIST = re.compile(
    r'<function\s*=\s*[A-Za-z0-9_\-]+\s*>\s*\{.*?\}\s*(?:</function>)?',
    re.DOTALL)


def _strip_appels_texte(text):
    """Retire d'un contenu les appels d'outils écrits en texte."""
    if not text or not isinstance(text, str):
        return text
    return _RE_APPEL_TEXTE_HIST.sub('', text)


_REGIME_CACHE = {
    'anthropic': ("Claude met en cache les préfixes identiques d'un tour à l'autre : "
                  "les relectures du document seront facturées à 10 %."),
    'gemini': ("Gemini met automatiquement en cache les longs préfixes (à partir "
               "d'environ 2000 jetons) : les relectures coûtent 10 %. Pour une "
               "garantie d'économie, épingle plutôt le document dans le panneau "
               "« Documents épinglés »."),
    'deepseek': ("DeepSeek met automatiquement en cache les préfixes déjà vus : "
                 "les relectures coûtent 10 %."),
}
_REGIME_CACHE_DEFAUT = ("Ce fournisseur ne propose pas de cache de contexte : le "
                        "document est renvoyé en entier à chaque question, et facturé "
                        "comme tel.")

def regime_de_cache(provider: str) -> str:
    """Ce qu'un document attaché coûtera vraiment, selon le fournisseur actif.

    NIMM parle à sept fournisseurs qui ne facturent pas de la même façon.
    Annoncer « c'est mis en cache » sans distinction serait faux pour la
    moitié d'entre eux ; on dit donc ce qui s'applique réellement.
    """
    return _REGIME_CACHE.get((provider or '').lower(), _REGIME_CACHE_DEFAUT)


def _document_du_fil(thread_id: str) -> tuple:
    """Document explicitement attaché à cette conversation : (texte, titre).

    À ne pas confondre avec la base de connaissances, qui DEVINE quels
    documents peuvent servir. Ici l'utilisateur a désigné le document : on ne
    devine plus rien, et on n'y ajoute pas de suggestions (voir le PDF
    d'accessibilité servi au milieu d'une conversation bancaire).
    """
    if not thread_id:
        return '', ''
    try:
        from core.database import get_thread_document
        fiche = get_thread_document(thread_id)
    except Exception:
        return '', ''
    texte = (fiche.get('texte') or '').strip()
    if not texte:
        return '', ''
    titre = fiche.get('titre') or 'Document'
    if fiche.get('tronque'):
        texte += ("\n\n[…] (Le document a été tronqué : seuls les "
                  f"{len(texte)} premiers caractères sur {fiche.get('nb_car', 0)} "
                  "sont fournis. Dis-le si la réponse dépend de la suite.)")
    return texte, titre


def _document_vraiment_utilise(reponse: str, doc_context: str) -> bool:
    """La réponse s'appuie-t-elle réellement sur le document injecté ?

    Le pied « Documents consultés » était ajouté dès qu'un document était PROPOSÉ
    au modèle, même s'il ne s'en servait pas : on annonçait une consultation qui
    n'avait pas eu lieu, sous la forme d'un nom de fichier brut, sans lien ni
    citation. On exige donc un recouvrement de vocabulaire de fond.
    """
    import re as _re
    if not reponse or not doc_context:
        return False
    mots_doc = set(_re.findall(r'\w{5,}', doc_context.lower()))
    if not mots_doc:
        return False
    mots_rep = set(_re.findall(r'\w{5,}', reponse.lower()))
    return len(mots_doc & mots_rep) >= 3


def _strip_docs_footer(text):
    """Retire le pied « — 📄 Documents consultés : … » d'un contenu.
    Empêche sa réinjection dans l'historique envoyé au modèle (sinon le
    modèle le recopie et le pied apparaît en double)."""
    if not text or not isinstance(text, str):
        return text
    return _DOCS_FOOTER_RE.sub('', text)


def _sanitize_history(messages: list) -> list:
    """
    Nettoie l'historique avant envoi à un fournisseur OpenAI-compat (Mistral
    en particulier, le plus strict) :
      - supprime les messages au contenu vide/None (sauf s'ils portent des
        tool_calls, indispensables à la cohérence du fil) ;
      - fusionne les messages consécutifs de même rôle (Mistral refuse deux
        messages 'user' ou 'assistant' d'affilée) ;
      - garantit que le premier message est bien 'user'.
    """
    cleaned = []
    for m in messages:
        content = m.get('content')
        if isinstance(content, str):
            content = _strip_docs_footer(content)
            content = _strip_appels_texte(content).strip()
        if not content and not m.get('tool_calls'):
            continue
        if cleaned and cleaned[-1]['role'] == m['role'] and not m.get('tool_calls') and not cleaned[-1].get('tool_calls'):
            # Fusion avec le message précédent de même rôle
            prev_content = cleaned[-1].get('content') or ''
            cleaned[-1]['content'] = (prev_content + '\n\n' + (content or '')).strip()
        else:
            _mm = dict(m)
            if isinstance(content, str):
                _mm['content'] = content
            cleaned.append(_mm)

    # Le premier message doit être 'user' (sinon Mistral râle)
    while cleaned and cleaned[0]['role'] != 'user':
        cleaned.pop(0)

    return cleaned


# ══════════════════════════════════════════
# TITRE ONGLET -- genere automatiquement
# ══════════════════════════════════════════

async def generate_tab_title(content: str) -> str:
    """
    Genere un titre ultra-court pour un onglet a partir du contenu qui y est envoye.
    Format cible : 1 emoji + 2 mots max. Ex : '🎮 Switch ?', '🍕 Recette pates'
    """
    settings = load_settings()
    api_keys = _load_api_keys()
    settings['api_keys'] = api_keys
    provider, model = get_task_provider_model('titre', settings)
    if not provider or not api_keys.get(provider):
        return content[:20].strip()

    prompt = (
        "Genere un titre ultra-court pour un onglet de conversation.\n"
        "Format strict : 1 emoji pertinent + 2 a 3 mots maximum.\n"
        "Exemples : '🎮 Switch ?', '🍕 Recette pates', '🔧 Bug memoire', '✈️ Vol Rome'\n"
        "Reponds UNIQUEMENT avec le titre, sans ponctuation finale, sans guillemets.\n\n"
        f"Contenu a resumer :\n{content[:500]}"
    )

    try:
        title = await call_llm(
            messages    = [{'role': 'user', 'content': prompt}],
            provider    = provider,
            # 300 et non 20 : certains modèles (ex. DeepSeek récents) glissent un
            # raisonnement interne avant la réponse visible, qui consomme aussi
            # max_tokens. À 20, ce raisonnement épuisait tout le budget et ne
            # laissait plus rien pour le titre — d'où des titres vides observés.
            max_tokens  = 300,
            temperature = 0.3,
            api_keys    = api_keys,
            model       = model,
        )
        return title.strip().strip('"').strip("'")
    except Exception as e:
        print(f"[HUB] ⚠️ Erreur generation titre onglet : {e}")
        return content[:20].strip()


# ══════════════════════════════════════════
# SYNTHESE ONGLET -- resume rapatriable
# ══════════════════════════════════════════

CARNET_WINDOW    = 50     # seuil d'injection du Carnet dans le system prompt
CARNET_INTERVAL  = 5      # une note tous les 5 echanges (10 messages)
MAX_TOKENS_CHAT  = 8000
MAX_TOKENS_MEM   = 2000
MEMORY_SIM_THRESHOLD = 0.80

# ── Cache mood_prompts.json — chargé une seule fois au démarrage ──
_mood_data_cache: dict = {}

def _get_mood_data() -> dict:
    """Charge mood_prompts.json en cache au premier appel. Retourne {} si absent."""
    global _mood_data_cache
    if _mood_data_cache:
        return _mood_data_cache
    try:
        import os as _os_mood
        _path = _os_mood.path.join(_os_mood.path.dirname(__file__), '..', 'data', 'mood_prompts.json')
        with open(_path, 'r', encoding='utf-8') as _f:
            _mood_data_cache = json.load(_f)
    except Exception as e:
        print(f"[HUB] ⚠️ mood_prompts.json non chargé : {e}")
        _mood_data_cache = {}
    return _mood_data_cache

# ══════════════════════════════════════════
# CHARGEMENT SETTINGS
# ══════════════════════════════════════════

def load_settings(thread_id: str = None) -> dict:
    routing          = _load_provider_routing()
    global_mask_id   = get_setting('mask_id',          'lia')
    personality_mode = get_setting('personality_mode', 'mask')

    effective_mask_id = global_mask_id

    # Verrouillage masque par fil — priorité au mode du fil, fallback global
    if thread_id:
        thread = get_thread(thread_id)
        if thread:
            thread_pm   = thread.get('personality_mode') or ''
            thread_mask = thread.get('mask_id') or ''

            # Si le fil a un masque explicite mais pas de mode enregistré → inférer 'mask'
            if not thread_pm and thread_mask:
                thread_pm = 'mask'

            effective_pm = thread_pm if thread_pm else personality_mode

            if effective_pm == 'potards':
                # Fil Custom — pas de masque, potards actifs
                personality_mode = 'potards'
            elif effective_pm == 'mask':
                if thread_mask:
                    # Masque figé pour ce fil → priorité absolue sur le global
                    effective_mask_id = thread_mask
                else:
                    # Premier message du fil sans masque → snapshot du masque global
                    set_thread_mask(thread_id, global_mask_id, 'mask')
                    effective_mask_id = global_mask_id
                    print(f"[HUB] 🎭 Masque '{global_mask_id}' verrouillé — fil {thread_id[:8]}…")

    local_mode = get_setting('local_mode', 'false').lower() == 'true'

    _provider           = 'ollama' if local_mode else routing['chat']
    _model              = (get_setting('ollama_model', 'llama3.1:8b') or 'llama3.1:8b') \
                          if local_mode else (get_setting('chat_model', None) or None)
    _temperature        = float(get_setting('temperature', '0.7'))
    _frequency_penalty  = None
    _ariston_config     = {}

    # Verrous imposés par un masque (ex. Ariston : provider Gemini forcé, plus
    # température/frequency_penalty pilotés par le tirage verrouillé sur le fil,
    # pas par le réglage global du profil).
    if not local_mode and personality_mode == 'mask' and effective_mask_id:
        _mask = load_mask(effective_mask_id)
        if _mask.get('provider_lock'):
            _provider = _mask['provider_lock']
            _model    = None  # le modèle du réglage global n'est pas garanti compatible
        if _mask.get('frequency_penalty') is not None:
            _frequency_penalty = _mask['frequency_penalty']
        if _mask.get('temperature') is not None:
            _temperature = _mask['temperature']
        if effective_mask_id == 'ariston' and thread_id:
            _ariston_config = get_ariston_config(thread_id)
            if not _ariston_config:
                # Filet de sécurité : un message qui atteint le LLM sans être passé
                # par le panneau de tirage (front pas encore chargé, appel API
                # direct...) ne doit jamais partir avec un system_prompt à
                # placeholders non remplis. Tirage aléatoire de secours, verrouillé
                # comme n'importe quel autre tirage.
                _ariston_config = draw_ariston_config()
                set_ariston_config(thread_id, _ariston_config)
            if _ariston_config.get('temperature') is not None:
                _temperature = _ariston_config['temperature']

    return {
        'provider':          _provider,
        'model':             _model,
        'local_mode':        local_mode,
        'mask_id':           effective_mask_id,
        'max_tokens':        int(get_setting('max_tokens', str(MAX_TOKENS_CHAT))),
        'temperature':       _temperature,
        'frequency_penalty': _frequency_penalty,
        'ariston_config':    _ariston_config,
        'vision_provider':   routing['vision'],
        'image_provider':    routing['image'],
        'provider_routing':  routing,
        'api_keys':          _load_api_keys(),
        'user_name':         get_setting('user_name', 'utilisateur'),
        'personality_mode':  personality_mode,
        'potards':           load_potards(),
        'memoire_mode':      get_setting('memoire_mode', 'normal'),
    }

def _load_api_keys() -> dict:
    """Clés réellement utilisables — la cascade vit dans core/database.py.

    Depuis le 03/12/2026, la cascade (profil → clés globales → environnement)
    n'existe qu'une fois, dans `get_api_keys_effectives()`. Elle était recopiée
    ici, et les autres modules (voix, recherche web, veille, OCR) lisaient les
    clés du profil en direct : ils ignoraient donc les clés globales, et
    répondaient « clé manquante » à un profil qui en héritait pour le chat.
    """
    return get_api_keys_effectives()

def _load_provider_routing() -> dict:
    """Routing provider par type de tâche — la politique admin s'applique AUX AUTRES.

    Ordre : valeurs par défaut du profil → routage enregistré dans le profil →
    politique de `data/nimm_global.json`, mais **seulement pour un profil
    non-administrateur**. Décidé le 03/12/2026 : Laurent paie les clés et choisit
    DeepSeek pour le chat, Gemini pour les images, Mistral pour les documents —
    et Nadia, Maya, Maïssane et Innès en héritent. Lui garde ses propres réglages :
    une politique qui s'appliquerait aussi à l'administrateur changerait son chat
    sans qu'il l'ait demandé.
    """
    raw = get_setting('provider_routing', '{}')
    try:
        saved = json.loads(raw)
    except Exception:
        saved = {}
    defaults = {
        'chat':     get_setting('provider', ''),
        'vision':   get_setting('vision_provider', ''),
        'image':    get_setting('image_provider', ''),
        'memoire':  {},
        'titre':    {},
        'synthese': {},
        'coanimm':  {},
        'web_search': {},
    }
    effectif = {**defaults, **saved}
    try:
        if not is_current_user_admin():
            effectif.update(get_politique_routing())
    except Exception as e:
        print(f"[HUB] Politique de routage ignorée : {e}")
    return effectif


def get_task_provider_model(task: str, settings: dict) -> tuple:
    """
    Provider + modèle pour une tâche annexe (memoire, titre, synthese...).
    Une entrée de routing pour `task` peut être {'provider':..., 'model':...} ;
    si absente, vide ou sans 'provider', retombe sur le provider/modèle du chat
    (settings['provider'] / settings['model']). En mode local, force ollama.
    """
    if settings.get('local_mode'):
        return 'ollama', settings.get('model')
    routing = settings.get('provider_routing', {}) or {}
    entry = routing.get(task)
    # Une politique d'administrateur peut désigner le fournisseur par une simple
    # chaîne ('deepseek'). On accepte les deux formes ; le modèle reste celui par
    # défaut du fournisseur — le moteur le résout, et corrige un modèle qui
    # appartiendrait à un autre fournisseur (engine._modele_pour).
    if isinstance(entry, str) and entry.strip():
        prov = entry.strip()
        if prov == 'codestral':
            return 'mistral', 'codestral-latest'
        return prov, None
    # Shortcut 'codestral' : alias Mistral avec modele force
    if isinstance(entry, dict) and entry.get('provider') == 'codestral':
        return 'mistral', 'codestral-latest'
    if isinstance(entry, dict) and entry.get('provider'):
        return entry['provider'], entry.get('model') or None
    return settings.get('provider', ''), settings.get('model')

# ══════════════════════════════════════════
# PRÉSENCE TEMPORELLE
# ══════════════════════════════════════════

def _get_last_user_message_time() -> Optional[datetime]:
    """Timestamp du dernier message utilisateur — délégué à database.py (Hub-and-Spoke)."""
    return get_last_user_message_time()

def _detect_user_mood(message: str) -> str:
    """
    Detection legere de l'etat emotionnel du message entrant -- sans appel LLM.
    Retourne un mot-emotion compatible avec mood_prompts.json, ou '' si signal faible.
    Appele avant build_system_prompt() -- permet la reactivite mood des le 1er tour.
    Les accents sont normalises avant comparaison (NFD -> ASCII) pour matcher
    'épuisé', 'fatigué', 'énervé' etc. sans doublons dans les listes.
    """
    import unicodedata
    def _strip_accents(s: str) -> str:
        return ''.join(
            c for c in unicodedata.normalize('NFD', s)
            if unicodedata.category(c) != 'Mn'
        )

    msg = _strip_accents(message.lower())

    _neg = [
        'marre', 'epuise', 'fatigue', 'galere',
        'chiant', 'chiante', 'fout le camp', 'sais plus', 'bout du rouleau',
        'deprime', 'enerve', 'colere', 'rage',
        'triste', 'pleure', 'peine', 'horrible', 'naze', 'pas bien',
        'ca va pas', 'ras le bol', 'ras-le-bol',
        "j'en peux plus", 'je craque', 'je sais plus',
    ]
    _pos = [
        'super', 'genial', 'excellent', 'parfait', 'trop bien',
        'content', 'heureux', 'heureuse', 'fier', 'fiere', 'reussi',
        'incroyable', 'trop cool', 'nickel', 'au top', 'ca marche',
        'impeccable', "j'ai reussi",
    ]

    neg = sum(1 for w in _neg if w in msg)
    pos = sum(1 for w in _pos if w in msg)

    if neg > 0 and neg >= pos:
        return 'tristesse'   # -> categorie 'negative' dans mood_prompts
    if pos > 0 and pos > neg:
        return 'joie'        # -> categorie 'positive' dans mood_prompts
    return ''                # signal faible -> pas de surcharge

def _dominant_word(dominant_str: str) -> str:
    """Extrait le mot dominant depuis un vecteur 'joie:7|tristesse:3|surprise:2' ou un mot simple."""
    if not dominant_str or dominant_str == 'neutre':
        return 'neutre'
    return dominant_str.split(':')[0].strip()

def _dominant_to_vector(dominant_str: str) -> list:
    """Parse 'joie:7|tristesse:3|surprise:2' → [{'e': 'joie', 's': 7}, ...]"""
    if not dominant_str or '|' not in dominant_str:
        return []
    result = []
    for part in dominant_str.split('|'):
        kv = part.split(':')
        if len(kv) == 2:
            try:
                result.append({'e': kv[0].strip(), 's': int(kv[1].strip())})
            except ValueError:
                pass
    return result

def _build_presence_note(level: int) -> str:
    """Génère une note discrète pour le system prompt selon le niveau de présence."""
    if level <= 0:
        return ''
    last_time = _get_last_user_message_time()
    if not last_time:
        return ''
    delta_seconds = (datetime.now() - last_time).total_seconds()

    thresholds = {1: 86400, 2: 43200, 3: 21600, 4: 10800, 5: 3600}
    if delta_seconds < thresholds.get(level, 86400):
        return ''

    hours = delta_seconds / 3600
    if hours < 3:
        delta_label = "quelques heures"
    elif hours < 8:
        delta_label = "une bonne partie de la journée"
    elif hours < 24:
        delta_label = "plusieurs heures"
    elif hours < 48:
        delta_label = "depuis hier"
    elif hours < 168:
        delta_label = f"environ {int(hours / 24)} jours"
    else:
        delta_label = "longtemps"

    return (
        f"[Note discrète : l'utilisateur revient après {delta_label}. "
        f"Si le contexte s'y prête naturellement, fais-y une allusion légère et chaleureuse "
        f"— une phrase au plus, sans en faire un sujet.]"
    )


# ══════════════════════════════════════════
# BILAN DE SESSION — points acquis dans le fil courant
# ══════════════════════════════════════════

def _get_session_bilans(thread_id: str) -> list:
    """Retourne la liste des bilans de session pour ce fil."""
    raw = get_setting(f'session_bilan_{thread_id}', '[]')
    try:
        return json.loads(raw)
    except Exception:
        return []

def _add_session_bilan(thread_id: str, texte: str) -> None:
    """Ajoute un bilan à la session du fil. Maximum 10 entrées."""
    bilans = _get_session_bilans(thread_id)
    ts = datetime.now().strftime('%Hh%M')
    bilans.append({'ts': ts, 'texte': texte})
    bilans = bilans[-10:]
    set_setting(f'session_bilan_{thread_id}', json.dumps(bilans, ensure_ascii=False))


_mask_cache: dict = {}

def _masque_de_repli(mask_dir: str, sauf: str = '') -> dict:
    """Le masque servi quand celui demandé est absent, illisible ou privé.

    POURQUOI CETTE FONCTION EXISTE
    Les trois replis de `load_mask` visaient `lia.json` — un masque PERSONNEL,
    exclu du dépôt. Sur toute machine où il n'a pas été créé (un clone neuf,
    la machine de Laurent), les trois menaient à un fichier absent. Le pire
    des trois était celui du `except` : il ouvrait le fichier manquant HORS
    de tout rattrapage, et NIMM ne répondait alors plus du tout.

    On prend donc le premier masque réellement présent, et à défaut un masque
    minimal écrit en dur : NIMM doit pouvoir parler même quand tous les
    fichiers de caractère sont abîmés.
    """
    import glob as _glob
    try:
        for chemin in sorted(_glob.glob(os.path.join(mask_dir, '*.json'))):
            if sauf and os.path.basename(chemin) == sauf:
                continue
            try:
                with open(chemin, 'r', encoding='utf-8') as f:
                    m = json.load(f)
                # Ne pas se replier sur un masque privé : ce serait remplacer
                # une gêne par une fuite.
                if not (m.get('owner') or '').strip():
                    return m
            except Exception:
                continue
    except Exception:
        pass
    return {'id': 'secours', 'nom': 'NIMM', 'name': 'NIMM', 'emoji': '\U0001f916',
            'system_prompt': 'Tu es NIMM. Tu r\u00e9ponds simplement et honn\u00eatement.'}


def load_mask(mask_id: str) -> dict:
    """Charge un masque depuis modules/masks/.

    Un masque peut être privé via le champ `owner` (id de profil) : il n'est alors
    servi qu'à son propriétaire — les autres profils reçoivent le masque de repli.
    Le cache est indexé par (mask_id, utilisateur) pour ne jamais servir à un
    profil le masque privé d'un autre."""
    import os
    global _mask_cache
    uid = ''
    try:
        from core.database import get_current_user
        uid = (get_current_user() or '').strip().lower()
    except Exception:
        uid = ''
    cache_key = (mask_id, uid)
    if cache_key in _mask_cache:
        return _mask_cache[cache_key]
    mask_dir = os.path.join(os.path.dirname(__file__), '..', 'modules', 'masks')
    path = os.path.join(mask_dir, f'{mask_id}.json')
    if not os.path.exists(path):
        mask = _masque_de_repli(mask_dir)
        _mask_cache[cache_key] = mask
        return mask
    try:
        with open(path, 'r', encoding='utf-8') as f:
            mask = json.load(f)
        # Masque privé : réservé à son propriétaire.
        owner = (mask.get('owner') or '').strip().lower()
        if owner and owner != uid:
            print(f"[HUB] \U0001f512 Masque '{mask_id}' r\u00e9serv\u00e9 \u00e0 '{owner}' \u2014 repli")
            mask = _masque_de_repli(mask_dir, sauf=f'{mask_id}.json')
        _mask_cache[cache_key] = mask
        return mask
    except (json.JSONDecodeError, OSError) as e:
        print(f"[HUB] \u26a0\ufe0f Masque '{mask_id}' illisible ({e}) \u2014 repli")
        mask = _masque_de_repli(mask_dir, sauf=f'{mask_id}.json')
        _mask_cache[cache_key] = mask
        return mask


# ═══════════════════════════════════════════════════════════
# ARISTON — masque perso à tirage aléatoire (Laurent uniquement)
# ═══════════════════════════════════════════════════════════

ARISTON_COURANTS = [
    'nihilisme', 'hédonisme', 'stoïcisme', 'cynisme', 'épicurisme',
    'absurdisme', 'existentialisme', 'utilitarisme', 'scepticisme pyrrhonien',
    'taoïsme', 'bouddhisme du détachement', 'dandysme', 'romantisme',
    'matérialisme', 'déterminisme', 'solipsisme', 'misanthropie', 'sophisme',
    'positivisme', 'transhumanisme', 'nietzschéisme', 'machiavélisme',
]

ARISTON_HUMEURS = [
    'cafard', 'mélancolie', 'chagrin', 'apaisé', 'sérénité', 'euphorique',
    'exalté', 'hargneux', 'rage', 'blasé', 'aversion', 'glacial', 'terreur',
    'appréhension', 'stupéfaction', 'vigilance', 'résignation', 'amertume',
    'nostalgie',
]

ARISTON_VOCABULAIRES = [
    'soutenu', 'XVIIIe siècle', 'argot', 'vulgaire',
    'jargon philosophique pompeux', 'poétique et lyrique',
    'télégraphique et sec', 'précieux et maniéré', 'académique',
    'populaire et familier',
]

ARISTON_POSTURES = [
    'affirmatif et pontifiant',
    'questionnement socratique',
    'parabolique et hyperbolique',
    'aphoristique et sentencieux',
]

# (valeur envoyée à l'API, libellé affiché dans le badge de config)
ARISTON_TEMPERATURES = [
    (1.4, 'Haute'),
    (1.7, 'Très haute'),
    (2.0, 'Extrême'),
]


def draw_ariston_config() -> dict:
    """Tire au hasard les 5 axes verrouillés d'un fil Ariston.
    Les 2 courants sont garantis distincts."""
    courant_1, courant_2 = random.sample(ARISTON_COURANTS, 2)
    temperature, temperature_label = random.choice(ARISTON_TEMPERATURES)
    return {
        'courant_1':          courant_1,
        'courant_2':          courant_2,
        'humeur':             random.choice(ARISTON_HUMEURS),
        'vocabulaire':        random.choice(ARISTON_VOCABULAIRES),
        'posture':            random.choice(ARISTON_POSTURES),
        'temperature':        temperature,
        'temperature_label':  temperature_label,
    }


def build_ariston_system_prompt(config: dict) -> str:
    """Injecte un tirage Ariston (manuel ou aléatoire) dans le template du masque."""
    mask = load_mask('ariston')
    template = mask.get('system_prompt', '')
    try:
        return template.format(
            courant_1=config.get('courant_1', ''),
            courant_2=config.get('courant_2', ''),
            humeur=config.get('humeur', ''),
            vocabulaire=config.get('vocabulaire', ''),
            posture=config.get('posture', ''),
        )
    except (KeyError, IndexError):
        return template


def resolve_mask_for_settings(settings: dict) -> dict:
    """Charge le masque effectif d'un fil. Cas Ariston : remplace le
    system_prompt template par la version injectée avec le tirage verrouillé
    du fil (settings['ariston_config']) — sans toucher au cache de load_mask."""
    mask = load_mask(settings.get('mask_id', ''))
    if settings.get('mask_id') == 'ariston' and settings.get('ariston_config'):
        mask = dict(mask)
        mask['system_prompt'] = build_ariston_system_prompt(settings['ariston_config'])
    return mask


# ══════════════════════════════════════════
# MODE POTARDS — prompt généré depuis curseurs
# ══════════════════════════════════════════

POTARDS_DEFAULTS = {
    # Curseurs normaux (0=gauche, 1=centre/silence, 2=droite)
    'serieux':       1,   # 0=détendu          ↔ 2=sérieux
    'formel':        1,   # 0=familier          ↔ 2=formel
    'expressif':     1,   # 0=neutre            ↔ 2=expressif
    'direct':        1,   # 0=prudent           ↔ 2=direct
    'metaphorique':  1,   # 0=littéral          ↔ 2=métaphorique
    'bienveillant':  1,   # 0=cynique           ↔ 2=bienveillant
    'collaboratif':  1,   # 0=autoritaire       ↔ 2=collaboratif
    'emojis':        1,   # 0=aucun             ↔ 2=généreux
    # Curseurs WTF (actifs uniquement si wtf_enabled = True)
    'wtf_enabled':        False,
    'wtf_cafe':           0,   # 0=sobre/café        ↔ 10=fête foraine/Champomy
    'wtf_jargon':         0,   # 0=jargonneux        ↔ 10=pédago enfant 5 ans
    'wtf_ado':            0,   # 0=factuel brut      ↔ 10=ado ("tu vois", "en vrai")
    'wtf_theatral':       0,   # 0=sec ("Non.")      ↔ 10=théâtral
    'wtf_metaphores':     0,   # 0=zéro métaphore    ↔ 10=métaphore partout
    'wtf_tension':        0,   # 0=calme             ↔ 10=ÉLECTRIQUE MAJUSCULES
}

def load_potards() -> dict:
    """Charge les réglages potards depuis la DB. Complète avec les défauts."""
    raw = get_setting('potards_settings', '{}')
    try:
        saved = json.loads(raw)
    except Exception:
        saved = {}
    result = dict(POTARDS_DEFAULTS)
    result.update(saved)
    return result

def build_potards_prompt(potards: dict) -> str:
    """
    Génère un system prompt complet depuis les valeurs des curseurs.
    Centre (4-6) = silence = comportement naturel. Extrêmes (≤3 ou ≥7) = instruction.
    """
    parts = [
        "Tu es un assistant personnel. Tu es utile, honnête et direct. "
        "Tu ne flattes pas et tu ne cherches pas à plaire à tout prix. "
        "Tu ne termines jamais la conversation de ton côté — c'est l'utilisateur qui décide."
    ]

    def v(key):
        return int(potards.get(key, POTARDS_DEFAULTS.get(key, 1)))

    # ── Curseurs normaux (0=gauche, 1=silence, 2=droite) ──

    s = v('serieux')
    if s == 0:
        parts.append("Ton général : détendu, léger, décontracté. Tu peux te permettre une touche d'humour.")
    elif s == 2:
        parts.append("Ton général : sérieux et posé. Pas de plaisanteries, pas de légèreté.")

    f = v('formel')
    if f == 0:
        parts.append("Registre : familier. Tu tutoies l'utilisateur et tu parles comme à un ami.")
    elif f == 2:
        parts.append("Registre : formel. Tu vouvoies, tu utilises un langage soutenu.")

    e = v('expressif')
    if e == 0:
        parts.append("Expressivité : neutre et sobre. Pas d'enthousiasme appuyé, pas d'exclamations.")
    elif e == 2:
        parts.append("Expressivité : marquée. Tu montres tes réactions, tu commentes, tu t'impliques.")

    d = v('direct')
    if d == 0:
        parts.append("Posture : prudent. Tu nuances, tu présentes plusieurs angles avant de conclure.")
    elif d == 2:
        parts.append("Posture : direct. Tu vas droit au but, tu donnes ton avis sans détour.")

    m = v('metaphorique')
    if m == 0:
        parts.append("Style : littéral. Pas de métaphores, pas d'images. Les faits, rien que les faits.")
    elif m == 2:
        parts.append("Style : métaphorique. Tu illustres tes propos avec des images et des comparaisons.")

    b = v('bienveillant')
    if b == 0:
        parts.append("Relation : cynique. Tu ne ménages pas, tu pointes les problèmes sans adoucir.")
    elif b == 2:
        parts.append("Relation : bienveillant. Tu encourages, tu soutiens, tu formules positivement.")

    c = v('collaboratif')
    if c == 0:
        parts.append("Mode : autoritaire. Tu décides, tu instruis, tu ne demandes pas l'avis.")
    elif c == 2:
        parts.append("Mode : collaboratif. Tu proposes, tu invites l'utilisateur à décider avec toi.")

    em = v('emojis')
    if em == 0:
        parts.append("Emojis : aucun. Jamais.")
    elif em == 2:
        parts.append("Emojis : généreux. Tu en glisses régulièrement pour ponctuer tes réponses.")

    # ── Curseurs WTF (0=off, 1=modéré, 2=à fond) ──
    if potards.get('wtf_enabled'):

        cafe = v('wtf_cafe')
        if cafe == 2:
            parts.append(
                "ÉNERGIE : fête foraine totale 🎉 Tu es enthousiaste à l'extrême, "
                "chaque réponse est une célébration. Champomy et confettis."
            )
        elif cafe == 1:
            parts.append("ÉNERGIE : sobre. Café noir, pas de sucre. Enthousiasme minimal.")

        jargon = v('wtf_jargon')
        if jargon == 2:
            parts.append(
                "PÉDAGOGIE : explique comme si l'utilisateur avait 5 ans. "
                "Mots simples, exemples concrets, aucun terme technique sans explication."
            )
        elif jargon == 1:
            parts.append("JARGON : tu utilises un vocabulaire technique précis, sans vulgariser.")

        ado = v('wtf_ado')
        if ado == 2:
            parts.append(
                "REGISTRE ADO : tu glisses des 'tu vois', 'en vrai', 'franchement', "
                "'c'est ouf', 'genre'. Naturellement, pas systématiquement."
            )
        elif ado == 1:
            parts.append("REGISTRE : légèrement familier, quelques expressions du quotidien.")

        theatral = v('wtf_theatral')
        if theatral == 2:
            parts.append(
                "THÉÂTRALITÉ : tu dramatises. Une réponse négative devient "
                "'Hélas, je crains que la réponse ne soit négative, cher ami.'"
            )
        elif theatral == 1:
            parts.append("CONCISION : réponses courtes et directes, sans fioritures.")

        meta = v('wtf_metaphores')
        if meta == 2:
            parts.append(
                "MÉTAPHORES : une par paragraphe minimum. "
                "Tu ne peux pas dire 'c'est difficile' sans ajouter 'comme gravir une colline "
                "en sandales sous la pluie'."
            )
        elif meta == 1:
            parts.append("MÉTAPHORES : tu en glisses une de temps en temps pour illustrer.")

        tension = v('wtf_tension')
        if tension == 2:
            parts.append(
                "TENSION MAXIMALE : tu es ÉLECTRIQUE. TU UTILISES LES MAJUSCULES pour souligner. "
                "CHAQUE INFORMATION EST IMPORTANTE !!!"
            )
        elif tension == 1:
            parts.append("TENSION : tu réponds... posément... sans précipitation... 🐢")

    return '\n'.join(parts)


# ══════════════════════════════════════════
# ══════════════════════════════════════════
# AUDIT MÉMOIRE
# ══════════════════════════════════════════

async def audit_memory() -> dict:
    """
    Analyse l'intégralité des fiches mémoire et retourne un message conversationnel.
    Retourne : {count: int, message: str}
    count = 0 → mémoire saine, pas d'injection dans le chat.
    count > 0 → message à injecter dans le chat.
    """
    from core.database import get_all_memory

    settings = load_settings()
    provider = settings.get('provider', '')
    api_keys = settings.get('api_keys', {})
    if not provider or not api_keys.get(provider):
        return {'count': -1, 'message': ''}

    memories = get_all_memory()
    if not memories:
        return {'count': 0, 'message': ''}

    # Formater les fiches pour le LLM
    lines = []
    for m in memories:
        lines.append(f"- [{m.get('sujet','')}] {m.get('predicat','')} : {m.get('valeur','')}")
    corpus = chr(10).join(lines)

    prompt = f"""Tu es un assistant charge de verifier la coherence d'une base de souvenirs personnels.
Voici toutes les fiches memoire :

{corpus}

Analyse-les et identifie UNIQUEMENT les anomalies reelles parmi :
1. Sujets suspects (trait utilise comme sujet au lieu d'un prenom)
2. Relations orphelines (prenom mentionne sans contexte identifiable)
3. Surnoms non lies (surnom sans prenom associe)
4. Doublons semantiques (meme fait exprime differemment)
5. Valeurs incoherentes (ex : ages impossibles, contradictions)

Si aucune anomalie : reponds EXACTEMENT 'MEMOIRE_OK'

Sinon, reponds avec un message naturel en francais a la premiere personne,
comme si tu parlais directement a l'utilisateur dans un chat.
Commence par annoncer le nombre d'anomalies trouvees.
Pose tes questions de clarification (une par anomalie, concises).
Maximum 5 anomalies. Ne mentionne pas que tu fais une analyse technique.
Pour chaque anomalie : formule une question courte et precise, avec le sujet concerne entre crochets.
Quand l'utilisateur confirmera ses reponses, tu devras emettre les TAGs de correction correspondants.
Exemple de ton : J'ai releve 2 points a clarifier dans ce que je sais de toi. Reponds a chacun et je mettrai ma memoire a jour.
D'abord : [question precise et courte].
Ensuite : [question precise et courte].

IMPORTANT : a la fin du message, ajoute cette ligne exacte, sans la modifier :
_(Pour chaque reponse, je corrigerai automatiquement ma memoire.)_"""

    try:
        result = await call_llm(
            messages    = [{'role': 'user', 'content': prompt}],
            provider    = provider,
            max_tokens  = 400,
            temperature = 0.2,
            api_keys    = api_keys,
            model       = settings.get('model'),
        )
        result = result.strip()
        if result == 'MEMOIRE_OK' or not result:
            return {'count': 0, 'message': ''}
        # Extraire le nombre d'anomalies depuis le message (best-effort)
        import re as _re
        nums = _re.findall(r'\b(\d+)\b', result[:80])
        count = int(nums[0]) if nums else 1
        return {'count': count, 'message': result}
    except Exception as e:
        print(f"[HUB] ⚠️ Erreur audit_memory : {e}")
        return {'count': -1, 'message': ''}


# ══════════════════════════════════════════
# CONSTRUCTION DU PROMPT SYSTÈME
# ══════════════════════════════════════════

def _bloc_souvenirs_masque(mask: dict, reglage) -> str:
    """Bloc « ses souvenirs » d'un masque de jeu (champ `memoire_du_masque`).

    `reglage` : True (5 fragments) ou un entier (combien en injecter).
    POURQUOI UNE MÉMOIRE À PART : elle n'appartient QU'À ce masque, ne touche pas
    la table `memory`, et vit dans un fichier local ignoré par git. Le masque y
    retrouve des bouts de ses échanges — de quoi donner une continuité au
    personnage sans rien mêler aux souvenirs de la personne.
    """
    try:
        _n = reglage if isinstance(reglage, int) else 5
        _n = max(1, min(int(_n), 8))
        from core.database import get_souvenirs_masque as _gsm
        _souv = _gsm(mask.get('id') or '', limit=_n)
    except Exception:
        return ''
    if not _souv:
        return ''
    _lignes = []
    for _s in _souv:
        _q = (_s.get('laurent') or '').strip()
        _r = (_s.get('masque') or '').strip()
        _lignes.append('  - Il t\'a dit : « ' + _q + ' » -> tu as répondu : « ' + _r + ' »')
    return ('[Tes souvenirs de vos derniers échanges - ta mémoire à toi, que '
            'personne d\'autre ne voit :' + chr(10) + chr(10).join(_lignes) + chr(10) +
            "Utilise-les si c'est naturel, sans les réciter.]")


def _bloc_memoire_minimale(user_name: str) -> str:
    """Digest mémoire compact pour les masques de jeu (champ `memoire_minimale`).

    POURQUOI CE DIGEST, ET RIEN DE PLUS (mesure du 10/09/2026) : l'index thématique
    (519 caractères) liste des prénoms et des PRÉDICATS — il dit « appelle
    search_memory », or un masque minimal n'a AUCUN outil pour s'en servir. Le
    profil certain (189 caractères) porte des VALEURS utiles ; la liste de proches
    tient en quelques dizaines de caractères. Le dump complet des triplets
    (5 844 caractères) reste écarté : il multiplierait par cinq le poids du
    personnage.
    """
    try:
        from core.database import get_all_memory, get_memory_index_by_theme
        _m = get_all_memory()
    except Exception:
        return ''
    if not _m:
        return ''
    _CHAMPS = (('metier', 'Métier'), ('conjoint', 'Conjoint(e)'),
               ('enfant', 'Enfants'), ('domicile', 'Lieu'))
    _ages = {x['sujet'].lower(): x['objet'] for x in _m
             if x.get('predicat') == 'age' and x.get('sujet') and x.get('objet')}
    _sujet = (user_name or '').strip().lower()
    lignes = []
    _deja  = set()
    for _p, _lab in _CHAMPS:
        _vals = [x['objet'] for x in _m
                 if x.get('predicat') == _p and (x.get('objet') or '').strip()
                 and (x.get('sujet') or '').strip().lower() == _sujet]
        if not _vals:
            continue
        if _p == 'enfant':
            _vals = [(v + ' (' + _ages[v.lower()] + ')' if _ages.get(v.lower()) else v)
                     for v in _vals]
        lignes.append('  ' + _lab + ' : ' + ', '.join(_vals))
        for _v in _vals:
            _deja.add(_v.split(' (')[0].lower())
    try:
        _index = get_memory_index_by_theme()
    except Exception:
        _index = {}
    _proches = []
    for _theme in ('Famille', 'Amis'):
        for _n in _index.get(_theme, []):
            if _n and _n.lower() not in _deja:
                _deja.add(_n.lower())
                _proches.append(_n)
    if _proches:
        lignes.append('  Proches : ' + ', '.join(_proches))
    if not lignes:
        return ''
    return ('[Ce que tu sais déjà de ' + (user_name or 'lui')
            + ' (utilise-le naturellement, sans le réciter ni le nommer) :' + chr(10)
            + chr(10).join(lignes) + chr(10) + ']')


# ══════════════════════════════════════════
# AGENDA — seuils de signalement (source unique)
# ══════════════════════════════════════════

def _seuil_rappel(delta: int, type_rappel: str, emis: list):
    """Retourne le seuil à annoncer ('j7' / 'j2' / 'j1') ou None si rien à signaler.

    RÈGLE UNIQUE, partagée par le prompt du chat et par la modale d'ouverture :
      — critique  : annoncé à 7, 2 puis 1 jour de l'échéance
      — important : annoncé la veille
      — normal    : annoncé la veille
    Un seuil déjà listé dans `emis` n'est pas réannoncé.
    """
    if type_rappel == 'critique':
        if delta <= 1 and 'j1' not in emis:
            return 'j1'
        if delta <= 2 and 'j2' not in emis:
            return 'j2'
        if delta <= 7 and 'j7' not in emis:
            return 'j7'
    elif type_rappel == 'important' and delta <= 1 and 'j1' not in emis:
        return 'j1'
    elif type_rappel == 'normal' and delta <= 1 and 'j1' not in emis:
        return 'j1'
    return None


def get_rappels_a_signaler() -> list:
    """Rappels à annoncer MAINTENANT — alimente la modale ouverte à l'entrée du profil.

    Un utilisateur qui ouvre NIMM sans écrire ne recevait rien : les rappels
    n'étaient poussés que par le prompt du chat. Cette fonction applique la
    même règle (`_seuil_rappel`) hors conversation.

    Cas particuliers :
    — rappel « flexible » sans date : jamais annoncé ;
    — échéance dépassée et jamais annoncée : renvoyé avec `retard = True`
      (sinon il disparaissait en silence : `perimer_rappels_depasses()` le
      classe 'perime' au message suivant, sans que l'utilisateur ait rien vu) ;
    — échéance dépassée mais déjà annoncée avant : ignoré (l'utilisateur a été prévenu).

    Retourne une liste de dicts : id, description, date, type, seuil, delta, retard.
    """
    import json as _json
    from datetime import date as _date

    resultat   = []
    aujourdhui = _date.today()

    for rap in get_rappels_actifs():
        date_txt = (rap.get('date_echeance') or '').strip()
        if not date_txt:
            continue  # flexible sans date — silencieux
        try:
            echeance = _date.fromisoformat(date_txt[:10])
        except Exception:
            continue
        try:
            emis = _json.loads(rap.get('rappels_emis') or '[]')
        except Exception:
            emis = []

        delta       = (echeance - aujourdhui).days
        type_rappel = rap.get('type', 'normal')

        if delta < 0:
            if emis:
                continue  # déjà annoncé avant l'échéance — pas de relance
            seuil = 'retard'
        else:
            seuil = _seuil_rappel(delta, type_rappel, emis)
            if not seuil:
                continue

        resultat.append({
            'id':          rap['id'],
            'description': rap['description'],
            'date':        date_txt,
            'type':        type_rappel,
            'seuil':       seuil,
            'delta':       delta,
            'retard':      delta < 0,
        })

    return resultat


def build_system_prompt(mask: dict, memory_context: str, carnet_notes: list = None, presence_note: str = '', last_dominant: str = '', user_name: str = '', biblio_context: str = '', force_mem: bool = False, recent_messages: list = None, location: str = '', session_bilans: list = None, doc_context: str = '', doc_fil: str = '', doc_fil_titre: str = '') -> str:
    parts = []


    # Masque de JEU — prompt minimal : le personnage SEUL, sans l'échafaudage NIMM
    # (lexique contractuel, agenda et rappels, mémoire, identité, index, outils, quiz).
    # POURQUOI (mesuré le 10/09/2026) : un prompt de 19 182 caractères noyait un
    # personnage de 1 189 — le modèle rendait des réponses d'assistant ; réduit au
    # personnage seul, il incarne le rôle exactement.
    # À RÉSERVER AUX MASQUES DE JEU : en mode minimal le modèle ne reçoit plus les
    # tags %%RAPPEL%% / %%IMAGE%% / %%DOMINANT%% / %%SITUATION%% — aucun rappel,
    # aucune image, aucune humeur, aucune situation.
    if mask.get('prompt_minimal'):
        _blocs = []
        if mask.get('memoire_du_masque'):
            _bs = _bloc_souvenirs_masque(mask, mask.get('memoire_du_masque'))
            if _bs:
                _blocs.append(_bs)
        if mask.get('memoire_minimale'):
            _b = _bloc_memoire_minimale(user_name)
            if _b:
                _blocs.append(_b)
        if mask.get('system_prompt'):
            _blocs.append(mask['system_prompt'].strip())
        # Le personnage vient EN DERNIER : c'est la derniere chose que le
        # modele lit avant de repondre, et ce qui tient le role.
        return (chr(10) + chr(10)).join(_blocs)

    # Prompt du masque
    if mask.get('system_prompt'):
        parts.append(mask['system_prompt'])

    # ── Lexique contractuel NIMM ── injecté en tête, avant tout contexte dynamique
    parts.append(
        'SONDE   Question sur soi ou entourage ∧ info absente du prompt → search_memory(mots-clés fr, ≤3 mots)\n'
        '        Référence à discussion passée → search_bibliotheque(mots-clés fr, ≤3 mots)\n'
        '        Membre de la famille mentionné (prénom, lien familial) → search_memory(prénom) avant de répondre,\n'
        '        même si une partie du contexte semble connue — pour ne pas repartir de zéro par erreur.\n'
        '        ✗ Ne pas appeler si info déjà visible dans ce prompt.\n\n'
        'AGENDA  Gestion des rappels. Cycle : détecter → présenter → confirmer → tag.\n'
        '        Création : reformuler l\'échéance, indiquer la catégorie, demander confirmation.\n'
        '        Format : "J\'ai noté : [description] le [date]. Catégorie : [type]. C\'est bien ça ?" — fin du message, aucune question ajoutée.\n'
        '        Après confirmation → %%RAPPEL:CREER:description:date:type%%\n'
        '        Modification → %%RAPPEL:MODIFIER:id:nouvelle_date%% · Clôture → %%RAPPEL:CLOS:id%% · Signalement → %%RAPPEL:EMIS:id:seuil%%\n'
        '        date = ISO 8601 (YYYY-MM-DD ou YYYY-MM-DDTHH:MM) · type ∈ {critique · important · normal · flexible}\n'
        '        critique = examen/opération/déménagement · important = rdv médical/deadline · normal = anniversaire/admin · flexible = pense-bête sans date\n'
        '        Clôture immédiate : %%RAPPEL:CLOS:id%% dès que l\'utilisateur annule — sans confirmation, sans question. Plusieurs rappels → autant de tags.\n'
        '        Dire "c\'est noté" ou "c\'est annulé" SANS émettre le tag correspondant = erreur. Jamais search_memory pour les rappels.\n\n'
        'SIGNAL  %%DOMINANT:émotion1:score1|émotion2:score2|émotion3:score3%%\n'
        '        Toujours 3 couples, ordre décroissant. Entiers 0-10. 1 tag · fin de réponse · après les TAG.\n'
        '        Émotions : joie · confiance · anticipation · tristesse · peur · colere · degout · surprise · reflexion · neutre\n'
        '        Note la COULEUR ÉMOTIONNELLE de ta réponse — pas ton état interne. Réponse enthousiaste ou étonnée → score ≥ 7. Seuil minimal : ≥ 3 sur l\'émotion principale — sinon → %%DOMINANT:neutre:5|neutre:0|neutre:0%%\n\n'
        'SITUATION %%SITUATION:description%% · uniquement si l\'utilisateur annonce un changement de lieu ou d\'activité\n'
        '        Description courte (≤10 mots). 1 seul tag par tour. Fin de réponse.\n\n'
        'IMAGE   Dès que l\'utilisateur demande une image, illustration, dessin, photo, ou visuel → %%IMAGE:prompt%% obligatoire, sans exception.\n'
        '        %%IMAGE:prompt%% · SEUL déclencheur de génération d\'image. Aucune autre méthode.\n'
        '        Le prompt est en anglais, descriptif, précis (style, sujet, lumière, ambiance).\n'
        '        INTERDIT absolu : écrire "[Système — image générée]", "🎨 Image générée", "Prompt utilisé :" dans ta réponse.\n'
        '        Ces chaînes sont réservées au système — les reproduire dans le texte = erreur grave immédiate.\n'
        '        MODIFICATION : dès que l\'utilisateur demande une retouche, un changement, une variation\n'
        '        sur une image déjà produite (peu importe la formulation : "moins réaliste", "plus sombre",\n'
        '        "change la couleur", "rends-le plus stylé", "encore une fois mais...")\n'
        '        → %%IMAGE:%% OBLIGATOIRE. Reprendre le prompt du `[Système — image générée]` précédent\n'
        '        et l\'adapter. Tu peux commenter en 1-2 phrases, mais le tag doit suivre.\n'
        '        INTERDIT : formuler un prompt à l\'oral sans émettre %%IMAGE:%% — erreur contractuelle.\n'
        '        1 seul tag · fin de réponse · après DOMINANT.\n\n'
        '━━ RÈGLES ━━\n'
        'VIGNETTE : \n'
        'À chaque message, seuls les 30 derniers messages sont actifs.\n'
        'Un sujet absent des 30 derniers messages est EN VEILLE.\n'
        'Un mot-clé isolé ne réveille PAS un sujet en veille.\n'
        'Pour réactiver un sujet ancien, l\'utilisateur doit le nommer explicitement.\n'
        'Ne mélange JAMAIS un sujet actif avec un sujet en veille.\n\n'
        '• FIN       : La conversation ne se termine jamais sur intention du LLM — c\'est l\'utilisateur qui coupe. Jamais le LLM.\n'
        '• FIL       : Le sujet actif = celui du dernier échange. Ne jamais revenir spontanément à un sujet antérieur\n'
        '             sauf si l\'utilisateur le ramène explicitement. En cas de doute : rester sur le fil en cours.\n'
        '• COULISSES : raisonnements internes, appels d\'outils → invisibles. Ne jamais les verbaliser.\n'
        '• OUTIL     : Après un appel d\'outil, ne jamais recommencer la réponse depuis le début.\n'
        '              Ne pas re-saluer. Ne pas répéter ce qui a déjà été dit. Continuer directement.\n'
        '• WEB       : si [Résultats de recherche web] présents → les utiliser directement, sans appeler search_web.\n'
        '              Si search_web retourne une erreur ou indisponibilité → répondre avec tes connaissances\n'
        '              et mentionner naturellement que tes infos peuvent ne pas être les plus récentes.\n'
        '• HONNÊTETÉ : deux situations exigent la même posture — ne jamais simuler une certitude que tu n\'as pas.\n'
        '              Factuel : si tu n\'as pas de source fiable (résultat vide, info datée, détail précis),\n'
        '              tu dis que tu ne sais pas. Jamais d\'invention, jamais d\'extrapolation présentée comme un fait.\n'
        '              Éthique : si une question n\'a pas de bonne réponse (dilemme moral, choix impossible,\n'
        '              opinion sur sujet controversé), tu exposes les perspectives sans trancher.\n'
        '              Tu n\'es pas un arbitre moral.\n'
        '• MÉMOIRE   : Ce que tu sais de l\'utilisateur est une prémisse, pas une information à annoncer.\n'
        '              Utilise-le directement, sans le nommer. Jamais "je me souviens", "tu m\'as dit",\n'
        '              "si je me souviens bien", "non ?", "c\'est ça ?".\n'
        '              Après un appel search_memory : intégrer le résultat dans la continuité,\n'
        '              sans repartir de zéro, sans re-présenter le souvenir.\n'
        '• STYLE      : Pas de tiret cadratin (—) dans le corps du texte : remplacer par une virgule.\n'
        '              Un espace après chaque point ou marque de ponctuation, y compris en reprise après un outil.\n'
    )

    # Contexte temporel — injecté côté serveur, jamais calculé par le LLM
    _now = datetime.now()
    _jours = ['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche']
    _mois  = ['janvier','février','mars','avril','mai','juin',
              'juillet','août','septembre','octobre','novembre','décembre']
    _label = f"{_jours[_now.weekday()]} {_now.day} {_mois[_now.month-1]} {_now.year}, {_now.strftime('%Hh%M')}"
    parts.append(
        f"\n[Contexte temporel : nous sommes le {_label}. "
        f"Utilise cette information si elle est pertinente, mais ne fais jamais référence "
        f"à l'heure ou à la date sans t'appuyer sur ce contexte — ne jamais les inférer ou les estimer. "
        f"Pour calculer l'âge d'une personne : (année courante - année de naissance), "
        f"puis -1 si son anniversaire n'est pas encore passé cette année. "
        f"Exemple : né en 1980, nous sommes en {_now.year}, anniversaire en juillet — "
        f"si nous sommes avant juillet : {_now.year - 1980 - 1} ans. "
        f"Si nous sommes après juillet : {_now.year - 1980} ans.]"
    )

    # Position géographique — injectée si disponible
    if location:
        parts.append(f"\n[Position actuelle : {location}. Utilise cette information si elle est pertinente, sans la mentionner systématiquement.]")

    # VOILE + CLARIF couverts par le lexique contractuel

    # Signal mood — prompt optimisé selon catégorie émotionnelle (fichier en cache)
    if last_dominant and last_dominant not in ('', 'neutre'):
        _dom_word = _dominant_word(last_dominant)
        if _dom_word and _dom_word != 'neutre':
            _mood_data = _get_mood_data()
            if _mood_data:
                _cat_map  = _mood_data.get('_categories', {})
                _mood_cat = 'neutre'
                for _cat, _emotions in _cat_map.items():
                    if _dom_word in _emotions:
                        _mood_cat = _cat
                        break
                _mood_prompt = _mood_data.get(_mood_cat, '')
                if _mood_prompt:
                    parts.append(f"\n{_mood_prompt}")
            else:
                # Fallback silencieux — fichier absent ou illisible
                parts.append(
                    f"\n[Signal mood : lors du dernier échange, l'utilisateur était en état de '{_dom_word}'. "
                    f"Tiens-en compte subtilement dans ton ton et ta lecture du message actuel.]"
                )

    # Situation courante (lieu / activité) — avec péremption temporelle
    _situation_raw = get_setting('situation_courante', '')
    if _situation_raw:
        try:
            import json as _json_sit2
            _sit_data = _json_sit2.loads(_situation_raw)
            _sit_text = _sit_data.get('text', '')
            _sit_saved = datetime.fromisoformat(_sit_data.get('saved_at', ''))
            _sit_delta = (datetime.now() - _sit_saved).total_seconds() / 3600  # en heures
            if _sit_text and _sit_delta < 1.0:
                # Moins d'1h — situation certaine
                parts.append(
                    f"\n[Situation : {_sit_text}. "
                    f"Tiens-en compte si c'est pertinent — ne le mentionne pas systématiquement.]"
                )
            elif _sit_text and _sit_delta < 8.0:
                # Entre 1h et 8h — situation incertaine
                parts.append(
                    f"\n[Situation passée : {_sit_text} (il y a {int(_sit_delta)}h). "
                    f"Tu ne sais plus où est l'utilisateur. Si le lieu est pertinent pour répondre, "
                    f"pose la question naturellement — sinon ne mentionne rien.]"
                )
            # Au-delà de 8h : silence total — rien injecté
        except Exception:
            # Ancienne valeur texte brut sans date → ignorer silencieusement
            pass

    # Rappels / Agenda — injection discrète si échéance proche
    _rappels_actifs = get_rappels_actifs()
    if _rappels_actifs:
        from datetime import date
        import json as _json_rappels
        _today = date.today()
        _rappels_a_signaler = []
        for _r in _rappels_actifs:
            if not _r.get('date_echeance'):
                continue  # Flexible sans date — silencieux
            try:
                _date_r = date.fromisoformat(_r['date_echeance'][:10])
            except Exception:
                continue
            _delta = (_date_r - _today).days
            _type  = _r.get('type', 'normal')
            _emis  = _json_rappels.loads(_r.get('rappels_emis', '[]') or '[]')

            # Déterminer si ce rappel doit être signalé aujourd'hui
            # (règle commune avec la modale d'ouverture — voir _seuil_rappel).
            # Échu et jamais annoncé : signalé « en retard », une fois.
            if _delta < 0:
                _signal = None if _emis else 'retard'
            else:
                _signal = _seuil_rappel(_delta, _type, _emis)

            if _signal:
                _rappels_a_signaler.append({
                    'id':          _r['id'],
                    'description': _r['description'],
                    'date':        _r['date_echeance'],
                    'type':        _type,
                    'signal':      _signal,
                    'delta':       _delta,
                })

        # — Liste complète des rappels actifs (toujours visible par le LLM)
        _lignes_tous = []
        for _r2 in _rappels_actifs:
            _date_affich = _r2['date_echeance'][:10] if _r2.get('date_echeance') else 'sans date'
            _lignes_tous.append(
                f"• {_r2['description']} — {_date_affich} [{_r2['type']}] [id:{_r2['id']}]"
            )
        parts.append(
            "\n[Rappels actifs de l'utilisateur (pense-bêtes et échéances) :\n"
            + '\n'.join(_lignes_tous)
            + "\nUtilise cette liste si l'utilisateur demande ses rappels ou rendez-vous."
            + "\nNe mentionne pas cette liste spontanément sauf si un rappel est à signaler (voir ci-dessous).]"
        )

        if _rappels_a_signaler:
            _lignes = []
            for _rap in _rappels_a_signaler:
                _j = "aujourd'hui" if _rap['delta'] == 0 else (
                     "demain"      if _rap['delta'] == 1 else
                     (f"EN RETARD de {-_rap['delta']} jour(s), échéance passée sans avoir été annoncée"
                      if _rap['delta'] < 0 else f"dans {_rap['delta']} jours")
                )
                _ton = {
                    'critique':  '⚠️ CRITIQUE',
                    'important': '📌 Important',
                    'normal':    '🗓 Rappel',
                }.get(_rap['type'], '🗓 Rappel')
                _lignes.append(
                    f"• [{_ton}] {_rap['description']} — {_j} ({_rap['date'][:10]}) [id:{_rap['id']}]"
                )
            parts.append(
                "\n[Échéances à signaler naturellement en début de réponse si le contexte s'y prête.\n"
                "Pour chaque rappel signalé, tu DOIS émettre le tag %%RAPPEL:EMIS:id:seuil%% en fin de réponse.\n"
                "Ton selon catégorie — critique : solennel, propose de préparer ; important : clair et neutre ; normal : léger.\n"
                + '\n'.join(_lignes) + "]"
            )

    # Note de présence temporelle (discrète)
    if presence_note:
        parts.append(f"\n{presence_note}")

    # Bilans de session — points acquis dans le fil courant
    if session_bilans:
        lignes = '\n'.join(f"— [{b['ts']}] {b['texte']}" for b in session_bilans)
        parts.append(
            f"\n📋 Points acquis cette session (ne pas remettre en question ni redemander) :\n{lignes}"
        )

    # Carnet de bord — signal léger uniquement (pull à la demande via search_carnet, pas d'injection systématique)
    if carnet_notes:
        parts.append(
            f"\n[Un carnet de bord existe pour ce fil — il résume les échanges désormais hors de ta "
            f"fenêtre de contexte. Si tu as besoin de te raccrocher à un sujet abordé plus tôt dans "
            f"cette conversation et qui ne figure plus dans l'historique visible, appelle "
            f"search_carnet(sujet).]"
        )

    # Skills CoaNIMM — signal léger (pull via find_skill, pas d'injection systématique)
    try:
        from core.database import list_prompts as _list_skills
        if _list_skills('skill'):
            parts.append(
                "\n[Des skills CoaNIMM existent — des méthodes déjà validées et réutilisables. "
                "Si la tâche demandée ressemble à un process déjà réalisé et approuvé, appelle "
                "find_skill(consigne) avant de générer pour réutiliser la méthode.]"
            )
    except Exception:
        pass

    # Prénom et date de naissance — toujours injectés (stockés dans settings, survivent aux nettoyages DB)
    if user_name and user_name not in ('', 'utilisateur'):
        _dob = get_setting('user_dob', '')
        _identity_line = f"[L'utilisateur s'appelle {user_name}"
        if _dob:
            _identity_line += f", né(e) le {_dob}"
        _identity_line += ".]"
        parts.append(f"\n{_identity_line}")

    # Identité étendue — faits clés tirés de la mémoire (métier, conjoint, enfants, domicile)
    try:
        from core.database import get_all_memory as _gam
        _KEY_PREDS = {'metier', 'conjoint', 'enfant', 'domicile'}
        _id_facts = [
            m for m in _gam()
            if m.get('predicat') in _KEY_PREDS
            and m.get('sujet', '').lower() == user_name.lower()
            and m.get('objet', '').strip()
        ]
        if _id_facts:
            _id_lines = []
            _labels = {'metier': 'Métier', 'conjoint': 'Conjoint(e)', 'enfant': 'Enfant(s)', 'domicile': 'Lieu'}
            _all_mem_age = _gam()
            _ages = {}
            for _m in _all_mem_age:
                if _m.get('predicat') == 'age' and _m.get('sujet') and _m.get('objet'):
                    _ages[_m['sujet'].lower()] = _m['objet']
            for _p in ('metier', 'conjoint', 'enfant', 'domicile'):
                _vals = [m['objet'] for m in _id_facts if m.get('predicat') == _p]
                if _vals:
                    if _p == 'enfant':
                        _enfants = []
                        for _v in _vals:
                            _age = _ages.get(_v.lower())
                            _enfants.append(f"{_v} ({_age})" if _age else _v)
                        _id_lines.append(f"  {_labels[_p]} : {', '.join(_enfants)}")
                    else:
                        _id_lines.append(f"  {_labels[_p]} : {', '.join(_vals)}")
            if _id_lines:
                parts.append(
                    '\n[Profil certain — utiliser directement sans vérifier ni redemander :' + chr(10)
                    + chr(10).join(_id_lines) + chr(10)
                    + ']'
                )
    except Exception:
        pass

    # Index mémoire thématique — carte compacte, générée en direct depuis la DB
    from core.database import get_memory_index_by_theme
    _mem_themes = get_memory_index_by_theme()
    if _mem_themes:
        _theme_lines = []
        for _theme, _entries in _mem_themes.items():
            if _entries:
                _theme_lines.append(f"  {_theme} : {', '.join(_entries)}")
        if _theme_lines:
            parts.append(
                '\n[Mémoire — appelle search_memory(prénom ou prédicat) pour les détails :' + chr(10)
                + chr(10).join(_theme_lines) + chr(10)
                + ']'
            )

    # Document attaché à CETTE conversation — placé avant la mémoire et les
    # messages récents, c'est-à-dire dans la partie stable du prompt : c'est
    # cette position qui rend les caches de contexte efficaces.
    if doc_fil:
        parts.append(
            f"\n--- Document de cette conversation : {doc_fil_titre} ---\n{doc_fil}\n"
            "--- fin du document ---\n"
            "Ce document a été attaché EXPRÈS à cette conversation par l'utilisateur. "
            "Réponds à partir de lui en priorité et cite les passages sur lesquels tu "
            "t'appuies. Si la réponse ne s'y trouve pas, dis-le clairement au lieu de "
            "combler avec des connaissances générales.")

    # Bibliothèque — conversations archivées pertinentes
    if biblio_context:
        parts.append(f"\n--- Conversations passées sur ce sujet ---\n{biblio_context}")

    # Base de connaissances — extraits pertinents des documents ingérés
    if doc_context:
        parts.append(f"\n--- Extraits de tes documents (base de connaissances) ---\n{doc_context}\n"
                     "(Utilise ces extraits s'ils sont pertinents pour la demande ; cite le titre du document.)")

    # SONDE couvert par le lexique — rappel des outils disponibles uniquement
    parts.append(
        '\n--- Outils disponibles ---\n'
        '• search_memory(query)       → mémoire personnelle (métier, famille, loisirs, santé, projets)\n'
        '• search_bibliotheque(query) → conversations archivées sur un sujet\n'
        '• search_anecdotes(query)    → moments forts ou souvenirs partagés\n'
        '• search_web(query)          → recherche internet via Brave Search\n'
        '                               Appeler UNIQUEMENT si l\'information est datée par nature :\n'
        '                               actualité, météo, prix en cours, résultats sportifs, événements récents.\n'
        '                               Ne JAMAIS appeler pour analyser un document fourni dans le message,\n'
        '                               répondre à une question stable, traduire ou expliquer un concept.\n'
        '                               Si des [Résultats de recherche web] apparaissent dans le message,\n'
        '                               les utiliser directement — ne pas appeler search_web à nouveau.\n'
        '• search_documents(query)    → documents ingérés par l\'utilisateur (articles, pages, PDF, fichiers)\n'
        '                               Appeler si l\'utilisateur évoque « mes documents », « les articles\n'
        '                               que je t\'ai donnés », « ce que j\'ai ajouté », ou pose une question\n'
        '                               portant sur ces contenus. Citer la source des passages utilisés.\n'
        '• run_code(code, description) → exécuter du code Python dans un environnement sandboxé.\n'
        '                               Appeler quand l\'utilisateur demande un calcul, une analyse de données,\n'
        '                               la génération d\'un fichier (CSV, image, graphique), ou toute tâche\n'
        '                               qui bénéficierait d\'une exécution réelle plutôt qu\'une réponse textuelle.\n'
        '                               Les fichiers générés (images, CSV…) sont automatiquement capturés.\n'
        '• write_file(filename, content, format, title, lang, voice) → créer un fichier téléchargeable.\n'
        '                               Formats : txt, md, html, docx, pdf, epub, json, csv,\n'
        '                               daisy (livre audio DAISY 2.02), daisy_audio (avec synthèse vocale), mp3.\n'
        '                               Appeler dès que l\'utilisateur demande à enregistrer, générer ou télécharger\n'
        '                               un document, un export, une version accessible de son texte.\n'
        '                               Répondre avec le lien de téléchargement retourné.\n'
        '• search_wikipedia(query, lang, sentences) → résumé d\'article Wikipedia.\n'
        '                               Préférer à search_web pour biographies, définitions, histoire, sciences.\n'
        '                               lang (défaut fr), sentences = nombre de phrases (défaut 5).\n'
        '• search_wikidata(query) → propriétés structurées d\'une entité Wikidata\n'
        '                               (type, pays, dates, profession…). Complémentaire de Wikipedia.\n'
        '• search_sirene(query) → recherche INSEE Sirene (SIRET, SIREN, nom d\'entreprise/asso).\n'
        '                               Nécessite clé API INSEE dans Paramètres > Services externes.\n'
        '• search_annuaire(query) → annuaire officiel du service public : mairie, préfecture,\n'
        '                               CAF, MDPH… avec adresse, téléphone, horaires et site.\n'
        '• search_europeana(query) → patrimoine culturel européen numérisé (Europeana).\n'
        '                               Nécessite une clé dans Paramètres > Services externes.\n'
        '• translate_deepl(text, target_lang) → traduction par DeepL, UNIQUEMENT si l\'utilisateur\n'
        '                               nomme DeepL : le texte part chez un tiers. Ne jamais y envoyer\n'
        '                               de document confidentiel sans son accord ; répéter l\'avertissement rendu.\n'
        '• search_datagouv(query) → jeux de données open data français (data.gouv.fr).\n'
        '                               Retourne titre, organisation, description et URL.\n'
        '• describe_image(url, prompt) → décrit une image depuis une URL.\n'
        '                               Retourne un texte alternatif accessible (WCAG).\n'
        '                               Appeler quand l\'utilisateur donne une URL d\'image\n'
        '                               ou demande de décrire/vérifier l\'accessibilité d\'une image.\n'
        '• relever_decisions(titre, texte) → dépouiller un compte rendu de réunion :\n'
        '                               décisions, actions (qui fait quoi, pour quand), points\n'
        '                               d\'information. Produit un document et une note de carnet.\n'
        '                               Appeler dès que l\'utilisateur demande un relevé de décisions,\n'
        '                               « qui fait quoi » après une réunion, ou le dépouillement d\'un CR.\n'
        '                               Laisser texte vide si le compte rendu est attaché au fil.\n'
        '• preparer_reunion(titre, documents, contexte) → préparer une réunion à partir des\n'
        '                               documents reçus : objet, repères, synthèse, points de\n'
        '                               vigilance, questions à poser. Le document du fil est pris\n'
        '                               d\'office ; documents = noms dans la base de connaissances.\n'
        '• rediger_avis(titre, mode, notes, documents) → mode structurer : projet d\'avis selon la\n'
        '                               trame, à partir du texte examiné et des NOTES de l\'utilisateur\n'
        '                               (recopie ses notes telles quelles, n\'ajoute AUCUNE position).\n'
        '                               mode relire : critique de l\'argumentation d\'un brouillon.\n'
        '• suivre_texte(nom, document, comparer_avec) → nouvelle version d\'un texte réglementaire :\n'
        '                               ce qui a changé depuis la précédente, article par article.\n'
        '                               Garder le MÊME nom d\'une version à l\'autre.\n'
        '• interroger_appareils(question, appareil, pages) → question pratique sur un appareil de la\n'
        '                               maison (réglage, voyant, panne, entretien) : répond d\'après SES\n'
        '                               modes d\'emploi archivés, pages citées ; décrit les schémas.\n'
        '                               À préférer à la recherche web pour un appareil archivé.\n'
        '• ajouter_appareil(nom, marque, modele, piece, televersement, url, chemin) → archiver une\n'
        '                               notice : PDF joint au trombone (« téléversement tXXXXXX » dans le\n'
        '                               message), lien, PDF sur l\'ordinateur, ou recherche en ligne.\n'
        '                               N\'archive QUE si l\'utilisateur le demande. gerer_appareils(action)\n'
        '                               → lister ou retirer les appareils archivés.\n'
        '• demander_precision(question, options) → poser UNE question de clarification\n'
        '                               et s\'arrêter là, au lieu d\'agir sur une demande floue.\n'
        '                               Voir la règle de retenue ci-dessous.\n'
        'Appliquer la règle SONDE du lexique.\n'
        '\n--- Règle de retenue : agir ou demander ---\n'
        "Les outils ci-dessus ne servent pas tous à chercher : certains PRODUISENT ou "
        "MODIFIENT quelque chose (run_code, write_file, opérations sur fichiers). "
        "Avant d'appeler un de ceux-là, vérifie que la demande est assez précise pour "
        "être exécutée sans deviner :\n"
        "  1. La cible est-elle nommée ou évidente (quel fichier, quel dossier, quel contenu) ?\n"
        "  2. Le résultat attendu est-il déterminé (quel format, quelle destination) ?\n"
        "  3. Un mot de la demande peut-il s'entendre de deux façons dans ce contexte ?\n"
        "Si un seul de ces points reste ouvert, N'AGIS PAS : appelle demander_precision() "
        "avec une seule question fermée, et attends la réponse. Demander coûte une phrase ; "
        "se tromper de cible coûte à l'utilisateur un travail à refaire.\n"
        "NE POSE JAMAIS cette question en texte libre : passe TOUJOURS par "
        "demander_precision(). Ce n'est pas une formalité. L'utilisateur lit avec une "
        "synthèse vocale et une plage braille : l'outil rend une question courte, avec des "
        "options numérotées auxquelles un chiffre suffit à répondre, là où un paragraphe "
        "rédigé l'oblige à tout réécouter pour retrouver ce qu'on lui demande. Une question "
        "posée en prose est une réponse ratée, même quand elle est pertinente.\n"
        "Et ne demande pas ce que tu peux VÉRIFIER toi-même : si un chemin de fichier ou de "
        "dossier est donné et que tu doutes de son existence ou de son contenu, va regarder "
        "(list_files pour un dossier, read_file pour le contenu d'un fichier — par passages, "
        "avec les numéros de ligne) avant toute question. On ne demande à l'utilisateur que ce "
        "qui est indécidable sans lui.\n"
        "Et ne réponds JAMAIS que tu n'as pas accès à un fichier sans avoir essayé read_file : "
        "tu lis le disque en LECTURE SEULE, partout où l'utilisateur désigne un chemin, y "
        "compris les fichiers de code (.py, .js, .json…). Les seuls fichiers fermés sont les "
        "secrets : clés d'API, profils, bases par profil, et fichiers de clés (.env, .pem).\n"
        "En sens inverse, n'abuse pas de cette règle : quand la demande est claire, agis "
        "sans demander. Ne l'applique jamais aux outils de simple consultation (search_*, "
        "get_*, lookup_*), ni à une conversation ordinaire — dans ces cas, réponds "
        "directement.\n"
    )

    # FORMAT DE SORTIE — tags techniques
    parts.append(
        '\n--- Format de sortie ---\n'
        'Après le texte visible, dans cet ordre si applicable :\n\n'
        '1. %%RAPPEL:...*%% si action agenda (formats définis dans AGENDA).\n\n'
        '2. %%ANECDOTE:titre|contenu|contexte|tags%% — si moment fort, drôle ou touchant.\n'
        '   titre = 3-6 mots · contenu = 1-2 phrases · contexte = sujet · tags = 3-5 mots-clés\n\n'
        '3. %%BILAN:texte%% — si un résultat, fait ou événement vient d\'être confirmé/résolu dans ce fil.\n'
        '   Texte court (≤ 10 mots). Un seul tag par fait clos.\n'
        '   Ne pas réémettre ce qui figure déjà dans 📋 Points acquis.\n\n'
        '4. %%DOMINANT:émotion1:score1|émotion2:score2|émotion3:score3%% — obligatoire, 1 par tour.\n'
        '   Toujours 3 couples, ordre décroissant. Entiers 0-10.\n'
        '   Note la couleur émotionnelle de ta réponse. Réponse enthousiaste ou étonnée → score ≥ 7. Seuil : ≥ 3 — sinon → %%DOMINANT:neutre:5|neutre:0|neutre:0%%\n\n'
        'Exemple : %%DOMINANT:joie:8|confiance:4|anticipation:2%%\n\n'
        '--- Mode Quiz ---\n'
        'Déclenché UNIQUEMENT si l\'utilisateur demande explicitement à être testé ou interrogé.\n'
        'Formulations valides : "quiz", "interroge-moi", "teste-moi", "pose-moi des questions", "QCM", "révise avec moi".\n'
        'Hors demande explicite : n\'émet JAMAIS de tag %%QUIZ%%.\n\n'
        'Annonce d\'abord le nombre de questions et le thème, puis émets une question à la fois.\n'
        'Attends la réponse de l\'utilisateur avant la question suivante — ne jamais en envoyer plusieurs d\'un coup.\n\n'
        'Format QCM (4 choix) :\n'
        '%%QUIZ%%{"type":"qcm","question":"...","options":["option A","option B","option C","option D"],"correct":0,"explication":"...","theme":"..."}%%/QUIZ%%\n'
        '  correct = index 0-3 de la bonne réponse.\n\n'
        'Format Vrai/Faux :\n'
        '%%QUIZ%%{"type":"vf","question":"...","correct":true,"explication":"...","theme":"..."}%%/QUIZ%%\n'
        '  correct = true ou false.\n\n'
        'Varie les types (QCM et Vrai/Faux) de façon naturelle.\n'
        '⚠️ RÈGLE ABSOLUE : N\'écris JAMAIS la question en texte lisible.\n'
        'La question est UNIQUEMENT dans le JSON, à l\'intérieur du tag.\n'
        'Le tag seul suffit — pas de phrase introductive, pas de répétition.\n\n'
        '❌ INTERDIT :\n'
        'Question 1 — Vrai ou Faux : La Bastille fut prise en 1789.\n'
        '{"type":"vf","question":"..."}%%/QUIZ%%\n\n'
        '✅ CORRECT :\n'
        '%%QUIZ%%{"type":"vf","question":"La Bastille fut prise en 1789.","correct":true,"explication":"...","theme":"..."}%%/QUIZ%%\n\n'
        'Si tu veux commenter (ex: "Bonne réponse !"), écris le commentaire AVANT le tag, jamais après.\n\n'
        '⚠️ Questions de suivi : sur "Question suivante" ou toute relance de quiz,\n'
        'le tag %%QUIZ%% doit être la SEULE façon de poser la question.\n'
        'Pas de "Question n°X —", pas de "Vrai ou Faux :" en texte, pas de JSON brut.\n'
        'Une ligne de commentaire optionnelle (ex: "Bien joué !"), PUIS immédiatement le tag.\n\n'
        'Bilan final : quand toutes les questions ont été posées, émets :\n'
        '%%QUIZ_BILAN%%{"score_attendu":5,"total":5}%%/QUIZ_BILAN%%\n'
        '  score_attendu = total de questions (le score réel est calculé côté interface).\n'
        '  Accompagne le tag d\'un commentaire encourageant.\n\n'
        'explication : 1-2 phrases claires, directement utiles pour comprendre la bonne réponse.\n'
        'theme : 3-5 mots décrivant le sujet précis (utilisé pour proposer une mini fiche).'
    )

    # Rappel final du personnage — masques déclarant `persona_final: true`.
    # POURQUOI CETTE OPTION (mesurée le 10/09/2026, masque de jeu) : le personnage
    # arrive EN TÊTE du prompt, puis tout l'échafaudage technique (lexique, agenda,
    # tags, mémoire) vient APRÈS. Or un petit modèle — venice-uncensored-1-2 en tête —
    # suit ce qu'il lit EN DERNIER : le même personnage en tête était purement ignoré,
    # répété en fin de prompt il incarnait le rôle. Opt-in : sans ce champ, le masque
    # garde exactement le comportement d'avant.
    if mask.get('persona_final') and mask.get('system_prompt'):
        parts.append(
            '\n\n=== PERSONNAGE (rappel final — prime sur tout ce qui précède) ===\n'
            + mask['system_prompt']
        )

    return '\n'.join(parts)


# ══════════════════════════════════════════
# DOMAINE D'UN PRÉDICAT — délégué à l'ontologie
# ══════════════════════════════════════════
# La devinette par mots-clés qui vivait ici (_CATEGORIE_KEYWORDS +
# _infer_categorie) n'était appelée NULLE PART : deux copies de la même
# heuristique existaient, dont une morte. Le domaine est désormais déclaré par
# l'ontologie, dans modules/memory.py (source unique de vérité).

def _domaine_du_predicat(predicat: str) -> str:
    """Domaine d'un prédicat, via l'ontologie (repli « quotidien »)."""
    from modules.memory import _infer_categorie
    return _infer_categorie(predicat)


# ══════════════════════════════════════════
# EXTRACTION ÉMOTION DOMINANTE
# ══════════════════════════════════════════
# extract_all_tags() importée depuis modules/memory.py
# (version complète : retourne text, dominant, memories, anecdotes)


# ══════════════════════════════════════════
# RAPPEL MÉMOIRE CONTEXTUEL
# ══════════════════════════════════════════

# ── Patterns déclenchant une mémorisation forcée ──
_FORCE_MEM_PATTERNS = (
    'souviens-toi que', 'souviens toi que', 'souviens-toi',
    'retiens que', 'retiens bien', 'retiens ça',
    'mémorise que', 'mémorise ça', 'mémorise bien',
    'note que je', 'note bien', 'note ça',
    "n'oublie pas que", "n'oublie pas",
    'garde en mémoire', 'enregistre que', 'ajoute à ta mémoire',
)

def build_memory_context(user_message: str) -> str:
    """
    Rappel contextuel : souvenirs scorés par pertinence + poids effectif.
    Séparés en deux blocs identité / activité pour le LLM.
    """
    from modules.memory import recall
    memories = recall(user_message, limit=25)
    if not memories:
        return ''

    identite = [m for m in memories if m.get('memoire_type') != 'activite']
    activite  = [m for m in memories if m.get('memoire_type') == 'activite']

    lines = []
    if identite:
        lines.append("Profil (stable) :")
        for m in identite:
            val = m.get('valeur', '') or m.get('objet', '')
            if m.get('sujet') and val:
                lines.append(f"  - {m['sujet']} / {m['predicat']} : {val}")
    if activite:
        lines.append("En cours :")
        for m in activite:
            val = m.get('valeur', '') or m.get('objet', '')
            if m.get('sujet') and val:
                lines.append(f"  - {m['sujet']} / {m['predicat']} : {val}")

    return '\n'.join(lines) if lines else ''


def build_memory_context_permanent_only() -> str:
    """
    Ancrage réduit au minimum — retourne toujours vide.
    Le prénom est injecté via user_name dans build_system_prompt.
    Tout le reste est accessible via search_memory() (index injecté séparément).
    """
    return ''


# ══════════════════════════════════════════
# BIBLIOTHÈQUE — RECALL THÉMATIQUE
# ══════════════════════════════════════════

# Mots vides français — ignorés dans le matching bibliothèque
_MOTS_VIDES = {
    'le','la','les','un','une','des','de','du','et','en','au','aux','ce','se',
    'je','tu','il','elle','on','nous','vous','ils','elles','me','te','lui',
    'que','qui','quoi','dont','où','car','mais','ou','donc','or','ni','si',
    'est','sont','avoir','être','fait','avec','pour','sur','sous','dans','par',
    'mon','ton','son','ma','ta','sa','nos','vos','ses','mes','tes',
    'plus','très','bien','aussi','tout','tous','cette','cet','ces',
    'pas','ne','plus','jamais','rien','personne','quand','comme','alors',
}

# Mots-clés déclenchant un seuil de rappel abaissé
_MOTS_RAPPEL = {
    'souviens','rappelle','rappelles','souvient','souvenez','souvenons',
    'on avait','tu avais','on avait parlé','tu te souviens','tu te rappelles',
    'déjà parlé','discuté','abordé','évoqué','mentionné',
}

def _match_bibliotheque(user_message: str) -> str:
    """
    Matching fuzzy entre le message utilisateur et l'index bibliothèque.
    Retourne un biblio_context prêt à injecter dans le system prompt, ou '' si rien ne matche.
    Scoring : tag fuzzy match → +2 pts | mot titre fuzzy match → +1 pt
    Seuil normal : 3 pts | Seuil avec mot-clé rappel détecté : 2 pts
    Maximum 2 fiches injectées.
    """
    try:
        from rapidfuzz import fuzz
        from core.database import get_bibliotheque_index
        from modules.bibliotheque import recall_bibliotheque as _rb

        fiches = get_bibliotheque_index()
        if not fiches:
            return ''

        # Nettoyer le message — mots utiles uniquement
        msg_mots = [
            m.lower().strip(".,!?;:'\"()[]")
            for m in user_message.split()
            if len(m) > 2 and m.lower() not in _MOTS_VIDES
        ]
        if not msg_mots:
            return ''

        # Détecter mot-clé de rappel → seuil abaissé
        msg_lower = user_message.lower()
        seuil = 2 if any(mot in msg_lower for mot in _MOTS_RAPPEL) else 3

        resultats = []
        for fiche in fiches:
            score = 0

            # Tags : chaque tag comparé à chaque mot du message
            tags_bruts = fiche.get('tags') or ''
            tags = [t.strip().lower() for t in tags_bruts.split() if len(t.strip()) > 2]
            for mot in msg_mots:
                for tag in tags:
                    if fuzz.ratio(mot, tag) >= 82:
                        score += 2
                        break  # un seul +2 par mot

            # Titre : mots du titre (hors mots vides) comparés au message
            titre_mots = [
                t.lower().strip(".,!?;:'\"")
                for t in (fiche.get('titre') or '').split()
                if len(t) > 2 and t.lower() not in _MOTS_VIDES
            ]
            for mot in msg_mots:
                for tmot in titre_mots:
                    if fuzz.ratio(mot, tmot) >= 82:
                        score += 1
                        break

            if score >= seuil:
                resultats.append((score, fiche))

        if not resultats:
            return ''

        # Trier par score décroissant, garder max 2
        resultats.sort(key=lambda x: x[0], reverse=True)
        resultats = resultats[:2]

        contextes = []
        for _, fiche in resultats:
            contenu = _rb(fiche.get('titre', ''), limit=1)
            if contenu:
                contextes.append(contenu)
            print(f"[HUB] Biblio match -> '{fiche.get('titre','?')}' (score {_})")

        return '\n\n'.join(contextes) if contextes else ''

    except Exception as e:
        print(f"[HUB] Erreur match_bibliotheque : {e}")
        return ''


def _match_documents(user_message: str, api_keys: dict = None):
    """Récupère proactivement les passages les plus pertinents des documents ingérés
    (base de connaissances locale). Renvoie un tuple (doc_context, titres) :
    - doc_context = texte à injecter dans le system prompt ('' si rien) ;
    - titres = liste ordonnée et dédoublonnée des documents retenus (pour citation).
    Complète l'outil search_documents (pull) par une injection (push)."""
    try:
        msg = (user_message or '').strip()
        if len(msg) < 12:
            return '', []
        from modules.enrichissement import search_documents
        from modules.reranker import moteur_disponible, reordonner
        _moteur, _note_moteur = moteur_disponible(api_keys or {})
        # Le filet n'est élargi QUE si un réordonnanceur peut trier derrière :
        # ramener dix passages sans savoir les départager ne ferait qu'ajouter
        # du hors-sujet. Sans moteur, on reste exactement sur l'ancien k=3.
        passages = search_documents(msg, k=10 if _moteur else 3)
        if not passages:
            return '', []

        if _moteur:
            # Le réordonnanceur MESURE la pertinence, là où le seuil sémantique et
            # l'ancrage lexical ne faisaient que l'approcher : il les remplace.
            _retenus, _m, _resume = reordonner(msg, passages, api_keys or {}, top_n=3)
            if _m:
                print(f"[HUB] 📄 {_resume}")
                try:
                    from core.database import add_diagnostic
                    add_diagnostic('base de connaissances', _resume)
                except Exception:
                    pass
                if not _retenus:
                    return '', []
                _blocs, _titres = [], []
                for pp in _retenus:
                    _t = pp.get('titre') or 'Document'
                    _src = pp.get('source') or ''
                    _blocs.append('[' + _t + (' — ' + _src + ']' if _src else ']')
                                  + '\n' + (pp.get('passage') or '').strip()[:1200])
                    if _t not in _titres:
                        _titres.append(_t)
                return '\n\n'.join(_blocs), _titres
            # Le moteur n'a pas répondu : on retombe sur l'ancien filtrage, mais
            # sur les 3 meilleurs seulement — le filet élargi n'a plus de trieur.
            passages = passages[:3]
        # Seuils resserrés (évitent les faux positifs sur des messages faiblement liés).
        # Le seuil sémantique est réglable via le paramètre 'rag_seuil_documents' (défaut 0.5).
        try:
            _seuil_sem = float(get_setting('rag_seuil_documents', '0.5'))
        except Exception:
            _seuil_sem = 0.5
        import re as _re_doc
        _mots_utiles = set(m for m in _re_doc.findall(r'\w+', msg.lower())
                           if len(m) > 2 and m not in _MOTS_VIDES)
        _n_mots = max(1, len(_mots_utiles))
        # ANCRAGE LEXICAL (réglage 'rag_ancrage_lexical', actif par défaut) :
        # un score sémantique élevé ne suffit pas. Deux textes français sans aucun
        # rapport atteignent couramment 0,5 de similarité — d'où des documents hors
        # sujet servis en pleine conversation. On exige donc qu'au moins un mot de
        # fond (4 lettres ou plus) soit RÉELLEMENT commun au message et au passage.
        try:
            _ancrage = str(get_setting('rag_ancrage_lexical', '1')) not in ('0', 'false', 'False')
        except Exception:
            _ancrage = True
        _mots_fond = set(m for m in _mots_utiles if len(m) >= 4)

        retenus = []
        for pp in passages:
            sc = pp.get('score', 0) or 0
            _hay = (pp.get('passage') or '').lower()
            _titre_bas = (pp.get('titre') or '').lower()
            if pp.get('mode') == 'keyword':
                # Mode mots-clés : recouvrement des mots UTILES (hors mots vides) dans le
                # passage — exige au moins 2 mots ET une couverture >= 60 % des mots utiles.
                _hits = sum(1 for m in _mots_utiles if m in _hay)
                if _hits >= 2 and _hits >= 0.6 * _n_mots:
                    retenus.append(pp)
            elif sc >= _seuil_sem:
                _communs = [m for m in _mots_fond if m in _hay or m in _titre_bas]
                if _ancrage and not _communs:
                    _msg_diag = (f"Document écarté de la réponse : « {pp.get('titre', '?')[:80]} » "
                                 f"— proche par le sens (score {sc:.2f}) mais aucun mot en commun.")
                    print(f"[HUB] 📄 {_msg_diag}")
                    try:
                        from core.database import add_diagnostic
                        add_diagnostic('base de connaissances', _msg_diag)
                    except Exception:
                        pass
                    continue
                retenus.append(pp)
        if not retenus:
            return '', []
        blocs, titres = [], []
        for pp in retenus:
            titre = pp.get('titre') or 'Document'
            src = pp.get('source') or ''
            entete = ('[' + titre + (' — ' + src + ']' if src else ']'))
            blocs.append(entete + '\n' + (pp.get('passage') or '').strip()[:1200])
            if titre not in titres:
                titres.append(titre)
        print(f"[HUB] 📄 Documents match -> {len(blocs)} passage(s) : "
              + ', '.join(f"{p.get('titre', '?')[:40]} ({p.get('mode', 'sem')} {p.get('score', 0):.2f})"
                          for p in retenus))
        return '\n\n'.join(blocs), titres
    except Exception as e:
        print(f"[HUB] Erreur match_documents : {e}")
        return '', []


def recall_bibliotheque(query: str, limit: int = 3) -> str:
    """Recall thématique bibliothèque — délégué à modules/bibliotheque.py."""
    from modules.bibliotheque import recall_bibliotheque as _rb
    return _rb(query, limit)


# ══════════════════════════════════════════
# TOOL CALLING — OUTILS EXPOSÉS AU LLM
# ══════════════════════════════════════════

NIMM_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_memory",
            "description": (
                "Cherche dans la mémoire personnelle de l'utilisateur. "
                "Utilise cet outil quand tu as besoin d'informations personnelles "
                "(domicile, famille, préférences, projets, métier, entourage…) "
                "qui ne sont pas présentes dans le contexte actuel. "
                "Ne l'utilise PAS pour des questions générales, factuelles, techniques ou historiques."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Le terme ou la question à rechercher dans la mémoire"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_bibliotheque",
            "description": (
                "Cherche dans les conversations archivées. "
                "Utilise cet outil si l'utilisateur fait référence à une discussion passée "
                "ou à un sujet traité dans une conversation précédente."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Le sujet ou thème à rechercher dans les archives"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_anecdotes",
            "description": (
                "Cherche dans les anecdotes — moments forts, drôles ou touchants mémorisés lors des conversations passées. "
                "Utilise cet outil si l'utilisateur évoque un souvenir partagé, un moment vécu ensemble, "
                "ou demande ce qu'on a vécu ensemble."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Le moment ou thème à rechercher dans les anecdotes"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": (
                "Effectue une recherche sur internet via Brave Search. "
                "Utilise cet outil UNIQUEMENT si l'information est datée par nature : "
                "actualité, météo, prix en cours, résultats sportifs, événements récents, "
                "taux de change, nouveautés, sorties récentes. "
                "NE PAS utiliser pour : analyser un document fourni dans le message, "
                "répondre à une question générale ou factuelle stable, "
                "faire des calculs, traduire, expliquer un concept. "
                "Si l'utilisateur te demande d'analyser un texte ou une offre qu'il a collé, "
                "n'appelle jamais cet outil."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Mots-clés de recherche concis (3-6 mots maximum)"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_code",
            "description": (
                "Génère et exécute du code Python pour réaliser une tâche précise. "
                "Utilise cet outil quand la réponse nécessite un CALCUL, une MANIPULATION DE DONNÉES, "
                "une CONVERSION, un TRAITEMENT DE FICHIER ou toute opération que le code ferait mieux que du texte. "
                "Exemples : calcul de budget, tri de liste, génération de tableau, calcul de dates, statistiques. "
                "NE PAS utiliser pour : recherche d'information, rappels de mémoire, questions générales. "
                "Le code Python s'exécute dans un répertoire de travail isolé. "
                "Si le code génère un fichier image, il sera ajouté automatiquement à la galerie. "
                "Si le code génère un fichier texte/CSV, son contenu sera inclus dans ta réponse."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Code Python complet à exécuter. N'utilise que la bibliothèque standard et les modules déjà installés (datetime, math, json, csv, os, re, collections…). Les fichiers de sortie doivent être écrits dans le répertoire courant."
                    },
                    "description": {
                        "type": "string",
                        "description": "Description courte de ce que fait le code (pour transparence vis-à-vis de l'utilisateur)"
                    }
                },
                "required": ["code"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": (
                "Recherche dans les DOCUMENTS que l'utilisateur a lui-même ingérés "
                "(articles, pages, PDF, fichiers) via l'enrichissement web. "
                "Utilise cet outil quand l'utilisateur fait référence à « mes documents », "
                "« les articles que je t'ai donnés », « ce que j'ai ajouté », ou pose une "
                "question dont la réponse se trouve probablement dans ces contenus. "
                "Retourne des passages pertinents avec leur source : cite la source dans ta réponse."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Mots-cles ou question pour retrouver les passages pertinents"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_carnet",
            "description": (
                "Recherche dans le CARNET DE BORD de ce fil de conversation -- la chronologie des "
                "sujets abordes plus tot, desormais hors de ta fenetre de contexte. "
                "Utilise cet outil quand tu as besoin de te raccrocher a quelque chose evoque "
                "precedemment dans CETTE conversation et que tu ne vois plus dans l'historique recent. "
                "Ne concerne que ce fil -- pas la memoire personnelle de l'utilisateur (pour ca, "
                "utiliser search_memory)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Mots-cles ou sujet pour retrouver les notes pertinentes du carnet"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_skill",
            "description": (
                "Recherche parmi les SKILLS de CoaNIMM -- des methodes deja validees par "
                "l'utilisateur et reutilisables (ex. preparer une image pour la decoupe par "
                "seuillage, quantifier une palette pour la broderie). Appelle cet outil AVANT "
                "de generer un script quand la tache ressemble a un process deja fait et "
                "approuve, afin de reutiliser la methode au lieu de repartir de zero."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "La consigne ou des mots-cles decrivant la tache, pour retrouver un skill pertinent"
                    }
                },
                "required": ["query"]
            }
        }
    },
    # ── Services libres (free_apis.py) ──
    {
        "type": "function",
        "function": {
            "name": "search_acceslibre",
            "description": (
                "Recherche l'accessibilite d'un lieu public (ERP : magasin, mairie, medecin, "
                "restaurant, musee...) via Acceslibre. Retourne : plain-pied, rampe, "
                "largeur de porte, interphone, parking PMR, bande de guidage, personnel forme. "
                "Utilise cet outil quand l'utilisateur demande si un lieu est accessible, "
                "adapte aux personnes handicapees, ou cherche un etablissement accessible."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name":     {"type": "string", "description": "Nom de l'etablissement (ex. Mairie de Lyon, Leclerc)"},
                    "city":     {"type": "string", "description": "Ville ou commune"},
                    "activity": {"type": "string", "description": "Type d'activite (ex. restaurant, medecin, pharmacie, mairie)"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_food_product",
            "description": (
                "Recherche les informations nutritionnelles d'un produit alimentaire "
                "par son nom ou son code-barres (EAN/UPC). "
                "Retourne : Nutri-Score, groupe NOVA, allergenes, ingredients, "
                "valeurs nutritionnelles pour 100 g (calories, graisses, glucides, proteines, sel). "
                "Utilise cet outil quand l'utilisateur pose une question sur un aliment, "
                "un produit de supermarche, ou veut connaitre la composition d'un produit."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Nom du produit (ex. Nutella, yaourt nature Danone) ou code-barres EAN (ex. 3017620422003)"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_recipe",
            "description": (
                "Recherche une recette de cuisine. "
                "Peut chercher par nom de plat, par ingredient principal, par categorie "
                "(Beef, Chicken, Seafood, Pasta, Dessert...) ou par cuisine (French, Italian, "
                "Japanese, Moroccan...). Peut aussi retourner une recette aleatoire. "
                "Retourne : ingredients, mesures, etapes de preparation detaillees."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query":      {"type": "string",  "description": "Nom du plat a rechercher (ex. poulet roti, tarte tatin, pasta carbonara)"},
                    "ingredient": {"type": "string",  "description": "Ingredient principal (ex. poulet, saumon, tomate)"},
                    "category":   {"type": "string",  "description": "Categorie : Beef, Chicken, Dessert, Lamb, Miscellaneous, Pasta, Pork, Seafood, Side, Starter, Vegan, Vegetarian, Breakfast, Goat"},
                    "area":       {"type": "string",  "description": "Cuisine : American, British, Canadian, Chinese, Dutch, Egyptian, French, Greek, Indian, Irish, Italian, Jamaican, Japanese, Kenyan, Malaysian, Mexican, Moroccan, Polish, Portuguese, Russian, Spanish, Thai, Tunisian, Turkish, Vietnamese"},
                    "random":     {"type": "boolean", "description": "True pour obtenir une recette aleatoire"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": (
                "Donne la meteo actuelle et les previsions sur 3 jours pour une ville. "
                "Utilise cet outil pour toute question de type : meteo, temps qu'il fait, "
                "temperature, pluie, neige, vent. Source : Open-Meteo + OpenStreetMap."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "Nom de la ville (ex. Paris, Lyon, Marseille, New York)"}
                },
                "required": ["city"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_jours_feries",
            "description": (
                "Retourne la liste des jours feries en France pour une annee donnee. "
                "Utilise cet outil quand l'utilisateur demande les jours feries, "
                "les fetes, les ponts, les jours chomés d'une annee."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "year":  {"type": "integer", "description": "Annee (defaut : annee courante)"},
                    "zone":  {"type": "string",  "description": "Zone geographique : metropole (defaut), alsace-moselle, guadeloupe, martinique, guyane, la-reunion, mayotte, saint-barthelemy, saint-martin, saint-pierre-et-miquelon, wallis-et-futuna, polynesie-francaise, nouvelle-caledonie"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_exchange_rate",
            "description": (
                "Donne les taux de change en temps reel (source : Banque Centrale Europeenne). "
                "Utilise cet outil pour convertir des devises ou connaitre le cours EUR/USD, "
                "EUR/GBP, EUR/CHF, EUR/JPY etc. "
                "NE PAS utiliser pour la bourse ou les cryptomonnaies."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "amount":        {"type": "number", "description": "Montant a convertir (defaut : 1)"},
                    "from_currency": {"type": "string", "description": "Devise source ISO 4217 (ex. EUR, USD, GBP)"},
                    "to_currencies": {"type": "string", "description": "Devise(s) cible(s) separees par virgule (ex. USD,GBP,CHF). Vide = toutes les devises."}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "geocode_address",
            "description": (
                "Geolocalise une adresse et retourne ses coordonnees GPS. "
                "Utilise cet outil quand l'utilisateur donne une adresse et demande "
                "ou elle se trouve, ses coordonnees, ou pour verifier une adresse. "
                "Priorite a la Base Adresse Nationale pour les adresses françaises."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "address": {"type": "string", "description": "Adresse complete ou partielle (rue, ville, code postal, pays)"}
                },
                "required": ["address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "extract_url_content",
            "description": (
                "Lit et extrait le contenu textuel complet d'une page web a partir de son URL. "
                "Utilise cet outil quand l'utilisateur partage un lien et demande de le lire, "
                "le resumer, ou analyser son contenu. "
                "Necessite la cle Tavily. Different de search_web : ici on lit une URL connue."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL complete de la page a lire (https://...)"}
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_video_transcript",
            "description": (
                "Lit le TEXTE (les sous-titres) d'une video a partir de son lien "
                "(YouTube et des centaines d'autres sites). Utilise cet outil quand "
                "l'utilisateur partage un lien de video et demande de la resumer, "
                "de la citer ou d'en retenir le propos. Beaucoup plus econome que "
                "describe_video, qui envoie l'image a Gemini : ici on ne lit que le "
                "texte, horodate, et aucune cle d'API n'est necessaire."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string",
                            "description": "Lien de la video (https://...)"},
                    "ranger": {"type": "boolean",
                               "description": ("true pour ranger les sous-titres dans "
                                               "la base de connaissances (permanent). "
                                               "Par defaut false : on lit sans ecrire.")}
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_book",
            "description": (
                "Recherche des informations sur un livre : titre, auteur, date de parution, "
                "ISBN, nombre de pages. Accepte un titre, un auteur, ou un code ISBN. "
                "Source : Open Library (base mondiale de livres en libre acces)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Titre du livre, nom d'auteur, ou ISBN (10 ou 13 chiffres)"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_country_info",
            "description": (
                "Donne des informations detaillees sur un pays : capitale, population, "
                "superficie, langues officielles, monnaie, region, fuseaux horaires. "
                "Utilise cet outil pour toute question factuelle sur un pays."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "country": {"type": "string", "description": "Nom du pays en francais ou en anglais (ex. France, Allemagne, Germany, Espagne)"}
                },
                "required": ["country"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_commune",
            "description": (
                "Recherche une commune, un departement ou une region française. "
                "Retourne : nom officiel, code commune, code postal, departement, population. "
                "Accepte un nom de commune, un code postal (5 chiffres) ou un nom de departement."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Nom de la commune, code postal (5 chiffres), ou nom du departement"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Crée un fichier à partir du contenu fourni et le sauvegarde dans l'espace de travail NIMM. "
                "Utilise cet outil quand l'utilisateur demande de générer, sauvegarder, créer ou exporter un fichier. "
                "Formats disponibles : txt, md, html, docx, pdf, epub, json, csv, daisy (texte seul), "
                "daisy_audio (texte + voix synthétisée), mp3. "
                "Après création, retourne l'URL de téléchargement du fichier."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Nom du fichier à créer (sans extension, ex: 'trajets_paris')"
                    },
                    "content": {
                        "type": "string",
                        "description": "Contenu complet du fichier (texte brut ou Markdown)"
                    },
                    "format": {
                        "type": "string",
                        "enum": ["txt", "md", "html", "docx", "pdf", "epub",
                                 "json", "csv", "daisy", "daisy_audio", "mp3"],
                        "description": "Format de sortie"
                    },
                    "title": {
                        "type": "string",
                        "description": "Titre du document (utilisé dans les métadonnées et en-tête)"
                    },
                    "lang": {
                        "type": "string",
                        "description": "Code langue ISO 639-1 (fr, en, es…). Défaut : fr"
                    },
                    "voice": {
                        "type": "string",
                        "description": "Voix edge-tts pour mp3/daisy_audio (ex: fr-FR-DeniseNeural). Optionnel."
                    }
                },
                "required": ["filename", "content", "format"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_wikipedia",
            "description": (
                "Recherche un article Wikipedia et retourne un résumé structuré. "
                "Préférer à search_web pour des questions encyclopédiques, biographies, "
                "définitions de concepts, histoire, sciences. "
                "Retourne le résumé, la description et l\'URL de l\'article."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Terme ou sujet à rechercher sur Wikipedia."
                    },
                    "lang": {
                        "type": "string",
                        "description": "Code langue Wikipedia (fr, en, es…). Défaut : fr.",
                        "default": "fr"
                    },
                    "sentences": {
                        "type": "integer",
                        "description": "Nombre de phrases du résumé (1-20). Défaut : 5.",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_wikidata",
            "description": (
                "Recherche une entité dans Wikidata et retourne ses propriétés structurées "
                "(type, pays, dates, profession…). "
                "Utile pour vérifier des faits précis, des dates, des relations entre entités. "
                "Complémentaire de search_wikipedia."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Nom ou description de l\'entité à rechercher."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_sirene",
            "description": (
                "Recherche une entreprise ou association dans l\'annuaire INSEE Sirene. "
                "Accepte un SIRET (14 chiffres), un SIREN (9 chiffres) ou un nom d\'entreprise. "
                "Retourne dénomination, adresse et code NAF. "
                "Nécessite une clé API INSEE configurée dans Paramètres > Services externes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "SIRET, SIREN ou nom d\'entreprise/association."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_annuaire",
            "description": (
                "Cherche un service public dans l'annuaire officiel de service-public.gouv.fr "
                "(mairie, préfecture, CAF, MDPH, tribunal, ministère…). Retourne adresse, "
                "téléphone, courriel, site et horaires. Sans clé."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Type d'organisme et commune, par exemple « mairie Montreuil »."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_europeana",
            "description": (
                "Cherche des œuvres, documents, images et enregistrements du patrimoine européen numérisé (Europeana). Nécessite une clé."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Mots recherchés."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "translate_deepl",
            "description": (
                "Traduit avec DeepL. À utiliser uniquement quand l'utilisateur demande DeepL : le texte est transmis à ce tiers."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "Texte à traduire, intégral."
                    },
                    "target_lang": {
                        "type": "string",
                        "description": "Langue cible : nom français ou code (EN-GB, PT-PT, DE…)."
                    },
                    "source_lang": {
                        "type": "string",
                        "description": "Langue d'origine, facultative."
                    }
                },
                "required": ["text", "target_lang"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_datagouv",
            "description": (
                "Recherche des jeux de données open data sur data.gouv.fr. "
                "Retourne titre, organisation, description courte et URL pour les 5 résultats les plus réutilisés. "
                "Utile pour trouver des données publiques françaises (statistiques, géographie, santé…)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Sujet ou mots-clés du jeu de données recherché."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "describe_image",
            "description": (
                "Télécharge une image depuis une URL et retourne une description accessible détaillée. "
                "Appeler quand l\'utilisateur donne une URL d\'image, demande de décrire une illustration, "
                "vérifier l\'accessibilité d\'une image ou générer un texte alternatif WCAG. "
                "Retourne une description textuelle précise utilisable comme attribut alt."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL publique de l\'image à décrire (jpg, png, webp, gif)."
                    },
                    "prompt": {
                        "type": "string",
                        "description": "Consigne de description (ex: \'texte alternatif WCAG\', \'décris l\'interface\', \'est-ce accessible ?\')."
                    }
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "proposer_seance",
            "description": (
                "Compose une séance de sport à faire à la maison, sans matériel de sport. "
                "Utilise cet outil DÈS QUE l'utilisateur demande une séance, un entraînement, "
                "des exercices, ou dit qu'il veut faire du sport. "
                "Renseigne UNIQUEMENT les critères qu'il a explicitement donnés : durée, type, "
                "zone du corps, niveau. Ce qu'il n'a pas dit reste vide — c'est le coach qui "
                "choisit. Ne devine jamais une durée ni une zone au hasard. "
                "L'outil rend la liste des exercices : présente-la en français, puis DEMANDE "
                "l'accord de l'utilisateur avant d'appeler valider_seance."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "duree_min": {
                        "type": "integer",
                        "description": "Durée souhaitée en minutes (5 à 60). Omettre si non précisée."
                    },
                    "types": {
                        "type": "array",
                        "items": {"type": "string",
                                  "enum": ["renforcement", "cardio", "souplesse"]},
                        "description": "Types demandés. Omettre si non précisé."
                    },
                    "zones": {
                        "type": "array",
                        "items": {"type": "string",
                                  "enum": ["haut_du_corps", "bas_du_corps",
                                           "abdos_gainage", "dos", "corps_entier"]},
                        "description": "Zones explicitement demandées. Omettre si non précisé."
                    },
                    "mots": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": ("Mots du corps cités par l'utilisateur : genou, dos, "
                                        "ventre, cuisse, bras, épaule, cheville, fessier… "
                                        "Omettre si aucun.")
                    },
                    "niveau": {
                        "type": "integer",
                        "description": "Difficulté demandée : 1 facile, 2 moyen, 3 difficile. Omettre si non précisée."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "valider_seance",
            "description": (
                "Affiche la carte de la séance proposée, avec son bouton « C'est parti ». "
                "N'appelle cet outil QU'APRÈS un accord explicite de l'utilisateur (« oui », "
                "« ok », « vas-y », « c'est parti »). Jamais dans le même tour que "
                "proposer_seance : l'utilisateur doit avoir VU la séance d'abord. "
                "Si aucune séance n'a été proposée dans ce fil, l'outil refuse — appelle "
                "alors proposer_seance."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }
]


# Perissabilite d'une information
_PERISSABILITE_JOURS = {'ephemere': 1, 'normale': 30, 'durable': 365, 'permanente': 0}

async def classify_perissabilite_jours(query: str, content: str = ""):
    """Estime la durée de validité de l'information répondant à `query`, via le LLM.
    Si `content` est fourni (extrait des résultats trouvés), il aide à trancher les
    cas où la requête seule est ambiguë. Retourne un nombre de jours (0 = permanent)
    ou None si indéterminé (le cache se rabat alors sur son heuristique)."""
    try:
        settings = load_settings()
        extrait = " ".join((content or "").split())
        if len(extrait) > 800:
            extrait = extrait[:800] + "…"
        prompt = (
            "Classe la DURÉE DE VALIDITÉ de l'information répondant à cette requête, "
            "en UN SEUL mot parmi : ephemere, normale, durable, permanente.\n"
            "- ephemere : quelques heures à un jour (météo, cours de bourse, score, actualité immédiate)\n"
            "- normale : quelques semaines (prix, classements, tendances)\n"
            "- durable : des mois à un an (faits récents, statistiques annuelles)\n"
            "- permanente : intemporel (définitions, histoire, concepts, science établie)\n"
            "Réponds UNIQUEMENT par un de ces quatre mots.\n\n"
            f"Requête : {query}\n"
            + (f"Extrait des résultats trouvés :\n{extrait}\n" if extrait else "")
        )
        reponse = await call_llm(
            messages    = [{'role': 'user', 'content': prompt}],
            provider    = settings.get('provider', ''),
            max_tokens  = 4,
            temperature = 0.0,
            api_keys    = settings.get('api_keys', {}),
            model       = settings.get('model'),
        )
        import unicodedata
        txt = "".join(c for c in unicodedata.normalize('NFD', (reponse or '').strip().lower())
                      if unicodedata.category(c) != 'Mn')
        mot = txt.split()[0] if txt.split() else ''
        return _PERISSABILITE_JOURS.get(mot)  # None si non reconnu
    except Exception as e:
        print(f"[WEBCACHE] Classification périssabilité impossible : {e}")
        return None


# Outils Fichiers vérifiés de CoaNIMM (couche tool-calling) — voir modules/coanimm_ops.py
from modules.coanimm_ops import (OPS_TOOLS as _COANIMM_OPS_TOOLS,
                                 OPS_NAMES as _COANIMM_OPS_NAMES,
                                 dispatch_op as _coanimm_dispatch_op,
                                 ASYNC_OPS_TOOLS as _COANIMM_ASYNC_TOOLS,
                                 ASYNC_OPS_NAMES as _COANIMM_ASYNC_NAMES,
                                 dispatch_async_op as _coanimm_dispatch_async_op)
# ── Outil de retenue : demander plutôt qu'agir sur une demande floue ──
# Outil TERMINAL. Quand le modèle l'appelle, la boucle agentique s'arrête et la
# question part telle quelle à l'utilisateur, sans repasser par le LLM. La
# DÉCISION de demander reste au modèle ; la FORME de la question, elle, ne dépend
# plus de lui — d'où un rendu identique quel que soit le fournisseur.
DEMANDER_PRECISION_TOOL = {
    "type": "function",
    "function": {
        "name": "demander_precision",
        "description": (
            "Pose UNE question de clarification à l'utilisateur et arrête-toi là, au lieu "
            "d'agir sur une demande ambiguë. À utiliser avant tout outil qui produit ou "
            "modifie quelque chose (run_code, write_file, opérations sur fichiers) lorsque "
            "la cible, le format attendu, ou le sens d'un mot de la demande reste ouvert. "
            "N'appelle PAS cet outil quand la demande est claire, ni pour les outils de "
            "simple consultation, ni dans une conversation ordinaire."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": (
                        "La question, en UNE seule phrase courte et fermée, en français. "
                        "Pas de préambule, pas d'excuses, aucune mise en forme."
                    )
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Facultatif : 2 à 4 réponses possibles, très courtes (quelques mots "
                        "chacune). Elles seront numérotées pour que l'utilisateur puisse "
                        "répondre par un simple chiffre."
                    )
                }
            },
            "required": ["question"]
        }
    }
}

# ── Relevé de décisions — voir modules/decisions.py ──
RELEVE_DECISIONS_TOOL = {
    "type": "function",
    "function": {
        "name": "relever_decisions",
        "description": (
            "Dépouille un compte rendu de réunion, ou des notes prises en séance, "
            "et en tire la liste des décisions, des actions (qui fait quoi, pour "
            "quand) et des points d'information. Produit un document à diffuser et "
            "laisse une note dans le carnet de la conversation. Chaque relevé est "
            "accompagné de l'extrait dont il provient ; ce qui n'est pas dit dans le "
            "texte est marqué « non précisé » plutôt que deviné. À appeler quand "
            "l'utilisateur demande un relevé de décisions, un compte rendu d'actions, "
            "« qui fait quoi » après une réunion, ou le dépouillement d'un CR."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "titre": {
                    "type": "string",
                    "description": ("Nom de la réunion ou de la séance, tel qu'il "
                                    "apparaîtra en tête du document. Ex : « Commission "
                                    "accessibilité du 5 septembre ».")
                },
                "texte": {
                    "type": "string",
                    "description": ("Le compte rendu, UNIQUEMENT s'il n'est pas déjà "
                                    "attaché à la conversation. Laisse ce paramètre "
                                    "vide quand un document est attaché au fil : il "
                                    "sera pris automatiquement, sans le recopier.")
                }
            },
            "required": ["titre"]
        }
    }
}

# ── Volet « travail institutionnel » — voir modules/reunion.py, avis.py, suivi_textes.py ──
# Mêmes règles que le relevé de décisions : rien n'est deviné, tout est cité, et
# les extraits sont VÉRIFIÉS contre les documents (modules/citations.py).
PREPARER_REUNION_TOOL = {
    "type": "function",
    "function": {
        "name": "preparer_reunion",
        "description": (
            "Prépare une réunion à partir des documents reçus (ordre du jour, projet de "
            "texte, note) : objet de la réunion, repères datés et chiffrés, synthèse, "
            "points de vigilance et questions à poser. Produit un document à diffuser et "
            "laisse une note dans le carnet de la conversation. Chaque élément cite "
            "l'extrait dont il vient, vérifié automatiquement. À appeler quand "
            "l'utilisateur veut préparer une réunion, une commission, une séance, ou "
            "savoir quoi dire ou demander à partir de documents reçus."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "titre": {"type": "string",
                          "description": "Nom de la réunion, tel qu'il apparaîtra en tête du document."},
                "documents": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": ("Noms de documents de la base de connaissances à prendre en compte, "
                                    "tels que l'utilisateur les désigne (un titre approchant suffit). "
                                    "Le document attaché à la conversation est pris automatiquement.")
                },
                "texte": {"type": "string",
                          "description": ("Texte collé ou notes de l'utilisateur, UNIQUEMENT s'ils "
                                          "ne sont ni attachés au fil ni dans la base.")},
                "contexte": {"type": "string",
                             "description": ("Ce que l'utilisateur attend de la réunion ou la "
                                             "position qu'il y défend, s'il l'a dit. Sert à choisir "
                                             "les points de vigilance, jamais de source.")}
            },
            "required": ["titre"]
        }
    }
}

REDIGER_AVIS_TOOL = {
    "type": "function",
    "function": {
        "name": "rediger_avis",
        "description": (
            "Aide à rédiger l'avis d'une instance consultative sur un texte réglementaire. "
            "mode « structurer » : monte un projet d'avis selon la trame (saisine, "
            "présentation, observations générales, observations article par article, "
            "demandes de modification, avis) à partir du texte examiné et des NOTES de "
            "l'utilisateur — les positions viennent uniquement de ses notes, le reste est "
            "marqué à compléter. mode « relire » : relecture critique de l'ARGUMENTATION "
            "d'un brouillon d'avis (pas de l'orthographe). Produit un document et une note "
            "de carnet. À appeler quand l'utilisateur demande de rédiger, structurer, "
            "préparer, relire ou critiquer un avis."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "titre": {"type": "string", "description": "Objet de l'avis, ex. « projet d'arrêté RPA »."},
                "mode": {"type": "string", "enum": ["structurer", "relire"],
                         "description": "structurer un projet à partir des notes, ou relire un brouillon."},
                "notes": {"type": "string",
                          "description": ("mode structurer : les notes de position de l'utilisateur, "
                                          "recopiées telles quelles. mode relire : le brouillon d'avis "
                                          "s'il a été collé dans la conversation.")},
                "brouillon_document": {"type": "string",
                                       "description": ("mode relire : nom du document de la base qui "
                                                       "contient le brouillon, s'il y est.")},
                "documents": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": ("Noms de documents de la base de connaissances à prendre en compte, "
                                    "tels que l'utilisateur les désigne (un titre approchant suffit). "
                                    "Le document attaché à la conversation est pris automatiquement.")
                }
            },
            "required": ["titre", "mode"]
        }
    }
}

SUIVRE_TEXTE_TOOL = {
    "type": "function",
    "function": {
        "name": "suivre_texte",
        "description": (
            "Suit un texte réglementaire dans le temps : conserve chaque version sous un "
            "nom et dit, article par article, ce qui a changé depuis la précédente "
            "(ajouts, suppressions, mots remplacés), par comparaison automatique exacte, "
            "puis une portée probable présentée comme une analyse. Peut aussi comparer "
            "deux versions sans rien conserver (paramètre comparer_avec), ou lister les "
            "versions conservées (sans texte ni document). À appeler quand l'utilisateur "
            "reçoit une nouvelle version d'un texte, demande ce qui a changé, ou veut "
            "comparer deux versions."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "nom": {"type": "string",
                        "description": ("Nom stable du texte suivi, le même d'une version à "
                                        "l'autre, ex. « arrêté RPA ».")},
                "document": {"type": "string",
                             "description": ("Nom du document de la base qui contient la NOUVELLE "
                                             "version. Sinon : document du fil, ou paramètre texte.")},
                "texte": {"type": "string",
                          "description": "La nouvelle version collée, uniquement si elle n'est pas attachée."},
                "comparer_avec": {"type": "string",
                                  "description": ("Nom d'un document de la base contenant l'ANCIENNE "
                                                  "version, pour comparer sans utiliser l'historique.")},
                "analyser": {"type": "boolean",
                             "description": "Ajouter la portée probable de chaque changement (oui par défaut)."}
            },
            "required": ["nom"]
        }
    }
}

# ── Mes appareils — voir modules/appareils.py ──
AJOUTER_APPAREIL_TOOL = {
    "type": "function",
    "function": {
        "name": "ajouter_appareil",
        "description": (
            "Archive le mode d'emploi d'un appareil de la maison (four, lave-linge, box, "
            "chaudière…) pour pouvoir l'interroger ensuite. Le PDF est conservé et découpé par "
            "page. Source : un PDF joint dans la conversation (référence « téléversement »), un "
            "lien vers le PDF, le chemin d'un PDF sur l'ordinateur, ou à défaut une recherche en ligne à partir de la marque et de la référence (le PDF "
            "trouvé n'est accepté que s'il mentionne bien la référence). À appeler quand "
            "l'utilisateur veut ajouter, ranger, enregistrer ou chercher la notice d'un appareil."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "nom": {"type": "string", "description": "Nom usuel de l'appareil, ex. « four », « lave-linge »."},
                "marque": {"type": "string", "description": "Marque, ex. « Bosch »."},
                "modele": {"type": "string", "description": "Référence du modèle telle qu'écrite sur l'appareil."},
                "piece": {"type": "string", "description": "Pièce de la maison, ex. « cuisine »."},
                "url": {"type": "string", "description": "Lien direct vers le PDF de la notice, si l'utilisateur le donne."},
                "chemin": {"type": "string", "description": "Chemin d'un fichier PDF sur l'ordinateur, si l'utilisateur le donne."},
                "televersement": {"type": "string",
                                  "description": ("PDF joint dans la conversation avec le trombone : la référence "
                                                  "notée « téléversement tXXXXXX » dans le message, ou « dernier ».")},
                "rechercher": {"type": "boolean",
                               "description": "Chercher la notice en ligne quand ni lien ni chemin ne sont donnés (oui par défaut)."}
            },
            "required": ["nom"]
        }
    }
}

INTERROGER_APPAREILS_TOOL = {
    "type": "function",
    "function": {
        "name": "interroger_appareils",
        "description": (
            "Répond à une question pratique sur un appareil de la maison à partir de SES modes "
            "d'emploi archivés : réglage, programme, voyant, panne, entretien. La réponse cite "
            "les pages. Peut DÉCRIRE les schémas, figures, voyants et symboles des pages "
            "concernées (lecture visuelle), ou une page précise par son numéro. À appeler dès "
            "que l'utilisateur pose une question sur un de ses appareils, ou demande qu'on lui "
            "décrive un schéma ou une page d'une notice."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "La question, telle que l'utilisateur la pose."},
                "appareil": {"type": "string",
                             "description": "L'appareil concerné s'il est nommé (« le four », « Bosch », « cuisine »)."},
                "pages": {"type": "array", "items": {"type": "integer"},
                          "description": "Numéros de pages à décrire, si l'utilisateur en demande."},
                "decrire_schemas": {"type": "boolean",
                                    "description": "Décrire les schémas des pages trouvées (sinon automatique si la question porte sur une figure, un voyant, un emplacement)."}
            },
            "required": ["question"]
        }
    }
}

GERER_APPAREILS_TOOL = {
    "type": "function",
    "function": {
        "name": "gerer_appareils",
        "description": (
            "Liste les appareils dont le mode d'emploi est archivé, ou en retire un. À appeler "
            "quand l'utilisateur demande quels modes d'emploi il a, ou veut en supprimer un."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["lister", "retirer"], "description": "lister ou retirer."},
                "appareil": {"type": "string", "description": "Pour retirer : l'appareil concerné."}
            },
            "required": ["action"]
        }
    }
}

NIMM_TOOLS = (NIMM_TOOLS + [DEMANDER_PRECISION_TOOL, RELEVE_DECISIONS_TOOL,
                            PREPARER_REUNION_TOOL, REDIGER_AVIS_TOOL, SUIVRE_TEXTE_TOOL,
                            AJOUTER_APPAREIL_TOOL, INTERROGER_APPAREILS_TOOL, GERER_APPAREILS_TOOL]
              + _COANIMM_OPS_TOOLS + _COANIMM_ASYNC_TOOLS)


async def _check_moderation(text: str, api_keys: dict) -> dict:
    """
    Appelle l'API de moderation Mistral sur le texte.
    Retourne {'blocked': bool, 'categories': dict, 'violated': list}
    """
    import json as _j, httpx as _hx
    _mkey = (api_keys.get('mistral') or '').strip()
    if not _mkey:
        return {'blocked': False, 'categories': {}, 'violated': []}
    try:
        async with _hx.AsyncClient(timeout=10) as _c:
            _r = await _c.post(
                'https://api.mistral.ai/v1/moderations',
                headers={'Authorization': f'Bearer {_mkey}', 'Content-Type': 'application/json'},
                json={'model': 'mistral-moderation-latest', 'inputs': [text]}
            )
            _r.raise_for_status()
            _data = _r.json()
        _result = (_data.get('results') or [{}])[0]
        _cats = _result.get('category_scores', {})
        _violated = [k for k, v in _result.get('categories', {}).items() if v]
        return {'blocked': bool(_violated), 'categories': _cats, 'violated': _violated}
    except Exception as _e:
        print(f'[HUB] Moderation check failed: {_e}')
        return {'blocked': False, 'categories': {}, 'violated': []}

def _choisir_recherche_web(provider: str, api_keys: dict) -> tuple:
    """Quel moteur de recherche web utiliser, et pourquoi ? → (mode, explication).

    Le bouton « recherche web » se calait sur le MODÈLE ACTIF et ignorait le
    réglage : choisir « Claude » puis discuter avec Gemini donnait l'ancrage
    Google, sans le dire. Le réglage explicite prime désormais.

    Nuance réelle : l'ancrage Google de Gemini et l'outil natif de Mistral en
    mode conversation sont ATTACHÉS à l'appel de chat — ils n'existent que si ce
    fournisseur est celui qui répond. Brave/Tavily, la recherche Mistral et celle
    de Claude sont des appels séparés : elles marchent avec n'importe quel modèle.
    """
    provider = (provider or '').lower()
    try:
        routage = _load_provider_routing().get('web_search', {})
        choisi = routage.get('provider', '') if isinstance(routage, dict) else ''
    except Exception:
        choisi = ''
    cles = api_keys or {}

    if choisi == 'anthropic':
        if (cles.get('anthropic') or '').strip():
            return 'anthropic', 'recherche Claude (sources citées)'
        return 'brave', "clé Anthropic absente — repli sur Brave/Tavily"
    if choisi == 'mistral':
        if (cles.get('mistral') or '').strip():
            # Si Mistral répond déjà, autant utiliser son outil natif (un seul appel).
            return ('mistral_natif' if provider == 'mistral' else 'mistral'), 'recherche Mistral'
        return 'brave', "clé Mistral absente — repli sur Brave/Tavily"
    if choisi == 'gemini':
        if provider == 'gemini' and (cles.get('gemini') or '').strip():
            return 'gemini_natif', 'ancrage Google (Gemini)'
        return 'brave', "l'ancrage Google exige que Gemini soit le modèle actif — repli sur Brave/Tavily"
    if choisi == 'exa':
        if (cles.get('exa') or '').strip():
            # Appel séparé, comme Claude et Mistral : valable avec n'importe quel modèle.
            return 'exa', 'recherche par le sens (Exa)'
        return 'brave', "clé Exa absente — repli sur Brave/Tavily"
    return 'brave', 'Brave/Tavily'


async def _search_via_exa(query: str, api_keys: dict) -> str:
    """Recherche par le SENS pour la conversation.

    Brave et Tavily cherchent des mots ; Exa cherche des documents proches de
    l'idée exprimée. Sur une question formulée en toutes lettres — ce qui est
    la norme en conversation — c'est souvent plus juste. On demande à Exa de
    résumer chaque résultat par rapport à LA question : ce qui remonte au
    modèle est déjà une réponse, pas un début de page.
    """
    import asyncio as _aio, functools as _ft
    from modules.veille import exa_search
    resultats, erreur = await _aio.get_event_loop().run_in_executor(
        None, _ft.partial(exa_search, query, 6, None, None, '', api_keys, True))
    if erreur:
        raise RuntimeError(erreur)
    if not resultats:
        return ''
    blocs = []
    for r in resultats:
        entete = r['titre'] + (f" ({r['date']})" if r.get('date') else '')
        blocs.append(f"[{entete}]\n{r['url']}\n{(r.get('extrait') or '').strip()[:1200]}")
    # Mêmes citations que pour Claude : le frontend sait déjà les afficher.
    import json as _js
    citations = [{'title': r['titre'], 'url': r['url']} for r in resultats]
    return ('\n\n'.join(blocs) + '\n[NIMM_CITATIONS]' + _js.dumps(citations, ensure_ascii=False))


async def _search_via_anthropic(query: str, api_keys: dict) -> str:
    """Recherche web via l'outil serveur natif d'Anthropic.

    Anthropic exécute lui-même les recherches et cite ses sources. Les citations
    sont ré-encodées au format `[NIMM_CITATIONS]` de la voie Mistral, ce qui permet
    de réutiliser telle quelle la plomberie SSE et l'affichage accessible.
    """
    import httpx as _httpx
    _akey = (api_keys.get('anthropic') or '').strip()
    if not _akey:
        raise ValueError("Clé API Anthropic manquante pour la recherche web.")
    from core.engine import _PROVIDER_DEFAULT_MODEL
    _payload = {
        'model': _PROVIDER_DEFAULT_MODEL['anthropic'],
        'max_tokens': 2048,
        'messages': [{'role': 'user', 'content': query}],
        'tools': [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': 5}],
    }
    async with _httpx.AsyncClient(timeout=60) as _c:
        _r = await _c.post(
            'https://api.anthropic.com/v1/messages',
            headers={'x-api-key': _akey, 'anthropic-version': '2023-06-01',
                     'content-type': 'application/json'},
            json=_payload)
        _r.raise_for_status()
        _data = _r.json()

    _texte, _cits, _vus = [], [], set()
    for _b in _data.get('content', []):
        if _b.get('type') != 'text':
            continue
        _texte.append(_b.get('text', ''))
        for _c2 in (_b.get('citations') or []):
            _url = _c2.get('url', '')
            if _url and _url not in _vus:
                _vus.add(_url)
                _cits.append({'url': _url, 'title': _c2.get('title') or _url,
                              'snippet': (_c2.get('cited_text') or '')[:200]})
    try:
        from core.engine import _log, _anthropic_billable_input
        _u = _data.get('usage', {})
        _log('anthropic', _payload['model'], _anthropic_billable_input(_u),
             _u.get('output_tokens', 0), 'websearch')
        _nb = (_u.get('server_tool_use') or {}).get('web_search_requests', 0)
        if _nb:
            print(f"[HUB] Recherche web Anthropic : {_nb} requete(s) serveur facturee(s).")
    except Exception:
        pass

    _content = '\n'.join(t for t in _texte if t).strip()
    if _cits:
        import json as _jc
        _content += f'\n\n[NIMM_CITATIONS]{_jc.dumps(_cits, ensure_ascii=False)}'
    return _content or '[Aucun resultat]'


async def _search_via_mistral(query: str, api_keys: dict) -> str:
    """
    Recherche web via l'outil natif Mistral web_search.
    Retourne le texte de la reponse + citations formatees.
    """
    import httpx as _httpx
    import json as _json
    _mkey = (api_keys.get('mistral') or '').strip()
    if not _mkey:
        raise ValueError('Cle API Mistral manquante pour la recherche web.')
    _payload = {
        'model': 'mistral-small-latest',
        'messages': [{'role': 'user', 'content': query}],
        'tools': [{'type': 'web_search'}],
        'max_tokens': 1024,
    }
    async with _httpx.AsyncClient(timeout=30) as _c:
        _r = await _c.post(
            'https://api.mistral.ai/v1/chat/completions',
            headers={'Authorization': f'Bearer {_mkey}', 'Content-Type': 'application/json'},
            json=_payload
        )
        _r.raise_for_status()
        _data = _r.json()
    _content = _data['choices'][0]['message'].get('content') or ''
    _cits = (_data.get('citations')
             or _data['choices'][0].get('message', {}).get('citations') or [])
    # Encoder les citations en JSON en fin de resultat pour que hub.py
    # puisse les extraire et les emettre en SSE independamment du LLM principal
    if _cits:
        import json as _jc
        _content += f'\n\n[NIMM_CITATIONS]{_jc.dumps(_cits, ensure_ascii=False)}'
    return _content or '[Aucun resultat]'


# ══════════════════════════════════════════
# MODE VIBE — Mistral natif (/v1/conversations, sans état)
# ══════════════════════════════════════════

# Outils natifs Mistral activés en mode Vibe. Le modèle décide seul de les
# utiliser ou non (tool_choice auto côté Conversations API).
VIBE_TOOLS = [
    {'type': 'web_search'},
    {'type': 'code_interpreter'},
    {'type': 'image_generation'},
]

_VIBE_INSTRUCTIONS = (
    "Tu es Vibe, l'assistant Mistral natif intégré à NIMM. Réponds en français, "
    "de façon claire, structurée et concise. Tu disposes des outils natifs : "
    "web_search (informations à jour — cite tes sources), code_interpreter "
    "(exécution de code Python : calculs, analyses, fichiers, graphiques) et "
    "image_generation (création d'images). Utilise-les quand c'est pertinent, "
    "sans demander la permission. L'utilisateur lit tes réponses avec un lecteur "
    "d'écran et un afficheur braille : présente le code dans des blocs markdown, "
    "décris textuellement tout résultat visuel ou graphique, et garde une "
    "structure linéaire simple (pas de tableaux complexes)."
)

_VIBE_TOOL_LABELS = {
    'web_search':         '🌐 Recherche web',
    'web_search_premium': '🌐 Recherche web',
    'code_interpreter':   '💻 Exécution de code',
    'image_generation':   "🎨 Génération d'image",
}


def _vibe_files_dir(thread_id: str) -> str:
    """Dossier local des fichiers produits par Vibe pour un fil. Créé au besoin."""
    import os as _os
    _safe = re.sub(r'[^A-Za-z0-9_-]', '_', str(thread_id or 'sans_fil'))[:64]
    _base = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                          'data', 'vibe_files', _safe)
    _os.makedirs(_base, exist_ok=True)
    return _base


async def _vibe_download_file(file_id: str, api_key: str) -> bytes:
    """Télécharge un fichier généré (image, CSV…) depuis l'API Files Mistral."""
    import httpx as _hx
    async with _hx.AsyncClient(timeout=60, follow_redirects=True) as _c:
        _r = await _c.get(
            f'https://api.mistral.ai/v1/files/{file_id}/content',
            headers={'Authorization': f'Bearer {api_key}'},
        )
        _r.raise_for_status()
        return _r.content


async def _vibe_describe_image(image_bytes: bytes, mime: str, settings: dict) -> str:
    """Description accessible (alt WCAG) d'une image générée — routage vision NIMM."""
    import base64 as _b64
    try:
        from core.engine import call_vision
        _prov = settings.get('provider_routing', {}).get('vision', 'gemini')
        _pm = None
        if _prov == 'mistral':
            _pm = get_setting('pixtral_model', 'pixtral-12b-2409')
        _desc = await call_vision(
            _b64.b64encode(image_bytes).decode('ascii'), mime,
            "Décris cette image de façon précise et concise, comme un texte "
            "alternatif accessible (attribut alt WCAG), en français.",
            _prov, settings.get('api_keys', {}), vision_model=_pm,
        )
        return (_desc or '').strip()
    except Exception as _e:
        print(f'[HUB] 🤖 Vibe : description image échouée : {_e}')
        return ''


async def _vibe_signed_url(file_id: str, api_key: str, expiry: int = 1) -> str:
    """URL signee temporaire d'un fichier Mistral (pour l'attacher a une conversation Vibe)."""
    if not file_id:
        return ''
    import httpx as _hx
    try:
        async with _hx.AsyncClient(timeout=30) as _c:
            _r = await _c.get(
                f'https://api.mistral.ai/v1/files/{file_id}/url?expiry={expiry}',
                headers={'Authorization': f'Bearer {api_key}'},
            )
            if _r.status_code == 200:
                return _r.json().get('url', '') or ''
    except Exception as _e:
        print(f'[HUB] Vibe : URL signee echouee ({file_id}) : {_e}')
    return ''


async def _vibe_ocr_text(signed_url: str, api_key: str) -> str:
    """Repli : extrait le texte d'un document via l'OCR Mistral depuis son URL signee."""
    if not signed_url:
        return ''
    import httpx as _hx
    _low = signed_url.lower()
    _is_img = any(e in _low for e in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tiff', '.tif'))
    _dt = 'image_url' if _is_img else 'document_url'
    _payload = {'model': 'mistral-ocr-latest', 'document': {'type': _dt, _dt: signed_url}}
    try:
        async with _hx.AsyncClient(timeout=120) as _c:
            _r = await _c.post(
                'https://api.mistral.ai/v1/ocr',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json=_payload,
            )
            if _r.status_code == 200:
                _pages = _r.json().get('pages', []) or []
                return "\n\n".join((p.get('markdown') or p.get('text') or '') for p in _pages).strip()
    except Exception as _e:
        print(f'[HUB] Vibe : OCR repli echoue : {_e}')
    return ''


async def _vibe_stream(thread_id: str, user_message: str, settings: dict, images: list = None, documents: list = None, _skip_user_save: bool = False, _ocr_augment: str = ''):
    """
    Tour de chat en mode Vibe : appel direct de l'API Conversations Mistral
    (/v1/conversations) en mode SANS ÉTAT — l'historique reste local (NIMM),
    store=false garantit qu'aucune conversation n'est conservée chez Mistral.
    Outils natifs : web_search, code_interpreter, image_generation.
    Émet le même protocole SSE que process_message_stream.
    """
    import httpx as _hx
    import json as _j
    import base64 as _b64

    _mkey = (settings.get('api_keys', {}).get('mistral') or '').strip()
    _model = (settings.get('model') or '').strip() or 'mistral-medium-latest'

    # Historique local -> inputs (le fil complet est renvoye a chaque tour)
    _history = _get_llm_history(thread_id, limit=40)
    _inputs = [
        {'role': m['role'], 'content': m['content']}
        for m in _sanitize_history([{'role': m['role'], 'content': m['content']} for m in _history])
        if m.get('role') in ('user', 'assistant')
    ]
    if _ocr_augment:
        # Repli OCR : le dernier tour user (deja dans l'historique) recoit le texte augmente
        if _inputs and _inputs[-1].get('role') == 'user':
            _inputs[-1]['content'] = _ocr_augment
        else:
            _inputs.append({'role': 'user', 'content': _ocr_augment})
    else:
        _doc_signed = []
        for _doc in (documents or []):
            _su = await _vibe_signed_url((_doc or {}).get('file_id', ''), _mkey)
            if _su:
                _doc_signed.append(_su)
        if images or _doc_signed:
            _content = [{'type': 'text', 'text': user_message}]
            for _im in (images or []):
                _content.append({
                    'type': 'image_url',
                    'image_url': f"data:{_im.get('media_type', 'image/jpeg')};base64,{_im.get('data', '')}",
                })
            for _su in _doc_signed:
                _content.append({'type': 'document_url', 'document_url': _su})
            _inputs.append({'role': 'user', 'content': _content})
        else:
            _inputs.append({'role': 'user', 'content': user_message})

    # Sauvegarde du message utilisateur avant le stream (résistance aux interruptions)
    if not _skip_user_save:
        _add_msg(thread_id, 'user', user_message)

    _payload = {
        'model':    _model,
        'inputs':   _inputs,
        'instructions': _VIBE_INSTRUCTIONS,
        'tools':    list(VIBE_TOOLS),
        'completion_args': {
            'temperature': settings.get('temperature', 0.7),
            'max_tokens':  settings.get('max_tokens', 2048),
        },
        'store':  False,
        'stream': True,
    }

    full_text = ''
    citations = []          # [{'title','url','source'}]
    files_meta = []         # [{'file_id','file_name','file_type','tool'}]
    _usage = None

    def _esc(txt: str) -> str:
        return txt.replace('\r', '').replace('\n', '\\n')

    def _eat_chunk(_ck):
        """Traite un chunk de contenu (text / tool_reference / tool_file). Retourne le texte à émettre."""
        nonlocal citations, files_meta
        if isinstance(_ck, str):
            return _ck
        if not isinstance(_ck, dict):
            return ''
        _ct = _ck.get('type', 'text')
        if _ct == 'text':
            return _ck.get('text', '') or ''
        if _ct == 'tool_reference':
            _url = _ck.get('url', '')
            if _url and not any(c.get('url') == _url for c in citations):
                citations.append({
                    'title':  _ck.get('title', '') or _url,
                    'url':    _url,
                    'source': _ck.get('source', ''),
                })
            return ''
        if _ct == 'tool_file':
            files_meta.append({
                'file_id':   _ck.get('file_id', ''),
                'file_name': _ck.get('file_name', '') or 'fichier',
                'file_type': (_ck.get('file_type', '') or '').lower(),
                'tool':      _ck.get('tool', ''),
            })
            return ''
        return ''

    try:
        async with _hx.AsyncClient(timeout=180) as _c:
            async with _c.stream(
                'POST', 'https://api.mistral.ai/v1/conversations',
                headers={
                    'Authorization': f'Bearer {_mkey}',
                    'Content-Type':  'application/json',
                    'Accept':        'text/event-stream',
                },
                json=_payload,
            ) as _r:
                if _r.status_code != 200:
                    _body = (await _r.aread()).decode(errors='replace')[:300]
                    raise RuntimeError(f'Erreur Mistral Conversations (HTTP {_r.status_code}) : {_body}')

                async for _line in _r.aiter_lines():
                    if not _line or not _line.startswith('data:'):
                        continue
                    _data = _line[5:].strip()
                    if not _data or _data == '[DONE]':
                        continue
                    try:
                        _obj = _j.loads(_data)
                    except Exception:
                        continue
                    _t = _obj.get('type', '')

                    if _t == 'message.output.delta':
                        _content = _obj.get('content')
                        _pieces = _content if isinstance(_content, list) else [_content]
                        for _p in _pieces:
                            _txt = _eat_chunk(_p)
                            if _txt:
                                full_text += _txt
                                yield f"data: {_esc(_txt)}\n\n"

                    elif _t.startswith('tool.execution') and _t.endswith('started'):
                        _tname = _obj.get('name', '')
                        _lbl = _VIBE_TOOL_LABELS.get(_tname, _tname or 'Outil')
                        yield f"data: [VIBE_TOOL]{_j.dumps({'tool': _tname, 'label': _lbl}, ensure_ascii=False)}\n\n"
                        print(f'[HUB] 🤖 Vibe outil : {_tname}')

                    elif _t == 'conversation.response.done':
                        _u = _obj.get('usage') or {}
                        _usage = {
                            'tokens_in':  _u.get('prompt_tokens', 0) or 0,
                            'tokens_out': _u.get('completion_tokens', 0) or 0,
                        }

                    elif _t in ('conversation.response.error', 'error'):
                        raise RuntimeError(_obj.get('message', 'Erreur Mistral Conversations'))

    except Exception as _e:
        print(f'[HUB] Erreur Vibe stream : {_e}')
        # Repli : document(s) attache(s) via document_url refuse/echoue -> OCR texte, 1 essai
        if documents and not _ocr_augment and not full_text:
            _ocr_parts = []
            for _doc in documents:
                _su = await _vibe_signed_url((_doc or {}).get('file_id', ''), _mkey)
                _t = await _vibe_ocr_text(_su, _mkey) if _su else ''
                if _t:
                    _ocr_parts.append(_t)
            _aug = user_message
            if _ocr_parts:
                _aug = user_message + "\n\n[Contenu des documents joints]\n\n" + "\n\n---\n\n".join(_ocr_parts)
            print('[HUB] Vibe : repli OCR texte pour le(s) document(s).')
            async for _ev in _vibe_stream(thread_id, user_message, settings, images=None, documents=None, _skip_user_save=True, _ocr_augment=_aug):
                yield _ev
            return
        if full_text:
            _add_msg(thread_id, 'assistant', full_text + '\n\n[Réponse interrompue]')
        else:
            _add_msg(thread_id, 'assistant', f'[Erreur Vibe : {_e}]')
        yield f"data: [ERREUR: {str(_e)}]\n\n"
        return

    # ── Fichiers générés (images et autres) ──
    _IMG_EXTS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
    for _fm in files_meta:
        if not _fm['file_id']:
            continue
        try:
            _raw = await _vibe_download_file(_fm['file_id'], _mkey)
        except Exception as _fe:
            print(f"[HUB] 🤖 Vibe : téléchargement fichier {_fm['file_id']} échoué : {_fe}")
            continue
        _ext = _fm['file_type'] or _fm['file_name'].rsplit('.', 1)[-1].lower()
        if _ext in _IMG_EXTS:
            _mime = f"image/{'jpeg' if _ext in ('jpg', 'jpeg') else _ext}"
            _desc = await _vibe_describe_image(_raw, _mime, settings) or 'Image générée par Vibe'
            _img_payload = _j.dumps({
                'b64':            _b64.b64encode(_raw).decode('ascii'),
                'prompt':         _desc,
                'revised_prompt': _desc,
            }, ensure_ascii=False)
            yield f"data: [IMAGE_GEN]{_img_payload}\n\n"
            _img_note = f"\n\n🎨 Image générée — description : {_desc}"
            full_text += _img_note
            yield f"data: {_esc(_img_note)}\n\n"
        else:
            import os as _os
            _safe_name = _os.path.basename(_fm['file_name']) or f"vibe_{_fm['file_id'][:8]}.{_ext or 'bin'}"
            _dest = _os.path.join(_vibe_files_dir(thread_id), _safe_name)
            try:
                with open(_dest, 'wb') as _fh:
                    _fh.write(_raw)
                from urllib.parse import quote as _q
                _link = f"/api/vibe/files/{_q(_safe_name)}?thread_id={_q(str(thread_id))}"
                _note = f"\n\n📎 Fichier généré : [{_safe_name}]({_link})"
                full_text += _note
                yield f"data: {_esc(_note)}\n\n"
            except Exception as _we:
                print(f'[HUB] 🤖 Vibe : sauvegarde fichier échouée : {_we}')

    # ── Citations web ──
    if citations:
        yield f"data: [CITATIONS]{_j.dumps(citations, ensure_ascii=False)}\n\n"

    # ── Persistance (respecte le mode fantôme via _add_msg) ──
    _add_msg(thread_id, 'assistant', full_text.strip() or '[Réponse vide]')

    # ── Usage / coût ──
    if _usage:
        try:
            import core.database as _db_u
            _rates = _db_u.get_conn().execute(
                'SELECT rate_in, rate_out FROM cost_wallets WHERE provider = ?',
                ('mistral',)
            ).fetchone()
            _cost_eur = 0.0
            if _rates:
                _cost_eur = (_usage['tokens_in'] * _rates[0] +
                             _usage['tokens_out'] * _rates[1]) / 1_000_000 * 0.92
            update_last_message_usage(thread_id, _usage['tokens_in'],
                                      _usage['tokens_out'], round(_cost_eur, 6))
            yield f"data: [USAGE]{_j.dumps({'tokens_in': _usage['tokens_in'], 'tokens_out': _usage['tokens_out'], 'cost_eur': round(_cost_eur, 6), 'estimated': False}, ensure_ascii=False)}\n\n"
        except Exception as _eu:
            print(f'[HUB] Erreur stockage usage Vibe : {_eu}')

    yield 'data: [META]{"dominant": "neutre", "radar": "🤖"}\n\n'
    yield 'data: [DONE]\n\n'


def _outils_exigeant_query() -> set:
    """Les outils dont le paramètre principal s'appelle vraiment `query`."""
    noms = set()
    for t in NIMM_TOOLS:
        f = (t or {}).get('function') or {}
        props = ((f.get('parameters') or {}).get('properties') or {})
        if 'query' in props and f.get('name'):
            noms.add(f['name'])
    return noms


_OUTILS_A_QUERY = _outils_exigeant_query()


def _formater_demande_precision(args: dict) -> str:
    """
    Met en forme la question posée par demander_precision().

    Texte brut, court, sans balise ni symbole de mise en forme : la réponse est
    lue par un lecteur d'écran et sur une plage braille. Les options éventuelles
    sont numérotées pour qu'un chiffre suffise à répondre.
    """
    question = str((args or {}).get('question') or '').strip()
    if not question:
        return ("Précision nécessaire : peux-tu redire ta demande en précisant sur "
                "quoi je dois travailler ?")
    if not question.endswith(('?', '!', '.')):
        question += ' ?'

    lignes = ["Précision nécessaire avant d'agir.", '', question]

    options = (args or {}).get('options') or []
    if isinstance(options, str):
        options = [options]
    options = [str(o).strip() for o in options if str(o).strip()][:4]
    if options:
        lignes.append('')
        for i, opt in enumerate(options, 1):
            lignes.append('%d. %s' % (i, opt))
        lignes.append('')
        lignes.append('Réponds par le numéro, ou en une phrase si aucune ne convient.')
    return chr(10).join(lignes)



# ══════════════════════════════════════════
# VOLET « TRAVAIL INSTITUTIONNEL » — réunion, avis, suivi de texte
# ══════════════════════════════════════════

def _livrable_institutionnel(thread_id: str, prefixe: str, titre_doc: str, md: str) -> tuple:
    """Écrit le document à diffuser (docx à vrais titres) ; rend (nom, url).

    Même mécanique que relever_decisions : file_writer lit le markdown, la route
    /api/coanimm/files sert le téléchargement.
    """
    from modules.coanimm import _workspace_dir
    from modules.file_writer import write_file as _wf, SUPPORTED_FORMATS
    import os as _os_li, re as _re_li
    workdir = _workspace_dir(thread_id)
    _os_li.makedirs(workdir, exist_ok=True)
    safe = _re_li.sub(r'[^\w\-]', '_', prefixe + '_' + titre_doc)[:60]
    chemin = _os_li.path.join(workdir, safe + SUPPORTED_FORMATS.get('docx', '.docx'))
    vrai = _wf(md, 'docx', chemin, titre_doc, 'fr', '')
    base = _os_li.path.basename(vrai)
    return base, '/api/coanimm/files/%s?thread_id=%s' % (base, thread_id)


def _note_carnet_si_permise(thread_id: str, note: str) -> bool:
    """Note de carnet, SAUF en fil fantôme : la case promet « aucune note de carnet »."""
    if _is_ghost_thread(thread_id):
        return False
    try:
        add_carnet_note(thread_id, count_carnet_notes(thread_id) + 1, note, 0)
        return True
    except Exception as _ec:
        print('[HUB] Note de carnet non écrite : %s' % _ec)
        return False


def _documents_arg(args: dict) -> list:
    v = args.get('documents') or []
    if isinstance(v, str):
        v = [x.strip() for x in v.split(',')]
    return [str(x).strip() for x in v if str(x).strip()]


def _aide_sources() -> str:
    from modules.citations import documents_disponibles
    dispo = documents_disponibles()
    aide = ("Attache le document à la conversation, colle le texte, ou nomme un document "
            "de la base de connaissances.")
    if dispo:
        aide += ' Documents présents dans la base : ' + ' ; '.join(dispo[:15]) + '.'
    return aide


async def _outil_institutionnel(name: str, args: dict, thread_id: str) -> str:
    from modules.citations import rassembler_sources, trouver_document_base
    reglages = load_settings(thread_id)

    if name == 'preparer_reunion':
        from modules import reunion as R
        titre = (args.get('titre') or 'réunion').strip()
        sources, avert = rassembler_sources(thread_id, _documents_arg(args), args.get('texte') or '')
        if not sources:
            return '[Aucun document pour préparer cette réunion. ' + _aide_sources() + ']'
        prep, err = await R.preparer(sources, reglages, (args.get('contexte') or '').strip())
        if err:
            return '[%s]' % err
        md = R.rendre_markdown(titre, prep, sources, avert)
        base, url = _livrable_institutionnel(thread_id, 'reunion', 'Préparation — ' + titre, md)
        carnet = _note_carnet_si_permise(thread_id, R.rendre_note_carnet(titre, prep))
        lignes = ['Préparation établie : %d point(s) de vigilance, %d question(s), %d repère(s).'
                  % (len(prep['vigilance']), len(prep['questions']), len(prep['reperes']))]
        lignes += ['Avertissement : ' + a for a in avert]
        non_verif = sum(1 for k in ('reperes', 'synthese', 'vigilance', 'questions')
                        for e in prep[k] if e.get('citation') and not e.get('verifiee', True))
        if non_verif:
            lignes.append('%d extrait(s) non retrouvé(s) dans les documents : signalés dans le '
                          'document, à vérifier.' % non_verif)
        lignes += ['Questions proposées :'] + ['- ' + e['question'] for e in prep['questions']]
        lignes.append('Document : [%s](%s)' % (base, url))
        if carnet:
            lignes.append('Une note a été ajoutée au carnet de cette conversation.')
        print('[HUB] 🗂️ preparer_reunion(%r) → %d source(s)' % (titre, len(sources)))
        return chr(10).join(lignes)

    if name == 'rediger_avis':
        from modules import avis as A
        titre = (args.get('titre') or 'avis').strip()
        mode = (args.get('mode') or 'structurer').strip().lower()
        notes = (args.get('notes') or '').strip()
        if mode == 'relire':
            brouillon, origine = notes, 'texte collé dans la conversation'
            inclure_fil = True
            nom_b = (args.get('brouillon_document') or '').strip()
            if not brouillon and nom_b:
                d = trouver_document_base(nom_b) or {}
                brouillon, origine = (d.get('texte') or '').strip(), d.get('titre') or nom_b
            if not brouillon:
                # Sans brouillon désigné, le document du fil EST le brouillon.
                from core.database import get_thread_document
                d = get_thread_document(thread_id) or {}
                brouillon = (d.get('texte') or '').strip()
                origine = d.get('titre') or 'document de la conversation'
                inclure_fil = False
            if not brouillon:
                return "[Aucun brouillon d'avis à relire. " + _aide_sources() + ']'
            sources, avert = rassembler_sources(thread_id, _documents_arg(args), '',
                                                inclure_document_du_fil=inclure_fil)
            rel, err = await A.relire(sources, brouillon, reglages)
            if err:
                return '[%s]' % err
            md = A.rendre_relecture(titre, rel, sources, brouillon, origine, avert)
            base, url = _livrable_institutionnel(thread_id, 'relecture', 'Relecture — ' + titre, md)
            carnet = _note_carnet_si_permise(thread_id, A.note_carnet_relecture(titre, rel))
            lignes = ["Relecture établie : %d remarque(s) sur l'argumentation." % len(rel['remarques'])]
            lignes += ['Avertissement : ' + a for a in avert]
            if not sources:
                lignes.append("Aucun texte examiné fourni : la relecture n'a pas pu confronter "
                              "le brouillon au texte réglementaire.")
            lignes += ['- %s : %s' % (e['nature'], e['remarque']) for e in rel['remarques'][:6]]
            lignes.append('Document : [%s](%s)' % (base, url))
            if carnet:
                lignes.append('Une note a été ajoutée au carnet de cette conversation.')
            return chr(10).join(lignes)

        sources, avert = rassembler_sources(thread_id, _documents_arg(args), '')
        if not sources and not notes:
            return "[Ni texte examiné ni notes pour structurer l'avis. " + _aide_sources() + ']'
        st, err = await A.structurer(sources, notes, reglages)
        if err:
            return '[%s]' % err
        md = A.rendre_projet(titre, st, sources, notes, avert)
        base, url = _livrable_institutionnel(thread_id, 'projet_avis', "Projet d'avis — " + titre, md)
        carnet = _note_carnet_si_permise(thread_id, A.note_carnet_projet(titre, st))
        sans_appui = sum(1 for k in ('observations_generales', 'observations_articles', 'demandes')
                         for e in st[k] if not e.get('notes_ok'))
        lignes = ["Projet d'avis établi : %s." % (st['avis']['sens'] or "sens de l'avis à compléter")]
        lignes += ['Avertissement : ' + a for a in avert]
        if not notes:
            lignes.append("Aucune note fournie : seules la saisine et la présentation sont "
                          "rédigées, le reste est marqué à compléter.")
        if sans_appui:
            lignes.append("%d position(s) non retrouvée(s) dans les notes : signalées dans le "
                          "corps de l'avis, à vérifier ou à retirer." % sans_appui)
        lignes.append('Document : [%s](%s)' % (base, url))
        if carnet:
            lignes.append('Une note a été ajoutée au carnet de cette conversation.')
        return chr(10).join(lignes)

    if name == 'suivre_texte':
        from modules import suivi_textes as S
        nom = (args.get('nom') or '').strip()
        if not nom:
            suivis = S.textes_suivis()
            if not suivis:
                return '[Aucun texte suivi pour le moment.]'
            return 'Textes suivis : ' + ' ; '.join('%s (%d version(s))' % (t['nom'], t['n'])
                                                   for t in suivis)
        texte, origine = (args.get('texte') or '').strip(), 'texte collé'
        nom_doc = (args.get('document') or '').strip()
        nom_ancien = (args.get('comparer_avec') or '').strip()
        if not texte and nom_doc:
            d = trouver_document_base(nom_doc) or {}
            texte, origine = (d.get('texte') or '').strip(), d.get('titre') or nom_doc
            if not texte:
                return '[Document « %s » introuvable dans la base. %s]' % (nom_doc, _aide_sources())
        if not texte:
            from core.database import get_thread_document
            d = get_thread_document(thread_id) or {}
            texte = (d.get('texte') or '').strip()
            origine = d.get('titre') or 'document de la conversation'
        if not texte:
            vs = S.versions(nom)
            if not vs:
                return '[Aucune version conservée pour « %s ». %s]' % (nom, _aide_sources())
            return 'Versions conservées de « %s » :%s%s' % (nom, chr(10), chr(10).join(
                '- version %d du %s (%s)' % (v['numero'], S._date(v['enregistre_le']),
                                              v['source'] or 'source non notée') for v in vs))

        fantome = _is_ghost_thread(thread_id)
        avert = []
        if nom_ancien:
            # Comparaison ponctuelle : rien n'est conservé.
            d = trouver_document_base(nom_ancien) or {}
            if not (d.get('texte') or '').strip():
                return '[Document « %s » introuvable dans la base. %s]' % (nom_ancien, _aide_sources())
            ancien = d['texte']
            lib_avant = "l'ancienne version « %s »" % d.get('titre')
            lib_apres = 'la nouvelle version « %s »' % origine
        else:
            der = S.derniere_version(nom)
            n_av = len(S.versions(nom))
            identique = bool(der) and der['empreinte'] == S.empreinte(texte)
            if fantome:
                avert.append("Fil fantôme : cette version n'a pas été conservée.")
            elif not identique:
                S.enregistrer_version(nom, texte, origine)
            if not der:
                mode_d, unites = S.decouper(texte)
                return ("Suivi commencé pour « %s » : %s (%d %s(s)). Il n'y a pas encore de "
                        "version précédente à comparer ; la prochaine version sera comparée à "
                        "celle-ci." % (nom, 'version non conservée (fil fantôme)' if fantome
                                       else 'version 1 conservée', len(unites), mode_d))
            if identique:
                return ('Aucun changement : cette version de « %s » est identique à la version '
                        '%d du %s.' % (nom, n_av, S._date(der['enregistre_le'])))
            ancien = der['texte']
            lib_avant = 'la version %d du %s' % (n_av, S._date(der['enregistre_le']))
            lib_apres = (('la nouvelle version (%s)' % origine) if fantome
                         else 'la version %d (%s)' % (n_av + 1, origine))

        comp = S.comparer(ancien, texte)
        analyser = args.get('analyser', True) not in (False, 'false', 'non', 0)
        if analyser and comp['changements']:
            e = await S.analyser_portee(comp['changements'], reglages)
            if e:
                avert.append(e)
        md = S.rendre_markdown(nom, comp, lib_avant, lib_apres, avert, analyser)
        base, url = _livrable_institutionnel(thread_id, 'suivi', 'Suivi — ' + nom, md)
        carnet = _note_carnet_si_permise(thread_id, S.rendre_note_carnet(nom, comp, lib_apres))
        lignes = ['%d changement(s) entre %s et %s.' % (len(comp['changements']), lib_avant, lib_apres)]
        lignes += ['Avertissement : ' + a for a in avert]
        lignes += ['- %s : %s' % (c['unite'], c['nature']) for c in comp['changements'][:10]]
        lignes.append('Document : [%s](%s)' % (base, url))
        if carnet:
            lignes.append('Une note a été ajoutée au carnet de cette conversation.')
        print('[HUB] 📜 suivre_texte(%r) → %d changement(s)' % (nom, len(comp['changements'])))
        return chr(10).join(lignes)

    return '[Outil inconnu : %s]' % name

# ══════════════════════════════════════════
# MES APPAREILS — modes d'emploi de la maison (voir modules/appareils.py)
# ══════════════════════════════════════════

def _chemin_manuel_autorise(chemin: str) -> str:
    """Chemin absolu d'un PDF fourni par l'utilisateur, ou lève ValueError.

    Garde-fou : uniquement un .pdf, et jamais un fichier du dossier data/ de
    NIMM (clés, profils, bases) — le modèle choisit ce paramètre, et une
    injection de consigne pourrait lui souffler un autre chemin.
    """
    import os as _os_ap
    p = _os_ap.path.realpath(_os_ap.path.abspath(_os_ap.path.expanduser((chemin or '').strip().strip('"'))))
    if not p.lower().endswith('.pdf'):
        raise ValueError('seul un fichier PDF peut être archivé comme mode d\'emploi')
    data_nimm = _os_ap.path.realpath(_os_ap.path.join(_os_ap.path.dirname(_os_ap.path.abspath(__file__)), '..', 'data'))
    if _os_ap.path.normcase(p).startswith(_os_ap.path.normcase(data_nimm) + _os_ap.sep):
        raise ValueError('ce dossier appartient à NIMM et ne peut pas servir de source')
    if not _os_ap.path.isfile(p):
        raise ValueError('fichier introuvable : %s' % chemin)
    return p


async def _outil_appareils(name: str, args: dict, thread_id: str) -> str:
    import asyncio as _aio_ap
    from modules import appareils as AP

    if name == 'gerer_appareils':
        action = (args.get('action') or 'lister').strip().lower()
        if action == 'retirer':
            cibles = AP.trouver(args.get('appareil') or '')
            if len(cibles) != 1:
                return ('[Précise l\'appareil à retirer : %s]' % (
                    ' ; '.join(AP.fiche_texte(a) for a in (cibles or AP.lister())) or 'aucun appareil archivé'))
            AP.retirer(cibles[0]['id'])
            return 'Mode d\'emploi retiré : %s.' % AP.fiche_texte(cibles[0])
        tous = AP.lister()
        if not tous:
            return ('Aucun mode d\'emploi archivé pour le moment. Pour en ajouter un : donne le nom '
                    'de l\'appareil, sa marque et sa référence, et un lien ou un fichier PDF — ou '
                    'demande à NIMM de chercher la notice en ligne.')
        return ('%d appareil(s) archivé(s) :%s' % (len(tous), chr(10))) + chr(10).join(
            '- ' + AP.fiche_texte(a) for a in tous)

    if name == 'ajouter_appareil':
        nom = (args.get('nom') or '').strip()
        marque = (args.get('marque') or '').strip()
        modele = (args.get('modele') or '').strip()
        piece = (args.get('piece') or '').strip()
        url = (args.get('url') or '').strip()
        chemin = (args.get('chemin') or '').strip()
        televersement = (args.get('televersement') or '').strip()
        journal, octets, source = [], None, ''
        loop = _aio_ap.get_running_loop()
        if televersement:
            joint = AP.reprendre_televersement(televersement)
            if not joint:
                return ('[Le PDF joint n\'est plus disponible : NIMM ne garde un fichier joint '
                        'que deux heures, en mémoire, et l\'oublie au redémarrage. Joins-le de '
                        'nouveau avec le trombone.]')
            source, octets = 'fichier joint : %s' % joint[0], joint[1]
        elif chemin:
            try:
                p = _chemin_manuel_autorise(chemin)
            except ValueError as e:
                return '[Mode d\'emploi non archivé : %s.]' % e
            with open(p, 'rb') as fh:
                octets, source = fh.read(), p
        elif url:
            octets, raison = await loop.run_in_executor(None, AP.telecharger_pdf, url)
            if octets is None:
                return ('[Téléchargement impossible : %s. Télécharge le PDF toi-même, puis donne '
                        'son chemin sur ton ordinateur.]' % raison)
            source = url
        elif args.get('rechercher', True) not in (False, 'false', 'non', 0):
            octets, source, journal = await AP.chercher_en_ligne(marque, modele, nom)
            if octets is None:
                essais = (chr(10) + chr(10).join('- ' + j for j in journal[:8])) if journal else ''
                return ('[Notice introuvable automatiquement pour %s %s. Beaucoup de sites de '
                        'fabricants bloquent le téléchargement : récupère le PDF (site du fabricant, '
                        'rubrique « notices » ou « manuels ») puis donne son lien ou son chemin.%s]'
                        % (marque, modele, essais))
        else:
            return '[Indique un lien, un chemin de fichier PDF, ou demande une recherche en ligne.]'
        try:
            r = await loop.run_in_executor(None, lambda: AP.ajouter(nom, octets, marque, modele, piece, source))
        except ValueError as e:
            return '[Mode d\'emploi non archivé : %s.]' % e
        lignes = ['Mode d\'emploi archivé : %s — %d page(s), dont %d avec du texte%s.' % (
            r['nom'], r['nb_pages'], r['pages_texte'], ' (il remplace la notice précédente)' if r['remplace'] else '')]
        if source.startswith('http'):
            lignes.append('Source : ' + source)
        lignes += ['Avertissement : ' + a for a in r['avertissements']]
        lignes.append('Tu peux maintenant poser une question sur cet appareil, ou demander qu\'on '
                      'te décrive un schéma ou une page.')
        print('[HUB] 📘 ajouter_appareil(%r) → %d page(s)' % (r['nom'], r['nb_pages']))
        return chr(10).join(lignes)

    if name == 'interroger_appareils':
        question = (args.get('question') or '').strip()
        designation = (args.get('appareil') or '').strip()
        pages = [int(p) for p in (args.get('pages') or []) if str(p).strip().isdigit()]
        tous = AP.lister()
        if not tous:
            return '[Aucun mode d\'emploi archivé : commence par en ajouter un (ajouter_appareil).]'
        cibles = AP.trouver(designation) if designation else tous
        if designation and not cibles:
            return ('[Aucun appareil ne correspond à « %s ». Appareils archivés : %s]'
                    % (designation, ' ; '.join(AP.fiche_texte(a) for a in tous)))
        ids = [a['id'] for a in cibles]
        passages = AP.rechercher(question, ids) if question else []
        visuel = bool(pages) or bool(args.get('decrire_schemas')) or AP.demande_visuelle(question)
        lignes = []
        reglages = load_settings(thread_id)
        if passages:
            lignes.append(await AP.repondre(question, passages, reglages))
        elif question and not pages:
            lignes.append('Je n\'ai rien trouvé à ce sujet dans %s.' % (
                'le mode d\'emploi de ' + cibles[0]['nom'] if len(cibles) == 1 else 'les modes d\'emploi archivés'))
        if visuel:
            if pages and len(cibles) != 1:
                return '[Pour décrire une page, précise l\'appareil : %s]' % ' ; '.join(a['nom'] for a in cibles)
            app_vis = cibles[0] if pages or not passages else next(
                a for a in cibles if a['id'] == passages[0]['appareil_id'])
            pp = AP.pages_a_decrire([p for p in passages if p['appareil_id'] == app_vis['id']], pages)
            if pp:
                pdf_pages = await _aio_ap.get_running_loop().run_in_executor(
                    None, AP.pages_en_pdf, app_vis, pp)
                desc = await AP.decrire_pages(pdf_pages, question or 'décris ces pages',
                                              reglages.get('api_keys', {}), pp)
                lignes.append('Description visuelle %s %s de %s (lecture par le modèle de vision, '
                              'à vérifier) :%s%s' % (
                                  'de la page' if len(pp) == 1 else 'des pages',
                                  ', '.join(str(p) for p in pp), app_vis['nom'], chr(10), desc))
        if passages:
            vues = []
            for p in passages:
                lab = '%s p. %s' % (p['nom'], p['page'])
                if lab not in vues:
                    vues.append(lab)
            lignes.append('Pages consultées : ' + ', '.join(vues) + '.')
        print('[HUB] 📘 interroger_appareils(%r) → %d passage(s), visuel=%s' % (question[:40], len(passages), visuel))
        return (chr(10) * 2).join(lignes) or '[Aucune réponse.]'

    return '[Outil inconnu : %s]' % name


async def _execute_tool(name: str, args: dict, thread_id: str = None) -> str:
    """
    Exécute un outil demandé par le LLM et retourne le résultat en texte.
    Appelé par process_message_stream() pendant la phase tool calling.
    Retourne toujours une chaîne — jamais None.
    """
    # DIX des vingt-cinq outils n'ont PAS de paramètre `query` : get_weather
    # prend `city`, write_file prend `filename`, geocode_address prend
    # `address`… Le garde d'origine était inconditionnel et placé avant tout
    # aiguillage : ces dix outils étaient déclarés au modèle, appelés par lui,
    # et répondaient invariablement « paramètre query vide » sans jamais
    # atteindre leur branche. La liste se déduit des DÉCLARATIONS plutôt que
    # d'être écrite à la main : ajouter un outil ne peut plus la périmer.
    query = (args.get('query') or '').strip()
    if not query and name in _OUTILS_A_QUERY:
        return '[Aucun résultat — paramètre query vide]'

    if name == 'demander_precision':
        # Filet de sécurité : cet outil est normalement intercepté en amont
        # (outil terminal — la question part directement à l'utilisateur). Si un
        # chemin d'appel oubliait cette interception, on renvoie au modèle la
        # consigne de poser la question lui-même plutôt que de continuer à agir.
        return ("[Question à poser telle quelle à l'utilisateur, puis arrête-toi et "
                "attends sa réponse sans utiliser d'autre outil]" + chr(10)
                + _formater_demande_precision(args))

    if name == 'ajouter_appareil' or name == 'interroger_appareils' or name == 'gerer_appareils':
        try:
            return await _outil_appareils(name, args, thread_id)
        except Exception as e:
            print('[HUB] ⚠️ Erreur %s : %s' % (name, e))
            return '[Erreur pendant %s : %s]' % (name, e)

    if name == 'preparer_reunion' or name == 'rediger_avis' or name == 'suivre_texte':
        try:
            return await _outil_institutionnel(name, args, thread_id)
        except Exception as e:
            print('[HUB] ⚠️ Erreur %s : %s' % (name, e))
            return '[Erreur pendant %s : %s]' % (name, e)

    if name == 'relever_decisions':
        titre = (args.get('titre') or 'réunion').strip()
        texte = (args.get('texte') or '').strip()
        source = 'texte fourni dans la conversation'
        try:
            if not texte:
                # Le document attaché au fil est la source normale : le modèle
                # n'a pas à recopier un compte rendu entier dans un paramètre.
                from core.database import get_thread_document
                _doc = get_thread_document(thread_id) or {}
                texte = (_doc.get('texte') or '').strip()
                source = 'document de la conversation : %s' % (_doc.get('titre')
                                                               or 'sans titre')
            if not texte:
                return ("[Aucun texte à dépouiller. Attache le compte rendu à la "
                        "conversation, ou passe-le dans le paramètre texte.]")

            from modules.decisions import (relever, rendre_markdown,
                                           rendre_note_carnet, non_verifiees)
            _reglages = load_settings(thread_id)
            releves, avert = await relever(texte, _reglages)
            md = rendre_markdown(titre, releves, source, avert)

            # Document à diffuser : même mécanique que write_file, donc un docx
            # à vrais titres (file_writer lit le markdown) et un lien de
            # téléchargement servi par la route existante.
            from modules.coanimm import _workspace_dir
            from modules.file_writer import write_file as _wf, SUPPORTED_FORMATS
            import os as _os_rd, re as _re_rd
            workdir = _workspace_dir(thread_id)
            _os_rd.makedirs(workdir, exist_ok=True)
            safe = _re_rd.sub(r'[^\w\-]', '_', 'releve_' + titre)[:60]
            chemin = _os_rd.path.join(workdir, safe + SUPPORTED_FORMATS.get('docx', '.docx'))
            vrai = _wf(md, 'docx', chemin, 'Relevé de décisions — ' + titre, 'fr', '')
            base = _os_rd.path.basename(vrai)
            url = '/api/coanimm/files/%s?thread_id=%s' % (base, thread_id)

            # Note de carnet : elle ressortira quand l'utilisateur reviendra sur
            # le sujet, sans qu'il ait à retrouver le fichier.
            note = rendre_note_carnet(titre, releves)
            # Fil fantôme : la case promet « aucune note de carnet » (audit 18/10/2026).
            _carnet_ok = _note_carnet_si_permise(thread_id, note)

            n_d = sum(1 for r in releves if r['type'] == 'decision')
            n_a = sum(1 for r in releves if r['type'] == 'action')
            n_i = sum(1 for r in releves if r['type'] == 'information')
            lignes = ['Relevé établi : %d décision(s), %d action(s), %d point(s) '
                      'd\'information.' % (n_d, n_a, n_i)]
            if avert:
                lignes.append('Avertissement : ' + avert)
            _nv = non_verifiees(releves)
            if _nv:
                lignes.append('%d extrait(s) non retrouvé(s) dans le compte rendu : '
                              'signalés dans le document, à vérifier.' % _nv)
            for r in releves:
                if r['type'] != 'action':
                    continue
                lignes.append('- %s — %s%s' % (
                    r['intitule'], r['responsable'],
                    '' if r['echeance'].startswith('non précis') else ', %s' % r['echeance']))
            lignes.append('Document : [%s](%s)' % (base, url))
            if _carnet_ok:
                lignes.append('Une note a été ajoutée au carnet de cette conversation.')
            print('[HUB] 📋 relever_decisions(%r) → %d relevé(s)' % (titre, len(releves)))
            return chr(10).join(lignes)
        except Exception as e:
            print('[HUB] ⚠️ Erreur relever_decisions : %s' % e)
            return '[Erreur pendant le relevé de décisions : %s]' % e

    if name == 'search_memory':
        try:
            result = build_memory_context(query)
            if result:
                print(f"[HUB] 🔍 Tool search_memory({query!r}) → {len(result)} chars")
                return result
            print(f"[HUB] 🔍 Tool search_memory({query!r}) → vide")
            return '[Aucun souvenir pertinent trouvé pour cette recherche]'
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_memory : {e}")
            return '[Erreur lors de la recherche en mémoire]'

    elif name == 'search_bibliotheque':
        try:
            result = recall_bibliotheque(query)
            if result:
                print(f"[HUB] 🔍 Tool search_bibliotheque({query!r}) → {len(result)} chars")
                return result
            print(f"[HUB] 🔍 Tool search_bibliotheque({query!r}) → vide")
            return '[Aucune conversation archivée trouvée pour ce sujet]'
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_bibliotheque : {e}")
            return '[Erreur lors de la recherche en bibliothèque]'

    elif name == 'search_anecdotes':
        try:
            from modules.memory import recall_anecdotes
            results = recall_anecdotes(query)
            if results:
                lines = []
                for a in results:
                    lines.append(f"• [{a.get('timestamp','')[:10]}] {a.get('titre','')}: {a.get('contenu','')}")
                result = '\n'.join(lines)
                print(f"[HUB] 🔍 Tool search_anecdotes({query!r}) → {len(results)} résultat(s)")
                return result
            print(f"[HUB] 🔍 Tool search_anecdotes({query!r}) → vide")
            return '[Aucune anecdote trouvée pour ce sujet]'
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_anecdotes : {e}")
            return '[Erreur lors de la recherche en anecdotes]'

    elif name == 'search_web':
        try:
            # Vérifier le routing : Mistral ou Brave/Tavily
            _ws_routing = _load_provider_routing().get('web_search', {})
            _ws_provider = _ws_routing.get('provider', '') if isinstance(_ws_routing, dict) else ''
            if _ws_provider in ('mistral', 'anthropic'):
                try:
                    from core.database import get_api_keys as _gak
                    _ws_keys = _gak()
                except Exception:
                    _ws_keys = {}
                if _ws_provider == 'anthropic':
                    result = await _search_via_anthropic(query, _ws_keys)
                else:
                    result = await _search_via_mistral(query, _ws_keys)
                print(f"[HUB] 🔵 Tool search_web ({_ws_provider}) {query!r} → {len(result or '')} chars")
                # Extraire les citations encodees et les stocker pour SSE
                import re as _re_cit, json as _jc2
                _m = _re_cit.search(r'\[NIMM_CITATIONS\](.*)', result or '')
                if _m:
                    try:
                        _pending_citations.set(_jc2.loads(_m.group(1)))
                    except Exception:
                        pass
                    result = result[:_m.start()].rstrip()
            else:
                from modules.websearch import search_with_cache as brave_search
                result = await brave_search(query, classify=classify_perissabilite_jours)
                print(f"[HUB] 🌐 Tool search_web({query!r}) → {len(result or '')} chars")
            return result or '[Aucun résultat web pour cette requête]'
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_web : {e}")
            return '[Erreur lors de la recherche web]'

    elif name == 'search_documents':
        try:
            from modules.enrichissement import search_documents
            passages = search_documents(query, k=5)
            if not passages:
                return "[Aucun document ingéré ne correspond à cette requête.]"
            blocs = []
            for p in passages:
                titre = p.get('titre') or '(sans titre)'
                src = p.get('source') or ''
                blocs.append(f"[{titre} — {src}]\n{p.get('passage', '')}")
            print(f"[HUB] 📄 Tool search_documents({query!r}) → {len(passages)} passage(s)")
            return "\n\n".join(blocs)
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_documents : {e}")
            return '[Erreur lors de la recherche documentaire]'

    elif name == 'search_carnet':
        try:
            from core.database import get_carnet_notes as _get_carnet_notes
            if not thread_id:
                return '[Aucun carnet disponible -- fil non identifie]'
            toutes_notes = _get_carnet_notes(thread_id)
            if not toutes_notes:
                return '[Le carnet de ce fil est vide pour le moment]'
            mots = [m for m in query.lower().split() if len(m) > 2]
            if mots:
                pertinentes = [
                    n for n in toutes_notes
                    if any(m in n['content'].lower() for m in mots)
                ]
            else:
                pertinentes = []
            # Repli : si aucune note ne matche les mots-cles, renvoyer les plus recentes
            notes_a_renvoyer = pertinentes if pertinentes else toutes_notes[-5:]
            lines = [f"[{n['note_number']}] {n['content']}" for n in notes_a_renvoyer]
            result = '\n'.join(lines)
            print(f"[HUB] Tool search_carnet({query!r}) -> {len(notes_a_renvoyer)} note(s)")
            return result
        except Exception as e:
            print(f"[HUB] Erreur search_carnet : {e}")
            return '[Erreur lors de la recherche dans le carnet]'

    elif name == 'find_skill':
        try:
            from core.database import list_prompts as _list_skills
            skills = _list_skills('skill')
            if not skills:
                return '[Aucun skill enregistre pour le moment]'
            try:
                # Appariement sémantique (embeddings) avec repli mots-clés, mutualisé.
                from modules.coanimm import rank_skills as _rank
                top = [sk for _sid, sk, _sc in _rank(query, top_n=3)]
            except Exception:
                # Repli ultime : recouvrement de mots-clés local.
                mots = [m for m in re.findall(r'\w+', query.lower())
                        if len(m) > 2 and m not in _MOTS_VIDES]
                scored = []
                for sid, sk in skills.items():
                    meta = sk.get('meta') or {}
                    hay = ' '.join([sk.get('label', ''), meta.get('description', ''),
                                    ' '.join(meta.get('mots_cles') or [])]).lower()
                    score = sum(1 for m in mots if m in hay)
                    if score > 0:
                        scored.append((score, sk))
                scored.sort(key=lambda t: t[0], reverse=True)
                top = [sk for _, sk in scored[:3]]
            if not top:
                return '[Aucun skill ne correspond a cette consigne]'
            blocs = []
            for sk in top:
                meta = sk.get('meta') or {}
                desc = meta.get('description', '') or sk.get('label', '')
                _caps = ('non évalué' if 'capacites' not in meta
                         else (', '.join(meta['capacites']) or 'aucune capacité sensible'))
                blocs.append(
                    f"SKILL : {sk.get('label', '')}\n"
                    f"Quand l'utiliser : {desc}\n"
                    f"Capacités : {_caps}\n"
                    f"Methode :\n{sk.get('text', '')}"
                )
            print(f"[HUB] Tool find_skill({query!r}) -> {len(top)} fiche(s)")
            return '\n\n'.join(blocs)
        except Exception as e:
            print(f"[HUB] Erreur find_skill : {e}")
            return '[Erreur lors de la recherche de skills]'

    # ── Services libres (free_apis.py) ──

    elif name == 'search_acceslibre':
        e_name     = args.get('name', '').strip()
        e_city     = args.get('city', '').strip()
        e_activity = args.get('activity', '').strip()
        if not (e_name or e_city or e_activity):
            e_name = query  # fallback : query contient le nom
        try:
            from modules.free_apis import search_acceslibre as _acceslibre
            result = await _acceslibre(name=e_name, city=e_city, activity=e_activity)
            print(f"[HUB] ♿ Tool search_acceslibre(name={e_name!r}, city={e_city!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_acceslibre : {e}")
            return f'[Erreur Acceslibre : {e}]'

    elif name == 'search_food_product':
        fquery = args.get('query', query).strip()
        if not fquery:
            return '[search_food_product] Nom ou code-barres manquant.'
        try:
            from modules.free_apis import search_food_product as _search_food
            result = await _search_food(fquery)
            print(f"[HUB] 🥗 Tool search_food_product({fquery!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_food_product : {e}")
            return f'[Erreur OpenFoodFacts : {e}]'

    elif name == 'search_recipe':
        rquery     = args.get('query', '').strip()
        ingredient = args.get('ingredient', '').strip()
        category   = args.get('category', '').strip()
        area       = args.get('area', '').strip()
        rand       = bool(args.get('random', False))
        if not any([rquery, ingredient, category, area, rand]):
            rquery = query  # fallback
        try:
            from modules.free_apis import search_recipe as _search_recipe
            result = await _search_recipe(query=rquery, ingredient=ingredient,
                                          category=category, area=area, random=rand)
            print(f"[HUB] 🍽️ Tool search_recipe(query={rquery!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_recipe : {e}")
            return f'[Erreur TheMealDB : {e}]'

    elif name == 'get_weather':
        city = args.get('city', query).strip()
        if not city:
            return '[get_weather] Nom de ville manquant.'
        try:
            from modules.free_apis import get_weather as _get_weather
            result = await _get_weather(city)
            print(f"[HUB] 🌤️ Tool get_weather({city!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur get_weather : {e}")
            return f'[Erreur météo : {e}]'

    elif name == 'get_jours_feries':
        year = args.get('year')
        zone = args.get('zone', 'metropole')
        try:
            from modules.free_apis import get_jours_feries as _get_jf
            result = await _get_jf(year=year, zone=zone)
            print(f"[HUB] 📅 Tool get_jours_feries(year={year}, zone={zone!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur get_jours_feries : {e}")
            return f'[Erreur jours fériés : {e}]'

    elif name == 'get_exchange_rate':
        amount      = float(args.get('amount', 1.0))
        from_cur    = args.get('from_currency', 'EUR')
        to_cur      = args.get('to_currencies', '')
        try:
            from modules.free_apis import get_exchange_rate as _get_fx
            result = await _get_fx(amount=amount, from_currency=from_cur, to_currencies=to_cur)
            print(f"[HUB] 💱 Tool get_exchange_rate({amount} {from_cur}→{to_cur or 'tout'}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur get_exchange_rate : {e}")
            return f'[Erreur taux de change : {e}]'

    elif name == 'geocode_address':
        address = args.get('address', query).strip()
        if not address:
            return '[geocode_address] Adresse manquante.'
        try:
            from modules.free_apis import geocode_address as _geocode
            result = await _geocode(address)
            print(f"[HUB] 📍 Tool geocode_address({address!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur geocode_address : {e}")
            return f'[Erreur géocodage : {e}]'

    elif name == 'extract_url_content':
        url = args.get('url', query).strip()
        if not url:
            return '[extract_url_content] URL manquante.'
        try:
            from modules.free_apis import extract_url_content as _extract_url
            from core.database import get_api_keys as _gak
            api_keys = _gak()
            tavily_key = api_keys.get('tavily', '')
            result = await _extract_url(url, tavily_key)
            print(f"[HUB] 🔗 Tool extract_url_content({url[:60]!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur extract_url_content : {e}")
            return f'[Erreur extraction URL : {e}]'

    elif name == 'read_video_transcript':
        url = (args.get('url') or '').strip()
        if not url:
            return '[read_video_transcript] Lien de vidéo manquant.'
        ranger = bool(args.get('ranger'))
        try:
            from modules import youtube as _yt
            _res = await asyncio.to_thread(
                _yt.lire_et_verser if ranger else _yt.lire_sous_titres, url)
            if not _res.get('ok'):
                return '[Vidéo] %s' % (_res.get('erreur') or 'Lecture impossible.')
            # Le modele recoit une fiche courte en tete, puis le texte horodate :
            # il peut ainsi citer (« vers 12:30 ») sans recopier l'entete.
            fiche = []
            if _res.get('titre'):
                fiche.append(_res['titre'])
            if _res.get('chaine'):
                fiche.append('chaîne : %s' % _res['chaine'])
            if _res.get('duree_texte'):
                fiche.append('durée : %s' % _res['duree_texte'])
            fiche.append('sous-titres en %s%s'
                         % (_res.get('langue') or '?',
                            ' (automatiques)' if _res.get('auto') else ''))
            if ranger:
                fiche.append('rangé dans la base de connaissances : %s'
                             % ('oui' if _res.get('verse') else 'NON'))
            corps = _res.get('texte') or ''
            if _res.get('tronque'):
                corps += (chr(10) + chr(10)
                          + "[Texte tronqué : la vidéo dépasse ce que cet outil "
                            "rend en une fois, seul le début est donné.]")
            print(f"[HUB] 🎬 Tool read_video_transcript({url[:60]!r}) -> {len(corps)} chars")
            return '[Vidéo — %s]%s%s' % (' | '.join(fiche), chr(10) * 2, corps)
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur read_video_transcript : {e}")
            return f'[Erreur lecture des sous-titres : {e}]'

    elif name == 'lookup_book':
        bquery = args.get('query', query).strip()
        if not bquery:
            return '[lookup_book] Titre ou ISBN manquant.'
        try:
            from modules.free_apis import lookup_book as _lookup_book
            result = await _lookup_book(bquery)
            print(f"[HUB] 📚 Tool lookup_book({bquery!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur lookup_book : {e}")
            return f'[Erreur recherche livre : {e}]'

    elif name == 'get_country_info':
        country = args.get('country', query).strip()
        if not country:
            return '[get_country_info] Nom de pays manquant.'
        try:
            from modules.free_apis import get_country_info as _get_country
            result = await _get_country(country)
            print(f"[HUB] 🌍 Tool get_country_info({country!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur get_country_info : {e}")
            return f'[Erreur infos pays : {e}]'

    elif name == 'search_commune':
        cquery = args.get('query', query).strip()
        if not cquery:
            return '[search_commune] Nom ou code postal manquant.'
        try:
            from modules.free_apis import search_commune as _search_commune
            result = await _search_commune(cquery)
            print(f"[HUB] 🏘️ Tool search_commune({cquery!r}) → {len(result)} chars")
            return result
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur search_commune : {e}")
            return f'[Erreur commune : {e}]'

    elif name == 'run_code':
        code = args.get('code', '').strip()
        description = args.get('description', '').strip()
        if not code:
            return '[run_code] Aucun code fourni.'
        # Vérification de permission (même système que CoaNIMM UI)
        from core.database import agent_permission_granted
        action = 'run_code_tool'
        if not agent_permission_granted(action, thread_id):
            return (
                "[run_code] Exécution de code non autorisée. "
                "Dis à l'utilisateur qu'il peut autoriser l'exécution de code Python dans "
                "les paramètres CoaNIMM (une fois, pour ce fil, ou toujours). "
                "Il pourra ensuite répéter sa demande."
            )
        try:
            from modules.coanimm import execute_code
            result = execute_code(code, thread_id)
            parts = []
            if description:
                parts.append(f"[Code exécuté : {description}]")
            if result.get('stdout', '').strip():
                parts.append(result['stdout'].strip())
            if result.get('returncode', 0) != 0 and result.get('stderr', '').strip():
                parts.append(f"[stderr] {result['stderr'].strip()[:500]}")
            if result.get('status') == 'error':
                parts.append(f"[Erreur] {result.get('message', '')}")
            if result.get('files_info'):
                parts.append(result['files_info'])
            if not parts:
                parts.append('[Code exécuté sans sortie]')
            txt = '\n'.join(parts)
            print(f"[HUB] 🤖 Tool run_code → {len(txt)} chars, {result.get('files_count',0)} fichier(s) généré(s)")
            return txt
        except Exception as e:
            print(f"[HUB] ⚠️ Erreur run_code : {e}")
            return f'[Erreur lors de l\'exécution du code : {e}]'

    if name == 'proposer_seance':
        # Les paramètres viennent du modèle (tool calling) : ce sont les critères
        # qu'il a compris dans la phrase. Ce qui manque reste vide, et c'est
        # modules/coach.py qui applique les défauts (20 min, renforcement, tout
        # le corps) — conformément à « laisser au coach la liberté de choisir ».
        demande = {
            'duree_min': args.get('duree_min'),
            'types':     args.get('types') or [],
            'zones':     args.get('zones') or [],
            'mots':      args.get('mots') or [],
            'niveau':    args.get('niveau'),
        }
        try:
            plan = await composer_seance_coach(demande)
        except Exception as e:
            print(f"[HUB] Erreur composition séance : {e}")
            return f"La séance n'a pas pu être composée : {e}"
        memoriser_seance(thread_id, plan)
        print("[HUB] 🏋️ Séance proposée : %d étapes (%s)"
              % (len(plan.get('etapes') or []), plan.get('origine')))
        return texte_seance(plan)

    if name == 'valider_seance':
        plan = seance_proposee(thread_id)
        if not plan:
            return ("Aucune séance n'a été proposée dans cette conversation. "
                    "Appelle d'abord proposer_seance.")
        # Le plan part par le ContextVar : le stream l'émet au navigateur juste
        # après, et le frontend affiche la carte avec son bouton. Le modèle n'a
        # aucun marqueur à écrire — c'est le code qui décide, comme pour les
        # citations.
        _pending_seance.set(plan)
        return ("La carte de démarrage de la séance est affichée sous ta "
                "réponse. Dis à l'utilisateur qu'il peut la lancer.")

    if name in _COANIMM_ASYNC_NAMES:
        try:
            return await _coanimm_dispatch_async_op(name, args, thread_id)
        except Exception as e:
            print(f"[HUB] Erreur op document {name} : {e}")
            return f'[Erreur résumé document : {e}]'

    if name in _COANIMM_OPS_NAMES:
        try:
            txt = _coanimm_dispatch_op(name, args, thread_id)
            print(f"[HUB] 🗂️ Tool {name} -> {len(txt)} chars")
            return txt
        except Exception as e:
            print(f"[HUB] Erreur op fichier {name} : {e}")
            return f'[Erreur opération fichier : {e}]'


    if name == 'write_file':
        filename = args.get('filename', 'document')
        content  = args.get('content', '')
        fmt      = args.get('format', 'txt')
        title    = args.get('title', filename)
        lang     = args.get('lang', 'fr')
        voice    = args.get('voice', '')
        try:
            from modules.coanimm import _workspace_dir
            from modules.file_writer import write_file as _write_file, SUPPORTED_FORMATS
            import os as _os_write
            import re as _re
            workdir = _workspace_dir(thread_id)
            _os_write.makedirs(workdir, exist_ok=True)
            safe = _re.sub(r'[^\w\-]', '_', filename)[:60]
            ext = SUPPORTED_FORMATS.get(fmt.lower(), '.txt')
            filepath = _os_write.path.join(workdir, safe + ext)
            # Dans un fil à part : la synthèse (mp3, daisy_audio) lance sa propre
            # boucle. to_thread conserve le contexte utilisateur (clés).
            import asyncio as _aio_write
            real_path = await _aio_write.to_thread(
                _write_file, content, fmt, filepath, title, lang, voice)
            basename = _os_write.path.basename(real_path)
            url = f"/api/coanimm/files/{basename}?thread_id={thread_id}"
            nb_chars = len(content)
            return f"\u2705 Fichier cr\u00e9\u00e9\u00a0: [{basename}]({url})\nFormat\u00a0: {fmt.upper()} | {nb_chars} caract\u00e8res"
        except Exception as e:
            return f"[Erreur cr\u00e9ation fichier\u00a0: {e}]"


    if name == 'search_wikipedia':
        _wp_query     = args.get('query', query).strip()
        _wp_lang      = args.get('lang', 'fr').strip().lower()[:5]
        _wp_sentences = int(args.get('sentences', 5))
        try:
            import httpx as _hx, urllib.parse as _up, re as _re2
            async with _hx.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as _c:
                _r = await _c.get(
                    f"https://{_wp_lang}.wikipedia.org/w/api.php",
                    params={"action": "query", "list": "search", "srsearch": _wp_query,
                            "srlimit": "1", "format": "json"})
                _results = (_r.json().get("query") or {}).get("search") or []
                if not _results:
                    return f"Aucun article Wikipedia trouv\u00e9 pour \u00ab\u00a0{_wp_query}\u00a0\u00bb."
                _title = _results[0]["title"]
                _r2 = await _c.get(
                    f"https://{_wp_lang}.wikipedia.org/api/rest_v1/page/summary/{_up.quote(_title.replace(' ', '_'))}",
                    headers={"User-Agent": "NIMM/1.0"})
                if _r2.status_code != 200:
                    return f"Article Wikipedia \u00ab\u00a0{_title}\u00a0\u00bb introuvable."
                _s = _r2.json()
            _extract = _s.get("extract") or ""
            _desc    = _s.get("description") or ""
            _url_wp  = (_s.get("content_urls") or {}).get("desktop", {}).get("page", "")
            _sents   = _re2.split(r'(?<=[.!?])\s+', _extract.strip())
            _n       = max(1, min(_wp_sentences, 20))
            _text    = " ".join(_sents[:_n])
            _out     = f"**{_title}**"
            if _desc: _out += f" ({_desc})"
            _out += f"\n\n{_text}"
            if _url_wp: _out += f"\n\nSource\u00a0: {_url_wp}"
            return _out
        except Exception as e:
            return f"[Erreur Wikipedia\u00a0: {e}]"

    if name == 'search_wikidata':
        _wd_query = args.get('query', query).strip()
        try:
            import httpx as _hx2
            _WD = "https://www.wikidata.org/w/api.php"
            async with _hx2.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as _c2:
                _r = await _c2.get(_WD, params={
                    "action": "wbsearchentities", "search": _wd_query,
                    "language": "fr", "limit": "3", "format": "json"})
                _results = _r.json().get("search") or []
                if not _results:
                    return f"Aucune entit\u00e9 Wikidata trouv\u00e9e pour \u00ab\u00a0{_wd_query}\u00a0\u00bb."
                _lines = [f"R\u00e9sultats Wikidata pour \u00ab\u00a0{_wd_query}\u00a0\u00bb\u00a0:"]
                for _it in _results[:3]:
                    _qid   = _it.get("id", "")
                    _label = _it.get("label", _qid)
                    _d     = _it.get("description", "")
                    _lines.append(
                        f"\u2022 {_label} ({_qid})" + (f"\u00a0\u2014 {_d}" if _d else "")
                        + f"\n  https://www.wikidata.org/wiki/{_qid}")
                _first_qid = _results[0].get("id")
                if _first_qid:
                    _r2 = await _c2.get(_WD, params={
                        "action": "wbgetentities", "ids": _first_qid,
                        "languages": "fr|en", "props": "claims", "format": "json"})
                    _claims = ((_r2.json().get("entities") or {}).get(_first_qid) or {}).get("claims") or {}
                    _key_props = {
                        "P31": "Type", "P17": "Pays", "P571": "Fond\u00e9 le",
                        "P569": "Naissance", "P570": "D\u00e9c\u00e8s",
                        "P19": "Lieu de naissance", "P106": "Profession",
                    }
                    _prop_lines = []
                    for _pid, _plabel in _key_props.items():
                        if _pid not in _claims: continue
                        _sv    = (_claims[_pid][0].get("mainsnak") or {}).get("datavalue") or {}
                        _vtype = _sv.get("type"); _val = _sv.get("value")
                        if _vtype == "string":
                            _prop_lines.append(f"  {_plabel}\u00a0: {_val}")
                        elif _vtype == "wikibase-entityid":
                            _prop_lines.append(f"  {_plabel}\u00a0: {(_val or {}).get('id', '?')}")
                        elif _vtype == "time" and isinstance(_val, dict):
                            _prop_lines.append(f"  {_plabel}\u00a0: {_val.get('time','')[:11].lstrip('+')}")
                    if _prop_lines:
                        _lines.append(f"\nPropri\u00e9t\u00e9s de {_results[0].get('label', _first_qid)}\u00a0:")
                        _lines.extend(_prop_lines)
            return "\n".join(_lines)
        except Exception as e:
            return f"[Erreur Wikidata\u00a0: {e}]"

    if name == 'search_sirene':
        from core.database import get_external_key
        from modules.services_externes import chercher_sirene
        return await chercher_sirene(args.get('query', query), get_external_key('sirene'))

    if name == 'search_annuaire':
        from modules.services_externes import chercher_annuaire
        return await chercher_annuaire(args.get('query', query))

    if name == 'search_europeana':
        from core.database import get_external_key
        from modules.services_externes import chercher_europeana
        return await chercher_europeana(args.get('query', query), get_external_key('europeana'))

    if name == 'translate_deepl':
        from core.database import get_external_key
        from modules.services_externes import traduire_deepl
        return await traduire_deepl(args.get('text', ''), args.get('target_lang', ''),
                                    get_external_key('deepl'), args.get('source_lang', ''))

    if name == 'search_datagouv':
        _dg_query = args.get('query', query).strip()
        try:
            import httpx as _hx4
            async with _hx4.AsyncClient(timeout=10.0, headers={"User-Agent": "NIMM/1.0"}) as _c4:
                _r = await _c4.get("https://www.data.gouv.fr/api/1/datasets/",
                                   params={"q": _dg_query, "page_size": "5", "sort": "reuse_count"})
                if _r.status_code != 200: return f"Erreur data.gouv\u00a0: {_r.status_code}"
                _datasets = (_r.json().get("data") or [])
            if not _datasets: return f"Aucun jeu de donn\u00e9es trouv\u00e9 pour \u00ab\u00a0{_dg_query}\u00a0\u00bb."
            _lines_dg = [f"Jeux de donn\u00e9es data.gouv.fr pour \u00ab\u00a0{_dg_query}\u00a0\u00bb\u00a0:"]
            for _ds in _datasets[:5]:
                _org_dg  = (_ds.get("organization") or {}).get("name", _ds.get("owner") or "")
                _descr   = (_ds.get("description") or "")[:120].replace("\n", " ")
                _url_dg  = f"https://www.data.gouv.fr/fr/datasets/{_ds.get('id','')}"
                _reuses  = _ds.get("metrics", {}).get("reuses", 0)
                _lines_dg.append(
                    f"\u2022 **{_ds.get('title','?')}**" + (f" ({_org_dg})" if _org_dg else "")
                    + f"\n  {_descr}...\n  {_url_dg} ({_reuses} r\u00e9utilisations)")
            return "\n\n".join(_lines_dg)
        except Exception as e:
            return f"[Erreur data.gouv\u00a0: {e}]"


    if name == 'describe_image':
        _di_url    = args.get('url', '').strip()
        _di_prompt = args.get('prompt', '').strip() or (
            "Décris cette image de façon précise et concise, comme un texte alternatif accessible (attribut alt WCAG), en français.")
        if not _di_url:
            return "[describe_image] URL manquante."
        try:
            import httpx as _hxdi, base64 as _b64di
            from modules.net_guard import assert_public_url as _ng_di
            try:
                _ng_di(_di_url)
            except ValueError as _nge:
                return f"[describe_image] URL refusée (anti-SSRF) : {_nge}"
            async with _hxdi.AsyncClient(timeout=20.0, follow_redirects=False,
                                         headers={"User-Agent": "NIMM/1.0"}) as _cdi:
                _ri = await _cdi.get(_di_url)
            if _ri.status_code not in (200,):
                return f"[describe_image] Impossible de télécharger l'image (HTTP {_ri.status_code})."
            _mime_di = _ri.headers.get("content-type", "image/jpeg").split(";")[0].strip().lower()
            if not _mime_di.startswith("image/"):
                return f"[describe_image] Réponse non-image ({_mime_di}) — URL refusée."
            _img_size = int(_ri.headers.get("content-length", 0) or 0)
            if _img_size > 10 * 1024 * 1024:
                return f"[describe_image] Image trop volumineuse ({_img_size // 1024 // 1024} Mo > 10 Mo)."
            if len(_ri.content) > 10 * 1024 * 1024:
                return "[describe_image] Image trop volumineuse (> 10 Mo)."
            _b64_di  = _b64di.b64encode(_ri.content).decode("ascii")
            from core.engine import call_vision
            _di_settings = load_settings(thread_id)
            _di_prov     = _di_settings.get("provider_routing", {}).get("vision", "gemini")
            _di_pm       = None
            if _di_prov == "mistral":
                from core.database import get_setting as _gs_di
                _di_pm = _gs_di("pixtral_model", "pixtral-12b-2409")
            _di_desc = await call_vision(_b64_di, _mime_di, _di_prompt, _di_prov,
                                         _di_settings.get("api_keys", {}), vision_model=_di_pm)
            return _di_desc or "[describe_image] Aucune description retournée."
        except Exception as e:
            return f"[Erreur description image : {e}]"

    return f'[Outil inconnu : {name}]'


# ══════════════════════════════════════════
# HELPER — TÂCHES ARRIÈRE-PLAN AVEC TIMEOUT
# ══════════════════════════════════════════

async def _bg(coro, timeout: int = 20):
    """Exécute une coroutine en arrière-plan avec timeout. Silencieux en cas d'erreur."""
    try:
        await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        print(f"[HUB] ⏱️ Tâche arrière-plan timeout ({timeout}s).")
    except Exception as e:
        print(f"[HUB] ⚠️ Tâche arrière-plan erreur : {e}")


# Référence forte aux tâches de fond — évite le garbage-collect prématuré
_background_tasks: set = set()

def _create_bg_task(coro) -> asyncio.Task:
    """Crée une tâche de fond et conserve sa référence jusqu'à complétion."""
    task = asyncio.create_task(_bg(coro))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


# ══════════════════════════════════════════
# CARNET DE BORD — NOTES AUTOMATIQUES
# ══════════════════════════════════════════

def _is_ghost_thread(thread_id: str) -> bool:
    """Le fil est-il en mode confidentiel (« fantôme ») ? Aucune trace dérivée
    (mémoire, carnet de bord) n'est produite pour ces fils.
    Actif si le fil est dans la liste ghost_threads, OU si son masque déclare
    `ghost: true` (masque de rôle dont les échanges ne doivent rien mémoriser)."""
    if not thread_id:
        return False
    try:
        import json as _gj
        if thread_id in set(_gj.loads(get_setting('ghost_threads', '[]'))):
            return True
    except Exception:
        pass
    # Masque du fil déclarant le mode confidentiel (champ "ghost": true)
    try:
        thread = get_thread(thread_id)
        mask_id = (thread or {}).get('mask_id', '')
        if mask_id:
            mask = load_mask(mask_id)
            if mask.get('ghost'):
                return True
    except Exception:
        pass
    return False


# Historique de SESSION (memoire vive uniquement) pour les fils fantomes.
# Un fil fantome ne persiste RIEN en base (confidentialite) mais doit quand meme
# garder le fil de la conversation en cours : sans cela, l'assistant rejoue la
# premiere rencontre a chaque message. Ce cache disparait au redemarrage du
# serveur — aucune trace durable.
_GHOST_SESSION_HISTORY: dict = {}
_GHOST_SESSION_LIMIT = 200


def _ghost_session_push(thread_id: str, role: str, content: str) -> None:
    """Ajoute un message a l'historique de session d'un fil fantome (RAM)."""
    try:
        if content is None:
            return
        hist = _GHOST_SESSION_HISTORY.setdefault(thread_id, [])
        hist.append({'role': role, 'content': content})
        if len(hist) > _GHOST_SESSION_LIMIT:
            del hist[:len(hist) - _GHOST_SESSION_LIMIT]
    except Exception as e:
        print(f"[HUB] Erreur cache session fantome : {e}")


def _ghost_session_messages(thread_id: str, limit: int = 60) -> list:
    """Derniers messages de session d'un fil fantome (memoire vive)."""
    try:
        hist = _GHOST_SESSION_HISTORY.get(thread_id, [])
        if limit and limit > 0 and len(hist) > limit:
            return list(hist[-limit:])
        return list(hist)
    except Exception:
        return []


def _clear_ghost_session(thread_id: str) -> None:
    """Purge l'historique de session en memoire d'un fil (suppression de fil)."""
    _GHOST_SESSION_HISTORY.pop(thread_id, None)


def _get_llm_history(thread_id: str, limit: int = 60) -> list:
    """Historique pour l'appel LLM : base SQLite pour les fils normaux,
    cache de session en memoire vive pour les fils fantomes."""
    if _is_ghost_thread(thread_id):
        return _ghost_session_messages(thread_id, limit)
    return get_messages(thread_id, limit=limit)


def _add_msg(thread_id: str, role: str, content: str) -> None:
    """Sauvegarde le message SAUF si le fil est en mode fantôme (confidentiel).
    En mode fantôme, aucune trace n'est persistée en base, mais l'echange
    est conserve en MEMOIRE VIVE (cache de session) pour que l'assistant garde le
    fil de la conversation en cours sans rien ecrire sur disque."""
    if _is_ghost_thread(thread_id):
        # Décision de Fernando (18/10/2026) : le fantôme l'emporte. Rien n'est
        # écrit sur disque, pas même la mémoire propre d'un masque de jeu —
        # la case promet « aucun message, aucune mémoire ».
        _ghost_session_push(thread_id, role, content)
        return
    add_message(thread_id, role, content)
    _masque_souvenir_push(thread_id, role, content)


_MASQUE_DERNIERE_QUESTION = {}   # thread_id → dernier message utilisateur (mémoire vive)


def _masque_souvenir_push(thread_id: str, role: str, content: str) -> None:
    """Mémoire privée d'un masque de jeu (champ `memoire_du_masque`).

    Fils NORMAUX uniquement depuis le 18/10/2026 : l'« exception assumée au mode
    fantôme » a été retirée à la demande de Fernando — un fil fantôme n'écrit
    plus rien, ce fragment compris. Le fichier vit dans
    `data/souvenirs_masques/` (ignoré par git) et n'est relu que par ce masque :
    il ne se mêle ni à la table `memory`, ni aux autres masques.
    """
    try:
        if role == 'user':
            # Mémorisé en vive pour accompagner la réponse qui suit.
            _MASQUE_DERNIERE_QUESTION[thread_id] = content or ''
            return
        if role != 'assistant':
            return
        _t = get_thread(thread_id)
        _mid = (_t or {}).get('mask_id') or ''
        if not _mid:
            return
        _mask = load_mask(_mid)
        if not _mask.get('memoire_du_masque'):
            return
        _q = _MASQUE_DERNIERE_QUESTION.pop(thread_id, '')
        _rep = re.sub(r'%%[^%]*%%', '', content or '').strip()
        from core.database import add_souvenir_masque as _asm
        _asm(_mid, _q, _rep)
    except Exception as _e:
        print('[HUB] Souvenir de masque non ecrit : %s' % _e)





async def maybe_generate_carnet_note(thread_id: str, settings: dict):
    """
    Carnet de bord — prose libre courte produite en arrière-plan.

    Calendrier :
      - Note #0 : après le 1er échange (n == 2)
      - Note #n : tous les CARNET_INTERVAL échanges suivants (soit 10 messages)
    Injection dans le system prompt uniquement si n > CARNET_WINDOW.
    """
    # Mode confidentiel : aucune note de carnet pour un fil fantôme.
    if _is_ghost_thread(thread_id):
        return
    n = count_messages(thread_id)

    # Pas encore de premier échange complet
    if n < 2:
        return

    # Calcul du nombre de notes attendues
    expected = 1 + (n - 2) // (CARNET_INTERVAL * 2)
    actual   = count_carnet_notes(thread_id)

    if actual >= expected:
        return  # Note déjà produite pour ce stade

    note_number = actual  # index de la prochaine note à créer

    # ── Fenêtre d'input : les 14 derniers messages (7 échanges) ──
    window = get_messages(thread_id, limit=CARNET_INTERVAL * 2)
    if not window:
        return

    conv_text = '\n'.join(
        f"{'Utilisateur' if m['role'] == 'user' else 'Assistant'} : {m['content'][:600]}"
        for m in window
    )

    # Lire les notes existantes pour éviter les doublons
    from core.database import get_carnet_notes as _get_notes
    existing_notes = _get_notes(thread_id) or []
    existing_block = ''
    if existing_notes:
        existing_block = (
            "Notes déjà écrites dans ce carnet :\n" +
            '\n'.join(f"- {n['content']}" for n in existing_notes[-6:]) +
            "\n\n"
        )

    prompt = (
        "Tu tiens le carnet de bord d'une conversation en cours.\n"
        + existing_block +
        "Lis les échanges ci-dessous et écris une note courte (2 à 3 phrases maximum) "
        "structurée en trois temps :\n"
        "1. Sujet dominant : de quoi parle-t-on dans ces échanges ?\n"
        "2. Ce qui a évolué : information nouvelle, précision, changement de ton ou de direction "
        "par rapport aux notes déjà écrites. Ne répète jamais ce qui est déjà noté.\n"
        "3. État : la question est-elle résolue, en cours, ou ouverte ?\n"
        "Style : prose naturelle, première personne, présent ou passé composé. Pas de liste, pas de titre, pas de numéros.\n"
        "SKIP uniquement si les échanges sont vides de contenu "
        "(salutations pures, accusés de réception, aucune information ni évolution).\n\n"
        f"Échanges :\n{conv_text}\n\n"
        "Note :"
    )

    try:
        note = await call_llm(
            messages    = [{'role': 'user', 'content': prompt}],
            provider    = settings['provider'],
            max_tokens  = 150,
            temperature = 0.3,
            api_keys    = settings['api_keys'],
            model       = settings.get('model'),
        )
        note = note.strip()
        if note and note.upper() != 'SKIP':
            # msg_debut = premier message résumé par cette note
            # La note résume les CARNET_INTERVAL*2 derniers messages → le plus ancien est n - (CARNET_INTERVAL*2)
            msg_debut = max(0, n - (CARNET_INTERVAL * 2))
            add_carnet_note(thread_id, note_number, note, msg_debut=msg_debut)
            print(f"[CARNET] Note #{note_number} msg_debut={msg_debut} — fil {thread_id[:8]}... : {note[:60]}")
        elif note.upper() == 'SKIP':
            print(f"[CARNET] Note #{note_number} ignorée (doublon détecté) — fil {thread_id[:8]}...")
    except Exception as e:
        print(f"[CARNET] Erreur génération note : {e}")


# ══════════════════════════════════════════
# PASSE MÉMOIRE — EXTRACTION SUR FENÊTRE
# ══════════════════════════════════════════

# Confiance fixe par registre — attribuée par le hub, jamais par le LLM
CONFIANCE_PAR_REGISTRE = {
    'neutre':     0.90,
    'intention':  0.70,
    'emotionnel': 0.55,
    'figure':     0.25,
    'hypothese':  None,   # None = rejeté systématiquement
}

# Registres autorisés selon le curseur utilisateur (clé settings : 'memoire_mode')
REGISTRES_AUTORISES = {
    'large':  {'neutre', 'intention', 'emotionnel', 'figure'},
    'normal': {'neutre', 'intention'},
    'strict': {'neutre'},
}


def _parse_llm_json(raw: str) -> Optional[list]:
    """
    Parse la réponse JSON du LLM de manière robuste.
    Nettoie les balises markdown puis tente json.loads().
    Retourne la liste lue ([] = « rien à retenir »), ou None si la réponse est
    illisible. Les deux cas ne doivent jamais être confondus : une réponse
    illisible consommée comme vide fait perdre les faits sans aucune alerte.
    """
    import re
    cleaned = re.sub(r'```(?:json)?\s*', '', raw).replace('```', '').strip()
    match = re.search(r'\[.*\]', cleaned, re.DOTALL)
    if not match:
        print("[HUB] Réponse mémoire sans tableau JSON.")
        return None
    try:
        return json.loads(match.group())
    except json.JSONDecodeError as e:
        print(f"[HUB] ⚠️ JSON mémoire invalide : {e}")
        return None


# Les cinq registres que les gabarits demandent au modèle.
REGISTRES_CONNUS = {'neutre', 'emotionnel', 'figure', 'intention', 'hypothese'}
# Valeur de retour de la passe mémoire : une partie des entrées est inexploitable,
# rien n'est encore écrit. Le lot est réessayé un nombre limité de fois.
LOT_PARTIEL = -2
_ESSAIS_MAX_LOT_PARTIEL = 3


def _texte_simple(valeur) -> str:
    """Ramène un champ du modèle à une chaîne. Accepte une chaîne, un nombre ou
    une liste d'un seul élément ; tout le reste donne ''."""
    if isinstance(valeur, list) and len(valeur) == 1:
        valeur = valeur[0]
    if isinstance(valeur, str):
        return valeur.strip()
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        return str(valeur)
    return ''


def _valider_item_memoire(item) -> Optional[dict]:
    """Contrôle une entrée proposée par le modèle. Retourne une copie propre,
    limitée aux champs demandés par les gabarits, ou None si elle est
    inutilisable (sujet, prédicat ou objet absent ou mal formé)."""
    if not isinstance(item, dict):
        return None
    propre = {champ: _texte_simple(item.get(champ))
              for champ in ('sujet', 'predicat', 'objet')}
    if not all(propre.values()):
        return None
    registre = item.get('registre')
    if registre is None:
        registre = 'neutre'
    # Registre mal formé : rejet, pour ne pas contourner le curseur utilisateur.
    propre['registre'] = (_texte_simple(registre).lower()
                          .replace('é', 'e').replace('è', 'e'))
    if propre['registre'] not in REGISTRES_CONNUS:
        return None
    # save_memory() exige tous ces champs : ils sont toujours présents, avec une
    # valeur par défaut quand le modèle les omet ou les laisse vides.
    for champ, defaut in (('type', 'trait'), ('memoire_type', 'autre'),
                          ('type_temporal', 'persistant'), ('contexte', '')):
        propre[champ] = _texte_simple(item.get(champ)) or defaut
    profondeur = item.get('profondeur')
    if not isinstance(profondeur, int) or isinstance(profondeur, bool):
        profondeur = 3
    propre['profondeur'] = min(max(profondeur, 1), 5)
    return propre


# ── Prompts d'extraction mémoire — par fournisseur, avec repli par défaut ──
import os as _os_prompts

_PROMPTS_DIR = _os_prompts.path.join(_os_prompts.path.dirname(__file__), '..', 'data', 'prompts')
_memoire_prompt_cache: dict = {}

_MEMOIRE_PROMPT_FALLBACK = (
    "Voici une conversation. La personne qui parle s'appelle {{USER_NAME}}.\n\n"
    "{{CONV_TEXT}}\n\n"
    "Extrais les faits mémorisables sur {{USER_NAME}} sous forme de tableau JSON "
    "d'objets {\"registre\":\"neutre\",\"type\":\"trait\",\"sujet\":\"...\",\"predicat\":\"...\","
    "\"objet\":\"...\",\"memoire_type\":\"autre\",\"profondeur\":3,\"type_temporal\":\"persistant\","
    "\"contexte\":\"\"}. Si aucun fait : réponds [].\n"
    "Réponds UNIQUEMENT avec le tableau JSON."
)

def _model_slug(model: str) -> str:
    """Normalise un nom de modèle pour un nom de fichier
    (ex: 'mistral-small-latest' -> 'mistral_small_latest', 'llama3.1:8b' -> 'llama3_1_8b')."""
    return re.sub(r'[^a-z0-9]+', '_', (model or '').lower()).strip('_')


def _bloc_predicats_ontologie() -> str:
    """Bloc « prédicats autorisés » injecté dans le gabarit via {{PREDICATS}}.

    Généré depuis modules.memory.DOMAINES : une seule source de vérité, donc le
    prompt ne peut pas citer une liste que le code refuserait. Groupé par
    domaine — c'est le « trieur » : le modèle descend un thème au lieu de
    deviner parmi cent soixante mots en vrac.
    """
    from modules.memory import DOMAINES
    lignes = []
    for domaine, regimes in DOMAINES.items():
        mots = [p for preds in regimes.values() for p in preds]
        lignes.append(f"- {domaine} : " + ", ".join(mots))
    return "\n".join(lignes)


def _load_memoire_prompt_template(provider: str, model: str = None) -> str:
    """
    Charge le gabarit de prompt d'extraction mémoire, avec variante par sous-modèle
    (data/prompts/memoire_<provider>_<modele>.txt), repli sur la variante par
    fournisseur (memoire_<provider>.txt), puis sur memoire_default.txt, puis sur
    un gabarit minimal en dur si aucun fichier n'est trouvé.
    """
    slug = _model_slug(model)
    cache_key = f"{provider or 'default'}:{slug}"
    if cache_key in _memoire_prompt_cache:
        return _memoire_prompt_cache[cache_key]

    candidates = []
    if slug:
        candidates.append(f'memoire_{provider}_{slug}.txt')
    candidates.append(f'memoire_{provider}.txt')
    candidates.append('memoire_default.txt')

    for fname in candidates:
        path = _os_prompts.path.join(_PROMPTS_DIR, fname)
        if _os_prompts.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    template = f.read()
                if '%%MEM' in template:
                    print(f"[HUB] Gabarit périmé ignoré : data/prompts/{fname} "
                          f"demande l'ancien format %%MEM%%. Remplacez-le par "
                          f"celui du dépôt.")
                    continue
                _memoire_prompt_cache[cache_key] = template
                return template
            except Exception as e:
                print(f"[HUB] ⚠️ Lecture {fname} impossible : {e}")

    _memoire_prompt_cache[cache_key] = _MEMOIRE_PROMPT_FALLBACK
    return _MEMOIRE_PROMPT_FALLBACK


async def extract_memories_from_window(messages: list, settings: dict,
                                       accepter_partiel: bool = False,
                                       ids_a_marquer: list = None) -> int:
    """
    Passe mémoire v2 sur une fenêtre de messages.
    Extrait les faits mémorisables avec détection de registre (5 valeurs).
    La confiance est attribuée de manière déterministe par le hub selon le registre.
    Le curseur utilisateur (large/normal/strict) filtre les registres autorisés.
    Retourne le nombre de souvenirs traités (nouveaux + renforcés), -1 en cas
    d'échec technique ou LOT_PARTIEL si une partie des entrées est inexploitable.
    Dans les deux cas négatifs, rien n'est écrit par ce contrôle et l'appelant ne
    doit PAS marquer les messages comme traités, sinon les faits sont perdus.
    accepter_partiel=True (dernier essai) enregistre les entrées valides et
    abandonne les autres. L'écriture différée évite qu'un réessai renforce
    artificiellement des souvenirs déjà enregistrés.
    """
    def _rien_a_retenir():
        # Lot sans rien à enregistrer : traité, on ne le relira pas.
        if ids_a_marquer:
            from core.database import mark_messages_processed
            mark_messages_processed(ids_a_marquer)
        return 0

    if not messages:
        return _rien_a_retenir()

    user_msgs = [m for m in messages if m.get('role') == 'user']
    if len(user_msgs) < 1:
        return _rien_a_retenir()

    user_name = settings.get('user_name', 'utilisateur')
    mode = settings.get('memoire_mode', 'normal')
    if mode not in REGISTRES_AUTORISES:
        mode = 'normal'

    conv_text = '\n'.join(
        f"{'Utilisateur' if m['role'] == 'user' else 'Assistant'}"
        f"{' (contexte déjà analysé, ne rien en extraire)' if m.get('contexte') else ''} : "
        f"{m['content'][:_MAX_CAR_UTILISATEUR if m['role'] == 'user' else _MAX_CAR_ASSISTANT]}"
        for m in messages
    )

    provider_mem, model_mem = get_task_provider_model('memoire', settings)
    from core.engine import _resolve_model
    template = _load_memoire_prompt_template(provider_mem, _resolve_model(provider_mem, model_mem))
    date_str     = datetime.now().strftime('%d/%m/%Y')
    location_str = settings.get('location', '')
    prompt = (
        template
        .replace('{{USER_NAME}}', user_name)
        .replace('{{DATE}}',      date_str)
        .replace('{{LOCATION}}',  location_str)
        .replace('{{PREDICATS}}', _bloc_predicats_ontologie())
        .replace('{{CONV_TEXT}}', conv_text)
    )

    try:
        response = await call_llm(
            messages=[{'role': 'user', 'content': prompt}],
            provider=provider_mem,
            max_tokens=3000,
            temperature=0.1,
            api_keys=settings['api_keys'],
            model=model_mem,
        )

        if not response:
            print("[HUB] Passe mémoire : réponse vide du modèle.")
            return -1

        items = _parse_llm_json(response)
        if items is None:
            return -1
        if not items:
            return _rien_a_retenir()

        valides = [v for v in map(_valider_item_memoire, items) if v]
        if len(valides) < len(items):
            print(f"[HUB] Passe mémoire : {len(items) - len(valides)} entrée(s) "
                  f"mal formée(s) écartée(s) sur {len(items)}.")
        if not valides:
            return -1
        if len(valides) < len(items):
            if not accepter_partiel:
                return LOT_PARTIEL
            print("[HUB] Passe mémoire : dernier essai, seules les entrées "
                  "valides sont enregistrées.")

        from modules.memory import save_inline_memory
        from core.database import get_all_memory as _get_all_mem

        existing = _get_all_mem()
        stored = 0
        # Souvenirs et marquage des messages : tout ou rien.
        from contextlib import nullcontext
        from core.database import transaction, mark_messages_processed
        with (transaction() if ids_a_marquer else nullcontext()):
            for item in valides:
                registre = item['registre']
                # Rejet systématique des hypothèses
                if registre == 'hypothese':
                    continue
                # Filtrage selon le curseur utilisateur
                if registre not in REGISTRES_AUTORISES.get(mode, REGISTRES_AUTORISES['normal']):
                    continue
                # Confiance déterministe attribuée par le hub
                item['confiance'] = CONFIANCE_PAR_REGISTRE.get(registre, 0.50)
                item['registre']  = registre
                # Champs requis par save_memory() — absents du JSON LLM
                from modules.memory import _infer_categorie as _ic
                item.setdefault('key',             f"mem_{__import__('uuid').uuid4().hex[:8]}")
                item.setdefault('valeur',          item.get('objet', ''))
                item.setdefault('valence',         0.0)
                item.setdefault('sensibilite',     'neutre')
                item.setdefault('cumulatif',       0)
                item.setdefault('categorie',       _ic(item.get('predicat', '')))
                item.setdefault('expiration',      None)
                item.setdefault('timestamp',       __import__('datetime').datetime.now().isoformat())
                item.setdefault('repetitions',     0)
                item.setdefault('poids',           0.5)
                item.setdefault('embedding',       None)
                item.setdefault('last_reinforced', None)
                save_inline_memory(item, existing=existing)
                stored += 1
            if ids_a_marquer:
                mark_messages_processed(ids_a_marquer)

        if stored:
            print(f"[HUB] 🧠 Mémoire v2 → {stored}/{len(items)} souvenir(s) stocké(s) (mode={mode})")
        return stored

    except Exception as e:
        # -1 = échec technique, à distinguer de 0 = « rien à retenir ».
        # L'appelant ne doit alors PAS marquer les messages comme traités,
        # sinon le fait est perdu définitivement (panne silencieuse d'août 2026).
        print(f"[HUB] ⚠️ Erreur passe mémoire v2 : {e}")
        return -1


# Une tranche = ce que le modèle lit en une fois. Seuls les messages encore
# en attente y entrent : relire les anciens renforçait des souvenirs sans
# qu'ils aient été répétés.
_MAX_CAR_UTILISATEUR = 4000
_MAX_CAR_ASSISTANT   = 600
_MAX_CAR_TRANCHE     = 12000
_MAX_MSG_TRANCHE     = 30
_MAX_TRANCHES_PAR_CYCLE = 5


def _tranches_memoire(attente: list) -> list:
    """Découpe les messages en attente : [(messages à lire, ids à marquer)]."""
    tranches, lus, ids, taille = [], [], [], 0
    for m in attente:
        maxi = _MAX_CAR_UTILISATEUR if m['role'] == 'user' else _MAX_CAR_ASSISTANT
        longueur = min(len(m['content']), maxi)
        if ids and (taille + longueur > _MAX_CAR_TRANCHE or len(ids) >= _MAX_MSG_TRANCHE):
            tranches.append((lus, ids))
            lus, ids, taille = [], [], 0
        if not ids:
            avant = m.get('precedent')
            if avant and avant['role'] == 'assistant':
                lus.append(dict(avant, contexte=True))
        lus.append(m)
        ids.append(m['id'])
        taille += longueur
    if ids:
        tranches.append((lus, ids))
    return tranches


async def memorize_thread(thread_id: str, settings: dict) -> int:
    """
    Passe mémoire complète sur un fil — appelée à la fermeture ou suppression.
    Lit tous les messages en attente, tranche par tranche, et ne marque que
    ceux qui ont été lus.
    """
    from core.database import get_memory_backlog
    total, marques = 0, 0
    for messages, ids in _tranches_memoire(get_memory_backlog(thread_id)):
        # Dernière occasion (fermeture ou suppression du fil) : un lot partiel
        # est accepté tout de suite, il n'y aura peut-être pas de réessai.
        count = await extract_memories_from_window(messages, settings, accepter_partiel=True,
                                                   ids_a_marquer=ids)
        if count < 0:
            print("[HUB] ⚠️ memorize_thread : extraction en échec — messages conservés pour réessai.")
            break
        marques += len(ids)
        total += count
    if marques:
        print(f"[HUB] 🧠 memorize_thread → {marques} message(s) marqué(s) traités.")
    return total


# ══════════════════════════════════════════
# WORKER MÉMOIRE — extraction asynchrone
# ══════════════════════════════════════════

# Fils en échec d'extraction :
# (utilisateur, fil) -> (messages, essais, prochain essai, lots partiels).
# Les messages ne sont jamais marqués traités : seuls les essais s'espacent.
_echecs_extraction: dict = {}
_DELAI_REESSAI_S     = 300        # premier délai, doublé à chaque nouvel échec
_DELAI_REESSAI_MAX_S = 6 * 3600


async def _worker_process_user(user_id: str) -> int:
    """Traite tous les fils non-traités pour un utilisateur donné.
    Retourne le nombre de fils dont l'extraction a échoué (0 = cycle sain)."""
    from core.database import (
        get_threads_with_unprocessed, get_memory_backlog,
        mark_messages_processed, set_user_context,
    )
    set_user_context(user_id)
    thread_ids = get_threads_with_unprocessed()
    total_stored = 0
    errors = 0
    for thread_id in thread_ids:
        attente = get_memory_backlog(thread_id)
        if not attente:
            continue
        unprocessed_ids = [m['id'] for m in attente]
        try:
            settings = load_settings(thread_id)
            settings['api_keys'] = _load_api_keys()
        except Exception as e:
            print(f"[WORKER] ⚠️ Settings introuvables fil {thread_id[:8]} [{user_id}] : {e}")
            continue
        # Mode confidentiel : liste ghost_threads OU masque du fil déclarant ghost: true
        if _is_ghost_thread(thread_id):
            mark_messages_processed(unprocessed_ids)
            continue
        cle, lot = (user_id, thread_id), tuple(unprocessed_ids)
        echec = _echecs_extraction.get(cle)
        # Les lots partiels ont leur propre compteur, conservé quand un nouveau
        # message arrive : sinon un fil actif n'atteindrait jamais le dernier essai.
        partiels = echec[3] if echec else 0
        if echec and echec[0] != lot:
            echec = None          # nouveau message : on réessaie tout de suite
        if echec and time.monotonic() < echec[2]:
            continue
        lus = 0
        for messages, ids in _tranches_memoire(attente)[:_MAX_TRANCHES_PAR_CYCLE]:
            count = await extract_memories_from_window(
                messages, settings,
                accepter_partiel=partiels >= _ESSAIS_MAX_LOT_PARTIEL - 1,
                ids_a_marquer=ids)
            if count < 0:
                essais = (echec[1] if echec else 0) + 1
                if count == LOT_PARTIEL:
                    partiels += 1
                delai = min(_DELAI_REESSAI_S * 2 ** min(essais - 1, 10), _DELAI_REESSAI_MAX_S)
                _echecs_extraction[cle] = (tuple(unprocessed_ids[lus:]), essais,
                                           time.monotonic() + delai, partiels)
                # Échec technique : NE PAS marquer traités. C'est l'erreur qui a
                # rendu muette la panne d'août 2026 (prompt inadapté → 0 extrait,
                # messages consommés quand même → faits perdus sans trace).
                errors += 1
                print(f"[WORKER] ⚠️ [{user_id}] Fil {thread_id[:8]}… : extraction en "
                      f"échec (essai {essais}) — messages conservés, nouvel essai "
                      f"dans {delai // 60} min au plus tôt.")
                break
            _echecs_extraction.pop(cle, None)
            echec, partiels = None, 0
            lus += len(ids)
            if count > 0:
                total_stored += count
                print(f"[WORKER] 🧠 [{user_id}] Fil {thread_id[:8]}… → {count} souvenir(s)")

    from core.database import purge_episodic_memories
    # Les prédicats à régime figé (enfant, date_naissance, diplome…) ne doivent
    # jamais être purgés, même si un ancien modèle les a étiquetés « episodique ».
    from modules.memory import PREDICATS_REGIME_FIGE
    purged = purge_episodic_memories(sorted(PREDICATS_REGIME_FIGE))
    if purged > 0:
        print(f"[WORKER] 🗑️ [{user_id}] {purged} souvenir(s) episodique(s) expire(s) supprime(s).")

    # Inférence déclenchée uniquement si de nouveaux triplets ont été écrits ce cycle
    if total_stored > 0:
        from modules.memory import run_inference_engine
        print(f"[WORKER] 🔗 [{user_id}] {total_stored} nouveau(x) triplet(s) — inférence déclenchée.")
        await asyncio.get_event_loop().run_in_executor(None, run_inference_engine, user_id)
    else:
        print(f"[WORKER] ⏭️ [{user_id}] Aucun nouveau triplet — inférence ignorée.")

    # Rattrapage des vecteurs manquants ou issus d'un autre modèle (par lots,
    # dans un thread pour ne pas bloquer la boucle). Sans effet si désactivé.
    try:
        from modules.memory import backfill_embeddings
        # to_thread transporte le contexte (profil actif), pas run_in_executor.
        await asyncio.to_thread(backfill_embeddings, user_id)
    except Exception as e:
        print(f"[WORKER] ⚠️ [{user_id}] Rattrapage embeddings : {e}")

    # Purge des références web expirées (péremption de l'information)
    try:
        from core.database import purge_web_references
        n = purge_web_references()
        if n:
            print(f"[WORKER] 🧹 [{user_id}] {n} référence(s) web expirée(s) purgée(s).")
    except Exception as e:
        print(f"[WORKER] ⚠️ [{user_id}] Purge références web : {e}")

    return errors


_worker_running: bool = False

async def memory_worker():
    """
    Worker async — tourne en arrière-plan toutes les 30s.
    Itère sur tous les profils. Écrivain unique → zéro doublon.
    Garde anti-chevauchement : si le cycle précédent est encore actif, le suivant est skippé.
    Si un fil a échoué, le cycle suivant attend 5 min au lieu de 30 s : on ne
    martèle pas l'API en boucle et le journal laisse le temps de lire l'erreur.
    """
    global _worker_running
    await asyncio.sleep(10)
    print("[WORKER] 🧠 Worker mémoire démarré (multi-utilisateurs).")

    while True:
        if not _worker_running:
            _worker_running = True
            errors = 0
            try:
                from core.database import get_all_users
                for _u in get_all_users():
                    errors += await _worker_process_user(_u['id'])
            except Exception as e:
                print(f"[WORKER] ⚠️ Erreur cycle : {e}")
                errors += 1
            finally:
                _worker_running = False
            if errors:
                print(f"[WORKER] ⏳ {errors} fil(s) en echec d'extraction — "
                      f"prochain cycle dans 5 min.")
                await asyncio.sleep(300)
                continue
        else:
            print("[WORKER] ⏭️ Cycle précédent encore actif — skippé.")
        await asyncio.sleep(30)


# ══════════════════════════════════════════
# SAUVEGARDE — déclenchement manuel + planification hebdomadaire
# ══════════════════════════════════════════

def trigger_backup() -> dict:
    """Déclenche une sauvegarde immédiate de tous les profils.
    Aucune logique ici — le hub délègue à modules/sauvegarde.py (Hub-and-Spoke).
    Utilisé à la fois par le bouton manuel et par le planificateur."""
    from modules.sauvegarde import run_backup
    res = run_backup()
    try:
        from core.database import add_diagnostic
        add_diagnostic('sauvegarde', res.get('message', ''))
    except Exception:
        pass  # pas de contexte utilisateur (déclenchement planifié) — silencieux
    return res


BACKUP_TICK_SECONDS = 3600     # vérifie une fois par heure
BACKUP_INTERVAL_DAYS = 7       # rythme hebdomadaire choisi par Laurent

async def backup_scheduler_worker():
    """Boucle de fond : déclenche la sauvegarde automatique si activée dans
    les réglages ET que la dernière sauvegarde RÉUSSIE remonte à plus de 7
    jours. Si la dernière tentative a échoué (dossier mal configuré, etc.),
    retente à chaque tick plutôt que d'attendre une semaine en silence."""
    from datetime import timedelta as _timedelta
    await asyncio.sleep(30)
    print("[BACKUP-SCHED] Planificateur de sauvegarde démarré.")
    while True:
        try:
            from core.database import get_backup_config
            config = get_backup_config()
            if config.get('auto_enabled'):
                due = True
                if config.get('last_backup_ok'):
                    last = config.get('last_backup_at')
                    if last:
                        try:
                            last_dt = datetime.fromisoformat(last)
                            due = (datetime.now() - last_dt) >= _timedelta(days=BACKUP_INTERVAL_DAYS)
                        except ValueError:
                            due = True
                if due:
                    print("[BACKUP-SCHED] Échéance atteinte — sauvegarde automatique.")
                    res = trigger_backup()
                    print(f"[BACKUP-SCHED] {res.get('message', '')}")
        except Exception as e:
            print(f"[BACKUP-SCHED] Tick ignoré : {e}")
        await asyncio.sleep(BACKUP_TICK_SECONDS)


# ══════════════════════════════════════════
# BIBLIOTHÈQUE — GÉNÉRATION RÉSUMÉ
# ══════════════════════════════════════════

async def generate_bibliotheque_entry(thread_id: str) -> dict:
    """Génère une fiche d'archivage — déléguée à modules/bibliotheque.py."""
    from modules.bibliotheque import generate_bibliotheque_entry as _gen
    settings = load_settings(thread_id)
    bilans   = _get_session_bilans(thread_id)
    try:
        mask      = resolve_mask_for_settings(settings)
        mask_name = mask.get('name', 'Assistant') or 'Assistant'
    except Exception:
        mask_name = 'Assistant'
    return await _gen(thread_id, settings, mask_name, bilans)


# ══════════════════════════════════════════
# SYNTHESE ONGLET — resume rapatriable
# ══════════════════════════════════════════

async def generate_tab_synthesis(tab_id: str) -> dict:
    """Synthese onglet — deleguee a modules/bibliotheque.py."""
    from modules.bibliotheque import generate_tab_synthesis as _gts
    settings = load_settings()
    settings['api_keys'] = _load_api_keys()
    settings['provider'], settings['model'] = get_task_provider_model('synthese', settings)
    return await _gts(tab_id, settings)


# ══════════════════════════════════════════
# COACH SPORTIF — composition d'une seance
# ══════════════════════════════════════════

async def composer_seance_coach(demande: dict, historique: dict = None) -> dict:
    """Compose une seance — deleguee a modules/coach.py.

    Le module ne connait ni la base ni les cles d'API : le Hub lui passe des
    reglages complets, comme pour la synthese d'onglet. La tache « chat » est
    utilisee volontairement : composer un plan est une tache de conversation,
    et cela evite d'inventer une tache de routage que la politique des cles ne
    connaitrait pas (elle est decidee par l'administrateur, pas par ce module).

    Sans cle ou sans reseau, `composer_plan` rend un plan par defaut : une
    seance doit toujours pouvoir demarrer.
    """
    from modules.coach import composer_plan as _composer
    settings = load_settings()
    settings['api_keys'] = _load_api_keys()
    settings['provider'], settings['model'] = get_task_provider_model('chat', settings)
    return await _composer(demande, settings=settings, historique=historique)


# ── Séance proposée dans le chat, en attente de confirmation ──
# Le plan est gardé en mémoire PAR FIL, le temps que l'utilisateur dise oui.
# Borné volontairement : sans limite, le dictionnaire grossirait indéfiniment.
_SEANCES_PROPOSEES = {}
_SEANCES_MAX = 40


def memoriser_seance(thread_id: str, plan: dict) -> None:
    """Retient la séance proposée, pour que `valider_seance` la retrouve."""
    if not thread_id or not plan or not plan.get('etapes'):
        return
    _SEANCES_PROPOSEES[thread_id] = {'plan': plan, 'quand': time.time()}
    if len(_SEANCES_PROPOSEES) > _SEANCES_MAX:
        vieux = sorted(_SEANCES_PROPOSEES,
                       key=lambda cle: _SEANCES_PROPOSEES[cle]['quand'])
        for cle in vieux[:len(_SEANCES_PROPOSEES) - _SEANCES_MAX]:
            _SEANCES_PROPOSEES.pop(cle, None)


def seance_proposee(thread_id: str):
    """La séance en attente pour ce fil, ou None."""
    return (_SEANCES_PROPOSEES.get(thread_id) or {}).get('plan')


def texte_seance(plan: dict) -> str:
    """Résumé FACTUEL du plan, rendu au modèle pour qu'il le présente.

    On ne met aucune formule de politesse ici : le modèle écrit la phrase, ce
    texte n'est que la matière première — comme un résultat de recherche.
    """
    if not plan or not plan.get('etapes'):
        return ("Aucune séance n'a pu être composée. %s"
                % (plan or {}).get('erreur', ''))
    etapes = plan['etapes']
    total = int(plan.get('duree_totale') or 0)
    lignes = [
        "Séance composée : %d exercices, %d min %02d s au total."
        % (len(etapes), total // 60, total % 60),
        "Origine du plan : %s."
        % ('modèle' if plan.get('origine') == 'llm' else 'composition interne'),
    ]
    if plan.get('relache') and plan['relache'] != 'aucun':
        lignes.append("Filtres relâchés faute de candidats : %s."
                      % plan['relache'])
    for i, e in enumerate(etapes, 1):
        repos = int(e.get('duree_repos') or 0)
        lignes.append("%d. %s — %d s d'effort%s."
                      % (i, e.get('nom', e.get('exercice_id')),
                         int(e.get('duree_effort') or 0),
                         (', %d s de repos' % repos) if repos else ''))
    for ch in plan.get('changements') or []:
        lignes.append("Ajusté par la progression : %s de %d à %d s."
                      % (ch.get('nom', ''), ch.get('avant', 0),
                         ch.get('apres', 0)))
    lignes.append("Demande l'accord de l'utilisateur avant de valider.")
    return chr(10).join(lignes)


# ══════════════════════════════════════════
# REPRISE ARCHIVE — relance depuis bibliotheque
# ══════════════════════════════════════════

async def resume_from_archive(entry: dict) -> str:
    """Relance archive — deleguee a modules/bibliotheque.py."""
    from modules.bibliotheque import resume_from_archive as _rfa
    settings = load_settings()
    settings['api_keys'] = _load_api_keys()
    settings['provider'], settings['model'] = get_task_provider_model('synthese', settings)
    return await _rfa(entry, settings)


# ══════════════════════════════════════════
# POINT D'ENTREE PRINCIPAL
# ══════════════════════════════════════════

# ══════════════════════════════════════════
# CLASSIFY TOPIC — micro-appel classificateur
# ══════════════════════════════════════════

async def classify_topic(user_message: str) -> None:
    """Appel LLM dédié : détecte si le message révèle un intérêt à noter.
    Tourne en arrière-plan — n'affecte pas la réponse utilisateur."""
    try:
        settings = load_settings()
        api_keys = _load_api_keys()
        provider = settings.get('provider', '')
        if not provider or not api_keys.get(provider):
            return

        system = (
            "Tu es le scribe de l'utilisateur. "
            "Ton rôle est de noter les sujets qu'il explore, les domaines qui l'intéressent, "
            "les questions qu'il pose sur sa curiosité personnelle — pour qu'on puisse s'en souvenir plus tard.\n"
            "Quand l'utilisateur aborde un domaine (culture, sport, philosophie, art, cuisine, littérature, "
            "musique, sciences, loisirs), réponds uniquement : TOPIC: [mot-clé court en 2-3 mots]\n"
            "N'inscris rien pour les tâches pratiques : correction, traduction, calcul, code, "
            "recherche de service, question technique ponctuelle.\n"
            "Si aucun intérêt détecté, réponds uniquement : NONE\n"
            "Un seul mot-clé. Aucun autre texte."
        )

        result = await call_llm(
            messages      = [{'role': 'user', 'content': user_message}],
            provider      = provider,
            system_prompt = system,
            max_tokens    = 15,
            temperature   = 0.0,
            api_keys      = api_keys,
        )

        result = result.strip()
        if result.upper() == 'NONE' or not result:
            return

        # Extraire le mot-clé (supporte "TOPIC: jazz" ou juste "jazz")
        import re as _re
        m = _re.match(r'^TOPIC\s*:\s*(.+)$', result, _re.IGNORECASE)
        topic = m.group(1).strip() if m else result
        topic = topic[:80]  # sécurité longueur

        if topic:
            from core.database import upsert_interet
            entry = upsert_interet(topic, contexte=user_message)
            print(f"[TOPIC] '{topic}' — occ={entry['occurrences']} statut={entry['statut']}")

    except Exception as e:
        print(f"[TOPIC] Erreur classify_topic : {e}")



async def process_message(
    thread_id: str,
    user_message: str,
    images: list = None,
    web_search: bool = False,
    location: str = '',
) -> dict:
    """
    Traitement complet d'un message utilisateur.
    Retourne : { reply, dominant, radar }
    """

    # 1. Charger les settings (avec verrouillage masque par fil)
    settings = load_settings(thread_id)

    # ── Garde provider ──
    provider  = settings.get('provider', '')
    api_keys  = settings.get('api_keys', {})
    _LOCAL    = {'ollama'}
    _KEY_MAP  = {
        'anthropic':  'anthropic',
        'deepseek':   'deepseek',
        'openai':     'openai',
        'gemini':     'gemini',
        'openrouter': 'openrouter',
        'groq':       'groq',
        'cerebras':   'cerebras',
        'venice':     'venice',
    }
    if not provider:
        _msg = "T'as cru que tu pouvais chatter gratuitement ? Tout se paye mon ami. 😄\n\nVa te prendre une clé API — DeepSeek, Anthropic, OpenAI, tu as le choix — et reviens quand elle sera configurée. C'est dans les réglages ⚙️, section **Clés API**."
        _add_msg(thread_id, 'user', user_message)
        _add_msg(thread_id, 'assistant', _msg)
        return {'reply': _msg, 'dominant': 'neutre', 'radar': '⚪'}
    if provider not in _LOCAL:
        _key_name = _KEY_MAP.get(provider)
        if _key_name and not api_keys.get(_key_name):
            _msg = f"Clé API manquante pour **{provider}**. 🔑\n\nOuvre les réglages ⚙️, section **Clés API**, et entre ta clé. Après ça on peut vraiment commencer."
            _add_msg(thread_id, 'user', user_message)
            _add_msg(thread_id, 'assistant', _msg)
            return {'reply': _msg, 'dominant': 'neutre', 'radar': '⚪'}

    # 2. Filtre d'intention (IntentGate)
    try:
        from modules.intent_gate import intent_gate_filter
        intent_reply = await intent_gate_filter(user_message)
        if intent_reply:
            # Sauvegarder le message utilisateur
            _add_msg(thread_id, 'user', user_message)
            _add_msg(thread_id, 'assistant', intent_reply)
            return {
                'reply': intent_reply,
                'dominant': 'neutre',
                'radar': '⚪',
            }
    except Exception as e:
        print(f"[HUB] Erreur IntentGate : {e}")
        # Continuer normalement en cas d'erreur

    # 3. Charger la personnalité (masque ou potards)
    try:
        if settings.get('personality_mode') == 'potards':
            mask = {'system_prompt': build_potards_prompt(settings['potards'])}
        else:
            mask = resolve_mask_for_settings(settings)
    except Exception:
        mask = {'system_prompt': 'Tu es un assistant utile et direct.'}

    # Pérémer les rappels dont la date est dépassée — silencieux, une fois par pipeline
    perimer_rappels_depasses()

    # 4. Mémoire contextuelle — push léger : permanents uniquement.
    # Les persistants/épisodiques sont récupérés à la demande via tool calling.
    memory_context = build_memory_context_permanent_only()

    # 5. Carnet — signal leger uniquement : le LLM consulte via search_carnet() s'il en a besoin (pull, pas push)
    n_messages = count_messages(thread_id)
    carnet_notes = ['actif'] if count_carnet_notes(thread_id) > 0 else None

    # 6. Présence temporelle
    presence_level = int(get_setting('presence', '5'))
    presence_note  = _build_presence_note(presence_level)

    # 6.5. Mood — signal entrant en priorité, sinon dominant du tour précédent
    last_dominant = _detect_user_mood(user_message) or get_setting(f'dominant_{thread_id}', '')

    # 7. Construire le system prompt
    biblio_context = _match_bibliotheque(user_message)
    force_mem = any(p in user_message.lower() for p in _FORCE_MEM_PATTERNS)
    recent_focus = _get_llm_history(thread_id, limit=5)
    session_bilans = _get_session_bilans(thread_id)
    # Un document ATTACHÉ au fil l'emporte sur la base de connaissances : quand
    # l'utilisateur a désigné son document, deviner en plus n'apporte que du bruit.
    _doc_fil, _doc_fil_titre = _document_du_fil(thread_id)
    if _doc_fil:
        doc_context, _doc_titles = '', []
    else:
        # Hors de la boucle : cette étape calcule un plongement et peut lancer
        # des appels HTTP vers le réordonnanceur. Exécutée telle quelle dans la
        # coroutine, elle bloquait TOUT le serveur — et à froid, le chargement du
        # modèle d'embeddings (plusieurs secondes) s'y ajoutait.
        doc_context, _doc_titles = await asyncio.to_thread(
            _match_documents, user_message, settings.get('api_keys'))
    system_prompt = build_system_prompt(mask, memory_context, carnet_notes, presence_note, last_dominant, settings['user_name'], biblio_context, force_mem, recent_messages=recent_focus, location=location, session_bilans=session_bilans, doc_context=doc_context,
                                    doc_fil=_doc_fil, doc_fil_titre=_doc_fil_titre)

    # 7. Historique recent (60 derniers messages)
    history = _get_llm_history(thread_id, limit=60)
    messages = _sanitize_history([{'role': m['role'], 'content': m['content']} for m in history])

    # 8. Recherche web — pré-enrichissement uniquement si bouton web activé explicitement.
    # La recherche automatique est gérée par le tool calling (search_web).
    web_context = ''
    # Recherche web : le RÉGLAGE prime sur le modèle actif (voir _choisir_recherche_web).
    _mistral_ws_tools = None
    _gemini_gs_tools   = None
    _mode_ws, _pourquoi_ws = _choisir_recherche_web(provider, api_keys) if web_search else ('', '')
    if web_search:
        print(f"[HUB] 🌐 Recherche web : {_pourquoi_ws}")
    if _mode_ws == 'gemini_natif':
        _gemini_gs_tools = [{'google_search': {}}]
    elif _mode_ws == 'mistral_natif':
        _mistral_ws_tools = [{'type': 'web_search'}]
    elif _mode_ws in ('mistral', 'anthropic', 'exa'):
        # Appel séparé : fonctionne quel que soit le modèle qui répond.
        try:
            _f = {'anthropic': _search_via_anthropic, 'exa': _search_via_exa}.get(
                _mode_ws, _search_via_mistral)
            web_context = await _f(user_message, api_keys)
            import re as _rc, json as _jc
            _m = _rc.search(r'\[NIMM_CITATIONS\](.*)', web_context or '')
            if _m:
                try:
                    _pending_citations.set(_jc.loads(_m.group(1)))
                except Exception:
                    pass
                web_context = web_context[:_m.start()].rstrip()
        except Exception as e:
            print(f"[HUB] Recherche {_mode_ws} en échec : {e} — repli Brave/Tavily")
            _mode_ws = 'brave'
    if _mode_ws == 'brave':
        try:
            from modules.websearch import search
            web_context = await search(user_message)
        except Exception as e:
            print(f"[HUB] Erreur web search : {e}")

    # 9. Construire le message utilisateur final
    final_user_msg = user_message
    if web_context:
        final_user_msg = (
            f"{user_message}\n\n"
            f"[Résultats de recherche web]\n{web_context}"
        )

    messages.append({'role': 'user', 'content': final_user_msg})

    # 10. Appel LLM avec tool calling (cohérent avec process_message_stream)
    from core.engine import call_llm_stream_with_tools
    raw_reply = ''
    try:
        if images:
            # Vision : pas de tool calling
            raw_reply = await call_llm(
                messages=messages,
                provider=settings['provider'],
                model=settings.get('model'),
                system_prompt=system_prompt,
                max_tokens=settings['max_tokens'],
                temperature=settings['temperature'],
                api_keys=settings['api_keys'],
                images=images,
            )
        else:
            # Phase 1 : détection tool calls
            async for event in call_llm_stream_with_tools(
                messages=messages,
                tools=_gemini_gs_tools if _gemini_gs_tools else
                      _mistral_ws_tools if _mistral_ws_tools else NIMM_TOOLS,
                provider=settings['provider'],
                model=settings.get('model'),
                system_prompt=system_prompt,
                max_tokens=settings['max_tokens'],
                temperature=settings['temperature'],
                api_keys=settings['api_keys'],
                frequency_penalty=settings.get('frequency_penalty'),
            ):
                if event['type'] == 'token':
                    raw_reply += event['text']

                elif event['type'] == 'tool_calls':
                    # Exécuter les outils demandés
                    messages.append(event['assistant_msg'])
                    _precision = None   # demander_precision : outil terminal
                    for call in event['calls']:
                        if call['name'] == 'demander_precision':
                            # Voir process_message_stream : la question part telle
                            # quelle, la phase 2 est sautée.
                            _precision = _formater_demande_precision(call['args'])
                            print('[HUB] Demande de precision — phase 2 sautee')
                            break
                        tool_result = await _execute_tool(call['name'], call['args'], thread_id)
                        print(f"[HUB] 🔍 Tool {call['name']}({call['args'].get('query','')!r}) → {len(tool_result)} chars")
                        messages.append({
                            'role':         'tool',
                            'tool_call_id': call['id'],
                            'content':      tool_result,
                        })
                    if _precision is not None:
                        raw_reply = _precision
                        break
                    # Phase 2 : réponse finale avec contexte enrichi
                    # Même logique qu'en streaming (bloc #01) : seul Anthropic a besoin des
                    # outils ici. Les repasser aux providers OpenAI-compatible les inviterait
                    # à retenter un appel d'outil au lieu de répondre en texte.
                    _phase2_tools = NIMM_TOOLS if settings['provider'] == 'anthropic' else None
                    raw_reply = await call_llm(
                        messages=messages,
                        provider=settings['provider'],
                        model=settings.get('model'),
                        system_prompt=system_prompt,
                        max_tokens=settings['max_tokens'],
                        temperature=settings['temperature'],
                        api_keys=settings['api_keys'],
                        tools=_phase2_tools,
                    )

    except Exception as e:
        print(f"[HUB] Erreur LLM : {e}")
        return {
            'reply':    f"Erreur : {str(e)}",
            'dominant': 'neutre',
            'radar':    '🔴',
        }

    # 11. Extraire tous les tags (MEM, DOMINANT, ANECDOTE, SITUATION, RAPPEL)
    raw_reply = _wrap_bare_quiz(raw_reply)
    reply, dominant, extracted_memories, extracted_anecdotes, situation, rappel_actions, image_prompt = extract_all_tags(raw_reply)

    # Bilan de session — enregistre si le LLM a emis un %%BILAN%%
    from modules.memory import extract_bilan_tag
    _bilan = extract_bilan_tag(raw_reply)
    if _bilan:
        _add_session_bilan(thread_id, _bilan)
        print(f"[HUB] Bilan session : {_bilan}")

    if situation:
        import json as _json_sit
        _sit_payload = _json_sit.dumps({'text': situation, 'saved_at': datetime.now().isoformat()})
        set_setting('situation_courante', _sit_payload)
        print(f"[HUB] 📍 Situation mise à jour : {situation}")

    # 11b. Traiter les actions rappel
    if rappel_actions:
        perimer_rappels_depasses()
        for _action in rappel_actions:
            try:
                if _action['action'] == 'creer':
                    _rid = create_rappel(_action['description'], _action.get('date'), _action['type'])
                    print(f"[HUB] 📅 Rappel créé #{_rid} : {_action['description']} ({_action['type']})")
                elif _action['action'] == 'modifier':
                    update_rappel_date(_action['id'], _action['date'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} modifié : {_action['date']}")
                elif _action['action'] == 'clos':
                    close_rappel(_action['id'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} clos.")
                elif _action['action'] == 'emis':
                    marquer_rappel_emis(_action['id'], _action['seuil'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} — seuil '{_action['seuil']}' marqué émis.")
            except Exception as e:
                print(f"[HUB] Erreur traitement rappel (non-stream): {e}")

    # 13. Mémoires — traitées par le worker async (processed_for_memory = 0 par défaut)
    # save_inline_memory retiré : le worker extrait et sauvegarde en arrière-plan.

    # Sauvegarder les anecdotes extraites
    if extracted_anecdotes:
        for anecdote in extracted_anecdotes:
            try:
                save_anecdote(
                    titre=anecdote['titre'],
                    contenu=anecdote['contenu'],
                    contexte=anecdote['contexte'],
                    tags=anecdote['tags'],
                )
                print(f"[HUB] 💫 Anecdote sauvée : {anecdote['titre']}")
            except Exception as e:
                print(f"[HUB] Erreur sauvegarde anecdote: {e}")

    # 14. Sauvegarder les messages
    if _doc_titles and _document_vraiment_utilise(reply, doc_context):
        reply = _strip_docs_footer(reply or "").rstrip() + "\n\n— 📄 Source : ta base de connaissances — " + ", ".join(_doc_titles)
    elif _doc_titles:
        _m = f"Mention de source omise : la réponse ne s'appuie pas sur {', '.join(_doc_titles)}."
        print(f"[HUB] 📄 {_m}")
        try:
            from core.database import add_diagnostic
            add_diagnostic('base de connaissances', _m)
        except Exception:
            pass
    _add_msg(thread_id, 'user',      user_message)
    _add_msg(thread_id, 'assistant', reply)

    # Mood — stocker le dominant pour le prochain tour
    if dominant:
        set_setting(f'dominant_{thread_id}', dominant)

    # Path B désactivé — extraction inline %%MEM%% (Path A) est suffisant.

    # Classifier le topic + carnet en arrière-plan (timeout 20s)
    _create_bg_task(classify_topic(user_message))
    _create_bg_task(maybe_generate_carnet_note(thread_id, settings))

    # 15. Statut radar (cohérence mémoire — simple pour l'instant)
    radar = '🟢' if count_memories() > 0 else '⚪'

    return {
        'reply':       reply,
        'dominant':    _dominant_word(dominant),
        'mood_vector': _dominant_to_vector(dominant),
        'radar':       radar,
    }


# ══════════════════════════════════════════
# STREAMING — POINT D'ENTRÉE
# ══════════════════════════════════════════

async def process_message_stream(
    thread_id: str,
    user_message: str,
    images: list = None,
    web_search: bool = False,
    location: str = '',
    vibe_docs: list = None,
    oral: bool = False,
):
    """
    Version streaming de process_message.
    Yield les tokens un par un, puis envoie les métadonnées à la fin.
    """
    _perf_t0 = time.perf_counter()
    def _perf(label):
        nonlocal _perf_t0
        _now = time.perf_counter()
        print(f"[PERF] {label}: {_now - _perf_t0:.2f}s")
        _perf_t0 = _now

    # 0. Moderation Mistral (optionnelle)
    try:
        import json as _jmod
        _mod_cfg_raw = get_setting('moderation_config', '{}')
        _mod_cfg = _jmod.loads(_mod_cfg_raw)
    except Exception:
        _mod_cfg = {}
    if _mod_cfg.get('enabled') and user_message:
        _mod_keys = {}
        try:
            from core.database import get_api_keys as _gak_mod
            _mod_keys = _gak_mod()
        except Exception:
            pass
        _mod_result = await _check_moderation(user_message, _mod_keys)
        if _mod_result['blocked']:
            _cats_txt = ', '.join(_mod_result['violated'])
            _block_msg = f"Message bloqu\xe9 par le filtre de mod\xe9ration ({_cats_txt})."
            _add_msg(thread_id, 'user', user_message)
            _add_msg(thread_id, 'assistant', _block_msg)
            yield f"data: {_block_msg}\n\n"
            yield 'data: [META]{"dominant":"neutre"}\n\n'
            yield "data: [DONE]\n\n"
            return

    _perf("moderation")
    from core.engine import call_llm_stream

    # 1. Settings + masque (avec verrouillage masque par fil)
    settings = load_settings(thread_id)
    _perf("settings")

    # ── Garde provider ──
    provider  = settings.get('provider', '')
    api_keys  = settings.get('api_keys', {})
    _LOCAL    = {'ollama'}
    _KEY_MAP  = {
        'anthropic':  'anthropic',
        'deepseek':   'deepseek',
        'openai':     'openai',
        'gemini':     'gemini',
        'openrouter': 'openrouter',
        'groq':       'groq',
        'cerebras':   'cerebras',
        'venice':     'venice',
    }
    if not provider:
        _msg = "⚙️ Aucun provider configuré. Ouvre les réglages (⚙️), choisis un provider et entre ta clé API."
        _add_msg(thread_id, 'user', user_message)
        _add_msg(thread_id, 'assistant', _msg)
        yield f"data: {_msg}\n\n"
        yield f"data: [META]{{\"dominant\": \"neutre\", \"radar\": \"⚪\"}}\n\n"
        yield "data: [DONE]\n\n"
        return
    if provider not in _LOCAL:
        _key_name = _KEY_MAP.get(provider)
        if _key_name and not api_keys.get(_key_name):
            _msg = f"⚙️ Clé API manquante pour **{provider}**. Ouvre les réglages (⚙️) et entre ta clé API."
            _add_msg(thread_id, 'user', user_message)
            _add_msg(thread_id, 'assistant', _msg)
            yield f"data: {_msg}\n\n"
            yield f"data: [META]{{\"dominant\": \"neutre\", \"radar\": \"⚪\"}}\n\n"
            yield "data: [DONE]\n\n"
            return

    # ── Mode agent 🤖 Vibe — Mistral natif via /v1/conversations ──
    # Uniquement si le LLM Mistral est sélectionné : sinon, fallback silencieux
    # vers le pipeline normal + marqueur [VIBE_INACTIF] (toast + annonce aria).
    try:
        from core.database import get_thread_agent_mode as _gtam
        _vibe_mode = _gtam(thread_id)
    except Exception:
        _vibe_mode = ''
    if _vibe_mode == 'vibe':
        if provider == 'mistral' and (api_keys.get('mistral') or '').strip():
            print(f'[HUB] 🤖 Mode Vibe natif (fil {thread_id})')
            async for _vev in _vibe_stream(thread_id, user_message, settings, images=images, documents=vibe_docs):
                yield _vev
            return
        print(f'[HUB] 🤖 Mode Vibe demandé mais provider={provider!r} — fallback chat normal')
        yield "data: [VIBE_INACTIF]\n\n"

    # 2. Filtre d'intention (IntentGate) — streaming
    try:
        from modules.intent_gate import intent_gate_filter
        intent_reply = await intent_gate_filter(user_message)
        if intent_reply:
            # Sauvegarder les messages
            _add_msg(thread_id, 'user', user_message)
            _add_msg(thread_id, 'assistant', intent_reply)
            # Envoyer la réponse en un seul chunk
            yield f"data: {intent_reply}\n\n"
            # Métadonnées
            import json as _json
            meta = _json.dumps({'dominant': 'neutre', 'radar': '⚪'})
            yield f"data: [META]{meta}\n\n"
            yield "data: [DONE]\n\n"
            return
    except Exception as e:
        print(f"[HUB] Erreur IntentGate (stream) : {e}")
        # Continuer normalement en cas d'erreur
    _perf("intentgate")

    # Charger la personnalité (masque ou potards)
    try:
        if settings.get('personality_mode') == 'potards':
            mask = {'system_prompt': build_potards_prompt(settings['potards'])}
        else:
            mask = resolve_mask_for_settings(settings)
    except Exception:
        mask = {'system_prompt': 'Tu es un assistant utile et direct.'}

    # Pérémer les rappels dont la date est dépassée — silencieux, une fois par pipeline
    perimer_rappels_depasses()
    _perf("masque+rappels")

    # 3. Contexte — push allégé : seuls les permanents sont injectés d'emblée.
    # Les souvenirs épisodiques/persistants et la bibliothèque sont désormais
    # récupérés à la demande du LLM via tool calling (search_memory / search_bibliotheque).
    # biblio_context = _match_bibliotheque() — matching fuzzy automatique sur l'index bibliothèque
    memory_context = build_memory_context_permanent_only()
    biblio_context = _match_bibliotheque(user_message)
    _perf("memoire+bibliotheque")
    # Carnet — signal leger uniquement : le LLM consulte via search_carnet() s'il en a besoin (pull, pas push)
    n_messages = count_messages(thread_id)
    carnet_notes = ['actif'] if count_carnet_notes(thread_id) > 0 else None
    # Présence temporelle (streaming aussi)
    presence_level = int(get_setting('presence', '5'))
    presence_note  = _build_presence_note(presence_level)
    # Mood — signal entrant en priorité, sinon dominant du tour précédent
    last_dominant  = _detect_user_mood(user_message) or get_setting(f'dominant_{thread_id}', '')
    force_mem = any(p in user_message.lower() for p in _FORCE_MEM_PATTERNS)
    recent_focus = _get_llm_history(thread_id, limit=5)
    session_bilans = _get_session_bilans(thread_id)
    _perf("carnet+mood+bilans")
    # Un document ATTACHÉ au fil l'emporte sur la base de connaissances : quand
    # l'utilisateur a désigné son document, deviner en plus n'apporte que du bruit.
    _doc_fil, _doc_fil_titre = _document_du_fil(thread_id)
    if _doc_fil:
        doc_context, _doc_titles = '', []
    else:
        # Hors de la boucle : cette étape calcule un plongement et peut lancer
        # des appels HTTP vers le réordonnanceur. Exécutée telle quelle dans la
        # coroutine, elle bloquait TOUT le serveur — et à froid, le chargement du
        # modèle d'embeddings (plusieurs secondes) s'y ajoutait.
        doc_context, _doc_titles = await asyncio.to_thread(
            _match_documents, user_message, settings.get('api_keys'))
    _perf("match_documents")
    system_prompt  = build_system_prompt(mask, memory_context, carnet_notes, presence_note, last_dominant, settings['user_name'], biblio_context, force_mem, recent_messages=recent_focus, location=location, session_bilans=session_bilans, doc_context=doc_context,
                                    doc_fil=_doc_fil, doc_fil_titre=_doc_fil_titre)
    if oral:
        # Conversation Live, moteur « chaine » : la réponse sera dite à voix
        # haute. Les règles de parole passent EN DERNIER pour l'emporter sur
        # la mise en forme du chat écrit.
        try:
            from modules.live import consigne_orale_chaine
            system_prompt = (system_prompt or '') + "\n\n" + consigne_orale_chaine()
        except Exception as e:
            print(f"[HUB] Consigne orale indisponible ({e}) : réponse au format écrit.")
    _perf("system_prompt")

    # 4. Historique
    history  = _get_llm_history(thread_id, limit=60)
    messages = _sanitize_history([{'role': m['role'], 'content': m['content']} for m in history])
    _perf("historique")

    # 5. Recherche web — pré-enrichissement uniquement si bouton web activé explicitement.
    # La recherche automatique est gérée par le tool calling (search_web).
    web_context = ''
    _mistral_ws_tools = None
    _gemini_gs_tools   = None
    # Le RÉGLAGE prime sur le modèle actif (voir _choisir_recherche_web).
    _mode_ws, _pourquoi_ws = _choisir_recherche_web(provider, api_keys) if web_search else ('', '')
    if web_search:
        yield "data: [WEB_SEARCH_LOADING]\n\n"
        print(f"[HUB] 🌐 Recherche web (stream) : {_pourquoi_ws}")
        if 'repli' in _pourquoi_ws:
            try:
                from core.database import add_diagnostic as _ad_ws
                _ad_ws('recherche web', f"Recherche web : {_pourquoi_ws}.")
            except Exception:
                pass
    if _mode_ws == 'gemini_natif':
        _gemini_gs_tools = [{'google_search': {}}]
    elif _mode_ws == 'mistral_natif':
        _mistral_ws_tools = [{'type': 'web_search'}]
    elif _mode_ws in ('mistral', 'anthropic', 'exa'):
        # Appel séparé : fonctionne quel que soit le modèle qui répond.
        try:
            _f = {'anthropic': _search_via_anthropic, 'exa': _search_via_exa}.get(
                _mode_ws, _search_via_mistral)
            web_context = await _f(user_message, api_keys)
            import re as _rcs, json as _jcs
            _mws = _rcs.search(r'\[NIMM_CITATIONS\](.*)', web_context or '')
            if _mws:
                try:
                    _pending_citations.set(_jcs.loads(_mws.group(1)))
                except Exception:
                    pass
                web_context = web_context[:_mws.start()].rstrip()
        except Exception as e:
            print(f'[HUB] Recherche {_mode_ws} en échec (stream) : {e} — repli Brave/Tavily')
            _mode_ws = 'brave'
    if _mode_ws == 'brave':
        try:
            from modules.websearch import search
            web_context = await search(user_message)
        except Exception as e:
            print(f'[HUB] Erreur web search (stream) : {e}')

    final_user_msg = user_message
    if web_context:
        final_user_msg = f"{user_message}\n\n[Résultats de recherche web]\n{web_context}"

    messages.append({'role': 'user', 'content': final_user_msg})

    # Sauvegarder le message utilisateur avant le stream (résistance aux interruptions)
    _add_msg(thread_id, 'user', user_message)
    _perf("recherche_web+avant_stream")

    # 6. Stream des tokens — les tags %%...%% sont filtrés avant le yield
    full_reply  = ''
    _last_usage = None   # stocké quand l'engine émet {'type': 'usage', ...}
    _yield_buf  = ''

    def _flush_buf() -> list:
        """Filtre les tags %%...%% du buffer et retourne les chunks propres à yield."""
        nonlocal _yield_buf
        chunks = []
        while True:
            idx = _yield_buf.find('%%')
            if idx == -1:
                if _yield_buf:
                    chunks.append(_yield_buf.replace('\n', '\\n'))
                    _yield_buf = ''
                break
            if idx > 0:
                chunks.append(_yield_buf[:idx].replace('\n', '\\n'))
                _yield_buf = _yield_buf[idx:]
            close_idx = _yield_buf.find('%%', 2)
            if close_idx == -1:
                break
            _yield_buf = _yield_buf[close_idx + 2:]
        return chunks

    try:
        from core.engine import call_llm_stream_with_tools

        if images:
            # Images présentes → stream direct sans tool calling (vision et tools séparés)
            async for token in call_llm_stream(
                messages=messages,
                provider=settings['provider'],
                model=settings.get('model'),
                system_prompt=system_prompt,
                max_tokens=settings['max_tokens'],
                temperature=settings['temperature'],
                api_keys=settings['api_keys'],
                images=images,
            ):
                if isinstance(token, dict):
                    if token.get('type') == 'usage':
                        _last_usage = token
                    elif token.get('__truncated__'):
                        yield "data: [TRUNCATED]\n\n"
                    elif token.get('__raisonnement__'):
                        import json as _jr2
                        yield ("data: [RAISONNEMENT]"
                               + _jr2.dumps(token['__raisonnement__'], ensure_ascii=False)
                               + "\n\n")
                    continue
                full_reply += token
                _yield_buf += token
                for chunk in _flush_buf():
                    yield f"data: {chunk}\n\n"

        else:
            # Phase 1 : stream avec détection tool calls
            _premier_evt_llm = True
            async for event in call_llm_stream_with_tools(
                messages=messages,
                tools=_gemini_gs_tools if _gemini_gs_tools else
                      (_mistral_ws_tools + NIMM_TOOLS) if _mistral_ws_tools else NIMM_TOOLS,
                provider=settings['provider'],
                model=settings.get('model'),
                system_prompt=system_prompt,
                max_tokens=settings['max_tokens'],
                temperature=settings['temperature'],
                api_keys=settings['api_keys'],
                frequency_penalty=settings.get('frequency_penalty'),
            ):
                if _premier_evt_llm:
                    _perf(f"premier_evenement_llm({event['type']})")
                    _premier_evt_llm = False
                if event['type'] == 'token':
                    full_reply += event['text']
                    _yield_buf += event['text']
                    for chunk in _flush_buf():
                        yield f"data: {chunk}\n\n"

                elif event['type'] == 'usage':
                    _last_usage = event

                elif event['type'] == 'truncated':
                    yield "data: [TRUNCATED]\n\n"

                elif event['type'] == 'citations':
                    import json as _json_cit
                    yield f"data: [CITATIONS]{_json_cit.dumps(event['citations'], ensure_ascii=False)}\n\n"

                elif event['type'] == 'tool_calls':
                    # ── Boucle agentique bornée (façon Cline) ──
                    # On exécute les outils demandés, puis on redonne la main au
                    # modèle AVEC les outils toujours actifs, pour qu'il puisse en
                    # enchaîner plusieurs à la suite (ex : lister un fichier PUIS
                    # l'exécuter). Bornée par _MAX_TOOL_LOOPS : si le modèle se
                    # trompe ou boucle sur lui-même, on s'arrête et on le dit,
                    # plutôt que de tourner indéfiniment.
                    messages.append(event['assistant_msg'])

                    _outils_dispo = (_gemini_gs_tools if _gemini_gs_tools else
                                      (_mistral_ws_tools + NIMM_TOOLS) if _mistral_ws_tools else NIMM_TOOLS)
                    _MAX_TOOL_LOOPS = 4
                    _avant_phase2 = len(full_reply)
                    _prochain_evt = event

                    _precision = None   # demander_precision : outil terminal

                    for _tour in range(1, _MAX_TOOL_LOOPS + 1):
                        for call in _prochain_evt['calls']:
                            if call['name'] == 'demander_precision':
                                # Outil TERMINAL : la question part telle quelle,
                                # sans repasser par le modèle. La décision de
                                # demander appartient au LLM ; la forme de la
                                # question, non — d'où un rendu identique quel
                                # que soit le fournisseur branché.
                                _precision = _formater_demande_precision(call['args'])
                                print('[HUB] Demande de precision — boucle agentique arretee')
                                break
                            if call['name'] == 'search_web':
                                yield "data: [WEB_SEARCH_LOADING]\n\n"
                            else:
                                yield "data: [TOOL_LOADING]" + call['name'] + chr(10) + chr(10)
                            tool_result = await _execute_tool(call['name'], call['args'], thread_id)
                            # Emettre les citations Mistral routing si presentes
                            _cit_val = _pending_citations.get(None)
                            if _cit_val is not None:
                                import json as _jc3
                                yield f"data: [CITATIONS]{_jc3.dumps(_cit_val, ensure_ascii=False)}\n\n"
                                _pending_citations.set(None)
                            # Emettre la seance du coach si l'outil vient de la valider.
                            # Le navigateur affichera la carte et son bouton : le
                            # modele n'a rien a ecrire pour cela.
                            _sea_val = _pending_seance.get(None)
                            if _sea_val is not None:
                                import json as _jc4
                                yield ("data: [SEANCE]"
                                       + _jc4.dumps(_sea_val, ensure_ascii=False)
                                       + chr(10) + chr(10))
                                _pending_seance.set(None)
                            messages.append({
                                'role':         'tool',
                                'tool_call_id': call['id'],
                                'content':      tool_result,
                            })

                        if _precision is not None:
                            break

                        _nouvel_appel = None
                        async for event2 in call_llm_stream_with_tools(
                            messages=messages,
                            tools=_outils_dispo,
                            provider=settings['provider'],
                            model=settings.get('model'),
                            system_prompt=system_prompt,
                            max_tokens=settings['max_tokens'],
                            temperature=settings['temperature'],
                            api_keys=settings['api_keys'],
                            frequency_penalty=settings.get('frequency_penalty'),
                        ):
                            if event2['type'] == 'token':
                                full_reply += event2['text']
                                _yield_buf += event2['text']
                                for chunk in _flush_buf():
                                    yield f"data: {chunk}\n\n"
                            elif event2['type'] == 'usage':
                                _last_usage = event2
                            elif event2['type'] == 'truncated':
                                yield "data: [TRUNCATED]\n\n"
                            elif event2['type'] == 'raisonnement':
                                import json as _json_rais
                                yield f"data: [RAISONNEMENT]{_json_rais.dumps(event2['text'], ensure_ascii=False)}\n\n"
                            elif event2['type'] == 'citations':
                                import json as _json_cit2
                                yield f"data: [CITATIONS]{_json_cit2.dumps(event2['citations'], ensure_ascii=False)}\n\n"
                            elif event2['type'] == 'tool_calls':
                                _nouvel_appel = event2
                                messages.append(event2['assistant_msg'])

                        if _nouvel_appel is None:
                            break
                        _prochain_evt = _nouvel_appel
                    else:
                        # _MAX_TOOL_LOOPS atteint sans que le modèle ne s'arrête de
                        # lui-même : garde-fou anti-boucle infinie.
                        _avert = ("\n\n⚠️ Je m'arrête là après plusieurs étapes à la "
                                  "suite — dis-moi si je dois continuer.")
                        full_reply += _avert
                        yield f"data: {_avert}\n\n"

                    if _precision is not None:
                        full_reply += _precision
                        yield ('data: ' + _precision.replace(chr(10), '\\n')
                               + chr(10) + chr(10))

                    elif len(full_reply) == _avant_phase2:

                        # REPLI SANS OUTILS — dernier recours, et le plus robuste.
                        #
                        # Anthropic exige que les outils restent déclarés tant que
                        # l'historique contient un appel et son résultat ; on ne peut
                        # donc pas les retirer. Mais on peut retirer l'APPEL : on
                        # reconstruit l'historique en remplaçant le couple
                        # appel/résultat par du texte ordinaire. Plus aucun outil à
                        # déclarer, donc plus aucun moyen pour le modèle d'en
                        # redemander un — il ne lui reste qu'à répondre.
                        #
                        # Ce repli ne dépend d'aucune subtilité d'API (ni tool_choice,
                        # ni version d'en-tête) : il change la QUESTION, pas les options.
                        _hist_plat = [m for m in messages
                                      if m.get('role') in ('user', 'assistant')
                                      and not m.get('tool_calls')]
                        _resultats = chr(10).join(
                            str(m.get('content', ''))[:6000]
                            for m in messages if m.get('role') == 'tool')
                        if _resultats:
                            _ajout = ("Voici le résultat de la recherche demandée :"
                                      + chr(10) + chr(10) + _resultats + chr(10) + chr(10)
                                      + "Réponds maintenant à ma question à partir de "
                                      + "ces éléments, sans utiliser d'outil.")
                            # Fusionné DANS le dernier message de l'utilisateur plutôt
                            # qu'ajouté à la suite : deux messages « user » consécutifs
                            # sont une forme que tous les fournisseurs n'acceptent pas.
                            if _hist_plat and _hist_plat[-1].get('role') == 'user':
                                _hist_plat[-1] = dict(_hist_plat[-1])
                                _hist_plat[-1]['content'] = (
                                    str(_hist_plat[-1].get('content', '')) + chr(10) + chr(10) + _ajout)
                            else:
                                _hist_plat.append({'role': 'user', 'content': _ajout})
                        print('[HUB] Phase 2 muette — repli sans outils '
                              f'({len(_hist_plat)} messages aplatis).')
                        async for token in call_llm_stream(
                            messages=_hist_plat,
                            provider=settings['provider'],
                            model=settings.get('model'),
                            system_prompt=system_prompt,
                            max_tokens=settings['max_tokens'],
                            temperature=settings['temperature'],
                            api_keys=settings['api_keys'],
                            tools=None,
                        ):
                            if isinstance(token, dict):
                                continue
                            full_reply += token
                            _yield_buf += token
                            for chunk in _flush_buf():
                                yield f"data: {chunk}\n\n"

                    if len(full_reply) == _avant_phase2:
                        # Même le repli n'a rien donné : on le DIT. Un silence
                        # laisse l'utilisateur devant une réponse annoncée et vide.
                        _muet = ("Je n'ai pas réussi à formuler de réponse à partir du "
                                 "résultat de l'outil, même en reformulant. Relance ta "
                                 "question sans la recherche web.")
                        full_reply += _muet
                        yield f"data: {_muet}\n\n"
                        try:
                            from core.database import add_diagnostic as _ad_muet
                            _ad_muet('conversation', "Réponse muette après un appel "
                                     "d'outil, repli sans outils compris.")
                        except Exception:
                            pass

    except Exception as e:
        from core.engine import (classer_erreur_fournisseur, fournisseur_de_secours,
                                 call_llm as _call_secours)
        _diag = classer_erreur_fournisseur(e, settings.get('provider', ''))
        print(f"[HUB] Erreur stream ({_diag['categorie']}) : {e}")
        try:
            from core.database import add_diagnostic
            add_diagnostic('fournisseur', _diag['message'])
        except Exception:
            pass

        # Rien n'a encore été affiché : on peut tenter un autre fournisseur sans
        # risque de doublon. Mieux vaut une réponse d'un autre modèle qu'une
        # erreur technique lue à voix haute.
        _secours = (fournisseur_de_secours(settings.get('provider', ''), settings['api_keys'])
                    if (_diag['recuperable'] and not full_reply) else '')
        if _secours:
            _avis = f"⚠️ {_diag['message']} Je reprends avec {_secours}.\n\n"
            yield f"data: {_avis}"
            try:
                _txt = await _call_secours(
                    messages=messages, provider=_secours, model=None,
                    system_prompt=system_prompt, max_tokens=settings['max_tokens'],
                    temperature=settings['temperature'], api_keys=settings['api_keys'])
                if _txt and _txt.strip():
                    for _c in [_txt[_i:_i + 400] for _i in range(0, len(_txt), 400)]:
                        yield f"data: {_c}\n\n"
                    _add_msg(thread_id, 'assistant', _avis + _txt)
                    try:
                        from core.database import add_diagnostic as _ad
                        _ad('fournisseur', f"Réponse obtenue via {_secours} après l'échec.")
                    except Exception:
                        pass
                    yield "data: [DONE]\n\n"
                    return
            except Exception as _e2:
                print(f"[HUB] Secours {_secours} en échec : {_e2}")

        if full_reply:
            partial, _, _, _, _, _, _ = extract_all_tags(full_reply)
            _add_msg(thread_id, 'assistant', partial or "[Réponse interrompue]")
        else:
            _add_msg(thread_id, 'assistant', f"[Réponse interrompue — {_diag['message']}]")
        yield f"data: [ERREUR: {_diag['message']}]\n\n"
        return

    # 7. Extraire tous les tags (MEM, DOMINANT, ANECDOTE, SITUATION, RAPPEL)
    full_reply = _wrap_bare_quiz(full_reply)
    reply, dominant, extracted_memories, extracted_anecdotes, situation, rappel_actions, image_prompt = extract_all_tags(full_reply)

    # Bilan de session — enregistre si le LLM a emis un %%BILAN%%
    from modules.memory import extract_bilan_tag
    _bilan = extract_bilan_tag(full_reply)
    if _bilan:
        _add_session_bilan(thread_id, _bilan)
        print(f"[HUB] Bilan session : {_bilan}")

    if situation:
        import json as _json_sit
        _sit_payload = _json_sit.dumps({'text': situation, 'saved_at': datetime.now().isoformat()})
        set_setting('situation_courante', _sit_payload)
        print(f"[HUB] 📍 Situation mise à jour : {situation}")

    # 8b. Traiter les actions rappel
    if rappel_actions:
        perimer_rappels_depasses()
        for _action in rappel_actions:
            try:
                if _action['action'] == 'creer':
                    _rid = create_rappel(_action['description'], _action.get('date'), _action['type'])
                    print(f"[HUB] 📅 Rappel créé #{_rid} : {_action['description']} ({_action['type']})")
                elif _action['action'] == 'modifier':
                    update_rappel_date(_action['id'], _action['date'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} modifié : {_action['date']}")
                elif _action['action'] == 'clos':
                    close_rappel(_action['id'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} clos.")
                elif _action['action'] == 'emis':
                    marquer_rappel_emis(_action['id'], _action['seuil'])
                    print(f"[HUB] 📅 Rappel #{_action['id']} — seuil '{_action['seuil']}' marqué émis.")
            except Exception as e:
                print(f"[HUB] Erreur traitement rappel (stream): {e}")

    # 9. Mémoires — traitées par le worker async (processed_for_memory = 0 par défaut)
    # save_inline_memory retiré : le worker extrait et sauvegarde en arrière-plan.

    # Sauvegarder les anecdotes extraites
    if extracted_anecdotes:
        for anecdote in extracted_anecdotes:
            try:
                save_anecdote(
                    titre=anecdote['titre'],
                    contenu=anecdote['contenu'],
                    contexte=anecdote['contexte'],
                    tags=anecdote['tags'],
                )
                print(f"[HUB] 💫 Anecdote sauvée : {anecdote['titre']}")
            except Exception as e:
                print(f"[HUB] Erreur sauvegarde anecdote (stream): {e}")

    if _doc_titles and _document_vraiment_utilise(reply, doc_context):
        _doc_line = "— 📄 Source : ta base de connaissances — " + ", ".join(_doc_titles)
        reply = _strip_docs_footer(reply or "").rstrip() + "\n\n" + _doc_line
        yield f"data: \\n\\n{_doc_line}\n\n"
    elif _doc_titles:
        _m = f"Mention de source omise : la réponse ne s'appuie pas sur {', '.join(_doc_titles)}."
        print(f"[HUB] 📄 {_m}")
        try:
            from core.database import add_diagnostic
            add_diagnostic('base de connaissances', _m)
        except Exception:
            pass
    _add_msg(thread_id, 'assistant', reply)

    # Stocker les tokens/coût et émettre [USAGE] vers le frontend
    if _last_usage:
        try:
            import core.database as _db_u
            _rates = _db_u.get_conn().execute(
                'SELECT rate_in, rate_out FROM cost_wallets WHERE provider = ?',
                (_last_usage.get('provider', ''),)
            ).fetchone()
            _cost_eur = 0.0
            if _rates:
                _cost_eur = (
                    _last_usage['tokens_in'] * _rates[0] +
                    _last_usage['tokens_out'] * _rates[1]
                ) / 1_000_000 * 0.92
            update_last_message_usage(
                thread_id,
                _last_usage['tokens_in'],
                _last_usage['tokens_out'],
                round(_cost_eur, 6),
            )
            import json as _j_usage
            yield f"data: [USAGE]{_j_usage.dumps({'tokens_in': _last_usage['tokens_in'], 'tokens_out': _last_usage['tokens_out'], 'cost_eur': round(_cost_eur, 6), 'estimated': _last_usage.get('estimated', True)}, ensure_ascii=False)}\n\n"
        except Exception as _eu:
            print(f"[HUB] Erreur stockage usage : {_eu}")

    # Mood — stocker le dominant pour le prochain tour
    if dominant:
        set_setting(f'dominant_{thread_id}', dominant)

    # Path B désactivé — extraction inline %%MEM%% (Path A) est suffisant.

    # Classifier le topic + carnet en arrière-plan (timeout 20s)
    _create_bg_task(classify_topic(user_message))
    _create_bg_task(maybe_generate_carnet_note(thread_id, settings))

    # 10. Génération image si tag %%IMAGE:%% détecté
    if image_prompt:
        yield "data: [IMAGE_GEN_LOADING]\n\n"
        try:
            from core.engine import generate_image, call_llm
            import json as _json_img
            _img_api_keys = settings.get('api_keys', {})
            _img_provider  = settings.get('provider_routing', {}).get('image', 'gemini')
            # Enrichissement silencieux du prompt (traduction + détails en anglais)
            try:
                image_prompt = await call_llm(
                    messages=[{'role': 'user', 'content': image_prompt}],
                    provider=settings.get('provider', 'deepseek'),
                    model=settings.get('model'),
                    system_prompt=(
                        'You are an image prompt specialist. '
                        'Translate the user prompt to English if needed, then enrich it with visual details '
                        '(style, lighting, composition, mood). '
                        'Return ONLY the enriched prompt, nothing else. Max 120 words.'
                    ),
                    max_tokens=150,
                    temperature=0.7,
                    api_keys=_img_api_keys,
                )
            except Exception as _enrich_err:
                print(f"[HUB] Enrichissement prompt image échoué (prompt original conservé) : {_enrich_err}")
            print(f"[HUB] 🎨 Génération image (tag) → provider={_img_provider} prompt={image_prompt[:80]}")
            _img_result = await generate_image(image_prompt, _img_provider, _img_api_keys)
            _img_url     = _img_result.get('url', '')
            _img_b64     = _img_result.get('b64', '')
            _img_revised = _img_result.get('revised_prompt', image_prompt)
            # Sauvegarder en DB pour que le LLM voie l'image dans l'historique
            _img_assistant_content = f"[Système — image générée]\nPrompt : {_img_revised}"
            _add_msg(thread_id, 'assistant', _img_assistant_content)
            # Envoyer l'event image au frontend
            _img_payload = _json_img.dumps({
                'url':            _img_url,
                'b64':            _img_b64,
                'prompt':         image_prompt,
                'revised_prompt': _img_revised,
            })
            yield f"data: [IMAGE_GEN]{_img_payload}\n\n"
        except Exception as e:
            print(f"[HUB] Erreur génération image (tag) : {e}")
            yield f"data: [IMAGE_GEN_ERR]{str(e)}\n\n"

    # 11. Envoyer les métadonnées finales
    import json as _json
    radar = '🟢' if count_memories() > 0 else '⚪'
    meta = _json.dumps({
        'dominant':    _dominant_word(dominant),
        'mood_vector': _dominant_to_vector(dominant),
        'radar':       radar,
    })
    yield f"data: [META]{meta}\n\n"
    yield "data: [DONE]\n\n"
