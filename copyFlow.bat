@echo off
cd /d "%~dp0"
title copyFlow
".venv\Scripts\python.exe" -m copyflow %*
if errorlevel 1 pause
