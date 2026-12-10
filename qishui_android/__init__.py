# -*- coding: utf-8 -*-
"""
汽水音乐（Android）自动化 — 看广告领免费听歌时长
==================================================
流程：
  启动 App → 跳过开屏广告 → 点右上角「免 x天」入口
  → 广告倒计时结束 → 点「领取成功」→ 点弹窗「领取奖励」
  → 自动进入下一条广告，循环直到当日额度用完

技术栈（全部为安卓 AScript 命名空间）：
  ascript.android.system   应用启动 / 前台应用 / 屏幕尺寸
  ascript.android.action   点击、按键
  ascript.android.screen.Ocr  文字识别（默认引擎，定位按钮）

实测环境：华为平板 DBY2-W00，1840x2800，Android 12，无障碍模式
注意：汽水音乐主界面控件树几乎为空（自绘 UI），因此全部走 OCR，不用 Selector。
"""

import time
import re

from ascript.android import system, action
from ascript.android.screen import Ocr
from ascript.android.system import Device

# ============== 配置 ==============
APP_BUNDLE_ID = "com.luna.music"
APP_NAME = "汽水音乐"

MAX_ROUNDS = 30        # 最多成功领取多少次
MAX_IDLE_ROUNDS = 8    # 连续多少轮没有进展就认为额度用完，退出
MAX_JUMP_RECOVER = 5   # 误触跳转连续发生多少次就主动收场（防止反复跳广告页）
AD_MAX_WAIT = 75       # 单条广告最长等待（秒）
AD_GRACE = 8           # 刚点进广告后的宽限期（秒）：期间只等不按返回
POLL = 2               # 轮询间隔（秒）

# OCR 匹配用正则（容忍识别误差）
RE_SKIP = r"跳过\s*\d*"
RE_COUNTDOWN = r"\d+\s*秒后"
RE_AD_MARK = r"(秒后|反馈|广告)"      # 广告页特征：倒计时尾部 / 右上角反馈 / 左上角广告标识
RE_CLAIM_OK = r"领取成功"
RE_CLAIM_REWARD = r"(领取奖励|继续观看)"   # 弹窗按钮：早期是「领取奖励」，后面变成「继续观看」
RE_GIVE_UP = r"(坚持退出|放弃奖励)"        # 挽留弹窗的退出按钮，文案不止一种
USED_UP = r"(今日.*(领完|上限)|明天再来|已领完)"

W, H = 1840, 2800
AD_ENTERED_AT = 0.0    # 最近一次点进广告的时间戳（用于宽限期判断）


# ============== 工具函数 ==============
def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg))


def load_screen_size():
    """从 Device.display() 的 DisplayMetrics 字符串里取宽高"""
    global W, H
    try:
        s = str(Device.display())
        m = re.search(r"width=(\d+),\s*height=(\d+)", s)
        if m:
            W, H = int(m.group(1)), int(m.group(2))
    except Exception as e:
        log("读取屏幕尺寸失败，用默认值: %s" % e)
    log("屏幕 %dx%d" % (W, H))


def top_right_rect(bottom_ratio=0.10):
    """右上角区域（「免」入口 / 领取成功都在这里）"""
    return [int(W * 0.72), 0, W, int(H * bottom_ratio)]


def center_rect():
    """屏幕中部区域（奖励弹窗）"""
    return [int(W * 0.10), int(H * 0.25), int(W * 0.90), int(H * 0.75)]


def scan_rect():
    """全屏扫描区域：去掉底部 14%（下载条在这），避免把广告条当页面内容"""
    return [0, 0, W, int(H * 0.86)]


def tap(x, y):
    try:
        action.click(int(x), int(y))
        return True
    except Exception as e:
        log("点击异常: %s" % e)
        return False


def fg():
    """当前前台包名"""
    try:
        return system.get_foreground_app() or ""
    except Exception:
        return ""


def in_banner_band(y):
    """底部下载条 / 顶部广告条区域：点到容易触发跳转，一律不点"""
    return y > H * 0.86 or y < H * 0.03


