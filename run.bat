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

echo [2/2] Ready!
echo.
echo ==========================================
echo.
echo   [1] Movies (QFilm)
echo   [2] Series (VioLa / TopCinema)
echo.
echo ==========================================
echo.

set /p choice="  Choose (1 or 2): "

if "%choice%"=="1" (
    python movies\run.py %*
) else if "%choice%"=="2" (
    python -m series.main %*
) else (
    echo   Invalid choice
    python movies\run.py %*
)

echo.
echo ==========================================
pause
