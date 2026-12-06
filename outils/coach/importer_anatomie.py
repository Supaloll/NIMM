# -*- coding: utf-8 -*-
"""Extrait les donnees anatomiques du modele de reference OpenSim.

USAGE
    python outils/coach/importer_anatomie.py [chemin.osim]

OUTIL HORS LIGNE, comme generer.py : il ne tourne pas dans NIMM. Il telecharge le
modele s'il n'est pas fourni, calcule les grandeurs utiles a notre gabarit, et
AFFICHE un rapport en trois categories :

    [EXTRUIT]  lu tel quel dans le fichier OpenSim
    [CALCULE]  obtenu par calcul a partir des donnees extraites
    [ESTIME]   choisi par nous, faute de source — et signale comme tel

CE QU'IL NE FAIT PAS
  - il n'ecrit rien dans le depot : la licence propre au MODELE n'est pas etablie,
    donc on ne redistribue aucune donnee derivee ;
  - il ne produit pas de gabarit : c'est un rapport, pas une migration.

CONVENTIONS (decision de Laurent, 06/12/2026)
  - distances entre CENTRES ARTICULAIRES, jamais des reperes osseux ;
  - un seul facteur d'echelle pour toutes les dimensions ;
  - la stature n'est PAS une somme de longueurs : c'est la hauteur reelle du
    sommet de la tete au sol, en posture neutre ;
  - un signe ne se deduit pas des bornes : on applique +5 deg et on regarde ou
    part le segment.
"""
import io
import math
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding='utf-8')

REFERENCE = {
    'fichier': 'RajagopalLaiUhlrich2023.osim',
    'url': ('https://raw.githubusercontent.com/opensim-org/opensim-models/'
            'master/Models/Rajagopal/RajagopalLaiUhlrich2023.osim'),
    'modele': 'Rajagopal et al. (2016) + Lai et al. (2017) + Uhlrich et al. (2022)',
    'revue': 'IEEE Trans. Biomed. Eng. 63(10):2068-2079, 2016',
}

# Notre plus grande dimension graphique cible, en pixels du cadre 320x240.
HAUTEUR_CIBLE = 183.0

# Le modele OpenSim n'a pas de marker au sommet de la tete. On estime donc la
# hauteur de la tete au-dessus de C7 (7e vertebre cervicale, le marker le plus
# haut du torse). Ordre de grandeur anthropometrique, A VERIFIER.
HAUTEUR_SOMMET_AU_DESSUS_DE_C7 = 250.0

# Articulations qui nous interessent : nom OpenSim -> nom NIMM.
ARTICULATIONS = [
    ('hip_r', 'hanche'),
    ('walker_knee_r', 'genou'),
    ('ankle_r', 'cheville'),
    ('subtalar_r', 'sous_astragalienne'),
    ('mtp_r', 'orteils'),
    ('acromial_r', 'epaule'),
    ('elbow_r', 'coude'),
    ('back', 'dos'),
]


def local(tag):
    return tag.split('}')[-1]


def vec(texte):
    if not texte:
        return (0.0, 0.0, 0.0)
    m = [float(v) for v in texte.replace(',', ' ').split()]
    return tuple((m + [0.0, 0.0, 0.0])[:3])


def rotation_axe(v, axe, angle_deg):
    """Rotation d'un vecteur autour d'un axe (formule de Rodrigues)."""
    norme = math.sqrt(sum(c * c for c in axe))
    if norme < 1e-12:
        return v
    k = [c / norme for c in axe]
    a = math.radians(angle_deg)
    cos_a, sin_a = math.cos(a), math.sin(a)
    kxv = (k[1] * v[2] - k[2] * v[1],
           k[2] * v[0] - k[0] * v[2],
           k[0] * v[1] - k[1] * v[0])
    kdv = sum(k[i] * v[i] for i in range(3))
    return tuple(v[i] * cos_a + kxv[i] * sin_a + k[i] * kdv * (1 - cos_a)
                 for i in range(3))


def telecharge(chemin):
    if os.path.isfile(chemin):
        return chemin
    print('Telechargement du modele de reference...')
    with urllib.request.urlopen(REFERENCE['url'], timeout=90) as r:
        donnees = r.read()
    with io.open(chemin, 'wb') as f:
        f.write(donnees)
    print('  %d octets' % len(donnees))
    return chemin


