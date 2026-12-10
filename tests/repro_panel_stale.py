# -*- coding: utf-8 -*-
"""复现 panel.py 的「旧日志污染新会话」问题。

现象：点「开始」后，如果 STATE["logs"] 里还留着上一轮的
      「已成功领取 N 次」和「结束：…」，控制台会立刻显示上一轮的
      数字、并把运行状态改回「待机」，而脚本其实正在跑。
"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import harness


def main():
    sim = harness.Sim()
    mods, _ = harness.install(sim)
    dev = mods["ascript_mcp.device"]
    dev.get_device_status = lambda: {"device": {"model": "x"}, "system": {},
                                     "screen": {}, "battery": {}, "run_mode": {}, "is_script_running": True}

    sys.path.insert(0, ROOT)
    import panel

    tmp = tempfile.mkdtemp(prefix="qishui-panel-")
    copy = os.path.join(tmp, "init.py")
    shutil.copyfile(os.path.join(ROOT, "qishui_android", "__init__.py"), copy)
    import pathlib
    panel.LOCAL_SRC = pathlib.Path(copy)

    # 模拟上一轮残留日志（真实场景：跑完一轮后没清空）
    with panel.LOCK:
        panel.STATE["logs"] = [
            {"t": "2026-12-10 17:00:00", "msg": "已成功领取 9 次，等待下一条广告"},
            {"t": "2026-12-10 17:00:05", "msg": "结束：成功领取 9 次"},
        ]
        panel._SEEN = set((x["t"], x["msg"]) for x in panel.STATE["logs"])
        panel.STATE["success"] = 9
        panel.STATE["running"] = False

    client = panel.app.test_client()
    r = client.post("/api/start")
    print("start ->", r.get_json())

    time.sleep(0.8)  # 等采集线程转一圈

    with panel.LOCK:
        success = panel.STATE["success"]
        running = panel.STATE["running"]
        nlogs = len(panel.STATE["logs"])
    print("本轮已领取 =", success, "（期望 0）")
    print("运行状态 running =", running, "（期望 True）")
    print("日志长度 =", nlogs)
    if success == 0 and running is True:
        print("OK: 旧日志不再污染新会话")
    else:
        print("BUG: 旧日志仍在污染新会话")


if __name__ == "__main__":
    main()
