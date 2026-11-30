# -*- coding: utf-8 -*-
"""
电脑端数据聚合脚本 —— 抓取 7 项数据，打包成 JSON 通过 USB 串口推给 ESP32-S3-RLCD-4.2

数据项：
  1) Codex 额度       2) Codex 5小时刷新量    3) DeepSeek 余额
  4) DeepSeek 今日token 5) DeepSeek 本月token  6) WorkBuddy 积分余额
  7) 拓竹打印机状态

运行前：
  1. pip install requests paho-mqtt pyserial playwright
     playwright install chromium
  2. 填好下方 CONFIG（含各平台的登录态 token）
  3. python aggregator.py

说明：所有推送字段都是「已格式化好的字符串」，板子端只负责显示，不做类型转换。
"""
import json
import os
import time
from datetime import datetime

import requests
import serial
import paho.mqtt.client as mqtt

CONFIG = {
    # --- DeepSeek ---
    "deepseek_key": "sk-你的DeepSeek_API_Key",
    # 网页登录态 token（查用量用，和 API Key 是两套凭证）：
    # 登录 platform.deepseek.com 后，F12 控制台输入 localStorage.userToken 拿；
    # 留空则脚本用 Playwright 从已登录的 Chrome profile 自动抓取。
    "deepseek_user_token": "你的DeepSeek网页userToken",

    # --- WorkBuddy ---
    # 网页版 Cookie（会过期，失效后重新抓一遍）
    # 初始积分余额：从客户端「设置→套餐与积分」看一次当前余额填这里（如 1810.22），之后脚本用日志差分自动算
    "wb_initial_balance": None,   # 从 WorkBuddy 客户端「设置→套餐与积分」看一次当前余额填入（如 1810.22）,

    # --- 拓竹 Bambu Lab（云 MQTT，验证码登录；token 缓存见 bambu_token.json） ---
    "bambu_account": "你的拓竹手机号",
    "bambu_host": "https://api.bambulab.cn",   # 国内；海外账号改 api.bambulab.com

    # --- Codex + DeepSeek 网页登录态 ---
    "chrome_profile": os.path.expanduser("~/.codex-dashboard-profile"),

    # --- 串口 ---
    "serial_port": "COM3",
    "baud": 115200,

    # --- 采样间隔(秒) ---
    "interval": 10,

    # --- Codex 额度（读本机 ~/.codex/auth.json 的 ChatGPT 登录态） ---
    "enable_codex": True,
    "openai_proxy": "http://127.0.0.1:7890",   # 访问 chatgpt.com 的代理（Clash 端口）
}

# 状态映射成中文（固件端 wqy16 字库含这些常用字，字形已验证存在）
BAMBU_STATE_CN = {
    "IDLE": "空闲", "RUNNING": "打印中", "PAUSE": "暂停",
    "PREPARE": "准备中", "FINISH": "完成", "FAILED": "失败",
}


def fmt_token(n):
    """把 token 数格式化成易读字符串：1.2M / 35.2M / 840K / 512"""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "--"
    if n >= 1e6:
        return f"{n / 1e6:.1f}M"
    if n >= 1e3:
        return f"{n / 1e3:.1f}K"
    return f"{int(n)}"


# ============ 1/2/4/5. DeepSeek 余额 + 今日/本月 token ============
def get_deepseek_user_token():
    """优先用配置里的 token；没有则用 Playwright 从登录态抓 localStorage.userToken"""
    if CONFIG.get("deepseek_user_token"):
        return CONFIG["deepseek_user_token"]
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(CONFIG["chrome_profile"], headless=True)
        page = ctx.new_page()
        page.goto("https://platform.deepseek.com/usage", timeout=60000)
        page.wait_for_timeout(3000)
        tok = page.evaluate("localStorage.getItem('userToken')")
        ctx.close()
        return tok


def deepseek_usage_tokens():
    """
    调用网页端内部用量接口，统计今日/本月 token。
    返回结构：data.biz_data.total[]（按模型当月总量）+ days[]（按天，含 date 字段）。
    token 类型：PROMPT_TOKEN / PROMPT_CACHE_HIT_TOKEN / PROMPT_CACHE_MISS_TOKEN / RESPONSE_TOKEN，
    REQUEST 是请求次数，不计入 token。
    """
    tok = get_deepseek_user_token()
    if not tok:
        return "--", "--"
    # userToken 可能是 JSON 串 {"value":"xxx","__version":"0"}，取 value 字段
    if tok.strip().startswith("{"):
        try:
            tok = json.loads(tok).get("value", tok)
        except Exception:
            pass
    now = datetime.now()
    url = f"https://platform.deepseek.com/api/v0/usage/amount?month={now.month}&year={now.year}"
    r = requests.get(url, headers={
        "Authorization": f"Bearer {tok}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "x-app-version": "1.0.0",
    }, timeout=30)
    bd = r.json()["data"]["biz_data"]

    token_types = {"PROMPT_TOKEN", "PROMPT_CACHE_HIT_TOKEN",
                   "PROMPT_CACHE_MISS_TOKEN", "RESPONSE_TOKEN"}

    def sum_usage(usage_list):
        s = 0
        for u in usage_list:
            if u.get("type") in token_types:
                s += int(u.get("amount", 0) or 0)
        return s

    month_sum = sum(sum_usage(item["usage"]) for item in bd.get("total", []))
    today = now.strftime("%Y-%m-%d")
    day_sum = 0
    for day in bd.get("days", []):
        if day.get("date") == today:
            day_sum = sum(sum_usage(item["usage"]) for item in day.get("data", []))
            break

    return fmt_token(day_sum) if day_sum else "--", fmt_token(month_sum) if month_sum else "--"


