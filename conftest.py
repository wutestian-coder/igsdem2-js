import os
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from config.settings import GAME_URL, SCREENSHOT_DIR, REPORT_DIR
from pages.slot_page import SlotPage


def pytest_configure(config):
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)


@pytest.fixture(scope="session")
def driver():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    d = webdriver.Chrome(options=options)
    yield d
    d.quit()


@pytest.fixture(scope="session")
def slot_page(driver):
    driver.get(GAME_URL)

    print("\n" + "=" * 55)
    print("Browser opened. Please complete the following steps:")
    print("  1. Log in manually (CAPTCHA + SMS OTP)")
    print("  2. Navigate to the slot game screen")
    print("  3. Confirm the bet amount is set to 100.00")
    print("=" * 55)
    input(">>> Press Enter once you are on the game screen...\n")

    page = SlotPage(driver)
    page.wait_for_game_loaded()

    calibration_shot = os.path.join(SCREENSHOT_DIR, "calibration_game.png")
    page.take_screenshot(calibration_shot)
    print(f"Calibration screenshot saved: {calibration_shot}\n")

    return page
