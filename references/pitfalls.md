# 踩坑清单（必读）

按「致命程度」从高到低排列。每个坑都标注了**现象 → 根因 → 解法 → 铁证**，避免后来者重走弯路。

---

## 一、致命坑：ESP32-S3 USB CDC 一次性收大块数据丢字节（最终根因）

- **现象**：屏幕始终停在「等待数据」，固件静默崩溃，连错误日志都打不出来。
- **根因**：ESP32-S3 原生 USB 虚拟串口（USB CDC）一次性接收超过约 270 字节的数据时会**丢字节/损坏**，导致 JSON 残缺、`deserializeJson` 崩溃。
- **解法**：发送端**分块 + 小间隔**发送，每块 ≤64 字节、间隔 ≥15ms（脚本里用 64 字节/30ms 最稳）。
  ```python
  data = line.encode("utf-8")
  for i in range(0, len(data), 64):
      ser.write(data[i:i+64])
      time.sleep(0.03)
  ```
- **铁证**：逐字节慢速发送 → `PARSE_OK`；一次性发送 → 崩溃；分块发送 → 稳定成功。
- **排查教训**：这个坑极其隐蔽，因为它伪装成了「中文问题」「容量问题」「字体问题」。定位方法：用「逐字节慢速发送 vs 一次性发送」做对照实验，能一刀切开是「串口传输」还是「固件解析」。

---

## 二、弯路坑（排查中被逐一排除的假根因，别踩）

### 2.1 JsonDocument 容量不足

- **现象**：JSON 超过约 260 字节时固件崩溃。
- **真相**：`StaticJsonDocument<1024>` 容量不够是真实问题，但**不是最终根因**。即使换成 `StaticJsonDocument<4096>`（`DOC_CAP=4096` 已确认），大 JSON 依然崩——因为真正的根因是串口丢字节。
- **正确做法**（仍需这样做）：JSON 文档用**全局静态分配** `StaticJsonDocument<4096>`（放 `.bss` 段，不占栈、不依赖 `new`），不要用 `DynamicJsonDocument`（全局构造时堆分配可能异常）、也不要放 loop 局部（栈溢出）。

### 2.2 String 逐字节 append

- **现象**：数据快速到达时固件崩溃。
- **真相**：`String lineBuf; lineBuf += c;` 逐字节 append 会反复 realloc 导致堆损坏，也是隐患但不是最终根因。
- **正确做法**：接收缓冲用**固定 char 数组**（O(1) 写入，无堆分配）：
  ```cpp
  char rxBuf[1024];
  int rxLen = 0;
  // loop 里：rxBuf[rxLen++] = c;  遇 '\n' 时 rxBuf[rxLen]='\0' 再解析
  ```

### 2.3 中文字形缺失

- **现象**：怀疑「完成」等汉字字形缺失导致 drawUTF8 崩溃。
- **真相**：wqy 中文字库字形齐全，中文短串测试完全正常。崩溃跟中文无关，是串口丢字节。
- **结论**：U8g2 的 wqy 系列（wqy12/wqy14/wqy16）都能显示中文，放心用 `drawUTF8`。

---

## 三、配置坑（固件/串口）

### 3.1 COM 口被占用

- **现象**：上传固件报 `Could not open COM3, the port is busy`；脚本报 `PermissionError 拒绝访问`。
- **根因**：`python aggregator.py` 和 Arduino IDE 串口监视器**不能同时开**，都占 COM 口。
- **解法**：上传前先停脚本（Ctrl+C）；跑脚本前关掉串口监视器。口诀：**停脚本 → 上传 → 跑脚本**。

### 3.2 USB CDC On Boot = Disabled

- **现象**：脚本 `ser.write()` 写入超时、读回为空，屏幕无反应。
- **根因**：固件的 `Serial` 跑到了 UART0（GPIO43/44），而 USB-C 口的数据固件读不到。
- **解法**：Arduino IDE 工具菜单里 **USB CDC On Boot = Enabled**，重新上传。

### 3.3 MQTT 阻塞

- **现象**：脚本启动时卡住，迟迟不推数据。
- **解法**：拓竹云 MQTT 用 `connect_async()`，不要用阻塞的 `connect()`。

### 3.4 stdout 缓冲

- **现象**：调试时脚本输出被吞，看不到打印。
- **解法**：`python -u aggregator.py`（无缓冲）。

### 3.5 Python 环境不一致

- **现象**：`pip install` 装的依赖，脚本却报 `ModuleNotFoundError`。
- **根因**：环境里可能有多个 Python（如 WorkBuddy 内置 Python vs 用户装的 Python 3.13），`pip` 装到了一个、脚本用的是另一个。
- **解法**：用完整路径调用确认装依赖的那个 Python，或统一环境。

---

