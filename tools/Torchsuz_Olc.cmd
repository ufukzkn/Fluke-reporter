@echo off
rem Torch'suz calisma denemesi: programin eleman bulma kismini bugunku yolla ve hafif yolla olcer, kiyaslar.
rem Program, kurulum ve arsiv degismez. Yaklasik 50 MB gecici paket indirir, sonunda siler. Toplam sure: 3-8 dk.
rem Sonuc: teshis\torchsuz_<PC>_<tarih>.txt; bitince GitHubdaki ayri "teshis" dalina kendisi gonderir.
chcp 65001 >nul
pushd "%~dp0.."
if errorlevel 1 (echo Program klasorune gecilemedi: %~dp0.. & pause & exit /b 1)
if not exist ".venv-ml\Scripts\python.exe" (echo Kurulum yok: once Kur.cmd calistirin. & popd & pause & exit /b 1)
echo Olcum sirasinda baska agir program calistirmayin. Toplam sure: 3-8 dk.
".venv-ml\Scripts\python.exe" -X utf8 tools\torchsuz_olcum.py
if errorlevel 1 echo Olcum tamamlanamadi. Yukaridaki yaziyi ekran goruntusu olarak saklayin.
echo.
popd
pause
