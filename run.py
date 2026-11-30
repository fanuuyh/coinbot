from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import threading
import time
import webbrowser

from coinbot import apps
from coinbot.adb import Adb, AdbError, DeviceOffline
from coinbot.config import Config, ConfigError
from coinbot.dashboard import create_app
from coinbot.logging_setup import setup
from coinbot.orchestrator import Orchestrator

def load_cfg(path: str | None) -> Config:
    return Config.load(path)


def cmd_doctor(args):
    cfg = load_cfg(args.config)
    if not cfg.devices:
        print("没有已启用的设备。请填写设备序列号，再将 enabled 设为 true。")
        return 2
    try:
        out = subprocess.run(["adb", "version"], capture_output=True, text=True, timeout=10)
        first = (out.stdout or out.stderr).strip().splitlines()[0]
        print(f"adb: {first}")
    except Exception as exc:
        print(f"adb: 不可用 ({exc})")
        return 1

    print(f"目标 App: {', '.join(a['id'] for a in cfg.app_cfgs)}")
    failures = 0
    for dev in cfg.devices:
        adb = Adb(dev["serial"])
        alias = dev.get("alias") or dev["serial"]
        try:
            state = adb.get_state()
            if state != "device":
                print(f"\n[{alias}] {dev['serial']}  状态: {state}  <-- 需要检查 USB/授权")
                failures += 1
                continue
            w, h = adb.screen_size()
            on = adb.screen_on()
            pkgs = adb.installed_packages()
            have, missing = [], []
            for app_id in cfg.app_order:
                pkg = apps.package(app_id)
                (have if pkg in pkgs else missing).append(apps.name(app_id))
            print(f"\n[{alias}] {dev['serial']}")
            print(f"  状态: 在线   屏幕: {w}x{h}   亮屏: {'是' if on else '否'}")
            print(f"  已装: {len(have)}/{len(have) + len(missing)}  ({', '.join(have)})")
            if missing:
                print(f"  缺少: {', '.join(missing)}")
        except (AdbError, DeviceOffline) as exc:
            print(f"\n[{alias}] {dev['serial']}  错误: {exc}")
            failures += 1
    return 0 if failures == 0 else 2


