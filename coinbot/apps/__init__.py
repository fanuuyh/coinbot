from __future__ import annotations

from .base import BaseApp
from .specific import DouyinLite, FanqieTing, Kuaishou, KuaishouLite, ToutiaoLite

APPS: dict[str, type[BaseApp]] = {
    cls.id: cls for cls in (KuaishouLite, DouyinLite, Kuaishou, ToutiaoLite, FanqieTing)
}


def get(app_id: str) -> type[BaseApp] | None:
    return APPS.get(app_id)


def package(app_id: str) -> str:
    cls = APPS.get(app_id)
    return cls.package if cls else ""


def name(app_id: str) -> str:
    cls = APPS.get(app_id)
    return cls.name if cls else app_id


__all__ = ["APPS", "get", "package", "name"]
