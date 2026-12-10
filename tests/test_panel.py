# -*- coding: utf-8 -*-
"""控制面板（panel.py）接口测试：mock 设备，Flask test client 打接口。"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import harness

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (("  | " + str(detail)) if detail else ""))


def main():
    sim = harness.Sim()
    mods, _ = harness.install(sim)
    dev = mods["ascript_mcp.device"]
    dev.get_device_status = lambda: {
        "device": {"model": "DBY2-W00"},
        "system": {"android_version": "12"},
        "screen": {"width_px": 1840, "height_px": 2800},
        "battery": {"level": 88, "is_charging": True},
        "run_mode": {"name": "无障碍模式"},
        "is_script_running": False,
    }

    sys.path.insert(0, ROOT)
    import panel

    tmp = tempfile.mkdtemp(prefix="qishui-panel-")
    src_copy = os.path.join(tmp, "__init__.py")
    shutil.copyfile(os.path.join(ROOT, "qishui_android", "__init__.py"), src_copy)
    panel.LOCAL_SRC = __import__("pathlib").Path(src_copy)
    panel.IP = "127.0.0.1"

    client = panel.app.test_client()

    r = client.get("/")
    check("GET / 返回页面", r.status_code == 200 and b"<html" in r.data, r.status_code)

    r = client.get("/api/state")
    j = r.get_json()
    check("GET /api/state 结构", r.status_code == 200 and "logs" in j and "connected" in j)

    r = client.get("/api/config")
    j = r.get_json()
    check("GET /api/config 读到参数",
          j and j.get("MAX_ROUNDS") == 30 and j.get("AD_MAX_WAIT") == 75, j)

    r = client.post("/api/config", json={"MAX_ROUNDS": "5", "AD_MAX_WAIT": "30"})
    j = r.get_json()
    check("POST /api/config 写入成功", j.get("ok") is True and j["params"]["MAX_ROUNDS"] == 5, j)
    text = panel.LOCAL_SRC.read_text(encoding="utf-8")
    check("POST /api/config 改到文件", "MAX_ROUNDS = 5" in text and "AD_MAX_WAIT = 30" in text)

    # 非法值：非数字应返回 500 而不是写坏文件
    r = client.post("/api/config", json={"MAX_ROUNDS": "abc"})
    check("POST /api/config 非法值被拒绝", r.status_code == 500, r.status_code)
    check("非法值未写坏源码", "MAX_ROUNDS = 5" in panel.LOCAL_SRC.read_text(encoding="utf-8"))

    r = client.post("/api/config", json={"MAX_ROUNDS": "999999"})
    j = r.get_json()
    check("POST /api/config 越界值被夹到上限", j.get("params", {}).get("MAX_ROUNDS") == 200, j)

    # 回归：上一轮残留日志不应污染新一轮
    with panel.LOCK:
        panel.STATE["logs"] = [
            {"t": "2026-12-10 17:00:00", "msg": "已成功领取 9 次，等待下一条广告"},
            {"t": "2026-12-10 17:00:05", "msg": "结束：成功领取 9 次"},
        ]
        panel._SEEN = set((x["t"], x["msg"]) for x in panel.STATE["logs"])
        panel.STATE["success"] = 9
        panel.STATE["running"] = False

    r = client.post("/api/start")
    check("POST /api/start 清空旧日志", r.get_json().get("ok") is True)
    time.sleep(0.8)
    with panel.LOCK:
        success = panel.STATE["success"]
        running = panel.STATE["running"]
        logs = list(panel.STATE["logs"])
    check("回归: 新会话已领取从 0 开始", success == 0, "success=%s" % success)
    check("回归: 开始时不会被旧『结束：』改回待机", running is True, "running=%s" % running)
    check("回归: 旧日志已被清空", len(logs) == 0, "logs=%s" % logs)

    r = client.get("/api/device")
    j = r.get_json()
    check("GET /api/device", j.get("model") == "DBY2-W00" and j.get("screen") == "1840x2800", j)

    r = client.get("/api/shot")
    check("GET /api/shot 200", r.status_code == 200, r.status_code)

    r = client.post("/api/start")
    j = r.get_json()
    check("POST /api/start ok", j.get("ok") is True, j)

    r = client.post("/api/stop")
    j = r.get_json()
    check("POST /api/stop ok", j.get("ok") is True, j)

    shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(1 for _, c, _ in RESULTS if c)
    print("\n通过 %d / %d" % (ok, len(RESULTS)))
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
