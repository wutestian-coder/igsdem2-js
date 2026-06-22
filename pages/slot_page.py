import json
import os
import time
import cv2
import numpy as np
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from config.settings import (
    LOGIN_TIMEOUT, SPIN_BUTTON_POS, BET_PLUS_POS, BET_MINUS_POS, SCREENSHOT_DIR,
    BONUS_NODE_KEYWORDS, BONUS_SCAN_MAX_DEPTH, BONUS_MAX_WAIT, BONUS_POLL_INTERVAL,
)
from utils.cv_helper import CVHelper


class SlotPage:
    _IFRAME = (By.CSS_SELECTOR, "iframe.game-iframe")
    _CANVAS = (By.ID, "GameCanvas")

    def __init__(self, driver):
        self.driver = driver
        self.canvas = None
        self._cv = CVHelper()

    def _switch_to_game_iframe(self, timeout: int = 15):
        self.driver.switch_to.default_content()
        iframe = WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located(self._IFRAME)
        )
        self.driver.switch_to.frame(iframe)

    def wait_for_game_loaded(self):
        self.driver.switch_to.default_content()
        wait = WebDriverWait(self.driver, LOGIN_TIMEOUT)
        iframe = wait.until(EC.presence_of_element_located(self._IFRAME))
        self.driver.switch_to.frame(iframe)
        self.canvas = WebDriverWait(self.driver, 60).until(
            EC.presence_of_element_located(self._CANVAS)
        )

    def _ensure_canvas(self):
        """Re-enter iframe and re-acquire canvas on every call to avoid stale context."""
        self._switch_to_game_iframe()
        try:
            self.canvas = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(self._CANVAS)
            )
        except Exception as e:
            raise RuntimeError(f"Cannot acquire game canvas: {e}")

    def take_screenshot(self, path: str):
        self._ensure_canvas()
        self.canvas.screenshot(path)

    # JS reads bet / win / balance via Cocos2d-JS scene node traversal.
    # Confirmed node paths: Canvas/root/UIRoot/SlotUI/DownBar/
    #   Bet/LabelBetAmount  |  GameWin/NumAnimGameWin  |  Asset/Credits/NumAnimCredits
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

    var topNames = [];
    if (scene.children) {
        scene.children.forEach(function(c){ topNames.push(c.name); });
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
        self._switch_to_game_iframe()

        result = self.driver.execute_script(self._JS_GET_VALUES)

        if isinstance(result, dict):
            if result.get('_jsError'):
                raise RuntimeError(
                    f"JS error: {result.get('message')} | {result.get('stack')[:200]}"
                )
            if result.get('_diag'):
                raise RuntimeError(
                    f"cc undefined | URL={result.get('url')} | "
                    f"iframes={result.get('iframes')} | canvases={result.get('canvases')} | "
                    f"globals={result.get('globals')}"
                )
            if result.get('_ccNotReady'):
                raise RuntimeError(f"cc exists but director not ready | ccKeys={result.get('ccKeys')}")
            if result.get('_noScene'):
                raise RuntimeError("cc.director.getScene() returned null")
            if result.get('_pathFail'):
                raise RuntimeError(
                    f"Node path mismatch | scene={result.get('sceneName')} | "
                    f"top nodes={result.get('topNames')}"
                )

        if not result:
            raise RuntimeError(f"JS returned empty value (type={type(result).__name__}, value={result})")

        def parse(v, field: str) -> float:
            if v is None:
                raise RuntimeError(
                    f"JS read for '{field}' returned null (node not found — "
                    f"possibly a UI/scene change such as a Bonus round)"
                )
            try:
                return float(str(v).replace(',', ''))
            except (TypeError, ValueError):
                raise RuntimeError(f"JS read for '{field}' is not numeric: {v!r}")

        balance = parse(result.get('balance'), 'balance')
        win     = parse(result.get('win'), 'win')
        bet     = parse(result.get('bet'), 'bet')

        print(f"  [JS] balance={balance}  win={win}  bet={bet}")
        return {'balance': balance, 'win': win, 'bet': bet}

    def _read_all(self):
        return self._js_values()

    def read_balance(self, screenshot_path: str = '') -> float:
        return self._read_all()['balance']

    def read_win(self, screenshot_path: str = '') -> float:
        return self._read_all()['win']

    def read_bet(self, screenshot_path: str = '') -> float:
        return self._read_all()['bet']

    def read_stable(self, max_wait: float = 10.0, poll: float = 0.4,
                    stable_count: int = 3) -> dict:
        """Poll until balance and win are stable for stable_count consecutive reads,
        ensuring NumAnim counter animations have finished."""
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
                    print(f"  [stable] balance={result['balance']} win={result['win']} "
                          f"bet={result['bet']} (stable for {stable_count} reads)")
                    return result
            else:
                same = 0
            last = key
            time.sleep(poll)
        print(f"  [stable-timeout] values did not stabilise within {max_wait}s, using last read: {result}")
        return result if result else {'balance': 0.0, 'win': 0.0, 'bet': 0.0}

    def _js_check_bonus(self) -> dict:
        """Scan the scene tree for an active node whose name matches a Bonus/Free
        Game keyword. Best-effort: returns inactive rather than raising if cc/scene
        is unavailable, since this check must not abort the main read flow."""
        self._switch_to_game_iframe()
        keywords_json = json.dumps([k.lower() for k in BONUS_NODE_KEYWORDS])
        script = f"""
try {{
    if (typeof cc === 'undefined' || !cc.director || !cc.director.getScene) {{
        return {{active: false, _unavailable: true}};
    }}
    var scene = cc.director.getScene();
    if (!scene) return {{active: false, _unavailable: true}};

    var keywords = {keywords_json};
    var maxDepth = {BONUS_SCAN_MAX_DEPTH};
    var queue = [[scene, 0]];

    while (queue.length) {{
        var pair = queue.shift();
        var node = pair[0], depth = pair[1];
        if (!node) continue;
        var name = (node.name || '').toLowerCase();
        for (var k = 0; k < keywords.length; k++) {{
            if (name.indexOf(keywords[k]) !== -1 && node.active !== false) {{
                return {{active: true, nodeName: node.name}};
            }}
        }}
        if (depth < maxDepth && node.children) {{
            for (var c = 0; c < node.children.length; c++) {{
                queue.push([node.children[c], depth + 1]);
            }}
        }}
    }}
    return {{active: false}};
}} catch (err) {{
    return {{active: false, _jsError: true, message: String(err)}};
}}
"""
        return self.driver.execute_script(script)

    def is_bonus_active(self) -> dict:
        """Best-effort check for an active Free Game / Bonus Round node in the scene."""
        result = self._js_check_bonus()
        if not isinstance(result, dict):
            return {'active': False, 'node_name': None}
        return {'active': bool(result.get('active')), 'node_name': result.get('nodeName')}

    def wait_for_bonus_to_finish(self, max_wait: float = BONUS_MAX_WAIT,
                                  poll: float = BONUS_POLL_INTERVAL) -> bool:
        """If a Free Game / Bonus round is active, wait for it to end before the
        caller reads final balance/win — bonus rounds run multiple sub-spins
        before settling, so reading too early would capture a transitional value.
        Returns True if a bonus round was detected during this call."""
        status = self.is_bonus_active()
        if not status['active']:
            return False

        print(f"  [bonus] Free Game/Bonus detected (node='{status['node_name']}'), waiting for it to finish...")
        deadline = time.time() + max_wait
        while time.time() < deadline:
            time.sleep(poll)
            status = self.is_bonus_active()
            if not status['active']:
                print("  [bonus] Bonus round finished.")
                return True
        print(f"  [bonus][WARN] Bonus round still active after {max_wait}s, proceeding anyway.")
        return True

    def click_spin(self):
        self._click_at(*SPIN_BUTTON_POS)

    def click_bet_plus(self):
        self._click_at(*BET_PLUS_POS)

    def click_bet_minus(self):
        self._click_at(*BET_MINUS_POS)

    def set_bet(self, target_bet: float, screenshot_dir: str, max_steps: int = 100) -> float:
        """Adjust bet to target_bet by clicking +/-, confirmed via JS after each step.
        Fails fast on oscillation (e.g. the bet step size doesn't divide evenly into
        the target, so +/- just bounces between two values) instead of burning through
        the full max_steps budget."""
        seen = {}
        current = self.read_bet()
        for step in range(max_steps):
            if abs(current - target_bet) <= 0.5:
                return current

            seen[current] = seen.get(current, 0) + 1
            if seen[current] >= 3:
                raise RuntimeError(
                    f"set_bet oscillating: value {current} seen {seen[current]}x without "
                    f"reaching target {target_bet} (bet step size likely doesn't align with target)"
                )

            if current < target_bet:
                self.click_bet_plus()
            else:
                self.click_bet_minus()
            time.sleep(0.3)
            current = self.read_bet()
        raise RuntimeError(
            f"set_bet failed: could not reach {target_bet} in {max_steps} steps, last value {current}"
        )

    def verify_bet(self, target_bet: float, screenshot_dir: str = '') -> float:
        current = self.read_bet()
        if abs(current - target_bet) > 0.5:
            raise RuntimeError(
                f"Bet mismatch: JS read {current}, expected {target_bet}."
            )
        return current

    def dismiss_dialog_if_any(self, screenshot_path: str) -> bool:
        """Detect and close the connection-error dialog (e.g. #990) by checking
        for a green confirmation button in the centre-lower region of the canvas."""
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
            print(f"  [click] ActionChains failed, falling back to JS click: {type(e).__name__}")
            self._js_click(x_ratio, y_ratio)

    def _js_click(self, x_ratio: float, y_ratio: float):
        """Dispatch mousedown/mouseup/click events directly on the canvas via JS."""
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
