@echo off
REM MIXONTOOL - Windows launcher (double-click or run from cmd)
chcp 65001 >nul
title MIXONTOOL
cd /d "%~dp0"
if not exist "mixontoolfiles" mkdir "mixontoolfiles"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 mixontool.py
    goto :end
)
where python >nul 2>nul
if %errorlevel%==0 (
    python mixontool.py
    goto :end
)

echo.
echo [!] Python 3.10+ was not found.
echo     Install it from https://www.python.org/downloads/
echo     and tick "Add Python to PATH" during setup.
echo.
pause

:end
