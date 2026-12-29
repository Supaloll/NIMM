# -*- coding: utf-8 -*-
"""Veille documentaire : recherche par le SENS (Exa) et sujets suivis dans le temps.

DEUX PARTIES, ET UNE IDÉE
1. Un client Exa. Contrairement à Brave ou Tavily, qui cherchent des mots, Exa
   cherche des documents PROCHES PAR LE SENS d'un texte de référence. C'est le
   geste même de la veille : « trouve-moi ce qui ressemble à ça, mais publié
   depuis ».
2. Des sujets de veille : un libellé, un texte de référence, une périodicité.
   Le travailleur de fond les relève à échéance, écarte ce qui a déjà été vu,
   verse les nouveautés dans la base de connaissances et le dit au journal.

POURQUOI ÇA VAUT LE COUP DANS NIMM
NIMM sait déjà planifier (les ricochets) et déjà ingérer des documents. La
veille ne fait que relier les deux : c'est le seul morceau qui manquait pour
qu'une question posée une fois continue de travailler toute seule.

PRUDENCE
Tout ce module échoue en silence et rend des messages en français. Une veille
qui casse ne doit jamais empêcher NIMM de fonctionner.
"""

import json
from datetime import datetime, timedelta

_EXA_BASE = 'https://api.exa.ai'
_DELAI = 30.0
_MAX_SUJETS = 30
_MAX_VUS = 400          # empreintes d'articles déjà vus, par sujet

PERIODES = {
    'quotidienne': 1,
    'hebdomadaire': 7,
    'mensuelle': 30,
}


# ────────────────────────────── client Exa ──────────────────────────────

def _cle_exa(api_keys=None):
    cle = ((api_keys or {}).get('exa') or '').strip()
    if cle:
        return cle
    try:
        from core.database import get_api_keys_effectives
        return (get_api_keys_effectives().get('exa') or '').strip()
    except Exception:
        return ''


def _appel_exa(chemin, corps, api_keys=None):
    """Rend (données, erreur_en_français). Ne lève jamais."""
    import httpx
    cle = _cle_exa(api_keys)
    if not cle:
        return None, "Aucune clé Exa enregistrée dans les réglages."
    try:
        with httpx.Client(timeout=_DELAI) as client:
            r = client.post(f'{_EXA_BASE}/{chemin}', json=corps,
                            headers={'x-api-key': cle, 'Content-Type': 'application/json'})
            if r.status_code in (401, 403):
                return None, "Exa refuse la clé d'API."
            if r.status_code == 429:
                return None, "Quota Exa atteint ou trop d'appels rapprochés."
            if r.status_code >= 400:
                return None, f"Erreur Exa {r.status_code}."
            return r.json(), ''
    except Exception as e:
        return None, f"Exa injoignable ({e})."


def _lire_resultats(data):
    """Normalise la réponse d'Exa en une liste de dicts NIMM.

    Le champ « results » est la forme documentée, mais on accepte aussi une
    liste nue : refuser une variante légitime reviendrait à perdre la veille
    d'une semaine sans le dire.
    """
    if isinstance(data, list):
        brut = data
    elif isinstance(data, dict):
        brut = data.get('results') or data.get('data') or []
    else:
        return []
    sortie = []
    for r in brut:
        if not isinstance(r, dict):
            continue
        sortie.append({
            'titre': (r.get('title') or '').strip() or '(sans titre)',
            'url': (r.get('url') or r.get('id') or '').strip(),
            'date': (r.get('publishedDate') or '')[:10],
            'auteur': (r.get('author') or '').strip(),
            'extrait': ((r.get('summary') or r.get('text') or '')).strip()[:4000],
            'score': r.get('score'),
        })
    return [r for r in sortie if r['url']]


# Les catégories d'Exa filtrent à la SOURCE. « Article de recherche » sur une
# veille scientifique évite des dizaines de billets de blog ; « PDF » ramène des
# documents lisibles hors ligne. Libellés français, valeurs imposées par l'API.
CATEGORIES = {
    '': 'Tout',
    'research paper': 'Articles de recherche',
    'news': 'Actualités',
    'pdf': 'Documents PDF',
    'company': 'Sites d\u2019entreprises ou d\u2019organisations',
    'github': 'Dépôts de code',
    'personal site': 'Sites personnels et blogs',
    'financial report': 'Rapports financiers',
}


