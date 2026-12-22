@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import panda3d, numpy" >nul 2>nul
if errorlevel 1 (
    echo Installing what the game needs. This happens only once.
    %PY% -m pip install "panda3d>=1.10.15" numpy
)
%PY% launcher.py
if errorlevel 1 pause
