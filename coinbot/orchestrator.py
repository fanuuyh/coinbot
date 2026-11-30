from __future__ import annotations

import logging
import time
from pathlib import Path

from .config import Config
from .worker import Worker

log = logging.getLogger("orch")


class Orchestrator:
    def __init__(self, cfg: Config, observe: bool = False,
                 serials: list[str] | None = None,
                 only_apps: list[str] | None = None,
                 log_dir: str | Path | None = None):
        self.cfg = cfg
        self.observe = observe
        self.started_at = time.time()
        self.log_dir = Path(log_dir or cfg.get("runtime.log_dir", "logs"))
        self.log_dir.mkdir(parents=True, exist_ok=True)
        devices = [d for d in cfg.devices if not serials or d["serial"] in serials]
        self.workers = [
            Worker(d, cfg, observe=observe, log_dir=self.log_dir, only_apps=only_apps)
            for d in devices
        ]

    def start(self):
        for w in self.workers:
            w.start()

    def stop(self):
        for w in self.workers:
            w.stop()
        for w in self.workers:
            w.join(timeout=8)

    def alive(self) -> bool:
        return any(w.is_alive() for w in self.workers)

    def find(self, serial: str) -> Worker | None:
        for w in self.workers:
            if w.serial == serial:
                return w
        return None

    def snapshot(self) -> dict:
        return {
            "observe": self.observe,
            "uptime": int(time.time() - self.started_at),
            "devices": [w.snapshot() for w in self.workers],
        }
