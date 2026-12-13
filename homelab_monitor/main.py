"""ASGI application entry point."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from homelab_monitor.api import health, pools, pve, readiness, status, truenas
from homelab_monitor.application import Application
from homelab_monitor.cache import Cache
from homelab_monitor.config import Settings, load_settings
from homelab_monitor.logger import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or load_settings(_config_path())
    logger = configure_logging(resolved_settings.logging.level)
    application = Application(resolved_settings, Cache(), logger)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.application = application
        await application.start()
        yield
        await application.stop()

    api = FastAPI(title="HomeLab Monitor", version="1.0.0", lifespan=lifespan)
    api.include_router(health.router)
    api.include_router(readiness.router)
    api.include_router(status.router)
    api.include_router(pools.router)
    api.include_router(pve.router)
    api.include_router(truenas.router)
    return api


def _config_path() -> Path:
    return Path(os.environ.get("HOMELAB_MONITOR_CONFIG", "config.yaml"))


def run() -> None:
    settings = load_settings(_config_path())
    uvicorn.run(create_app(settings), host=settings.server.host, port=settings.server.port)


app = create_app()
