from __future__ import annotations

import argparse
import os
from pathlib import Path

from pineacam_demo.server import run_server


def main() -> None:
    parser = argparse.ArgumentParser(description="WeaveMind PineaCam on-device demo")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.getenv("PINEACAM_DEMO_DATA", "data/pineacam_demo")),
    )
    parser.add_argument("--host", default=os.getenv("PINEACAM_DEMO_HOST", "0.0.0.0"))
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PINEACAM_DEMO_PORT", "8000")),
    )
    args = parser.parse_args()
    run_server(data_dir=args.data_dir.resolve(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
