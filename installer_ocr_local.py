# -*- coding: utf-8 -*-
"""Installe le pack de langues de l'OCR local (Tesseract) et le vérifie.

Ce script fait trois choses, et il les dit au fur et à mesure :

  1. vérifier que le binaire Tesseract est présent sur la machine ;
  2. télécharger dans data/tessdata/ les packs de langues qui manquent
     (français et anglais, environ 38 Mo, une seule fois) ;
  3. lire une image de test en français et afficher ce qu'il a reconnu.

Rien n'est écrit ailleurs, et aucun droit administrateur n'est demandé :
tout va dans data/tessdata/, un dossier à NIMM (C:\\Program Files refuse
l'écriture, vérifié le 03/12/2026).

Double-clic : INSTALLER_OCR_LOCAL.bat
"""
import os
import sys
import tempfile
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.dont_write_bytecode = True

RACINE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RACINE)

TESSDATA = os.path.join(RACINE, 'data', 'tessdata')
DEPOT = 'https://github.com/tesseract-ocr/tessdata/raw/main/'
LANGUES = ('fra', 'eng')
TAILLE_MINI = 1000000          # un pack valide pèse plusieurs Mo


def dire(txt=''):
    print(txt, flush=True)


def _existe_pack(langue):
    """Vrai si le pack est déjà là et a une taille plausible."""
    f = os.path.join(TESSDATA, langue + '.traineddata')
    try:
        return os.path.getsize(f) >= TAILLE_MINI
    except OSError:
        return False


def telecharger(langue):
    """Télécharge un pack de langue. Retourne True si le pack est disponible."""
    dest = os.path.join(TESSDATA, langue + '.traineddata')
    if _existe_pack(langue):
        dire('  ' + langue + ' : deja present ('
             + str(os.path.getsize(dest) // 1048576) + ' Mo)')
        return True
    dire('  ' + langue + ' : telechargement...')
    try:
        os.makedirs(TESSDATA, exist_ok=True)
        req = urllib.request.Request(DEPOT + langue + '.traineddata',
                                     headers={'User-Agent': 'NIMM/1.0'})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
        if len(data) < TAILLE_MINI:
            dire('  ' + langue + ' : ECHEC (fichier trop petit : '
                 + str(len(data)) + ' octets)')
            return False
        tmp = dest + '.part'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, dest)
        dire('  ' + langue + ' : OK (' + str(len(data) // 1048576) + ' Mo)')
        return True
    except Exception as e:
        dire('  ' + langue + ' : ECHEC - ' + type(e).__name__ + ' : ' + str(e)[:160])
        return False


def image_de_test():
    """Fabrique une petite image française. Retourne son chemin, ou None."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        dire('  PIL absent : impossible de fabriquer l image de test.')
        return None
    img = Image.new('RGB', (1100, 160), 'white')
    d = ImageDraw.Draw(img)
    police = None
    for police_essai in (r'C:\Windows\Fonts\arial.ttf',
                         r'C:\Windows\Fonts\segoeui.ttf',
                         r'C:\Windows\Fonts\calibri.ttf'):
        try:
            police = ImageFont.truetype(police_essai, 34)
            break
        except Exception:
            continue
    if police is None:
        dire('  aucune police Windows trouvee : image de test impossible.')
        return None
    d.text((20, 20), 'Le chauffeur a garanti etre pret, echeance au 15 decembre.',
           fill='black', font=police)
    d.text((20, 80), 'Etat : a verifier aupres du secretariat.', fill='black', font=police)
    chemin = os.path.join(tempfile.gettempdir(), 'nimm_essai_ocr.png')
    img.save(chemin)
    return chemin


def main():
    dire('=' * 62)
    dire(' NIMM - OCR local : verification et installation des langues')
    dire('=' * 62)
    dire('')

    import modules.enrichissement as E

    dire('1. Binaire Tesseract')
    binaire = E._binaire_tesseract()
    if not binaire:
        dire('  INTROUVABLE.')
        dire('  Installe d abord Tesseract-OCR pour Windows :')
        dire('  https://github.com/UB-Mannheim/tesseract/wiki')
        dire('  Puis relance ce programme.')
        return 1
    dire('  trouve : ' + binaire)
    dire('')

    dire('2. Packs de langues dans data/tessdata/')
    ok = all([telecharger(langue) for langue in LANGUES])
    dire('')

    dire('3. Essai reel sur une image francaise')
    chemin = image_de_test()
    if not chemin:
        dire('  essai visuel ignore.')
    else:
        try:
            pytesseract, dispo = E._configurer_ocr_local()
            dire('  langues chargees : ' + (', '.join(dispo) or 'aucune'))
            texte = E.ocr_local(chemin, is_image=True)
            dire('  texte reconnu :')
            for ligne in (texte or '').splitlines():
                if ligne.strip():
                    dire('    ' + ligne)
            if 'fra' in dispo:
                dire('  => le pack francais est actif.')
            else:
                dire('  => ATTENTION : le francais n est pas actif.')
                ok = False
        except Exception as e:
            dire('  ECHEC : ' + type(e).__name__ + ' : ' + str(e)[:200])
            ok = False
        finally:
            try:
                os.remove(chemin)
            except OSError:
                pass
    dire('')

    dire('=' * 62)
    if ok:
        dire(' RESULTAT : OCR local operationnel, langue francaise comprise.')
        dire(' Dans NIMM, l OCR local sert quand aucune cle Mistral n est utilisee.')
    else:
        dire(' RESULTAT : OCR local incomplet - lis les messages ci-dessus.')
    dire('=' * 62)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
