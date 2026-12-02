# -*- coding: utf-8 -*-
"""
Test hors-ligne du nettoyage des émojis avant synthèse vocale (modules/tts.py).

Le TTS lisait parfois les émojis à voix haute : _clean_text() ne couvrait qu'une
partie des plages Unicode (plans supplémentaires, 2600-27BF, 2B00-2BFF), si bien
que le bloc « symboles » (U+23F3, U+231A, U+23F0, U+25B6, U+25AA, U+2139, et les
signes U+2122 / U+00A9) arrivait intact au moteur, et qu'une touche de clavier
(U+20E3) laissait un chiffre orphelin. Deux moteurs ne nettoyaient rien du tout.

Vérifie :
  1. _clean_text() retire les émojis de tous les blocs, y compris ceux qui
     passaient au travers.
  2. Le texte utile est conservé (accents, ponctuation, chiffres, devise).
  3. Le nettoyage est réellement appliqué par Voxtral et Mistral Speech
     (doublures : aucun réseau, aucune clé, aucun chargement de modèle).

Exécution : python tests/test_tts_emojis.py  (depuis la racine du projet)
"""
import os
import sys
import json
import base64
import urllib.request

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import modules.tts as T


# ── 1. Émojis qui doivent disparaître ───────────────────────────────────────

# (texte brut, texte attendu après nettoyage)
CAS_EMOJIS = [
    ('Salut \U0001F60A ça va ?',              'Salut ça va ?'),          # plan supplémentaire
    ('Mon cœur \u2764\uFE0F bat fort.',       'Mon cœur bat fort.'),     # dingbat + FE0F
    ('C\u2019est fait \u2705 !',              'C\u2019est fait !'),      # check U+2705
    ('Attends \u23F3 encore.',                'Attends encore.'),        # sablier U+23F3 (passait)
    ('Il est \u231A midi.',                   'Il est midi.'),           # montre U+231A (passait)
    ('Debout \u23F0 !',                       'Debout !'),               # réveil U+23F0 (passait)
    ('Lance \u25B6 la lecture.',              'Lance la lecture.'),      # triangle U+25B6 (passait)
    ('Point \u25AA un.',                      'Point un.'),              # carré U+25AA (passait)
    ('Note \u2139\uFE0F importante.',         'Note importante.'),       # info U+2139 (passait)
    ('Option 1\uFE0F\u20E3 retenue.',         'Option retenue.'),        # touche de clavier U+20E3
    ('NIMM\u2122 arrive.',                    'NIMM arrive.'),           # signe U+2122
    ('Copyright \u00A9 2026.',                'Copyright 2026.'),        # signe U+00A9
    ('Super \u2B50 et \u2B55.',               'Super et.'),              # U+2B50 et U+2B55
    ('Ensuite \u27A1 la suite.',              'Ensuite la suite.'),      # flèche U+27A1
    ('Ça roule \U0001F44D\U0001F3FD !',       'Ça roule !'),             # pouce + carnation
    ('Drapeau \U0001F1EB\U0001F1F7 ici.',     'Drapeau ici.'),           # drapeau FR
]

# ── 2. Ce qui ne doit PAS bouger ────────────────────────────────────────────

CAS_INTACTS = [
    'Bonjour Laurent, comment vas-tu ?',
    'Il fait 3,5 degrés ; la route est sèche.',
    'Ça coûte 12 € au total.',
    'Rendez-vous à 8h30, porte B.',
    'Élise a dit « oui » — sans hésiter.',
]

# Le tiret cadratin devient une virgule (règle existante, on la documente ici).
ATTENDU_INTACT_DERNIER = 'Élise a dit « oui », sans hésiter.'


def _verifier_clean_text():
    echecs = []
    for brut, attendu in CAS_EMOJIS:
        obtenu = T._clean_text(brut)
        if obtenu != attendu:
            echecs.append('  %s\n    attendu : %s\n    obtenu  : %s'
                          % (ascii(brut), ascii(attendu), ascii(obtenu)))
    # Aucun émoji ne doit survivre, même hors des cas listés
    for brut, _ in CAS_EMOJIS:
        reste = T._clean_text(brut)
        for car in reste:
            if ord(car) > 0x2000 and car not in '\u2019\u201c\u201d\u00ab\u00bb\u20ac\u2026':
                echecs.append('  caractere suspect restant dans %s : %s'
                              % (ascii(brut), ascii(car)))
                break
    if echecs:
        print('ERR nettoyage des emojis :')
        print('\n'.join(echecs))
        return False
    print('OK  emojis retires : %d cas, tous les blocs couverts' % len(CAS_EMOJIS))
    return True


