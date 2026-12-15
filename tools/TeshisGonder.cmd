@echo off
rem Teshis.cmd ile uretilen EN SON gunlugu GitHubda ayri "teshis" dalina gonderir (programa ve acik dala dokunmaz).
chcp 65001 >nul
pushd "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\teshis.py gonder
popd
pause
