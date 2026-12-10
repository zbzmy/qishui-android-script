# -*- coding: utf-8 -*-
"""
汽水音乐自动领时长 — 本机控制面板
================================
在电脑上跑一个网页控制台，通过局域网连平板（AScript 9096），
用按钮完成：开始 / 停止 / 改参数 / 看实时日志 / 看平板实时画面。

启动：
  .\\.venv\\Scripts\\python.exe panel.py
然后浏览器打开 http://127.0.0.1:8765
"""

import base64
import json
import pathlib
import re
import threading
import time

from flask import Flask, Response, jsonify, request

from ascript_mcp import device as D

IP = "192.168.1.6"
PORT = 9096
PROJECT = "qishuiAndroid"

ROOT = pathlib.Path(__file__).resolve().parent
LOCAL_SRC = ROOT / "qishui_android" / "__init__.py"

app = Flask(__name__)

LOCK = threading.Lock()
STATE = {
    "logs": [],          # [{t, msg}]
    "success": 0,
    "running": False,
    "connected": False,
    "error": "",
    "device": {},
    "updated": 0,
}
_SEEN = set()
RUN_STARTED = 0.0        # 本轮开始时间戳：早于它的日志不再参与统计


def parse_log_time(s):
    """尽量解析设备日志时间；解析不了返回 None（不过滤）"""
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            t = time.strptime(s, fmt)
            if fmt == "%H:%M:%S":
                now = time.localtime()
                t = time.struct_time((now.tm_year, now.tm_mon, now.tm_mday,
                                      t.tm_hour, t.tm_min, t.tm_sec,
                                      now.tm_wday, now.tm_yday, now.tm_isdst))
            return time.mktime(t)
        except Exception:
            continue
    return None


# ---------------- 设备连接 ----------------
def ensure_conn():
    dev = D.get_device()
    if dev is None:
        D.connect(IP, PORT)
        dev = D.get_device()
    return dev


# ---------------- 日志采集线程 ----------------
def collector():
    while True:
        try:
            ensure_conn()
            STATE["connected"] = True
            lines = D.get_run_log(2.0) or []
            added = 0
            with LOCK:
                for item in lines:
                    msg = (item.get("msg") or "").strip()
                    if not msg:
                        continue
                    ts = parse_log_time(item.get("time"))
                    # 设备可能把上一轮的旧日志再吐一遍；早于本轮的直接丢弃
                    if ts is not None and RUN_STARTED and ts < RUN_STARTED - 300:
                        continue
                    key = (item.get("time"), msg)
                    if key in _SEEN:
                        continue
                    _SEEN.add(key)
                    STATE["logs"].append({"t": item.get("time") or "", "msg": msg})
                    added += 1
                if len(STATE["logs"]) > 600:
                    STATE["logs"] = STATE["logs"][-600:]
                    _SEEN.clear()
                    _SEEN.update((x["t"], x["msg"]) for x in STATE["logs"])

                m = None
                for x in reversed(STATE["logs"]):
                    m = re.search(r"已成功领取 (\d+) 次", x["msg"])
                    if m:
                        break
                if m:
                    STATE["success"] = int(m.group(1))

                if any(x["msg"].startswith("结束：") for x in STATE["logs"][-3:]):
                    STATE["running"] = False
            STATE["error"] = ""
            STATE["updated"] = time.time()
            if added == 0:
                time.sleep(0.4)   # 没新日志就歇一下，别空转打设备
        except Exception as e:
            STATE["connected"] = False
            STATE["error"] = "%s" % e
            time.sleep(3)


threading.Thread(target=collector, daemon=True).start()


# ---------------- 参数读写 ----------------
# name: (type, 匹配正则, 最小值, 最大值)
PARAMS = {
    "MAX_ROUNDS": (int, r"^MAX_ROUNDS\s*=\s*\d+", 1, 200),
    "MAX_IDLE_ROUNDS": (int, r"^MAX_IDLE_ROUNDS\s*=\s*\d+", 1, 50),
    "MAX_JUMP_RECOVER": (int, r"^MAX_JUMP_RECOVER\s*=\s*\d+", 1, 20),
    "AD_MAX_WAIT": (int, r"^AD_MAX_WAIT\s*=\s*\d+", 20, 180),
}


def read_params():
    text = LOCAL_SRC.read_text(encoding="utf-8")
    out = {}
    for name, (_, pat, _lo, _hi) in PARAMS.items():
        m = re.search(pat, text, re.M)
        out[name] = int(re.search(r"\d+", m.group(0)).group(0)) if m else None
    return out


def clamp_param(name, val):
    _typ, _pat, lo, hi = PARAMS[name]
    return max(lo, min(hi, int(val)))


def write_params(values):
    text = LOCAL_SRC.read_text(encoding="utf-8")
    for name, val in values.items():
        if name not in PARAMS:
            continue
        val = clamp_param(name, val)
        text = re.sub(PARAMS[name][1], "%s = %d" % (name, val), text, count=1, flags=re.M)
    LOCAL_SRC.write_text(text, encoding="utf-8")
    upload()
    return read_params()


