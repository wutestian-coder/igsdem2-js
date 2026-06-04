# Slot Game Cash Flow Automation Test

Automated cash flow verification for an HTML5 slot game using Selenium WebDriver and Cocos2d-JS engine introspection.

## Overview

This test suite spins the slot game 10 times and verifies the cash flow formula after each spin:

```
balance_after == balance_before - bet + win
```

Values are read directly from the Cocos2d-JS scene node tree via `cc.director.getScene()`, avoiding OCR entirely. OpenCV frame comparison is used to detect when the reels have stopped. Results are written to an Excel report with screenshots.

## Project Structure

```
├── conftest.py               # Pytest fixtures (driver, slot_page)
├── data/
│   └── test_data.json        # Test parameters (bet amount, iterations, delays)
├── pages/
│   └── slot_page.py          # Page object: JS value reading, click actions, dialog handling
├── utils/
│   ├── cv_helper.py          # OpenCV reel-stop detection
│   └── report_helper.py      # Excel report generation (openpyxl)
├── config/
│   └── settings.py           # URLs, timeouts, click coordinates, region constants
├── tests/
│   └── test_slot.py          # TC_SLOT_001: 10-spin cash flow verification
├── screenshots/              # Auto-created; spin screenshots saved here
└── reports/                  # Auto-created; Excel reports saved here
```

## Requirements

- Python 3.9+
- Google Chrome + matching ChromeDriver on PATH

Install dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Edit `data/test_data.json` to adjust test parameters:

```json
{
    "target_bet": 100.0,
    "test_iterations": 10,
    "spin_delay_min": 3.0,
    "spin_delay_max": 6.0
}
```

## Running the Test

```bash
pytest tests/test_slot.py -s -v
```

On startup the browser opens and waits for manual login (CAPTCHA + SMS OTP). Once you are on the game screen with the correct bet amount, press **Enter** to begin the automated run.

## How It Works

### Value Reading (JS)

Game values are read by executing JavaScript inside the game iframe to traverse the Cocos2d-JS scene node tree:

```
UIRoot → SlotUI → DownBar → Bet/LabelBetAmount       (bet amount)
                           → GameWin/NumAnimGameWin   (win amount)
                           → Asset/Credits/NumAnimCredits (balance)
```

`read_stable()` polls until `balance` and `win` are identical for 3 consecutive reads, ensuring counter animations have finished before recording values.

### Reel Stop Detection (OpenCV)

After clicking Spin, the reel region is cropped from each screenshot and compared frame-by-frame using pixel difference. When 3 consecutive frames exceed the similarity threshold, the reels are considered stopped.

### Cash Flow Verification

```python
expected = balance_before - bet + win
result = PASS if abs(expected - balance_after) < 0.5 else FAIL
```

### Output

An Excel report is saved to `reports/` after each run, containing per-spin records with timestamps, all four values, pass/fail result, and an embedded screenshot.

## Test Case

| ID | Title | Expected Result |
|----|-------|----------------|
| TC_SLOT_001 | Slot Cash Flow Verification (10 Spins) | All 10 cash-flow checks pass; Excel report produced |
