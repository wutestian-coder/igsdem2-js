from pathlib import Path

BASE_DIR = Path(__file__).parent.parent

GAME_URL = "https://h5.goodluck777.com/"
LOGIN_TIMEOUT = 180
SPIN_TIMEOUT = 10
SPIN_POLL_INTERVAL = 0.5
SPIN_STABLE_THRESHOLD = 0.88
SPIN_STABLE_CONSECUTIVE = 3

SCREENSHOT_DIR = str(BASE_DIR / "screenshots")
REPORT_DIR = str(BASE_DIR / "reports")

# Click positions as ratios of canvas width / height
SPIN_BUTTON_POS = (0.50,  0.91)
BET_PLUS_POS    = (0.616, 0.81)
BET_MINUS_POS   = (0.554, 0.81)

# Reel region for visual stability detection (excludes Jackpot ticker and bottom UI bar)
REEL_REGION = (0.38, 0.15, 0.63, 0.78)
