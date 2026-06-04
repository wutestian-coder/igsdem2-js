# 老虎機金流自動化測試

使用 Selenium WebDriver 搭配 Cocos2d-JS 引擎節點讀值，對 HTML5 老虎機遊戲進行金流驗證的自動化測試專案。

## 專案說明

本測試連續執行 10 次 Spin，每次皆驗證以下金流公式：

```
資產(後) == 資產(前) - 押注 + 贏分
```

數值直接透過 `cc.director.getScene()` 從 Cocos2d-JS 場景節點樹讀取，不依賴 OCR。轉輪停止偵測使用 OpenCV 逐幀比對，測試結果輸出為含截圖的 Excel 報告。

## 專案結構

```
├── conftest.py               # Pytest Fixture（driver、slot_page）
├── data/
│   └── test_data.json        # 測試參數（押注金額、執行次數、延遲設定）
├── pages/
│   └── slot_page.py          # Page Object：JS 讀值、點擊操作、對話框處理
├── utils/
│   ├── cv_helper.py          # OpenCV 轉輪停止偵測
│   └── report_helper.py      # Excel 報告產生（openpyxl）
├── config/
│   └── settings.py           # 網址、逾時、點擊座標、區域常數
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

`read_stable()` 會持續輪詢，直到 `balance` 與 `win` 連續 3 次讀值相同，確保 NumAnim 計數動畫結束後再記錄數值。

### 轉輪停止偵測（OpenCV）

點擊 Spin 後，持續對轉輪區域截圖並逐幀比對像素差異。連續 3 幀相似度超過門檻值時，判定轉輪已停止。

### 金流驗證

```python
expected = balance_before - bet + win
result = PASS if abs(expected - balance_after) < 0.5 else FAIL
```

### 測試報告

每次執行結束後，於 `reports/` 產生 Excel 報告，內含每次 Spin 的時間戳記、四個數值、驗證結果及嵌入截圖。

## 測試案例

| 測試編號 | 測試項目 | 預期結果 |
|----------|----------|----------|
| TC_SLOT_001 | 老虎機金流驗證（10 次） | 全部 10 次金流驗證通過，產出完整 Excel 報告 |
