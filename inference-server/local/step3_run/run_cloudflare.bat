@echo off
setlocal EnableDelayedExpansion
title ParkSmart inference (Cloudflare tunnel: use if the VM cannot reach this computer directly)
REM Cloudflare tunnel: use if the VM cannot reach this computer directly. Double-click to start. The servers for THIS computer are read from servers.txt
REM (asked once on the first run, e.g.  1   or   2 3  ). Delete servers.txt to choose again.
cd /d "%~dp0..\app"
REM ---- find Miniconda / Anaconda ----
set "CONDA_ROOT="
for %%D in ("%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%LOCALAPPDATA%\miniconda3" "%LOCALAPPDATA%\anaconda3" "C:\ProgramData\miniconda3" "C:\ProgramData\Anaconda3" "C:\miniconda3" "C:\Anaconda3") do (
  if not defined CONDA_ROOT if exist "%%~D\Scripts\activate.bat" set "CONDA_ROOT=%%~D"
)
if not defined CONDA_ROOT (
  for /f "delims=" %%C in ('where conda 2^>nul') do if not defined CONDA_ROOT (
    for %%P in ("%%~dpC..") do if exist "%%~fP\Scripts\activate.bat" set "CONDA_ROOT=%%~fP"
  )
)
if defined CONDA_ROOT (
  call "%CONDA_ROOT%\Scripts\activate.bat"
  call conda activate parksmart || (echo conda env "parksmart" missing: run setup_windows.bat first & pause & exit /b 1)
) else (
  if not exist .venv\Scripts\activate.bat (echo Run setup_windows.bat first & pause & exit /b 1)
  call .venv\Scripts\activate.bat
)
if not exist servers.txt (
  set /p SRV=First run on this computer - which servers does it run? e.g. 1  or  2 3  : 
  > servers.txt echo !SRV!
)
set /p SRV=<servers.txt
echo Servers on this computer: !SRV!   (to change: delete servers.txt)
python local_inference.py !SRV! --mode cloudflare
echo.
echo Stopped. Press a key to close.
pause >nul