def cmd_dump(args):
    cfg = load_cfg(args.config)
    serial = args.serial or cfg.devices[0]["serial"]
    adb = Adb(serial)
    print(f"读取 {serial} 当前界面…")
    from coinbot.ui import Ui
    ui = Ui(adb, cfg.data)
    tree = ui.dump()
    backup = "uiautomator2" if ui.d else "adb uiautomator"
    print(f"取树通道: {backup}")
    texts = [t for t in tree.texts() if t.strip()]
    if args.grep:
        print(f"\n匹配「{args.grep}」的节点：")
        for n in tree.find_all(contains=args.grep):
            print(f"  {n.label[:40]!r:44} {str(n.bounds):28} clickable={n.clickable} rid={n.rid.split('/')[-1][:30]}")
        return
    print(f"\n文案 {len(texts)} 条：")
    for t in texts[:120]:
        print("  " + t.replace("\n", " ")[:80])
    print("\n可点击元素：")
    for n in ui.visible_clickable(60):
        print(f"  {n.label[:28]!r:32} {str(n.bounds):28} rid={n.rid.split('/')[-1][:30]}")


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def cmd_run(args):
    cfg = load_cfg(args.config)
    if args.minutes:
        cfg.data.setdefault("budget", {})["per_app_seconds"] = int(args.minutes * 60)
        for app in cfg.app_cfgs:
            app["minutes"] = args.minutes
    if args.rounds is not None:
        cfg.data.setdefault("schedule", {})["rounds"] = args.rounds
    elif args.observe and cfg.continuous_ads:
        cfg.data.setdefault("schedule", {})["rounds"] = 1
    serials = args.serial or None
    only_apps = [a.strip() for a in args.apps.split(",") if a.strip()] if args.apps else None
    if args.resume_at:
        if args.observe or not cfg.continuous_ads:
            print("接续功能需要持续广告模式。")
            return 2
        known_serials = {d["serial"] for d in cfg.devices if not serials or d["serial"] in serials}
        selected_apps = {a for a in cfg.app_order if not only_apps or a in only_apps}
        resume_at = {}
        for value in args.resume_at:
            serial, _, point = value.partition("=")
            if serial not in known_serials or serial in resume_at or point not in selected_apps | {"ads"}:
                print("接续位置无效，请使用设备序列号=应用 ID，或设备序列号=ads。")
                return 2
            resume_at[serial] = point
        cfg.data.setdefault("schedule", {})["resume_at"] = resume_at

    port = args.port or int(cfg.get("runtime.dashboard_port", 18765))
    url = f"http://127.0.0.1:{port}"
    # 已经有一份在跑：不要再起一套自动化（会重复点击）
    if not args.no_dashboard and port_in_use(port):
        print(f"工作台已经在运行：{url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    log_dir = setup(cfg.log_dir)
    orch = Orchestrator(cfg, observe=args.observe, serials=serials,
                        only_apps=only_apps, log_dir=log_dir)
    if not orch.workers:
        print("没有匹配的设备")
        return 1

    print(f"启动 {len(orch.workers)} 台设备：{', '.join(w.alias for w in orch.workers)}")
    rounds_label = "每天先跑每日任务，再持续跑广告" if cfg.continuous_ads else cfg.get("schedule.rounds", 1)
    print(f"模式：{'观察（不点击、不滑动）' if args.observe else '自动'}；每 App "
          f"{cfg.get('budget.per_app_seconds', 600)} 秒；轮次 {rounds_label}")
    orch.start()

    if args.no_dashboard:
        try:
            while orch.alive():
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n停止中…")
        finally:
            orch.stop()
        for w in orch.workers:
            s = w.snapshot()
            print(f"[{s['alias']}] {s['state']}  滑动 {s['swipes']}  点击 {s['clicks']}  "
                  f"领奖 {s['rewards']}  错误 {s['errors']}")
        return 0

    refresh = int(cfg.get("runtime.dashboard_refresh", 3))
    app = create_app(orch, refresh=refresh)
    print(f"工作台: {url}  (Ctrl+C 停止)")
    if not args.no_browser:
        threading.Timer(2.5, lambda: webbrowser.open(url)).start()
    try:
        app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        pass
    finally:
        orch.stop()
    return 0


def cmd_snap(args):
    cfg = load_cfg(args.config)
    serial = args.serial or cfg.devices[0]["serial"]
    adb = Adb(serial)
    folder = cfg.log_dir / "shots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{serial}_{time.strftime('%Y%m%d_%H%M%S')}.png"
    if adb.screenshot(str(path)):
        print(path)
        return 0
    print("截图失败")
    return 1


def main(argv=None):
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("金币任务工作台")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="三台手机金币任务编排（纯 ADB）")
    parser.add_argument("--config", help="配置文件路径，默认读取 COINBOT_CONFIG 或 config.yaml")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("doctor", help="检查 adb、设备、屏幕、App 安装情况")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("dump", help="打印当前界面的文案与可点击元素（调选择器用）")
    p.add_argument("--serial")
    p.add_argument("--grep", help="只看包含该文案的节点")
    p.set_defaults(func=cmd_dump)

    p = sub.add_parser("snap", help="截一张当前屏幕")
    p.add_argument("--serial")
    p.set_defaults(func=cmd_snap)

    p = sub.add_parser("run", help="开始跑任务")
    p.add_argument("--observe", action="store_true", help="只观察不操作")
    p.add_argument("--serial", action="append", help="只跑指定设备，可重复")
    p.add_argument("--apps", help="只跑指定 App，逗号分隔")
    p.add_argument("--minutes", type=float, help="每个 App 的分钟数")
    p.add_argument("--rounds", type=int, help="轮次，0 为无限")
    p.add_argument("--resume-at", action="append", metavar="SERIAL=APP",
                   help="接续首轮时指定该设备当前应用，首轮结束用 ads，可重复")
    p.add_argument("--no-dashboard", action="store_true", help="不开网页工作台")
    p.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    p.add_argument("--port", type=int)
    p.set_defaults(func=cmd_run)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
