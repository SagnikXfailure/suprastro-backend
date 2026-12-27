"""Production entrypoint for PyInstaller-bundled Bharat Jyotisha backend."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _startup_log_path() -> Path:
    base = os.environ.get("BHARAT_JYOTISHA_DATA_DIR")
    if not base:
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = str(Path(local_app) / "BharatJyotisha")
    log_dir = Path(base) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "backend.log"


def main() -> None:
    log_file = _startup_log_path()
    try:
        if getattr(sys, "frozen", False):
            sys.path.insert(0, str(Path(sys._MEIPASS)))

        import logging
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=[logging.FileHandler(log_file, encoding="utf-8")],
        )
        import uvicorn
        from app.main import app

        host = os.environ.get("BHARAT_JYOTISHA_HOST", "127.0.0.1")
        port = int(os.environ.get("BHARAT_JYOTISHA_PORT", "8000"))
        uvicorn.run(app, host=host, port=port, log_config=None, access_log=False)
    except Exception:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write("\n=== STARTUP FAILURE ===\n")
            traceback.print_exc(file=f)
        sys.exit(1)


if __name__ == "__main__":
    main()
