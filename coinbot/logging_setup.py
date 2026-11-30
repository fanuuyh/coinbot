from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup(log_dir: str | Path = "logs", verbose: bool = True) -> Path:
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s [%(threadName)s] %(name)-16s %(message)s",
                            datefmt="%H:%M:%S")

    fh = RotatingFileHandler(log_dir / "coinbot.log", maxBytes=5_000_000,
                             backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)

    if verbose:
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        root.addHandler(ch)

    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    return log_dir
