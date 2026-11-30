from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, Response, jsonify, request
from PIL import Image

from .orchestrator import Orchestrator

PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>金币任务工作台</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; background:#0e1014; color:#e6e8ee;
         font:14px/1.5 "Microsoft YaHei", system-ui, sans-serif; }
  header { display:flex; align-items:center; gap:16px; padding:18px 24px;
           border-bottom:1px solid #232733; position:sticky; top:0; background:#0e1014ee;
           backdrop-filter:blur(6px); z-index:5; }
  h1 { font-size:17px; margin:0; letter-spacing:.5px; }
  .tag { font-size:12px; padding:2px 10px; border-radius:99px; border:1px solid #2c3242; color:#9aa4b8; }
  .tag.live { color:#4ade80; border-color:#1f5136; background:#10231a; }
  .tag.obs { color:#f5b544; border-color:#54401a; background:#221a0d; }
  .grow { flex:1; }
  button { font:inherit; cursor:pointer; border-radius:8px; border:1px solid #2c3242;
           background:#1a1e27; color:#dfe3ec; padding:6px 14px; transition:.15s; }
  button:hover { border-color:#4a5163; background:#222836; }
  button.warn { border-color:#5a2b2b; color:#fca5a5; }
  button.warn:hover { background:#2a1414; }
  button.go { border-color:#1f5136; color:#86efac; }
  button.go:hover { background:#10231a; }
  main { padding:22px 24px 60px; display:grid; gap:18px;
         grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); }
  .card { background:#151821; border:1px solid #232733; border-radius:14px; overflow:hidden;
          display:flex; flex-direction:column; }
  .card-top { display:flex; align-items:center; gap:10px; padding:14px 16px 10px; }
  .name { font-weight:600; font-size:15px; }
  .serial { font-size:11px; color:#69718a; font-family:Consolas, monospace; }
  .pill { margin-left:auto; font-size:12px; padding:3px 10px; border-radius:99px; font-weight:600; }
  .s-running { background:#10231a; color:#4ade80; }
  .s-paused  { background:#2a220f; color:#f5b544; }
  .s-error   { background:#2a1414; color:#f87171; }
  .s-stopped { background:#1c1f28; color:#8b93a7; }
  .s-finished{ background:#0f1f2d; color:#60a5fa; }
  .s-idle    { background:#1c1f28; color:#8b93a7; }
  .body { padding:0 16px 14px; display:flex; gap:14px; }
  .info { flex:1; min-width:0; }
  .app { font-size:14px; color:#fff; margin-bottom:2px; }
  .note { font-size:12px; color:#8b93a7; height:36px; overflow:hidden; }
  .bar { height:6px; background:#222736; border-radius:4px; overflow:hidden; margin:8px 0 6px; }
  .bar > i { display:block; height:100%; background:linear-gradient(90deg,#f5b544,#f97316);
             transition:width 1s linear; }
  .meta { font-size:11px; color:#69718a; display:flex; justify-content:space-between; }
  .shot { width:104px; flex:0 0 104px; border-radius:10px; border:1px solid #232733;
          background:#0b0d12; object-fit:cover; aspect-ratio:9/19; }
  .stats { display:grid; grid-template-columns:repeat(6,1fr); gap:5px; padding:2px 16px 14px; }
  .stat { background:#11141c; border:1px solid #1e2330; border-radius:8px; padding:6px 4px; text-align:center; }
  .stat b { display:block; font-size:14px; color:#e9ecf3; }
  .stat span { font-size:10px; color:#69718a; }
  .actions { display:flex; gap:8px; padding:0 16px 16px; }
  .actions button { flex:1; }
  .empty { color:#69718a; padding:40px; }
  footer { position:fixed; bottom:0; left:0; right:0; padding:8px 24px; font-size:11px;
           color:#4d5468; background:#0e1014ee; border-top:1px solid #1a1e27; }
</style>
</head>
<body>
<header>
  <h1>金币任务工作台</h1>
  <span id="mode" class="tag">--</span>
  <span id="uptime" class="tag">--</span>
  <span class="grow"></span>
  <button id="stopAll" class="warn">全部停止</button>
</header>
<main id="grid"></main>
<footer>纯 ADB 读屏 · 三台并行 · 单台可暂停 · 数据只在本机</footer>
<script>
const REFRESH = __REFRESH__;
const grid = document.getElementById('grid');
let cards = {};

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}

function build(d) {
  const card = el('div', 'card');
  card.id = 'card-' + d.serial;
  const top = el('div', 'card-top');
  const left = el('div');
  left.appendChild(el('div', 'name', d.alias));
  left.appendChild(el('div', 'serial', d.serial));
  top.appendChild(left);
  const pill = el('span', 'pill', '--');
  top.appendChild(pill);
  card.appendChild(top);

  const body = el('div', 'body');
  const info = el('div', 'info');
  const app = el('div', 'app', '未开始');
  const note = el('div', 'note', '');
  const bar = el('div', 'bar');
  const fill = el('i');
  fill.style.width = '0%';
  bar.appendChild(fill);
  const meta = el('div', 'meta');
  const remain = el('span', '', '');
  const rounds = el('span', '', '');
  meta.appendChild(remain); meta.appendChild(rounds);
  info.append(app, note, bar, meta);
  const img = el('img', 'shot');
  img.alt = 'screen';
  body.append(info, img);
  card.appendChild(body);

  const stats = el('div', 'stats');
  const keys = [['swipes','滑动'],['clicks','点击'],['rewards','到账笔数'],['rewards_unverified','待核实'],
                ['coins_credited','本次到账'],['errors','错误']];
  const vals = {};
  keys.forEach(([k, label]) => {
    const s = el('div', 'stat');
    if (k === 'coins_credited') s.title = '本次运行通过应用余额核实的金币总数';
    if (k === 'rewards_unverified') s.title = '已尝试领取，金币入账仍待核实的笔数';
    const b = el('b', '', '0'); const sp = el('span', '', label);
    s.append(b, sp); stats.appendChild(s); vals[k] = b;
  });
  card.appendChild(stats);

  const actions = el('div', 'actions');
  const pause = el('button', 'warn', '暂停');
  const resume = el('button', 'go', '恢复');
  pause.onclick = () => act(d.serial, 'pause');
  resume.onclick = () => act(d.serial, 'resume');
  actions.append(pause, resume);
  card.appendChild(actions);

  card._ui = { pill, app, note, fill, remain, rounds, img, vals, pause, resume, body };
  return card;
}

async function act(serial, action) {
  await fetch('/api/device/' + serial + '/' + action, {method:'POST'});
  tick();
}

document.getElementById('stopAll').onclick = async () => {
  if (!confirm('停止全部设备？')) return;
  await fetch('/api/stop', {method:'POST'});
  tick();
};

function apply(card, d) {
  const u = card._ui;
  u.pill.textContent = ({running:'运行中', paused:'已暂停', stopped:'已停止',
                         finished:'运行结束', error:'异常', idle:'待机'})[d.state] || d.state;
  u.pill.className = 'pill s-' + d.state;
  u.app.textContent = d.app_name ? (d.app_name + (d.state === 'paused' ? '（暂停）' : '')) : '未开始';
  u.note.textContent = d.reason ? ('⚠ ' + d.reason) : d.note;
  u.note.title = [d.coins_pending ? ('活动待领 ' + d.coins_pending + ' 金币') : '',
                  d.coins_target ? ('活动进度 ' + d.activity_progress) : ''].filter(Boolean).join(' · ');
  const pct = d.app_budget ? Math.min(100, d.app_elapsed / d.app_budget * 100) : 0;
  u.fill.style.width = pct + '%';
  u.remain.textContent = d.app_budget ? ('剩余 ' + Math.floor(d.app_remaining/60) + '分' + (d.app_remaining%60) + '秒') : '';
  const phase = d.phase === 'ads' ? '广告循环 · ' : d.phase === 'initial' ? '每日任务 · ' : '';
  u.rounds.textContent = d.round ? (phase + '第 ' + d.round + ' 轮 · 已检查 ' + d.apps_done + '/' + d.apps_total) : '';
  for (const k in u.vals) u.vals[k].textContent = d[k];
  u.pause.disabled = ['paused','stopped','finished','error'].includes(d.state);
  u.resume.disabled = d.state !== 'paused';
  if (d.state === 'running' || d.state === 'paused') {
    const t = Date.now();
    if (!u.img.dataset.at || t - Number(u.img.dataset.at) > 4500) {
      u.img.dataset.at = t;
      u.img.src = '/api/screen/' + d.serial + '?t=' + t;
    }
  }
}

async function tick() {
  try {
    const r = await fetch('/api/state');
    const data = await r.json();
    document.getElementById('mode').textContent = data.observe ? '观察模式（不点击）' : '自动模式';
    document.getElementById('mode').className = 'tag ' + (data.observe ? 'obs' : 'live');
    const m = Math.floor(data.uptime/60), s = data.uptime%60;
    document.getElementById('uptime').textContent = '已运行 ' + m + '分' + s + '秒';
    data.devices.forEach(d => {
      let card = cards[d.serial];
      if (!card) { card = build(d); cards[d.serial] = card; grid.appendChild(card); }
      apply(card, d);
    });
  } catch (e) { /* 工作台重启中，下一轮再试 */ }
}
tick();
setInterval(tick, REFRESH * 1000);
</script>
</body>
</html>
"""


def create_app(orch: Orchestrator, refresh: int = 3) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
    shots: dict[str, tuple[bytes, float]] = {}
    lock = threading.Lock()

    @app.before_request
    def check_action_origin():
        if request.method == "POST":
            origin = request.headers.get("Origin")
            unsafe_origin = origin not in (None, request.host_url.rstrip("/"))
            if unsafe_origin or request.headers.get("Sec-Fetch-Site") == "cross-site":
                return jsonify({"ok": False, "error": "invalid origin"}), 403

    @app.get("/")
    def index():
        return PAGE.replace("__REFRESH__", str(refresh))

    @app.get("/api/state")
    def state():
        return jsonify(orch.snapshot())

    @app.post("/api/device/<serial>/pause")
    def pause(serial):
        w = orch.find(serial)
        if not w:
            return jsonify({"ok": False, "error": "unknown device"}), 404
        w.pause("工作台手动暂停")
        return jsonify({"ok": True})

    @app.post("/api/device/<serial>/resume")
    def resume(serial):
        w = orch.find(serial)
        if not w:
            return jsonify({"ok": False, "error": "unknown device"}), 404
        w.resume()
        return jsonify({"ok": True})

    @app.post("/api/stop")
    def stop_all():
        orch.stop()
        return jsonify({"ok": True})

    @app.get("/api/screen/<serial>")
    def screen(serial):
        w = orch.find(serial)
        if not w or w.ui is None:
            return Response(status=204)
        now = time.time()
        with lock:
            cached = shots.get(serial)
        if cached and now - cached[1] < 4:
            return Response(cached[0], mimetype="image/jpeg")
        try:
            with TemporaryDirectory(prefix="coinbot-preview-") as folder:
                png = Path(folder) / "screen.png"
                if not w.ui.screenshot(str(png)):
                    return Response(status=204)
                with Image.open(png) as screenshot:
                    screenshot.thumbnail((360, 780))
                    out = io.BytesIO()
                    screenshot.convert("RGB").save(out, "JPEG", quality=78)
            data = out.getvalue()
            with lock:
                shots[serial] = (data, now)
            return Response(data, mimetype="image/jpeg")
        except Exception:
            return Response(status=204)

    return app
