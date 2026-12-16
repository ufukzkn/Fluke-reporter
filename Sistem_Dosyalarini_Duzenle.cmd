@echo off
rem Rapor klasorlerindeki sistem dosyalarini (dizin, gunluk, kilit, sira) _sistem alt klasorune toplar. Bir kerelik.
chcp 65001 >nul
pushd "%~dp0"
".venv-ml\Scripts\python.exe" -X utf8 tools\sistem_duzenle.py %*
pause
popd
