@echo off
rem Toplu uretimi durdurur (onay sorar): toplu_rapor, rapor motoru ve actiklari Edge. Arayuze dokunmaz. Sahibi kalmamis kilidi siler.
chcp 65001 >nul
cd /d "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\surecler.py durdur
pause
