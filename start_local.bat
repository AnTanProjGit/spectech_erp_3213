@echo off
chcp 65001 >nul
setlocal
set ROOT_DIR=%~dp0
cd /d "%ROOT_DIR%"

echo === SpecialTech AI ERP — Offline Local PC / Server Launcher (Windows) ===

if not exist "%ROOT_DIR%dist\index.html" (
  if exist "%ROOT_DIR%node_modules" (
    echo [1/3] Сборка фронтенда в dist\ ^(офлайн^)...
    set VITE_FASTAPI_BASE_URL=/api/v1
    call npm run build
  ) else (
    echo [!] dist\index.html не найден. Выполните один раз: npm install ^&^& npm run build
  )
) else (
  echo [1/3] Найден собранный интерфейс dist\index.html — Node.js при запуске не требуется.
)

cd /d "%ROOT_DIR%backend"
if not exist ".env" (
  if exist ".env.example" (
    copy ".env.example" ".env" >nul
    echo [!] Создан backend\.env. Укажите пароль PostgreSQL в DATABASE_URL и JWT_SECRET_KEY.
  )
)

set PYTHON_BIN=python
if exist ".venv\Scripts\python.exe" (
  set PYTHON_BIN=.venv\Scripts\python.exe
)

"%PYTHON_BIN%" -c "import fastapi, uvicorn, sqlalchemy, psycopg, bcrypt" 2>nul
if errorlevel 1 (
  echo Ошибка: не установлены зависимости Python. Выполните:
  echo   cd backend ^&^& python -m venv .venv ^&^& .venv\Scripts\activate ^&^& pip install -r requirements.txt
  pause
  exit /b 1
)

echo [2/3] Проверка и создание базы PostgreSQL 17 ^(если отсутствует^)...
"%PYTHON_BIN%" init_db.py --if-missing
if errorlevel 1 (
  echo [!] Проверьте службу PostgreSQL 17 и пароль в backend\.env ^(DATABASE_URL^).
  pause
  exit /b 1
)

echo [3/3] Запуск FastAPI + UI на http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
"%PYTHON_BIN%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