def upload():
    ensure_conn()
    D.upload_file(PROJECT, "__init__.py", LOCAL_SRC.read_bytes())


# ---------------- 接口 ----------------
@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")


@app.get("/api/state")
def api_state():
    with LOCK:
        payload = {
            "running": STATE["running"],
            "connected": STATE["connected"],
            "success": STATE["success"],
            "error": STATE["error"],
            "logs": STATE["logs"][-120:],
            "device": STATE["device"],
        }
    return jsonify(payload)


@app.post("/api/start")
def api_start():
    global RUN_STARTED
    try:
        ensure_conn()
        try:
            D.stop_project()
        except Exception:
            pass
        time.sleep(1)
        D.upload_file(PROJECT, "__init__.py", LOCAL_SRC.read_bytes())
        D.run_project(PROJECT)
        with LOCK:
            # 清掉上一轮的日志与计数，避免旧「已成功领取 N 次 / 结束：」污染本轮
            STATE["logs"] = []
            _SEEN.clear()
            STATE["running"] = True
            STATE["success"] = 0
            STATE["error"] = ""
            RUN_STARTED = time.time()
        return jsonify({"ok": True})
    except Exception as e:
        with LOCK:
            STATE["error"] = str(e)
        return jsonify({"ok": False, "error": str(e)}), 500


@app.post("/api/stop")
def api_stop():
    try:
        ensure_conn()
        D.stop_project()
        with LOCK:
            STATE["running"] = False
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.get("/api/shot")
def api_shot():
    try:
        ensure_conn()
        r = D.screen_capture()
        data = base64.b64decode(r["base64"])
        return Response(data, mimetype="image/png")
    except Exception:
        return Response(b"", status=204)


@app.get("/api/config")
def api_config():
    return jsonify(read_params())


