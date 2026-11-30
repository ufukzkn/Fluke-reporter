@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>nul
if errorlevel 1 goto python_fallback
py -3 -m venv .venv
if not errorlevel 1 goto install
:python_fallback
python -m venv .venv
if errorlevel 1 goto fail
:install
".venv\Scripts\python.exe" -c "import PIL, openpyxl, reportlab, cv2" >nul 2>nul
if not errorlevel 1 goto run
echo Installing required Python packages...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
:run
".venv\Scripts\python.exe" -X utf8 termal_pilot.py %*
if errorlevel 1 goto fail
echo.
pause
popd
exit /b 0
:fail
echo.
echo The pilot could not finish. See the error above.
pause
popd
exit /b 1
