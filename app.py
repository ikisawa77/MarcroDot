import ctypes
from ctypes import wintypes
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import winsound
from http.server import BaseHTTPRequestHandler, HTTPServer

user32 = ctypes.windll.user32
winmm = ctypes.windll.winmm

winmm.timeBeginPeriod(1)

MOUSEEVENTF_MOVE = 0x0001
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02

VK_MAP = {
    "home": 0x24,
    "insert": 0x2D,
    "end": 0x23,
    "delete": 0x2E,
    "pageup": 0x21,
    "pagedown": 0x22,
    "capslock": 0x14,
    "space": 0x20,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

DEFAULT_SLOTS = [
    {"name": "M416 RedDot", "x": 0, "y": 60, "yUp": 15, "tick": 10},
    {"name": "AKM RedDot", "x": 0, "y": 75, "yUp": 18, "tick": 10},
    {"name": "Beryl M762", "x": 0, "y": 85, "yUp": 20, "tick": 9},
    {"name": "AUG A3", "x": 0, "y": 55, "yUp": 12, "tick": 10},
    {"name": "SCAR-L", "x": 0, "y": 55, "yUp": 12, "tick": 10},
    {"name": "Scope X3", "x": 0, "y": 100, "yUp": 22, "tick": 8},
    {"name": "Scope X4", "x": 0, "y": 120, "yUp": 25, "tick": 8},
    {"name": "Custom Slot 8", "x": 0, "y": 50, "yUp": 10, "tick": 10},
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "maddox_config.json")
UI_PATH = os.path.join(BASE_DIR, "ui.html")
PORT = 18765

macro_state = {
    "enabled": True,
    "hotkey": "Home",
    "activeSlot": 0,
    "requireAds": False,
    "soundEnabled": True,
    "dualMode": "alternate",  # "alternate" = สลับดึงลง+ดึงขึ้นความถี่สูงเพื่อล็อกเป้า, "net" = หักล้างสมดุล (ลง - ขึ้น)
    "x": 0,
    "y": 60,                  # แรงดึงลง (Pull Down 0..150 px)
    "yUp": 15,                # แรงดึงขึ้น (Pull Up 0..150 px)
    "tick": 10,
    "isPulling": False,
    "activePhase": "idle",    # "down", "up", "both", "idle"
    "lastDeltaY": 0,
    "desktopAccess": False,
    "slots": DEFAULT_SLOTS,
}

state_lock = threading.Lock()
running = True
test_pull_until = 0.0
test_pull_mode = "both"  # "both", "down", "up"


def check_desktop_access() -> bool:
    pt = wintypes.POINT()
    return bool(user32.GetCursorPos(ctypes.byref(pt)))


def play_beep_async(freq: int, duration: int = 80):
    if not macro_state.get("soundEnabled", True):
        return
    threading.Thread(target=lambda: winsound.Beep(freq, duration), daemon=True).start()


def load_saved_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                with state_lock:
                    for k in ("enabled", "hotkey", "activeSlot", "requireAds", "soundEnabled", "dualMode", "x", "y", "yUp", "tick", "slots"):
                        if k in data:
                            macro_state[k] = data[k]
                    slots = macro_state.get("slots", DEFAULT_SLOTS)
                    for i, s in enumerate(slots):
                        if "yUp" not in s:
                            s["yUp"] = DEFAULT_SLOTS[i]["yUp"] if i < len(DEFAULT_SLOTS) else 15
                    idx = macro_state.get("activeSlot", 0)
                    if 0 <= idx < len(slots):
                        macro_state["x"] = slots[idx].get("x", 0)
                        macro_state["y"] = slots[idx].get("y", 60)
                        macro_state["yUp"] = slots[idx].get("yUp", 15)
                        macro_state["tick"] = slots[idx].get("tick", 10)
        except Exception:
            pass


def save_config_to_disk():
    try:
        with state_lock:
            snapshot = {
                k: macro_state[k]
                for k in ("enabled", "hotkey", "activeSlot", "requireAds", "soundEnabled", "dualMode", "x", "y", "yUp", "tick", "slots")
            }
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def get_vk_code(key_name: str) -> int:
    k = key_name.lower()
    if k in VK_MAP:
        return VK_MAP[k]
    if len(k) == 1:
        return ord(k.upper())
    return 0x24


def is_maddox_ui_focused() -> bool:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return "SoftTrick" in buf.value


def move_mouse_relative(dx: int, dy: int):
    """Send relative mouse movement via Win32 mouse_event."""
    user32.mouse_event(MOUSEEVENTF_MOVE, int(dx), int(dy), 0, 0)


def macro_worker():
    """
    Dual-Action Pull Down + Pull Up Engine:
    Works with BOTH Pull Down (+Y) and Pull Up (-Y) simultaneously while holding Left-Click.
    - In 'alternate' mode: rapidly alternates between Pull Down pulses and Pull Up counter-pulses
      every few milliseconds so both directions actively stabilize the crosshair.
    - In 'net' mode: combines Pull Down and Pull Up continuously every 2ms.
    """
    global running, test_pull_until, test_pull_mode
    prev_hotkey_down = False
    prev_fkeys_down = [False] * 8
    accum_x = 0.0
    accum_y = 0.0
    last_time = time.perf_counter()
    cycle_step = 0

    while running:
        with state_lock:
            macro_state["desktopAccess"] = check_desktop_access()
            enabled = macro_state["enabled"]
            hotkey_name = macro_state["hotkey"]
            req_ads = macro_state["requireAds"]
            dual_mode = macro_state.get("dualMode", "alternate")
            pull_x = float(macro_state.get("x", 0))
            pull_down = float(macro_state.get("y", 60))
            pull_up = float(macro_state.get("yUp", 15))
            tick_ms = max(1, int(macro_state.get("tick", 10)))

        # Global Toggle Hotkey (Home)
        vk = get_vk_code(hotkey_name)
        is_hotkey_down = (user32.GetAsyncKeyState(vk) & 0x8000) != 0
        if is_hotkey_down and not prev_hotkey_down:
            with state_lock:
                macro_state["enabled"] = not macro_state["enabled"]
                enabled = macro_state["enabled"]
            save_config_to_disk()
            play_beep_async(900 if enabled else 440, 85)
        prev_hotkey_down = is_hotkey_down

        # Global Slot Switching via F1-F8
        for i in range(8):
            f_vk = 0x70 + i
            if f_vk == vk:
                continue
            f_down = (user32.GetAsyncKeyState(f_vk) & 0x8000) != 0
            if f_down and not prev_fkeys_down[i]:
                with state_lock:
                    macro_state["activeSlot"] = i
                    slot = macro_state["slots"][i]
                    macro_state["x"] = slot.get("x", 0)
                    macro_state["y"] = slot.get("y", 60)
                    macro_state["yUp"] = slot.get("yUp", 15)
                    macro_state["tick"] = slot.get("tick", 10)
                save_config_to_disk()
                play_beep_async(600 + i * 50, 60)
            prev_fkeys_down[i] = f_down

        now = time.perf_counter()
        dt = min(0.025, max(0.001, now - last_time))
        last_time = now

        is_testing = time.time() < test_pull_until
        lmb_down = (user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000) != 0
        rmb_down = (user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000) != 0

        should_pull = is_testing or (enabled and lmb_down and (rmb_down if req_ads else True) and not is_maddox_ui_focused())

        if should_pull:
            rate_factor = 0.65 + (float(tick_ms) / 35.0)
            vel_x = pull_x * 9.0 * rate_factor

            # Determine active Pull Down and Pull Up forces
            eff_down = pull_down
            eff_up = pull_up
            if is_testing:
                if test_pull_mode == "down":
                    eff_up = 0.0
                elif test_pull_mode == "up":
                    eff_down = 0.0

            if eff_down > 0 and eff_up > 0:
                if dual_mode == "alternate":
                    # Alternating micro-pulse stabilizer:
                    # 2 sub-steps Pull Down (+eff_down), 1 sub-step Pull Up (-eff_up * 2)
                    # so BOTH Down and Up movements actively fire and stabilize the aim!
                    cycle_step = (cycle_step + 1) % 3
                    if cycle_step in (0, 1):
                        vel_y = +(eff_down * 13.5 * rate_factor)
                        phase = "down"
                    else:
                        vel_y = -(eff_up * 27.0 * rate_factor)
                        phase = "up"
                else:
                    # Continuous net balance (Down - Up)
                    vel_y = (eff_down - eff_up) * 9.0 * rate_factor
                    phase = "both"
            elif eff_down > 0:
                vel_y = +(eff_down * 9.0 * rate_factor)
                phase = "down"
            elif eff_up > 0:
                vel_y = -(eff_up * 9.0 * rate_factor)
                phase = "up"
            else:
                vel_y = 0.0
                phase = "idle"

            step_x = (vel_x * dt) + accum_x
            step_y = (vel_y * dt) + accum_y

            ix = int(round(step_x))
            iy = int(round(step_y))

            accum_x = step_x - ix
            accum_y = step_y - iy

            if ix != 0 or iy != 0:
                move_mouse_relative(ix, iy)

            with state_lock:
                macro_state["isPulling"] = True
                macro_state["activePhase"] = "both" if (eff_down > 0 and eff_up > 0) else phase
                macro_state["lastDeltaY"] = iy

            time.sleep(0.002)
            continue
        else:
            accum_x = 0.0
            accum_y = 0.0
            cycle_step = 0
            with state_lock:
                if macro_state["isPulling"]:
                    macro_state["isPulling"] = False
                    macro_state["activePhase"] = "idle"
                    macro_state["lastDeltaY"] = 0

        time.sleep(0.004)


class MacroHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/ui.html"):
            try:
                with open(UI_PATH, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Language", "en")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_error(500, str(e))
        elif self.path == "/api/state":
            with state_lock:
                payload = json.dumps(macro_state).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_error(404)

    def do_POST(self):
        global running, test_pull_until, test_pull_mode
        if self.path == "/api/state":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body)
                with state_lock:
                    for k in ("enabled", "hotkey", "activeSlot", "requireAds", "soundEnabled", "dualMode", "x", "y", "yUp", "tick"):
                        if k in data:
                            macro_state[k] = data[k]
                    if "slots" in data and isinstance(data["slots"], list):
                        macro_state["slots"] = data["slots"]
                    else:
                        idx = macro_state.get("activeSlot", 0)
                        if 0 <= idx < len(macro_state["slots"]):
                            macro_state["slots"][idx]["x"] = macro_state["x"]
                            macro_state["slots"][idx]["y"] = macro_state["y"]
                            macro_state["slots"][idx]["yUp"] = macro_state["yUp"]
                            macro_state["slots"][idx]["tick"] = macro_state["tick"]
                save_config_to_disk()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                self.send_error(400, str(e))
        elif self.path.startswith("/api/test_pull"):
            length = int(self.headers.get("Content-Length", 0))
            mode = "both"
            if length > 0:
                try:
                    req_data = json.loads(self.rfile.read(length).decode("utf-8"))
                    mode = req_data.get("mode", "both")
                except Exception:
                    pass
            test_pull_mode = mode
            test_pull_until = time.time() + 0.8
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"testing":true}')
        elif self.path == "/api/reload":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"reloading":true}')
            threading.Thread(target=lambda: (time.sleep(0.2), os.execv(sys.executable, [sys.executable, __file__, "--no-window"])), daemon=True).start()
        elif self.path == "/api/shutdown":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"bye":true}')
            running = False
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self.send_error(404)


