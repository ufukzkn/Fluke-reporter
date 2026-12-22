@echo off
rem ThermalReporter kurulumu: ayrintilar Kur.ps1 icinde. Yeniden calistirmak guvenlidir.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Kur.ps1" %*
if errorlevel 1 (echo. & echo Kurulum tamamlanamadi; yukaridaki hataya bakin.)
pause
