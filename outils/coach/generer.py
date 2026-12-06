# -*- coding: utf-8 -*-
"""Genere le SVG anime d'un mouvement, et un rapport de validation.

Usage :
    python outils/coach/generer.py squat
    python outils/coach/generer.py squat --demo      (page de demonstration)

Ce script est un OUTIL DE FABRICATION : il ne tourne pas pendant une seance.
NIMM affiche le SVG produit, range dans frontend/coach_anim/.
"""
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cinematique                      # noqa: E402
import contraintes                      # noqa: E402
import equilibrage                      # noqa: E402
import poses                            # noqa: E402
import rendu_svg                        # noqa: E402


RACINE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
GABARIT = os.path.join(RACINE, 'outils', 'coach', 'gabarit.json')
MOUVEMENTS = os.path.join(RACINE, 'modules', 'coach', 'mouvements')
SORTIE = os.path.join(RACINE, 'frontend', 'coach_anim')
CHEVILLE = (161.0, 207.0)      # point de contact fixe dans le cadre 320x240


def charge(chemin):
    with io.open(chemin, 'r', encoding='utf-8') as f:
        return json.load(f)


def longueur(gabarit, depart, nom):
    """Longueur d'un segment, lue au seul endroit ou elle existe."""
    return float(gabarit['segments'][nom].get('longueur', 0.0))


def rapport(gabarit, mouvement, cheville):
    """Verifie le mouvement et calcule les positions de chaque image-cle.

    Rend (lignes du rapport, violations). Une violation n'empeche pas la
    generation : elle est DITE, et c'est a l'auteur du mouvement de corriger.
    """
    violations = []
    lignes = []
    precedent = None

    # Marge minimale exigee entre le centre de masse et le talon : 15 % de la
    # longueur du pied. « Dedans » ne suffit pas — un centre de masse colle au
    # talon tient en theorie et tombe en pratique.
    pied = gabarit['segments']['pied']
    base = float(pied.get('longueur', 41))
    seuil = base * 0.15

    for cle in mouvement['keyframes']:
        angles = {n: v for n, v in cle.items() if n != 'time'}
        fautes = cinematique.dans_les_bornes(gabarit, angles)
        violations.extend(['t=%.2f %s' % (cle['time'], f) for f in fautes])

        points, cumuls = cinematique.positions(gabarit, cheville, angles)
        # ATTENTION : points[nom] est deja l'articulation DISTALE du segment.
        # `point_du_bout` ajoutait donc une longueur de trop : le rapport
        # affichait une main 26 px trop bas et des orteils 11 px trop loin.
        main = points['avant_bras']
        orteils = poses.contact_depuis_cheville(gabarit, cheville, 'pointe', 0.0)
        eq = cinematique.equilibre(gabarit, points, cumuls, cheville)
        lignes.append(
            't=%.2f  genou=(%.1f, %.1f)  hanche=(%.1f, %.1f)  '
            'epaule=(%.1f, %.1f)  main=(%.1f, %.1f)  CM x=%.1f (%+.1f du talon)'
            % (cle['time'], points['tibia'][0], points['tibia'][1],
               points['cuisse'][0], points['cuisse'][1],
               points['tronc'][0], points['tronc'][1], main[0], main[1],
               eq['cm'][0], eq['marge_arriere']))

        if eq['marge_arriere'] < seuil:
            violations.append(
                't=%.2f centre de masse a %.1f px du talon, seuil %.1f px '
                '(la posture tombe en arriere)'
                % (cle['time'], eq['marge_arriere'], seuil))

        # Le pied est la racine : il ne doit pas bouger d'une image a l'autre.
        if precedent is not None:
            ecart = max(abs(orteils[0] - precedent[0]),
                        abs(orteils[1] - precedent[1]))
            if ecart > 0.5:
                violations.append(
                    't=%.2f le bout du pied bouge de %.2f px'
                    % (cle['time'], ecart))
        precedent = orteils

        # Rien sous le sol : ~8 px sous la cheville pour ce gabarit.
        bas = float(gabarit['segments']['pied'].get('bas_du_pied', 8))
        if points['pied'][1] + bas > cheville[1] + bas + 0.5:
            violations.append('t=%.2f pied sous le sol' % cle['time'])

    return lignes, violations


