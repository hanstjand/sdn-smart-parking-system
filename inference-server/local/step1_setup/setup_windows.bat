@echo off
REM One-time setup on each computer: conda env "parksmart" (Python 3.11) with PyTorch (CUDA), YOLO, FastAPI, Firebase.
REM Uses Miniconda/Anaconda if installed, otherwise a plain Python venv in this folder.
cd /d "%~dp0..\app"
call :main
echo.
echo ===== done. Scroll up to check; the last lines should say CUDA GPU: True =====
pause
exit /b

:main
echo started %date% %time%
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
  echo Using conda at %CONDA_ROOT%
  call "%CONDA_ROOT%\Scripts\activate.bat"
  call conda env list | findstr /b /c:"parksmart " >nul || call conda create -y -n parksmart -c conda-forge --override-channels python=3.11
  call conda activate parksmart
) else (
  echo No conda found: using a Python venv in this folder
  python -m venv .venv || (echo Python not found. Install Miniconda or Python 3.11 first. & exit /b 1)
  call .venv\Scripts\activate.bat
)
python -m pip install --upgrade pip
REM PyTorch with CUDA, matched to the GPU: RTX 50-series (compute capability 10+) needs CUDA 13, older cards CUDA 12.6.
set "TORCH_CUDA=cu126"
set "GPU_CC="
for /f "tokens=1 delims=." %%c in ('nvidia-smi --query-gpu=compute_cap --format=csv^,noheader 2^>nul') do if not defined GPU_CC set "GPU_CC=%%c"
if defined GPU_CC if %GPU_CC% GEQ 10 set "TORCH_CUDA=cu130"
echo GPU compute capability major: %GPU_CC%  -^> PyTorch build %TORCH_CUDA%
python -c "import torch,sys; sys.exit(0 if torch.version.cuda and torch.version.cuda.replace('.','').startswith('%TORCH_CUDA:~2%'[:2]) else 1)" >nul 2>&1
if errorlevel 1 (
  pip uninstall -y torch torchvision >nul 2>&1
  pip install torch torchvision --index-url https://download.pytorch.org/whl/%TORCH_CUDA%
) else (
  echo PyTorch already matches %TORCH_CUDA%
)
pip install ultralytics fastapi uvicorn firebase-admin opencv-python-headless
python -c "import torch; ok=torch.cuda.is_available(); print('CUDA GPU:', ok, torch.cuda.get_device_name(0) if ok else ''); ok and print('GPU test:', (torch.ones(2, device='cuda') * 2).sum().item() == 4)"
echo finished %date% %time%
exit /b
