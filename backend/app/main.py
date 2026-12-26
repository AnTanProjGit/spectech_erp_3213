from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.database import engine, get_db

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="SpecialTech AI ERP — FastAPI + PostgreSQL 17 backend (2-contour branch isolation & 5-link driver accountability)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)

app.include_router(api_v1_router)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    database: Literal["connected", "unreachable"]


@app.get("/api/v1/health", tags=["Health"])
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    db_ok = False
    try:
        res = await db.execute(text("SELECT 1"))
        db_ok = res.scalar_one() == 1
    except Exception:
        db_ok = False
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        database="connected" if db_ok else "unreachable",
    )


dist_root = settings.dist_path
dist_index = dist_root / "index.html"
dist_assets = dist_root / "assets"
if dist_assets.is_dir():
    app.mount("/assets", StaticFiles(directory=str(dist_assets)), name="spa-assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa_offline(full_path: str):
    if full_path.startswith(("api/", "uploads/")) or full_path in ("api", "uploads"):
        raise HTTPException(status_code=404, detail="Not Found")
    if not dist_index.is_file():
        return {
            "service": settings.app_name,
            "mode": "api_only",
            "hint": "Выполните 'npm run build' в корне проекта, чтобы FastAPI отдавал интерфейс локально без Node.js.",
        }
    if full_path:
        candidate = (dist_root / full_path).resolve()
        try:
            candidate.relative_to(dist_root)
            if candidate.is_file():
                return FileResponse(str(candidate))
        except ValueError:
            raise HTTPException(status_code=404, detail="Not Found")
    return FileResponse(str(dist_index))
