# -*- coding: utf-8 -*-
"""验证「停止」和「设置」两个按钮"""
import base64
import pathlib
import time

from ascript_mcp import device as D

from config import IP, PORT, shot_path

D.connect(IP, PORT)


def tap(x, y):
    code = ("import json\nfrom ascript.android import action\n"
            "action.click(%d, %d)\n_result='ok'\n" % (x, y))
    print("tap", x, y, D.eval_python(code))


def shot(name):
    r = D.screen_capture()
    pathlib.Path(shot_path(name)).write_bytes(base64.b64decode(r["base64"]))
    print("shot", name)


tap(1368, 2729)     # 停止
time.sleep(3)
shot("stop1.png")

tap(1536, 2729)     # 设置
time.sleep(3)
shot("cfg1.png")