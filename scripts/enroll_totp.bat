@echo off
setlocal
if "%~1"=="" (
  echo Kullanim: enroll_totp.bat USER_ID
  exit /b 1
)
set "USER_ID=%~1"
set "ROOT=%~dp0.." 
pushd "%ROOT%"

call "venv\Scripts\activate.bat"
python -u "src\otp_totp.py" --enroll --user %USER_ID% --issuer BankVoiceAuth --label %USER_ID%
start "" "%CD%\data\otp\user-%USER_ID%.png"

popd
endlocal
