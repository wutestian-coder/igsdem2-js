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

# Keywords (case-insensitive substring match against scene node names) used to detect
# an active Free Game / Bonus Round screen. This is a best guess — confirm/adjust against
# this game's actual node names (e.g. via the _pathFail diagnostic in slot_page.py) before
# relying on it in production runs.
BONUS_NODE_KEYWORDS = ["bonus", "freegame", "free_game", "freespin", "free_spin"]
BONUS_SCAN_MAX_DEPTH = 8
BONUS_MAX_WAIT = 120.0       # max seconds to wait for a Bonus/Free Game round to finish
BONUS_POLL_INTERVAL = 1.0
