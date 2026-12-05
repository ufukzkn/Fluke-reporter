@echo off
rem Bir arsiv klasorunu (fabrika, alan ya da pano) bu dosyanin uzerine surukleyip birakin.
if "%~1"=="" (echo Kullanim: klasoru Rapor.cmd uzerine surukleyin & pause & exit /b)
chcp 65001 >nul
set "OUT=%~dp0ciktilar\rapor_%~n1"
"%~dp0.venv-ml\Scripts\python.exe" -X utf8 "%~dp0fluke_rapor.py" "%~1" --ensemble --cikti "%OUT%"
if exist "%OUT%\rapor.html" start "" "%OUT%\rapor.html"
pause