@app.post("/api/config")
def api_config_save():
    body = request.get_json(force=True) or {}
    try:
        vals = {k: int(v) for k, v in body.items() if k in PARAMS and str(v).strip() != ""}
        return jsonify({"ok": True, "params": write_params(vals)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.get("/api/device")
def api_device():
    try:
        ensure_conn()
        s = D.get_device_status()
        info = {
            "model": s.get("device", {}).get("model"),
            "android": s.get("system", {}).get("android_version"),
            "screen": "%sx%s" % (s.get("screen", {}).get("width_px"), s.get("screen", {}).get("height_px")),
            "battery": s.get("battery", {}).get("level"),
            "charging": s.get("battery", {}).get("is_charging"),
            "mode": s.get("run_mode", {}).get("name"),
            "running": s.get("is_script_running"),
        }
        with LOCK:
            STATE["device"] = info
        return jsonify(info)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>汽水音乐 · 自动领时长控制台</title>
<style>
:root{--bg:#0f1115;--card:#171a21;--line:#262b36;--txt:#e8ecf3;--dim:#8b95a7;--green:#2ecc71;--red:#ff5c5c;--blue:#4d9bff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{display:flex;align-items:center;gap:14px;padding:16px 24px;border-bottom:1px solid var(--line);background:#12151c}
h1{font-size:16px;margin:0;font-weight:600;letter-spacing:.5px}
.badge{font-size:12px;padding:3px 9px;border-radius:20px;border:1px solid var(--line);color:var(--dim)}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;background:var(--dim)}
.dot.on{background:var(--green);box-shadow:0 0 8px var(--green)}
.dot.off{background:var(--red)}
main{display:grid;grid-template-columns:minmax(360px,1fr) minmax(320px,420px);gap:16px;padding:18px 24px 28px;max-width:1280px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.card h2{font-size:13px;margin:0 0 12px;color:var(--dim);font-weight:600;letter-spacing:.6px;text-transform:uppercase}
.row{display:flex;gap:10px;flex-wrap:wrap}
button{cursor:pointer;border:none;border-radius:9px;padding:11px 18px;font-size:14px;font-weight:600;color:#fff;transition:.15s}
button:disabled{opacity:.4;cursor:not-allowed}
.primary{background:linear-gradient(180deg,#2ecc71,#22a75c)}
.danger{background:linear-gradient(180deg,#ff5c5c,#d63b3b)}
.ghost{background:#232833;color:var(--txt);border:1px solid var(--line)}
.stat{display:flex;gap:22px;margin-top:14px}
.stat div span{display:block;font-size:12px;color:var(--dim)}
.stat b{font-size:26px;font-weight:700}
#log{height:420px;overflow:auto;font:12px/1.7 "Cascadia Mono",Consolas,monospace;background:#0b0d11;border-radius:9px;padding:10px;border:1px solid var(--line)}
#log div{white-space:pre-wrap;word-break:break-all;color:#c3ccda}
#log div.err{color:#ff8a8a}
#log div.hit{color:#7ee2a8}
#shot{width:100%;border-radius:10px;border:1px solid var(--line);display:block;background:#000}
label{display:flex;justify-content:space-between;align-items:center;margin-bottom:9px;color:var(--dim);font-size:13px}
input[type=number]{width:90px;background:#0b0d11;border:1px solid var(--line);color:var(--txt);border-radius:7px;padding:7px 9px;text-align:right}
.hint{color:var(--dim);font-size:12px;margin-top:10px}
</style>
</head>
<body>
<header>
  <h1>汽水音乐 · 自动领时长</h1>
  <span class="badge"><span id="connDot" class="dot"></span><span id="connTxt">连接中</span></span>
  <span class="badge" id="devTxt">—</span>
</header>
<main>
  <section>
    <div class="card">
      <h2>运行控制</h2>
      <div class="row">
        <button id="btnStart" class="primary">开始</button>
        <button id="btnStop" class="danger">停止</button>
        <button id="btnRefresh" class="ghost">刷新设备</button>
      </div>
      <div class="stat">
        <div><span>本轮已领取</span><b id="numSuccess">0</b></div>
        <div><span>运行状态</span><b id="txtRun" style="font-size:18px">待机</b></div>
      </div>
      <div class="hint" id="errTxt"></div>
    </div>

    <div class="card" style="margin-top:16px">
      <h2>参数</h2>
      <label>最多领取次数 MAX_ROUNDS <input id="p_rounds" type="number" min="1" max="200"></label>
      <label>连续无进展退出 MAX_IDLE_ROUNDS <input id="p_idle" type="number" min="1" max="50"></label>
      <label>误触多少次收场 MAX_JUMP_RECOVER <input id="p_jump" type="number" min="1" max="20"></label>
      <label>单条广告最长等待(秒) AD_MAX_WAIT <input id="p_wait" type="number" min="20" max="180"></label>
      <button id="btnSave" class="ghost" style="margin-top:6px">保存并同步到平板</button>
    </div>

    <div class="card" style="margin-top:16px">
      <h2>运行日志</h2>
      <div id="log"></div>
    </div>
  </section>

  <section>
    <div class="card">
      <h2>平板画面</h2>
      <img id="shot" alt="平板画面">
      <div class="hint">每 2 秒刷新，仅预览，不影响脚本</div>
    </div>
  </section>
</main>
<script>
const $ = s => document.querySelector(s);
let running = false;

async function post(url){ const r = await fetch(url,{method:'POST'}); return r.json(); }

$('#btnStart').onclick = async () => {
  $('#btnStart').disabled = true;
  const r = await post('/api/start');
  if(!r.ok) $('#errTxt').textContent = r.error || '启动失败';
  setTimeout(()=>$('#btnStart').disabled=false, 1200);
};
$('#btnStop').onclick = async () => { await post('/api/stop'); };
$('#btnSave').onclick = async () => {
  const body = {MAX_ROUNDS:$('#p_rounds').value, MAX_IDLE_ROUNDS:$('#p_idle').value,
                MAX_JUMP_RECOVER:$('#p_jump').value, AD_MAX_WAIT:$('#p_wait').value};
  const r = await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j = await r.json();
  $('#errTxt').textContent = j.ok ? '参数已同步到平板' : ('保存失败：'+(j.error||''));
};
$('#btnRefresh').onclick = () => { loadDevice(); };

async function loadConfig(){
  try{
    const r = await fetch('/api/config'); const p = await r.json();
    if(p){ $('#p_rounds').value=p.MAX_ROUNDS; $('#p_idle').value=p.MAX_IDLE_ROUNDS;
           $('#p_jump').value=p.MAX_JUMP_RECOVER; $('#p_wait').value=p.AD_MAX_WAIT; }
  }catch(e){}
}
async function loadDevice(){
  try{
    const r = await fetch('/api/device'); const d = await r.json();
    if(d && !d.error) $('#devTxt').textContent = `${d.model} · ${d.screen} · 电量${d.battery}%${d.charging?'(充电)':''} · ${d.mode}`;
  }catch(e){}
}
function paintLogs(logs){
  const box = $('#log');
  if(!logs || !logs.length) return;
  box.innerHTML = logs.map(x=>{
    const cls = /结束|失败|超时/.test(x.msg) ? 'err' : (/已成功领取|误触/.test(x.msg) ? 'hit' : '');
    return `<div class="${cls}"><span style="color:#4b5464">${(x.t||'').slice(11,19)}</span> ${x.msg}</div>`;
  }).join('');
  box.scrollTop = box.scrollHeight;
}
async function tick(){
  try{
    const r = await fetch('/api/state'); const s = await r.json();
    $('#connDot').className = 'dot ' + (s.connected?'on':'off');
    $('#connTxt').textContent = s.connected ? '已连接平板' : '未连接';
    $('#numSuccess').textContent = s.success;
    $('#txtRun').textContent = s.running ? '运行中' : '待机';
    $('#txtRun').style.color = s.running ? '#2ecc71' : '#8b95a7';
    $('#errTxt').textContent = s.error || '';
    paintLogs(s.logs);
  }catch(e){ $('#connTxt').textContent='控制台离线'; }
}
setInterval(tick, 2000);
setInterval(()=>{ $('#shot').src = '/api/shot?t=' + Date.now(); }, 2000);
loadConfig(); loadDevice(); tick();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    import webbrowser

    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8765")).start()
    app.run(host="127.0.0.1", port=8765, debug=False, use_reloader=False)