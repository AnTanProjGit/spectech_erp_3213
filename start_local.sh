#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "=== SpecialTech AI ERP — Offline Local PC / Server Launcher ==="

# 1. Сборка статического SPA-интерфейса (если dist/ ещё не собран и доступен Node.js)
if [ ! -f "$ROOT_DIR/dist/index.html" ]; then
  if command -v npm >/dev/null 2>&1 && [ -d "$ROOT_DIR/node_modules" ]; then
    echo "[1/3] Сборка фронтенда в dist/ (офлайн, без интернета)..."
    VITE_FASTAPI_BASE_URL="${VITE_FASTAPI_BASE_URL:-/api/v1}" npm run build
  else
    echo "[!] dist/index.html не найден. Для полной автономной отдачи интерфейса с порта 8000 выполните один раз: npm install && npm run build"
  fi
else
  echo "[1/3] Найден собранный интерфейс dist/index.html — Node.js для запуска не требуется."
fi

# 2. Подготовка Python окружения
cd "$ROOT_DIR/backend"
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[!] Создан backend/.env из .env.example. Проверьте DATABASE_URL и JWT_SECRET_KEY."
fi

PYTHON_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
fi

echo "[2/4] Проверка импортов FastAPI и PostgreSQL..."
"$PYTHON_BIN" -c "import fastapi, uvicorn, sqlalchemy, psycopg, bcrypt" 2>/dev/null || {
  echo "Ошибка: не установлены Python-зависимости. Выполните:"
  echo "  cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  exit 1
}

echo "[3/4] Проверка и создание базы PostgreSQL 17 (если отсутствует)..."
"$PYTHON_BIN" init_db.py --if-missing

echo "[4/4] Запуск SpecialTech AI ERP (UI + FastAPI + PostgreSQL 17) на http://127.0.0.1:8000 ..."
exec "$PYTHON_BIN" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
