"""
獨立 JS 探測腳本 — 不依賴 pytest/cv2/easyocr
用法:  py -3 js_probe.py
"""
import time
import os
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains

GAME_URL = "https://h5.goodluck777.com/"
SPIN_BUTTON_POS = (0.50, 0.91)

JS_PROBE = """
(function() {
    var r = { balance: null, win: null, bet: null, source: 'unknown', debug: [], canvasSize: null };

    // 1. Cocos2d-JS
    try {
        if (window.cc && cc.director) {
            r.debug.push('cc.director found');
            var scene = cc.director.getScene && cc.director.getScene();
            if (scene) r.debug.push('scene: ' + scene.name);
        }
    } catch(e) { r.debug.push('cc err:' + e.message); }

    // 2. 常見全域物件搜尋
    var names = ['GameApp','gameApp','Game','game','SlotGame','slotGame','MainGame',
                 'App','app','GameManager','gameManager','PlayerData','playerData',
                 'GameData','gameData','GameState','gameState','GameInfo','gameInfo',
                 'GameCore','gameCore','SlotMachine','slotMachine'];
    names.forEach(function(n) {
        try {
            var obj = window[n];
            if (!obj || typeof obj !== 'object') return;
            r.debug.push('found obj: ' + n + ' | keys: ' + Object.keys(obj).slice(0,10).join(','));
            ['balance','Balance','money','Money','gold','coins','credit','asset','assets','totalBalance'].forEach(function(k){
                if (obj[k] !== undefined && r.balance === null){ r.balance = obj[k]; r.source = n+'.'+k; }
            });
            ['win','Win','winAmount','winScore','prize','winCoins'].forEach(function(k){
                if (obj[k] !== undefined && r.win === null) r.win = obj[k];
            });
            ['bet','Bet','betAmount','betValue','stake','wager','betLevel'].forEach(function(k){
                if (obj[k] !== undefined && r.bet === null) r.bet = obj[k];
            });
        } catch(e) {}
    });

    // 3. Canvas 資訊
    try {
        var c = document.getElementById('GameCanvas');
        if (c) {
            r.canvasSize = {w: c.width, h: c.height};
            var gl = c.getContext('webgl') || c.getContext('webgl2');
            r.debug.push(gl ? 'WebGL (pixel read requires readPixels)' : '2D canvas');
        }
    } catch(e) { r.debug.push('canvas err:'+e.message); }

    // 4. 頂層數值屬性掃描
    var numVars = [];
    try {
        Object.keys(window).forEach(function(k) {
            try {
                var v = window[k];
                if (typeof v === 'number' && v > 50 && v < 1000000)
                    numVars.push(k + '=' + v);
            } catch(e){}
        });
    } catch(e) {}
    if (numVars.length) r.debug.push('numVars: ' + numVars.slice(0,10).join(', '));

    return r;
})();
"""


def print_probe(label, res):
    print(f"\n── {label} ─────────────────────────────")
    print(f"  source  : {res.get('source')}")
    print(f"  balance : {res.get('balance')}")
    print(f"  win     : {res.get('win')}")
    print(f"  bet     : {res.get('bet')}")
    print(f"  canvas  : {res.get('canvasSize')}")
    for d in res.get('debug', [])[:20]:
        print(f"  [dbg] {d}")


def click_spin(driver, canvas):
    size = canvas.size
    x_off = int(size['width'] * SPIN_BUTTON_POS[0]) - size['width'] // 2
    y_off = int(size['height'] * SPIN_BUTTON_POS[1]) - size['height'] // 2
    ActionChains(driver).move_to_element_with_offset(canvas, x_off, y_off).click().perform()


def main():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    driver = webdriver.Chrome(options=options)

    try:
        driver.get(GAME_URL)
        print("\n" + "=" * 55)
        print("請手動登入並進入老虎機遊戲畫面")
        print("=" * 55)
        input(">>> 準備好後按 Enter 繼續...\n")

        # 進入 iframe
        wait = WebDriverWait(driver, 60)
        try:
            iframe = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "iframe.game-iframe")))
            driver.switch_to.frame(iframe)
            print("✅ 已切入 iframe")
        except Exception as e:
            print(f"⚠️  找不到 iframe，在主頁探測：{e}")

        # 找 canvas
        try:
            canvas = WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.ID, "GameCanvas"))
            )
            print(f"✅ 找到 GameCanvas，size={canvas.size}")
        except Exception as e:
            print(f"❌ 找不到 GameCanvas：{e}")
            input("按 Enter 結束...")
            return

        # ── 初始探測 ──
        res0 = driver.execute_script(JS_PROBE)
        print_probe("初始狀態", res0)

        # ── Spin 1 ──
        input("\n>>> 按 Enter 執行第 1 次 Spin...")
        click_spin(driver, canvas)
        print("✅ Spin 1 已點擊，等待 6 秒...")
        time.sleep(6)
        res1 = driver.execute_script(JS_PROBE)
        print_probe("Spin 1 後", res1)

        # ── Spin 2 ──
        input("\n>>> 按 Enter 執行第 2 次 Spin...")
        click_spin(driver, canvas)
        print("✅ Spin 2 已點擊，等待 6 秒...")
        time.sleep(6)
        res2 = driver.execute_script(JS_PROBE)
        print_probe("Spin 2 後", res2)

        print("\n" + "=" * 55)
        print("探測完成。")
        if res2.get('balance') is not None:
            print("✅ JS 方案可行！找到數值。")
        else:
            print("❌ JS 無法讀值，遊戲未暴露全域變數，建議繼續用 OCR。")
        print("=" * 55)
        input("按 Enter 關閉瀏覽器...")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()
