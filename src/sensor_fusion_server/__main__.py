import uvicorn

from .app import create_app
from .config import Settings
from .sensor_pose import SiteFileError
import logging


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    settings = Settings.from_env()
    try:
        app = create_app(settings)
    except SiteFileError as exc:
        raise SystemExit(str(exc))   # one line and exit code 1, no traceback
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()