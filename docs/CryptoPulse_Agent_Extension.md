# 🚀 CryptoPulse Agent: 合約策略功能擴充計劃 (10U 5x Leverage)

> **專案背景**：在現有的網格交易系統基礎上，新增一個獨立的 AI Agent 模組，專門用於執行小額資金的趨勢跟蹤合約交易。

---

## 1. 核心規格 (Project Specs)
* **本金配置**：10 USDT (獨立子帳戶或逐倉保證金)
* **槓桿倍數**：5x (Isolated)
* **標的物**：BTC/USDT 永續合約
* **交易週期**：15 分鐘線 (15m)
* **策略類型**：趨勢跟蹤 + 動能過濾

---

## 2. 技術面分析與邏輯 (Technical Logic)

### 📈 入場訊號：EMA 金叉 + RSI 過濾
* **訊號 1 (趨勢)**：EMA 20 向上穿越 EMA 50 (Golden Cross)。
* **訊號 2 (過濾)**：RSI (14) 介於 40 與 60 之間，確保不是在極端超買區入場。
* **判斷**：
    $$Signal = (EMA_{20} > EMA_{50}) \text{ AND } (40 < RSI < 60)$$

### 🛡️ 風險控管 (Risk Management)
* **止損 (Stop Loss)**：開倉價 $-2\%$ (本金損失 10%)。
* **止盈 (Take Profit)**：開倉價 $+6\%$ (本金獲利 30%)。
* **倉位鎖定**：同一時間僅允許持有一個方向的倉位，避免重複下單。

---

## 3. 模組化組件 (System Modules)

### [M1] 數據與指標模組 (`contract_analyzer.py`)
- 串接現有 API 獲取 `fetch_ohlcv` 15m 數據。
- 使用 `pandas_ta` 計算 EMA 與 RSI 指標。

### [M2] 執行引擎擴充 (`contract_executor.py`)
- **權限檢查**：`exchange.load_markets()` 並確認 Futures 權限。
- **槓桿配置**：`exchange.set_leverage(5, symbol)`。
- **自動下單**：
    - `create_market_order` 執行入場。
    - 立即追隨 `create_order` (Stop Market) 以確保止損單在場上。

### [M3] 日誌與監控 (`agent_logger.py`)
- 整合 Telegram Bot 推送開倉、平倉訊息。
- 記錄每日 PnL (盈虧情況)。

---

## 4. 開發執行步驟 (Execution Roadmap)

1.  **Phase 1**: 在交易所開啟 Testnet (模擬網) 帳戶。
2.  **Phase 2**: 撰寫指標判斷腳本，並在控制台列印 `[SIGNAL DETECTED]` 但不下單。
3.  **Phase 3**: 實作下單函數，測試能否同步掛出止損單。
4.  **Phase 4**: 將合約 Agent 加入現有網格機器人的主循環 (Main Loop) 中。

---

## 5. 2026 市場環境提醒 (Consultant Notes)
* **當前價格參考**：BTC 穩定在 $74,000 區間。
* **宏觀因素**：市場波動率 (VIX) 較高，5x 槓桿需警惕插針行情。
* **警語**：虛擬貨幣並非法定貨幣，市場波動劇烈。程式交易具備技術風險，投資前請務必謹慎評估。

---
*Created by CryptoPulse Consultant - Kevin (2026)*