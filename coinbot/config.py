from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent


class ConfigError(ValueError):
    """A local configuration file could not be loaded."""


class Config:
    def __init__(self, data: dict, path: Path | None = None):
        self.data = data
        self.path = path or BASE_DIR / "config.yaml"

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        selected = path or os.environ.get("COINBOT_CONFIG")
        p = Path(selected).expanduser() if selected else Path.cwd() / "config.yaml"
        if not selected and not p.is_file() and (BASE_DIR / "config.yaml").is_file():
            p = BASE_DIR / "config.yaml"
        p = p.resolve()
        try:
            with p.open(encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
        except OSError as exc:
            raise ConfigError(f"无法读取 {p}。请从 config.example.yaml 创建本地配置。") from exc
        except yaml.YAMLError as exc:
            raise ConfigError(f"{p} 的 YAML 格式有误。") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"{p} 应包含 YAML 配置项。")
        return cls(data, p)

    @property
    def log_dir(self) -> Path:
        return self.path.parent / self.get("runtime.log_dir", "logs")

    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    # ---------------- shorthands ----------------
    @property
    def devices(self) -> list[dict]:
        return [d for d in self.get("devices", []) if d.get("enabled", True)]

    @property
    def app_cfgs(self) -> list[dict]:
        return [a for a in self.get("apps", []) if a.get("enabled", True)]

    @property
    def app_order(self) -> list[str]:
        order = self.get("schedule.app_order", [])
        enabled = {a["id"] for a in self.app_cfgs}
        if order:
            ids = [i for i in order if i in enabled]
            ids += [i for i in enabled if i not in ids]
            return ids
        return [a["id"] for a in self.app_cfgs]

    def app_cfg(self, app_id: str) -> dict:
        for a in self.get("apps", []):
            if a["id"] == app_id:
                return a
        return {}

    @property
    def continuous_ads(self) -> bool:
        return int(self.get("schedule.rounds", 1) or 0) == 0 and bool(self.get("schedule.repeat_ads_only", False))

    def budget_for(self, app_id: str) -> int:
        minutes = self.app_cfg(app_id).get("minutes")
        if minutes:
            return int(float(minutes) * 60)
        return int(self.get("budget.per_app_seconds", 600))

    def timing(self, key: str, default: tuple[float, float] = (1.0, 2.0)) -> tuple[float, float]:
        val = self.get(f"timing.{key}", list(default))
        if isinstance(val, (int, float)):
            return float(val), float(val)
        if len(val) == 1:
            return float(val[0]), float(val[0])
        return float(val[0]), float(val[1])
