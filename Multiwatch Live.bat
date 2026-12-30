@echo off
rem For live matches, on the main PC: starts Deadlock with the frames for the extra views. More: README.md
if not exist "%~dp0play.py" (
    echo Unpack the whole ZIP file first: right-click it, then "Extract All". Start "Multiwatch Live.bat" from the new folder.
    pause
    exit /b 1
)
set PY=
for %%P in ("py -3" python) do if not defined PY %%~P -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set PY=%%~P
if not defined PY (
    echo Multiwatch needs Python 3.10 or newer. Press a key to open the download page. Install it, then start "Multiwatch Live.bat" again.
    pause >nul
    explorer "https://www.python.org/downloads/"
    exit /b 1
)
%PY% -B "%~dp0live\live.py" %*
if errorlevel 1 pause
