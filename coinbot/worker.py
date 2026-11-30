from __future__ import annotations

import logging
import random
import threading
import time
import traceback
from datetime import date
from pathlib import Path

from . import apps, safety
from .adb import Adb, DeviceOffline, NeedUnlock
from .ui import Ui

log = logging.getLogger("worker")


class Worker(threading.Thread):
    """一台设备一个线程：按顺序跑 App，可单独暂停/恢复。"""

    def __init__(self, device: dict, cfg, observe: bool = False,
                 log_dir: Path | None = None, only_apps: list[str] | None = None):
        super().__init__(name=f"dev-{device.get('alias') or device['serial']}", daemon=True)
        self.device = device
        self.serial = device["serial"]
        self.alias = device.get("alias") or self.serial[-6:]
        self.cfg = cfg
        self.observe = observe
        self.log_dir = Path(log_dir or "logs")
        self.only_apps = only_apps
        self.app_ids = [a for a in cfg.app_order if not only_apps or a in only_apps]
        self.stopped_ad_apps: set[str] = set()

        self.pause_event = threading.Event()
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.adb: Adb | None = None
        self.ui: Ui | None = None
        self.log = logging.getLogger(f"dev.{self.alias}")

        now = time.time()
        self.state = {
            "serial": self.serial,
            "alias": self.alias,
            "state": "idle",
            "reason": "",
            "app_id": "",
            "app_name": "",
            "app_started": 0.0,
            "app_budget": 0,
            "swipes": 0,
            "clicks": 0,
            "checkins": 0,
            "rewards": 0,
            "rewards_unverified": 0,
            "coins_credited": 0,
            "coins_pending": 0,
            "coins_today": 0,
            "coins_target": 0,
            "apps_done": 0,
            "apps_total": len(self.app_ids),
            "errors": 0,
            "round": 0,
            "phase": "",
            "note": "等待启动",
            "note_at": now,
            "installed": [],
            "started_at": now,
        }

    # ---------------- controls ----------------
    def pause(self, reason: str = "手动暂停"):
        with self.lock:
            if self.state["state"] == "stopped":
                return
            self.state["state"] = "paused"
            self.state["reason"] = reason
        self.pause_event.set()
        self.log.warning("暂停: %s", reason)

    def resume(self):
        with self.lock:
            if self.stop_event.is_set():
                return
            self.state["state"] = "running"
            self.state["reason"] = ""
        self.pause_event.clear()
        self.log.info("恢复")

    def stop(self):
        self.stop_event.set()
        self.pause_event.set()
        with self.lock:
            if self.state["state"] not in ("finished", "error"):
                self.state["state"] = "stopped"
                self.state["reason"] = "手动停止"

    def gate(self):
        if self.stop_event.is_set():
            raise safety.StopRun()
        while self.pause_event.is_set():
            if self.stop_event.is_set():
                raise safety.StopRun()
            time.sleep(0.3)

    # ---------------- stats ----------------
    def note(self, text: str):
        with self.lock:
            self.state["note"] = text
            self.state["note_at"] = time.time()

    def count_swipe(self):
        with self.lock:
            self.state["swipes"] += 1

    def count_click(self):
        with self.lock:
            self.state["clicks"] += 1

    def mark_checkin(self):
        with self.lock:
            self.state["checkins"] += 1

    def mark_reward(self, coins: int):
        with self.lock:
            self.state["rewards"] += 1
            self.state["coins_credited"] += coins

    def mark_unverified_reward(self):
        with self.lock:
            self.state["rewards_unverified"] += 1

    def set_coins(self, value: int):
        with self.lock:
            self.state["coins_pending"] = value

    def set_progress(self, today: int, target: int):
        with self.lock:
            self.state["coins_today"] = today
            self.state["coins_target"] = target

    def snapshot(self) -> dict:
        with self.lock:
            snap = dict(self.state)
        now = time.time()
        if snap["app_started"] and snap["state"] == "running":
            snap["app_elapsed"] = int(now - snap["app_started"])
            snap["app_remaining"] = max(0, snap["app_budget"] - snap["app_elapsed"])
        else:
            snap["app_elapsed"] = 0
            snap["app_remaining"] = snap["app_budget"]
        snap["uptime"] = int(now - snap["started_at"])
        snap["activity_progress"] = (f"{snap['coins_today']}/{snap['coins_target']}"
                                     if snap["coins_target"] else "0")
        # Browsers with the old card still open poll this key for the saved coins.
        snap["coins_progress"] = str(snap["coins_credited"])
        return snap

    # ---------------- helpers ----------------
    def screenshot(self, tag: str = "error") -> str:
        if self.ui is None:
            return ""
        folder = self.log_dir / "shots"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.alias}_{tag}_{time.strftime('%Y%m%d_%H%M%S')}.png"
        try:
            if self.ui.screenshot(str(path)):
                self.log.info("截图: %s", path)
                return str(path)
        except Exception as exc:  # 截图失败不影响主流程
            self.log.warning("截图失败: %s", exc)
        return ""

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.gate()
            time.sleep(min(0.5, max(0, end - time.monotonic())))

    def handle_offline(self, exc: Exception):
        self.pause(f"设备离线：{exc}")
        if self.cfg.get("safety.screenshot_on_error", True):
            pass  # 离线时截图一定失败，不做
        while not self.stop_event.is_set():
            try:
                if self.adb and self.adb.online():
                    break
            except Exception:
                pass
            time.sleep(5)
        if self.stop_event.is_set():
            return
        if self.cfg.get("safety.auto_resume", True):
            self.note("设备重新上线，继续")
            self.resume()
        else:
            self.gate()

    def run_app(self, app_id: str, *, ads_only: bool = False) -> bool:
        cls = apps.get(app_id)
        if cls is None:
            self.log.warning("未知 App: %s", app_id)
            return False
        seconds = self.cfg.budget_for(app_id)
        with self.lock:
            if self.stop_event.is_set():
                raise safety.StopRun()
            self.state.update(app_id=app_id, app_name=cls.name, app_started=time.time(),
                              app_budget=seconds, state="running", reason="",
                              coins_pending=0, coins_today=0, coins_target=0)
        self.log.info("=== %s %s，预算 %ss ===", cls.name, "广告循环" if ads_only else "开始", seconds)
        self.note(f"{cls.name} 启动中")
        adapter = cls(self.ui, self, self.cfg)
        try:
            adapter.run(seconds, ads_only=ads_only)
            self.log.info("=== %s 完成 ===", cls.name)
            with self.lock:
                self.state["apps_done"] += 1
            return True
        except safety.SafetyStop as exc:
            self.note(f"{cls.name} 命中风控字样「{exc}」，已暂停")
            self.screenshot("safety")
            self.pause(f"安全拦截：{exc}（请人工检查）")
            self.gate()
            return False
        except NeedUnlock:
            self.screenshot("lock")
            self.pause("手机已锁定，需要手动解锁")
            self.gate()
            return False
        except DeviceOffline as exc:
            self.handle_offline(exc)
            return False
        except safety.StopRun:
            raise
        except Exception as exc:
            self.log.exception("%s 异常", cls.name)
            with self.lock:
                self.state["errors"] += 1
            self.note(f"{cls.name} 出错：{exc}")
            if self.cfg.get("safety.screenshot_on_error", True):
                self.screenshot("error")
            if self.state["errors"] >= int(self.cfg.get("safety.max_consecutive_errors", 3)):
                self.pause(f"连续出错 {self.state['errors']} 次，需要人工检查")
                self.gate()
            return False

    # ---------------- main ----------------
    def run(self):
        rounds = int(self.cfg.get("schedule.rounds", 1) or 0)
        repeat_ads = self.cfg.continuous_ads and not self.observe
        resume_at = self.cfg.get("schedule.resume_at", {}).get(self.serial) if repeat_ads else None
        plan_day = date.today() if repeat_ads else None
        try:
            self.adb = Adb(self.serial)
            self.adb.require_online()
            self.ui = Ui(self.adb, self.cfg.data)
            self.adb.wake()
            self.adb.stay_awake()
            installed = self.adb.installed_packages()
            installed_apps = [a for a in self.app_ids if apps.package(a) in installed]
            with self.lock:
                self.state["installed"] = installed_apps
                self.state["apps_total"] = len(installed_apps)
                self.state["state"] = "running"
                self.state["note"] = "已连接"
            self.log.info("设备在线 %s", self.serial)
            for app_id in self.app_ids:
                if app_id not in installed_apps:
                    self.log.info("跳过 %s（未安装）", apps.name(app_id))

            r = 1 if resume_at == "ads" else 0
            initial_apps = installed_apps
            if resume_at in self.app_ids:
                remaining_apps = self.app_ids[self.app_ids.index(resume_at):]
                initial_apps = [app_id for app_id in installed_apps if app_id in remaining_apps]
                self.log.info("从 %s 接续首轮任务", apps.name(resume_at))
            while installed_apps and not self.stop_event.is_set() and (rounds == 0 or r < rounds):
                self.gate()
                today = date.today() if repeat_ads else None
                day_changed = today != plan_day
                if day_changed:
                    self.log.info("日期切换至 %s，执行每日任务", today)
                    plan_day = today
                r += 1
                ads_only = repeat_ads and r > 1 and not day_changed
                round_apps = initial_apps if r == 1 and not day_changed else installed_apps
                completed = len(installed_apps) - len(round_apps)
                phase = "ads" if ads_only else "initial"
                with self.lock:
                    previous_phase = self.state["phase"]
                    self.state.update(round=r, phase=phase if repeat_ads else "", apps_done=completed)
                if ads_only and previous_phase != "ads":
                    self.log.info("进入持续广告循环")
                for app_id in round_apps:
                    self.gate()
                    if repeat_ads and date.today() != plan_day:
                        break
                    self.run_app(app_id, ads_only=ads_only)
                more_rounds = not self.stop_event.is_set() and (rounds == 0 or r < rounds)
                if more_rounds and (not repeat_ads or (ads_only and date.today() == plan_day)):
                    lo, hi = self.cfg.timing("cycle_pause", (90, 180))
                    with self.lock:
                        self.state.update(app_started=0.0, app_budget=0)
                    self.note("等下一轮广告检查" if ads_only else "本轮结束，休息中")
                    self._sleep(random.uniform(lo, hi))
            if not self.stop_event.is_set():
                with self.lock:
                    self.state["state"] = "finished"
                    self.state["reason"] = ""
                    self.state["note"] = "本轮运行结束，领奖按已核实的结果计数"
                self.log.info("全部轮次运行结束")
        except safety.StopRun:
            with self.lock:
                self.state["state"] = "stopped"
            self.log.info("已停止")
        except DeviceOffline as exc:
            self.handle_offline(exc)
            with self.lock:
                self.state["state"] = "paused"
                self.state["reason"] = f"设备离线：{exc}"
        except NeedUnlock:
            with self.lock:
                self.state["state"] = "paused"
                self.state["reason"] = "手机已锁定，需要手动解锁"
            self.log.warning("需要解锁")
        except Exception as exc:
            self.log.error("设备线程异常: %s\n%s", exc, traceback.format_exc())
            with self.lock:
                self.state["state"] = "error"
                self.state["reason"] = str(exc)
                self.state["note"] = f"异常：{exc}"