def get_deepseek():
    r = requests.get("https://api.deepseek.com/user/balance",
                     headers={"Authorization": f"Bearer {CONFIG['deepseek_key']}"}, timeout=30)
    info = r.json()["balance_infos"][0]
    day_tok, month_tok = "--", "--"
    try:
        day_tok, month_tok = deepseek_usage_tokens()
    except Exception as e:
        print(f"[warn] DeepSeek token 用量查询失败: {e}")
    return {
        "ds_balance": info['total_balance'],
        "ds_token_day": day_tok,
        "ds_token_month": month_tok,
    }


# ============ 6. WorkBuddy 积分/Token（扫描本地会话日志） ============
def scan_workbuddy_logs(since_ms=None):
    """
    扫描 ~/.workbuddy/projects/**/*.jsonl，统计今日/本月 token 和积分消耗。
    数据源：每条记录的 providerData.rawUsage.credit（官方积分，与 App 账单同源）
    与 total_tokens（token）。since_ms 用于账本差分（统计该时间之后的积分消耗）。
    """
    import glob as _glob
    base = os.path.expanduser("~/.workbuddy/projects")
    files = _glob.glob(os.path.join(base, "**", "*.jsonl"), recursive=True)
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    month = now.strftime("%Y-%m")
    day_tokens = month_tokens = 0
    day_credit = month_credit = since_credit = 0.0
    for fp in files:
        try:
            fh = open(fp, encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for line in fh:
            try:
                o = json.loads(line)
            except Exception:
                continue
            if not isinstance(o, dict):
                continue
            ts = o.get("timestamp")
            pd = o.get("providerData")
            if not ts or not isinstance(pd, dict):
                continue
            ru = pd.get("rawUsage") or {}
            credit = ru.get("credit")
            tokens = ru.get("total_tokens")
            if credit is None and not tokens:
                continue
            try:
                ts_ms = int(ts)
                dt = datetime.fromtimestamp(ts_ms / 1000.0)
            except Exception:
                continue
            if since_ms is not None and ts_ms >= since_ms and credit is not None:
                since_credit += float(credit)
            dstr = dt.strftime("%Y-%m-%d")
            mstr = dt.strftime("%Y-%m")
            if mstr != month:
                continue
            if credit is not None:
                month_credit += float(credit)
            if tokens:
                month_tokens += int(tokens)
            if dstr == today:
                if credit is not None:
                    day_credit += float(credit)
                if tokens:
                    day_tokens += int(tokens)
        fh.close()
    return day_credit, month_credit, day_tokens, month_tokens, since_credit


def _fmt_tok(n):
    if n >= 1e6:
        return f"{n/1e6:.1f}M"
    if n >= 1e3:
        return f"{n/1e3:.1f}K"
    return str(n)


def get_workbuddy():
    ledger_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wb_ledger.json")
    initial = CONFIG.get("wb_initial_balance")
    since_ms = None
    if initial:
        if not os.path.exists(ledger_path):
            with open(ledger_path, "w", encoding="utf-8") as f:
                json.dump({"balance": float(initial), "ts_ms": int(time.time() * 1000)}, f)
        try:
            with open(ledger_path, encoding="utf-8") as f:
                lg = json.load(f)
            since_ms = lg.get("ts_ms")
        except Exception:
            pass

    day_credit, month_credit, day_tokens, month_tokens, since_credit = scan_workbuddy_logs(since_ms)

    balance = "--"
    if initial:
        balance = f"{float(initial) - since_credit:.2f}"

    return {
        "wb_credits": balance,                          # 积分余额（账本差分）
        "wb_day_used": f"{day_credit:.1f}",             # 今日已用积分
        "wb_month_used": f"{month_credit:.1f}",         # 本月已用积分
        "wb_token_month": _fmt_tok(month_tokens),       # 本月 token
        "wb_token_day": _fmt_tok(day_tokens),           # 今日 token
    }


# ============ 1/2. Codex 额度 + 5h 刷新量 ============
_codex = {"codex_5h": "--", "codex_reset": "--"}


def get_codex():
    """读本机 Codex 登录态(auth.json)，调用 wham/usage 查订阅额度"""
    try:
        auth_path = os.path.expanduser("~/.codex/auth.json")
        with open(auth_path, encoding="utf-8") as f:
            token = json.load(f)["tokens"]["access_token"]
        proxy = CONFIG.get("openai_proxy")
        proxies = {"https": proxy, "http": proxy} if proxy else None
        r = requests.get("https://chatgpt.com/backend-api/wham/usage",
                         headers={"Authorization": f"Bearer {token}",
                                  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                         proxies=proxies, timeout=30)
        if r.status_code != 200:
            return {"codex_5h": "--", "codex_reset": f"HTTP{r.status_code}"}
        d = r.json()
        plan = d.get("plan_type") or "?"
        pw = (d.get("rate_limit") or {}).get("primary_window") or {}
        used = pw.get("used_percent")
        remain = (100 - used) if isinstance(used, (int, float)) else None
        reset_at = pw.get("reset_at")
        reset_str = datetime.fromtimestamp(reset_at).strftime("%m-%d") if reset_at else "?"
        return {
            "codex_5h": f"{int(remain)}%" if remain is not None else "--",
            "codex_reset": f"{plan} · {reset_str}",
        }
    except Exception:
        return {"codex_5h": "--", "codex_reset": "--"}


# ============ 7. 拓竹打印机（局域网 MQTT） ============
_bambu = {"bambu_state": "--", "bambu_pct": "--", "bambu_nozzle": "--"}


def on_bambu_msg(client, userdata, msg):
    try:
        p = json.loads(msg.payload).get("print", {})
        st = p.get("gcode_state")
        if not st:
            return   # 忽略 push_status 等心跳消息
        _bambu.update({
            "bambu_state": BAMBU_STATE_CN.get(st, st),
            "bambu_pct": str(p.get("mc_percent", "--")),
            "bambu_nozzle": str(p.get("nozzle_temper", "--")),
        })
    except Exception:
        pass


def bambu_load_token():
    """读本地缓存的拓竹 token"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bambu_token.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d.get("access_token") or "", d.get("uid") or "", d.get("dev_id") or ""
        except Exception:
            pass
    return "", "", ""


def bambu_login():
    """优先读缓存 token；没有则提示先运行 bambu_login_once.py 登录"""
    token, uid, dev_id = bambu_load_token()
    if token and dev_id:
        return token, uid, dev_id
    print("[warn] 拓竹：未找到有效 token，请先运行 bambu_login_once.py 登录一次")
    return "", "", ""


def bambu_start():
    try:
        token, uid, dev_id = bambu_login()
        if not dev_id:
            print("[warn] 拓竹：未找到绑定设备")
            return None
        c = mqtt.Client()
        c.tls_set()
        c.username_pw_set(f"u_{uid}", token)   # 云 MQTT 用户名 u_{uid}，密码 accessToken
        c.on_message = on_bambu_msg

        def on_connect(client, userdata, flags, rc, *a):
            if rc == 0:
                client.subscribe(f"device/{dev_id}/report")
                client.publish(f"device/{dev_id}/request",
                               json.dumps({"pushing": {"sequence_id": "1", "command": "pushall"}}))

        c.on_connect = on_connect
        c.connect_async("cn.mqtt.bambulab.com", 8883, 60)   # 国内云 MQTT，异步不阻塞
        c.loop_start()
        return c, dev_id
    except Exception as e:
        print(f"[warn] 拓竹连接失败: {e}")
        return None


# ============ 主循环 ============
def main():
    ser = serial.Serial(CONFIG["serial_port"], CONFIG["baud"], timeout=1)
    print(f"串口 {CONFIG['serial_port']} 已打开，开始推送...")
    bambu = bambu_start()
    bambu_client = bambu[0] if bambu else None
    bambu_dev = bambu[1] if bambu else None

    seq = 0
    while True:
        payload = {"ts": int(time.time())}
        fns = [get_deepseek, get_workbuddy]
        if CONFIG.get("enable_codex"):
            fns.append(get_codex)
        for fn in fns:
            try:
                payload.update(fn())
            except Exception as e:
                print(f"[warn] {fn.__name__} 失败: {e}")
        payload.update(_bambu)

        # 定期请求拓竹完整状态
        if bambu_client and bambu_dev:
            try:
                seq += 1
                bambu_client.publish(f"device/{bambu_dev}/request",
                                     json.dumps({"pushing": {"sequence_id": str(seq), "command": "pushall"}}))
            except Exception:
                pass

        line = json.dumps(payload, ensure_ascii=False) + "\n"
        data = line.encode("utf-8")
        # 分块发送：ESP32-S3 USB CDC 一次性收大块数据会丢字节/损坏，分块+间隔最稳
        for i in range(0, len(data), 64):
            ser.write(data[i:i+64])
            time.sleep(0.03)
        print(line.strip())
        time.sleep(CONFIG["interval"])


if __name__ == "__main__":
    main()
