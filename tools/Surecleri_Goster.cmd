@echo off
rem Calisan Fluke Reporter sureclerini listeler (arayuz, toplu uretim, rapor motoru, Edge). Hicbir seyi kapatmaz.
chcp 65001 >nul
cd /d "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\surecler.py
pause
