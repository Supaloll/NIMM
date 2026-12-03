@echo off
chcp 65001 >nul
title NIMM - Installer / verifier l'OCR local (langue francaise)
cd /d "%~dp0"

echo.
echo ============================================================
echo  NIMM - OCR local
echo ============================================================
echo.
echo  Ce programme :
echo    - verifie que le moteur Tesseract est installe ;
echo    - telecharge le pack de langue francaise dans data\tessdata
echo      (environ 38 Mo, une seule fois, aucun droit administrateur) ;
echo    - lit une image de test en francais et affiche le resultat.
echo.
echo  Il ne modifie rien d'autre et ne touche pas aux donnees de NIMM.
echo.

set "PY=python"
where py >nul 2>&1 && set "PY=py"

%PY% installer_ocr_local.py
if errorlevel 1 goto souci
goto fin

:souci
echo.
echo  L'OCR local n'est pas complet. Le detail est ci-dessus.

:fin
echo.
pause
