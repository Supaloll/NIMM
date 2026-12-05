# -*- coding: utf-8 -*-
"""Telecharge les photos des exercices du coach dans data/coach_img/.

POURQUOI CE SCRIPT
Les images ne vont pas dans le depot Git : elles sont lourdes et elles
appartiennent a la source (free-exercise-db, domaine public). Le catalogue
versionne ne contient que des CHEMINS ; ce script va les chercher.

CE QU'IL FAIT
  - lit modules/coach/catalogue.json ;
  - telecharge chaque image manquante dans data/coach_img/ ;
  - ne retelecharge jamais ce qui existe deja (sauf --force) ;
  - ecrit une planche de controle : data/coach_img/planche.html, a ouvrir
    d'un double-clic pour voir les 40 exercices et leurs deux positions ;
  - affiche un bilan ASCII (OK / ERR) et sort en code 1 si une image manque.

Aucune donnee personnelle n'est lue ni ecrite. Aucun acces a la base.
"""
import io
import json
import os
import sys
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGUE = os.path.join(RACINE, 'modules', 'coach', 'catalogue.json')
DEST = os.path.join(RACINE, 'data', 'coach_img')
URL_BASE = ('https://raw.githubusercontent.com/yuhonas/free-exercise-db/'
            'main/exercises/')
PREFIXE = 'coach_img/'
ENTETE = {'User-Agent': 'NIMM-coach/1.0 (usage personnel)'}


def charge_catalogue():
    with io.open(CATALOGUE, 'r', encoding='utf-8') as f:
        return json.load(f)


def telecharge(url, chemin, forcer=False):
    """Rend 'deja', 'ok' ou leve une exception."""
    if os.path.exists(chemin) and os.path.getsize(chemin) > 0 and not forcer:
        return 'deja'
    dossier = os.path.dirname(chemin)
    if not os.path.isdir(dossier):
        os.makedirs(dossier)
    requete = urllib.request.Request(url, headers=ENTETE)
    with urllib.request.urlopen(requete, timeout=45) as r:
        donnees = r.read()
    if not donnees:
        raise ValueError('reponse vide')
    with open(chemin, 'wb') as f:
        f.write(donnees)
    return 'ok'


def planche(catalogue):
    """Page de controle, ouvrable sans serveur : les images sont a cote."""
    lignes = [
        '<!DOCTYPE html>',
        '<html lang="fr"><head><meta charset="utf-8">',
        '<title>Coach - planche de controle</title>',
        '<style>',
        'body{font-family:system-ui,sans-serif;background:#121010;color:#e8e8e8;'
        'margin:0;padding:24px}',
        'h1{font-size:1.3rem}',
        '.grille{display:grid;grid-template-columns:repeat(auto-fill,'
        'minmax(300px,1fr));gap:16px}',
        '.carte{background:#1a1614;border:1px solid #3a3530;border-radius:12px;'
        'padding:12px}',
        '.carte h2{font-size:1rem;margin:0 0 4px}',
        '.meta{font-size:.72rem;color:#888;margin:0 0 8px}',
        '.images{display:flex;gap:8px;background:#201c1a;border-radius:8px;'
        'padding:8px}',
        '.images img{width:50%;height:auto;border-radius:6px;background:#201c1a}',
        '.consigne{font-size:.85rem;line-height:1.4;color:#c8c8c8;margin:10px 0 0}',
        '</style></head><body>',
        '<h1>Coach - planche de controle : %d exercices</h1>' % len(
            catalogue['exercices']),
        '<p class="meta">Deux positions par exercice : c\'est ce qui alterne '
        'pendant la seance. Genere par outils/telecharger_images_coach.py.</p>',
        '<div class="grille">',
    ]
    for e in catalogue['exercices']:
        images = ''.join(
            '<img src="%s" alt="" loading="lazy">' % i[len(PREFIXE):]
            for i in e['images'])
        lignes.append(
            '<div class="carte">'
            '<h2>%s</h2>'
            '<p class="meta">%s | %s | %s | niveau %d</p>'
            '<div class="images">%s</div>'
            '<p class="consigne">%s</p>'
            '</div>' % (e['nom'], e['type'], '/'.join(e['zones']),
                        e['materiel'], e['niveau'], images, e['consigne']))
    lignes += ['</div></body></html>']
    chemin = os.path.join(DEST, 'planche.html')
    with io.open(chemin, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lignes))
    return chemin


def main():
    forcer = '--force' in sys.argv
    catalogue = charge_catalogue()
    if not os.path.isdir(DEST):
        os.makedirs(DEST)

    total, ok, deja, erreurs = 0, 0, 0, []
    for e in catalogue['exercices']:
        for image in e['images']:
            total += 1
            relatif = image[len(PREFIXE):] if image.startswith(PREFIXE) else image
            chemin = os.path.join(DEST, relatif.replace('/', os.sep))
            url = URL_BASE + relatif
            try:
                etat = telecharge(url, chemin, forcer)
                if etat == 'ok':
                    ok += 1
                else:
                    deja += 1
            except (urllib.error.HTTPError, urllib.error.URLError,
                    ValueError, OSError) as err:
                erreurs.append('%s -> %s' % (relatif, err))

    chemin_planche = planche(catalogue)

    print('Images : %d demandees, %d telechargees, %d deja la, %d en erreur.'
          % (total, ok, deja, len(erreurs)))
    for ligne in erreurs:
        print('  ERR ' + ligne)
    print('Planche de controle : ' + chemin_planche)
    print('Dossier : ' + DEST)
    if erreurs:
        print('DONE avec erreurs')
        return 1
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
