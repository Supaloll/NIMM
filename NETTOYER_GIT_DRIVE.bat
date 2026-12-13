@echo off
cd /d "%~dp0"
title NIMM - Nettoyage de .git pollue par Google Drive
echo ================================================
echo  NIMM - Nettoyage de .git (Google Drive)
echo ================================================
echo.
echo Google Drive depose des fichiers "desktop.ini" dans le dossier .git.
echo Ces fichiers font croire a git qu'il existe des branches fantomes,
echo et c'est ce qui provoque les messages d'erreur dans GitHub Desktop.
echo.
echo Ce lanceur va :
echo   1. copier les fichiers importants de .git dans _a_supprimer
echo   2. retirer les desktop.ini et les references cassees
echo   3. verifier que git ne se plaint plus
echo.
echo AVANT DE CONTINUER :
echo   - ferme GitHub Desktop s'il est ouvert
echo   - mets Google Drive en pause (icone de la barre des taches,
echo     puis "Suspendre la synchronisation")
echo.
echo Ferme cette fenetre si tu ne veux pas nettoyer maintenant.
pause
echo.
where python >nul 2>&1
if errorlevel 1 (
  echo [ERREUR] Python est introuvable. Lance INSTALLER_NIMM.bat avant.
  echo.
  pause
  exit /b 1
)
echo [NIMM] Nettoyage en cours, merci de patienter...
echo.
python "%~dp0outils\nettoyer_git_drive.py" %*
echo.
echo ================================================
echo  Fin du nettoyage. Le recapitulatif est ci-dessus.
echo ================================================
pause
