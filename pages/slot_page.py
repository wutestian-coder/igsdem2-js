import os
import time
import cv2
import numpy as np
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from config.settings import LOGIN_TIMEOUT, SPIN_BUTTON_POS, BET_PLUS_POS, BET_MINUS_POS, SCREENSHOT_DIR
from utils.cv_helper import CVHelper
from utils.ocr_helper import OCRHelper


class SlotPage:
    _IFRAME = (By.CSS_SELECTOR, "iframe.game-iframe")
    _CANVAS = (By.ID, "GameCanvas")

    def __init__(self, driver):
        self.driver = driver
        self.canvas = None
        self._cv = CVHelper()
        self._ocr = OCRHelper()

    def _switch_to_game_iframe(self, timeout: int = 15):
        """
        切入遊戲 iframe（單層）：
          iframe.game-iframe (h5.goodluck777.com → play.game.jingaming.com，cc 在此)
        """
        self.driver.switch_to.default_content()
        iframe1 = WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located(self._IFRAME)
        )
        self.driver.switch_to.frame(iframe1)

    def wait_for_game_loaded(self):
        """等待遊戲載入完成，切入 iframe 後取得 Canvas。"""
        # 防呆：先回到最上層，避免 context 殘留在某個 iframe
        self.driver.switch_to.default_content()
        wait = WebDriverWait(self.driver, LOGIN_TIMEOUT)
        iframe1 = wait.until(EC.presence_of_element_located(self._IFRAME))
        self.driver.switch_to.frame(iframe1)
        print("  [SlotPage] 已切入遊戲 iframe (game-iframe)")
        # Canvas（等待遊戲引擎載入完成）
        self.canvas = WebDriverWait(self.driver, 60).until(
            EC.presence_of_element_located(self._CANVAS)
        )
        print(f"  [SlotPage] 遊戲 Canvas 已找到: {self.canvas.get_attribute('id')}")

    def _ensure_canvas(self):
        """每次都重新切入 iframe 並重抓 canvas，避免 context 殘留或參考失效。"""
        self._switch_to_game_iframe()
        try:
            self.canvas = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(self._CANVAS)
            )
        except Exception as e:
            raise RuntimeError(f"無法重新取得遊戲 Canvas（可能需要重新登入）：{e}")

    def take_screenshot(self, path: str):
        self._ensure_canvas()
        self.canvas.screenshot(path)

    # ── JS 精確路徑讀值（路徑由 Console 掃描確認）─────────────────────────
    # 路徑：Canvas/root/UIRoot/SlotUI/DownBar/
    #   押注  → Bet/LabelBetAmount
    #   贏分  → GameWin/NumAnimGameWin
    #   籌碼  → Asset/Credits/NumAnimCredits
    _JS_GET_VALUES = """
try {
    if (typeof cc === 'undefined') {
        var found = [];
        ['cc','cocos','Cocos','game','Game','GameApp','App','app',
         'engine','laya','egret','phaser','PIXI'].forEach(function(k){
            if (typeof window[k] !== 'undefined') found.push(k + ':' + typeof window[k]);
        });
        return {
            _diag: true,
            url: document.URL,
            iframes: document.querySelectorAll('iframe').length,
            canvases: document.querySelectorAll('canvas').length,
            globals: found
        };
    }

    if (!cc.director || !cc.director.getScene) {
        return {_ccNotReady: true, ccKeys: Object.keys(cc).slice(0, 20)};
    }

    var scene = cc.director.getScene();
    if (!scene) {
        return {_noScene: true};
    }

    function findByPath(root, parts) {
        var node = root;
        for (var i = 0; i < parts.length; i++) {
            if (!node || !node.children) return null;
            var found = null;
            for (var j = 0; j < node.children.length; j++) {
                if (node.children[j].name === parts[i]) {
                    found = node.children[j];
                    break;
                }
            }
            if (!found) return null;
            node = found;
        }
        var l = node.getComponent && node.getComponent(cc.Label);
        return l ? l.string : null;
    }

    var prefixes = [
        ['Canvas', 'root'],
        ['Canvas'],
        []
    ];
    var base = ['UIRoot', 'SlotUI', 'DownBar'];

    for (var i = 0; i < prefixes.length; i++) {
        var full = prefixes[i].concat(base);
        var bet = findByPath(scene, full.concat(['Bet', 'LabelBetAmount']));
        if (bet !== null) {
            return {
                bet:     bet,
                win:     findByPath(scene, full.concat(['GameWin', 'NumAnimGameWin'])),
                balance: findByPath(scene, full.concat(['Asset', 'Credits', 'NumAnimCredits']))
            };
        }
    }

    // 路徑全失敗：回報場景頂層子節點名稱，方便重新定位
    var topNames = [];
    if (scene.children) {
        scene.children.forEach(function(c){ topNames.push(c.name); });
        // 也列出 Canvas 下的節點
        var canvas = scene.children.find(function(c){ return c.name === 'Canvas'; });
        if (canvas && canvas.children) {
            canvas.children.forEach(function(c){ topNames.push('Canvas/' + c.name); });
        }
    }
    return {_pathFail: true, sceneName: scene.name, topNames: topNames};

} catch (err) {
    return {_jsError: true, message: String(err), stack: String(err.stack || '')};
}
"""

    def _js_values(self):
        """切入 iframe，執行 JS 精確讀取 {balance, win, bet}。"""
        self._switch_to_game_iframe()

        result = self.driver.execute_script(self._JS_GET_VALUES)

        if isinstance(result, dict):
            if result.get('_jsError'):
                raise RuntimeError(
                    f"JS 執行錯誤：{result.get('message')} | {result.get('stack')[:200]}"
                )
            if result.get('_diag'):
                raise RuntimeError(
                    f"cc 未定義 | URL={result.get('url')} | "
                    f"iframes={result.get('iframes')} | canvases={result.get('canvases')} | "
                    f"globals={result.get('globals')}"
                )
            if result.get('_ccNotReady'):
                raise RuntimeError(f"cc 存在但 director 未就緒 | ccKeys={result.get('ccKeys')}")
            if result.get('_noScene'):
                raise RuntimeError("cc.director.getScene() 回傳 null（場景未載入）")
            if result.get('_pathFail'):
                raise RuntimeError(
                    f"路徑不符 | scene={result.get('sceneName')} | "
                    f"頂層節點={result.get('topNames')}"
                )

        if not result:
            raise RuntimeError(f"JS 回傳空值（型別={type(result).__name__}, 值={result}）")

        def parse(v):
            try:
                return float(str(v).replace(',', ''))
            except Exception:
                return 0.0

        balance = parse(result.get('balance'))
        win     = parse(result.get('win'))
        bet     = parse(result.get('bet'))

        print(f"  [JS] balance={balance}  win={win}  bet={bet}")
        return {'balance': balance, 'win': win, 'bet': bet}

    def _read_all(self, screenshot_path: str = ''):
        """JS 讀三個值；失敗時拋出例外（不走 OCR）。"""
        return self._js_values()

    def read_balance(self, screenshot_path: str = '') -> float:
        return self._read_all(screenshot_path)['balance']

    def read_win(self, screenshot_path: str = '') -> float:
        return self._read_all(screenshot_path)['win']

    def read_bet(self, screenshot_path: str = '') -> float:
        return self._read_all(screenshot_path)['bet']

    def read_stable(self, max_wait: float = 10.0, poll: float = 0.4,
                    stable_count: int = 3) -> dict:
        """
        輪詢讀值直到 balance + win 連續 stable_count 次都相同，
        確保 NumAnim 計數動畫已結束，回傳最終穩定的 {balance, win, bet}。
        """
        last = None
        same = 0
        deadline = time.time() + max_wait
        result = None
        while time.time() < deadline:
            result = self._read_all()
            key = (result['balance'], result['win'])
            if last is not None and key == last:
                same += 1
                if same >= stable_count - 1:
                    print(f"  [穩定] balance={result['balance']} win={result['win']} "
                          f"bet={result['bet']}（連續 {stable_count} 次一致）")
                    return result
            else:
                same = 0
            last = key
            time.sleep(poll)
        print(f"  [穩定-逾時] 動畫未在 {max_wait}s 內穩定，採用最後讀值：{result}")
        return result if result else {'balance': 0.0, 'win': 0.0, 'bet': 0.0}

    def click_spin(self):
        self._click_at(*SPIN_BUTTON_POS)

    def click_bet_plus(self):
        self._click_at(*BET_PLUS_POS)

    def click_bet_minus(self):
        self._click_at(*BET_MINUS_POS)

    def set_bet(self, target_bet: float, screenshot_dir: str, max_steps: int = 100) -> float:
        """自動點擊 +/- 將押注調整至 target_bet，用 JS 確認每次結果。"""
        for step in range(max_steps):
            current = self.read_bet()
            if abs(current - target_bet) <= 0.5:
                return current
            if current < target_bet:
                self.click_bet_plus()
            else:
                self.click_bet_minus()
            time.sleep(0.3)
        raise RuntimeError(
            f"set_bet 失敗：{max_steps} 步內無法達到目標 {target_bet}，最後讀值 {current}"
        )

    def verify_bet(self, target_bet: float, screenshot_dir: str = '') -> float:
        """讀取當前押注並驗證。"""
        current = self.read_bet()
        if abs(current - target_bet) > 0.5:
            raise RuntimeError(
                f"押注金額不符：JS 讀到 {current}，預期 {target_bet}。"
            )
        return current

    def dismiss_dialog_if_any(self, screenshot_path: str) -> bool:
        """
        偵測並關閉遊戲對話框（如「連線異常 #990」）。
        掃描對話框 ✓ 按鈕所在的綠色像素區域（y=0.62~0.70），實際按鈕在 y≈0.66。
        """
        stream = np.fromfile(screenshot_path, dtype=np.uint8)
        img = cv2.imdecode(stream, cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        x1, x2 = int(w * 0.46), int(w * 0.54)
        y1, y2 = int(h * 0.62), int(h * 0.70)
        region = img[y1:y2, x1:x2]
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([35, 80, 80]), np.array([90, 255, 255]))
        if np.count_nonzero(mask) / mask.size > 0.05:
            self._click_at(0.50, 0.66)
            time.sleep(1.5)
            return True
        return False

    def wait_for_spin_to_stop(self, screenshot_dir: str, spin_index: int) -> str:
        return self._cv.wait_for_spin_stop(self, screenshot_dir, spin_index)

    def _click_at(self, x_ratio: float, y_ratio: float):
        self._ensure_canvas()
        size = self.canvas.size
        x_offset = int(size['width'] * x_ratio) - size['width'] // 2
        y_offset = int(size['height'] * y_ratio) - size['height'] // 2
        try:
            ActionChains(self.driver)\
                .move_to_element_with_offset(self.canvas, x_offset, y_offset)\
                .click()\
                .perform()
        except Exception as e:
            # ActionChains 失敗（常見 MoveTargetOutOfBounds）→ 改用 JS 直接派發點擊事件
            print(f"  [click] ActionChains 失敗，改用 JS 點擊：{type(e).__name__}")
            self._js_click(x_ratio, y_ratio)

    def _js_click(self, x_ratio: float, y_ratio: float):
        """用 JS 在 canvas 上派發 mousedown/mouseup/click，座標相對 canvas 左上。"""
        self._ensure_canvas()
        self.driver.execute_script("""
            var canvas = arguments[0];
            var xr = arguments[1], yr = arguments[2];
            var rect = canvas.getBoundingClientRect();
            var x = rect.left + rect.width * xr;
            var y = rect.top + rect.height * yr;
            ['mousedown','mouseup','click'].forEach(function(type){
                var ev = new MouseEvent(type, {
                    bubbles: true, cancelable: true, view: window,
                    clientX: x, clientY: y, button: 0
                });
                canvas.dispatchEvent(ev);
            });
        """, self.canvas, x_ratio, y_ratio)
