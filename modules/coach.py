# -*- coding: utf-8 -*-
"""Coach sportif — composer et ajuster une séance.

CE MODULE NE PARLE PAS A LA BASE ET N'ECRIT RIEN
Il recoit une demande, filtre le catalogue, demande un plan au LLM, le valide,
et rend un plan. Les seances et les avis sont stockes ailleurs (etape 6). C'est
volontaire : tout est testable sans base, sans reseau et sans LLM.

LE PRINCIPE DE COMPOSITION
  1. On filtre NOUS-MEMES le catalogue (type, zone, articulation, muscle,
     niveau, exercices ecartes). Le LLM ne voit jamais les 80 exercices : il
     voit la liste des identifiants qui restent.
  2. Il rend un JSON. On le VALIDE : un identifiant hors liste est rejete, les
     durees sont bornees, la duree totale doit coller a la demande.
  3. En cas d'echec : UNE seule nouvelle demande, puis un plan par defaut
     construit sans LLM. Une seance doit toujours pouvoir demarrer.

LA PROGRESSION (voir docs/coach_sportif.md, section « La progression »)
`ajuster_durees()` est pure : elle prend les trois derniers avis d'un exercice
et rend les durees corrigees. Aucun etat, aucune ecriture : la meme entree donne
toujours la meme sortie, donc elle se teste en trois lignes.
"""

import copy
import json
import os
import re

from core.engine import call_llm

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHEMIN_CATALOGUE = os.path.join(RACINE, 'modules', 'coach', 'catalogue.json')

# Bornes de securite : elles protegent des deux cotes. Un effort de 5 s ne
# construit rien, un effort de 3 minutes sur un debutant n'est plus du sport,
# c'est une imprudence.
EFFORT_MIN, EFFORT_MAX = 20, 60
REPOS_MIN, REPOS_MAX = 10, 60
TOLERANCE = 0.15            # 15 % sur la duree totale demandee
ETAPES_MIN = 3

# Repos par defaut et effort vise quand c'est nous qui composons.
REPOS_DEFAUT = 20
EFFORT_VISE = 40
DUREE_MIN = 5
DUREE_MAX = 60

SCORES_AVIS = {'tres_facile': 2, 'facile': 1, 'normal': 0,
               'dur': -1, 'tres_dur': -2}

_cache_catalogue = None


def url_image(chemin):
    """`coach_img/Bodyweight_Squat/0.jpg` -> `/api/coach/image/Bodyweight_Squat/0.jpg`.

    Le catalogue versionne des CHEMINS RELATIFS (les photos ne sont pas dans le
    dépôt) ; le lecteur, lui, a besoin d'une URL. La conversion vit ici pour que
    le frontend n'ait jamais à connaître le dossier des images.
    """
    if chemin and chemin.startswith('coach_img/'):
        return '/api/coach/image/' + chemin[len('coach_img/'):]
    return chemin or ''



def charger_catalogue(rafraichir=False):
    """Le catalogue est lu une fois par processus : il ne change pas en seance."""
    global _cache_catalogue
    if _cache_catalogue is None or rafraichir:
        with open(CHEMIN_CATALOGUE, 'r', encoding='utf-8') as f:
            _cache_catalogue = json.load(f)
    return _cache_catalogue


def par_id(catalogue=None):
    catalogue = catalogue or charger_catalogue()
    return {e['id']: e for e in catalogue['exercices']}


# ══════════════════════════════════════════
# TRADUIRE UNE DEMANDE EN FILTRES
# ══════════════════════════════════════════

def mots_vers_filtres(catalogue, mots):
    """Traduit « genou », « ventre »… en articulations et muscles.

    Un meme mot peut designer les deux (« ventre » -> tronc ET abdos) : on
    renvoie les deux ensembles et l'appelant les combine en OU.
    """
    articulations, muscles = set(), set()
    for mot in mots or []:
        mot = (mot or '').strip().lower()
        if not mot:
            continue
        if mot in catalogue.get('lexique_articulations', {}):
            articulations.add(catalogue['lexique_articulations'][mot])
        if mot in catalogue.get('lexique_muscles', {}):
            muscles.add(catalogue['lexique_muscles'][mot])
    return articulations, muscles


