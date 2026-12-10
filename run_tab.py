# -*- coding: utf-8 -*-
"""上传并运行平板 UI 版，等一会儿读错误日志 + 截图"""
import base64
import os
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)

CLEAN = "import os\nfor p in ['/storage/emulated/0/qishui_tab_err.log']:\n" \
        "    os.path.exists(p) and os.remove(p)\n_result='ok'\n"
D.eval_python(CLEAN)

for rel, path in [
    ("__init__.py", "qishui_tab/__init__.py"),
    ("res/ui/panel.html", "qishui_tab/res/ui/panel.html"),
]:
    with open(path, "rb") as f:
        print("upload", rel, D.upload_file("qishuiTab", rel, f.read()))

print("run:", D.run_project("qishuiTab"))
time.sleep(6)

READ = "import os\np='/storage/emulated/0/qishui_tab_err.log'\n" \
       "_result=open(p,encoding='utf-8').read() if os.path.exists(p) else 'NO ERROR LOG'\n"
print(D.eval_python(READ))

r = D.screen_capture()
pathlib.Path(shot_path("tab4.png")).write_bytes(base64.b64decode(r["base64"]))
print("shot saved")