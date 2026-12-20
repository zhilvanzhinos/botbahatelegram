@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "task=bot.py"
if /i "%~1"=="test" set "task=-m unittest -v"
if /i "%~1"=="telegram" set "task=telegram_bot.py"
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto interpreter
echo Install Python 3.10 or newer with PATH enabled, then reopen CMD.
exit /b 2
:launcher
py -3 -X utf8 %task%
exit /b %errorlevel%
:interpreter
python -X utf8 %task%
exit /b %errorlevel%
