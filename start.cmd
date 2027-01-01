@echo off
setlocal EnableExtensions

cd /d "%~dp0"

echo ==^> Paperly: Initializing environment...

if not exist ".venv\Scripts\python.exe" (
  echo ==^> Creating Python virtual environment...
  where py >nul 2>nul
  if %errorlevel%==0 (
    py -3.12 -m venv .venv
  ) else (
    python -m venv .venv
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

set "PY=.venv\Scripts\python.exe"

if not exist ".env" (
  echo ==^> Creating .env (SQLite local mode)...
  copy /Y ".env.example" ".env" >nul
  powershell -NoProfile -Command "(Get-Content '.env') -replace '^DB_ENGINE=mysql', 'DB_ENGINE=sqlite' | Set-Content '.env'"
)

echo ==^> Running migrations...
"%PY%" manage.py migrate --noinput || exit /b 1

echo ==^> Seeding initial ^& bulk demo data...
"%PY%" manage.py seed_phase1 || exit /b 1
"%PY%" manage.py seed_phase2 || exit /b 1
"%PY%" manage.py seed_templates || exit /b 1
"%PY%" manage.py seed_bulk_data || exit /b 1

if "%PORT%"=="" set "PORT=8001"
echo ==^> Starting Paperly at http://127.0.0.1:%PORT%/
"%PY%" manage.py runserver 127.0.0.1:%PORT%
