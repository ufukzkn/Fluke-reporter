@echo off
rem Intel ekran karti (OpenVINO) ile islemcinin (onnxruntime) hizini bu bilgisayarda olcer: 2-8 dk. Ayar degismez, arsive dokunmaz.
rem Paketi silmek icin: tools\OpenVINO_Kaldir.cmd
chcp 65001 >nul
pushd "%~dp0.."
if not exist ".venv-ml\Scripts\python.exe" (echo Kurulum yok: once Kur.cmd calistirin. & pause & exit /b 1)
echo Olcum 2-8 dakika surer. O sirada rapor uretilmesin, yoksa sureler sasar.
".venv-ml\Scripts\python.exe" -X utf8 tools\openvino_olcum.py
echo.
pause
