@echo off
rem Calisan ThermalReporter sureclerini listeler (arayuz, toplu uretim, rapor motoru, Edge). Hicbir seyi kapatmaz.
chcp 65001 >nul
pushd "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\surecler.py
pause
