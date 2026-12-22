@echo off
rem ThermalReporter: acik arayuzu kapatir, programi gunceller (git varsa), yeniden acar.
rem Cift tiklayin. Suren bir toplu uretime dokunmaz.  Deneme (hicbir sey kapatmadan listeler): Temiz_Baslat.cmd /deneme
chcp 65001 >nul
pushd "%~dp0"
if /i "%~1"=="/deneme" (
  powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%%'\" | Where-Object { $_.CommandLine -like '*arayuz.py*' } | Select-Object ProcessId,CommandLine | Format-List"
  exit /b
)
echo ThermalReporter kapatiliyor...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%%'\" | Where-Object { $_.CommandLine -like '*arayuz.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
if exist ".git" (where git >nul 2>nul && (echo Guncelleniyor... & git pull --ff-only))
if not exist ".git" if exist "kurulum_bilgisi.json" echo Bu kurulum kopyayla yapildi: guncellemek icin ortak klasordeki ThermalReporter_Kurulum.cmd'yi calistirin.
if not exist ".venv-ml\Scripts\pythonw.exe" (echo Kurulum yok: once Kur.cmd calistirin. & pause & exit /b 1)
echo Aciliyor...
start "" ".venv-ml\Scripts\pythonw.exe" -X utf8 "%~dp0arayuz.py"
timeout /t 3 >nul
