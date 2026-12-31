@echo off
title TrafficGen — Autonomous Traffic Engine
cd /d "%~dp0\TrafficGen"
:loop
venv\Scripts\python.exe app.py
echo [watchdog] server exited — 15 seconds me dobara start ho raha hai...
timeout /t 15 /nobreak >nul
goto loop
