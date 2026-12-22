# -*- coding: utf-8 -*-
"""Exporte les souvenirs d'un profil NIMM dans un fichier texte
destine a etre colle dans ChatGPT (ou tout autre assistant).

Lecture SEULE de la base : aucune ecriture, aucune modification.
Sortie : data/exports/ (dossier ignore par git -- depot public).

Usage :
    python outils/exporter_souvenirs.py [--profil laurent] [--sans-sante]
                                        [--sans-episodique]
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIER_DATA = os.path.join(RACINE, 'data')
DOSSIER_SORTIE = os.path.join(DOSSIER_DATA, 'exports')

# Libelles francais des categories de la table memory
LIBELLES_CATEGORIES = {
    'famille': 'Famille et proches',
    'quotidien': 'Vie quotidienne',
    'profession': 'Travail et projets',
    'loisirs': 'Loisirs',
    'croyances': 'Croyances et valeurs',
    'sante': 'Sante',
    'evenements': 'Evenements',
    'amities': 'Amis et relations',
}
ORDRE_CATEGORIES = ['famille', 'quotidien', 'profession', 'loisirs',
                    'croyances', 'sante', 'evenements', 'amities']

# Categories que l'option --sans-sante retire du fichier
CATEGORIES_SANTE = ('sante',)

ENTETE = """\
Ce texte vient de NIMM, mon application personnelle : il rassemble ce qu'elle a
retenu de moi. Colle-le au début d'une conversation (ou dans les instructions
d'un Projet).

Consigne à donner à ChatGPT :

« Voici ce que tu sais de moi. Tiens-en compte dans nos échanges, comme un ami
qui se souvient. Ne recopie pas cette liste, ne répète pas ces faits sans raison
et n'en invente pas d'autres : sers-t'en seulement quand c'est utile. »
"""

TETE_COURTE = (
    "Voici ce que tu sais de moi, à garder en tête dans nos échanges "
    "(ne le récite pas, ne l'invente pas) :"
)

# Categories laissees de cote dans la version courte (1400 caracteres) :
# la sante et les anecdotes ponctuelles y prennent la place de l'essentiel.
CATEGORIES_HORS_COURT = ('sante', 'evenements')


def _propre(txt):
    """Nettoie un champ : espaces, retours a la ligne, tabulations."""
    txt = str(txt or '').strip()
    for sep in (chr(10), chr(13), chr(9)):
        txt = txt.replace(sep, ' ')
    while '  ' in txt:
        txt = txt.replace('  ', ' ')
    return txt.strip()


def _predicat_lisible(predicat):
    """probleme_sante -> probleme sante (sans inventer d'accents)."""
    return _propre(predicat).replace('_', ' ')


def phrase(souvenir):
    """Rend un souvenir sous la forme 'Sujet — predicat : objet'."""
    sujet = _propre(souvenir.get('sujet'))
    predicat = _predicat_lisible(souvenir.get('predicat'))
    objet = _propre(souvenir.get('objet') or souvenir.get('valeur'))
    if not objet:
        return ''
    if sujet and predicat:
        return '%s — %s : %s' % (sujet, predicat, objet)
    if sujet:
        return '%s : %s' % (sujet, objet)
    if predicat:
        return '%s : %s' % (predicat, objet)
    return objet


def charger_souvenirs(profil):
    """Lit la table memory du profil, en LECTURE SEULE. Rend une liste de dicts."""
    chemin = os.path.join(DOSSIER_DATA, 'nimm_%s.db' % profil)
    if not os.path.exists(chemin):
        raise SystemExit('ERR: base introuvable : %s' % chemin)
    uri = 'file:' + chemin.replace('\\', '/') + '?mode=ro'
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as e:
        raise SystemExit('ERR: ouverture en lecture seule impossible (%s)' % e)
    conn.row_factory = sqlite3.Row
    try:
        lignes = conn.execute(
            'SELECT sujet, predicat, objet, valeur, categorie, '
            '       type_temporal, poids '
            'FROM memory ORDER BY poids DESC'
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in lignes]


def regrouper(souvenirs):
    """Regroupe les souvenirs par categorie, dans un ordre lisible."""
    groupes = {}
    for m in souvenirs:
        cat = _propre(m.get('categorie')) or 'quotidien'
        groupes.setdefault(cat, []).append(m)
    ordre = [c for c in ORDRE_CATEGORIES if c in groupes]
    ordre += sorted(c for c in groupes if c not in ORDRE_CATEGORIES)
    return [(c, groupes[c]) for c in ordre]


def texte_complet(souvenirs, date_jour):
    """Le fichier complet : entete, consigne, puis les souvenirs par theme."""
    parties = [
        ENTETE,
        '',
        '=' * 70,
        'CE QUE NIMM SAIT DE MOI  (%d souvenirs, %s)' % (len(souvenirs), date_jour),
        '=' * 70,
        '',
    ]
    for cat, items in regrouper(souvenirs):
        parties.append('## ' + LIBELLES_CATEGORIES.get(cat, cat))
        for m in items:
            ligne = phrase(m)
            if ligne:
                parties.append('- ' + ligne)
        parties.append('')
    return chr(10).join(parties)


def texte_court(souvenirs, limite=1400):
    """Version compacte pour les 'Instructions personnalisees' de ChatGPT."""
    lignes = [TETE_COURTE]
    taille = len(TETE_COURTE)
    for m in souvenirs:  # deja tries par poids decroissant
        if _propre(m.get('type_temporal')) == 'episodique':
            continue  # les anecdotes ponctuelles n'ont pas leur place ici
        if _propre(m.get('categorie')) in CATEGORIES_HORS_COURT:
            continue
        p = phrase(m)
        if not p:
            continue
        ligne = '- ' + p
        if taille + len(ligne) + 1 > limite:
            break
        lignes.append(ligne)
        taille += len(ligne) + 1
    return chr(10).join(lignes)


def ecrire(chemin, contenu):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, 'w', encoding='utf-8') as f:
        f.write(contenu)
    return len(contenu)


