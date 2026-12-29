# -*- coding: utf-8 -*-
"""Modèles arrêtés ou annoncés comme tels, et contrôle de ce que NIMM utilise.

Deux sources, complémentaires :
  - la table RETRAITS, relevée à la main dans les documentations (les dates à
    venir ne se devinent pas) : à tenir à jour avec le dépôt ;
  - le catalogue en direct de chaque fournisseur, qui révèle la disparition
    d'un modèle que la table ignore encore.
"""
from datetime import date, datetime

RELEVE_LE = '2026-12-29'
DELAI_BASCULE = 30      # jours avant l'arrêt où NIMM passe au remplaçant
DELAI_ALERTE = 90       # jours avant l'arrêt où NIMM prévient

# modèle : (fournisseur, date d'arrêt ou None si déjà retiré, remplaçant ou None)
RETRAITS = {
    'gpt-image-1.5':        ('openai', '2026-12-01', 'gpt-image-2.6-flare'),
    'gpt-4o':               ('openai', '2027-01-14', 'gpt-6-luna'),
    'gpt-4o-mini':          ('openai', '2027-01-14', 'gpt-6-luna'),
    'openai/gpt-4o-mini':   ('openrouter', '2027-01-14', 'openai/gpt-6-luna'),
    'llama-3.3-70b-versatile': ('groq', '2026-08-16', 'openai/gpt-oss-120b'),
    'llama-3.3-70b':        ('cerebras', None, 'gpt-oss-120b'),
    'llama3.1-8b':          ('cerebras', None, 'gpt-oss-120b'),
    'qwen3-235b-a22b-instruct-2507': ('cerebras', None, 'gpt-oss-120b'),
    'pixtral-12b-2409':     ('mistral', '2025-12-31', 'ministral-14b-latest'),
    'pixtral-large-latest': ('mistral', '2026-05-31', 'mistral-large-latest'),
    'magistral-small-latest':  ('mistral', '2026-07-31', 'mistral-small-latest'),
    'magistral-medium-latest': ('mistral', '2026-07-31', 'mistral-large-latest'),
    'mistral-medium-latest': ('mistral', '2027-04-30', 'mistral-large-latest'),
    'mistral-small-creative-latest': ('mistral', '2026-04-30', 'mistral-small-latest'),
    'codestral-latest':     ('mistral', '2026-12-31', 'mistral-large-latest'),
    'voxtral-mini-tts-2603': ('mistral', '2027-04-30', None),
    'gemini-2.5-flash':     ('gemini', '2026-12-01', 'gemini-3.5-flash-lite'),
    'gemini-2.5-pro':       ('gemini', '2026-12-01', 'gemini-3.8-flash'),
    'gemini-2.5-flash-preview-tts': ('gemini', '2026-11-17', 'gemini-3.8-flash-lite-tts'),
    'gemini-2.5-pro-preview-tts':   ('gemini', '2026-11-17', 'gemini-3.8-flash-tts'),
    'gemini-3.1-flash-tts-preview': ('gemini', '2026-11-17', 'gemini-3.8-flash-tts'),
    'gemini-3.1-flash-live-preview': ('gemini', '2026-11-17', 'gemini-3.8-live'),
    'veo-3.1-generate-preview':      ('gemini', '2026-10-22', 'gemini-omni-1.2-flash'),
    'veo-3.1-lite-generate-preview': ('gemini', '2026-10-22', 'gemini-omni-1.2-flash'),
    'claude-sonnet-4-5':    ('anthropic', '2026-11-30', 'claude-sonnet-5-6'),
    'claude-sonnet-4-5-20250929': ('anthropic', '2026-11-30', 'claude-sonnet-5-6'),
    'claude-opus-4-5':      ('anthropic', '2027-01-22', 'claude-opus-5-6'),
    'claude-opus-4-5-20251101':   ('anthropic', '2027-01-22', 'claude-opus-5-6'),
}


def _jours_restants(echeance, aujourdhui):
    if echeance is None:
        return -1
    return (datetime.strptime(echeance, '%Y-%m-%d').date() - aujourdhui).days


def actuel(modele, fournisseur=None, aujourdhui=None):
    """Le modèle à appeler : le remplaçant si `modele` est arrêté ou sur le
    point de l'être. Les réglages enregistrés restent valables ainsi."""
    fiche = RETRAITS.get((modele or '').strip())
    if (fiche and fiche[2] and not (fournisseur and fiche[0] != fournisseur)
            and _jours_restants(fiche[1], aujourdhui or date.today()) <= DELAI_BASCULE):
        modele = fiche[2]
    # Disparition constatée dans le catalogue, que la table ne connaît pas.
    if modele and fournisseur:
        from core.catalogue import remplacant
        modele = remplacant(modele, fournisseur) or modele
    return modele


def controler(utilises, catalogues, aujourdhui=None):
    """Alertes en clair. `utilises` : [(fournisseur, modèle, usage)].
    `catalogues` : {fournisseur: ensemble des identifiants servis en direct}."""
    aujourdhui = aujourdhui or date.today()
    alertes, vus = [], set()
    for fournisseur, modele, usage in utilises:
        if not modele or (fournisseur, modele) in vus:
            continue
        vus.add((fournisseur, modele))
        fiche = RETRAITS.get(modele)
        if fiche and fiche[0] == fournisseur:
            jours = _jours_restants(fiche[1], aujourdhui)
            if jours <= DELAI_ALERTE:
                quand = ('est retiré' if jours < 0 else
                         'sera retiré le ' + datetime.strptime(fiche[1], '%Y-%m-%d').strftime('%d/%m/%Y'))
                suite = ('' if not fiche[2] else
                         f' NIMM utilise {fiche[2]} à la place.' if actuel(modele, fournisseur, aujourdhui) != modele
                         else f' Remplaçant prévu : {fiche[2]}.')
                alertes.append(f'{usage} : {modele} ({fournisseur}) {quand}.{suite}')
                continue
        servis = catalogues.get(fournisseur)
        if servis and modele not in servis and actuel(modele, fournisseur, aujourdhui) in (modele, None):
            alertes.append(f'{usage} : {modele} ne figure plus dans le catalogue de {fournisseur}.')
    return alertes