# ══════════════════════════════════════════
# 1. CE QUI EST EXTRAIT TEL QUEL
# ══════════════════════════════════════════

def corps(racine):
    """{nom: {'masse': kg, 'centre': (x, y, z) mm dans le repere du corps}}"""
    sortie = {}
    for e in racine.iter():
        if local(e.tag) != 'Body':
            continue
        sortie[e.get('name')] = {
            'masse': float(e.findtext('mass') or 0.0),
            'centre': tuple(c * 1000 for c in vec(e.findtext('mass_center'))),
        }
    return sortie


def articulations(racine):
    """Pour chaque joint : frames parent/enfant (corps porteur + translation mm)
    et axes de rotation declares.

    Les frames sont identifiees par les sockets `socket_parent_frame` et
    `socket_child_frame`, PAS par leur ordre dans le fichier : cet ordre varie
    d'un joint a l'autre, et s'y fier a produit deux longueurs fausses au premier
    essai (l'avant-bras a 29,9 mm et un pied a 178 mm).
    """
    types = ('CustomJoint', 'PinJoint', 'WeldJoint', 'UniversalJoint')
    sortie = []
    for e in racine.iter():
        if local(e.tag) not in types:
            continue
        nom_parent = (e.findtext('socket_parent_frame') or '').strip()
        nom_enfant = (e.findtext('socket_child_frame') or '').strip()
        frames = {}
        for sous in e.iter():
            if local(sous.tag) != 'PhysicalOffsetFrame':
                continue
            frames[sous.get('name')] = {
                'nom': sous.get('name'),
                'corps': (sous.findtext('socket_parent') or '').split('/')[-1],
                't': tuple(c * 1000 for c in vec(sous.findtext('translation'))),
                'ori': vec(sous.findtext('orientation')),
            }
        joint = {'nom': e.get('name'), 'type': local(e.tag),
                 'parent': frames.get(nom_parent),
                 'enfant': frames.get(nom_enfant), 'axes': []}
        for sous in e.iter():
            if local(sous.tag) != 'TransformAxis':
                continue
            joint['axes'].append({
                'nom': sous.get('name'),
                'axe': vec(sous.findtext('axis')),
                'coords': (sous.findtext('coordinates') or '').split(),
            })
        if joint['type'] == 'PinJoint':
            joint['axes'].append({'nom': '(charniere)',
                                  'axe': vec(e.findtext('axis')) or (0.0, 0.0, 1.0),
                                  'coords': []})
        if joint['parent'] is None or joint['enfant'] is None:
            # Un WeldJoint peut avoir ses frames ailleurs : on le garde pour la
            # chaine cinématique (la main, par exemple), sans axe.
            if joint['parent'] is None:
                for nom, f in frames.items():
                    if nom == nom_parent:
                        joint['parent'] = f
            if joint['enfant'] is None:
                for nom, f in frames.items():
                    if nom == nom_enfant:
                        joint['enfant'] = f
        sortie.append(joint)
    return sortie



def coordonnees(racine):
    """{nom: {'neutre_rad': float, 'min_rad': float, 'max_rad': float}}"""
    sortie = {}
    for e in racine.iter():
        if local(e.tag) != 'Coordinate':
            continue
        bornes = [float(v) for v in (e.findtext('range') or '').split()]
        sortie[e.get('name')] = {
            'neutre_rad': float(e.findtext('default_value') or 0.0),
            'min_rad': bornes[0] if len(bornes) == 2 else None,
            'max_rad': bornes[1] if len(bornes) == 2 else None,
            'verrouille': e.get('locked'),
            'borne': e.get('clamped'),
        }
    return sortie


def markers(racine):
    """{nom: {'corps': str, 'local': (x,y,z) mm}}"""
    sortie = {}
    for e in racine.iter():
        if local(e.tag) != 'Marker':
            continue
        sortie[e.get('name')] = {
            'corps': (e.findtext('socket_parent_frame') or '').split('/')[-1],
            'local': tuple(c * 1000 for c in vec(e.findtext('location'))),
        }
    return sortie


# ══════════════════════════════════════════
# 2. CE QUI EST CALCULE
# ══════════════════════════════════════════

