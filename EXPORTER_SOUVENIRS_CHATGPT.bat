@echo off
chcp 65001 >nul
title NIMM - exporter mes souvenirs pour ChatGPT
cd /d "%~dp0"

echo ============================================
echo   NIMM - exporter mes souvenirs pour ChatGPT
echo ============================================
echo.
echo Ce lanceur prepare un fichier texte avec les souvenirs
echo que NIMM garde sur toi, pret a etre colle dans ChatGPT.
echo.
echo Il ne modifie rien dans NIMM : il lit la base du profil
echo et ecrit un fichier dans data\exports\ (dossier ignore
echo par git, car le depot NIMM est public).
echo.

set "OPT="
choice /C ON /M "Inclure les souvenirs de sante (toi et ta famille)"
if errorlevel 2 set "OPT=--sans-sante"

echo.
python outils\exporter_souvenirs.py %OPT%
if errorlevel 1 (
    echo.
    echo ECHEC de l'export. Le message ci-dessus dit pourquoi.
    pause
    exit /b 1
)

set "FICHIER="
if exist "data\exports\dernier_export.txt" set /p FICHIER=<"data\exports\dernier_export.txt"

echo.
echo ============================================
echo   Comment t'en servir :
echo    1. Le fichier s'ouvre dans le Bloc-notes.
echo    2. Ctrl+A puis Ctrl+C.
echo    3. Colle-le au debut d'une conversation ChatGPT.
echo.
echo   Pour les "Instructions personnalisees" de ChatGPT,
echo   prends plutot le fichier ..._court.txt, dans le
echo   meme dossier data\exports\.
echo ============================================
echo.
if defined FICHIER start "" notepad "%FICHIER%"
pause