def rapport_appuis(gabarit, mouvement, cheville):
    """Verifie un mouvement a appuis fixes : orteils, main, equilibre, cadre.

    POURQUOI PAS `rapport()` ICI : celui-ci suppose que le pied est la seule
    racine et que la base de sustentation est le pied. Pour une pompe il y a
    DEUX contacts fixes (orteils et main) et la base est le SEGMENT qui les
    relie. Confondre les deux ferait passer un corps qui bascule pour un corps
    stable — exactement l'erreur que Laurent avait vue a l'oeil sur le squat.
    """
    violations = []
    lignes = []
    appuis = mouvement['appuis_fixes']
    rotation = float(mouvement['racine']['angle'])
    sol_y = float(mouvement['sol_y'])
    for cle in mouvement['keyframes']:
        t = cle['time']
        angles = {n: v for n, v in cle.items() if n != 'time'}
        violations.extend(['t=%.2f %s' % (t, f) for f in
                           cinematique.dans_les_bornes(gabarit, angles)])
        points, cumuls = cinematique.positions(gabarit, cheville, angles,
                                               rotation)
        # 1. Les deux appuis doivent etre a leur place, au demi-pixel.
        main = points['avant_bras']
        orteils = poses.contact_depuis_cheville(gabarit, cheville, 'pointe',
                                                rotation)
        for nom, atteint, vise in (('main', main, appuis['main']),
                                   ('orteils', orteils, appuis['pointe'])):
            ecart = max(abs(atteint[0] - vise[0]), abs(atteint[1] - vise[1]))
            if ecart > 0.5:
                violations.append('t=%.2f %s a %.2f px de son appui'
                                  % (t, nom, ecart))
        # 2. Aucun point du pied sous le sol.
        bas = poses.contact_le_plus_bas(gabarit, cheville, rotation)
        if bas > sol_y + 0.5:
            violations.append('t=%.2f un point du pied passe sous le sol' % t)
        # 3. Le centre de masse doit tomber ENTRE les appuis.
        eq = poses.equilibre_appuis(gabarit, points, cumuls, appuis)
        if not eq['dans_base']:
            violations.append('t=%.2f centre de masse x=%.1f hors de la base '
                              '%.1f..%.1f' % (t, eq['cm'][0], eq['base'][0],
                                              eq['base'][1]))
        # 4. Rien hors du cadre 320x240. La tete est dessinee AUTOUR de son
        #    point (28 px), d'ou la marge de 30 px de chaque cote.
        xs = [p[0] for p in points.values()]
        ys = [p[1] for p in points.values()]
        if min(xs) < 30 or max(xs) > 290 or min(ys) < 30 or max(ys) > 235:
            violations.append('t=%.2f sort du cadre (x %.0f..%.0f, '
                              'y %.0f..%.0f)'
                              % (t, min(xs), max(xs), min(ys), max(ys)))
        lignes.append('t=%.2f  hanche=(%.1f, %.1f)  epaule=(%.1f, %.1f)  '
                      'main=(%.1f, %.1f)  CM x=%.1f (%.0f %% de la base)'
                      % (t, points['cuisse'][0], points['cuisse'][1],
                         points['tronc'][0], points['tronc'][1],
                         main[0], main[1], eq['cm'][0], 100 * eq['fraction']))
    return lignes, violations



def contacts_de(gabarit, mouvement, cheville, rotation):
    """Les appuis declares FIXES, avec la fonction qui dit ou ils sont vraiment.

    Rend {nom: (fonction(points, cumuls) -> (x, y), cible (x, y))}.
    Un appui inconnu n'est pas ignore en silence : il leve, sinon on croirait
    qu'il est verifie.
    """
    appuis = mouvement.get('appuis_fixes') or {}
    sortie = {}
    for nom, cible in appuis.items():
        if nom == 'main':
            sortie['main'] = (lambda pts, cum: pts['avant_bras'],
                              (float(cible[0]), float(cible[1])))
        elif nom in ('pointe', 'talon'):
            sortie[nom] = (
                lambda pts, cum, n=nom: poses.contact_depuis_cheville(
                    gabarit, cheville, n, rotation),
                (float(cible[0]), float(cible[1])))
        else:
            raise KeyError('appui inconnu, donc non verifie : ' + nom)
    return sortie


