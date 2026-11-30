from __future__ import annotations

import subprocess
import sys

from coinbot.config import Config, ConfigError


def listening_pids(port: int) -> set[str]:
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    pids: set[str] = set()
    for line in out.splitlines():
        if f":{port}" in line and "LISTENING" in line.upper():
            parts = line.split()
            if parts and parts[-1].isdigit():
                pids.add(parts[-1])
    return pids


def is_python(pid: str) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout.lower()
    return "python" in out


def command_line(pid: str) -> str:
    ps = f'(Get-CimInstance Win32_Process -Filter "ProcessId={pid}").CommandLine'
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout
    return out.strip()


def is_our_runner(pid: str) -> bool:
    if not is_python(pid):
        return False
    cmd = command_line(pid).lower()
    return "run.py" in cmd or "coinbot" in cmd


def parent_pid(pid: str) -> str:
    ps = (f'(Get-CimInstance Win32_Process -Filter "ProcessId={pid}")'
          f' | Select-Object -ExpandProperty ParentProcessId')
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout
    return out.strip()


def close_parent_console(pid: str):
    """如果父进程是 start.bat 的 cmd 窗口，一起关掉。"""
    ppid = parent_pid(pid)
    if not ppid.isdigit():
        return
    cmdline = command_line(ppid).lower()
    if "start.bat" in cmdline:
        subprocess.run(["taskkill", "/PID", ppid, "/T", "/F"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")


def main() -> int:
    try:
        port = int(Config.load().get("runtime.dashboard_port", 18765))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    pids = listening_pids(port)
    if not pids:
        print(f"端口 {port} 没有在运行的任务。")
        return 0
    killed = 0
    for pid in pids:
        if not is_our_runner(pid):
            print(f"端口 {port} 被其他程序占用（PID {pid}），没有动它。")
            continue
        r = subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        if r.returncode == 0:
            print(f"已停止工作台（PID {pid}）。")
            killed += 1
            close_parent_console(pid)
        else:
            print(f"停止失败：{r.stderr.strip() or r.stdout.strip()}")
    return 0 if killed or not pids else 1


if __name__ == "__main__":
    sys.exit(main())