def resize_app_window():
    for _ in range(25):
        time.sleep(0.15)
        hwnd = user32.GetForegroundWindow()
        if hwnd:
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if "SoftTrick" in buf.value:
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                user32.MoveWindow(hwnd, rect.left, rect.top, 840, 560, True)
                return


def launch_app_window(url: str, open_window: bool = True):
    if not open_window:
        return
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for browser in candidates:
        if os.path.exists(browser):
            subprocess.Popen([
                browser,
                f"--app={url}",
                "--window-size=840,560",
                "--disable-features=Translate,TranslateUI,EdgeTranslate",
                "--disable-translate",
                "--disable-extensions",
            ])
            threading.Thread(target=resize_app_window, daemon=True).start()
            return
    os.startfile(url)


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    url = f"http://127.0.0.1:{PORT}/"
    if is_port_in_use(PORT):
        try:
            req = urllib.request.Request(f"{url}api/shutdown", method="POST")
            urllib.request.urlopen(req, timeout=1)
            time.sleep(0.4)
        except Exception:
            pass

    load_saved_config()
    worker = threading.Thread(target=macro_worker, daemon=True)
    worker.start()

    server = HTTPServer(("127.0.0.1", PORT), MacroHTTPHandler)
    no_window = "--no-window" in sys.argv
    launch_app_window(url, open_window=not no_window)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
