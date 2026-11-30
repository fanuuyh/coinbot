from __future__ import annotations

import re
import shutil
import subprocess
import time
from typing import Optional


class AdbError(RuntimeError):
    pass


class DeviceOffline(AdbError):
    pass


class NeedUnlock(AdbError):
    pass


def find_adb() -> str:
    return shutil.which("adb") or "adb"


class Adb:
    """Thin wrapper around one device's adb connection."""

    def __init__(self, serial: str, adb: Optional[str] = None, timeout: int = 30):
        self.serial = serial
        self.adb = adb or find_adb()
        self.timeout = timeout
        self._size: Optional[tuple[int, int]] = None

    # ---------------- low level ----------------
    def _exec(self, args, timeout: Optional[int] = None, binary: bool = False):
        cmd = [self.adb, "-s", self.serial, *[str(a) for a in args]]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=timeout or self.timeout)
        except subprocess.TimeoutExpired:
            raise AdbError(f"adb timeout: {' '.join(str(a) for a in args)}")
        except FileNotFoundError:
            raise AdbError("找不到 adb，请把 platform-tools 加入 PATH")
        if p.returncode != 0:
            err = p.stderr.decode("utf-8", "replace").strip() or p.stdout.decode("utf-8", "replace").strip()
            low = err.lower()
            if any(k in low for k in ("device offline", "device not found", "no devices",
                                      "unauthorized", "not online")):
                raise DeviceOffline(err or f"{self.serial} 不在线")
            raise AdbError(err or f"adb 退出码 {p.returncode}")
        return p.stdout if binary else p.stdout.decode("utf-8", "replace")

    def shell(self, *args, timeout: Optional[int] = None, binary: bool = False):
        return self._exec(["shell", *args], timeout=timeout, binary=binary)

    def get_state(self) -> str:
        try:
            p = subprocess.run([self.adb, "-s", self.serial, "get-state"],
                               capture_output=True, timeout=10)
            out = (p.stdout or b"").decode("utf-8", "replace").strip()
            return out or (p.stderr or b"").decode("utf-8", "replace").strip()
        except Exception:
            return "missing"

    def online(self) -> bool:
        return self.get_state() == "device"

    def require_online(self):
        if not self.online():
            raise DeviceOffline(f"{self.serial} 不在线")

    # ---------------- screen ----------------
    def screen_size(self) -> tuple[int, int]:
        if self._size:
            return self._size
        out = self.shell("wm", "size")
        sizes = re.findall(r"(\d+)x(\d+)", out)
        if not sizes:
            raise AdbError(f"读不到屏幕分辨率: {out.strip()}")
        w, h = map(int, sizes[-1])
        self._size = (w, h)
        return self._size

    def screen_on(self) -> bool:
        out = self.shell("dumpsys", "power")
        m = re.search(r"mWakefulness=(\w+)", out)
        return bool(m and m.group(1).lower() == "awake")

    def wake(self):
        if not self.screen_on():
            self.shell("input", "keyevent", "KEYCODE_WAKEUP")
            time.sleep(0.6)
        # 无密码的锁屏可以直接划掉；有密码时这里无效，后面 launch 检测会报 NeedUnlock
        try:
            self.shell("wm", "dismiss-keyguard")
        except AdbError:
            pass
        try:
            self.shell("cmd", "statusbar", "collapse")
        except AdbError:
            pass

    def stay_awake(self):
        """USB 连接期间保持常亮（拔线后失效，不改系统设置）。"""
        try:
            self.shell("svc", "power", "stayon", "usb")
        except AdbError:
            pass

    def tap(self, x: int, y: int):
        self.shell("input", "tap", int(x), int(y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 350):
        self.shell("input", "swipe", int(x1), int(y1), int(x2), int(y2), int(duration_ms))

    def key(self, code: str):
        self.shell("input", "keyevent", code)

    def back(self):
        self.key("KEYCODE_BACK")

    def home(self):
        self.key("KEYCODE_HOME")

    # ---------------- apps ----------------
    def foreground_package(self) -> str:
        out = self.shell("dumpsys", "window")
        for key in ("mCurrentFocus", "mFocusedApp"):
            m = re.search(key + r"=.*?([a-zA-Z][\w.]*)/[\w.$]+", out)
            if m:
                return m.group(1)
        return ""

    def current_component(self) -> tuple[str, str]:
        """返回 (包名, Activity 全名)，读不到就返回空。"""
        out = self.shell("dumpsys", "window")
        m = re.search(r"mCurrentFocus=Window\{[^}]*?\s([\w.]+)/([\w.$]+)\}", out)
        if not m:
            m = re.search(r"mFocusedApp=.*?\s([\w.]+)/([\w.$]+)", out)
        return (m.group(1), m.group(2)) if m else ("", "")

    def resolve_activity(self, package: str) -> str:
        try:
            out = self.shell("cmd", "package", "resolve-activity", "--brief",
                             "-c", "android.intent.category.LAUNCHER", package)
        except AdbError:
            return ""
        lines = [line.strip() for line in out.splitlines() if line.strip()]
        for line in reversed(lines):
            if "/" in line and line.startswith(package):
                return line
        return ""

    def launch(self, package: str, wait: int = 12) -> bool:
        """启动 App 并等待它到前台。返回 False 表示超时（可能被锁屏或弹窗挡住）。"""
        self.require_online()
        comp = self.resolve_activity(package)
        if comp:
            self.shell("am", "start", "-n", comp, "-a", "android.intent.action.MAIN",
                       "-c", "android.intent.category.LAUNCHER")
        else:
            self.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if self.foreground_package() == package:
                return True
            time.sleep(0.5)
        return False

    def force_stop(self, package: str):
        try:
            self.shell("am", "force-stop", package)
        except AdbError:
            pass

    def installed_packages(self) -> set[str]:
        out = self.shell("pm", "list", "packages")
        return {line.split(":", 1)[1].strip() for line in out.splitlines() if ":" in line}

    # ---------------- capture ----------------
    def screenshot(self, path: str) -> bool:
        data = self._exec(["exec-out", "screencap", "-p"], timeout=40, binary=True)
        if not data.startswith(b"\x89PNG"):
            # 个别机型 exec-out 会混入 CRLF，退回设备端落盘再 pull
            self.shell("screencap", "-p", "/sdcard/_coinbot_cap.png")
            data = self._exec(["exec-out", "cat", "/sdcard/_coinbot_cap.png"],
                              timeout=40, binary=True)
            if not data.startswith(b"\x89PNG"):
                return False
        with open(path, "wb") as fh:
            fh.write(data)
        return True

    def dump_ui_xml(self) -> str:
        last = ""
        for attempt in range(3):
            remote = "/sdcard/_coinbot_ui.xml"
            try:
                last = self.shell("uiautomator", "dump", remote, timeout=25)
            except AdbError as exc:
                last = str(exc)
            if "dumped" in last.lower() or "hierarchy" in last.lower():
                data = self._exec(["exec-out", "cat", remote], timeout=25, binary=True)
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = data.decode("utf-8", "replace")
                if text.lstrip().startswith("<?xml"):
                    return text
            time.sleep(0.8)
        raise AdbError(f"uiautomator dump 失败: {last.strip()[:200]}")
