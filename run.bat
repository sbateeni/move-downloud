@echo off
chcp 65001 >nul 2>&1
title QFilm Downloader

echo ==========================================
echo        QFilm Downloader - Launch
echo ==========================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Python is not installed or not in PATH.
    echo     Download from: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/2] Checking libraries...
pip show requests >nul 2>&1
if %errorlevel% neq 0 (
    echo     Installing requests...
    pip install requests
)

pip show beautifulsoup4 >nul 2>&1
if %errorlevel% neq 0 (
    echo     Installing beautifulsoup4...
    pip install beautifulsoup4
)

echo [2/2] Starting...
echo.
echo ==========================================
echo.

python run.py %*

echo.
echo ==========================================
pause
