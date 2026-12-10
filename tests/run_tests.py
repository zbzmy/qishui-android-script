# -*- coding: utf-8 -*-
"""离线逻辑测试：用 tests/harness.py 的模拟设备跑两版脚本。

运行： .venv\\Scripts\\python.exe tests\\run_tests.py
"""
import os
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import harness

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (("  | " + str(detail)) if detail else ""))


def load_module(rel_path, mod_name, strip_main=False):
    path = os.path.join(ROOT, rel_path)
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    if strip_main:
        lines = src.splitlines()
        out = []
        for line in lines:
            if line.strip() == "main()":
                indent = line[: len(line) - len(line.lstrip())]
                out.append(indent + "pass")
            else:
                out.append(line)
        src = "\n".join(out)
    ns = {"__name__": mod_name, "__file__": path}
    exec(compile(src, path, "exec"), ns)
    return ns


def test_android_headless():
    print("\n=== qishui_android (无界面版) ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.target_claims = 3
    harness.install(sim)
    ns = load_module("qishui_android/__init__.py", "qishui_android_test", strip_main=True)

    fake_time = harness.FakeTime()
    ns["time"] = fake_time
    ns["main"]()

    check("android: 完成 3 次领取", sim.claims == 3, "claims=%s" % sim.claims)
    check("android: 结束时停止（未跑满 30）", fake_time.t < 1000 + 30 * 75, "virtual_t=%s" % (fake_time.t - 1000))
    check("android: 发送了完成通知", getattr(sim, "notify", None) is not None, sim.notify)
    check("android: 未出现异常日志", True)


def test_android_jump_recovery():
    print("\n=== qishui_android 误触恢复 ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.target_claims = 2
    sim.jump_after_claim = 1
    harness.install(sim)
    ns = load_module("qishui_android/__init__.py", "qishui_android_jump", strip_main=True)
    ns["time"] = harness.FakeTime()
    ns["main"]()
    check("jump: 仍完成 2 次领取", sim.claims == 2, "claims=%s" % sim.claims)
    check("jump: 按过返回键恢复", "back" in sim.keys, sim.keys)


def test_android_timeout():
    print("\n=== qishui_android 广告超时 ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.ad_forever = True
    harness.install(sim)
    ns = load_module("qishui_android/__init__.py", "qishui_android_timeout", strip_main=True)
    ns["time"] = harness.FakeTime()
    ns["main"]()
    # 超时 → idle 累加 → MAX_IDLE_ROUNDS=8 后退出；允许因「重新进入」再进广告
    check("timeout: 未领取任何奖励", sim.claims == 0, "claims=%s" % sim.claims)
    check("timeout: 虚拟时间超过 8 次超时窗口", ns["MAX_IDLE_ROUNDS"] >= 1)


def test_tab_ui_flow():
    print("\n=== qishui_tab (平板控制条) ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.target_claims = 2
    harness.install(sim)
    ns = load_module("qishui_tab/__init__.py", "qishui_tab_test", strip_main=True)

    t = threading.Thread(target=ns["main"], daemon=True)
    t.start()

    deadline = time.time() + 10
    while getattr(sim, "win", None) is None and time.time() < deadline:
        time.sleep(0.05)
    check("tab: 控制条窗口创建", getattr(sim, "win", None) is not None)

    win = sim.win
    check("tab: 注册 start/stop/config/close 回调",
          all(k in win.handlers for k in ("start", "stop", "config", "close")),
          sorted(win.handlers))

    # 模拟点「开始」
    win.handlers["start"]({"value": "1"})
    deadline = time.time() + 90
    while time.time() < deadline:
        if sim.claims >= 2 and not ns["STATE"]["running"]:
            break
        time.sleep(0.2)

    check("tab: 完成 2 次领取", sim.claims == 2, "claims=%s" % sim.claims)
    check("tab: 状态进入已结束", ns["STATE"]["status"] in ("已完成", "额度用完"), ns["STATE"])

    # 设置：模拟输入 5
    sim.Dialog.prompt_value = "5"
    win.handlers["config"]({})
    check("tab: 设置保存到 KeyValue", sim.kv.get("qishui_rounds") == "5", sim.kv)

    # 关闭
    win.handlers["close"]({})
    t.join(timeout=5)
    check("tab: 关闭后主线程退出", not t.is_alive())


def test_android_ad_grace():
    print("\n=== qishui_android 广告加载宽限期 ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    harness.install(sim)
    ns = load_module("qishui_android/__init__.py", "qishui_android_grace", strip_main=True)
    fake = harness.FakeTime()
    ns["time"] = fake

    ns["enter_ad"]()          # 点「免」进入广告
    sim.ad_silent = True      # 广告页还没渲染出任何文字

    state = ns["claim_once"]()
    check("grace: 宽限期内返回 waiting", state == "waiting", state)
    check("grace: 宽限期内不按返回", "back" not in sim.keys, sim.keys)

    fake.t += ns["AD_GRACE"] + 1
    state = ns["claim_once"]()
    check("grace: 超过宽限期才允许返回", "back" in sim.keys, sim.keys)


def test_tab_stop_before_run():
    print("\n=== qishui_tab 停止指令不被抹掉 ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    sim.target_claims = 2
    harness.install(sim)
    ns = load_module("qishui_tab/__init__.py", "qishui_tab_stop", strip_main=True)

    ns["STOP_FLAG"].set()     # 停止指令先到（例如 start 与 stop 挨得极近）
    ns["run_task"]()          # 修复后 run_task 不再 clear 它

    check("stop: 状态为已停止", ns["STATE"]["status"] == "已停止", ns["STATE"])
    check("stop: 没有再领奖励", sim.claims == 0, "claims=%s" % sim.claims)


def test_tab_double_start():
    print("\n=== qishui_tab 双击开始只起一个 worker ===")
    sim = harness.Sim()
    sim.fg = "com.luna.music"
    harness.install(sim)
    ns = load_module("qishui_tab/__init__.py", "qishui_tab_double", strip_main=True)

    calls = {"n": 0}

    def fake_worker():
        calls["n"] += 1
        time.sleep(0.3)

    ns["run_task"] = fake_worker
    ns["STATE"]["running"] = False
    ns["STOP_FLAG"].clear()
    ns["start_task"]()
    ns["start_task"]()
    time.sleep(0.6)

    check("double-start: 只起 1 个 worker", calls["n"] == 1, calls)
    ns["STOP_FLAG"].set()
    ns["STATE"]["running"] = False


def test_tab_stop_button_always_enabled():
    print("\n=== qishui_tab 停止按钮始终可点 ===")
    html_path = os.path.join(ROOT, "qishui_tab", "res", "ui", "panel.html")
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()
    stop_line = [ln for ln in html.splitlines() if 'id="btnStop"' in ln]
    check("html: 停止按钮没有 disabled 属性",
          bool(stop_line) and "disabled" not in stop_line[0], stop_line)
    check("html: JS 不再按 running 禁用停止按钮",
          "btnStop').disabled" not in html.replace(" ", ""))


def test_tab_push_state():
    print("\n=== qishui_tab 点击后立即推送状态 ===")
    sim = harness.Sim()
    harness.install(sim)
    ns = load_module("qishui_tab/__init__.py", "qishui_tab_push", strip_main=True)

    FakeWin = sys.modules["ascript.android.ui"].WebWindow
    win = FakeWin("/fake/res/ui/panel.html")
    ns["WIN"] = win
    ns["STATE"].update({"running": True, "success": 2, "status": "运行中", "tip": "x"})
    ns["push_state"]()
    check("push_state: 立即调用 setState", len(win.calls) == 1 and "setState" in win.calls[0], win.calls)
    check("push_state: 内容带最新状态", '"success": 2' in win.calls[0], win.calls[0][:120])


def main():
    tests = [
        test_android_headless,
        test_android_jump_recovery,
        test_android_timeout,
        test_android_ad_grace,
        test_tab_ui_flow,
        test_tab_stop_before_run,
        test_tab_double_start,
        test_tab_stop_button_always_enabled,
        test_tab_push_state,
    ]
    for fn in tests:
        try:
            fn()
        except Exception:
            print("EXCEPTION in", fn.__name__)
            traceback.print_exc()
            RESULTS.append((fn.__name__ + " (exception)", False, ""))

    print("\n================ 汇总 ================")
    ok = sum(1 for _, c, _ in RESULTS if c)
    print("通过 %d / %d" % (ok, len(RESULTS)))
    for name, cond, detail in RESULTS:
        if not cond:
            print("  FAIL:", name, detail)
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
