@echo off
rem ================================================================
rem  THERMALREPORTER SURUM PAKETI
rem  Programin o anki surumunu (git'e islenmis dosyalar, model dahil)
rem  tek zip yapar: ThermalReporter-<surum>.zip
rem  Kullanim:  Surum_Paketi_Olustur.cmd [hedef klasor]
rem  Hedef verilmezse programin "dist" klasorune yazilir.
rem  Zipin icinde ThermalReporter-<surum>\ThermalReporter_Kurulum.cmd
rem  kurulumu baslatir; GitHub kullanmaz (PAKET.txt isareti). Saha verisi, ayarlar, ciktilar ve islenmemis
rem  degisiklikler pakete girmez.
rem ================================================================
setlocal
cd /d "%~dp0.."
where git >nul 2>nul || (echo HATA: git bulunamadi. & pause & exit /b 1)
for /f "usebackq tokens=* delims= " %%s in ("SURUM") do set "SURUM=%%s"
set "SURUM=%SURUM: =%"
for /f "tokens=*" %%b in ('git rev-parse --abbrev-ref HEAD') do set "DAL=%%b"
for /f "tokens=*" %%c in ('git log -1 --format^=%%h') do set "KAYIT=%%c"
set "HEDEF=%~1"
if "%HEDEF%"=="" set "HEDEF=%CD%\dist"
set "ZIP=%HEDEF%\ThermalReporter-%SURUM%.zip"

echo.
echo [1/3] Surum bilgisi (aninda)
echo        surum %SURUM% - dal %DAL% - kayit %KAYIT%
if /i not "%DAL%"=="main" echo        UYARI: kararli dal (main) degil; sahaya main'den paket yapin.
git status --porcelain --untracked-files=no | findstr /r "." >nul && echo        UYARI: islenmemis degisiklikler var; pakete girmez (son kayit kullanilir).

echo [2/3] Zip olusturuluyor (~30 MB, 5-20 sn)
if not exist "%HEDEF%" mkdir "%HEDEF%" || (echo HATA: hedef klasor acilamadi: %HEDEF% & pause & exit /b 1)
git archive --format=zip --prefix=ThermalReporter-%SURUM%/ "--add-virtual-file=ThermalReporter-%SURUM%/PAKET.txt:%SURUM% (%KAYIT%)" -o "%ZIP%" HEAD || (echo HATA: zip olusturulamadi. & pause & exit /b 1)

echo [3/3] Denetim (aninda)
for %%z in ("%ZIP%") do echo        %%~nxz - %%~zz bayt
echo        Kurulum: zipi acin, ThermalReporter-%SURUM%\ThermalReporter_Kurulum.cmd
echo.
echo Bitti: %ZIP%
if "%~1"=="" pause
