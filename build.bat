@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   Defrostr - Production Build Script
echo ===================================================

REM 0. Ensure existing processes are closed
REM    Set DEFROSTR_KEEP_RUNNING=1 to build without stopping a running (older) installed instance.
if /I not "%DEFROSTR_KEEP_RUNNING%"=="1" (
    taskkill /F /IM Defrostr.exe 2>nul
    taskkill /F /IM Defrostr-server.exe 2>nul
    taskkill /F /IM MammouthDefroster9000.exe 2>nul
    taskkill /F /IM MammouthDefroster9000-server.exe 2>nul
) else (
    echo DEFROSTR_KEEP_RUNNING=1: leaving running Defrostr instances untouched.
)

REM 1. Clean previous build artifacts
if exist "build" rd /s /q "build"
if exist "dist" rd /s /q "dist"

REM 2. Ensure virtualenv or system python is available
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

REM 3. Build standalone GUI & Server executables using spec file
echo Building PyInstaller binaries with dual targets (GUI + Console Server)...
%PYTHON_EXE% -m PyInstaller --noconfirm Defrostr.spec

if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] PyInstaller build failed!
    exit /b %ERRORLEVEL%
)

REM 4. Release hygiene: Ensure NO secrets or personal credentials in bundle
echo Scrubbing bundle configurations and credentials...
if exist "dist\Defrostr\_internal\config.json" (
    del /f /q "dist\Defrostr\_internal\config.json"
)
if exist "dist\Defrostr\_internal\mcpserv\config.json" (
    del /f /q "dist\Defrostr\_internal\mcpserv\config.json"
)
if exist "dist\Defrostr\credentials.json" del /f /q "dist\Defrostr\credentials.json"
if exist "dist\Defrostr\gdrive_token.json" del /f /q "dist\Defrostr\gdrive_token.json"
if exist "dist\Defrostr\service_account.json" del /f /q "dist\Defrostr\service_account.json"
if exist "dist\Defrostr\storage_state.json" del /f /q "dist\Defrostr\storage_state.json"

REM Copy sanitized configs and examples
if not exist "dist\Defrostr\assets" mkdir "dist\Defrostr\assets"
xcopy "assets" "dist\Defrostr\assets" /E /I /Y >nul
copy "config.example.json" "dist\Defrostr\config.json" /Y
copy "config.example.json" "dist\Defrostr\config.example.json" /Y
copy "hosts.example.json" "dist\Defrostr\hosts.example.json" /Y
if exist "credentials.example.json" copy "credentials.example.json" "dist\Defrostr\credentials.example.json" /Y
copy "start_server.bat" "dist\Defrostr\start_server.bat" /Y
copy "start_gui.bat" "dist\Defrostr\start_gui.bat" /Y
if exist "stop_server.bat" copy "stop_server.bat" "dist\Defrostr\stop_server.bat" /Y
if exist "start_server.ps1" copy "start_server.ps1" "dist\Defrostr\start_server.ps1" /Y
copy "SECURITY.md" "dist\Defrostr\SECURITY.md" /Y
copy "CHANGELOG.md" "dist\Defrostr\CHANGELOG.md" /Y
copy "README.md" "dist\Defrostr\README.md" /Y
if exist "RELEASE_NOTES.md" copy "RELEASE_NOTES.md" "dist\Defrostr\" /Y
if exist "LICENSE" copy "LICENSE" "dist\Defrostr\LICENSE" /Y
copy "install.ps1" "dist\Defrostr\" /Y
if exist "cloudflared.exe" copy "cloudflared.exe" "dist\Defrostr\" /Y

echo ===================================================
echo   Packaging release ZIP: Defrostr-v0.9.9-beta-windows-x64.zip
echo ===================================================
powershell -Command "Compress-Archive -Path 'dist\Defrostr\*' -DestinationPath '..\Defrostr-v0.9.9-beta-windows-x64.zip' -Force"
%PYTHON_EXE% -c "import hashlib; h = hashlib.sha256(open('..\Defrostr-v0.9.9-beta-windows-x64.zip', 'rb').read()).hexdigest().lower(); open('..\Defrostr-v0.9.9-beta-windows-x64.zip.sha256', 'w').write(h + '\n')"

echo ===================================================
echo   Syncing to unpacked test directory: ..\Defrostr-v0.9.9-beta
echo ===================================================
if not exist "..\Defrostr-v0.9.9-beta" mkdir "..\Defrostr-v0.9.9-beta"
robocopy "dist\Defrostr" "..\Defrostr-v0.9.9-beta" /E /NP /NFL /NDL /R:0 /W:0 /XF config.json oauth.db tasks.db memory.db hosts.json credentials.json /XD data workspace

if not exist "..\releases" mkdir "..\releases"
copy "..\Defrostr-v0.9.9-beta-windows-x64.zip" "..\releases\" /Y
copy "..\Defrostr-v0.9.9-beta-windows-x64.zip.sha256" "..\releases\" /Y

echo ===================================================
echo   Build completed successfully! Output: dist\Defrostr
echo ===================================================
