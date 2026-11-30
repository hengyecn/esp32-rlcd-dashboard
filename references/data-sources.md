# 7 项数据源接口详情

| # | 数据 | 来源 | 接口/方式 | 鉴权 |
|---|------|------|-----------|------|
| 1 | Codex 额度 | OpenAI | `GET chatgpt.com/backend-api/wham/usage` | 读 `~/.codex/auth.json` access_token（JWT），走代理 |
| 2 | Codex 5h 窗口 | OpenAI | 同上接口的 `primary_window` | 同上 |
| 3 | DeepSeek 余额 | DeepSeek | `GET api.deepseek.com/user/balance` | `Bearer sk-xxx` |
| 4 | DeepSeek 今日 token | DeepSeek | `GET platform.deepseek.com/api/v0/usage/amount?month&year` | 网页 `localStorage.userToken` |
| 5 | DeepSeek 本月 token | DeepSeek | 同上 | 同上 |
| 6 | WorkBuddy 积分余额/消耗 | WorkBuddy | 扫描 `~/.workbuddy/projects/**/*.jsonl` | 无需 token |
| 7 | 拓竹状态 | Bambu | 云 MQTT `cn.mqtt.bambulab.com:8883` 订阅 `device/{dev_id}/report` + 发 `pushall` | 用户名 `u_{uid}` + accessToken |

---

## 1/2. Codex 额度（OpenAI）

- 端点：`GET https://chatgpt.com/backend-api/wham/usage`
- 鉴权：读本机 `~/.codex/auth.json` → `tokens.access_token`（JWT），请求头 `Authorization: Bearer <token>`。
- **必须走代理**（Clash 等，如 `http://127.0.0.1:7890`），否则 502。
- 返回关键字段：
  - `plan_type`：计划（如 `free` / `plus` / `pro`）
  - `rate_limit.primary_window.used_percent`：主窗口已用百分比，`100 - used` = 剩余额度
  - `rate_limit.primary_window.reset_at`：Unix 时间戳，转成 `月-日` 显示重置日期
- 注意：免费账号可能 `secondary_window` 为 null（无 5 小时窗口），额度一直 100%（因为走第三方模型没消耗）。

## 3. DeepSeek 余额

- 端点：`GET https://api.deepseek.com/user/balance`
- 鉴权：`Authorization: Bearer <sk-开头的 API Key>`
- 返回：`balance_infos[0].total_balance`（余额）+ `currency`（币种，CNY/USD）

## 4/5. DeepSeek token 用量

- 端点：`GET https://platform.deepseek.com/api/v0/usage/amount?month={月}&year={年}`
- 鉴权：网页登录态 `localStorage.userToken`（登录 platform.deepseek.com 后 F12 控制台取）。注意 userToken 可能是 JSON 串 `{"value":"xxx","__version":"0"}`，要取 `value` 字段。
- 返回：`data.biz_data.total[]`（按模型的当月总量）+ `data.biz_data.days[]`（按天，含 `date` 字段）。
- token 类型：`PROMPT_TOKEN` / `PROMPT_CACHE_HIT_TOKEN` / `PROMPT_CACHE_MISS_TOKEN` / `RESPONSE_TOKEN`（`REQUEST` 是请求次数，不计入 token）。
- 今日 token = 遍历 `days[]` 找 `date == 今天` 的记录求和；本月 = 遍历 `total[]` 求和。

## 6. WorkBuddy 积分 / token

- **数据源（关键）**：本地会话日志 `~/.workbuddy/projects/**/*.jsonl`，每条记录含：
  - `providerData.rawUsage.credit`：官方积分消耗（与 App 账单同源）
  - `providerData.rawUsage.total_tokens`：token 数
  - `timestamp`：Unix 毫秒时间戳
- 今日/本月 = 按 `timestamp` 过滤当天/当月求和。
- 余额 = 初始余额 − 累计消耗（账本差分，`wb_ledger.json` 记录起点时间戳）。
- **为什么不用接口**：WorkBuddy 的 `accessToken` 本地加密拿不到（Local Storage/命名管道/本地服务全加密），网页 Cookie 会过期。日志是最可靠、无需鉴权的数据源。

## 7. 拓竹打印机状态

- 登录（验证码）：`POST {host}/v1/user-service/user/sendsmscode`（`{"phone": 手机号, "type": "codeLogin"}`）→ `POST {host}/v1/user-service/user/login`（`{"account": 手机号, "code": 验证码}`）→ 返回 `accessToken`（约 3 个月有效）。
- 拿 uid：`GET {host}/v1/design-user-service/my/preference`。
- 拿 dev_id：`GET {host}/v1/iot-service/api/user/bind`。
- 云 MQTT：`cn.mqtt.bambulab.com:8883`（国内）/ `us.mqtt.bambulab.com`（海外），用户名 `u_{uid}`，密码 accessToken。
- 订阅 `device/{dev_id}/report`，连上后发 `pushall` 命令（publish 到 `device/{dev_id}/request`）：
  ```json
  {"pushing": {"sequence_id": "1", "command": "pushall"}}
  ```
- 返回 `print` 对象关键字段：`gcode_state`（IDLE/RUNNING/PAUSE/FINISH/FAILED）、`mc_percent`（进度%）、`nozzle_temper`（喷头温度）、`bed_temper`、`layer_num`/`total_layer_num`、`mc_remaining_time`（剩余分钟）、`subtask_name`（文件名）。
- host：国内 `https://api.bambulab.cn`，海外 `https://api.bambulab.com`。