## 四、数据源坑（接口/鉴权）

### 4.1 WorkBuddy 积分/token：accessToken 本地拿不到

- **现象**：网页版抓 Cookie → 401；客户端 DevTools 被禁；本地文件全加密。
- **根因**：WorkBuddy 登录态保护严，`accessToken` 加密存储（Local Storage/命名管道/本地服务/MCP token 全试过无效）。
- **正确数据源**：扫描本机会话日志 `~/.workbuddy/projects/**/*.jsonl`，读 `providerData.rawUsage.credit`（官方积分，与 App 账单同源）和 `rawUsage.total_tokens`。余额用「初始余额 − 累计 credit」差分（`wb_ledger.json` 记账本）。

### 4.2 WorkBuddy 网页版 Cookie 鉴权无效

- **真相**：网页版用 Cookie，但 Cookie 是会话级、会过期；客户端才用 `Authorization: Bearer + X-Account-Uid`。既然走日志数据源，**两者都不需要了**。

### 4.3 DeepSeek token 用量无公开 API

- **真相**：官方只有 `/user/balance`（余额），没有 token 用量公开接口。
- **解法**：用网页端内部接口 `GET platform.deepseek.com/api/v0/usage/amount?month&year`，鉴权用网页登录态 `localStorage.userToken`（和 `sk-` API key 是两套凭证）。返回 `data.biz_data.total[]`（按模型当月量）+ `days[]`（按天），token 类型是 `PROMPT_TOKEN`/`PROMPT_CACHE_HIT_TOKEN`/`PROMPT_CACHE_MISS_TOKEN`/`RESPONSE_TOKEN`（`REQUEST` 是次数不算）。

### 4.4 Codex 额度无公开 API

- **真相**：OpenAI 不公开 Codex 额度 REST API。
- **解法**：读本机 `~/.codex/auth.json` 的 `tokens.access_token`（JWT），调 `GET chatgpt.com/backend-api/wham/usage`。**需要代理**（Clash 端口如 7890），否则 502。返回 `plan_type`、`rate_limit.primary_window.used_percent`（用 `100 - used` 得剩余）。

### 4.5 拓竹云 MQTT：地址 + pushall

- **坑 1（地址）**：国内账号用 **`cn.mqtt.bambulab.com`**，不是 `us.mqtt.bambulab.com`（用 us 会认证失败 rc=5）。
- **坑 2（pushall）**：连上后只会收到 `push_status` 心跳，必须主动发 `pushall` 命令才返回完整打印状态。
- **坑 3（验证码登录）**：手机号账号可能没设密码（`loginType: verifyCode`），要走 `sendsmscode` 发码 + `login` 带 `code`，token 约 3 个月有效，缓存到 `bambu_token.json`。
- **坑 4（用户名）**：云 MQTT 用户名是 `u_{uid}`，密码是 accessToken。

---

## 五、字体/渲染坑

- **中文字体**：U8g2 内置 wqy 系列（`u8g2_font_wqy14_t_gb2312` 等），用 `drawUTF8` 画，无需自己嵌字库。
- **数字大字**：用 fub 系列（`u8g2_font_fub20_tr` 等，20px 等宽数字）比 logisoso 更稳。
- **伪加粗**：中文没有粗体，画两次偏移 1px 即可（`drawUTF8(x,y,s)` + `drawUTF8(x+1,y,s)`）。
- **反射屏**：无背光，需在光线充足处看，否则以为「没显示」。

---

## 六、Arduino 编译坑

- **模板与 .ino 冲突**：`.ino` 文件不支持 `template`，会报 `redeclared as different kind of entity`。函数参数用固定类型（如 `StaticJsonDocument<4096>&` 或 `JsonDocument&`），别用模板。
- **`.ino` 必须在同名文件夹**：`dashboard.ino` 要放在 `dashboard/` 目录内，否则 IDE 弹窗要求移动。

---

## 七、排查方法论（最重要的一条）

当 ESP32 看板「屏幕没数据」时，按此顺序排查，不要跳步：

1. **脚本端有没有推数据**：前台跑脚本看 JSON 是否打印、`ser.write` 是否成功。
2. **板子 USB 通不通**：读启动日志，看到 `RLCD dashboard boot OK` 即通。
3. **数据到没到固件**：固件里加串口诊断（`PARSE_OK`/`RENDER_DONE`/`JSON_ERR`），发数据读回传。
4. **串口传输 vs 固件解析**：用「逐字节慢速发送 vs 一次性发送」对照实验，一刀切开。
5. **屏幕硬件 vs 渲染**：setup 里画固定内容（如「等待数据」），能显示则硬件和 sendBuffer 正常，问题在 render。

多数「没数据」最终都指向**串口丢字节**，先做第 4 步能省大量时间。
