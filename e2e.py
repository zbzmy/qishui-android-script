# -*- coding: utf-8 -*-
"""端到端验证：开始 → 停止 → 设置 弹窗"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)
print("connect:", D.get_device_status().get("runtime"))
D.stop_project()
time.sleep(2)


def shot(name):
    r = D.screen_capture()
    pathlib.Path(shot_path(name)).write_bytes(base64.b64decode(r["base64"]))
    print("shot", name)


def tap(x, y):
    code = ("from ascript.android import action\n"
            "action.click(%d, %d)\n_result='ok'\n" % (x, y))
    D.eval_python(code)
    print("tap", x, y)


for rel, path in [
    ("__init__.py", "qishui_tab/__init__.py"),
    ("res/ui/panel.html", "qishui_tab/res/ui/panel.html"),
]:
    with open(path, "rb") as f:
        D.upload_file("qishuiTab", rel, f.read())

print("run:", D.run_project("qishuiTab"))
time.sleep(6)
shot("e1_idle.png")

tap(1190, 2729)          # 开始
time.sleep(12)
shot("e2_run.png")

tap(1368, 2729)          # 停止
time.sleep(4)
shot("e3_stop.png")

tap(1536, 2729)          # 设置
time.sleep(3)
shot("e4_cfg.png")