def chaine_neutre(arts):
    """Positions des articulations en posture NEUTRE, par composition.

    En posture neutre toutes les rotations sont nulles : la position d'une
    articulation est donc la SOMME DES TRANSLATIONS le long de la chaine. On ne
    somme pas des longueurs de segments : des que la chaine n'est pas rectiligne,
    les deux calculs divergent, et c'est le cas du tronc (l'articulation lombaire
    est en avant des hanches).
    """
    par_enfant = {}
    for a in arts:
        if a['parent'] and a['enfant']:
            par_enfant[a['enfant']['corps']] = a
    pos = {'pelvis': (0.0, 0.0, 0.0)}
    a_visiter = ['pelvis']
    while a_visiter:
        corps_courant = a_visiter.pop(0)
        for nom, a in par_enfant.items():
            if nom in pos or a['parent']['corps'] != corps_courant:
                continue
            p = pos[corps_courant]
            t = a['parent']['t']
            pos[nom] = (p[0] + t[0], p[1] + t[1], p[2] + t[2])
            a_visiter.append(nom)
    return pos


def composantes(a, b):
    """Vecteur a->b, decompose. Repere OpenSim : X avant, Y haut, Z lateral.

    POURQUOI CE DECOUPAGE : une distance 3D n'est PAS une longueur de segment
    dans notre dessin. Le vecteur hanche -> epaule vaut 541 mm en 3D, mais il
    contient un decalage LATERAL de 93 mm, qui n'existe pas dans une vue de
    profil. La longueur utile pour notre squelette 2D est la projection
    SAGITTALE (avant-arriere + vertical), soit 533 mm.
    """
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    dz = b[2] - a[2]
    return {
        'avant_arriere': dx,
        'verticale': dy,
        'laterale': dz,
        'norme_3d': math.sqrt(dx * dx + dy * dy + dz * dz),
        'sagittale': math.hypot(dx, dy),
        'frontale': math.hypot(dy, dz),
    }


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


# ══════════════════════════════════════════
# 2 bis. LES REPERES DES CORPS
# ══════════════════════════════════════════

def matrice_rotation(angles_deg):
    """Angles d'Euler XYZ (convention OpenSim, body-fixed) -> matrice 3x3.

    Sans elle, un deplacement mesure dans le repere d'un os ne veut rien dire :
    l'axe X d'un femur n'est pas l'avant du corps. C'est la lecture dans un
    repere COMMUN qui rend le test de signe interpretable.
    """
    ax, ay, az = [math.radians(float(a)) for a in angles_deg]
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    rx = [[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]]
    ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]]
    rz = [[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]]
    return multiplie(rx, multiplie(ry, rz))


def multiplie(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)]


def applique(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def orientations(arts):
    """Matrice de rotation de chaque corps dans le repere du PELVIS, en posture
    neutre (les rotations articulaires sont nulles, il ne reste que celles des
    frames)."""
    rots = {'pelvis': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]}
    a_visiter = ['pelvis']
    while a_visiter:
        courant = a_visiter.pop(0)
        for a in arts:
            if not a['parent'] or not a['enfant']:
                continue
            if a['parent']['corps'] != courant:
                continue
            enfant = a['enfant']['corps']
            if enfant in rots:
                continue
            rots[enfant] = multiplie(rots[courant],
                                     matrice_rotation(a['parent']['ori']))
            a_visiter.append(enfant)
    return rots




def descendants(arts, corps):
    """Les corps atteignables depuis `corps` (sa descendance)."""
    sortie = []
    a_visiter = [corps]
    while a_visiter:
        courant = a_visiter.pop()
        for a in arts:
            if not a['parent'] or not a['enfant']:
                continue
            suivant = a['enfant']['corps']
            if a['parent']['corps'] == courant and suivant not in sortie:
                sortie.append(suivant)
                a_visiter.append(suivant)
    return sortie


def point_distal(arts, pos, nom_joint):
    """Le point le plus eloigne de l'articulation, dans sa descendance.

    Prendre « le corps suivant » ne suffit pas : la cheville et le poignet ont
    leur articulation suivante a l'origine, donc un deplacement nul. On prend le
    descendant le plus lointain — les orteils pour la cheville.
    """
    joint = None
    for a in arts:
        if a['nom'] == nom_joint:
            joint = a
            break
    if joint is None or not joint['enfant']:
        return None
    origine = pos.get(joint['enfant']['corps'])
    if origine is None:
        return None
    meilleur = None
    for corps in descendants(arts, joint['enfant']['corps']):
        if corps not in pos:
            continue
        d = distance(origine, pos[corps])
        if meilleur is None or d > meilleur[0]:
            meilleur = (d, corps)
    if meilleur is None:
        return None
    p = pos[meilleur[1]]
    return (p[0] - origine[0], p[1] - origine[1], p[2] - origine[2])


