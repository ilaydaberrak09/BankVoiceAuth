@echo off
setlocal
if "%~1"=="" (
  echo Kullanim: transfer_1500_totp.bat USER_ID
  exit /b 1
)
set "USER_ID=%~1"
set "ROOT=%~dp0.."
pushd "%ROOT%"

call "venv\Scripts\activate.bat"
python -u "src\transfer_flow.py" --user %USER_ID% --amount 1500 --otp-provider totp

popd
endlocal
