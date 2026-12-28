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
set "KAYNAK=%~dp0."
if exist "%SIHIRBAZ%" goto calistir
rem Zip paketi: bu dosyanin yaninda, icinde PAKET.txt olan ThermalReporter klasoru
if exist "%~dp0ThermalReporter\PAKET.txt" set "SIHIRBAZ=%~dp0ThermalReporter\ThermalReporter_Kurulum.ps1"
if exist "%~dp0ThermalReporter\PAKET.txt" set "KAYNAK=%~dp0ThermalReporter"
if exist "%SIHIRBAZ%" goto calistir
rem Zip acilmadan, icinden calistirildiysa Windows yalniz bu dosyayi gecici klasore cikarir
echo "%~dp0" | findstr /i /c:".zip" >nul && goto zipten
set "SIHIRBAZ=%TEMP%\ThermalReporter_Kurulum.ps1"
echo Kurulum sihirbazi indiriliyor...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; foreach ($d in 'Fluke-reporter','ThermalReporter') { try { Invoke-WebRequest -UseBasicParsing ('https://raw.githubusercontent.com/ufukzkn/' + $d + '/main/ThermalReporter_Kurulum.ps1') -OutFile $env:SIHIRBAZ -ErrorAction Stop; exit 0 } catch { } }; exit 1"
if errorlevel 1 (
  echo.
  echo Sihirbaz indirilemedi: internet ya da GitHub erisimi olmayabilir.
  echo Internet baglantisini kontrol edip yeniden deneyin.
  pause
  exit /b 1
)
:calistir
powershell -NoProfile -ExecutionPolicy Bypass -File "%SIHIRBAZ%" -Kaynak "%KAYNAK%" %*
if errorlevel 1 (echo. & echo Kurulum tamamlanamadi; yukaridaki mesaja bakin.)
pause
exit /b
:zipten
echo Bu dosya zipin icinden acilmis; kurulum buradan yapilamaz.
echo Zipe sag tiklayip "Tumunu ayikla" deyin, sonra cikan klasordeki ThermalReporter_Kurulum.cmd dosyasini calistirin.
pause
exit /b 1
