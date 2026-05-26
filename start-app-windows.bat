@echo off
setlocal EnableExtensions

title Meeting Minutes - Setup and Start
pushd "%~dp0"
set "VENV_PY=backend\.venv\Scripts\python.exe"

echo.
echo ==========================================
echo   Meeting Minutes System - Windows Start
echo ==========================================
echo.

where npm.cmd >nul 2>nul
if errorlevel 1 (
  echo [ERROR] npm.cmd was not found.
  echo Install Node.js LTS from https://nodejs.org/
  echo.
  pause
  exit /b 1
)

if not exist "backend\.env" (
  echo Creating backend\.env from backend\.env.example
  copy "backend\.env.example" "backend\.env" >nul
)

if not exist "%VENV_PY%" (
  call :find_python
  if not defined PYTHON_EXE (
    echo [ERROR] Python was not found.
    echo Install Python 3.11+ and make sure python.exe is available.
    echo.
    pause
    exit /b 1
  )
  echo Creating backend Python virtual environment...
  "%PYTHON_EXE%" %PYTHON_ARGS% -m venv "backend\.venv"
  if errorlevel 1 goto :fail
)

if not exist "backend\.venv\.deps-installed" (
  echo Installing backend dependencies...
  "%VENV_PY%" -m pip install --upgrade pip
  if errorlevel 1 goto :fail
  "%VENV_PY%" -m pip install -r "backend\requirements.txt"
  if errorlevel 1 goto :fail
  echo installed>"backend\.venv\.deps-installed"
)

if not exist "frontend\node_modules" (
  echo Installing frontend dependencies...
  pushd "frontend"
  call npm.cmd install
  if errorlevel 1 (
    popd
    goto :fail
  )
  popd
)

if /I "%~1"=="--check" (
  echo.
  echo Setup check passed.
  popd
  exit /b 0
)

call :is_port_open 8000
if errorlevel 1 (
  echo Starting FastAPI backend on http://127.0.0.1:8000
  start "Meeting Minutes Backend" cmd /k "cd /d ""%~dp0backend"" && "".venv\Scripts\python.exe"" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
) else (
  echo Backend already appears to be running on port 8000.
)

call :is_port_open 3000
if errorlevel 1 (
  echo Starting Next.js frontend on http://127.0.0.1:3000
  start "Meeting Minutes Frontend" cmd /k "cd /d ""%~dp0frontend"" && npm.cmd run dev -- --hostname 127.0.0.1 --port 3000"
) else (
  echo Frontend already appears to be running on port 3000.
)

echo.
echo Opening the app...
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:3000"

echo.
echo Done. Keep the Backend and Frontend command windows open while using the app.
echo Close those two windows to stop the application.
echo.
pause
popd
exit /b 0

:find_python
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
  set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  set "PYTHON_ARGS="
  exit /b 0
)
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  set "PYTHON_ARGS="
  exit /b 0
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
  if exist "%%~fD\python.exe" (
    set "PYTHON_EXE=%%~fD\python.exe"
    set "PYTHON_ARGS="
    exit /b 0
  )
)
where python.exe >nul 2>nul
if not errorlevel 1 (
  set "PYTHON_EXE=python.exe"
  set "PYTHON_ARGS="
  exit /b 0
)
where py.exe >nul 2>nul
if not errorlevel 1 (
  set "PYTHON_EXE=py.exe"
  set "PYTHON_ARGS=-3"
  exit /b 0
)
exit /b 1

:is_port_open
netstat -ano | findstr /R /C:":%~1 .*LISTENING" >nul
exit /b %errorlevel%

:fail
echo.
echo [ERROR] Setup or startup failed. Read the message above, then try again.
echo.
pause
popd
exit /b 1
