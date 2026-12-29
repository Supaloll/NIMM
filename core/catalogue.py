# -*- coding: utf-8 -*-
"""Suivi automatique des catalogues de modèles.

À chaque contrôle quotidien, NIMM compare le catalogue de chaque fournisseur à
celui qu'il connaissait : les nouveaux modèles sont datés, les disparus sont
confirmés sur deux jours différents puis remplacés par le plus récent de la même
famille. Les réglages de l'utilisateur ne sont pas réécrits : la traduction se
fait à l'appel, et s'annule si le modèle réapparaît.
"""
import json
import os
import re
from datetime import date, datetime, timedelta

JOURS_NOUVEAU = 30

# Modèles qui ne tiennent pas une conversation : écartés des menus.
_HORS_CONVERSATION = re.compile(
    r'(embed|moderation|whisper|transcri|tts|audio|realtime|speech|voxtral|ocr|'
    r'rerank|guard|dall-e|sora|veo|imagen|lyria|omni|gpt-image|-image|image-|'
    r'aqa|babbage|davinci|robotics|computer-use|-live)', re.I)
# Suffixes de date : AAAA-MM-JJ, AAAAMMJJ, ou AAMM (Mistral). Ce ne sont pas des versions.
_DATE = re.compile(r'-(20\d\d-\d\d-\d\d|20\d{6}|2[3-9](0[1-9]|1[0-2]))$')
_NOMBRE = re.compile(r'(?<![\d.])\d+(?:[.\-]\d+(?![\dbkm]))*(?![\dbkm.])')

_cache = {'chemin': None, 'mtime': None, 'etat': {}}


def est_conversation(modele):
    return not _HORS_CONVERSATION.search(modele or '')


def pour_menu(modeles):
    """Liste [{'id','label'}] sans les modèles hors conversation ni les copies
    datées d'un modèle déjà présent sous son nom simple."""
    ids = {m['id'] for m in modeles}
    return [m for m in modeles
            if est_conversation(m['id'])
            and not (_DATE.search(m['id']) and _DATE.sub('', m['id']) in ids)]


def famille(modele):
    """« claude-sonnet-4-6 » et « claude-sonnet-5-6 » → « claude-sonnet-# ».
    Les tailles (8b, 70b) restent : ce ne sont pas des versions."""
    return _NOMBRE.sub('#', _DATE.sub('', (modele or '').lower()))


def version(modele):
    nombres = _NOMBRE.findall(_DATE.sub('', (modele or '').lower()))
    return tuple(int(x) for n in nombres for x in re.split(r'[.\-]', n))


def successeur(modele, disponibles):
    """Le plus récent de la même famille, s'il est plus récent que `modele`."""
    f, v = famille(modele), version(modele)
    if not v:
        return None
    memes = [m for m in disponibles
             if famille(m) == f and not _DATE.search(m) and version(m) > v]
    return max(memes, key=version) if memes else None


def _chemin():
    from core.database import DATA_DIR
    return os.path.join(DATA_DIR, 'catalogue_modeles.json')


def etat():
    chemin = _chemin()
    try:
        mtime = os.path.getmtime(chemin)
    except OSError:
        return {}
    if (chemin, mtime) != (_cache['chemin'], _cache['mtime']):
        try:
            with open(chemin, encoding='utf-8') as f:
                _cache.update(chemin=chemin, mtime=mtime, etat=json.load(f))
        except (OSError, ValueError):
            return {}
    return _cache['etat']


def _ecrire(donnees):
    chemin = _chemin()
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin + '.partiel', 'w', encoding='utf-8') as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    os.replace(chemin + '.partiel', chemin)
    _cache.update(chemin=None, mtime=None)


def remplacant(modele, fournisseur):
    """Remplaçant appris pour un modèle disparu, ou None."""
    return ((etat().get(fournisseur) or {}).get('remplacements') or {}).get(modele)


def nouveaux(fournisseur, aujourdhui=None):
    limite = ((aujourdhui or date.today()) - timedelta(days=JOURS_NOUVEAU)).isoformat()
    vus = (etat().get(fournisseur) or {}).get('vus') or {}
    return {m for m, quand in vus.items() if quand and quand > limite}


def _liste(noms):
    noms = sorted(noms)
    return ', '.join(noms[:6]) + (f' et {len(noms) - 6} autres' if len(noms) > 6 else '')


def relever(catalogues, defauts=None, aujourdhui=None):
    """Compare et mémorise. `catalogues` : {fournisseur: ensemble d'identifiants}.
    Rend les nouveautés en clair."""
    jour = (aujourdhui or date.today()).isoformat()
    donnees = json.loads(json.dumps(etat()))
    messages = []
    for fournisseur, ids in catalogues.items():
        fiche = donnees.get(fournisseur)
        if fiche is None:                       # premier relevé : la référence
            donnees[fournisseur] = {'vus': {m: None for m in ids},
                                    'absents': {}, 'remplacements': {}}
            continue
        vus, absents = fiche['vus'], fiche['absents']
        remplacements = fiche['remplacements']
        presents = set(vus) - set(absents) - set(remplacements)
        if len(ids) < len(presents) / 2:        # réponse tronquée : on n'en tire rien
            continue
        arrives = {m for m in ids if m not in vus}
        for m in arrives:
            vus[m] = jour
        for m in ids:                           # revenu : on annule
            absents.pop(m, None)
            remplacements.pop(m, None)
        for m in set(vus) - set(ids) - set(remplacements):
            premier = absents.setdefault(m, jour)
            if premier == jour or not est_conversation(m):
                continue
            nouveau = successeur(m, ids)
            defaut = (defauts or {}).get(fournisseur)
            if not nouveau and defaut in ids:
                nouveau = defaut
            absents.pop(m)
            del vus[m]
            if nouveau:
                remplacements[m] = nouveau
                messages.append(f'{fournisseur} : {m} a disparu du catalogue, NIMM '
                                f'utilise {nouveau}. Le tarif peut différer.')
            else:
                messages.append(f'{fournisseur} : {m} a disparu du catalogue, sans '
                                f'remplaçant trouvé.')
        parlants = {m for m in arrives if est_conversation(m) and not _DATE.search(m)}
        if parlants:
            messages.append(f'{fournisseur} : nouveaux modèles : {_liste(parlants)}.')
    _ecrire(donnees)
    return messages