def main():
    ap = argparse.ArgumentParser(
        description="Exporte les souvenirs NIMM pour ChatGPT (lecture seule).")
    ap.add_argument('--profil', default='laurent',
                    help="profil NIMM a lire (defaut : laurent)")
    ap.add_argument('--sans-sante', action='store_true',
                    help="retire les souvenirs de la categorie sante")
    ap.add_argument('--sans-episodique', action='store_true',
                    help="retire les anecdotes ponctuelles (episodiques)")
    args = ap.parse_args()

    souvenirs = charger_souvenirs(args.profil)
    total = len(souvenirs)

    if args.sans_sante:
        souvenirs = [m for m in souvenirs
                     if _propre(m.get('categorie')) not in CATEGORIES_SANTE]
    if args.sans_episodique:
        souvenirs = [m for m in souvenirs
                     if _propre(m.get('type_temporal')) != 'episodique']

    if not souvenirs:
        raise SystemExit('ERR: aucun souvenir a exporter pour ce profil.')

    maintenant = datetime.now()
    date_jour = maintenant.strftime('%d/%m/%Y')
    horodate = maintenant.strftime('%Y%m%d')

    nom_complet = 'souvenirs_nimm_%s_%s.txt' % (args.profil, horodate)
    nom_court = 'souvenirs_nimm_%s_%s_court.txt' % (args.profil, horodate)
    chemin_complet = os.path.join(DOSSIER_SORTIE, nom_complet)
    chemin_court = os.path.join(DOSSIER_SORTIE, nom_court)

    taille = ecrire(chemin_complet, texte_complet(souvenirs, date_jour))
    court = texte_court(souvenirs)
    taille_court = ecrire(chemin_court, court)

    # Repere pour le lanceur double-clic : chemin du dernier fichier complet
    ecrire(os.path.join(DOSSIER_SORTIE, 'dernier_export.txt'), chemin_complet)

    print('[OK] Fichier ecrit   : %s' % chemin_complet)
    print('     Souvenirs inclus : %d / %d' % (len(souvenirs), total))
    print('     Taille           : %d caracteres' % taille)
    print('     Version courte   : %s (%d caracteres)'
          % (chemin_court, taille_court))
    if args.sans_sante:
        print('     Note             : souvenirs de sante retires (--sans-sante)')
    if args.sans_episodique:
        print('     Note             : anecdotes ponctuelles retirees')
    print()
    print('[!] Ce fichier contient des donnees personnelles (toi et tes proches).')
    print('    Il est range dans data/exports/, un dossier ignore par git :')
    print('    ne le copie pas dans le depot NIMM, qui est public.')


if __name__ == '__main__':
    main()
