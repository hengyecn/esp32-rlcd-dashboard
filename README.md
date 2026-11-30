# ESP32-S3-RLCD-4.2 数据看板 Skill

把多平台数据（AI 余额、token 用量、积分、打印机状态）实时显示到微雪 4.2 寸反射屏上。

## 这是什么

一个 WorkBuddy Skill，教 AI 助手（或人）从零搭建「微雪 ESP32-S3-RLCD-4.2 数据看板」：

- **架构**：电脑 Python 聚合脚本（抓数据）→ USB 串口 → ESP32-S3（Arduino + U8g2 渲染 4 分屏）
- **7 项数据**：Codex 额度、DeepSeek 余额 + 今日本月 token、WorkBuddy 积分余额/消耗、拓竹打印机状态
- **核心价值**：附带完整可运行代码 + 一份**踩坑清单**（含所有硬坑的根因和铁证，尤其 ESP32-S3 USB CDC 丢字节这个隐蔽大坑）

## 目录结构

```
esp32-rlcd-dashboard/
├── SKILL.md                        # Skill 主说明（架构、部署、快速开始）
├── assets/
│   ├── dashboard.ino               # 板子固件（Arduino + U8g2）
│   └── dashboard-screen.jpg        # 实际效果图
├── references/
│   ├── data-sources.md             # 7 项数据源的接口、鉴权、字段详情
│   └── pitfalls.md                 # 踩坑清单（必读）
└── scripts/
    ├── aggregator.py               # 电脑端聚合脚本（凭证已脱敏为占位符）
    └── bambu_login_once.py         # 拓竹验证码登录（缓存 token 3 个月）
```

## 快速开始

1. 烧录 `assets/dashboard.ino`（Arduino IDE，USB CDC On Boot = Enabled）。
2. 填 `scripts/aggregator.py` 顶部 CONFIG 的凭证占位符。
3. `pip install requests paho-mqtt pyserial playwright && python scripts/aggregator.py`。

详见 `SKILL.md` 和 `references/`。

## 安装为 WorkBuddy Skill

```bash
# 复制到用户级 skills 目录
cp -r esp32-rlcd-dashboard ~/.workbuddy/skills/
```

或参考 WorkBuddy 的 skill-creator 打包分发。

## 免责声明

代码中的凭证已全部替换为占位符，不含任何真实密钥。数据源接口（DeepSeek 内部用量接口、OpenAI wham/usage 等）均为非公开接口，字段可能变动，请以实际抓包为准。
