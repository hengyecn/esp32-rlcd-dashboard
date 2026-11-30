/*
 * ESP32-S3-RLCD-4.2 数据看板固件 (Arduino)
 * 作用：从 USB 串口读取聚合脚本推送的 JSON，渲染成 4 分屏。
 *
 * 依赖库（Arduino IDE 库管理器安装）：
 *   - U8g2  (>= v2.36.19，原生支持 ST7305)
 *   - ArduinoJson
 * 开发板支持：esp32 by Espressif Systems (>= v3.3.0)
 * 开发板选择：ESP32S3 Dev Module，USB CDC On Boot = Enabled
 *
 * 屏幕：ST7305 单色 400x300（U8G2_R1 旋转为横屏）
 * 引脚：SCK=11, MOSI=12, DC=5, CS=40, RST=41
 */
#include <SPI.h>
#include <U8g2lib.h>
#include <ArduinoJson.h>

#define RLCD_SCK  11
#define RLCD_MOSI 12
#define RLCD_DC   5
#define RLCD_CS   40
#define RLCD_RST  41

U8G2_ST7305_300X400_F_4W_HW_SPI u8g2(U8G2_R1, RLCD_CS, RLCD_DC, RLCD_RST);

// 字体：中文 14px（早期验证可显示）+ 大号数字 20px（fub，成熟可靠）
const uint8_t* F_CN  = u8g2_font_wqy14_t_gb2312;
const uint8_t* F_BIG = u8g2_font_fub20_tr;

char rxBuf[1024];
int rxLen = 0;
StaticJsonDocument<4096> g_doc;   // 全局静态 JSON 文档（.bss 段，容量 4096 字节，不占栈不依赖 new）

static String getStr(JsonDocument& doc, const char* key) {
  const char* s = doc[key] | "--";
  return String(s);
}

// 伪加粗：画两次，第二次右移 1px
void drawBoldUTF8(int x, int y, const char* s) {
  u8g2.drawUTF8(x, y, s);
  u8g2.drawUTF8(x + 1, y, s);
}

// 象限：外框 + 标题(居中加粗) + 大号主值(居中) + 辅助行(居中加粗)
void drawQuad(int x, int y, int w, int h, const char* title,
              const char* bigVal, const char* sub) {
  u8g2.drawFrame(x, y, w, h);

  u8g2.setFont(F_CN);
  int tw = u8g2.getUTF8Width(title);
  drawBoldUTF8(x + (w - tw) / 2, y + 24, title);

  u8g2.setFont(F_BIG);
  int bw = u8g2.getUTF8Width(bigVal);
  u8g2.drawUTF8(x + (w - bw) / 2, y + 84, bigVal);

  u8g2.setFont(F_CN);
  int sw = u8g2.getUTF8Width(sub);
  drawBoldUTF8(x + (w - sw) / 2, y + 120, sub);
}

void render(JsonDocument& doc) {
  u8g2.clearBuffer();
  // ① 左上 Codex
  String c1 = getStr(doc, "codex_5h");
  String c2 = getStr(doc, "codex_reset");
  drawQuad(0, 0, 200, 150, "Codex", c1.c_str(), c2.c_str());

  // ② 右上 DeepSeek
  String d1 = getStr(doc, "ds_balance");
  String d2 = "今日" + getStr(doc, "ds_token_day") + " 本月" + getStr(doc, "ds_token_month");
  drawQuad(200, 0, 200, 150, "DeepSeek", d1.c_str(), d2.c_str());

  // ③ 左下 WorkBuddy
  String w1 = getStr(doc, "wb_credits");
  String w2 = "今日" + getStr(doc, "wb_day_used") + " 月" + getStr(doc, "wb_month_used");
  drawQuad(0, 150, 200, 150, "WorkBuddy", w1.c_str(), w2.c_str());

  // ④ 右下 拓竹
  String p1 = getStr(doc, "bambu_pct") + "%";
  String p2 = getStr(doc, "bambu_state") + " " + getStr(doc, "bambu_nozzle") + "C";
  drawQuad(200, 150, 200, 150, "拓竹", p1.c_str(), p2.c_str());

  u8g2.sendBuffer();
}

void setup() {
  Serial.begin(115200);
  SPI.begin(RLCD_SCK, -1, RLCD_MOSI, RLCD_CS);
  u8g2.begin();
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);   // 小字
  u8g2.clearBuffer();
  u8g2.drawUTF8(300, 295, "等待数据...");    // 右下角隐蔽处
  u8g2.sendBuffer();
  Serial.println("RLCD dashboard boot OK");
  Serial.print("DOC_CAP=");
  Serial.println(g_doc.capacity());
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxBuf[rxLen] = '\0';
      DeserializationError err = deserializeJson(g_doc, rxBuf);
      if (err == DeserializationError::Ok) {
        Serial.println("PARSE_OK");
        render(g_doc);
        Serial.println("RENDER_DONE");
      } else {
        Serial.print("JSON_ERR: ");
        Serial.println(err.c_str());
      }
      rxLen = 0;
    } else if (rxLen < (int)sizeof(rxBuf) - 1) {
      rxBuf[rxLen++] = c;
    }
  }
}
