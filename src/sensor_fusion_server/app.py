import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pathlib import Path
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .hub import Hub
from .sensor_pose import read_site, sensor_poses
from .state import StateStore
from .routes import ingest_ws, stream_ws

log = logging.getLogger(__name__)


async def send_poses(app: FastAPI, period_s: float) -> None:
    """Send viewers the pose of every sensor, once a period (SENSOR_POSE.md §5)."""
    while True:
        await asyncio.sleep(period_s)
        try:
            app.state.hub.broadcast_json(sensor_poses(app.state.store, app.state.site, time.time()))
        except Exception:   # one fault must not end the task
            log.exception("sensor_poses not sent")


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = Settings()

    @asynccontextmanager
    async def lifespan(app):   # runs send_poses while the server runs
        task = asyncio.create_task(send_poses(app, settings.poses_period_s))
        yield
        task.cancel()

    app = FastAPI(lifespan=lifespan)

    store = StateStore()
    app.state.store = store
    app.state.hub = Hub(store, queue_max=settings.viewer_queue_max)
    # sensors that do not move; a fault in the file stops the start
    app.state.site = read_site(settings.site_file) if settings.site_file else {}
    log.info("site file: %s, %d sensors", settings.site_file or "not set", len(app.state.site))

    app.include_router(ingest_ws.router)
    app.include_router(stream_ws.router)

    @app.get("/healthz")
    async def healthz():
        # sources: seconds since each one last sent a valid message
        return {"status": "ok", "viewers": app.state.hub.viewer_count,
                "sources": {s.source_id: round(s.silent_s, 1) for s in store.all_sources()}}

    web_dir = Path(__file__).parent / "web"
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    
    return app