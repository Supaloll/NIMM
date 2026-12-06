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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cinematique                      # noqa: E402
import equilibrage                      # noqa: E402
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
        orteils = cinematique.point_du_bout(gabarit, points, cumuls, 'pied')
        main = cinematique.point_du_bout(gabarit, points, cumuls, 'avant_bras')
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

    # 1. Le moteur CHERCHE l'equilibre sur chaque position-cle : il avance le
    #    bassin et laisse la cinematique inverse recalculer la jambe.
    equilibre, bilans = equilibrage.mouvement_equilibre(gabarit, mouvement,
                                                        CHEVILLE)
    print('Mouvement : %s (%s)' % (mouvement.get('nom', ident),
                                   mouvement.get('view', '?')))
    for b in bilans:
        d = b['details']
        etat = 'dans la zone' if b['score']['dans_zone'] else 'HORS ZONE'
        print('  t=%.2f  bassin %+6.1f px  CM %6.1f -> %6.1f  (%s)'
              % (b['time'], d.get('deplace', 0.0), d.get('cm_avant',
                                                         b['score'].get('vise', 0)),
                 d.get('cm_apres', b['score'].get('vise', 0)), etat))

    # 2. Verification sur TOUT le cycle interpole, pas seulement aux cles.
    echantillons = equilibrage.cycle(gabarit, CHEVILLE, equilibre,
                                     {'corriger': False})
    hors = [e for e in echantillons if not e['score']['dans_zone']]
    print('  cycle : %d instants verifies, %d hors zone'
          % (len(echantillons), len(hors)))

    lignes, violations = rapport(gabarit, equilibre, CHEVILLE)
    for ligne in lignes:
        print('  ' + ligne)
    for e in hors[:5]:
        violations.append('t=%.2f hors zone (ecart %.0f %% de la base)'
                          % (e['t'], 100 * e['score']['ecart']))
    if not os.path.isdir(SORTIE):
        os.makedirs(SORTIE)
    chemin = os.path.join(SORTIE, ident + '.svg')
    poids = rendu_svg.ecrire(gabarit, equilibre, CHEVILLE, chemin)

    print('')
    print('Fichier  : %s' % chemin)
    print('Poids    : %d octets (limite 40960)' % poids)
    if violations:
        print('VIOLATIONS : %d' % len(violations))
        for v in violations:
            print('  - ' + v)
        print('DONE avec violations')
        return 1
    print('Aucune violation.')
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
