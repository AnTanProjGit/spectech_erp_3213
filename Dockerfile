FROM oven/bun:1.4.5 AS bun

FROM node:24-bookworm-slim AS frontend
WORKDIR /src
COPY --from=bun /usr/local/bin/bun /usr/local/bin/bun
COPY package.json bun.lock ./
RUN bun install --frozen-lockfile
COPY index.html vite.config.ts tsconfig.json ./
COPY src/ ./src/
COPY public/favicon.ico ./public/favicon.ico
ENV VITE_FASTAPI_BASE_URL=/api/v1
RUN npm run build

FROM python:3.13-slim-bookworm AS application
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIST_DIR=/srv/dist
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --user-group --no-create-home spectech \
    && install -d -o spectech -g spectech /srv/backend/uploads
WORKDIR /srv/backend
COPY backend/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/app/ ./app/
COPY backend/init_db.py ./
COPY db/schema.sql db/data_migration.sql db/ocr_storage.sql db/attachment_storage.sql /srv/db/
COPY --from=frontend /src/dist /srv/dist

USER spectech
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