def filtrer(catalogue, types=None, zones=None, articulations=None,
            muscles=None, niveau_max=None, exclus=None):
    """Garde les exercices qui correspondent.

    OU a l'interieur d'un critere (cardio + souplesse), ET entre les criteres.
    Un critere vide ne filtre rien.
    """
    exclus = set(exclus or ())
    types = set(types or ())
    zones = set(zones or ())
    articulations = set(articulations or ())
    muscles = set(muscles or ())
    sortie = []
    for e in catalogue['exercices']:
        if e['id'] in exclus:
            continue
        if types and e.get('type') not in types:
            continue
        if zones and not (set(e.get('zones') or []) & zones):
            continue
        if articulations and not (set(e.get('articulations') or []) & articulations):
            continue
        if muscles and not (set(e.get('muscles') or []) & muscles):
            continue
        if niveau_max and e.get('niveau', 1) > int(niveau_max):
            continue
        sortie.append(e)
    return sortie


def duree_totale(etapes):
    """Somme effort + repos, SANS le repos de la derniere etape."""
    total = 0
    for i, e in enumerate(etapes):
        total += max(0, int(e.get('duree_effort', 0)))
        if i < len(etapes) - 1:
            total += max(0, int(e.get('duree_repos', 0)))
    return total


# ══════════════════════════════════════════
# LE PLAN PAR DEFAUT (sans LLM)
# ══════════════════════════════════════════