def main():
    if len(sys.argv) < 2:
        print('usage : python outils/coach/generer.py <mouvement>')
        return 2
    ident = sys.argv[1]
    gabarit = charge(GABARIT)
    chemin_mouvement = os.path.join(MOUVEMENTS, ident + '.json')
    if not os.path.isfile(chemin_mouvement):
        print('ERR mouvement introuvable : ' + chemin_mouvement)
        return 1
    mouvement = charge(chemin_mouvement)
    mode = mouvement.get('mode', 'angles')
    sol = None

    if mode == 'appuis':
        # Ce mouvement ne donne AUCUN angle : il donne les appuis fixes et la
        # position du bassin. poses.py en deduit les angles de chaque image.
        mouvement, bilans = poses.resoudre(gabarit, mouvement)
        cheville = (float(mouvement['racine']['position'][0]),
                    float(mouvement['racine']['position'][1]))
        appuis = mouvement['appuis_fixes']
        sol = poses.sol_du_mouvement(mouvement)
        print('Mouvement : %s (%s), %d images resolues depuis les appuis'
              % (mouvement.get('nom', ident), mouvement.get('view', '?'),
                 len(mouvement['keyframes'])))
        for b in bilans:
            print('  t=%.2f  hanche=(%.1f, %.1f)  epaule=(%.1f, %.1f)  %s'
                  % (b['time'], b['bassin'][0], b['bassin'][1],
                     b['epaule'][0], b['epaule'][1],
                     'ok' if not b['hors_bornes']
                     else 'HORS BORNES ' + '; '.join(b['hors_bornes'])))
        lignes, violations = rapport_appuis(gabarit, mouvement, cheville)
    else:
        # 1. Le moteur CHERCHE l'equilibre sur chaque position-cle : il avance
        #    le bassin et laisse la cinematique inverse recalculer la jambe.
        mouvement, bilans = equilibrage.mouvement_equilibre(gabarit, mouvement,
                                                            CHEVILLE)
        print('Mouvement : %s (%s)' % (mouvement.get('nom', ident),
                                       mouvement.get('view', '?')))
        for b in bilans:
            d = b['details']
            etat = 'dans la zone' if b['score']['dans_zone'] else 'HORS ZONE'
            print('  t=%.2f  bassin %+6.1f px  CM %6.1f -> %6.1f  (%s)'
                  % (b['time'], d.get('deplace', 0.0),
                     d.get('cm_avant', b['score'].get('vise', 0)),
                     d.get('cm_apres', b['score'].get('vise', 0)), etat))

        # 2. Verification sur TOUT le cycle interpole, pas seulement aux cles.
        echantillons = equilibrage.cycle(gabarit, CHEVILLE, mouvement,
                                         {'corriger': False})
        hors = [e for e in echantillons if not e['score']['dans_zone']]
        print('  cycle : %d instants verifies, %d hors zone'
              % (len(echantillons), len(hors)))
        lignes, violations = rapport(gabarit, mouvement, CHEVILLE)
        for e in hors[:5]:
            violations.append('t=%.2f hors zone (ecart %.0f %% de la base)'
                              % (e['t'], 100 * e['score']['ecart']))
        cheville = CHEVILLE

    for ligne in lignes:
        print('  ' + ligne)

    # ── LES AVERTISSEMENTS (non bloquants) ──
    # Des doutes de credibilite : centre de masse trop pres du talon, pied qui
    # bouge. Ce n'est pas physiquement impossible, donc ca ne bloque pas — mais
    # ca se dit, sinon on ne le saura jamais.
    if violations:
        print('')
        print('AVERTISSEMENTS : %d (non bloquants)' % len(violations))
        for v in violations:
            print('  - ' + v)

    # ── LA PORTE UNIQUE ──
    # Rien n'est ecrit avant que TOUTES les contraintes soient verifiees, et une
    # violation ne remplace jamais un fichier valide. C'est la regle posee le
    # 06/12/2026 : le moteur doit savoir dire non.
    rotation = float((mouvement.get('racine') or {}).get('angle', 0.0))
    contacts = contacts_de(gabarit, mouvement, cheville, rotation)
    fautes = contraintes.verifier(
        gabarit, mouvement, {'position': cheville, 'angle': rotation},
        sol_y=(float(mouvement['sol_y']) if mode == 'appuis' else None),
        contacts=contacts)

    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    chemin = os.path.join(SORTIE, ident + '.svg')
    modele = contraintes.empreinte(gabarit)
    ancienne = rendu_svg.modele_de(chemin)
    if ancienne and ancienne != modele:
        print('')
        print('AVERTISSEMENT : le SVG present vient d un AUTRE modele physique '
              '(%s, aujourd hui %s).' % (ancienne, modele))
        print('                Il est a regenerer, pas forcement faux.')

    if fautes:
        print('')
        for ligne in contraintes.texte(fautes):
            print(ligne)
        print('')
        print('REFUS : le SVG n a PAS ete ecrit (modele physique %s).' % modele)
        if os.path.isfile(chemin):
            print('L ancien fichier est conserve : ' + chemin)
        return 1

    poids = rendu_svg.ecrire(gabarit, mouvement, cheville, chemin, sol, modele)
    print('')
    print('Fichier  : %s' % chemin)
    print('Poids    : %d octets (limite 40960)' % poids)
    print('Modele   : %s' % modele)
    print('Aucune violation.')
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
