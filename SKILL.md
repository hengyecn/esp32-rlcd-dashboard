---
name: esp32-rlcd-dashboard
description: 制作基于微雪 Waveshare ESP32-S3-RLCD-4.2（ST7305 单色 400×300 反射屏）的数据看板。采用「电脑 Python 聚合多数据源 → USB 串口 → ESP32 渲染」架构，把 DeepSeek 余额/今日本月 token、Codex 订阅额度、WorkBuddy 积分余额/消耗、拓竹 Bambu 打印机状态等显示到 4 分屏小屏，每 10 秒刷新。当用户想用 ESP32/微雪屏做数据看板、把 API 余额/用量/设备状态显示到小屏、需要从 DeepSeek/OpenAI/WorkBuddy/拓竹等平台抓取数据、或遇到 ESP32 串口丢数据、固件崩溃、Arduino+U8g2 中文字体渲染问题时使用。
agent_created: true
---

# ESP32-S3-RLCD-4.2 数据看板

把多平台数据（AI 余额、token 用量、积分、打印机状态）实时显示到微雪 4.2 寸反射屏上。

## 核心架构

```
电脑 Python 聚合脚本（抓数据）→ USB 串口 → ESP32-S3（Arduino + U8g2 渲染 4 分屏）
```

**电脑必须插着、开机才能看**——因为 Codex 额度、拓竹登录态、DeepSeek token 等都依赖电脑端的登录态/代理，无法在裸板上复现。这是本方案的根本约束，务必先向用户说明。

## 硬件

- 微雪 **ESP32-S3-RLCD-4.2**（SKU 33298）：ST7305 单色 400×300 反射屏（无背光，需光线）。
- SPI 引脚固定：`SCK=11, MOSI=12, DC=5, CS=40, RST=41`。
- 16MB Flash + 8MB PSRAM，带 WiFi + 原生 USB。

## 何时使用

- 用户想把 API 余额 / 用量 / 设备状态显示到 ESP32 或微雪小屏。
- 用户要抓取 DeepSeek、OpenAI(Codex)、WorkBuddy、拓竹(Bambu Lab) 的数据。
- 遇到 ESP32-S3 串口丢数据、固件崩溃、Arduino+U8g2 中文字体渲染问题。

## 4 分屏布局（400×300 单色）

| 象限 | 数据 | 主值（大号） | 辅助 |
|------|------|-------------|------|
| ① Codex | 订阅额度 | 剩余 % | 计划 · 重置日期 |
| ② DeepSeek | 余额 + token | 余额 | 今日/本月 token |
| ③ WorkBuddy | 积分 | 余额 | 今日/本月已用积分 |
| ④ 拓竹 | 打印状态 | 进度 % | 状态 + 喷头温度 |

## 实际效果

![看板实际效果图](assets/dashboard-screen.jpg)

## 文件索引（本 skill 自带）

| 文件 | 作用 |
|------|------|
| `scripts/aggregator.py` | 电脑端聚合脚本（模板，凭证占位，7 项数据） |
| `scripts/bambu_login_once.py` | 拓竹一次性登录（发验证码 → 缓存 token，3 个月有效） |
| `assets/dashboard.ino` | 板子固件（串口收 JSON → 4 分屏渲染） |
| `references/data-sources.md` | 7 项数据源的接口、鉴权、字段详情 |
| `references/pitfalls.md` | **踩坑清单（必读，含全部硬坑和根因）** |

## 部署步骤

### 1. 烧录固件

1. Arduino IDE：开发板管理器装 `esp32 by Espressif Systems`（≥3.3.0）；库管理器装 `U8g2`（≥2.36.19）、`ArduinoJson`。
2. 开发板选 **ESP32S3 Dev Module**，**USB CDC On Boot = Enabled**（关键）。
3. Flash 16MB、PSRAM 8MB OPI，上传 `assets/dashboard.ino`。

### 2. 部署脚本

```bash
pip install requests paho-mqtt pyserial playwright
playwright install chromium   # 可选，仅当不用 userToken 直接填时
python scripts/aggregator.py
```

### 3. 填配置（`aggregator.py` 顶部 CONFIG）

- `deepseek_key` / `deepseek_user_token`：DeepSeek 平台（key 在 API Keys，userToken 在 F12 控制台 `localStorage.userToken`）。
- `wb_initial_balance`：从 WorkBuddy 客户端「设置→套餐与积分」看一次余额填入，之后脚本用本地日志差分自动算。
- `bambu_account`：拓竹手机号（验证码登录走 `bambu_login_once.py`）。
- `openai_proxy`：访问 chatgpt.com 的代理（Clash 端口，如 7890）。
- `serial_port`：COM 口（设备管理器查，乐鑫 USB-JTAG 设备）。

详细接口见 `references/data-sources.md`，全部踩坑见 `references/pitfalls.md`。
