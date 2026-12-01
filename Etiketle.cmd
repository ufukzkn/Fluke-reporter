@echo off
rem Label Studio'yu yerelde baslatir. Veritabani: labelstudio_data\ (Git disinda).
rem Gorseller repo kokunden yerel dosya olarak sunulur (prelabels\...).
setlocal
pushd "%~dp0"
if not exist ".venv-ls\Scripts\label-studio.exe" (
  echo Label Studio kurulu degil: .venv-ls bulunamadi.
  pause
  popd
  exit /b 1
)
set LABEL_STUDIO_BASE_DATA_DIR=%~dp0labelstudio_data
set LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
set LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT=%~dp0
set LABEL_STUDIO_DISABLE_SIGNUP_WITHOUT_LINK=false
set SENTRY_DSN=
set FRONTEND_SENTRY_DSN=
".venv-ls\Scripts\label-studio.exe" start --internal-host 127.0.0.1 --port 8080 --no-browser
popd