def back_to_app(max_try=3):
    """误触跳转到浏览器 / 应用市场 / 详情页时，自动退回汽水音乐"""
    for _ in range(max_try):
        cur = fg()
        if cur == APP_BUNDLE_ID:
            return True
        log("已跳出汽水音乐（当前 %s），自动返回" % (cur or "未知"))
        try:
            action.Key.back()
        except Exception as e:
            log("返回键异常: %s" % e)
        time.sleep(1.5)

    if fg() != APP_BUNDLE_ID:
        log("返回键退回失败，强制重新启动")
        try:
            action.Key.home()
            time.sleep(1)
            system.open(APP_BUNDLE_ID)
            system.wait_for_package(APP_BUNDLE_ID, 15000)
            time.sleep(3)
        except Exception as e:
            log("重启 App 异常: %s" % e)
    return fg() == APP_BUNDLE_ID


def click_text(pattern, rect=None, timeout=0, guard=True):
    """
    OCR 找到文字并点击。
    guard=True 时跳过底部下载条 / 顶部广告条区域，避免误触广告跳转。
    """
    try:
        if guard:
            hit = Ocr.find(pattern, rect=rect)
            if not hit:
                return False
            y = hit.get("center_y") or 0
            if in_banner_band(y):
                log("跳过「%s」(%d,%d)：位于广告条危险区" % (pattern, hit.get("center_x"), y))
                return False
            return tap(hit.get("center_x"), y)
        if Ocr.click(pattern, rect=rect, timeout=timeout):
            return True
    except Exception as e:
        log("OCR 点击异常 [%s]: %s" % (pattern, e))
    return False


def exists(pattern, rect=None):
    try:
        return bool(Ocr.exists(pattern, rect=rect))
    except Exception as e:
        log("OCR 判断异常 [%s]: %s" % (pattern, e))
        return False


# ============== 主流程 ==============
def ensure_app():
    """确保汽水音乐在前台，并跳过开屏广告"""
    fg = None
    try:
        fg = system.get_foreground_app()
    except Exception:
        pass

    if fg != APP_BUNDLE_ID:
        log("启动 %s" % APP_NAME)
        try:
            action.Key.home()
        except Exception:
            pass
        time.sleep(1.5)
        system.open(APP_BUNDLE_ID)
        if not system.wait_for_package(APP_BUNDLE_ID, 20000):
            log("启动超时，可能被系统拦截启动")
            return False
        time.sleep(4)

    # 开屏广告：右上角「跳过 x」
    for _ in range(5):
        if exists(RE_SKIP, rect=top_right_rect(0.12)):
            click_text(RE_SKIP, rect=top_right_rect(0.12))
            time.sleep(2)
        else:
            break
    return True


def enter_ad():
    """点右上角「免 x天」入口，进入广告"""
    global AD_ENTERED_AT
    if fg() != APP_BUNDLE_ID:
        log("当前不在汽水音乐（%s），先恢复" % fg())
        back_to_app()

    # 优先 OCR 命中「免」字（限制在右上角，避开「免广告」这类文案）
    try:
        hit = Ocr.find(r"免", rect=top_right_rect(0.10))
        if hit:
            tap(hit.get("center_x"), hit.get("center_y"))
            AD_ENTERED_AT = time.time()
            log("点击「免」入口 (%.0f,%.0f)" % (hit.get("center_x"), hit.get("center_y")))
            return True
    except Exception as e:
        log("识别「免」入口异常: %s" % e)

    # 兜底：按比例点右上角
    x, y = int(W * 0.89), int(H * 0.043)
    tap(x, y)
    AD_ENTERED_AT = time.time()
    log("按坐标点「免」入口 (%d,%d)" % (x, y))
    return True


