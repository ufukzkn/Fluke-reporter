@echo off
rem ================================================================
rem  THERMALREPORTER KURULUM / GUNCELLEME
rem  Cift tiklayin. Program bu bilgisayarin kendi diskine kurulur;
rem  kuruluysa guncellenir. Hicbir seyi silmez: ayarlariniz ve
rem  raporlariniz korunur. Bu dosya ortak klasorde tek basina durabilir:
rem  yaninda sihirbaz (ThermalReporter_Kurulum.ps1) yoksa en guncelini
rem  GitHub'dan indirir. Bu dosyanin kendisinin guncellenmesi gerekmez.
rem ================================================================
chcp 65001 >nul
set "SIHIRBAZ=%~dp0ThermalReporter_Kurulum.ps1"
if exist "%SIHIRBAZ%" goto calistir
set "SIHIRBAZ=%TEMP%\ThermalReporter_Kurulum.ps1"
echo Kurulum sihirbazi indiriliyor...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; foreach ($d in 'Fluke-reporter','ThermalReporter') { try { Invoke-WebRequest -UseBasicParsing ('https://raw.githubusercontent.com/ufukzkn/' + $d + '/main/ThermalReporter_Kurulum.ps1') -OutFile $env:SIHIRBAZ -ErrorAction Stop; exit 0 } catch { } }; exit 1"
if errorlevel 1 (
  echo.
  echo Sihirbaz indirilemedi: internet ya da GitHub erisimi olmayabilir.
  echo Zip icinden actiysaniz once zipe sag tiklayip "Tumunu ayikla" deyin, sonra cikan klasordeki bu dosyayi calistirin.
  echo Degilse internet baglantisini kontrol edip yeniden deneyin.
  pause
  exit /b 1
)
:calistir
powershell -NoProfile -ExecutionPolicy Bypass -File "%SIHIRBAZ%" -Kaynak "%~dp0." %*
if errorlevel 1 (echo. & echo Kurulum tamamlanamadi; yukaridaki mesaja bakin.)
pause
