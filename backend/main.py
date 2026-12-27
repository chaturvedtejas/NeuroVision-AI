"""
NeuroVision AI — FastAPI Application Entry Point
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from api.websockets.events_ws import event_broadcaster
from config.settings import settings
from core.streaming.manager import stream_manager
from db.models import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")
    settings.ensure_dirs()
    await init_db()
    logger.info("✅ Database ready")
    try:
        await stream_manager.initialize()
        from services import recorder
        stream_manager.get_alert_engine().register_handler(recorder.save_alert)
        stream_manager.add_result_callback(recorder.save_crowd)
        logger.info("✅ AI pipeline ready")
    except Exception as e:
        logger.error(f"AI pipeline init failed: {e}")
    logger.info("🚀 NeuroVision AI is ready")
    event_broadcaster.ensure_background_tasks()
    yield
    await stream_manager.shutdown()

def create_app() -> FastAPI:
    app = FastAPI(
        title="NeuroVision AI",
        description="Video analytics for cameras and uploaded videos",
        version=settings.app_version,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
        allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    from api.routes import alerts, analytics, cameras, incidents, system, zones
    from api.websockets import events_ws, stream_ws
    pfx = "/api/v1"
    app.include_router(cameras.router,   prefix=f"{pfx}/cameras",   tags=["Cameras"])
    app.include_router(zones.router,     prefix=f"{pfx}/zones",     tags=["Zones"])
    app.include_router(incidents.router, prefix=f"{pfx}/incidents", tags=["Incidents"])
    app.include_router(alerts.router,    prefix=f"{pfx}/alerts",    tags=["Alerts"])
    app.include_router(analytics.router, prefix=f"{pfx}/analytics", tags=["Analytics"])
    app.include_router(system.router,    prefix=f"{pfx}/system",    tags=["System"])
    app.include_router(stream_ws.router, prefix="/ws",              tags=["WebSocket"])
    app.include_router(events_ws.router, prefix="/ws",              tags=["WebSocket"])

    @app.get("/health", tags=["System"])
    async def health():
        return {"status": "healthy", "timestamp": time.time(),
                "ai_ready": stream_manager.is_initialized, "active_cameras": stream_manager.active_camera_count}

    @app.get("/", include_in_schema=False)
    async def root():
        return {"name": settings.app_name, "version": settings.app_version}

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled error: {exc}")
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    return app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000)
