@echo off
title TrafficGen Autostart Installer
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "TARGET=%~dp0start.bat"
set "LNK=%STARTUP%\TrafficGen.lnk"
powershell -NoProfile -Command "$ws=New-Object -ComObject WScript.Shell; $sc=$ws.CreateShortcut('%LNK%'); $sc.TargetPath='%TARGET%'; $sc.WorkingDirectory='%~dp0'; $sc.WindowStyle=7; $sc.Save()"
echo.
echo Autostart install ho gaya! Ab har boot par TrafficGen khud chalega
echo (minimized window me). Traffic schedule window (09:00-23:00) me
echo khud traffic bhejega, proxies har 10 min portal se refresh honge.
echo.
echo Hatana ho to: Startup folder se TrafficGen.lnk delete kar dein.
pause
