@echo off
rem ThermalReporter'in PDF icin actigi ve geride kalan gorunmez Edge'leri kapatir. Sizin Edge pencerelerinize ve suren rapora dokunmaz.
chcp 65001 >nul
pushd "%~dp0.."
".venv-ml\Scripts\python.exe" -X utf8 edge_temizlik.py
popd
pause
