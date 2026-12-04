from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

from pineacam_demo.server import run_server  # noqa: E402


def default_data_dir() -> Path:
    configured = os.getenv("PINEACAM_DEMO_DATA")
    if configured:
        return Path(configured)
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return Path("/root/weavemind-demo-data")
    return APP_DIR / "data"


if __name__ == "__main__":
    run_server(
        data_dir=default_data_dir(),
        host=os.getenv("PINEACAM_DEMO_HOST", "0.0.0.0"),
        port=int(os.getenv("PINEACAM_DEMO_PORT", "8000")),
    )
