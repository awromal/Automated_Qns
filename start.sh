#!/usr/bin/env bash
set -euo pipefail

# Always run from the project root directory
cd "$(dirname "$0")"

echo "==> Paperly: Initializing environment..."

# 1. Pick Python (prefer python3.12, fall back to python3)
if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
else
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    PYTHON_BIN="$(command -v python3.12 || command -v python3)"
    "$PYTHON_BIN" -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
  fi
  PY=".venv/bin/python"
fi

# 2. Ensure .env exists (default to SQLite for instant local startup)
if [ ! -f ".env" ]; then
  echo "==> Creating .env (SQLite local mode)..."
  cp .env.example .env
  if grep -q '^DB_ENGINE=mysql' .env; then
    sed -i.bak 's/^DB_ENGINE=mysql/DB_ENGINE=sqlite/' .env && rm -f .env.bak
  fi
fi

# 3. Apply database migrations
echo "==> Running migrations..."
"$PY" manage.py migrate --noinput

# 4. Run all idempotent seed commands
echo "==> Seeding initial & bulk demo data..."
"$PY" manage.py seed_phase1
"$PY" manage.py seed_phase2
"$PY" manage.py seed_templates
"$PY" manage.py seed_bulk_data

# 5. Start the Django development server
PORT="${PORT:-8001}"
echo "==> Starting Paperly at http://127.0.0.1:${PORT}/"
exec "$PY" manage.py runserver "127.0.0.1:${PORT}"
