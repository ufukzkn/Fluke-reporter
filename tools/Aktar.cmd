@echo off
rem Guncellemeleri herkese acik dagitim reposuna (Fluke-Reporter-Dagitim) aktarir.
rem Once denetler: ic ag yolu, kisisel bilgi, fabrika verisi bulursa hicbir sey gondermez.
rem Aktarilan, son committeki haldir (commit edilmemis degisiklik gitmez).
chcp 65001 >nul
pushd "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\dagitim_yayinla.py --gonder
popd
pause
