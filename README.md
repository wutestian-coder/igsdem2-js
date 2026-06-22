# 老虎機金流自動化測試

使用 Selenium WebDriver 搭配 Cocos2d-JS 引擎節點讀值，對 HTML5 老虎機遊戲進行金流驗證的自動化測試專案。

## 專案說明

本測試連續執行 10 次 Spin，每次皆驗證以下金流公式：

```
資產(後) == 資產(前) - 押注 + 贏分
```

數值直接透過 `cc.director.getScene()` 從 Cocos2d-JS 場景節點樹讀取，不依賴 OCR。轉輪停止偵測使用 OpenCV 逐幀比對，測試結果輸出為含截圖的 Excel 報告。

測試同時處理以下異常情境：
- **Free Game / Bonus Round**：偵測到Bonus進行中會等它結束才讀取最終數值，避免讀到過渡期的暫態值
- **讀值失敗**：JS讀不到節點或值非數字時會直接拋出例外標記為FAIL，不會悄悄當作0計入金流公式
- **押注異常**：實際押注與目標差異過大時會印出警告，但仍以真實讀值參與驗證，不做假設性替換
- **押注設定震盪**：`set_bet` 偵測到同一押注值反覆出現（增減量與目標對不齊）會快速失敗，不會空等到逾時

## 專案結構

```
├── conftest.py               # Pytest Fixture（driver、slot_page）
├── data/
│   └── test_data.json        # 測試參數（押注金額、執行次數、延遲設定）
├── pages/
│   └── slot_page.py          # Page Object：JS 讀值、Bonus偵測、點擊操作、對話框處理
├── utils/
│   ├── cv_helper.py          # OpenCV 轉輪停止偵測
│   └── report_helper.py      # Excel 報告產生（openpyxl）
├── config/
│   └── settings.py           # 網址、逾時、點擊座標、區域常數、Bonus偵測關鍵字
├── tests/
│   └── test_slot.py          # TC_SLOT_001：10 次金流驗證
├── screenshots/              # 自動建立；存放各次 Spin 截圖
└── reports/                  # 自動建立；存放 Excel 報告
```

## 環境需求

- Python 3.9+
- Google Chrome + 對應版本的 ChromeDriver（需在 PATH 中）

安裝相依套件：

```bash
pip install -r requirements.txt
```

## 測試參數設定

編輯 `data/test_data.json` 調整測試內容：

```json
{
    "target_bet": 100.0,
    "test_iterations": 10,
    "spin_delay_min": 3.0,
    "spin_delay_max": 6.0
}
```

Bonus偵測相關參數在 `config/settings.py`：

```python
BONUS_NODE_KEYWORDS = ["bonus", "freegame", "free_game", "freespin", "free_spin"]
BONUS_SCAN_MAX_DEPTH = 8
BONUS_MAX_WAIT = 120.0       # 等待Bonus結束的最長秒數
BONUS_POLL_INTERVAL = 1.0
```

> **注意**：`BONUS_NODE_KEYWORDS` 是依常見命名猜測的關鍵字清單，不保證符合此遊戲實際的節點名稱。建議實際觸發一次Bonus，比對場景節點名稱後再調整此清單，否則偵測可能完全抓不到。

## 執行方式

```bash
pytest tests/test_slot.py -s -v
```

啟動後瀏覽器會自動開啟，需手動完成登入（圖片驗證碼 + 簡訊 OTP）。進入遊戲畫面並確認押注金額後，按 **Enter** 開始自動執行。

## 運作原理

### 數值讀取（JavaScript）

在遊戲 iframe 內執行 JavaScript，透過 Cocos2d-JS 場景節點樹讀取三個數值：

```
UIRoot → SlotUI → DownBar → Bet/LabelBetAmount            (押注)
                           → GameWin/NumAnimGameWin        (贏分)
                           → Asset/Credits/NumAnimCredits  (資產)
```

`read_stable()` 會持續輪詢，直到 `balance` 與 `win` 連續 3 次讀值相同，確保 NumAnim 計數動畫結束後再記錄數值。若節點找不到或值非數字，會直接拋出例外，不會被當作 `0` 靜默處理。

### Free Game / Bonus Round 偵測

點擊Spin後，等轉輪視覺停止、關閉可能的斷線對話框，接著掃描場景樹是否存在符合 `BONUS_NODE_KEYWORDS` 關鍵字且為啟用狀態的節點。偵測到Bonus進行中時持續輪詢，直到該節點消失（Bonus結束）才繼續讀取最終的贏分與資產，避免在多輪免費遊戲尚未結算完畢時提早讀值造成誤判。是否觸發Bonus會記錄在Excel報告中。

### 轉輪停止偵測（OpenCV）

點擊 Spin 後，持續對轉輪區域截圖並逐幀比對像素差異。連續 3 幀相似度超過門檻值時，判定轉輪已停止。

### 金流驗證

```python
expected = balance_before - bet + win
result = PASS if abs(expected - balance_after) < 0.5 else FAIL
```

押注金額一律採用JS實際讀到的值參與計算；若與目標押注偏差超過50%會印出警告，但不會用假設值取代真實讀值，避免掩蓋真正的異常。

### 測試報告

每次執行結束後，於 `reports/` 產生 Excel 報告，內含每次 Spin 的時間戳記、四個數值、是否觸發Bonus、驗證結果及嵌入截圖。

## 測試案例

| 測試編號 | 測試項目 | 預期結果 |
|----------|----------|----------|
| TC_SLOT_001 | 老虎機金流驗證（10 次） | 全部 10 次金流驗證通過，產出完整 Excel 報告 |
