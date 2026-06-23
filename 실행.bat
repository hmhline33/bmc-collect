@echo off
cd /d "%~dp0"
if not exist bmc.db python\python.exe seed.py
start "" /B python\python.exe app.py
timeout /t 5 /nobreak > nul
start http://127.0.0.1:5000