@echo off
rem ================================================================
rem  THERMALREPORTER SURUM PAKETI
rem  Programin o anki surumunu (git'e islenmis dosyalar, model dahil)
rem  tek zip yapar: ThermalReporter-<surum>.zip
rem  Kullanim:  Surum_Paketi_Olustur.cmd [hedef klasor]
rem  Hedef verilmezse programin "dist" klasorune yazilir.
rem  Zipin icinde yalniz ThermalReporter_Kurulum.cmd ve yaninda ThermalReporter klasoru vardir. Cmd
rem  programi cikarildigi klasorde kurar; dosyalari GitHub'dan almaz (PAKET.txt isareti); git varsa depo acikken Guncelle calisir. Python paketleri kurulumda internetten iner.
rem  Yalniz programin calismasi icin gerekenler girer: cekim, etiket, test, not, ayar, cikti ve islenmemis degisiklik girmez.
rem  Asagidaki liste tests\test_kurulum.py ile denetlenir.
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

echo [2/3] Zip olusturuluyor (~45 MB, 5-20 sn)
if not exist "%HEDEF%" mkdir "%HEDEF%" || (echo HATA: hedef klasor acilamadi: %HEDEF% & pause & exit /b 1)
set LISTE=":(glob)*.py" ":(glob)*.cmd" ":(glob)*.ps1" ":(exclude)Etiketle.cmd" SURUM YENILIKLER.md README.md requirements.txt assets config models
set LISTE=%LISTE% tools/is2_temp.py tools/temp_model.json tools/sample_report.py tools/eval_unmasked.py tools/build_dataset.py tools/build_v2.py tools/class_map.py
set LISTE=%LISTE% tools/sistem_duzenle.py tools/surecler.py tools/Surecleri_Goster.cmd tools/Toplu_Uretimi_Durdur.cmd tools/Kalan_Edge_Kapat.cmd
if exist "%ZIP%" del "%ZIP%"
set "GECICI=%TEMP%\tr_paket_%RANDOM%%RANDOM%"
mkdir "%GECICI%"
git cat-file --filters HEAD:ThermalReporter_Kurulum.cmd > "%GECICI%\ThermalReporter_Kurulum.cmd"
git archive --format=zip --prefix= "--add-file=%GECICI%\ThermalReporter_Kurulum.cmd" --prefix=ThermalReporter/ "--add-virtual-file=ThermalReporter/PAKET.txt:%SURUM% (%KAYIT%)" -o "%ZIP%" HEAD -- %LISTE% || (echo HATA: zip olusturulamadi. & pause & exit /b 1)
del "%GECICI%\ThermalReporter_Kurulum.cmd"
rmdir "%GECICI%"

echo [3/3] Denetim (aninda)
for %%z in ("%ZIP%") do echo        %%~nxz - %%~zz bayt
echo        Kurulum: zipi programin duracagi yere cikarin, ThermalReporter_Kurulum.cmd dosyasina cift tiklayin
echo.
echo Bitti: %ZIP%
if "%~1"=="" pause
