@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -B import\translation_packs.py
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