def _verifier_intacts():
    echecs = []
    for brut in CAS_INTACTS:
        attendu = ATTENDU_INTACT_DERNIER if brut == CAS_INTACTS[-1] else brut
        obtenu = T._clean_text(brut)
        if obtenu != attendu:
            echecs.append('  %s\n    attendu : %s\n    obtenu  : %s'
                          % (ascii(brut), ascii(attendu), ascii(obtenu)))
    # Deux passages donnent le même résultat (idempotence)
    for brut, attendu in CAS_EMOJIS:
        if T._clean_text(T._clean_text(brut)) != attendu:
            echecs.append('  non idempotent : %s' % ascii(brut))
    if echecs:
        print('ERR texte utile abime :')
        print('\n'.join(echecs))
        return False
    print('OK  texte utile conserve : %d cas + idempotence' % len(CAS_INTACTS))
    return True


# ── 3. Les moteurs appliquent bien le nettoyage ─────────────────────────────

class _FausseReponse:
    """Réponse HTTP factice : un JSON {'audio_data': <base64>}."""

    def __init__(self):
        self._corps = json.dumps({'audio_data': base64.b64encode(b'x').decode('ascii')})

    def read(self):
        return self._corps.encode('utf-8')

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _verifier_moteurs():
    """Voxtral et Mistral Speech reçoivent un texte déjà nettoyé."""
    textes = []
    appels_api = []
    original = urllib.request.urlopen

    def _urlopen(req, timeout=None):
        corps = json.loads(req.data.decode('utf-8'))
        textes.append(corps.get('input'))
        appels_api.append(1)
        return _FausseReponse()

    brut     = 'Salut \u23F3 Laurent \U0001F44D !'
    attendu  = 'Salut Laurent !'
    echecs   = []

    urllib.request.urlopen = _urlopen
    try:
        audio  = T.synthesize_voxtral(brut, 'voix-test', api_key='cle-test')
        audio2 = T.synthesize_mistral_speech(brut, voice_id='voix-test', api_key='cle-test')
    finally:
        urllib.request.urlopen = original

    if textes != [attendu, attendu]:
        echecs.append('  textes envoyes aux API : %s (attendu : %s)'
                      % (ascii(textes), ascii([attendu, attendu])))
    if audio != b'x' or audio2 != b'x':
        echecs.append('  audio non retourne (voxtral=%s, mistral=%s)'
                      % (ascii(audio), ascii(audio2)))

    # Un texte fait uniquement d'émojis ne doit pas partir chez l'API
    appels_api.clear()
    urllib.request.urlopen = _urlopen
    try:
        if T.synthesize_voxtral('\U0001F600\U0001F44D', 'voix-test', api_key='cle-test') is not None:
            echecs.append('  Voxtral aurait du retourner None sur un texte vide')
        if T.synthesize_mistral_speech('\U0001F600\U0001F44D', voice_id='voix-test', api_key='cle-test') is not None:
            echecs.append('  Mistral aurait du retourner None sur un texte vide')
    finally:
        urllib.request.urlopen = original
    if appels_api:
        echecs.append('  un appel API a ete fait pour un texte vide')

    if echecs:
        print('ERR moteurs :')
        print('\n'.join(echecs))
        return False
    print('OK  Voxtral et Mistral Speech nettoient avant l\'appel (aucun reseau)')
    return True


# ── Exécution ───────────────────────────────────────────────────────────────

if __name__ == '__main__':
    resultats = [
        _verifier_clean_text(),
        _verifier_intacts(),
        _verifier_moteurs(),
    ]
    if all(resultats):
        print('')
        print('Tous les tests passent.')
        sys.exit(0)
    print('')
    print('ECHEC.')
    sys.exit(1)


