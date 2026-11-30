from __future__ import annotations

import random
import re
import json
import logging
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image

from .adb import Adb

BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")
log = logging.getLogger(__name__)
_OCR_LOCK = threading.Lock()


@dataclass
class Node:
    text: str
    desc: str
    rid: str
    cls: str
    pkg: str
    clickable: bool
    bounds: tuple[int, int, int, int]

    @property
    def center(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.bounds
        return (x1 + x2) // 2, (y1 + y2) // 2

    @property
    def label(self) -> str:
        return self.text or self.desc

    def __repr__(self):
        return f"<Node {self.label!r} {self.rid} {self.bounds}>"


class UiTree:
    def __init__(self, nodes: list[Node]):
        self.nodes = nodes

    @classmethod
    def parse(cls, xml: str) -> "UiTree":
        nodes: list[Node] = []
        root = ET.fromstring(xml)
        for el in root.iter("node"):
            m = BOUNDS_RE.search(el.get("bounds", ""))
            if not m:
                continue
            text = (el.get("text") or "").strip()
            desc = (el.get("content-desc") or "").strip()
            rid = el.get("resource-id") or ""
            clickable = el.get("clickable") == "true"
            if not (text or desc or clickable or rid):
                continue
            nodes.append(Node(
                text=text, desc=desc, rid=rid, cls=el.get("class") or "",
                pkg=el.get("package") or "", clickable=clickable,
                bounds=tuple(map(int, m.groups())),  # type: ignore[arg-type]
            ))
        return cls(nodes)

    def texts(self) -> list[str]:
        return [n.label for n in self.nodes if n.label]

    def blob(self) -> str:
        return "\n".join(n.label for n in self.nodes if n.label)

    def find_all(self, text: Optional[str] = None, contains: Optional[str] = None,
                 desc: Optional[str] = None, rid: Optional[str] = None,
                 clickable: Optional[bool] = None,
                 max_y: Optional[int] = None) -> list[Node]:
        out = []
        for n in self.nodes:
            if text is not None and n.text != text:
                continue
            if contains is not None and contains not in n.label:
                continue
            if desc is not None and n.desc != desc:
                continue
            if rid is not None and rid not in n.rid:
                continue
            if clickable is not None and n.clickable != clickable:
                continue
            if max_y is not None and n.center[1] > max_y:
                continue
            out.append(n)
        return out

    def find(self, **kw) -> Optional[Node]:
        found = self.find_all(**kw)
        if not found:
            return None
        # 优先可点击、面积小的节点（更接近按钮本身）
        found.sort(key=lambda n: (not n.clickable, (n.bounds[2] - n.bounds[0]) * (n.bounds[3] - n.bounds[1])))
        return found[0]


class Ui:
    """Text-based UI driver. 只读控件树 + 坐标点击，不需要手机端常驻服务。

    控件树优先走 uiautomator2 3.x 的 dump_hierarchy（不等界面 idle，动画页也能读），
    不可用时退回 adb shell uiautomator dump。
    """

    def __init__(self, adb: Adb, cfg: dict, use_u2: bool = True):
        self.adb = adb
        self.cfg = cfg
        self.tree: Optional[UiTree] = None
        self._stamp = 0.0
        self._screen_png: bytes | None = None
        self.width, self.height = adb.screen_size()
        self.d = None
        if use_u2 and cfg.get("runtime", {}).get("use_uiautomator2", True):
            self.d = self._connect_u2()

    def _connect_u2(self):
        try:
            import uiautomator2 as u2
            from importlib.metadata import version
            if version("uiautomator2").split(".")[0] < "3":
                return None
            d = u2.connect(self.adb.serial)
            d.dump_hierarchy()  # 先探一次，失败就退回纯 adb
            return d
        except Exception:
            return None

    # ---------------- tree ----------------
    def dump(self) -> UiTree:
        xml = ""
        if self.d is not None:
            try:
                xml = self.d.dump_hierarchy()
            except Exception:
                xml = ""
        if not xml or not xml.lstrip().startswith("<?xml"):
            xml = self.adb.dump_ui_xml()
        try:
            tree = UiTree.parse(xml)
        except Exception:
            # 个别版本会返回带杂字节的 XML，退回纯 adb 再取一次
            tree = UiTree.parse(self.adb.dump_ui_xml())
        self.tree = tree
        self._stamp = time.monotonic()
        return tree

    def refresh(self, max_age: float = 1.0) -> UiTree:
        if self.tree is None or time.monotonic() - self._stamp > max_age:
            return self.dump()
        return self.tree

    def screen_text(self) -> list[Node]:
        """Read text drawn outside the Android accessibility tree."""
        self._screen_png = None
        helper = Path(__file__).with_name("read_screen.ps1")
        try:
            with tempfile.TemporaryDirectory(prefix="coinbot-") as folder:
                path = Path(folder) / "screen.png"
                if not self.adb.screenshot(str(path)):
                    return []
                with _OCR_LOCK:
                    proc = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(helper), str(path)],
                        capture_output=True, encoding="utf-8", timeout=15, check=True,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                lines = json.loads(proc.stdout)
                self._screen_png = path.read_bytes()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log.warning("屏幕文字读取失败：%s", exc)
            return []

        nodes = []
        for line in lines:
            words = []
            for word in sorted(line, key=lambda item: item["bounds"][0]):
                if words:
                    _, top, right, bottom = words[-1]["bounds"]
                    if word["bounds"][0] - right > max(10, (bottom - top) * 1.1):
                        nodes.append(self._ocr_node(words))
                        words = []
                words.append(word)
            if words:
                nodes.append(self._ocr_node(words))
        return nodes

    def close_icon(self, regions: list[tuple[int, int, int, int]], *, min_contrast: int = 62) -> Node | None:
        """Find a unique X-shaped control in the same frame used for OCR."""
        if not self._screen_png:
            return None
        with Image.open(BytesIO(self._screen_png)) as frame:
            scale = min(1.0, 440 / frame.width)
            size = (round(frame.width * scale), round(frame.height * scale))
            image = frame.convert("L").resize(size, Image.Resampling.LANCZOS)
        pixels = image.load()
        matches = []
        for bounds in regions:
            left, top, right, bottom = (round(value * scale) for value in bounds)
            for y in range(max(10, top), min(size[1] - 10, bottom)):
                for x in range(max(10, left), min(size[0] - 10, right)):
                    center = pixels[x, y]
                    for radius in (3, 4, 5, 6, 8, 10):
                        gaps = (pixels[x - radius, y], pixels[x + radius, y],
                                pixels[x, y - radius], pixels[x, y + radius])
                        light_gap, dark_gap = max(gaps), min(gaps)
                        if max(center - light_gap, dark_gap - center) < min_contrast:
                            continue
                        # Compare both diagonals with the four gaps between the strokes.
                        strokes = [center]
                        for step in (radius // 2, radius):
                            strokes.extend((pixels[x - step, y - step], pixels[x + step, y + step],
                                            pixels[x - step, y + step], pixels[x + step, y - step]))
                        contrast = max(min(strokes) - light_gap, dark_gap - max(strokes))
                        if contrast >= min_contrast:
                            matches.append((contrast, radius, x, y))
        if not matches:
            return None
        _, radius, x, y = max(matches)
        if any(max(abs(nx - x), abs(ny - y)) > max(5, radius) for _, _, nx, ny in matches):
            return None
        x, y = round(x / scale), round(y / scale)
        return Node("×", "", "", "", "", False, (x - 1, y - 1, x + 1, y + 1))

    @staticmethod
    def _ocr_node(words) -> Node:
        bounds = (
            min(word["bounds"][0] for word in words),
            min(word["bounds"][1] for word in words),
            max(word["bounds"][2] for word in words),
            max(word["bounds"][3] for word in words),
        )
        return Node("".join(word["text"] for word in words), "", "", "", "", False, bounds)

    # ---------------- queries ----------------
    def has(self, text: str) -> bool:
        t = self.refresh()
        return bool(t.find_all(contains=text))

    def has_any(self, texts: Iterable[str]) -> str:
        blob = self.refresh().blob()
        for t in texts:
            if t and t in blob:
                return t
        return ""

    def texts(self) -> list[str]:
        return self.refresh().texts()

    # ---------------- actions ----------------
    def tap(self, x: int, y: int, jitter: int = 3):
        if jitter:
            x += random.randint(-jitter, jitter)
            y += random.randint(-jitter, jitter)
        self.adb.tap(x, y)

    def click_node(self, node: Node):
        x, y = node.center
        self.tap(x, y)

    def click_text(self, candidates: Iterable[str], exact: bool = False,
                   max_y: Optional[int] = None) -> Optional[str]:
        """依次尝试候选文案，命中就点。返回命中的文案。"""
        tree = self.refresh()
        for cand in candidates:
            node = tree.find(text=cand) if exact else tree.find(contains=cand)
            if node is None and not exact:
                node = tree.find(desc=cand)
            if node:
                self.click_node(node)
                return cand
        return None

    def wait_text(self, candidates: Iterable[str], timeout: float = 8.0,
                  contains: bool = True) -> Optional[str]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            tree = self.dump()
            for cand in candidates:
                node = tree.find(contains=cand) if contains else tree.find(text=cand)
                if node:
                    return cand
            time.sleep(0.6)
        return None

    def swipe_up(self, jitter: bool = True, *, start_y: float = 0.76):
        w, h = self.width, self.height
        x1 = int(w * (0.50 + random.uniform(-0.05, 0.05)))
        y1 = int(h * (start_y + random.uniform(-0.03, 0.03)))
        x2 = int(w * (0.50 + random.uniform(-0.06, 0.06)))
        y2 = int(h * (0.28 + random.uniform(-0.04, 0.04)))
        dur = random.randint(260, 520)
        self.adb.swipe(x1, y1, x2, y2, dur)

    def back(self):
        self.adb.back()

    def home(self):
        self.adb.home()

    def launch(self, package: str, wait: int) -> bool:
        return self.adb.launch(package, wait=wait)

    def screenshot(self, path: str) -> bool:
        return self.adb.screenshot(path)

    # ---------------- helpers ----------------
    def visible_clickable(self, limit: int = 40) -> list[Node]:
        tree = self.refresh()
        nodes = [n for n in tree.nodes if n.clickable and n.label]
        return nodes[:limit]
