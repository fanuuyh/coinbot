from __future__ import annotations

from typing import Optional

from .ui import Ui


class SafetyStop(Exception):
    """命中风控或验证页面，必须停下来等人工处理。"""


class StopRun(Exception):
    """用户手动停止。"""


class AppAborted(Exception):
    """当前 App 放弃，继续下一个。"""


def scan(ui: Ui, keywords: list[str]) -> Optional[str]:
    blob = ui.refresh().blob()
    for kw in keywords:
        if kw and kw in blob:
            return kw
    return None


def check(ui: Ui, keywords: list[str]):
    hit = scan(ui, keywords)
    if hit:
        raise SafetyStop(hit)
