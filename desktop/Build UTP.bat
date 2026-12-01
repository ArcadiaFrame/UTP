@echo off
rem Windows: double-click to build and install UTP.exe from this repository (see desktop\README.md).
rem Windows blocks PowerShell scripts by default ("running scripts is disabled on this system"); this allows
rem build-windows.ps1 for this one run only, without changing any setting on the computer.
rem Options pass through, for example:  "Build UTP.bat" -Pull -Test
title Build UTP
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-windows.ps1" %*
set RESULT=%errorlevel%
echo.
if %RESULT%==0 ( echo Done. ) else ( echo The build stopped with an error ^(code %RESULT%^). The lines above say why. )
pause
exit /b %RESULT%
