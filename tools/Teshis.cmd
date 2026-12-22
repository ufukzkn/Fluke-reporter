@echo off
rem ThermalReporter teshis araci: konum, ag/disk hizi, arsiv taramasi, paket yukleme, arayuz baslatma denemesi.
rem Sonuc: teshis\teshis_<PC>_<tarih>.txt. Sonda sorar: E derseniz GitHub'da ayri "teshis" dalina yalniz bu gunluk gonderilir. Hizli kip: Teshis.cmd hizli
rem Toplam sure: yerelde 2-5 dk, ag klasorunde 5-20 dk. Kaynak dosyalara yazmaz; deneme dosyalarini siler.
chcp 65001 >nul
pushd "%~dp0.."
if errorlevel 1 (echo Program klasorune gecilemedi: %~dp0.. & pause & exit /b 1)
echo Program klasoru: %CD%
if not exist teshis mkdir teshis
if not exist ".venv-ml\Scripts\python.exe" (
  echo .venv-ml bulunamadi: once Kur.cmd calistirin.
  echo %DATE% %TIME% %COMPUTERNAME% %CD% : .venv-ml yok> "teshis\teshis_%COMPUTERNAME%_python_yok.txt"
  pause & exit /b 1
)
".venv-ml\Scripts\python.exe" -X utf8 -c "print(1)" >nul 2>"teshis\python_hata.txt"
if errorlevel 1 (
  echo Python calismadi. Hata teshis\python_hata.txt dosyasinda:
  type "teshis\python_hata.txt"
  type ".venv-ml\pyvenv.cfg" >> "teshis\python_hata.txt"
  pause & exit /b 1
)
del "teshis\python_hata.txt" 2>nul
".venv-ml\Scripts\python.exe" -X utf8 tools\teshis.py %*
echo.
echo Gunluk dosyasi teshis klasorunde. Pencereyi kapatabilirsiniz.
popd
pause
