"""
純 JS 探測：不依賴 OCR/cv2，只確認能否從遊戲 JS 全域變數讀到數值。
執行前需手動登入並進入遊戲畫面，然後在終端按 Enter。
用法:  py -3 -m pytest tests/test_js_probe_only.py -s -v
"""
import time
import os
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from config.settings import GAME_URL, SCREENSHOT_DIR

JS_PROBE = """
(function() {
    var r = { balance: null, win: null, bet: null, source: 'unknown', debug: [], canvasSize: null };

    // 1. Cocos2d-JS
    try {
        if (window.cc && cc.director) {
            r.debug.push('cc.director found');
            var scene = cc.director.getScene && cc.director.getScene();
            if (scene) r.debug.push('scene found');
        }
    } catch(e) { r.debug.push('cc err:' + e.message); }

    // 2. 常見全域物件
    var names = ['GameApp','gameApp','Game','game','SlotGame','slotGame','MainGame',
                 'App','app','GameManager','gameManager','PlayerData','playerData',
                 'GameData','gameData','GameState','gameState','GameInfo','gameInfo',
                 'window.balance','window.userBalance'];
    names.forEach(function(n) {
        try {
            var obj = window[n];
            if (!obj || typeof obj !== 'object') return;
            r.debug.push('obj:' + n + ' keys:' + Object.keys(obj).slice(0,8).join(','));
            ['balance','Balance','money','Money','gold','coins','credit','asset','assets'].forEach(function(k){
                if (obj[k] !== undefined && r.balance === null){ r.balance = obj[k]; r.source = n+'.'+k; }
            });
            ['win','Win','winAmount','winScore','prize'].forEach(function(k){
                if (obj[k] !== undefined && r.win === null) r.win = obj[k];
            });
            ['bet','Bet','betAmount','betValue','stake','wager'].forEach(function(k){
                if (obj[k] !== undefined && r.bet === null) r.bet = obj[k];
            });
        } catch(e) {}
    });

    // 3. Canvas size & WebGL check
    try {
        var c = document.getElementById('GameCanvas');
        if (c) {
            r.canvasSize = {w: c.width, h: c.height};
            var gl = c.getContext('webgl') || c.getContext('webgl2') || c.getContext('experimental-webgl');
            r.debug.push(gl ? 'WebGL detected (pixel read blocked by CORS)' : '2D canvas');
            if (!gl) {
                var ctx2d = c.getContext('2d');
                if (ctx2d) {
                    // 採樣資産區像素
                    var px = Math.floor(c.width * 0.417), py = Math.floor(c.height * 0.817);
                    var px2 = ctx2d.getImageData(px, py, 1, 1).data;
                    r.balPixel = [px2[0], px2[1], px2[2]];
                }
            }
        }
    } catch(e) { r.debug.push('canvas err:'+e.message); }

    // 4. 暴力搜尋 window 頂層數值屬性
    try {
        Object.keys(window).forEach(function(k) {
            if (r.balance !== null) return;
            try {
                var v = window[k];
                if (typeof v === 'number' && v > 100 && v < 100000)
                    r.debug.push('num:' + k + '=' + v);
            } catch(e){}
        });
    } catch(e) {}

    return r;
})();
"""

JS_SPIN = """
(function() {
    // 嘗試直接呼叫遊戲 spin 函數
    var tried = [];
    var spinFns = ['spin','Spin','doSpin','startSpin','onSpin','clickSpin','startGame','onSpinClick'];
    var objs = [window, window.GameApp, window.game, window.App, window.gameApp];
    objs.forEach(function(obj) {
        if (!obj) return;
        spinFns.forEach(function(fn) {
            if (typeof obj[fn] === 'function') tried.push(obj.constructor.name + '.' + fn);
        });
    });
    return tried;
})();
"""


@pytest.fixture(scope="module")
def driver_js():
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    d = webdriver.Chrome(options=options)
    yield d
    d.quit()


def test_js_probe(driver_js):
    driver_js.get(GAME_URL)
    print("\n" + "=" * 55)
    print("請手動登入並進入老虎機遊戲畫面")
    print("=" * 55)
    input(">>> 準備好後按 Enter 繼續...\n")

    # 進入 iframe
    wait = WebDriverWait(driver_js, 60)
    try:
        iframe = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "iframe.game-iframe")))
        driver_js.switch_to.frame(iframe)
        print("✅ 已切入 iframe")
    except Exception as e:
        print(f"⚠️  找不到 iframe，直接在主頁探測：{e}")

    # 等待 canvas
    try:
        canvas = WebDriverWait(driver_js, 30).until(
            EC.presence_of_element_located((By.ID, "GameCanvas"))
        )
        print(f"✅ 找到 GameCanvas，size={canvas.size}")
    except Exception as e:
        print(f"⚠️  找不到 GameCanvas：{e}")

    # ── 初始探測 ──
    print("\n[探測 1] 初始狀態：")
    res = driver_js.execute_script(JS_PROBE)
    _print_probe(res)

    # ── 嘗試找 spin 函數 ──
    spin_fns = driver_js.execute_script(JS_SPIN)
    print(f"[JS Spin 函數] {spin_fns if spin_fns else '未找到'}")

    # ── 點擊 Spin（座標方式） ──
    from config.settings import SPIN_BUTTON_POS
    size = canvas.size
    x_off = int(size['width'] * SPIN_BUTTON_POS[0]) - size['width'] // 2
    y_off = int(size['height'] * SPIN_BUTTON_POS[1]) - size['height'] // 2
    ActionChains(driver_js).move_to_element_with_offset(canvas, x_off, y_off).click().perform()
    print("✅ 已點擊 Spin")

    time.sleep(2)

    # ── Spin 後探測 ──
    print("\n[探測 2] Spin 後狀態：")
    res2 = driver_js.execute_script(JS_PROBE)
    _print_probe(res2)

    time.sleep(4)

    # ── 再一次 Spin ──
    ActionChains(driver_js).move_to_element_with_offset(canvas, x_off, y_off).click().perform()
    print("✅ 已點擊 Spin（第 2 次）")
    time.sleep(6)

    print("\n[探測 3] 第 2 次 Spin 後：")
    res3 = driver_js.execute_script(JS_PROBE)
    _print_probe(res3)

    print("\n✅ 探測完成")
    print("若 balance/win/bet 均為 null，代表遊戲沒有暴露全域變數，需改用 OCR。")


def _print_probe(res):
    print(f"  source  : {res.get('source')}")
    print(f"  balance : {res.get('balance')}")
    print(f"  win     : {res.get('win')}")
    print(f"  bet     : {res.get('bet')}")
    print(f"  canvas  : {res.get('canvasSize')}")
    print(f"  balPixel: {res.get('balPixel')}")
    debug = res.get('debug', [])
    if debug:
        print(f"  debug   : {debug[:15]}")
