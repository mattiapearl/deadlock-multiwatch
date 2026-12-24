@echo off
rem Starts Deadlock with the second view. Drop a replay (.dem) on this file to start with it. More: README.md
set PY=python
where py >nul 2>&1 && set PY=py -3
%PY% -B "%~dp0play.py" %*
if errorlevel 1 pause
