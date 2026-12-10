# -*- coding: utf-8 -*-
"""本机调试桥：直接用 ascript_mcp 的客户端代码连平板，免开 MCP 客户端。

用法（在 qishuiAScriptProject-android 目录下）：
  .venv\\Scripts\\python.exe dev.py status
  .venv\\Scripts\\python.exe dev.py shot  d:\\path\\out.png
  .venv\\Scripts\\python.exe dev.py dump  [mode]
  .venv\\Scripts\\python.exe dev.py ocr
  .venv\\Scripts\\python.exe dev.py eval  "print(1+1)"
  .venv\\Scripts\\python.exe dev.py run   <project_name>
  .venv\\Scripts\\python.exe dev.py log
"""
import sys
import json
import pathlib

from ascript_mcp import device as D

from config import IP, PORT, shot_path


def p(obj):
    if isinstance(obj, (dict, list)):
        print(json.dumps(obj, ensure_ascii=False, indent=2)[:6000])
    else:
        print(obj)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    print(D.connect(IP, PORT))

    if cmd == "status":
        p(D.get_device_status())
    elif cmd == "shot":
        import base64
        r = D.screen_capture()
        out = sys.argv[2] if len(sys.argv) > 2 else shot_path("shot.png")
        data = base64.b64decode(r["base64"])
        pathlib.Path(out).write_bytes(data)
        print("SAVED:", out, r.get("size_bytes"), "bytes")
    elif cmd == "dump":
        mode = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        p(D.dump_ui_tree(mode=mode))
    elif cmd == "texts":
        mode = int(sys.argv[2]) if len(sys.argv) > 2 else 2
        tree = D.dump_ui_tree(mode=mode)
        rows = []

        def walk(n):
            if not isinstance(n, dict):
                return
            t = (n.get("text") or "").strip()
            d = (n.get("desc") or n.get("contentDescription") or "").strip()
            if t or d:
                rows.append({
                    "text": t, "desc": d,
                    "cls": n.get("className", ""),
                    "id": n.get("resourceId") or n.get("id") or "",
                    "xy": [n.get("center_x"), n.get("center_y")],
                })
            for c in n.get("childs") or n.get("children") or []:
                walk(c)

        for v in (tree.get("data", {}) or {}).get("views", []) or []:
            walk(v)
        pref = sys.argv[3] if len(sys.argv) > 3 else ""
        if pref:
            rows = [r for r in rows if (r.get("id") or "").startswith(pref)]
        print(json.dumps(rows, ensure_ascii=False, indent=1)[:8000])
    elif cmd == "tap":
        x, y = int(sys.argv[2]), int(sys.argv[3])
        code = ("import json\n"
                "from ascript.android import action\n"
                f"r = action.click({x}, {y})\n"
                "_result = json.dumps({'ret': str(r)})\n")
        p(D.eval_python(code))
    elif cmd == "ocr":
        p(D.ocr())
    elif cmd == "eval":
        p(D.eval_python(sys.argv[2]))
    elif cmd == "run":
        p(D.run_project(sys.argv[2]))
    elif cmd == "log":
        for line in D.get_run_log(float(sys.argv[2]) if len(sys.argv) > 2 else 3):
            print(line)
    elif cmd == "stop":
        p(D.stop_project())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()