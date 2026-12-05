@echo off
rem Fluke Reporter arayuzunu baslatir (tarayicida acilir). Kapatmak icin bu pencereyi kapatin.
chcp 65001 >nul
"%~dp0.venv-ml\Scripts\python.exe" -X utf8 "%~dp0arayuz.py"
pause
