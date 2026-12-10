# -*- coding: utf-8 -*-
"""点亮屏幕，跑 mode3 测试工程，多次截图"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)


def shot(name):
    r = D.screen_capture()
    pathlib.Path(shot_path(name)).write_bytes(base64.b64decode(r["base64"]))
    print("shot", name)


WAKE = ("from ascript.android.system import Device\n"
        "Device.wake_up()\n"
        "_result='screen_on=' + str(Device.is_screen_on())\n")
print(D.eval_python(WAKE))
time.sleep(2)
shot("wake.png")

D.stop_project()
time.sleep(2)

with open("qishui_dbg/__init__.py", "rb") as f:
    D.upload_file("qishuiDbg", "__init__.py", f.read())
with open("qishui_tab/res/ui/panel.html", "rb") as f:
    D.upload_file("qishuiDbg", "res/ui/panel.html", f.read())

print("run:", D.run_project("qishuiDbg"))
time.sleep(8)
shot("m3_a.png")
time.sleep(22)
shot("m3_b.png")
time.sleep(8)
shot("m3_c.png")