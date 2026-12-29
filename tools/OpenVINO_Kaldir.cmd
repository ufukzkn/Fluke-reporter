@echo off
rem Intel ekran karti destegini kaldirir: OpenVINO paketi ve derleme onbellegi. Program islemciyle calismayi surdurur.
chcp 65001 >nul
pushd "%~dp0.."
echo [1/2] OpenVINO paketi kaldiriliyor...
".venv-ml\Scripts\python.exe" -m pip uninstall -y openvino openvino-telemetry
echo [2/2] Derleme onbellegi siliniyor...
if exist "ciktilar\_openvino" rmdir /s /q "ciktilar\_openvino"
if exist "%LOCALAPPDATA%\FlukeReporter\openvino_olcum" rmdir /s /q "%LOCALAPPDATA%\FlukeReporter\openvino_olcum"
echo Bitti.
pause