def test_signe(arts, pos, rots, nom_joint, angle=5.0):
    """Applique `angle` degres a une articulation et regarde ou part le segment.

    C'est la seule facon honnete de connaitre le sens : les bornes ne disent rien
    du signe, et default_value = 0 ne prouve pas que la posture est neutre.

    Le deplacement est ramene dans le repere du PELVIS (X avant, Y haut,
    Z lateral) : mesure dans le repere de l'os, il serait illisible.
    """
    joint = None
    for a in arts:
        if a['nom'] == nom_joint:
            joint = a
            break
    if joint is None or not joint['axes']:
        return None, None
    axe = joint['axes'][0]['axe']
    if axe == (0.0, 0.0, 0.0):
        axe = (0.0, 0.0, 1.0)
    p_local = point_distal(arts, pos, nom_joint)
    if p_local is None:
        return axe, None
    nouveau = rotation_axe(p_local, axe, angle)
    dep_local = tuple(nouveau[i] - p_local[i] for i in range(3))
    matrice = rots.get(joint['enfant']['corps'])
    dep = applique(matrice, dep_local) if matrice else dep_local
    return axe, dep





# ══════════════════════════════════════════
# 4. LA STATURE, L'ECHELLE ET LES LONGUEURS
# ══════════════════════════════════════════

def sommet_de_la_tete(marks, pos):
    """Le sommet de la tete. Rend (point, nom, estime).

    Le modele n'a AUCUN marker au sommet. On utilise donc C7 — la 7e vertebre
    cervicale, le marker le plus haut du torse — et on ajoute une hauteur de tete
    estimee. `estime` dit si le point est mesure ou estime : c'est la troisieme
    categorie du rapport, et on ne la melange pas avec les deux autres.
    """
    for nom in marks:
        bas = nom.lower()
        if ('top' in bas and 'head' in bas) or bas in ('head', 'vertex'):
            m = marks[nom]
            if m['corps'] in pos:
                p = pos[m['corps']]
                return (p[0] + m['local'][0], p[1] + m['local'][1],
                        p[2] + m['local'][2]), nom, False
    c7 = marks.get('C7')
    if c7 and c7['corps'] in pos:
        p = pos[c7['corps']]
        return ((p[0] + c7['local'][0],
                 p[1] + c7['local'][1] + HAUTEUR_SOMMET_AU_DESSUS_DE_C7,
                 p[2] + c7['local'][2]),
                'C7 + %.0f mm' % HAUTEUR_SOMMET_AU_DESSUS_DE_C7, True)
    return None, None, None



def hauteur_du_sol(coords):
    """Hauteur du bassin au-dessus du sol, en mm (pelvis_ty du modele)."""
    pelvis_ty = coords.get('pelvis_ty')
    if not pelvis_ty:
        return None
    return pelvis_ty['neutre_rad'] * 1000.0


def longueurs(arts, pos):
    """Les longueurs utiles, en mm, entre CENTRES ARTICULAIRES."""
    sortie = {}

    def d(a, b):
        if a in pos and b in pos:
            return distance(pos[a], pos[b])
        return None

    sortie['femur'] = d('femur_r', 'tibia_r')
    sortie['tibia'] = d('tibia_r', 'talus_r')
    # Le pied OpenSim a TROIS corps : talus (cheville), calcanéum (sous-
    # astragalienne) et orteils (metatarso-phalangienne). On donne donc trois
    # mesures distinctes plutot qu'un « pied » ambigu.
    sortie['arriere_pied'] = d('talus_r', 'calcn_r')
    sortie['avant_pied'] = d('calcn_r', 'toes_r')
    sortie['cheville_metatarse'] = d('talus_r', 'toes_r')
    sortie['humerus'] = d('humerus_r', 'ulna_r')
    sortie['avant_bras'] = d('ulna_r', 'hand_r')
    sortie['main'] = None      # la main n'a pas de corps distal dans le modele
    sortie['hanche_cheville'] = d('femur_r', 'talus_r')
    sortie['hanche_epaule'] = d('femur_r', 'humerus_r')
    sortie['epaule_coude'] = d('humerus_r', 'ulna_r')
    sortie['coude_main'] = d('ulna_r', 'hand_r')
    # Largeurs : les deux cotes existent-ils dans le modele ?
    sortie['bassin_hanches'] = d('femur_r', 'femur_l')
    sortie['epaules'] = d('humerus_r', 'humerus_l')
    sortie['genoux'] = d('tibia_r', 'tibia_l')
    return sortie


