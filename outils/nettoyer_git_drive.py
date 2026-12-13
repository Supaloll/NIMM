# -*- coding: utf-8 -*-
"""Nettoie le dossier .git pollue par Google Drive.

POURQUOI CE SCRIPT
Le dossier NIMM vit dans un dossier synchronise par Google Drive. Drive
depose un fichier "desktop.ini" dans chaque sous-dossier, y compris dans
.git/refs : git les lit alors comme des branches fantomes et affiche
"warning: ignoring broken ref ...". La ligne de commande s'en accommode,
mais GitHub Desktop n'est pas tolerant et montre des erreurs a l'ouverture
du depot. Ce nettoyage avait deja ete fait le 08/12/2026 (318 fichiers) ;
il a ete refait le 13/12/2026 (319 fichiers) : c'est pour ca que le script
existe, et qu'il se relance d'un double-clic.

CE QU'IL FAIT
  1. copie les fichiers sensibles de .git (refs, index, config, logs,
     worktrees, packed-refs, HEAD...) dans _a_supprimer/git_<date>/ ;
  2. retire tous les desktop.ini presents dans .git, et rien d'autre ;
  3. retire les references git illisibles (fichier vide, octets nuls,
     empreinte qui ne correspond a aucun objet), apres les avoir copiees ;
  4. range les fichiers temporaires d'edition (.MERGE_MSG.swp, kilo,
     index.lock) dans la copie de securite ;
  5. verifie avec git que plus aucune reference n'est cassee.

USAGE
    python outils/nettoyer_git_drive.py              nettoie
    python outils/nettoyer_git_drive.py --simulation regarde sans toucher
    python outils/nettoyer_git_drive.py --aide       ce texte

Aucune donnee personnelle n'est lue ni ecrite. Le script ne touche qu'au
dossier .git : ni les fichiers de travail ni .git/objects ne sont modifies.
"""
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT_DIR = os.path.join(RACINE, '.git')
SAUVEGARDES = os.path.join(RACINE, '_a_supprimer')

# Entrees de .git recopiees avant toute suppression (objects et hooks exclus :
# objects est lourd et jamais touche, hooks n'est pas concerne).
ENTREES_A_SAUVEGARDER = [
    'HEAD', 'ORIG_HEAD', 'FETCH_HEAD', 'config', 'index', 'packed-refs',
    'refs', 'logs', 'worktrees',
]
# Fichiers temporaires d'edition ou d'outillage, ranges dans la sauvegarde.
TEMPORAIRES = ['.MERGE_MSG.swp', 'MERGE_MSG', 'kilo', 'index.lock']

MOTIF_SHA = re.compile(r'^[0-9a-f]{40}$|^[0-9a-f]{64}$')

echecs = []


def dit(texte=''):
    print(texte)


