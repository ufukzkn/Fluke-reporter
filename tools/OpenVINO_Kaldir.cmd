@echo off
rem OpenVINO denemesini tamamen siler: paketi ve donusturulen modeli. Programin kendisine dokunmaz.
chcp 65001 >nul
cd /d "%~dp0.."
echo [1/2] OpenVINO paketi kaldiriliyor...
".venv-ml\Scripts\python.exe" -m pip uninstall -y openvino openvino-telemetry
echo [2/2] Donusturulen model siliniyor: %LOCALAPPDATA%\FlukeReporter\openvino_olcum
if exist "%LOCALAPPDATA%\FlukeReporter\openvino_olcum" rmdir /s /q "%LOCALAPPDATA%\FlukeReporter\openvino_olcum"
echo Bitti.
pause
