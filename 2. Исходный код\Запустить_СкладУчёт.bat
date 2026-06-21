@echo off
rem Launch SkladUchet desktop app
cd /d "%~dp0"

rem Try the py launcher first, then fall back to python
py main.py
if %errorlevel%==0 goto :eof

python main.py
if %errorlevel%==0 goto :eof

echo.
echo Could not start the app. Make sure Python is installed.
echo Open this folder in a terminal and run:  python main.py
pause