def _bloc_contenus(nb_caracteres=2000, question_resume=''):
    """Ce qu'on demande à Exa de rapporter pour chaque résultat.

    Le résumé est le point important pour une écoute à la synthèse vocale :
    plutôt que 2000 caractères de page brute, Exa rend trois phrases répondant
    à LA question posée. On écoute une réponse, pas un site.
    """
    c = {'text': {'maxCharacters': nb_caracteres}}
    if (question_resume or '').strip():
        c['summary'] = {'query': question_resume.strip()[:400]}
    return c


def exa_search(requete, nb=8, depuis_jours=None, domaines_exclus=None,
               categorie='', api_keys=None, resume=True, domaines_inclus=None):
    """Recherche par le sens. Rend (résultats, erreur).

    `resume` fait rédiger par Exa, pour chaque résultat, trois phrases répondant
    à la requête : c'est ce qu'on veut écouter, plutôt qu'un début de page.
    """
    if not (requete or '').strip():
        return [], "Requête vide."
    corps = {'query': requete.strip(), 'numResults': max(1, min(25, int(nb))),
             'type': 'auto',
             'contents': _bloc_contenus(question_resume=requete if resume else '')}
    if depuis_jours:
        corps['startPublishedDate'] = (
            datetime.now() - timedelta(days=int(depuis_jours))).strftime('%Y-%m-%dT00:00:00.000Z')
    if domaines_exclus:
        corps['excludeDomains'] = list(domaines_exclus)
    if domaines_inclus:
        corps['includeDomains'] = list(domaines_inclus)
    if categorie and categorie in CATEGORIES:
        corps['category'] = categorie
    data, err = _appel_exa('search', corps, api_keys)
    return (_lire_resultats(data), '') if not err else ([], err)


def exa_similar(url, nb=8, depuis_jours=None, api_keys=None, categorie=''):
    """Documents proches d'une page donnée — « encore comme celui-ci »."""
    if not (url or '').strip():
        return [], "Aucune adresse fournie."
    corps = {'url': url.strip(), 'numResults': max(1, min(25, int(nb))),
             'contents': _bloc_contenus()}
    if categorie and categorie in CATEGORIES:
        corps['category'] = categorie
    if depuis_jours:
        corps['startPublishedDate'] = (
            datetime.now() - timedelta(days=int(depuis_jours))).strftime('%Y-%m-%dT00:00:00.000Z')
    data, err = _appel_exa('findSimilar', corps, api_keys)
    return (_lire_resultats(data), '') if not err else ([], err)


def exa_lire(urls, nb_caracteres=8000, api_keys=None):
    """Rend le TEXTE PROPRE d'une ou plusieurs pages web.

    Un article lu par un lecteur d'écran depuis un navigateur, c'est aussi les
    menus, les bandeaux de consentement et les encarts publicitaires. Exa rend
    le contenu débarrassé de tout cela — donc directement écoutable, et
    directement versable dans la base de connaissances.
    """
    if isinstance(urls, str):
        urls = [urls]
    urls = [u.strip() for u in (urls or []) if (u or '').strip()]
    if not urls:
        return [], "Aucune adresse fournie."
    data, err = _appel_exa('contents', {'urls': urls[:10],
                                        'text': {'maxCharacters': int(nb_caracteres)}},
                           api_keys)
    if err:
        return [], err
    resultats = _lire_resultats(data)
    if not resultats:
        return [], "Exa n'a rien pu extraire de cette adresse."
    return resultats, ''


# ────────────────────────── sujets de veille ──────────────────────────

def _lire(cle, defaut):
    try:
        from core.database import get_setting
        v = json.loads(get_setting(cle, defaut))
        return v
    except Exception:
        return json.loads(defaut)


def _ecrire(cle, valeur):
    try:
        from core.database import set_setting
        set_setting(cle, json.dumps(valeur, ensure_ascii=False))
        return True
    except Exception:
        return False


def list_sujets():
    v = _lire('veille_sujets', '[]')
    return v if isinstance(v, list) else []


