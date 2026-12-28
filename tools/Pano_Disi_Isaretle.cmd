@echo off
rem Kesin olan "pano disi" sicak noktalari ortak notlara ekler. IS2 ve Excel dosyalarina dokunmaz; yeniden calistirmak zararsizdir.
chcp 65001 >nul
pushd "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 tools\pano_disi_isaretle.py
popd
pause
