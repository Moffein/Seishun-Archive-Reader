@echo off
setlocal
pushd "%~dp0.."
".venv\Scripts\python.exe" -B import\excel_replacement.py %*
set "result=%errorlevel%"
popd
exit /b %result%
