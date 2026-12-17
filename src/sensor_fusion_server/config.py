from pathlib import Path
from typing import Optional
import os
from pydantic import BaseModel


class Settings(BaseModel):
    host: str             = "0.0.0.0"
    port: int             = 8080
    viewer_queue_max: int = 8
    alerts_dir: Path      = Path("alerts_data")
    site_file: Optional[Path] = None   # not set: no site file
    poses_period_s: float = 1.0        # between two sensor_poses messages to viewers

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host             = os.environ.get(     "C2_HOST",             "0.0.0.0"),
            port             = int(os.environ.get( "C2_PORT",             "8080")),
            viewer_queue_max = int(os.environ.get( "C2_VIEWER_QUEUE_MAX", "8")),
            alerts_dir       = Path(os.environ.get("C2_ALERTS_DIR",       "alerts_data")),
            site_file        = Path(os.environ["C2_SITE_FILE"]) if os.environ.get("C2_SITE_FILE") else None,
        )