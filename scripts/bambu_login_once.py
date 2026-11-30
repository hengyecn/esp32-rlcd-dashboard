# -*- coding: utf-8 -*-
"""
拓竹一次性登录脚本：发验证码 -> 输码 -> 登录 -> 缓存 token 到 bambu_token.json

用法：python bambu_login_once.py
登录成功后，aggregator.py 会自动读取 bambu_token.json（token 约 3 个月有效）。
"""
import json
import os
import requests

HOST = "https://api.bambulab.cn"   # 国内；海外账号改 api.bambulab.com
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "bambu_token.json")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def main():
    phone = input("请输入拓竹账号手机号: ").strip()

    # 1. 发验证码
    r = requests.post(f"{HOST}/v1/user-service/user/sendsmscode",
                      json={"phone": phone, "type": "codeLogin"}, headers=HEADERS, timeout=30)
    print("发验证码状态:", r.status_code, r.text[:200])
    if r.status_code != 200:
        print("验证码发送失败，稍后再试")
        return

    code = input("请输入收到的短信验证码: ").strip()

    # 2. 验证码登录
    r2 = requests.post(f"{HOST}/v1/user-service/user/login",
                       json={"account": phone, "code": code}, headers=HEADERS, timeout=30)
    d = r2.json()
    token = d.get("accessToken") or ""
    if not token:
        print("登录失败:", json.dumps(d, ensure_ascii=False)[:300])
        return

    # 3. 拿 uid
    uid = ""
    try:
        r3 = requests.get(f"{HOST}/v1/design-user-service/my/preference",
                          headers={"Authorization": f"Bearer {token}", **HEADERS}, timeout=30)
        d3 = r3.json()
        uid = d3.get("uid") or (d3.get("data") or {}).get("uid") or ""
    except Exception as e:
        print("拿 uid 失败:", e)

    # 4. 拿设备 dev_id
    dev_id = ""
    r4 = requests.get(f"{HOST}/v1/iot-service/api/user/bind",
                      headers={"Authorization": f"Bearer {token}", **HEADERS}, timeout=30)
    devs = r4.json()
    print("设备列表:", json.dumps(devs, ensure_ascii=False)[:600])
    if isinstance(devs, list):
        dev = devs[0] if devs else {}
    else:
        inner = devs.get("devices") or devs.get("data") or []
        dev = (inner[0] if isinstance(inner, list) and inner else {})
    dev_id = dev.get("dev_id") or dev.get("serial") or dev.get("devId") or ""

    # 5. 缓存
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump({"access_token": token, "uid": uid, "dev_id": dev_id}, f, ensure_ascii=False, indent=2)
    print(f"登录成功！dev_id={dev_id}，token 已缓存到 {CACHE}（约 3 个月有效）")


if __name__ == "__main__":
    main()
