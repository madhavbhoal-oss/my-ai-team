@echo off
cd /d "%~dp0"
py bot.py
if errorlevel 9009 echo Python is not installed. Get it from https://www.python.org/downloads/
pause