def claim_once():
    """
    当前若在广告结算页，执行领取。返回：
      "claimed" 领取成功
      "waiting" 广告还在倒计时
      "jumped"  误触跳到了其他 App / 页面
      "idle"    不在广告流程里
    """
    if fg() != APP_BUNDLE_ID:
        return "jumped"

    if exists(RE_CLAIM_OK, rect=top_right_rect(0.14)):
        log("点「领取成功」")
        click_text(RE_CLAIM_OK, rect=top_right_rect(0.14))
        time.sleep(1.5)
        if fg() != APP_BUNDLE_ID:
            return "jumped"
        # 奖励弹窗：按钮可能是「领取奖励」也可能是「继续观看」
        if Ocr.wait(RE_CLAIM_REWARD, timeout=6, rect=center_rect()):
            log("点弹窗按钮")
            click_text(RE_CLAIM_REWARD, rect=center_rect())
            return "claimed"
        # 挽留弹窗的「坚持退出」：先退出这条广告，再重新找入口
        if exists(RE_GIVE_UP, rect=center_rect()):
            log("点「坚持退出」")
            click_text(RE_GIVE_UP, rect=center_rect())
            return "idle"
        return "claimed"

    # 广告中途/结算时弹的挽留框：「再看 xx 秒继续解锁 第 N 天 VIP」
    # 只要中间的按钮出现，就先点掉，别让它挡着倒计时和领取
    if exists(RE_CLAIM_REWARD, rect=center_rect()):
        log("弹窗拦路，点「继续观看」")
        click_text(RE_CLAIM_REWARD, rect=center_rect())
        time.sleep(2)
        return "waiting"

    if exists(RE_GIVE_UP, rect=center_rect()):
        log("点「%s」" % "放弃奖励/坚持退出")
        click_text(RE_GIVE_UP, rect=center_rect())
        time.sleep(2)
        return "idle"

    if exists(RE_COUNTDOWN, rect=top_right_rect(0.14)):
        return "waiting"

    # 还在广告里（只是倒计时那一行 OCR 没认全）：别急着按返回，等着就行
    if exists(RE_AD_MARK, rect=scan_rect()):
        return "waiting"

    # 既没有倒计时、也没有「免」入口：多半是被误触拉进了广告落地页（App 内 WebView）。
    # 但刚点进广告的几秒内广告页可能还没渲染出倒计时/广告标识，此时不能按返回，
    # 否则会把广告退掉、白丢一次领取机会，所以在宽限期内只等待。
    if not exists(r"免", rect=top_right_rect(0.10)):
        if time.time() - AD_ENTERED_AT < AD_GRACE:
            log("广告页加载中，先等待")
            return "waiting"
        log("不在广告流程、也不见「免」入口，按返回键退出落地页")
        try:
            action.Key.back()
        except Exception as e:
            log("返回键异常: %s" % e)
        time.sleep(2)
        return "waiting"

    return "idle"


def main():
    load_screen_size()
    try:
        Device.keep_screen_on()
    except Exception:
        pass

    if not ensure_app():
        log("无法进入汽水音乐，退出")
        return

    success = 0
    idle = 0
    jumped = 0
    deadline = 0

    while success < MAX_ROUNDS and idle < MAX_IDLE_ROUNDS:
        state = claim_once()

        if state == "jumped":
            jumped += 1
            log("第 %d 次误触跳转，自动退出并恢复" % jumped)
            if not back_to_app():
                log("恢复失败，结束本轮")
                break
            if jumped >= MAX_JUMP_RECOVER:
                log("误触次数过多（%d 次），本轮流已跑歪，主动结束" % jumped)
                break
            time.sleep(2)
            continue

        if state == "claimed":
            success += 1
            idle = 0
            jumped = 0
            deadline = 0
            log("已成功领取 %d 次，等待下一条广告" % success)
            time.sleep(2)
            continue

        if state == "waiting":
            if deadline == 0:
                deadline = time.time() + AD_MAX_WAIT
                log("广告倒计时中…")
            if time.time() > deadline:
                log("单条广告等待超时，尝试重新进入")
                idle += 1
                deadline = 0
            time.sleep(POLL)
            continue

        # idle：不在广告流程里，尝试重新点「免」入口
        if exists(USED_UP):
            log("检测到额度已用完，退出")
            break

        idle += 1
        log("第 %d 次没找到广告入口，尝试点击（连续 %d/%d）" % (success, idle, MAX_IDLE_ROUNDS))
        enter_ad()
        time.sleep(4)

    log("结束：成功领取 %d 次" % success)
    try:
        system.notify("汽水音乐", "本轮完成，共领取 %d 次" % success)
    except Exception:
        pass


main()