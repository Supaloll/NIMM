# -*- coding: utf-8 -*-
"""Valeurs anatomiques de REFERENCE, lues par OpenSim (outil hors chaîne NIMM).

USAGE (dans l'environnement isole, PAS avec le python de NIMM)
    micromamba run -n opensim python outils/coach/verif_opensim.py [chemin.osim]

ROLE
    OpenSim est ici un JUGE externe : il charge le modele de reference, laisse sa
    propre cinematique calculer les transformations (couplages compris), et sort
    les valeurs de reference. On compare ensuite avec notre extracteur XML
    (outils/coach/importer_anatomie.py). OpenSim n'entre jamais dans NIMM.

PRECAUTIONS (demandes par Laurent, 07/12/2026)
    - on part de la posture du modele (initSystem), on n'ecrase PAS les coordonnees
      a zero : on distingue POSTURE PAR DEFAUT, CONFIGURATION ZERO et NEUTRE
      ANATOMIQUE ;
    - on lit les transformations des corps ET des deux frames de chaque joint ;
    - centres articulaires, markers, masses, centres de masse, projections
      sagittale et frontale ;
    - test de signe : on fait varier les VRAIES coordonnees de +5 deg et OpenSim
      recalcule (couplages inclus) ;
    - verification de la conservation de la masse totale et du centre de masse ;
    - valeurs MESUREES (OpenSim) nettement separees des valeurs ESTIMEES (nous) ;
    - version OpenSim et empreinte SHA-256 du .osim consignees.

SORTIE
    - console : resume lisible (ASCII) ;
    - fichiers : un JSON complet + un rapport texte (UTF-8), dans le dossier donne
      par --sortie (defaut : %TEMP%\\nimm_anatomie).
"""
import sys
import os
import json
import math
import hashlib
import argparse

sys.stdout.reconfigure(encoding='utf-8')
import opensim as osim

MODEL_DEFAUT = os.path.join(os.environ.get('TEMP', '.'), 'nimm_anatomie',
                            'RajagopalLaiUhlrich2023.osim')

# Articulations qui nous interessent : nom OpenSim -> nom NIMM.
ARTICULATIONS = [
    ('hip_r', 'hanche'),
    ('walker_knee_r', 'genou'),
    ('ankle_r', 'cheville'),
    ('subtalar_r', 'sous_astragalienne'),
    ('mtp_r', 'orteils'),
    ('acromial_r', 'epaule'),
    ('elbow_r', 'coude'),
    ('radius_hand_r', 'poignet'),
    ('back', 'dos'),
]

# Coordonnees dont on teste le SIGNE en les faisant varier de +5 deg.
COORDS_TEST = [
    'hip_flexion_r', 'knee_angle_r', 'ankle_angle_r', 'subtalar_angle_r',
    'mtp_angle_r', 'arm_flex_r', 'elbow_flex_r', 'lumbar_extension',
]

ANGLE_TEST_DEG = 5.0


# ────────────────────────────── petits outils ──────────────────────────────

def mm(x):
    return float(x) * 1000.0


def vt(v):
    """SimTK Vec3 -> (x, y, z) flottants."""
    try:
        return (float(v[0]), float(v[1]), float(v[2]))
    except Exception:
        return (float(v.get(0)), float(v.get(1)), float(v.get(2)))


def p3mm(v):
    x, y, z = vt(v)
    return (mm(x), mm(y), mm(z))


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, 'rb') as f:
        for bloc in iter(lambda: f.read(65536), b''):
            h.update(bloc)
    return h.hexdigest()


def rotmat(tf):
    """Matrice 3x3 d'un SimTK.Transform, ou None si indisponible."""
    try:
        R = tf.R()
        return [[float(R.get(i, j)) for j in range(3)] for i in range(3)]
    except Exception:
        return None


def corps_de_frame(frame):
    """Corps porteur reel d'une frame (suit les frames offset jusqu'au corps)."""
    try:
        return frame.findBaseFrame().getName()
    except Exception:
        return frame.getName()


def get_par_nom(ensemble, nom):
    """Element d'un set par nom, ou None (get(name) peut lever selon le cas)."""
    try:
        e = ensemble.get(nom)
        if e is not None and e.getName() == nom:
            return e
    except Exception:
        pass
    for i in range(ensemble.getSize()):
        if ensemble.get(i).getName() == nom:
            return ensemble.get(i)
    return None


