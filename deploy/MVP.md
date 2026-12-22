# Запуск MVP в Docker

Один образ содержит приложение FastAPI, собранный интерфейс React и Tesseract. Compose запускает приложение и PostgreSQL 17. Одноразовый сервис `init` использует тот же образ, чтобы загрузить схему и тестовые данные в пустую БД. Данные сохраняются в томе `postgres_data`.

Развёртывание предназначено для закрытого демо. Храните `.env.mvp` на машине запуска и используйте отдельную тестовую БД.

## Локальная сборка

Скопируйте `deploy/mvp.env.example` в `.env.mvp`. Заполните пароль PostgreSQL и ключ JWT разными случайными значениями. Для пароля PostgreSQL используйте шестнадцатеричные символы, поскольку Compose включает его в URL подключения.

```powershell
docker build --tag spectech-erp:mvp .
docker compose --env-file .env.mvp -p spectech-mvp up -d --wait
docker compose --env-file .env.mvp -p spectech-mvp exec app python init_db.py --set-password
```

Откройте [http://127.0.0.1:8080/](http://127.0.0.1:8080/) и войдите как `admin@specialtech.ru` с заданным паролем. Если порт занят, укажите другой в `MVP_HTTP_PORT`.

Для остановки с сохранением базы выполните `docker compose --env-file .env.mvp -p spectech-mvp stop`. Для повторного запуска используйте `up -d --wait` с тем же именем проекта и конфигурацией.

## Публикация из GitHub

Поставьте новый тег с префиксом `mvp-` на коммит с конфигурацией Docker и отправьте тег в GitHub.

```sh
git tag mvp-0.1.1
git push origin mvp-0.1.1
```

Workflow **API contracts** сначала проверяет контракты. Затем он собирает образ из отмеченного коммита, запускает его с PostgreSQL и проверяет доступность интерфейса. После успешной проверки workflow сохраняет архив образа в артефакте `spectech-erp-mvp` и публикует пакет `spectech_erp_3213-mvp` в GHCR с тегом полного SHA.

## Запуск опубликованного образа

На VPS разместите `compose.yaml` и `.env.mvp`. Укажите полученное в GitHub имя образа в `MVP_APP_IMAGE`. Если пакет закрыт, войдите в GHCR с учётной записью, имеющей доступ к пакету.

```sh
docker compose --env-file .env.mvp -p spectech-mvp pull
docker compose --env-file .env.mvp -p spectech-mvp up -d --wait
docker compose --env-file .env.mvp -p spectech-mvp exec app python init_db.py --set-password
```

Задайте пароль администратора при первом запуске. Направьте HTTPS-прокси на `127.0.0.1:8080` и ограничьте доступ приглашёнными пользователями, например через VPN. База доступна внутри сети Compose. Обновляйте приложение заменой `MVP_APP_IMAGE` на новый SHA с последующим `pull` и `up`. Возврат приложения к предыдущему образу возможен, если структура БД совместима с ним.

Если пакет GHCR недоступен, скачайте артефакт `spectech-erp-mvp` из релизного запуска и извлеките из ZIP файл `spectech-erp-mvp.tar.gz`. Загрузите его командой `docker load -i spectech-erp-mvp.tar.gz`. Docker выведет точное имя загруженного образа. Укажите его в `MVP_APP_IMAGE`, выполните `pull db` вместо общего `pull` и продолжите запуск через Compose.
