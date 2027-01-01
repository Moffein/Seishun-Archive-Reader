@echo off
setlocal
pushd "%~dp0.."
".venv\Scripts\python.exe" -B import\msba.py %*
set "result=%errorlevel%"
popd
exit /b %result%