# ─────────────────────── 1. positions des corps et des frames ───────────────────────

def corps_positions(model, state):
    """{nom_corps: position de l'origine dans le repere sol, en mm}."""
    sortie = {}
    bs = model.getBodySet()
    for i in range(bs.getSize()):
        b = bs.get(i)
        sortie[b.getName()] = p3mm(b.getTransformInGround(state).p())
    return sortie


def frame_position(frame, state):
    return p3mm(frame.getTransformInGround(state).p())


def corps_cdg_positions(model, state):
    """{nom_corps: position de son CENTRE DE MASSE dans le sol, en mm}.

    Mesurer un DEPLACEMENT sur l'origine d'un corps ne marche pas quand cette
    origine EST le joint (orteils, main...) : tourner le corps autour de son
    propre joint ne deplace pas son origine. Le centre de masse, lui, est decale
    et bouge. C'est pour cela qu'on mesure des centres de masse.
    """
    sortie = {}
    bs = model.getBodySet()
    for i in range(bs.getSize()):
        b = bs.get(i)
        try:
            sortie[b.getName()] = p3mm(
                b.findStationLocationInGround(state, b.getMassCenter()))
        except Exception:
            sortie[b.getName()] = None
    return sortie


def _subtree_com(model, state, corps):
    """Centre de masse (sol, mm) de l'ENSEMBLE des corps donnes, pondere par
    leur masse. C'est le point le plus honnete pour dire « le segment bouge ou » :
    il ne depend pas du choix arbitraire d'un corps, et il inclut tout le membre
    distal (pour la cheville : le pied entier, pas le seul talus)."""
    sx = sy = sz = 0.0
    mt = 0.0
    for nom in corps:
        b = get_par_nom(model.getBodySet(), nom)
        if b is None:
            continue
        try:
            cm = p3mm(b.findStationLocationInGround(state, b.getMassCenter()))
        except Exception:
            continue
        m = b.getMass()
        sx += m * cm[0]
        sy += m * cm[1]
        sz += m * cm[2]
        mt += m
    if mt <= 0:
        return None
    return (sx / mt, sy / mt, sz / mt)


def centres_articulations(model, state):
    """Pour chaque joint : centre (frame parent), position (frame enfant) et
    l'ECART entre les deux (doit etre ~0 en posture neutre : c'est un controle).

    Un centre articulaire est la FRAME du joint, pas l'origine du corps.
    """
    sortie = {}
    joints = model.getJointSet()
    for i in range(joints.getSize()):
        j = joints.get(i)
        try:
            pf = j.getParentFrame()
            cf = j.getChildFrame()
        except Exception:
            continue
        pp = frame_position(pf, state)
        pc = frame_position(cf, state)
        sortie[j.getName()] = {
            'parent_frame': pf.getName(),
            'child_frame': cf.getName(),
            'parent_base': corps_de_frame(pf),
            'child_base': corps_de_frame(cf),
            'centre_mm': pp,
            'child_mm': pc,
            'ecart_mm': dist(pp, pc),
        }
    return sortie


def markers_positions(model, state):
    """{nom_marker: (position sol mm, corps porteur)}."""
    sortie = {}
    ms = model.getMarkerSet()
    for i in range(ms.getSize()):
        m = ms.get(i)
        try:
            p = p3mm(m.getLocationInGround(state))
        except Exception:
            continue
        sortie[m.getName()] = {'pos_mm': p, 'corps': corps_de_frame(m)}
    return sortie


def longueurs(centres):
    """Longueurs utiles, en mm, entre CENTRES ARTICULAIRES (meme convention
    que l'extracteur : distance entre centres, pas reperes osseux)."""
    def c(nom):
        v = centres.get(nom)
        return v['centre_mm'] if v else None

    def d(a, b):
        pa, pb = c(a), c(b)
        return dist(pa, pb) if pa and pb else None

    return {
        'femur': d('hip_r', 'walker_knee_r'),
        'tibia': d('walker_knee_r', 'ankle_r'),
        'arriere_pied': d('ankle_r', 'subtalar_r'),
        'avant_pied': d('subtalar_r', 'mtp_r'),
        'cheville_metatarse': d('ankle_r', 'mtp_r'),
        'humerus': d('acromial_r', 'elbow_r'),
        'avant_bras': d('elbow_r', 'radius_hand_r'),
        'hanche_cheville': d('hip_r', 'ankle_r'),
        'hanche_epaule': d('hip_r', 'acromial_r'),
        'coude_poignet': d('elbow_r', 'radius_hand_r'),
        'bassin_hanches': d('hip_r', 'hip_l'),
        'epaules': d('acromial_r', 'acromial_l'),
        'genoux': d('walker_knee_r', 'walker_knee_l'),
    }


