# -*- coding: utf-8 -*-
"""Complete le catalogue du coach : muscles et articulations de chaque exercice.

POURQUOI UN SCRIPT
Ecrire 80 fois « muscles: [...] » a la main, c'est 80 occasions de se tromper,
et aucune chance de rester coherent avec la source. Les muscles existent deja
dans free-exercise-db (`primaryMuscles`, `secondaryMuscles`, en anglais) : on
les traduit une fois, ici.

CE QUE CA DONNE
  - `muscles`              : muscles principaux, en francais et en ASCII ;
  - `muscles_secondaires`  : les autres, sans doublon avec les principaux ;
  - `articulations`        : deduites des muscles (genou, hanche, epaule,
                             coude, cheville, rachis, tronc, cou).

C'est ce qui permet de repondre a « renforcement genou » : le genou n'est pas
une zone, c'est une articulation, et elle se deduit de quadriceps + ischios.

Le fichier est reecrit avec le MEME formatage qu'a la main (listes de chaines
sur une seule ligne), pour que le diff Git reste lisible.

Usage : python outils/completer_muscles_coach.py
"""
import io
import json
import os
import re
import sys
import urllib.request

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGUE = os.path.join(RACINE, 'modules', 'coach', 'catalogue.json')
URL = ('https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/'
       'dist/exercises.json')

TRADUCTION = {
    'quadriceps': 'quadriceps',
    'hamstrings': 'ischios',
    'glutes': 'fessiers',
    'calves': 'mollets',
    'adductors': 'adducteurs',
    'abductors': 'abducteurs',
    'abdominals': 'abdos',
    'chest': 'pectoraux',
    'shoulders': 'epaules',
    'lats': 'dorsaux',
    'middle back': 'dorsaux',
    'lower back': 'lombaires',
    'traps': 'trapezes',
    'neck': 'cou',
    'forearms': 'avant_bras',
    'triceps': 'triceps',
    'biceps': 'biceps',
}

ARTICULATIONS = {
    'quadriceps': ['genou'],
    'ischios': ['genou', 'hanche'],
    'fessiers': ['hanche'],
    'adducteurs': ['hanche'],
    'abducteurs': ['hanche'],
    'mollets': ['cheville'],
    'pectoraux': ['epaule'],
    'epaules': ['epaule'],
    'triceps': ['coude', 'epaule'],
    'biceps': ['coude'],
    'dorsaux': ['epaule', 'rachis'],
    'lombaires': ['rachis'],
    'trapezes': ['epaule', 'rachis'],
    'cou': ['cou'],
    'avant_bras': ['coude', 'poignet'],
    'abdos': ['tronc'],
}

ORDRE_CLES = ['id', 'source', 'muscles', 'muscles_secondaires',
              'articulations', 'nom', 'consigne', 'type', 'zones',
              'materiel', 'niveau', 'images']


def traduit(liste):
    sortie = []
    for m in liste or []:
        fr = TRADUCTION.get((m or '').strip().lower())
        if fr and fr not in sortie:
            sortie.append(fr)
    return sortie


def complete(exercice, base):
    fiche = base.get(exercice.get('source'))
    if fiche is None:
        raise SystemExit('source inconnue : ' + str(exercice.get('source')))
    principaux = traduit(fiche.get('primaryMuscles'))
    secondaires = [m for m in traduit(fiche.get('secondaryMuscles'))
                   if m not in principaux]
    articulations = []
    for m in principaux + secondaires:
        for a in ARTICULATIONS.get(m, []):
            if a not in articulations:
                articulations.append(a)
    return principaux, secondaires, articulations


def remet_en_ordre(exercice, principaux, secondaires, articulations):
    valeurs = dict(exercice)
    valeurs['muscles'] = principaux
    valeurs['muscles_secondaires'] = secondaires
    valeurs['articulations'] = articulations
    sortie = {}
    for cle in ORDRE_CLES:
        if cle in valeurs:
            sortie[cle] = valeurs[cle]
    for cle in exercice:                     # une cle imprevue n'est pas perdue
        if cle not in sortie:
            sortie[cle] = exercice[cle]
    return sortie


def compacte_listes(texte):
    """Remet les listes de chaines sur une ligne, comme a la main."""
    motif = re.compile(r'\[\s*\n((?:\s*"(?:[^"\\]|\\.)*",?\s*\n)+)\s*\]')

    def repl(m):
        items = re.findall(r'"(?:[^"\\]|\\.)*"', m.group(1))
        return '[' + ', '.join(items) + ']'

    return motif.sub(repl, texte)


def main():
    with io.open(CATALOGUE, 'r', encoding='utf-8') as f:
        catalogue = json.load(f)

    with urllib.request.urlopen(URL, timeout=90) as r:
        base = {e['id']: e for e in json.loads(r.read().decode('utf-8'))}

    for i, exercice in enumerate(catalogue['exercices']):
        principaux, secondaires, articulations = complete(exercice, base)
        catalogue['exercices'][i] = remet_en_ordre(
            exercice, principaux, secondaires, articulations)

    texte = json.dumps(catalogue, ensure_ascii=False, indent=2)
    texte = compacte_listes(texte) + '\n'
    with io.open(CATALOGUE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte)

    sans_muscle = [e['id'] for e in catalogue['exercices'] if not e['muscles']]
    sans_articulation = [e['id'] for e in catalogue['exercices']
                         if not e['articulations']]
    print('Exercices : %d' % len(catalogue['exercices']))
    print('Sans muscle : %s' % (sans_muscle or 'aucun'))
    print('Sans articulation : %s' % (sans_articulation or 'aucun'))
    genou = [e['nom'] for e in catalogue['exercices']
             if 'genou' in e['articulations']]
    print('Exercices qui sollicitent le genou : %d' % len(genou))
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
