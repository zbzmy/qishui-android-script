# -*- coding: utf-8 -*-
"""点一下控制条上的「开始」，观察计数与状态变化"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)

TAP = ("import json\nfrom ascript.android import action\n"
       "r = action.click(1175, 2729)\n_result = json.dumps({'ret': str(r)})\n")
print("tap:", D.eval_python(TAP))


def shot(name):
    r = D.screen_capture()
    pathlib.Path(shot_path(name)).write_bytes(base64.b64decode(r["base64"]))
    print("shot", name)


time.sleep(6)
shot("run1.png")
time.sleep(20)
shot("run2.png")
time.sleep(20)
shot("run3.png")