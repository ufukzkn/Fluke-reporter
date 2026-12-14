@echo off
rem Fluke Reporter kurulumu: .venv-ml ortamini olusturur, paketleri kurar, masaustune kisayol koyar.
rem Ekran karti (NVIDIA) varsa torch CUDA surumu, yoksa islemci surumu kurulur. Yeniden calistirmak guvenlidir.
chcp 65001 >nul
setlocal
pushd "%~dp0"
if exist ".venv-ml\Scripts\python.exe" goto paket
echo Python ortami olusturuluyor...
where py >nul 2>nul
if errorlevel 1 goto pyyok
py -3 -m venv .venv-ml
if errorlevel 1 goto hata
goto paket
:pyyok
python -m venv .venv-ml
if errorlevel 1 goto pythonyok
:paket
set PY=.venv-ml\Scripts\python.exe
"%PY%" -m pip install --disable-pip-version-check --upgrade pip >nul
where nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo Ekran karti bulunamadi: torch islemci surumu kuruluyor...
  "%PY%" -m pip install --disable-pip-version-check torch torchvision --index-url https://download.pytorch.org/whl/cpu
) else (
  echo NVIDIA ekran karti bulundu: torch CUDA 12.8 surumu kuruluyor...
  "%PY%" -m pip install --disable-pip-version-check torch torchvision --index-url https://download.pytorch.org/whl/cu128
)
if errorlevel 1 goto hata
echo Diger paketler kuruluyor...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto hata
if not exist "models\runs\A_v12_tum\weights\best.pt" echo UYARI: model dosyasi yok (models\runs\A_v12_tum\weights\best.pt). Hizli tarama calisir, tam analiz calismaz.
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; foreach($d in @([Environment]::GetFolderPath('Desktop'), '%~dp0')){ $s=$w.CreateShortcut((Join-Path $d 'Fluke Reporter.lnk')); $s.TargetPath='%~dp0.venv-ml\Scripts\pythonw.exe'; $s.Arguments='-X utf8 arayuz.py'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0assets\fluke_reporter.ico,0'; $s.Save() }"
echo.
echo Kurulum tamam. Masaustundeki "Fluke Reporter" kisayolu ile acin.
echo Arsiv klasoru farkliysa uygulamada Toplu rapor sekmesinden "Degistir..." ile secin.
pause
popd
exit /b 0
:pythonyok
echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.12 kurun ("Add to PATH" isaretli), sonra bu dosyayi yeniden calistirin.
pause
popd
exit /b 1
:hata
echo.
echo Kurulum tamamlanamadi; yukaridaki hataya bakin. Sirket agi pip'i engelliyorsa BT'den pypi.org ve download.pytorch.org erisimi isteyin.
pause
popd
exit /b 1
