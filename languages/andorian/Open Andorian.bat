@echo off
rem Windows: double-click to open the UTP app on Andorian.
title UTP: Andorian
set "REPO=%~dp0../.."
set PYTHONUTF8=1
py -3 -c "import sys" >nul 2>nul
if %errorlevel%==0 ( py -3 "%REPO%\utp\app\launch.py" --language andorian %* & goto :eof )
python -c "import sys" >nul 2>nul
if %errorlevel%==0 ( python "%REPO%\utp\app\launch.py" --language andorian %* & goto :eof )
echo UTP needs Python 3.8 or newer: https://www.python.org/downloads/ or  winget install Python.Python.3.12
pause
