"""
Автоматическое создание и первичная инициализация базы данных PostgreSQL 17
для SpecialTech AI ERP (buildingmachinedb).

Использование (из папки backend):
  python init_db.py                  # создаст БД (если удалена/отсутствует) и загрузит schema.sql + data_migration.sql
  python init_db.py --set-password   # дополнительно интерактивно задаст пароль для admin@specialtech.ru
  python init_db.py --set-password --all-users  # задаст пароль всем 7 пользователям
  python init_db.py --if-missing     # тихий режим для start_local.bat / start_local.sh
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import bcrypt
import psycopg
from psycopg import sql

BACKEND_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_ROOT.parent
SCHEMA_FILE = PROJECT_ROOT / "db" / "schema.sql"
MIGRATION_FILE = PROJECT_ROOT / "db" / "data_migration.sql"
OCR_STORAGE_FILE = PROJECT_ROOT / "db" / "ocr_storage.sql"
ATTACHMENT_STORAGE_FILE = PROJECT_ROOT / "db" / "attachment_storage.sql"
PLACEHOLDER_HASH = "$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u"

sys.path.insert(0, str(BACKEND_ROOT))
from app.core.config import get_settings  # noqa: E402


def parse_pg_url(raw_url: str) -> dict[str, object]:
    normalized = raw_url.strip()
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://", "postgres://"):
        if normalized.startswith(prefix):
            normalized = "postgresql://" + normalized[len(prefix) :]
            break
    parsed = urlparse(normalized)
    if parsed.scheme != "postgresql":
        raise ValueError("DATABASE_URL должен начинаться с postgresql:// или postgresql+asyncpg://")

    db_name = unquote((parsed.path or "").lstrip("/"))
    if not db_name:
        raise ValueError("В DATABASE_URL не указано имя базы данных (например, /buildingmachinedb)")

    password = unquote(parsed.password) if parsed.password is not None else ""
    if password in {"<PASSWORD>", "<ПАРОЛЬ>", ""}:
        raise ValueError(
            "В backend/.env не задан реальный пароль PostgreSQL (замените <PASSWORD> в DATABASE_URL)."
        )

    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
        "user": unquote(parsed.username) if parsed.username else "postgres",
        "password": password,
        "dbname": db_name,
    }


def ensure_database_exists(cfg: dict[str, object]) -> bool:
    """Returns True if database was newly created."""
    target_db = str(cfg["dbname"])
    with psycopg.connect(
        host=str(cfg["host"]),
        port=int(cfg["port"]),
        user=str(cfg["user"]),
        password=str(cfg["password"]),
        dbname="postgres",
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            exists = cur.fetchone() is not None
            if exists:
                return False
            print(f"[DB] База '{target_db}' не найдена — создаю новую (UTF8)...")
            cur.execute(
                sql.SQL("CREATE DATABASE {} WITH ENCODING 'UTF8'").format(sql.Identifier(target_db))
            )
            print(f"[DB] База '{target_db}' успешно создана.")
            return True


def ensure_schema_and_data(cfg: dict[str, object]) -> bool:
    """Applies schema.sql and data_migration.sql if meta.users does not exist yet."""
    if not SCHEMA_FILE.is_file():
        raise FileNotFoundError(f"Не найден файл схемы: {SCHEMA_FILE}")
    if not MIGRATION_FILE.is_file():
        raise FileNotFoundError(f"Не найден файл миграции данных: {MIGRATION_FILE}")

    with psycopg.connect(
        host=str(cfg["host"]),
        port=int(cfg["port"]),
        user=str(cfg["user"]),
        password=str(cfg["password"]),
        dbname=str(cfg["dbname"]),
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('meta.users')")
            row = cur.fetchone()
            if row and row[0] is not None:
                cur.execute(OCR_STORAGE_FILE.read_text(encoding="utf-8"))
                cur.execute(ATTACHMENT_STORAGE_FILE.read_text(encoding="utf-8"))
                return False

            print(f"[DB] Применяю схему: {SCHEMA_FILE.name} ...")
            cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
            print(f"[DB] Применяю миграцию данных: {MIGRATION_FILE.name} ...")
            cur.execute(MIGRATION_FILE.read_text(encoding="utf-8"))
            cur.execute(OCR_STORAGE_FILE.read_text(encoding="utf-8"))
            cur.execute(ATTACHMENT_STORAGE_FILE.read_text(encoding="utf-8"))
            print("[DB] Схема (12 схем, 56 таблиц) и данные успешно загружены.")
            return True


def set_user_password(cfg: dict[str, object], email: str, all_users: bool) -> None:
    label = "всех 7 пользователей" if all_users else email
    new_password = getpass.getpass(f"Введите новый пароль ERP для {label} (мин. 8 символов): ")
    confirm = getpass.getpass("Повторите пароль: ")
    if new_password != confirm:
        raise ValueError("Пароли не совпадают.")
    if len(new_password) < 8:
        raise ValueError("Пароль должен содержать не менее 8 символов.")
    pwd_bytes = new_password.encode("utf-8")
    if len(pwd_bytes) > 72:
        raise ValueError("Пароль не должен превышать 72 байта в UTF-8.")

    hashed = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")
    with psycopg.connect(
        host=str(cfg["host"]),
        port=int(cfg["port"]),
        user=str(cfg["user"]),
        password=str(cfg["password"]),
        dbname=str(cfg["dbname"]),
    ) as conn:
        with conn.cursor() as cur:
            if all_users:
                cur.execute("UPDATE meta.users SET hashed_password = %s", (hashed,))
            else:
                cur.execute(
                    "UPDATE meta.users SET hashed_password = %s WHERE email = %s",
                    (hashed, email.strip()),
                )
            updated = cur.rowcount
        conn.commit()
    if updated == 0:
        raise ValueError(f"Пользователь '{email}' не найден в meta.users.")
    print(f"[AUTH] Пароль обновлён для {updated} учётн. запис(ей).")


def check_placeholder_passwords(cfg: dict[str, object]) -> int:
    with psycopg.connect(
        host=str(cfg["host"]),
        port=int(cfg["port"]),
        user=str(cfg["user"]),
        password=str(cfg["password"]),
        dbname=str(cfg["dbname"]),
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM meta.users WHERE hashed_password = %s",
                (PLACEHOLDER_HASH,),
            )
            row = cur.fetchone()
            return int(row[0]) if row else 0


def initialize_demo_admin(cfg: dict[str, object], email: str) -> None:
    with psycopg.connect(**cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT hashed_password FROM meta.users WHERE email = %s AND role = 'admin' AND is_active FOR UPDATE",
                (email,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("Не найдена активная учётная запись администратора MVP.")
            if row[0] != PLACEHOLDER_HASH:
                return

            password = os.environ.get("MVP_ADMIN_PASSWORD", "")
            if not password:
                raise ValueError("Для первого запуска задайте MVP_ADMIN_PASSWORD.")
            password_bytes = password.encode("utf-8")
            if len(password) < 16 or len(password_bytes) > 72:
                raise ValueError("MVP_ADMIN_PASSWORD должен содержать от 16 символов до 72 байт UTF-8.")
            hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")
            cur.execute("UPDATE meta.users SET hashed_password = %s WHERE email = %s", (hashed, email))
            print("[AUTH] Установлен начальный пароль администратора MVP.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Создание и инициализация PostgreSQL 17 БД для SpecialTech AI ERP"
    )
    parser.add_argument(
        "--if-missing",
        action="store_true",
        help="Создать БД и загрузить таблицы только если они отсутствуют",
    )
    parser.add_argument(
        "--existing-database",
        action="store_true",
        help="Инициализировать схему в уже созданной базе без подключения к служебной базе postgres",
    )
    parser.add_argument(
        "--initialize-demo-admin",
        action="store_true",
        help="Использовать MVP_ADMIN_PASSWORD для администратора с паролем-заглушкой",
    )
    parser.add_argument(
        "--set-password",
        action="store_true",
        help="Интерактивно задать bcrypt-пароль для входа в ERP",
    )
    parser.add_argument(
        "--email",
        default="admin@specialtech.ru",
        help="Email пользователя для --set-password (по умолчанию admin@specialtech.ru)",
    )
    parser.add_argument(
        "--all-users",
        action="store_true",
        help="Применить пароль из --set-password ко всем пользователям meta.users",
    )
    args = parser.parse_args()

    settings = get_settings()
    try:
        cfg = parse_pg_url(settings.database_url)
    except ValueError as exc:
        print(f"[!] Ошибка конфигурации: {exc}", file=sys.stderr)
        return 2

    try:
        created_db = False if args.existing_database else ensure_database_exists(cfg)
        loaded_schema = ensure_schema_and_data(cfg)
        if not created_db and not loaded_schema and not args.if_missing:
            print(f"[DB] База '{cfg['dbname']}' и таблицы уже существуют — ничего не перезаписано.")

        if args.initialize_demo_admin:
            initialize_demo_admin(cfg, args.email)
        if args.set_password:
            set_user_password(cfg, args.email, args.all_users)
        else:
            uninitialized = check_placeholder_passwords(cfg)
            if uninitialized > 0:
                print(
                    f"[!] У {uninitialized} пользовател(ей) ещё стоит пароль-заглушка. "
                    "Задайте рабочий пароль командой 'python init_db.py --set-password' "
                    "или через блок «Первичная установка пароля» в окне входа (с BOOTSTRAP_SETUP_TOKEN)."
                )
    except psycopg.OperationalError as exc:
        print(
            f"[!] Не удалось подключиться к PostgreSQL ({cfg['host']}:{cfg['port']}, user={cfg['user']}): {exc}",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"[!] Ошибка инициализации БД: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
