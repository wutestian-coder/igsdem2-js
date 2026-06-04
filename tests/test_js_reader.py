"""
Test ID:    TC_JS_001
Test Title: 用 JavaScript 讀取遊戲三個數值（資產/贏分/押注）— 2 次測試
描述:
    嘗試以 Selenium execute_script 直接從遊戲 JS 全域變數讀取值，
    作為 OCR 方案的替代方案驗證。
"""
import os
import time
import random
import json
from datetime import datetime
from pathlib import Path

import pytest

from config.settings import SCREENSHOT_DIR

DATA_PATH = Path(__file__).parent.parent / "data" / "test_data.json"

# ── JavaScript 探測腳本 ──────────────────────────────────────────────────
# 依序嘗試 Cocos2d-JS / LayaAir / Egret / 自訂全域變數等常見路徑
JS_PROBE = """
(function() {
    var result = { balance: null, win: null, bet: null, source: 'unknown', debug: [] };

    // ── 1. Cocos2d-JS 場景節點搜尋 ──
    try {
        var scene = cc && cc.director && cc.director.getScene && cc.director.getScene();
        if (scene) {
            result.debug.push('cc.director OK');
            // 走訪所有子節點，找包含數字的 Label
            function walk(node, depth) {
                if (depth > 8) return;
                if (!node || !node.children) return;
                node.children.forEach(function(child) {
                    var str = '';
                    try { str = child.getComponent && child.getComponent(cc.Label) && child.getComponent(cc.Label).string; } catch(e){}
                    if (!str) try { str = child._sgNode && child._sgNode._labelText; } catch(e){}
                    if (str) result.debug.push('label:' + str);
                    walk(child, depth + 1);
                });
            }
            walk(scene, 0);
        }
    } catch(e) { result.debug.push('cc err:' + e.message); }

    // ── 2. 常見全域物件搜尋 ──
    var candidates = [
        'GameApp', 'gameApp', 'Game', 'game',
        'SlotGame', 'slotGame', 'MainGame', 'mainGame',
        'App', 'app', 'Main', 'main',
        'GameManager', 'gameManager', 'GameController', 'gameController',
        'PlayerData', 'playerData', 'UserData', 'userData',
        'GameData', 'gameData', 'GameState', 'gameState',
    ];
    candidates.forEach(function(name) {
        try {
            var obj = window[name];
            if (!obj) return;
            result.debug.push('found:' + name);
            // 嘗試各種屬性名稱
            var balKeys = ['balance', 'Balance', 'BALANCE', 'money', 'Money', 'gold', 'Gold', 'coins', 'Coins', 'credit', 'Credit', 'asset', 'assets'];
            var winKeys = ['win', 'Win', 'WIN', 'winAmount', 'winScore', 'prize', 'Prize'];
            var betKeys = ['bet', 'Bet', 'BET', 'betAmount', 'betValue', 'stake', 'wager'];
            balKeys.forEach(function(k) { if (obj[k] !== undefined && result.balance === null) result.balance = obj[k]; });
            winKeys.forEach(function(k) { if (obj[k] !== undefined && result.win === null) result.win = obj[k]; });
            betKeys.forEach(function(k) { if (obj[k] !== undefined && result.bet === null) result.bet = obj[k]; });
            if (result.balance !== null) result.source = name;
        } catch(e) {}
    });

    // ── 3. 嘗試 window 頂層屬性暴力搜尋（數值型） ──
    if (result.balance === null) {
        try {
            var topKeys = Object.keys(window);
            topKeys.forEach(function(k) {
                if (result.balance !== null) return;
                try {
                    var v = window[k];
                    if (v && typeof v === 'object' && !Array.isArray(v)) {
                        var sub = Object.keys(v).slice(0, 30);
                        sub.forEach(function(sk) {
                            var sv = v[sk];
                            if (typeof sv === 'number' && sv > 100 && sv < 1000000) {
                                result.debug.push('candidate:' + k + '.' + sk + '=' + sv);
                            }
                        });
                    }
                } catch(e) {}
            });
        } catch(e) {}
    }

    // ── 4. Canvas 像素取色（輔助確認區域是否正確） ──
    try {
        var canvas = document.getElementById('GameCanvas');
        if (canvas) {
            var ctx = canvas.getContext('2d');
            if (ctx) {
                result.canvasSize = { w: canvas.width, h: canvas.height };
                // 採樣資産區中心像素 (依 settings.py: x=0.417, y=0.817)
                var px = Math.floor(canvas.width * 0.417);
                var py = Math.floor(canvas.height * 0.817);
                var pixel = ctx.getImageData(px, py, 1, 1).data;
                result.balancePixel = [pixel[0], pixel[1], pixel[2]];
            }
        }
    } catch(e) { result.debug.push('canvas err:' + e.message); }

    return result;
})();
"""


@pytest.fixture(scope="module")
def test_config():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_js_value_reader(slot_page, test_config):
    """用 JS 探測遊戲數值，僅跑 2 次"""
    target_bet = test_config["target_bet"]
    iterations = 2  # 測試用，只跑 2 次

    print("\n" + "=" * 60)
    print("開始 JS 數值讀取測試（2 次）")
    print("=" * 60)

    for i in range(1, iterations + 1):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"\n── 第 {i} 次 ──────────────────────────")

        # ── Spin 前快照（用於對照 OCR 結果） ──
        shot_before = os.path.join(SCREENSHOT_DIR, f"js_spin_{i}_before.png")
        slot_page.take_screenshot(shot_before)

        # ── OCR 讀取（作為基準） ──
        bal_ocr = slot_page.read_balance(shot_before)
        win_ocr = slot_page.read_win(shot_before)
        bet_ocr = slot_page.read_bet(shot_before)
        print(f"[OCR] 資產={bal_ocr:.2f}  贏分={win_ocr:.2f}  押注={bet_ocr:.2f}")

        # ── JS 探測 ──
        js_result = slot_page.driver.execute_script(JS_PROBE)
        print(f"[JS]  source={js_result.get('source')}")
        print(f"[JS]  balance={js_result.get('balance')}  win={js_result.get('win')}  bet={js_result.get('bet')}")
        print(f"[JS]  canvasSize={js_result.get('canvasSize')}")
        print(f"[JS]  balancePixel={js_result.get('balancePixel')}")
        if js_result.get("debug"):
            print(f"[JS]  debug={js_result['debug'][:10]}")  # 只印前10條

        # ── Spin ──
        slot_page.click_spin()
        shot_after = slot_page.wait_for_spin_to_stop(SCREENSHOT_DIR, i)
        slot_page.dismiss_dialog_if_any(shot_after)

        # ── Spin 後讀取 ──
        js_after = slot_page.driver.execute_script(JS_PROBE)
        bal_after_ocr = slot_page.read_balance(shot_after)
        win_after_ocr = slot_page.read_win(shot_after)

        print(f"\n  [OCR 後] 資產={bal_after_ocr:.2f}  贏分={win_after_ocr:.2f}")
        print(f"  [JS  後] balance={js_after.get('balance')}  win={js_after.get('win')}")

        delay = random.uniform(2.0, 3.0)
        print(f"  等待 {delay:.1f}s 再繼續…")
        time.sleep(delay)

    print("\n✅ JS 讀取測試完成（2 次）")
    print("請對照上方 [OCR] 與 [JS] 的數值是否吻合，確認 JS 路徑是否可用。")
