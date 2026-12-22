@echo off
rem Programin eski adi: eski kurulumlarin Windows Uygulamalar kaydi bu dosyayi calistirir. Asil dosya: ThermalReporter_Kaldir.cmd
call "%~dp0ThermalReporter_Kaldir.cmd" %*
exit /b %errorlevel%
