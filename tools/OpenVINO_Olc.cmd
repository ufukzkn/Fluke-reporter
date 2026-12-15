@echo off
rem OpenVINO denemesi: OpenVINO paketini kurar (yaklasik 50-80 MB, 1-3 dk), sonra bu bilgisayarda hiz olcer (3-8 dk).
rem Program degismez. Silmek icin: tools\OpenVINO_Kaldir.cmd
chcp 65001 >nul
pushd "%~dp0.."
if not exist ".venv-ml\Scripts\python.exe" (echo Kurulum yok: once Kur.cmd calistirin. & pause & exit /b 1)
echo [Hazirlik] OpenVINO paketi kuruluyor (zaten kuruluysa atlanir, 1-3 dk)...
".venv-ml\Scripts\python.exe" -m pip install --disable-pip-version-check "openvino>=2024.0"
if errorlevel 1 (echo OpenVINO kurulamadi. & pause & exit /b 1)
".venv-ml\Scripts\python.exe" -X utf8 tools\openvino_olcum.py
echo.
echo Bu pencereyi kapatmadan once sonuc tablosunun ekran goruntusunu alabilirsiniz.
pause