def charge(chemin):
    with io.open(chemin, 'r', encoding='utf-8', errors='replace') as f:
        return ET.fromstring(f.read())


# ══════════════════════════════════════════
# 3. LES MASSES, ET LA SEPARATION DE LA TETE
# ══════════════════════════════════════════

SEGMENTS_NIMM = [
    ('tronc', ['torso'], 'le torse OpenSim inclut la tete : on la retire juste apres'),
    ('cuisse', ['femur_r', 'patella_r'], 'la rotule est un corps a part, tres leger'),
    ('tibia', ['tibia_r'], ''),
    ('pied', ['talus_r', 'calcn_r'], 'astragale + calcaneum'),
    ('orteils', ['toes_r'], ''),
    ('bras', ['humerus_r'], ''),
    ('avant_bras', ['ulna_r', 'radius_r'], 'deux os en parallele'),
    ('main', ['hand_r'], ''),
]


def cdg_global(corps_bruts, pos):
    """Centre de masse du modele entier, en posture neutre, dans notre repere
    (pelvis a l'origine). Chaque corps pese son propre centre."""
    total = 0.0
    sx = sy = sz = 0.0
    for nom, c in corps_bruts.items():
        if nom not in pos:
            continue
        p = pos[nom]
        sx += c['masse'] * (p[0] + c['centre'][0])
        sy += c['masse'] * (p[1] + c['centre'][1])
        sz += c['masse'] * (p[2] + c['centre'][2])
        total += c['masse']
    if total <= 0:
        return None, 0.0
    return (sx / total, sy / total, sz / total), total


def fusionne(corps_bruts, pos, groupes):
    """Une masse et un centre par segment NIMM : SOMME des masses et BARYCENTRE
    pondere des centres — jamais une moyenne simple."""
    sortie = {}
    for nom_nimm, membres, _note in groupes:
        masse = 0.0
        sx = sy = sz = 0.0
        for m in membres:
            if m not in corps_bruts or m not in pos:
                continue
            c = corps_bruts[m]
            p = pos[m]
            masse += c['masse']
            sx += c['masse'] * (p[0] + c['centre'][0])
            sy += c['masse'] * (p[1] + c['centre'][1])
            sz += c['masse'] * (p[2] + c['centre'][2])
        if masse > 0:
            sortie[nom_nimm] = {'masse': masse,
                                'centre': (sx / masse, sy / masse, sz / masse)}
    return sortie


def separe_tete(segments, sommet_y, masse_totale_ref):
    """Retire une tete du tronc SANS changer la masse ni le centre de masse global.

    Le modele OpenSim n'a pas de corps tete : elle est dans le torse. On estime sa
    masse (8 % du total, tables anthropometriques) et son centre (100 mm sous le
    sommet). Puis on RECALCULE le centre du tronc restant :

        C_reste = (M_tronc * C_tronc - M_tete * C_tete) / (M_tronc - M_tete)

    C'est ce calcul, et non une soustraction de masse, qui garantit l'invariance.
    Rend (segments enrichis, details, verification).
    """
    M_TETE = 0.08          # [ESTIME] fraction de la masse corporelle
    HAUT_TETE = 100.0      # [ESTIME] mm entre le sommet et le centre de la tete
    tronc = segments['tronc']
    m_tete = masse_totale_ref * M_TETE
    c_tete = (tronc['centre'][0], sommet_y - HAUT_TETE, tronc['centre'][2])
    reste = tronc['masse'] - m_tete
    c_reste = tuple((tronc['masse'] * tronc['centre'][i] - m_tete * c_tete[i])
                    / reste for i in range(3))
    sortie = dict(segments)
    sortie['tete'] = {'masse': m_tete, 'centre': c_tete}
    sortie['tronc'] = {'masse': reste, 'centre': c_reste}
    # Verification : le produit masse x centre doit etre inchange.
    verif = []
    for i in range(3):
        avant = tronc['masse'] * tronc['centre'][i]
        apres = m_tete * c_tete[i] + reste * c_reste[i]
        verif.append(abs(avant - apres))
    return sortie, {'masse_tete': m_tete, 'centre_tete': c_tete,
                    'masse_tronc': reste}, verif



