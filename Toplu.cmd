@echo off
rem Klasor basina raporlar (arayuzdeki "Toplu rapor" sekmesinin komut satiri karsiligi).
rem   Toplu.cmd                 tum arsiv, hizli tarama
rem   Toplu.cmd --tam           tum arsiv, modelli tam analiz
rem   Toplu.cmd "06-ÜRETİM 4" --tam
rem Arsiv: uygulamada secilen klasor; yoksa depo klasorunun yanindaki "2026 KAYITLARI". Farkliysa: --arsiv "D:\...\2026 KAYITLARI"
chcp 65001 >nul
pushd "%~dp0"
".venv-ml\Scripts\python.exe" -X utf8 toplu_rapor.py %*
pause
popd
