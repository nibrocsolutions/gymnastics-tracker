import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.scoreking import sync_scores_safe
from app.seed import seed_if_empty

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class FreshStaticFiles(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = "no-cache"
        return response


def index_html() -> str:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for asset in ("css/app.css", "js/app.js"):
        stamp = int((STATIC_DIR / asset).stat().st_mtime)
        html = html.replace(f"/static/{asset}", f"/static/build/{stamp}/{asset}", 1)
    return html


def _plain_error(exc: RequestValidationError) -> str:
    messages = []
    for err in exc.errors():
        msg = str(err.get("msg") or "Check that entry.")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, ") :]
        if msg not in messages:
            messages.append(msg)
    return messages[0] if len(messages) == 1 else " ".join(messages)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.media_root.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    task = None
    if settings.score_sync_enabled:
        task = asyncio.create_task(_score_loop())
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


async def _score_loop() -> None:
    from app.scoreking import sync_interval_seconds

    await asyncio.sleep(3)
    while True:
        logger.info("Checking ScoreKing for gymnast scores")
        await asyncio.to_thread(sync_scores_safe)
        db = SessionLocal()
        try:
            interval = sync_interval_seconds(db)
        finally:
            db.close()
        logger.info("Next ScoreKing check in %.0f seconds", interval)
        await asyncio.sleep(interval)


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def keep_api_fresh(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/") and "/photo/" not in path:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/static/build/{stamp}/{asset_path:path}")
def versioned_static(stamp: str, asset_path: str) -> FileResponse:
    allowed = {"css/app.css": "text/css", "js/app.js": "text/javascript"}
    media_type = allowed.get(asset_path)
    path = (STATIC_DIR / asset_path).resolve()
    if not media_type or STATIC_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(404, "That file is missing.")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "public, max-age=31536000, immutable"})


app.mount("/static", FreshStaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": _plain_error(exc)})


MANIFEST = {
    "name": "Meet Day",
    "short_name": "Meet Day",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "background_color": "#f3f7ff",
    "theme_color": "#e83324",
    "icons": [
        {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
    ],
}


@app.get("/manifest.webmanifest")
def manifest() -> JSONResponse:
    return JSONResponse(MANIFEST, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@app.get("/")
@app.get("/meets")
@app.get("/scores")
@app.get("/gym")
def index() -> HTMLResponse:
    return HTMLResponse(index_html(), headers={"Cache-Control": "no-cache"})
