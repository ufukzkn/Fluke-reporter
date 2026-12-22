@echo off
rem ThermalReporter'i kendi penceresinde baslatir (pywebview; yoksa Edge uygulama kipi). Edge penceresi icin: Arayuz.cmd --edge
rem Konsolsuz baslatmak icin "ThermalReporter.lnk" kisayolunu kullanin. Tarayici sekmesinde acmak icin: Arayuz.cmd --tarayici
chcp 65001 >nul
"%~dp0.venv-ml\Scripts\python.exe" -X utf8 "%~dp0arayuz.py" %*
