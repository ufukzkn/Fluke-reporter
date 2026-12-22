@echo off
rem ================================================================
rem  THERMALREPORTER KALDIRMA
rem  Programi bu bilgisayardan kaldirir (Windows Ayarlar > Uygulamalar
rem  da bunu calistirir). Ortak klasordeki termal kayitlar ve raporlar
rem  SILINMEZ. Once sorar; ayarlari ve analiz onbellegini saklamayi
rem  secebilirsiniz.
rem ================================================================
chcp 65001 >nul
rem Kaldirma klasorun disindan calisir (klasor silinirken bu dosya da silinir)
copy /y "%~dp0ThermalReporter_Kaldir.ps1" "%TEMP%\ThermalReporter_Kaldir.ps1" >nul || (echo Kaldirma dosyasi bulunamadi: %~dp0ThermalReporter_Kaldir.ps1 & pause & exit /b 1)
start "ThermalReporter kaldirma" powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\ThermalReporter_Kaldir.ps1" -Hedef "%~dp0."
exit /b 0
