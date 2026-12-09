from pathlib import Path
import os
from pydantic import BaseModel


class Settings(BaseModel):
    host: str             = "0.0.0.0"
    port: int             = 8080
    viewer_queue_max: int = 8
    alerts_dir: Path      = Path("alerts_data")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host             = os.environ.get(     "C2_HOST",             "0.0.0.0"),
            port             = int(os.environ.get( "C2_PORT",             "8080")),
            viewer_queue_max = int(os.environ.get( "C2_VIEWER_QUEUE_MAX", "8")),
            alerts_dir       = Path(os.environ.get("C2_ALERTS_DIR",       "alerts_data")),
        )