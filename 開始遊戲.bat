@echo off
cd /d "%~dp0"
python play_karuta.py
if errorlevel 1 pause