def add_sujet(libelle, requete, periode='hebdomadaire', url_reference='', nb=8,
              categorie=''):
    """Ajoute un sujet suivi. `url_reference` remplace la requête si fournie :
    on cherche alors ce qui RESSEMBLE à cette page."""
    import uuid
    sujets = list_sujets()
    sujet = {
        'id': uuid.uuid4().hex,
        'libelle': (libelle or requete or 'Veille')[:200],
        'requete': (requete or '').strip()[:500],
        'url_reference': (url_reference or '').strip()[:500],
        'periode': periode if periode in PERIODES else 'hebdomadaire',
        'nb': max(1, min(25, int(nb or 8))),
        'categorie': categorie if categorie in CATEGORIES else '',
        'actif': True,
        'cree_le': datetime.now().isoformat(timespec='seconds'),
        'dernier_run': '',
        'dernier_statut': '',
        'nb_trouves': 0,
    }
    sujets.append(sujet)
    _ecrire('veille_sujets', sujets[:_MAX_SUJETS])
    return sujet


_CHAMPS_INSCRIPTIBLES = ('dernier_run', 'dernier_statut', 'nb_trouves',
                         'notifie', 'dernieres_nouveautes', 'dernier_signal')


def update_sujet(sujet_id, **champs):
    """Met à jour un sujet. La liste blanche compte : les sujets créés avant
    l'ajout du signalement n'ont pas encore les champs `notifie` et compagnie,
    et un simple `k in s` les rejetterait en silence."""
    sujets = list_sujets()
    for s in sujets:
        if s.get('id') == sujet_id:
            for k, v in champs.items():
                if k in s or k in _CHAMPS_INSCRIPTIBLES:
                    s[k] = v
            _ecrire('veille_sujets', sujets)
            return s
    return {}


def remove_sujet(sujet_id):
    sujets = [s for s in list_sujets() if s.get('id') != sujet_id]
    _ecrire('veille_sujets', sujets)
    return sujets


def _vus(sujet_id):
    v = _lire('veille_vus_' + sujet_id, '[]')
    return set(v) if isinstance(v, list) else set()


def _marquer_vus(sujet_id, urls):
    deja = list(_vus(sujet_id))
    deja.extend(u for u in urls if u not in deja)
    _ecrire('veille_vus_' + sujet_id, deja[-_MAX_VUS:])


def veille_due(sujet, maintenant=None):
    """Ce sujet doit-il être relevé maintenant ? Fonction PURE, donc testable
    sans horloge ni réseau — le même choix que pour les ricochets planifiés."""
    if not sujet.get('actif', True):
        return False
    maintenant = maintenant or datetime.now()
    jours = PERIODES.get(sujet.get('periode'), 7)
    dernier = (sujet.get('dernier_run') or '').strip()
    if not dernier:
        return True            # jamais relevé : on relève tout de suite
    try:
        d = datetime.fromisoformat(dernier)
    except ValueError:
        return True            # date illisible : on relève plutôt que de bloquer
    if d > maintenant:
        return True            # horloge reculée : ne pas rester coincé des jours
    return (maintenant - d) >= timedelta(days=jours)


def relever_sujet(sujet, api_keys=None, ingerer=True):
    """Relève un sujet : cherche, écarte le déjà-vu, verse le neuf dans la base.

    Rend (nouveautés, message). Le message est écrit pour être écouté, pas lu
    en diagonale.
    """
    sid = sujet.get('id') or ''
    jours = PERIODES.get(sujet.get('periode'), 7)
    # On ratisse un peu plus large que la période : un article publié la veille
    # du dernier relevé n'aurait sinon jamais été vu.
    fenetre = jours * 2
    cat = sujet.get('categorie', '') or ''
    if (sujet.get('url_reference') or '').strip():
        resultats, err = exa_similar(sujet['url_reference'], sujet.get('nb', 8),
                                     fenetre, api_keys, categorie=cat)
    else:
        resultats, err = exa_search(sujet.get('requete', ''), sujet.get('nb', 8),
                                    fenetre, api_keys=api_keys, categorie=cat)
    if err:
        return [], f"Veille « {sujet.get('libelle', '?')} » : {err}"

    deja = _vus(sid)
    nouveaux = [r for r in resultats if r['url'] not in deja]
    _marquer_vus(sid, [r['url'] for r in resultats])

    if not nouveaux:
        return [], (f"Veille « {sujet.get('libelle', '?')} » : rien de nouveau "
                    f"({len(resultats)} résultat(s), tous déjà vus).")

    if ingerer:
        for r in nouveaux:
            if not r.get('extrait'):
                continue
            try:
                from modules.enrichissement import ingest_text
                ingest_text(f"[Veille] {r['titre']}", r['extrait'], source=r['url'])
            except Exception:
                pass       # une ingestion ratée ne doit pas perdre le relevé

    titres = ' ; '.join(r['titre'][:70] for r in nouveaux[:3])
    suite = '' if len(nouveaux) <= 3 else f" et {len(nouveaux) - 3} autre(s)"
    return nouveaux, (f"Veille « {sujet.get('libelle', '?')} » : {len(nouveaux)} "
                      f"nouveauté(s) — {titres}{suite}.")


