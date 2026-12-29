# -*- coding: utf-8 -*-
"""Génération vidéo par Gemini Omni Flash (API Interactions).

Google ne répond qu'une fois la vidéo produite. NIMM mène donc l'appel en
tâche de fond et garde les trois temps d'origine :

  1. `lancer()`      → rend un identifiant de tâche, tout de suite ;
  2. `etat()`        → dit où elle en est ;
  3. `telecharger()` → rapatrie la vidéo (Google l'efface au bout de deux jours).

Un redémarrage de NIMM pendant une génération la perd, et `etat()` le dit.
Aucune fonction ne lève : les erreurs reviennent en français dans le résultat.
"""

import asyncio
import base64
import re
import uuid

_BASE = 'https://generativelanguage.googleapis.com/v1beta'
_DELAI = 120.0
_DELAI_TELECHARGEMENT = 600.0
_TACHES = {}      # générations en cours ou finies, le temps de la session

# Veo 3.1 a été fermé par Google le 22/10/2026. Son remplaçant, Gemini Omni
# Flash, passe par l'API Interactions : un seul appel, qui dure le temps de la
# génération. NIMM le mène en tâche de fond.
MODELES = {
    'omni': {
        'id': 'gemini-omni-1.2-flash',
        'libelle': 'Gemini Omni Flash',
        'description': ("Vidéo courte avec son généré, de 720p à 4K. La durée "
                        "demandée est indicative."),
        'resolutions': ('720p', '1080p', '4k'),
    },
}

RATIOS = ('16:9', '9:16')
DUREES = ('4', '6', '8')

LIBELLES_RATIOS = {'16:9': 'Paysage (16:9)', '9:16': 'Portrait (9:16)'}


def options(api_keys=None):
    """Ce qui est réglable, avec les règles de Google écrites en clair."""
    cle = ((api_keys or {}).get('gemini') or '').strip()
    return {
        'cle_presente': bool(cle),
        'note': ("Clé Gemini enregistrée : la vidéo est ouverte. Compte de onze "
                 "secondes à six minutes d'attente par vidéo."
                 if cle else
                 "Aucune clé Gemini enregistrée : la vidéo reste fermée. C'est la "
                 "même clé que pour le texte, l'image et la musique."),
        'modeles': [{'nom': n, 'id': m['id'], 'libelle': m['libelle'],
                     'description': m['description'],
                     'resolutions': list(m['resolutions'])}
                    for n, m in MODELES.items()],
        'ratios': [{'valeur': r, 'libelle': LIBELLES_RATIOS.get(r, r)} for r in RATIOS],
        'durees': list(DUREES),
        'avertissement': ("Google efface la vidéo de ses serveurs au bout de deux "
                          "jours : NIMM la télécharge sur ta machine dès qu'elle "
                          "est prête."),
    }


def regles(duree, resolution, resolutions_modele=None):
    """Corrige un couple durée/résolution impossible, et DIT ce qui a changé.

    Fonction PURE, donc testable sans réseau. Chaque correction revient dans
    la note, jamais en silence.
    """
    notes = []
    duree = str(duree or '8')
    resolution = (resolution or '720p').lower()
    if resolution not in ('720p', '1080p', '4k'):
        resolution = '720p'
    if duree not in DUREES:
        duree = '8'

    dispo = tuple(resolutions_modele or ('720p', '1080p', '4k'))
    if resolution not in dispo:
        demandee, resolution = resolution, dispo[-1]
        notes.append(f"Résolution ramenée à {resolution} : ce modèle ne propose "
                     f"pas le {demandee}.")

    return duree, resolution, ' '.join(notes)


async def lancer(prompt, modele='omni', ratio='16:9', duree='8',
                 resolution='720p', api_keys=None, negatif=''):
    """Démarre une génération. Rend {'operation', 'note', ...} ou {'erreur'}."""
    prompt = (prompt or '').strip()
    if not prompt:
        return {'erreur': "Décris la vidéo que tu veux : le modèle part de ta consigne."}

    conf = MODELES.get(modele) or MODELES['omni']
    cle = ((api_keys or {}).get('gemini') or '').strip()
    if not cle:
        return {'erreur': "Aucune clé Gemini enregistrée : la vidéo a besoin de la "
                          "même clé que le texte."}

    if ratio not in RATIOS:
        ratio = '16:9'
    duree, resolution, note = regles(duree, resolution, conf['resolutions'])

    consigne = f"{prompt}\nDurée souhaitée : {duree} secondes."
    if (negatif or '').strip():
        consigne += f"\nÀ éviter : {negatif.strip()[:500]}"
    requete = {'model': conf['id'], 'input': consigne,
               'response_format': {'type': 'video', 'aspect_ratio': ratio,
                                   'resolution': resolution, 'delivery': 'uri'}}

    nom = 'omni-' + uuid.uuid4().hex
    tache = asyncio.create_task(_generer(requete, cle))
    _TACHES[nom] = tache
    return {'operation': nom, 'modele': conf['id'], 'libelle': conf['libelle'],
            'ratio': ratio, 'duree': duree, 'resolution': resolution,
            'prompt': prompt, 'note': note}


