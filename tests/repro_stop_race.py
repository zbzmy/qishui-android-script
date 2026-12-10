# -*- coding: utf-8 -*-
"""复现 qishui_tab 的「停止指令丢失」竞态。

场景：点「开始」后极短时间内点「停止」（或 start 刚起线程、worker 还没跑到第一行），
      STOP_FLAG 被 run_task() 开头的 clear() 抹掉，于是「停止」失效、脚本继续跑完。
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import harness


def load_tab():
    path = os.path.join(ROOT, "qishui_tab", "__init__.py")
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    out = []
    for line in src.splitlines():
        if line.strip() == "main()":
            out.append(line[: len(line) - len(line.lstrip())] + "pass")
        else:
            out.append(line)
    ns = {"__name__": "tab_stop_race", "__file__": path}
    exec(compile("\n".join(out), path, "exec"), ns)
    return ns


def main():
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.target_claims = 2
    harness.install(sim)
    ns = load_tab()

    # 模拟：用户点开始后立刻点停止（停止指令先到，worker 随后才进入 run_task）
    ns["STOP_FLAG"].set()
    ns["run_task"]()

    print("停止后状态 =", ns["STATE"]["status"])
    print("已领取 =", sim.claims)
    if ns["STATE"]["status"] != "已停止":
        print("BUG: 停止指令被 run_task() 开头的 STOP_FLAG.clear() 抹掉，脚本仍然跑完")
    else:
        print("OK: 停止生效")


if __name__ == "__main__":
    main()
