@echo off
rem Fluke Reporter kurulum sihirbazi: programi bu bilgisayarin kendi diskine kurar (ortak klasorden cift tiklanabilir).
rem Yeniden calistirmak guvenlidir: var olan kurulumu gunceller, hicbir seyi silmez.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Kurulum_Sihirbazi.ps1" %*
if errorlevel 1 (echo. & echo Kurulum tamamlanamadi; yukaridaki mesaja bakin.)
pause
