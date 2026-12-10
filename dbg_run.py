# -*- coding: utf-8 -*-
"""上传并运行 qishuiDbg，读回设备上的 qishui_dbg.log，并截图"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)

CLEAN = "import os\np='/storage/emulated/0/qishui_dbg.log'\n" \
        "os.path.exists(p) and os.remove(p)\n_result='cleaned'\n"
D.eval_python(CLEAN)

with open("qishui_dbg/__init__.py", "rb") as f:
    D.upload_file("qishuiDbg", "__init__.py", f.read())

print("run:", D.run_project("qishuiDbg"))
time.sleep(10)

READ = "p='/storage/emulated/0/qishui_dbg.log'\n" \
       "import os\n" \
       "_result=open(p,encoding='utf-8').read() if os.path.exists(p) else 'NO LOG FILE'\n"
print(D.eval_python(READ))

r = D.screen_capture()
pathlib.Path(shot_path("tab2.png")).write_bytes(base64.b64decode(r["base64"]))
print("shot saved")