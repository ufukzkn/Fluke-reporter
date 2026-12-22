@echo off
rem Programin eski adi. Eski kisayollar ve gorev cubugu igneleri calismaya devam etsin diye durur; ThermalReporter.cmd ile aynidir.
start "" "%~dp0.venv-ml\Scripts\pythonw.exe" -X utf8 "%~dp0arayuz.py" %*
