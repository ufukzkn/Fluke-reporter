@echo off
rem Fluke Reporter'i uygulama penceresinde baslatir (Edge uygulama kipi; adres cubugu/sekme yok).
rem Konsolsuz baslatmak icin "Fluke Reporter.lnk" kisayolunu kullanin. Tarayici sekmesinde acmak icin: Arayuz.cmd --tarayici
chcp 65001 >nul
"%~dp0.venv-ml\Scripts\python.exe" -X utf8 "%~dp0arayuz.py" %*