# ══════════════════════════════════════════
# 5. LE RAPPORT, EN TROIS CATEGORIES
# ══════════════════════════════════════════

def rapport(chemin):
    racine = charge(chemin)
    corps_bruts = corps(racine)
    arts = articulations(racine)
    coords = coordonnees(racine)
    marks = markers(racine)
    pos = chaine_neutre(arts)

    print('=' * 78)
    print('MODELE : ' + REFERENCE['fichier'])
    print(REFERENCE['modele'])
    print(REFERENCE['revue'])
    print('=' * 78)

    # ── 1. EXTRUIT ──
    print('')
    print('[EXTRUIT]  lu tel quel dans le fichier (unites brutes : mm, kg)')
    print('  %d corps, %d articulations, %d coordonnees, %d markers'
          % (len(corps_bruts), len(arts), len(coords), len(marks)))
    sol = hauteur_du_sol(coords)
    print('  hauteur du bassin au-dessus du sol (pelvis_ty) : %s mm'
          % ('%.1f' % sol if sol is not None else 'ABSENTE'))
    total = sum(c['masse'] for c in corps_bruts.values())
    print('  masse totale du modele : %.3f kg sur %d corps'
          % (total, len(corps_bruts)))

    # ── 2. CALCULE ──
    print('')
    print('[CALCULE]  obtenu par calcul (convention : centres articulaires)')
    long = longueurs(arts, pos)
    for nom in ('femur', 'tibia', 'arriere_pied', 'avant_pied',
                'cheville_metatarse', 'humerus', 'avant_bras', 'main',
                'hanche_cheville', 'hanche_epaule', 'coude_main',
                'bassin_hanches', 'epaules', 'genoux'):
        v = long.get(nom)
        print('  %-18s %s' % (nom, ('%8.1f mm' % v) if v else 'ABSENT'))

    sommet, nom_marker, sommet_estime = sommet_de_la_tete(marks, pos)
    stature = None
    if sommet and sol is not None:
        stature = sommet[1] + sol
        print('  sommet de la tete          %8.1f mm au-dessus du sol  (%s%s)'
              % (stature, nom_marker, ' — ESTIME' if sommet_estime else ''))
        print('  STATURE du sujet           %8.1f mm' % stature)
    else:
        print('  sommet de la tete          INTROUVABLE')

    print('')
    print('[CALCULE]  vecteurs : 3D, projection sagittale (profil), composantes')
    for titre, a, b in (('hanche -> epaule', 'femur_r', 'humerus_r'),
                        ('hanche -> lombaire', 'femur_r', 'torso'),
                        ('lombaire -> epaule', 'torso', 'humerus_r')):
        if a not in pos or b not in pos:
            continue
        c = composantes(pos[a], pos[b])
        print('  %-20s 3D %6.1f | sagittal %6.1f | avant %+6.1f  haut %+6.1f'
              '  lateral %+6.1f'
              % (titre, c['norme_3d'], c['sagittale'], c['avant_arriere'],
                 c['verticale'], c['laterale']))
    if 'femur_r' in pos and 'humerus_r' in pos:
        droite = (composantes(pos['femur_r'], pos['torso'])['norme_3d']
                  + composantes(pos['torso'], pos['humerus_r'])['norme_3d'])
        print('  (la SOMME des deux troncons vaut %.1f mm : c est elle qui doit'
              ' etre superieure a la distance directe)' % droite)

    print('')
    print('[CALCULE]  positions dans le plan sagittal, hanche = origine (mm)')
    print('  %-10s %8s %8s %8s' % ('corps', 'avant', 'haut', 'lateral'))
    for nom in ('femur_r', 'tibia_r', 'talus_r', 'calcn_r', 'toes_r', 'torso',
                'humerus_r', 'ulna_r', 'hand_r'):
        if nom not in pos or 'femur_r' not in pos:
            continue
        p = pos[nom]
        h = pos['femur_r']
        print('  %-10s %+8.1f %+8.1f %+8.1f'
              % (nom, p[0] - h[0], p[1] - h[1], p[2] - h[2]))



    # ── 3. MASSE ET CENTRE DE MASSE ──
    print('')
    print('[CALCULE]  masses : somme par segment, barycentre pondere')
    cdg, masse_cdg = cdg_global(corps_bruts, pos)
    print('  CdG global du modele : (%.1f, %.1f, %.1f) mm, sur %.3f kg'
          % (cdg[0], cdg[1], cdg[2], masse_cdg))
    segments = fusionne(corps_bruts, pos, SEGMENTS_NIMM)
    if sommet and masse_cdg:
        segments, infos, verif = separe_tete(segments, sommet[1], masse_cdg)
        print('  tete separee : %.3f kg [ESTIME], centre a 100 mm sous le '
              'sommet [ESTIME]' % infos['masse_tete'])
        print('  tronc restant : %.3f kg, centre RECALCULE' %
              infos['masse_tronc'])
        print('  verification masse x centre : ecart max %.6f' % max(verif))
    for nom in ('tronc', 'tete', 'cuisse', 'tibia', 'pied', 'orteils', 'bras',
                'avant_bras', 'main'):
        s = segments.get(nom)
        if not s:
            continue
        print('  %-12s %7.4f kg  %6.2f %%  centre=(%7.1f, %7.1f, %6.1f)'
              % (nom, s['masse'], 100.0 * s['masse'] / total,
                 s['centre'][0], s['centre'][1], s['centre'][2]))

    # ── 4. LES SIGNES, PAR TEST NUMERIQUE ──
    print('')
    print('[CALCULE]  sens des rotations : +5 deg appliques, ou part le segment ?')
    print('  (deplacements ramenes dans le repere du PELVIS : X avant, Y haut,')
    print('   Z lateral. Mesure dans le repere de l os, ce serait illisible)')
    rots = orientations(arts)
    for joint, nom_nimm in ARTICULATIONS:
        axe, dep = test_signe(arts, pos, rots, joint)
        if dep is None:
            print('  %-18s aucun point distal mesurable' % nom_nimm)
            continue
        sens = 'AVANCE' if dep[0] > 1 else ('RECULE' if dep[0] < -1 else '?')
        print('  %-18s avant %+7.1f  haut %+7.1f  lateral %+7.1f   -> %s'
              % (nom_nimm, dep[0], dep[1], dep[2], sens))

    # ── 5. LES BORNES ──
    print('')
    print('[EXTRUIT]  bornes declarees (radians convertis en degres)')
    for coord in ('hip_flexion_r', 'knee_angle_r', 'ankle_angle_r',
                  'subtalar_angle_r', 'mtp_angle_r', 'arm_flex_r',
                  'elbow_flexion_r'):
        c = coords.get(coord)
        if not c or c['min_rad'] is None:
            continue
        print('  %-20s %7.1f a %7.1f   neutre %5.1f   locked=%s clamped=%s'
              % (coord, math.degrees(c['min_rad']),
                 math.degrees(c['max_rad']), math.degrees(c['neutre_rad']),
                 c['verrouille'], c['borne']))

    # ── 6. ESTIME / ECHELLE ──
    print('')
    print('[ESTIME]  choisi par nous, faute de source')
    if stature:
        facteur = HAUTEUR_CIBLE / stature
        print('  facteur d echelle UNIQUE : %.6f px/mm  (%.0f px / %.1f mm)'
              % (facteur, HAUTEUR_CIBLE, stature))
        print('  longueurs converties en pixels de notre cadre :')
        for nom in ('femur', 'tibia', 'humerus', 'avant_bras', 'main',
                    'hanche_epaule', 'hanche_cheville', 'bassin_hanches',
                    'epaules'):
            v = long.get(nom)
            if v:
                print('    %-16s %6.1f px' % (nom, v * facteur))
    print('  fraction de masse de la tete : 8 % (Dempster, non reverifie ici)')
    print('  centre de la tete : 100 mm sous le sommet (estimation)')
    if sommet_estime:
        print('  stature : le modele n a aucun marker au sommet, elle est ESTIMEE')
        print('            par C7 + %.0f mm' % HAUTEUR_SOMMET_AU_DESSUS_DE_C7)
    return 0


def main():
    if len(sys.argv) > 1:
        chemin = sys.argv[1]
    else:
        dossier = os.path.join(os.environ.get('TEMP', '.'), 'nimm_anatomie')
        if not os.path.isdir(dossier):
            os.makedirs(dossier)
        chemin = os.path.join(dossier, REFERENCE['fichier'])
    telecharge(chemin)
    rapport(chemin)
    print('')
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())

