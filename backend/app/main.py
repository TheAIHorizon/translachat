"""TranslaChat backend — FastAPI + WebSocket rooms + optional static frontend."""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import documents as documents_api
from .api import health as health_api
from .api import models as models_api
from .api import rooms as rooms_api
from .config import settings
from .database import init_db
from .ws.rooms import handle_connection
from .ws.yjs_proxy import proxy as yjs_proxy

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("translachat")


app = FastAPI(title="TranslaChat backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(health_api.router)
app.include_router(models_api.router)
app.include_router(rooms_api.router)
app.include_router(documents_api.router)


@app.on_event("startup")
async def _startup() -> None:
    try:
        await init_db()
    except Exception as exc:
        logger.warning("db init failed (persistence disabled until DB is reachable): %s", exc)


@app.websocket("/ws/{room_code}")
async def ws_room(ws: WebSocket, room_code: str) -> None:
    await handle_connection(ws, room_code)


@app.websocket("/yjs/{path:path}")
async def ws_yjs(ws: WebSocket, path: str) -> None:
    await yjs_proxy(ws, path)


@app.get("/api/info")
async def info() -> JSONResponse:
    return JSONResponse({"service": "translachat-backend", "version": app.version})


# ---- Static frontend (production) -------------------------------------------
# If the image was built by the top-level Dockerfile, `static_dir` points at
# the compiled Vite bundle. Mount /assets for hashed assets and serve
# index.html as the SPA fallback for all non-API routes.
_static_dir = settings.static_dir or ""
if _static_dir and os.path.isdir(_static_dir):
    assets_dir = os.path.join(_static_dir, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/")
    async def spa_root() -> FileResponse:
        return FileResponse(os.path.join(_static_dir, "index.html"))

    @app.get("/{path:path}")
    async def spa_fallback(path: str):
        # Let API + WS paths 404 themselves if unmatched; don't shadow them.
        if path.startswith(("api/", "ws/", "health")):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        file_path = os.path.join(_static_dir, path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(_static_dir, "index.html"))
else:
    @app.get("/")
    async def root() -> JSONResponse:
        return JSONResponse({
            "service": "translachat-backend",
            "version": app.version,
            "note": "no static frontend mounted; use frontend/ dev server",
        })
