"""Start the backend.

Usage: uv run --env-file .env python -m policylens.api
"""

import logging
import sys

import uvicorn

from policylens.api.app import create_app
from policylens.api.settings import SettingProblem, read_settings


def main() -> int:
    try:
        settings = read_settings()
    except SettingProblem as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    # These can write out whole requests when they are asked for more detail.
    for name in ("openai", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    print(f"PolicyLens is starting on http://{settings.host}:{settings.port}", flush=True)
    # No access log and no guessing of addresses: visitors' addresses are never written down (R13).
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level="warning",
        access_log=False,
        proxy_headers=False,
        server_header=False,
        timeout_graceful_shutdown=5,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
