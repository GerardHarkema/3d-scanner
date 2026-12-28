@echo off
rem Start de app. Maakt zo nodig eerst .venv aan en installeert de pakketten.
rem Opties gaan door naar app.py, bijvoorbeeld: start.bat --poort 8800
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"

"%PYTHON%" -m pip --version >nul 2>&1
if %errorlevel%==0 goto pakketten

for %%p in ("py -3.13" "py -3.14" "py -3.12" "py -3.11" "py -3.10" "python") do (
    set "BASIS=%%~p"
    call %%~p -c "import sys; sys.exit(sys.version_info[:2] not in [(3, n) for n in range(10, 15)])" >nul 2>&1
    if not errorlevel 1 goto omgeving
)
echo Python 3.10 to 3.14 was not found. Install it from https://www.python.org/downloads/windows/ and try again.
goto fout

:omgeving
echo Creating the Python environment (.venv)...
rem een kapotte omgeving helemaal opnieuw maken
set "SCHOON="
"%PYTHON%" -c "" >nul 2>&1
if not %errorlevel%==0 set "SCHOON=--clear"
call %BASIS% -m venv %SCHOON% .venv
if not %errorlevel%==0 goto fout

:pakketten
rem .venv\requirements.txt is een kopie van de lijst die het laatst is geinstalleerd
"%PYTHON%" -c "import filecmp, sys; sys.exit(not filecmp.cmp('workspace/requirements.txt', '.venv/requirements.txt', False))" >nul 2>&1
if %errorlevel%==0 goto app
echo Installing the packages. The first time this can take a few minutes...
"%PYTHON%" -m pip install -r workspace\requirements.txt
if not %errorlevel%==0 (
    echo Installing failed. Check the internet connection and try again.
    goto fout
)
copy /y workspace\requirements.txt .venv\requirements.txt >nul

:app
"%PYTHON%" workspace\app.py %*
if %errorlevel%==0 exit /b 0

:fout
pause
exit /b 1
