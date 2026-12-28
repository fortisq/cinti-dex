@echo off
cd /d "%~dp0server"
echo Starting Cinti DEX on http://127.0.0.1:8765 ...
python app.py
pause