def git(*arguments, texte=True):
    """Lance git dans le depot et renvoie (code, stdout, stderr)."""
    commande = ['git', '-C', RACINE] + list(arguments)
    try:
        r = subprocess.run(commande, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        return r.returncode, r.stdout, r.stderr
    except OSError as exc:
        return 1, '', str(exc)


def horodatage():
    return datetime.now().strftime('%Y%m%d_%H%M%S')


def dossier_sauvegarde():
    return os.path.join(SAUVEGARDES, 'git_' + horodatage())


def copie_filet(destination, simulation):
    """Recopie les fichiers sensibles de .git. Renvoie la liste copiee."""
    copiees = []
    if simulation:
        return ['(simulation : rien copie)']
    os.makedirs(destination, exist_ok=True)
    for nom in ENTREES_A_SAUVEGARDER:
        source = os.path.join(GIT_DIR, nom)
        if not os.path.exists(source):
            continue
        cible = os.path.join(destination, nom)
        try:
            if os.path.isdir(source):
                shutil.copytree(source, cible,
                                ignore=shutil.ignore_patterns('desktop.ini'))
            else:
                shutil.copy2(source, cible)
            copiees.append(nom)
        except OSError as exc:
            echecs.append('copie %s : %s' % (nom, exc))
    return copiees


def liste_desktop_ini():
    trouves = []
    for dossier, _sous_dossiers, fichiers in os.walk(GIT_DIR):
        for fichier in fichiers:
            if fichier.lower() == 'desktop.ini':
                trouves.append(os.path.join(dossier, fichier))
    return trouves


def ecrit_manifeste(destination, lignes, simulation):
    if simulation:
        return None
    chemin = os.path.join(destination, 'recapitulatif.txt')
    try:
        with open(chemin, 'w', encoding='utf-8') as sortie:
            sortie.write(chr(10).join(lignes) + chr(10))
    except OSError as exc:
        echecs.append('manifeste : %s' % exc)
        return None
    return chemin


def objet_existe(empreinte, cache):
    if empreinte in cache:
        return cache[empreinte]
    code, _sortie, _erreur = git('cat-file', '-e', empreinte)
    cache[empreinte] = (code == 0)
    return cache[empreinte]


def ref_lisible(chemin, cache):
    """Vrai si le fichier est une reference git exploitable."""
    try:
        with open(chemin, 'rb') as entree:
            brut = entree.read().strip()
    except OSError:
        return False
    if not brut or b'\x00' in brut:
        return False
    if brut.startswith(b'ref: '):
        cible = brut[5:].decode('utf-8', 'replace').strip()
        return os.path.isfile(os.path.join(GIT_DIR, cible))
    texte = brut.decode('ascii', 'replace')
    if not MOTIF_SHA.match(texte):
        return False
    return objet_existe(texte, cache)


def refs_illisibles():
    """Parcourt .git/refs et renvoie les fichiers qui ne sont pas des refs."""
    cassees = []
    cache = {}
    racine_refs = os.path.join(GIT_DIR, 'refs')
    for dossier, _sous_dossiers, fichiers in os.walk(racine_refs):
        for fichier in fichiers:
            if fichier.lower() == 'desktop.ini':
                continue  # traite a l'etape 2, avec les autres desktop.ini
            chemin = os.path.join(dossier, fichier)
            if not ref_lisible(chemin, cache):
                cassees.append(chemin)
    return cassees


def supprime_refs(cassees, destination, simulation):
    """Copie puis retire les refs illisibles. Renvoie les chemins retires."""
    retirees = []
    for chemin in cassees:
        relatif = os.path.relpath(chemin, GIT_DIR)
        dit('  ref illisible : %s' % relatif)
        if simulation:
            retirees.append(relatif)
            continue
        cible = os.path.join(destination, 'refs_retirees', relatif)
        try:
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            shutil.copy2(chemin, cible)
            os.remove(chemin)
            retirees.append(relatif)
        except OSError as exc:
            echecs.append('ref %s : %s' % (relatif, exc))
    return retirees


def retire_temporaires(destination, simulation):
    """Range les fichiers temporaires connus. Renvoie ceux traites."""
    traites = []
    for nom in TEMPORAIRES:
        chemin = os.path.join(GIT_DIR, nom)
        if not os.path.isfile(chemin):
            continue
        if simulation:
            traites.append('%s (serait range)' % nom)
            continue
        try:
            if nom == 'index.lock':
                # Un verrou ne se retire que si git repond : sinon, un git
                # est peut-etre en train de travailler et on n'y touche pas.
                code, _sortie, _erreur = git('rev-parse', '--git-dir')
                if code != 0:
                    echecs.append('index.lock laisse en place (git ne repond pas)')
                    continue
            shutil.move(chemin, os.path.join(destination, nom))
            traites.append('%s (range)' % nom)
        except OSError as exc:
            echecs.append('%s : %s' % (nom, exc))
    return traites


def verifie_git():
    """Relit les references avec git et renvoie les avertissements restants."""
    _code, sortie, erreur = git('for-each-ref', '--format=%(refname)')
    avertissements = [ligne for ligne in erreur.splitlines()
                      if 'broken ref' in ligne]
    return sortie.splitlines(), avertissements


def etat_travail():
    _code, sortie, _erreur = git('status', '--short')
    return [ligne for ligne in sortie.splitlines() if ligne.strip()]


def main(arguments):
    simulation = ('--simulation' in arguments) or ('--dry-run' in arguments)
    if ('--aide' in arguments) or ('--help' in arguments) or ('-h' in arguments):
        dit(__doc__)
        return 0

    dit('= Depot : %s' % RACINE)
    if not os.path.isdir(GIT_DIR):
        dit('ERR : aucun dossier .git ici. Rien a faire.')
        return 1
    if simulation:
        dit('= Mode simulation : rien ne sera supprime.')

    destination = dossier_sauvegarde()

    # 1) Copie de securite
    copiees = copie_filet(destination, simulation)
    dit('= Copie de securite : %s' % ('aucune' if simulation else destination))
    dit('  elements copies : %s' % (', '.join(copiees) or 'aucun'))

    # 2) desktop.ini dans .git
    ini = liste_desktop_ini()
    dit('= desktop.ini trouves dans .git : %d' % len(ini))
    lignes_manifeste = [
        'Nettoyage .git du ' + datetime.now().strftime('%d/%m/%Y %H:%M:%S'),
        'Depot : ' + RACINE,
        '',
        'desktop.ini retires (%d) :' % len(ini),
    ]
    retires = 0
    for chemin in ini:
        relatif = os.path.relpath(chemin, GIT_DIR)
        lignes_manifeste.append('  ' + relatif)
        if simulation:
            continue
        try:
            os.remove(chemin)
            retires += 1
        except OSError as exc:
            echecs.append('desktop.ini %s : %s' % (relatif, exc))
    dit('  retires : %d' % (len(ini) if simulation else retires))

    # 3) References illisibles
    cassees = refs_illisibles()
    dit('= references illisibles hors desktop.ini : %d' % len(cassees))
    refs_retirees = supprime_refs(cassees, destination, simulation)

    # 4) Fichiers temporaires
    traites = retire_temporaires(destination, simulation)
    dit('= fichiers temporaires ranges : %s' % (', '.join(traites) or 'aucun'))

    # Manifeste de tracabilite
    lignes_manifeste += ['', 'references retirees (%d) :' % len(refs_retirees)]
    lignes_manifeste += ['  ' + r for r in refs_retirees]
    lignes_manifeste += ['', 'fichiers temporaires ranges : %s'
                         % (', '.join(traites) or 'aucun')]
    manifeste = ecrit_manifeste(destination, lignes_manifeste, simulation)
    if manifeste:
        dit('  tracabilite : %s' % manifeste)

    # 5) Verification
    refs_saines, avertissements = verifie_git()
    dit('= references git saines : %d' % len(refs_saines))
    if avertissements:
        dit('= ATTENTION : git signale encore %d reference(s) cassee(s) :'
            % len(avertissements))
        for ligne in avertissements[:20]:
            dit('  ' + ligne)
    else:
        dit('= OK : aucune reference cassee.')
    travail = etat_travail()
    dit('= fichiers de travail en attente : %d' % len(travail))

    if echecs:
        dit('')
        dit('= Echecs (%d) :' % len(echecs))
        for ligne in echecs:
            dit('  ' + ligne)
        dit('  (un fichier verrouille par Google Drive se libere en mettant'
            ' la synchronisation en pause, puis en relancant ce lanceur)')
        return 2

    dit('')
    dit('TERMINE : nettoyage OK.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