def _video_de(data):
    """L'élément vidéo d'une réponse de l'API Interactions, ou {}."""
    for etape in (data or {}).get('steps') or []:
        if (etape or {}).get('type') != 'model_output':
            continue
        for element in etape.get('content') or []:
            if (element or {}).get('type') == 'video':
                return element
    return {}


async def _generer(requete, cle):
    """Rend {'uri'} ou {'erreur'}."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=_DELAI_TELECHARGEMENT) as client:
            r = await client.post(f"{_BASE}/interactions",
                                  headers={'x-goog-api-key': cle}, json=requete)
            if r.status_code >= 400:
                return {'erreur': f"Gemini a répondu {r.status_code} : {(r.text or '')[:400]}"}
            video = _video_de(r.json())
            if video.get('data'):
                return {'octets': base64.b64decode(video['data'])}
            uri = video.get('uri') or ''
            if not uri:
                return {'erreur': "Génération terminée sans vidéo : Google bloque "
                                  "parfois un rendu pour raison de sécurité."}
            # Le fichier n'est pas forcément prêt à la réponse.
            trouve = re.search(r'(?:^|/)files/([A-Za-z0-9_-]+)', uri)
            if not trouve:
                return {'erreur': "Génération terminée, mais Google a rendu une "
                                  "adresse de vidéo dans un format inattendu."}
            fichier = trouve.group(1)
            for _ in range(60):
                e = await client.get(f"{_BASE}/files/{fichier}",
                                     headers={'x-goog-api-key': cle})
                if e.status_code >= 400 or e.json().get('state') != 'PROCESSING':
                    break
                await asyncio.sleep(5)
            # Adresse de téléchargement reconstruite chez Google : la clé ne
            # part jamais vers une adresse reçue telle quelle.
            return {'uri': f"{_BASE}/files/{fichier}:download?alt=media"}
    except Exception as e:
        return {'erreur': f"La génération a échoué : {e}"}


async def etat(operation, api_keys=None):
    """Où en est la tâche ? Rend {'fait', 'uri', 'erreur', 'message'}."""
    operation = (operation or '').strip()
    if not operation:
        return {'fait': False, 'erreur': "Aucune opération à suivre."}
    tache = _TACHES.get(operation)
    if tache is None:
        return {'fait': True, 'erreur': "La génération a été interrompue : NIMM a "
                                        "redémarré pendant qu'elle était en cours."}
    if not tache.done():
        return {'fait': False, 'message': "Génération en cours."}
    res = tache.result()
    if res.get('erreur'):
        return {'fait': True, 'erreur': res['erreur']}
    if res.get('octets'):
        return {'fait': True, 'uri': operation, 'message': "Vidéo prête."}
    return {'fait': True, 'uri': res['uri'], 'message': "Vidéo prête."}


async def telecharger(uri, api_keys=None):
    """Rapatrie la vidéo. Rend (octets, erreur_en_français)."""
    if not (uri or '').strip():
        return b'', "Aucune adresse de vidéo."
    if uri in _TACHES:
        return _TACHES[uri].result().get('octets', b''), ''
    cle = ((api_keys or {}).get('gemini') or '').strip()
    if not cle:
        return b'', "Aucune clé Gemini enregistrée."
    import httpx
    try:
        async with httpx.AsyncClient(timeout=_DELAI_TELECHARGEMENT,
                                     follow_redirects=True) as client:
            r = await client.get(uri, headers={'x-goog-api-key': cle})
    except Exception as e:
        return b'', f"Téléchargement impossible : {e}"
    if r.status_code >= 400:
        return b'', f"Téléchargement refusé ({r.status_code})."
    if not r.content:
        return b'', "Le fichier reçu est vide."
    return r.content, ''
