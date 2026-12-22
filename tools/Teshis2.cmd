@echo off
rem ThermalReporter teshis 2: ilk teshiste olculemeyenler (arsiv tarama hizi, RAPORLAR yapisi, git/GitHub/winget/pip erisimi, yerel kurulum ile acilis).
rem Sonuc: teshis\teshis2_<PC>_<tarih>.txt; bitince SORMADAN GitHub'da ayri "teshis" dalina gonderilir (program degismez). VPN ile de calisir.
rem Toplam sure: 5-25 dk (VPN ile arsiv taramasi uzun surebilir). Kaynak dosyalara yazmaz; deneme dosyalarini siler.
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
".venv-ml\Scripts\python.exe" -X utf8 tools\teshis.py ikinci %*
echo.
echo Gunluk dosyasi teshis klasorunde. Pencereyi kapatabilirsiniz.
popd
pause