def projections(centres, origine='hip_r'):
    """Vecteurs entre centres et projections sagittale/frontale.

    Repere sol OpenSim : X avant-arriere, Y vertical, Z lateral (droite = +Z).
    sagittale = avant + vertical ; frontale = vertical + lateral.
    """
    o = centres.get(origine)
    if not o:
        return {}
    o = o['centre_mm']
    sortie = {}
    for nom, v in centres.items():
        p = v['centre_mm']
        dx, dy, dz = p[0] - o[0], p[1] - o[1], p[2] - o[2]
        sortie[nom] = {
            'avant_mm': dx,
            'haut_mm': dy,
            'lateral_mm': dz,
            'norme_3d_mm': math.sqrt(dx * dx + dy * dy + dz * dz),
            'sagittale_mm': math.hypot(dx, dy),
            'frontale_mm': math.hypot(dy, dz),
        }
    return sortie


# ─────────────────────────────── 2. les masses ───────────────────────────────

def masses(model, state):
    """Masses par corps, centres de masse locaux et dans le sol, total, CdG."""
    bs = model.getBodySet()
    par_corps = {}
    somme = 0.0
    for i in range(bs.getSize()):
        b = bs.get(i)
        m = b.getMass()
        somme += m
        local = p3mm(b.getMassCenter())
        try:
            sol = p3mm(b.findStationLocationInGround(state, b.getMassCenter()))
        except Exception:
            sol = None
        par_corps[b.getName()] = {
            'masse_kg': m,
            'centre_local_mm': local,
            'centre_sol_mm': sol,
        }
    total = model.getTotalMass(state)
    try:
        cdg = p3mm(model.calcMassCenterPosition(state))
    except Exception:
        cdg = None
    return {
        'par_corps': par_corps,
        'somme_masses_kg': somme,
        'total_openSim_kg': total,
        'ecart_somme_total_kg': abs(somme - total),
        'centre_masse_global_mm': cdg,
    }


# ─────────────────── 3. le test de signe (vraies coordonnees) ───────────────────

def arbre(model):
    """{corps_parent: [(corps_enfant, nom_joint), ...]} d'apres les joints."""
    children = {}
    joints = model.getJointSet()
    for i in range(joints.getSize()):
        j = joints.get(i)
        try:
            pb = corps_de_frame(j.getParentFrame())
            cb = corps_de_frame(j.getChildFrame())
        except Exception:
            continue
        children.setdefault(pb, []).append((cb, j.getName()))
    return children


def descendants(children, racine):
    vus = []
    pile = [racine]
    while pile:
        c = pile.pop()
        for (cb, _jn) in children.get(c, []):
            if cb not in vus and cb != racine:
                vus.append(cb)
                pile.append(cb)
    return vus


def joint_de_coord(model, coord_name):
    """Joint proprietaire d'une coordonnee (via Coordinate.getJoint())."""
    coord = get_par_nom(model.getCoordinateSet(), coord_name)
    if coord is None:
        return None
    try:
        return coord.getJoint()
    except Exception:
        return None


