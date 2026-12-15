@echo off
rem ================================================================
rem  FLUKE REPORTER - KURULUM VE GUNCELLEME
rem  Cift tiklayin. Program bu bilgisayarin kendi diskine kurulur
rem  (kuruluysa guncellenir). Bu dosya tek basina yeterlidir: en guncel
rem  kurulum sihirbazi GitHub'dan indirilir. Hicbir seyi silmez;
rem  ayarlariniz ve raporlariniz korunur.
rem ================================================================
chcp 65001 >nul
set "SIHIRBAZ=%TEMP%\Fluke_Kurulum_Sihirbazi.ps1"
echo Kurulum sihirbazi indiriliyor...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/ufukzkn/Fluke-Reporter-Dagitim/main/Kurulum_Sihirbazi.ps1' -OutFile $env:SIHIRBAZ"
if errorlevel 1 (
  echo.
  echo Sihirbaz indirilemedi: internet ya da GitHub erisimi olmayabilir.
  echo Internet baglantisini kontrol edip yeniden deneyin.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%SIHIRBAZ%" -Kaynak "%~dp0." %*
if errorlevel 1 (
  echo.
  echo Kurulum tamamlanamadi; yukaridaki mesaja bakin.
)
pause
