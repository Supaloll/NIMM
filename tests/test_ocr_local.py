# -*- coding: utf-8 -*-
"""Tests permanents de l'OCR local (Tesseract) — modules/enrichissement.py.

Constat du 03/12/2026 chez Laurent : l'OCR local de NIMM ne fonctionnait PAS,
et rien ne le disait. Deux causes cumulées :
  - Tesseract 5.5 était installé (C:\\Program Files\\Tesseract-OCR) mais absent
    du PATH, donc `pytesseract` levait TesseractNotFoundError — et NIMM ne
    définissait aucun `tesseract_cmd` ;
  - le pack de langue française n'était pas installé : `lang="fra+eng"` tombait
    en erreur, et le repli silencieux sur l'anglais rendait « garanti 6tre
    prêt » / « Echéance » / « Etat » au lieu de « être prêt » / « Échéance ».

Ce qui est verrouillé ici : le binaire est CHERCHÉ, le dossier de langues de
NIMM est utilisé, seules les langues réellement chargées sont demandées, et
une langue absente donne un message clair au lieu d'un repli muet.

Le test s'ignore proprement (avec un message) sur une machine sans Tesseract :
il ne doit pas faire échouer la suite d'un poste qui n'a pas l'OCR local.

Exécution : python tests/test_ocr_local.py   (depuis la racine du projet)
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

import modules.enrichissement as E     # noqa: E402

PASSED, IGNORES = [], []


def ok(nom):
    PASSED.append(nom)
    print("OK - " + nom)


def ignore(nom, raison):
    IGNORES.append(nom)
    print("IGNORE - " + nom + " (" + raison + ")")


def image_francaise():
    """Image de test avec accents. Retourne son chemin, ou None."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    img = Image.new('RGB', (1100, 200), 'white')
    d = ImageDraw.Draw(img)
    police = None
    for candidat in (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\segoeui.ttf'):
        try:
            police = ImageFont.truetype(candidat, 34)
            break
        except Exception:
            continue
    if police is None:
        return None
    d.text((20, 20), 'Le chauffeur a garanti être prêt.', fill='black', font=police)
    d.text((20, 70), 'Échéance fixée au 15 décembre.', fill='black', font=police)
    chemin = os.path.join(tempfile.mkdtemp(prefix='nimm_ocr_test_'), 'fr.png')
    img.save(chemin)
    return chemin


def test_binaire_cherche():
    """Le binaire est trouvé sans dépendre du PATH (le défaut du 03/12/2026)."""
    source = open(os.path.join(RACINE, 'modules', 'enrichissement.py'),
                  encoding='utf-8').read()
    assert 'def _binaire_tesseract' in source, 'plus de recherche du binaire'
    assert 'tesseract_cmd' in source, \
        'pytesseract ne reçoit plus le chemin du binaire : le PATH redevient obligatoire'
    binaire = E._binaire_tesseract()
    if not binaire:
        ignore("ocr local : binaire trouve", 'Tesseract non installe sur ce poste')
        return
    assert os.path.isfile(binaire), binaire
    ok("ocr local : binaire Tesseract trouve sans modifier le PATH (" + binaire + ")")


def test_dossier_langues():
    """Le dossier data/tessdata de NIMM est utilisé quand il est garni."""
    dossier = E._dossier_langues_nimm()
    if not dossier:
        ignore("ocr local : dossier de langues de NIMM",
               'data/tessdata vide - lancer INSTALLER_OCR_LOCAL.bat')
        return
    assert os.path.isfile(os.path.join(dossier, 'fra.traineddata')), dossier
    pytesseract, dispo = E._configurer_ocr_local()
    assert os.environ.get('TESSDATA_PREFIX') == dossier, \
        'TESSDATA_PREFIX ne pointe pas le dossier de NIMM'
    assert 'fra' in dispo, ('le pack francais n est pas charge', dispo)
    ok("ocr local : langues de data/tessdata chargees (" + ', '.join(dispo) + ")")


def test_ocr_francais_reel():
    """OCR réel : les accents français doivent survivre, sinon on relit « 6tre »."""
    if not E._binaire_tesseract():
        ignore("ocr local : lecture reelle d une image francaise",
               'Tesseract non installe sur ce poste')
        return
    _, dispo = E._configurer_ocr_local()
    if 'fra' not in dispo:
        ignore("ocr local : lecture reelle d une image francaise",
               'pack francais absent - lancer INSTALLER_OCR_LOCAL.bat')
        return
    chemin = image_francaise()
    if not chemin:
        ignore("ocr local : lecture reelle d une image francaise",
               'PIL ou police Windows indisponible')
        return
    try:
        texte = E.ocr_local(chemin, is_image=True)
    finally:
        try:
            os.remove(chemin)
        except OSError:
            pass
    assert 'être' in texte, ('accents perdus, le pack francais n est pas utilise',
                            texte[:200])
    assert 'Échéance' in texte, ('majuscule accentuee perdue', texte[:200])
    ok("ocr local : image francaise lue avec ses accents (etre, Echeance)")


def test_langue_absente_dit_pourquoi():
    """Une langue absente ne doit plus produire un repli muet sur l'anglais."""
    if not E._binaire_tesseract():
        ignore("ocr local : langue absente expliquee",
               'Tesseract non installe sur ce poste')
        return
    _, dispo = E._configurer_ocr_local()
    if not dispo:
        ignore("ocr local : langue absente expliquee", 'aucune langue chargee')
        return
    chemin = image_francaise()
    if not chemin:
        ignore("ocr local : langue absente expliquee", 'image de test impossible')
        return
    try:
        E.ocr_local(chemin, is_image=True, lang='deu')
        raise AssertionError('une langue absente doit lever une erreur claire')
    except RuntimeError as e:
        msg = str(e)
        assert 'aucune langue' in msg and 'data/tessdata' in msg, msg
    finally:
        try:
            os.remove(chemin)
        except OSError:
            pass
    ok("ocr local : langue absente refusee avec la liste des langues presentes")


def test_reglage_ne_depend_pas_dune_cle_cloud():
    """L'OCR local reste le plan B sans clé — et le dit dans son message d'erreur."""
    source = open(os.path.join(RACINE, 'modules', 'enrichissement.py'),
                  encoding='utf-8').read()
    assert 'def _ocr(' in source
    assert 'Aucun OCR disponible' in source, \
        'le message qui oriente vers Mistral ou Tesseract a disparu'
    ok("ocr local : la chaine Mistral puis local est intacte")


if __name__ == '__main__':
    for fn in (test_binaire_cherche, test_dossier_langues, test_ocr_francais_reel,
               test_langue_absente_dit_pourquoi, test_reglage_ne_depend_pas_dune_cle_cloud):
        fn()
    print()
    if IGNORES:
        print("IGNORES (" + str(len(IGNORES)) + ") :")
        for nom in IGNORES:
            print("  - " + nom)
        print()
    print("TOUS LES TESTS PASSENT (" + str(len(PASSED)) + " scenarios, "
          + str(len(IGNORES)) + " ignores).")

