from fastapi import FastAPI
from pathlib import Path
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .hub import Hub
from .state import StateStore
from .routes import ingest_ws, stream_ws


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = Settings()

    app = FastAPI()

    store = StateStore()
    app.state.store = store
    app.state.hub = Hub(store, queue_max=settings.viewer_queue_max)

    app.include_router(ingest_ws.router)
    app.include_router(stream_ws.router)

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok", "viewers": app.state.hub.viewer_count}

    web_dir = Path(__file__).parent / "web"
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    
    return app