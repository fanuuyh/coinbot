"""Run the real dashboard with synthetic data and no device access."""

from types import SimpleNamespace

from flask import Response

from coinbot.dashboard import create_app


PREVIEW = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 260">
<rect width="120" height="260" fill="#1c202e"/>
<rect x="46" y="9" width="28" height="6" rx="3" fill="#585e73"/>
<circle cx="60" cy="107" r="22" fill="#f5b544"/>
<path d="M54 96h12m-12 9h12m-12 9h12" stroke="#714019" stroke-width="2" stroke-linecap="round"/>
<text x="60" y="156" fill="#c9cddd" font-size="11" font-family="sans-serif" text-anchor="middle">演示预览</text>
</svg>"""


def demo_device(number, alias, app_name, state, note, elapsed, credited):
    first = number == 1
    return {
        "serial": f"EXAMPLE-ANDROID-{number:02d}", "alias": alias, "state": state, "reason": "",
        "app_name": app_name, "note": note, "phase": "initial" if first else "ads",
        "app_budget": 360, "app_elapsed": elapsed, "app_remaining": 360 - elapsed,
        "round": 1 if first else 2, "apps_done": number, "apps_total": 4,
        "swipes": 14 + number * 3, "clicks": 8 + number, "rewards": number + 3,
        "rewards_unverified": number - 1, "coins_credited": credited, "errors": 0,
        "coins_target": 0, "coins_pending": 0,
    }


def main():
    devices = [
        demo_device(1, "示例手机 A", "快手极速版", "running", "演示 · 看视频赚金币", 180, 1280),
        demo_device(2, "示例手机 B", "抖音极速版", "paused", "演示 · 等待恢复", 80, 906),
        demo_device(3, "示例手机 C", "番茄畅听", "running", "演示 · 等下一轮检查", 270, 520),
    ]
    orchestrator = SimpleNamespace(
        snapshot=lambda: {"observe": False, "uptime": 391, "devices": devices},
        find=lambda serial: None,
        stop=lambda: None,
    )
    app = create_app(orchestrator)
    app.view_functions["screen"] = lambda serial: Response(PREVIEW, mimetype="image/svg+xml")
    app.run(host="127.0.0.1", port=18781, use_reloader=False)


if __name__ == "__main__":
    main()
