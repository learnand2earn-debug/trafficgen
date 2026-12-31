@echo off
title TrafficGen Setup
cd /d "%~dp0\TrafficGen"
echo [1/4] Python virtual environment bana rahe hain...
python -m venv venv
echo [2/4] Dependencies install ho rahe hain...
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\pip install -r requirements.txt
echo [3/4] Playwright Chromium install ho raha hai...
venv\Scripts\python.exe -m playwright install chromium
echo [4/4] Data folder bana rahe hain...
if not exist data mkdir data
echo.
echo Setup COMPLETE! Ab start.bat chalayein (ya install-autostart.bat).
pause