def _merite_signalement(nouveaux, message, sujet):
    """Ce relevé mérite-t-il de déranger ? Fonction PURE, donc testable.

    Trois cas, et une seule règle de fond : ne signaler que ce qui APPREND
    quelque chose. Une annonce toutes les heures qui répète « rien de nouveau »
    finit par être ignorée — et le jour où elle dit quelque chose, on ne l'écoute
    plus. C'est le défaut qu'on corrige ici.

      - des nouveautés          → toujours signalé ;
      - rien de nouveau         → jamais signalé (c'est le fonctionnement normal) ;
      - une panne (clé absente, réseau, Exa qui refuse) → signalée UNE fois,
        puis tue tant que la panne reste la même. Sinon « aucune clé Exa »
        reviendrait à chaque heure.
    """
    if nouveaux:
        return True
    texte = (message or '')
    if 'rien de nouveau' in texte.lower():
        return False
    return texte.strip() != (sujet.get('dernier_signal') or '').strip()


def relever_les_dus(api_keys=None, maintenant=None, ingerer=True):
    """Passe tous les sujets échus. Appelé par le travailleur de fond.

    Pose au passage le drapeau de signalement : le relevé se fait en arrière-plan,
    il faut donc laisser une trace que l'interface viendra lire et annoncer.

    `ingerer=False` mesure la boucle sans toucher à la base de connaissances —
    c'est ce qui rend cette fonction testable sans embarquer tout le RAG.
    """
    messages = []
    for sujet in list_sujets():
        if not veille_due(sujet, maintenant):
            continue
        nouveaux, message = relever_sujet(sujet, api_keys, ingerer=ingerer)
        champs = {
            'dernier_run': (maintenant or datetime.now()).isoformat(timespec='seconds'),
            'dernier_statut': message,
            'nb_trouves': len(nouveaux),
        }
        if _merite_signalement(nouveaux, message, sujet):
            champs['notifie'] = False
            champs['dernier_signal'] = message
            champs['dernieres_nouveautes'] = [
                {'titre': (r.get('titre') or '')[:200],
                 'url': (r.get('url') or '')[:500],
                 'date': (r.get('date') or '')[:10]}
                for r in nouveaux[:10]
            ]
        update_sujet(sujet['id'], **champs)
        messages.append(message)
        try:
            from core.database import add_diagnostic
            add_diagnostic('veille', message)
        except Exception:
            pass
    return messages


def relever_tous_les_profils(maintenant=None, ingerer=True):
    """Passe les sujets échus de chaque profil, avec les clés de ce profil.

    Les sujets sont rangés par profil et la tâche de fond n'en a aucun : sans
    parcours, elle n'en voyait jamais un seul.
    """
    from core import database as db
    avant = db.get_current_user()
    messages = []
    try:
        for profil in db.get_all_users():
            try:
                db.set_user_context(profil['id'])
                if list_sujets():
                    messages += relever_les_dus(db.get_api_keys_effectives(),
                                                maintenant, ingerer=ingerer)
            except Exception as e:
                print(f"[VEILLE] Profil ignoré : {e}")
    finally:
        db._user_ctx.set(avant)
    return messages


def notifications_en_attente():
    """Relevés terminés en arrière-plan et pas encore annoncés.

    LECTURE UNIQUE : appeler cette fonction consomme les notifications
    (`notifie` repasse à vrai). Même contrat que les ricochets planifiés —
    l'interface annonce une fois, pas à chaque battement d'horloge.
    """
    en_attente = []
    for sujet in list_sujets():
        if sujet.get('notifie') is not False:
            continue
        en_attente.append({
            'id': sujet.get('id', ''),
            'libelle': sujet.get('libelle', ''),
            'message': sujet.get('dernier_statut', ''),
            'quand': sujet.get('dernier_run', ''),
            'nb': int(sujet.get('nb_trouves') or 0),
            'nouveautes': sujet.get('dernieres_nouveautes') or [],
        })
        update_sujet(sujet.get('id', ''), notifie=True)
    return en_attente