def test_signe(model, state, children, coord_name, angle_deg=ANGLE_TEST_DEG,
               gerer_verrou=True):
    """Fait varier une VRAIE coordonnee de +angle et laisse OpenSim recalculer.

    On mesure le deplacement (mm) du corps distal le plus eloigne, dans le repere
    sol. Les couplages (ex. mecanisme du genou) sont pris en compte par OpenSim.
    """
    coord = get_par_nom(model.getCoordinateSet(), coord_name)
    if coord is None:
        return None
    j = joint_de_coord(model, coord_name)
    if j is None:
        return None
    enfant = corps_de_frame(j.getChildFrame())

    base = coord.getDefaultValue()
    # Certaines coordonnees sont VERROUILLEES dans le modele : setValue echoue.
    # On les debloque TEMPORAIREMENT le temps du test, puis on restaure.
    verrouillee = False
    if gerer_verrou:
        try:
            verrouillee = bool(coord.get_locked())
        except Exception:
            verrouillee = False
        if verrouillee:
            try:
                coord.set_locked(False)
            except Exception:
                pass

    # Segment mobile = le corps enfant ET toute sa descendance (le membre distal
    # entier). On suit le centre de masse de cet ensemble : stable et parlant.
    sous = [enfant] + descendants(children, enfant)

    model.realizePosition(state)
    ref = _subtree_com(model, state, sous)
    if ref is None:
        return None

    coord.setValue(state, base + math.radians(angle_deg))
    model.realizePosition(state)
    nouveau = _subtree_com(model, state, sous)

    coord.setValue(state, base)
    if verrouillee:
        try:
            coord.set_locked(True)
        except Exception:
            pass
    model.realizePosition(state)

    if nouveau is None:
        return None
    dep = (nouveau[0] - ref[0], nouveau[1] - ref[1], nouveau[2] - ref[2])
    return {
        'coord': coord_name,
        'joint': j.getName(),
        'point_mesure': 'cdg de ' + '+'.join(sous),
        'verrouillee_au_depart': verrouillee,
        'deplacement_mm': {'avant': dep[0], 'haut': dep[1], 'lateral': dep[2]},
    }


def posture_zero(model):
    """Configuration ZERO : toutes les coordonnees a 0 (le bassin tombe au sol).
    Ce n'est PAS le neutre anatomique : sert seulement a montrer la difference.
    """
    state = model.initSystem()
    cs = model.getCoordinateSet()
    for i in range(cs.getSize()):
        cs.get(i).setValue(state, 0.0)
    model.realizePosition(state)
    return state, centres_articulations(model, state)


# ─────────────────────────── 4. le rapport complet ───────────────────────────

def valeurs_coordonnees(model):
    """{nom: (defaut, min, max, verrouille, borne)} en degres + brut radians."""
    sortie = {}
    cs = model.getCoordinateSet()
    for i in range(cs.getSize()):
        c = cs.get(i)
        try:
            mn = c.getRangeMin()
            mx = c.getRangeMax()
        except Exception:
            mn = mx = None
        try:
            verr = bool(c.get_locked())
        except Exception:
            verr = None
        sortie[c.getName()] = {
            'defaut_rad': c.getDefaultValue(),
            'min_rad': mn,
            'max_rad': mx,
            'defaut_deg': math.degrees(c.getDefaultValue()),
            'verrouille': verr,
        }
    return sortie


def collecte(model):
    """Toute la moisson de reference en posture PAR DEFAUT (initSystem)."""
    state = model.initSystem()
    model.realizePosition(state)

    corps = corps_positions(model, state)
    centres = centres_articulations(model, state)
    marks = markers_positions(model, state)
    mass = masses(model, state)
    long = longueurs(centres)
    proj = projections(centres)
    coords = valeurs_coordonnees(model)

    # ecart frames parent/enfant : controle de coherence du neutre.
    # On EXCLUT les joints ancres au sol (ex. ground_pelvis) : leur frame parent
    # est le GROUND, a ~0.94 m sous le bassin, donc un grand ecart y est normal.
    ecarts_internes = {n: v['ecart_mm'] for n, v in centres.items()
                       if v.get('parent_base') != 'ground'
                       and not n.startswith('patellofemoral')}
    ecart_max = max(ecarts_internes.values()) if ecarts_internes else None

    # tests de signe sur les VRAIES coordonnees (couplages compris).
    # Certaines sont VERROUILLEES dans le modele : on les debloque (set_locked)
    # PUIS on re-initialise le systeme, sinon setValue reste sans effet.
    children = arbre(model)
    state_t = model.initSystem()
    debloquees = []
    for cn in COORDS_TEST:
        c = get_par_nom(model.getCoordinateSet(), cn)
        if c is None:
            continue
        try:
            if c.get_locked():
                c.set_locked(False)
                debloquees.append(cn)
        except Exception:
            pass
    if debloquees:
        state_t = model.initSystem()
    model.realizePosition(state_t)
    signes = {}
    for cn in COORDS_TEST:
        r = test_signe(model, state_t, children, cn, gerer_verrou=False)
        if r:
            signes[cn] = r
            signes[cn]['debloquee_pour_test'] = cn in debloquees

    # configuration zero, pour montrer qu'elle differe du neutre anatomique
    _state_z, centres_z = posture_zero(model)
    diff_zero = {}
    for nom in ('hip_r', 'walker_knee_r', 'ankle_r', 'acromial_r'):
        a = centres.get(nom, {}).get('centre_mm')
        b = centres_z.get(nom, {}).get('centre_mm')
        if a and b:
            diff_zero[nom] = {'defaut_mm': a, 'zero_mm': b, 'ecart_mm': dist(a, b)}

    return {
        'posture': 'defaut du modele (initSystem), PAS toutes coordonnees a zero',
        'corps_mm': corps,
        'centres_mm': centres,
        'ecart_frames_max_mm': ecart_max,
        'markers': marks,
        'masses': mass,
        'longueurs_mm': long,
        'projections_depuis_hanche_mm': proj,
        'coordonnees': coords,
        'signes_5deg': signes,
        'config_zero_vs_defaut': diff_zero,
    }


