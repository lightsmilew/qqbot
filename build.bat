@echo off
chcp 65001 >nul
echo QQ Bot Package Script
echo ================================================

echo.
echo Checking Python environment...
python --version
if errorlevel 1 (
    echo ERROR: Python not installed or not in PATH
    pause
    exit /b 1
)

echo.
echo Starting package process...
python build.py

echo.
echo Package completed!
echo Output directory: dist\
echo.
echo Press any key to exit...
pause >nul
