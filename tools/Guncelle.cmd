@echo off
rem ================================================================
rem  THERMALREPORTER GUNCELLEME
rem  Programi GitHub'daki en guncel surume getirir (git pull). Paket
rem  listesi degistiyse Python paketlerini de gunceller. Ayarlar,
rem  onbellek ve raporlar korunur. git'siz kurulumda kurulum dosyasi
rem  (ThermalReporter_Kurulum.cmd) guncelleme kipinde calisir.
rem ================================================================
chcp 65001 >nul
pushd "%~dp0.."
echo THERMALREPORTER GUNCELLEME
echo Program klasoru: %CD%
powershell -NoProfile -Command "$k=(Get-Location).Path; $p=Get-CimInstance Win32_Process -Filter \"Name like 'python%%'\" | ? { $_.CommandLine -and $_.CommandLine.Contains($k) -and $_.CommandLine -match 'toplu_rapor\.py|--isci-modu' }; if ($p) { exit 1 }"
if errorlevel 1 (
  echo.
  echo Toplu rapor uretimi suruyor: yarida kesilmesin diye guncellenmedi. Uretim bitince yeniden calistirin.
  popd & pause & exit /b 1
)
if not exist ".git" goto gitsiz
where git >nul 2>nul || goto gitsiz
for /f %%h in ('git rev-parse HEAD') do set "ESKI=%%h"
echo.
echo [1/2] Program dosyalari (tahmini 5-30 sn)...
git pull --ff-only
if errorlevel 1 (
  echo.
  echo Guncelleme alinamadi: internet/GitHub erisimi yok ya da program dosyalari elle degistirilmis.
  echo Ayni klasordeki ThermalReporter_Kurulum.cmd ile onarabilirsiniz; ayarlar korunur.
  popd & pause & exit /b 1
)
for /f %%h in ('git rev-parse HEAD') do set "YENI=%%h"
if "%ESKI%"=="%YENI%" (
  echo Zaten en guncel surum.
  goto bitti
)
git log --oneline --no-decorate %ESKI%..%YENI%
echo.
echo [2/2] Python paketleri...
git diff --name-only %ESKI% %YENI% | findstr /x /c:"requirements.txt" /c:"Kur.ps1" >nul
if errorlevel 1 (
  echo Paket listesi degismedi; atlandi.
) else (
  echo Paket listesi degisti: guncelleniyor ^(tahmini 1-10 dk^)...
  powershell -NoProfile -ExecutionPolicy Bypass -File "Kur.ps1" -KisayolYok
)
powershell -NoProfile -Command "$rk='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter'; if (Test-Path $rk) { Set-ItemProperty $rk DisplayVersion (git log -1 --format=%%h) }" 2>nul
:bitti
echo.
echo Guncelleme tamam. Program aciksa kapatip yeniden acin.
popd
pause
exit /b 0
:gitsiz
echo git'siz kurulum: kurulum dosyasi guncelleme kipinde calistiriliyor...
popd
call "%~dp0..\ThermalReporter_Kurulum.cmd"
