@echo off
rem Bir arsiv klasorunu (fabrika, alan ya da pano) bu dosyanin uzerine surukleyip birakin.
rem Rapor ciktilar\<konum adi>\ klasorune yazilir (or. "Uretim 4 - Pres ve Kurutmalar Bolgesi - OCT-07005").
if "%~1"=="" (echo Kullanim: klasoru Rapor.cmd uzerine surukleyin & pause & exit /b)
chcp 65001 >nul
"%~dp0.venv-ml\Scripts\python.exe" -X utf8 "%~dp0fluke_rapor.py" "%~1" --ensemble
set /p SON=<"%~dp0ciktilar\_son_rapor.txt"
if exist "%SON%" start "" "%SON%"
pause
