Dim WshShell, scriptDir

Set WshShell = CreateObject("WScript.Shell")

' Dossier du script (dynamique — fonctionne quel que soit l'emplacement)
scriptDir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))

' Le Python qui a les dependances de NIMM
python = "python"
If WshShell.Run("cmd /c py -c ""import uvicorn""", 0, True) = 0 Then python = "py"

' Journaux en UTF-8
WshShell.Environment("PROCESS")("PYTHONUTF8") = "1"

' Lancer uvicorn en arriere-plan — fenetre invisible (0)
WshShell.Run "cmd /c cd /d """ & scriptDir & """ && " & python & " -m uvicorn main:app --host 127.0.0.1 --port 8080 >> """ & scriptDir & "nimm.log"" 2>&1", 0, False

' Attendre que le serveur demarre
WScript.Sleep 4000

' Ouvrir le navigateur
WshShell.Run "http://localhost:8080", 1, False