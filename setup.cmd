@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call run.cmd test
if errorlevel 1 exit /b 1
echo Ready. Type run.cmd to start the offline demo.
exit /b 0
