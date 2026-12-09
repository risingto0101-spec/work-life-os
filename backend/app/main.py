# -*- coding: utf-8 -*-
"""FastAPI 入口：API 路由 + 前端静态托管。"""
from __future__ import annotations

import mimetypes
import platform
import sys
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, engine, SessionLocal
from .api import (
    settings_api,
    system_api,
    ai_api,
    dashboard_api,
    tasks_api,
    projects_api,
    calendar_api,
    migration_api,
)
from .services.settings_service import seed_defaults
from .services.db_init import ensure_schema

APP_VERSION = "2.1.0"
PHASE = "V2.1 · 空间判定与色板"

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")


@asynccontextmanager
async def lifespan(app_instance):
    ensure_schema()
    db = SessionLocal()
    try:
        seed_defaults(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Work-Life OS",
    version=APP_VERSION,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)


def ok(data=None, message="ok"):
    return {"code": 0, "data": data, "message": message}


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=200,
        content={"code": 40000, "data": None, "message": "参数校验失败", "errors": exc.errors()[:5]},
    )


@app.exception_handler(FileNotFoundError)
async def not_found_handler(request: Request, exc: FileNotFoundError):
    return JSONResponse(status_code=200, content={"code": 40401, "data": None, "message": str(exc)})


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=200, content={"code": 40000, "data": None, "message": str(exc)})


app.include_router(settings_api.router, prefix="/api/v1")
app.include_router(system_api.router, prefix="/api/v1")
app.include_router(ai_api.router, prefix="/api/v1")
app.include_router(dashboard_api.router, prefix="/api/v1")
app.include_router(tasks_api.router, prefix="/api/v1")
app.include_router(projects_api.router, prefix="/api/v1")
app.include_router(calendar_api.router, prefix="/api/v1")
app.include_router(migration_api.router, prefix="/api/v1")


@app.get("/api/v1/health")
def health():
    db = SessionLocal()
    try:
        from .services.settings_service import get_setting, load_secrets

        ai_conf = get_setting(db, "ai", {}) or {}
        has_key = bool(load_secrets().get("api_key"))
        return ok(
            {
                "status": "ok",
                "version": APP_VERSION,
                "phase": PHASE,
                "time": datetime.now().isoformat(timespec="seconds"),
                "python": sys.version.split()[0],
                "ai": {"enabled": bool(ai_conf.get("enabled", True)), "configured": has_key},
            }
        )
    finally:
        db.close()


@app.get("/api/v1/system/info")
def system_info():
    db_size = 0
    db_path = settings.db_path
    if db_path and db_path.exists():
        db_size = db_path.stat().st_size
    return ok(
        {
            "app": "Work-Life OS",
            "version": APP_VERSION,
            "phase": PHASE,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "host": settings.host,
            "port": settings.port,
            "auth_enabled": settings.auth_enabled,
            "data_dir": str(settings.data_dir),
            "db_path": str(db_path) if db_path else settings.database_url,
            "db_size_bytes": db_size,
            "time": datetime.now().isoformat(timespec="seconds"),
        }
    )


# ---------- 前端静态托管（生产模式） ----------
web_dir = settings.web_dir
if web_dir.exists():
    assets_dir = web_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"code": 40401, "data": None, "message": "接口不存在"})
        candidate = web_dir / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        index_file = web_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse(
            status_code=200,
            content={"code": 0, "data": None, "message": "前端尚未构建，请先执行构建命令"},
        )


def run():
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    run()
