"""
Test ID:    TC_SLOT_001
Test Title: Slot Cash Flow Verification (10 Spins)
Test Steps:
    1. Set bet amount to the value specified in test_data.json
    2. Record player balance before Spin
    3. Click Spin button
    4. Use OpenCV frame comparison to wait for reels to stop
    5. Detect and close any connection-error dialogs
    6. Record win amount and balance after Spin
    7. Verify cash flow: balance(after) == balance(before) - bet + win
    8. Repeat for all iterations and output an Excel report with screenshots
Expected Result:
    Every cash-flow check passes; a complete Excel report is produced
"""
import json
import os
import time
import random
from datetime import datetime
from pathlib import Path

import pytest
from selenium.common.exceptions import InvalidSessionIdException

from config.settings import SCREENSHOT_DIR
from utils.report_helper import SpinRecord, CashFlowResult, verify_cashflow, generate_excel_report

DATA_PATH = Path(__file__).parent.parent / "data" / "test_data.json"


@pytest.fixture(scope="module")
def test_config():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_slot_cashflow(slot_page, test_config):
    target_bet = test_config["target_bet"]
    iterations = test_config["test_iterations"]
    records = []

    bet_actual = slot_page.set_bet(target_bet, SCREENSHOT_DIR)
    print(f"Bet set to {bet_actual}")

    for i in range(1, iterations + 1):
        delay_min = test_config.get("spin_delay_min", 2.0)
        delay_max = test_config.get("spin_delay_max", 4.0)
        time.sleep(random.uniform(delay_min, delay_max))
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        shot_before = os.path.join(SCREENSHOT_DIR, f"spin_{i}_before.png")
        shot_after = shot_before

        balance_before, bet, win, balance_after = 0.0, 0.0, 0.0, 0.0
        failure_reason = ""

        try:
            slot_page.take_screenshot(shot_before)
            balance_before = slot_page.read_balance(shot_before)

            bet = slot_page.read_bet(shot_before)
            if target_bet > 0 and abs(bet - target_bet) / target_bet > 0.5:
                print(f"  [{i:02d}][WARN] bet read as {bet:.2f}, expected ~{target_bet:.2f} "
                      f"(deviation > 50%) — using actual read value in cash-flow check")

            slot_page.click_spin()
            shot_after = slot_page.wait_for_spin_to_stop(SCREENSHOT_DIR, i)

            slot_page.dismiss_dialog_if_any(shot_after)
            bonus_triggered = slot_page.wait_for_bonus_to_finish()
            stable = slot_page.read_stable(max_wait=10.0, poll=0.4, stable_count=3)
            win = stable['win']
            balance_after = stable['balance']

            record = SpinRecord(
                index=i,
                timestamp=timestamp,
                balance_before=balance_before,
                bet=bet,
                win=win,
                balance_after=balance_after,
                result=CashFlowResult.PASS,
                screenshot_path=shot_after,
                bonus_triggered=bonus_triggered,
            )
            record.result = verify_cashflow(record)

        except InvalidSessionIdException as e:
            failure_reason = f"Browser session lost: {type(e).__name__}"
            record = SpinRecord(
                index=i, timestamp=timestamp,
                balance_before=balance_before, bet=bet,
                win=win, balance_after=balance_after,
                result=CashFlowResult.FAIL,
                screenshot_path=shot_before,
                failure_reason=failure_reason,
            )
            records.append(record)
            for j in range(i + 1, iterations + 1):
                records.append(SpinRecord(
                    index=j, timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    balance_before=0, bet=0, win=0, balance_after=0,
                    result=CashFlowResult.FAIL,
                    failure_reason="Browser session lost, skipped",
                ))
            print(f"[{i:02d}] {failure_reason} — aborting")
            break

        except Exception as e:
            failure_reason = str(e)
            record = SpinRecord(
                index=i, timestamp=timestamp,
                balance_before=balance_before, bet=bet,
                win=win, balance_after=balance_after,
                result=CashFlowResult.FAIL,
                screenshot_path=shot_before,
                failure_reason=failure_reason,
            )

        records.append(record)
        status = "PASS" if record.result == CashFlowResult.PASS else "FAIL"
        print(
            f"[{i:02d}] {timestamp} | "
            f"balance_before={record.balance_before:.2f} | bet={record.bet:.2f} | "
            f"win={record.win:.2f} | balance_after={record.balance_after:.2f} | "
            f"{status}"
            + (f" ({failure_reason})" if failure_reason else "")
        )

    report_path = generate_excel_report(records)
    print(f"\nReport saved: {report_path}")

    failed = [r for r in records if r.result == CashFlowResult.FAIL]
    assert not failed, (
        f"{len(failed)}/{iterations} cash-flow checks failed, "
        f"failed iterations: {[r.index for r in failed]}"
    )