def _sens(d):
    comp = {'avant': d['avant'], 'haut': d['haut'], 'lateral': d['lateral']}
    k = max(comp, key=lambda x: abs(comp[x]))
    labels = {'avant': ('AVANCE', 'RECULE'),
              'haut': ('MONTE', 'DESCEND'),
              'lateral': ('LATERAL+', 'LATERAL-')}
    return labels[k][0] if comp[k] >= 0 else labels[k][1], k


def ecrit_rapport_texte(d, chemin):
    L = []
    def a(s=''):
        L.append(s)

    m = d['meta']
    a('=' * 78)
    a('VALEURS ANATOMIQUES DE REFERENCE -- OpenSim (juge externe, hors NIMM)')
    a('=' * 78)
    a('OpenSim version : %s' % m['opensim_version'])
    a('Modele          : %s' % m['osim_fichier'])
    a('SHA-256         : %s' % m['osim_sha256'])
    a('Posture         : %s' % d['posture'])
    a('Corps/joints/coords/markers : %d / %d / %d / %d'
      % (m['corps'], m['joints'], m['coords'], m['markers']))
    a('')

    a('[CONTROLE] ecart max entre frame parent et frame enfant (mm) : %.4f'
      % d['ecart_frames_max_mm'])
    a('  (doit etre ~0 en posture neutre : les deux frames coincident)')
    a('')

    ma = d['masses']
    a('[MESURE] masses (kg)')
    a('  somme des corps          : %.4f' % ma['somme_masses_kg'])
    a('  total OpenSim            : %.4f' % ma['total_openSim_kg'])
    a('  ecart (conservation)     : %.9f  %s'
      % (ma['ecart_somme_total_kg'],
         'OK' if ma['ecart_somme_total_kg'] < 1e-6 else 'A VERIFIER'))
    cdg = ma['centre_masse_global_mm']
    a('  centre de masse global   : (%.1f, %.1f, %.1f) mm'
      % (cdg[0], cdg[1], cdg[2]))
    a('')

    a('[MESURE] longueurs entre centres articulaires (mm)')
    for nom, v in d['longueurs_mm'].items():
        a('  %-18s %s' % (nom, ('%8.1f' % v) if v else 'ABSENT'))
    a('')

    a('[MESURE] projections depuis la hanche droite (mm)')
    a('  %-18s %8s %8s %8s %10s %10s' %
      ('articulation', 'avant', 'haut', 'lateral', 'sagittale', 'frontale'))
    for nom, p in d['projections_depuis_hanche_mm'].items():
        a('  %-18s %+8.1f %+8.1f %+8.1f %10.1f %10.1f'
          % (nom, p['avant_mm'], p['haut_mm'], p['lateral_mm'],
             p['sagittale_mm'], p['frontale_mm']))
    a('')
    a('  repere sol OpenSim : X avant-arriere, Y vertical, Z lateral (droite=+Z)')
    a('')

    a('[MESURE] test de signe : +5 deg sur la VRAIE coordonnee (couplages compris)')
    a('  %-18s %8s %8s %8s   %-12s %s'
      % ('coord', 'avant', 'haut', 'lateral', 'sens', 'verrou'))
    for cn, r in d['signes_5deg'].items():
        dep = r['deplacement_mm']
        lab, _k = _sens(dep)
        a('  %-18s %+8.1f %+8.1f %+8.1f   %-12s %s'
          % (cn, dep['avant'], dep['haut'], dep['lateral'], lab,
             'oui(debloq)' if r.get('debloquee_pour_test') else 'non'))
        a('        point : %s' % r['point_mesure'])
    a('')

    a('[CONTROLE] configuration ZERO vs posture par defaut (mm)')
    for nom, v in d['config_zero_vs_defaut'].items():
        a('  %-16s defaut(%.1f,%.1f,%.1f)  zero(%.1f,%.1f,%.1f)  ecart %.1f'
          % (nom, v['defaut_mm'][0], v['defaut_mm'][1], v['defaut_mm'][2],
             v['zero_mm'][0], v['zero_mm'][1], v['zero_mm'][2], v['ecart_mm']))
    a('  => la config zero n\'est PAS le neutre : le bassin tombe au sol.')
    a('')

    a('[ESTIME] ce qu\'OpenSim ne fournit PAS et qu\'il faudra estimer :')
    a('  - sommet de la tete : le modele n\'a aucun marker au sommet ;')
    a('  - masse de la tete separee du torse : fraction anthropometrique.')
    a('')
    a('DONE')

    with open(chemin, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L))


