@echo off
rem Windows: double-click to open the UTP app. Keep this window open while you use it; close it to stop.
title UTP
cd /d "%~dp0"
set PYTHONUTF8=1
rem "python" can be the Microsoft Store placeholder, which only prints "Python was not found": check that each one runs.
py -3 -c "import sys" >nul 2>nul
if %errorlevel%==0 ( py -3 utp\app\launch.py %* & goto :eof )
python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if %errorlevel%==0 ( python utp\app\launch.py %* & goto :eof )
echo UTP needs Python 3.8 or newer. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo or from a terminal:  winget install Python.Python.3.12
echo then double-click Start UTP again.
pause
