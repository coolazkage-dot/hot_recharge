@echo off
setlocal enabledelayedexpansion

set "ROOT_DIR=%~dp0"
if "%APP_IDENTIFIER%"=="" (
    set "APP_ID=HOT-123456789-1.0"
) else (
    set "APP_ID=%APP_IDENTIFIER%"
)
if not "%APP_ID:~0,4%"=="HOT-" (
    set "APP_ID=HOT-%APP_ID%-1.0"
)
set "VITE_APP_IDENTIFIER=%APP_ID%"

echo ============================================================
echo  Building HOT Recharge Web, Mobile ^& Android APK (%APP_ID%)
if not "%VITE_API_BASE_URL%"=="" echo  Mobile API Base URL: %VITE_API_BASE_URL%
echo ============================================================

pushd "%ROOT_DIR%frontend"
call npm.cmd install || exit /b 1
call npm.cmd run lint || exit /b 1
call npm.cmd run build || exit /b 1
call npm.cmd run build -- --mode mobile || exit /b 1
call npx.cmd cap sync android || exit /b 1
popd

if not exist "%ROOT_DIR%binaries" mkdir "%ROOT_DIR%binaries"
pushd "%ROOT_DIR%frontend\android"
call gradlew.bat assembleDebug || exit /b 1
popd

set "APK_SRC=%ROOT_DIR%frontend\android\app\build\outputs\apk\debug\app-debug.apk"
set "APK_DST=%ROOT_DIR%binaries\%APP_ID%.apk"
if exist "%APK_SRC%" (
    copy /Y "%APK_SRC%" "%APK_DST%" >nul
    echo APK copied to %APK_DST%
) else (
    echo ERROR: APK not found at %APK_SRC%
    exit /b 1
)