def main():
    ap = argparse.ArgumentParser(description='Valeurs anatomiques de reference (OpenSim).')
    ap.add_argument('osim', nargs='?', default=MODEL_DEFAUT, help='chemin du .osim')
    ap.add_argument('--sortie', default=os.path.join(os.environ.get('TEMP', '.'),
                                                     'nimm_anatomie'),
                    help='dossier de sortie')
    args = ap.parse_args()

    chemin = args.osim
    if not os.path.isfile(chemin):
        print('ERR: fichier introuvable : %s' % chemin)
        return 2

    print('Chargement %s ...' % os.path.basename(chemin))
    model = osim.Model(chemin)

    meta = {
        'opensim_version': osim.__version__,
        'osim_fichier': os.path.basename(chemin),
        'osim_chemin': chemin,
        'osim_sha256': sha256(chemin),
        'corps': model.getBodySet().getSize(),
        'joints': model.getJointSet().getSize(),
        'coords': model.getCoordinateSet().getSize(),
        'markers': model.getMarkerSet().getSize(),
    }
    donnees = {'meta': meta}
    donnees.update(collecte(model))

    if not os.path.isdir(args.sortie):
        os.makedirs(args.sortie)
    fjson = os.path.join(args.sortie, 'rapport_opensim.json')
    ftxt = os.path.join(args.sortie, 'rapport_opensim.txt')
    with open(fjson, 'w', encoding='utf-8') as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    ecrit_rapport_texte(donnees, ftxt)

    # Resume console (ASCII)
    print('')
    print('OpenSim %s | corps %d joints %d coords %d markers %d'
          % (meta['opensim_version'], meta['corps'], meta['joints'],
             meta['coords'], meta['markers']))
    print('ecart max frames parent/enfant : %.4f mm' % donnees['ecart_frames_max_mm'])
    ma = donnees['masses']
    print('masse totale %.4f kg | ecart somme %.9f'
          % (ma['total_openSim_kg'], ma['ecart_somme_total_kg']))
    print('femur %.1f | tibia %.1f | hanche->cheville %.1f | hanche->epaule %.1f mm'
          % (donnees['longueurs_mm']['femur'], donnees['longueurs_mm']['tibia'],
             donnees['longueurs_mm']['hanche_cheville'],
             donnees['longueurs_mm']['hanche_epaule']))
    print('signes +5deg :')
    for cn, r in donnees['signes_5deg'].items():
        dep = r['deplacement_mm']
        lab, _k = _sens(dep)
        print('  %-18s avant %+7.1f haut %+7.1f lat %+7.1f -> %s'
              % (cn, dep['avant'], dep['haut'], dep['lateral'], lab))
    print('')
    print('JSON : %s' % fjson)
    print('TXT  : %s' % ftxt)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
