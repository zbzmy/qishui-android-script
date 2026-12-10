# -*- coding: utf-8 -*-
"""停掉设备上正在跑的脚本，再干净地跑一次 qishuiTab，分两次截图看状态"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)
try:
    print("stop:", D.stop_project())
except Exception as e:
    print("stop err", e)
time.sleep(2)


def shot(name):
    r = D.screen_capture()
    pathlib.Path(shot_path(name)).write_bytes(base64.b64decode(r["base64"]))
    print("shot", name)


print("status:", D.get_device_status())
print("run:", D.run_project("qishuiTab"))
time.sleep(5)
shot("tab5.png")
time.sleep(12)
shot("tab6.png")