def plan_par_defaut(exercices, duree_minutes, repos=REPOS_DEFAUT):
    """Compose un plan sans LLM. Deterministe : meme entree, meme plan.

    Le nombre d'etapes decoule de la duree demandee, l'effort vise 40 s. Si le
    filtre ne laisse pas assez d'exercices, on fait plusieurs TOURS — un
    circuit, c'est normal. Le nombre de tours est dit dans le plan.
    """
    if not exercices:
        return None
    minutes = max(DUREE_MIN, min(DUREE_MAX, int(duree_minutes or 20)))
    secondes = minutes * 60
    etapes_visees = max(ETAPES_MIN, int(round(secondes / (EFFORT_VISE + repos))))
    effort = int(round((secondes + repos) / etapes_visees - repos))
    effort = max(EFFORT_MIN, min(EFFORT_MAX, effort))

    etapes = []
    i = 0
    while len(etapes) < etapes_visees:
        e = exercices[i % len(exercices)]
        # Deux fois le meme exercice d'affilee n'aurait aucun sens.
        if etapes and etapes[-1]['exercice_id'] == e['id'] and len(exercices) > 1:
            i += 1
            continue
        etapes.append({
            'exercice_id': e['id'],
            'nom': e['nom'],
            'consigne': e['consigne'],
            'images': [url_image(i) for i in (e.get('images') or [])],
            'duree_effort': effort,
            'duree_repos': repos,
        })
        i += 1

    # La seance finit sur un effort : pas de repos apres la derniere etape.
    if etapes:
        etapes[-1]['duree_repos'] = 0

    tours = max(1, int((etapes_visees + len(exercices) - 1) // len(exercices)))
    return {
        'etapes': etapes,
        'duree_totale': duree_totale(etapes),
        'duree_demandee': minutes,
        'origine': 'defaut',
        'tours': tours,
    }


# ══════════════════════════════════════════
# VALIDER UN PLAN VENU DU LLM
# ══════════════════════════════════════════

def valider_plan(plan, autorises, duree_minutes):
    """Verifie et nettoie un plan. Rend (plan, erreurs).

    On ne fait JAMAIS confiance a un identifiant venu d'un modele : un exercice
    invente, c'est une image introuvable et une consigne qui n'existe pas.
    """
    erreurs = []
    if not isinstance(plan, dict) or not isinstance(plan.get('etapes'), list):
        return None, ["le plan n'a pas de liste d'etapes"]
    etapes = plan['etapes']
    if len(etapes) < ETAPES_MIN:
        return None, ["moins de %d etapes" % ETAPES_MIN]

    propres = []
    for i, e in enumerate(etapes):
        if not isinstance(e, dict):
            erreurs.append("etape %d : ce n'est pas un objet" % (i + 1))
            continue
        ident = str(e.get('exercice_id') or '')
        if ident not in autorises:
            erreurs.append("etape %d : identifiant hors liste (%s)" % (i + 1, ident))
            continue
        try:
            effort = int(e.get('duree_effort'))
        except (TypeError, ValueError):
            erreurs.append("etape %d : duree d'effort illisible" % (i + 1))
            continue
        if not EFFORT_MIN <= effort <= EFFORT_MAX:
            erreurs.append("etape %d : effort hors bornes (%s s)" % (i + 1, effort))
            continue
        dernier = (i == len(etapes) - 1)
        try:
            repos = int(e.get('duree_repos') or 0)
        except (TypeError, ValueError):
            repos = 0
        if dernier:
            repos = 0
        elif not REPOS_MIN <= repos <= REPOS_MAX:
            erreurs.append("etape %d : repos hors bornes (%s s)" % (i + 1, repos))
            continue
        fiche = autorises[ident]
        propres.append({
            'exercice_id': ident,
            'nom': fiche['nom'],
            'consigne': fiche['consigne'],
            'images': [url_image(i) for i in (fiche.get('images') or [])],
            'duree_effort': effort,
            'duree_repos': repos,
        })

    if erreurs:
        return None, erreurs

    total = duree_totale(propres)
    vise = max(DUREE_MIN, min(DUREE_MAX, int(duree_minutes or 20))) * 60
    if abs(total - vise) > vise * TOLERANCE:
        return None, ["duree totale %d s pour %d s demandees" % (total, vise)]

    return {
        'etapes': propres,
        'duree_totale': total,
        'duree_demandee': vise // 60,
        'origine': 'llm',
        'tours': 1,
    }, []


# ══════════════════════════════════════════
# LA PROGRESSION (fonction pure)
# ══════════════════════════════════════════

def ajuster_durees(plan, historique=None):
    """Applique la progression et la regression. Rend (plan, changements).

    `historique` : {exercice_id: [avis, ...]}. On ne lit que les TROIS derniers.
    Regle (docs/coach_sportif.md) : somme >= +3 -> +5 s, <= -3 -> -5 s, bornes
    20-60 s. Un ajustement CONSOMME les avis : l'appelant remet le compteur a
    zero (etape 6), sinon les memes avis feraient progresser deux fois.

    Le plan recu n'est pas modifie : on travaille sur une copie, pour que
    l'appelant ne decouvre pas ses durees changees derriere son dos.
    """
    historique = historique or {}
    sortie = copy.deepcopy(plan)
    changements = []
    for etape in sortie.get('etapes', []):
        avis = list(historique.get(etape.get('exercice_id')) or [])[-3:]
        if not avis:
            continue
        score = sum(SCORES_AVIS.get(a, 0) for a in avis)
        avant = int(etape.get('duree_effort') or 0)
        apres = avant
        if score >= 3:
            apres = min(EFFORT_MAX, avant + 5)
        elif score <= -3:
            apres = max(EFFORT_MIN, avant - 5)
        if apres != avant:
            etape['duree_effort'] = apres
            changements.append({
                'exercice_id': etape.get('exercice_id'),
                'nom': etape.get('nom', ''),
                'avant': avant,
                'apres': apres,
                'avis': avis,
                'sens': 'hausse' if apres > avant else 'baisse',
            })
    if changements:
        sortie['duree_totale'] = duree_totale(sortie['etapes'])
    sortie['changements'] = changements
    return sortie, changements


# ══════════════════════════════════════════
# COMPOSER AVEC LE LLM
# ══════════════════════════════════════════

def _extraire_json(texte):
    """Recupere le premier objet JSON d'une reponse, meme entouree de ```."""
    if not texte:
        return None
    texte = texte.strip()
    texte = re.sub(r'^```(?:json)?\s*', '', texte)
    texte = re.sub(r'\s*```$', '', texte)
    debut = texte.find('{')
    fin = texte.rfind('}')
    if debut == -1 or fin == -1 or fin <= debut:
        return None
    try:
        return json.loads(texte[debut:fin + 1])
    except Exception:
        return None


def _prompt_plan(candidats, minutes):
    lignes = []
    for e in candidats:
        lignes.append("- %s : %s (%s, %s, niveau %d)" % (
            e['id'], e['nom'], e.get('type'), '/'.join(e.get('muscles') or []),
            e.get('niveau', 1)))
    vise = minutes * 60
    return (
        "Tu composes une seance de sport a faire a la maison.\n"
        "Duree demandee : %d minutes (%d secondes).\n\n"
        "Exercices AUTORISES — choisis UNIQUEMENT parmi ceux-ci, par identifiant :\n"
        "%s\n\n"
        "Reponds UNIQUEMENT par un JSON, sans texte autour, de cette forme :\n"
        '{"etapes": [{"exercice_id": "squat", "duree_effort": 40, "duree_repos": 20}]}\n\n'
        "Contraintes :\n"
        "- entre %d et %d secondes d'effort par etape ;\n"
        "- entre %d et %d secondes de repos, et 0 seconde pour la DERNIERE etape ;\n"
        "- la duree totale (effort + repos, sans le repos final) doit approcher "
        "%d secondes a 15 pour cent pres ;\n"
        "- au moins %d etapes ;\n"
        "- varie les muscles et les types, jamais deux fois le meme exercice ;\n"
        "- n'invente AUCUN identifiant : un identifiant inconnu fait rejeter la seance.\n"
        % (minutes, vise, chr(10).join(lignes), EFFORT_MIN, EFFORT_MAX,
           REPOS_MIN, REPOS_MAX, vise, ETAPES_MIN)
    )


def ordonner(exercices, types_demandes=None):
    """Alterne les types pour ne pas enchainer cinq pompes de suite.

    On trie par niveau croissant dans chaque famille, puis on prend a tour de
    role. Sans demande de type, l'ordre reste celui du catalogue.
    """
    if not types_demandes:
        return list(exercices)
    paquets = {t: [e for e in exercices if e.get('type') == t]
               for t in types_demandes}
    for t in paquets:
        paquets[t].sort(key=lambda e: e.get('niveau', 1))
    sortie = []
    while any(paquets.values()):
        for t in types_demandes:
            if paquets[t]:
                sortie.append(paquets[t].pop(0))
    return sortie


# ══════════════════════════════════════════
# COMPOSER UNE SEANCE
# ══════════════════════════════════════════

def _elargir(catalogue, demande, exclus):
    """Cherche des candidats en relachant les criteres un par un.

    Rendre une seance vide serait inutile : mieux vaut une seance un peu moins
    ciblee — et DIRE ce qui a ete relache, pour que l'utilisateur sache que son
    « genou » n'a pas pu etre respecte. Rend (candidats, relache).
    """
    types = demande.get('types') or []
    zones = demande.get('zones') or []
    niveau = demande.get('niveau')
    articulations, muscles = mots_vers_filtres(catalogue, demande.get('mots'))
    articulations |= set(demande.get('articulations') or [])
    muscles |= set(demande.get('muscles') or [])

    essais = [
        ('aucun', types, zones, articulations, muscles, niveau),
        ('articulations', types, zones, None, None, niveau),
        ('zones', types, None, None, None, niveau),
        ('types', None, None, None, None, niveau),
        ('niveau', None, None, None, None, None),
    ]
    candidats = []
    for nom, t, z, a, m, n in essais:
        candidats = filtrer(catalogue, t, z, a, m, n, exclus)
        if len(candidats) >= ETAPES_MIN:
            return candidats, nom
    return candidats, 'tout'


async def composer_plan(demande, settings=None, catalogue=None, historique=None):
    """Compose une seance. Rend un plan pret pour le lecteur.

    `demande`    : {duree_min, types, zones, mots, articulations, muscles,
                    niveau, exclus}
    `settings`   : {provider, model, api_keys} comme les autres modules. Absent
                   ou sans cle : on compose par defaut, sans appel reseau.
    `historique` : {exercice_id: [avis...]} pour la progression.
    """
    catalogue = catalogue or charger_catalogue()
    try:
        minutes = int(demande.get('duree_min') or 20)
    except (TypeError, ValueError):
        minutes = 20
    minutes = max(DUREE_MIN, min(DUREE_MAX, minutes))
    exclus = demande.get('exclus') or []

    candidats, relache = _elargir(catalogue, demande, exclus)
    if not candidats:
        return {'etapes': [],
                'erreur': "aucun exercice ne correspond a la demande",
                'duree_demandee': minutes}

    types = demande.get('types') or []
    candidats = ordonner(candidats, types)
    autorises = {e['id']: e for e in candidats}

    plan, erreurs = None, []
    api_keys = (settings or {}).get('api_keys') or {}
    fournisseur = (settings or {}).get('provider')
    if fournisseur and api_keys.get(fournisseur):
        for _tentative in (1, 2):      # UNE seule relance, jamais plus
            try:
                brut = await call_llm(
                    messages=[{'role': 'user',
                               'content': _prompt_plan(candidats, minutes)}],
                    provider=fournisseur,
                    model=(settings or {}).get('model'),
                    max_tokens=1500,
                    temperature=0.3,
                    api_keys=api_keys,
                )
                plan, erreurs = valider_plan(_extraire_json(brut), autorises,
                                             minutes)
            except Exception as e:
                plan, erreurs = None, [str(e)]
            if plan:
                break

    if not plan:
        plan = plan_par_defaut(candidats, minutes)
        plan['origine'] = 'defaut'
        plan['raison_repli'] = erreurs[:3]

    plan, changements = ajuster_durees(plan, historique)
    plan['relache'] = relache
    plan['candidats'] = len(candidats)
    plan['changements'] = changements
    return plan

