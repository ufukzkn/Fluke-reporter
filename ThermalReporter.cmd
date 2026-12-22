@echo off
rem ThermalReporter kisayolunun hedefi: programi konsolsuz baslatir (kisayolda "Dosya konumunu ac" bu klasoru gosterir)
start "" "%~dp0.venv-ml\Scripts\pythonw.exe" -X utf8 "%~dp0arayuz.py" %*
