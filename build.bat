@echo off
cd /d "%~dp0"

if not exist ".venv_build\Scripts\python.exe" (
    echo [0/3] Creating clean .venv_build...
    python -m venv .venv_build
    if errorlevel 1 exit /b 1
)

echo [1/3] Installing requirements and pyinstaller into .venv_build...
".venv_build\Scripts\python.exe" -m pip install --upgrade pip > nul
".venv_build\Scripts\pip.exe" install -r requirements.txt pyinstaller
if errorlevel 1 exit /b 1

echo [2/3] Building SafetyCash with PyInstaller...
if exist "dist\SafetyCash" rmdir /s /q "dist\SafetyCash"
if exist "build\SafetyCash" rmdir /s /q "build\SafetyCash"
".venv_build\Scripts\python.exe" -m PyInstaller --noconfirm SafetyCash.spec
if errorlevel 1 exit /b 1

echo [3/3] Creating SafetyCash_v0.1.0.zip...
if exist "SafetyCash_v0.1.0.zip" del /f /q "SafetyCash_v0.1.0.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\SafetyCash' -DestinationPath 'SafetyCash_v0.1.0.zip' -Force"
if errorlevel 1 exit /b 1

echo Build OK: dist\SafetyCash\SafetyCash.exe and SafetyCash_v0.1.0.zip
