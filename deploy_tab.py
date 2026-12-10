# -*- coding: utf-8 -*-
"""把平板端 UI 版工程(qishuiTab)上传到设备并运行，可选打印日志"""
import sys
import time

from ascript_mcp import device as D

IP = "192.168.1.6"
PORT = 9096
PROJ = "qishuiTab"


def main():
    D.connect(IP, PORT)
    for rel, path in [
        ("__init__.py", "qishui_tab/__init__.py"),
        ("res/ui/panel.html", "qishui_tab/res/ui/panel.html"),
    ]:
        with open(path, "rb") as f:
            r = D.upload_file(PROJ, rel, f.read())
        print("upload", rel, "->", r.get("code", r))

    print("run ->", D.run_project(PROJ))

    sec = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    logs = D.get_run_log(sec)
    for item in logs:
        print("[%s] %s" % (item.get("type"), item.get("msg")))


if __name__ == "__main__":
    main()