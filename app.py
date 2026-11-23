import ctypes
from ctypes import wintypes
import json
import os
import socket
import subprocess
import threading
import time
import winsound
from http.server import BaseHTTPRequestHandler, HTTPServer

user32 = ctypes.windll.user32

# Win32 SendInput Definitions for reliable relative mouse movement
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("mi", MOUSEINPUT),
    ]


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
    {"name": "M416 RedDot", "x": 0, "y": 70, "tick": 10},
    {"name": "AKM RedDot", "x": 1, "y": 85, "tick": 10},
    {"name": "Beryl M762", "x": 0, "y": 95, "tick": 9},
    {"name": "AUG A3", "x": 0, "y": 65, "tick": 10},
    {"name": "SCAR-L", "x": 0, "y": 62, "tick": 11},
    {"name": "M416 Scope X3", "x": 0, "y": 115, "tick": 8},
    {"name": "M416 Scope X4", "x": 0, "y": 130, "tick": 8},
    {"name": "Custom Slot 8", "x": 0, "y": 50, "tick": 10},
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "maddox_config.json")
UI_PATH = os.path.join(BASE_DIR, "ui.html")
PORT = 18765

macro_state = {
    "enabled": False,
    "hotkey": "Home",
    "activeSlot": 0,
    "requireAds": False,
    "soundEnabled": True,
    "x": 0,
    "y": 70,
    "tick": 10,
    "slots": DEFAULT_SLOTS,
}

state_lock = threading.Lock()
running = True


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
                    macro_state.update(data)
                    slots = macro_state.get("slots", DEFAULT_SLOTS)
                    idx = macro_state.get("activeSlot", 0)
                    if 0 <= idx < len(slots):
                        macro_state["x"] = slots[idx]["x"]
                        macro_state["y"] = slots[idx]["y"]
                        macro_state["tick"] = slots[idx]["tick"]
        except Exception:
            pass


def save_config_to_disk():
    try:
        with state_lock:
            snapshot = json.loads(json.dumps(macro_state))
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
    return 0x24  # Home


def is_maddox_ui_focused() -> bool:
    """Prevent pulling the mouse while the user is clicking controls inside the SoftTrick UI window."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return "SoftTrick" in buf.value


def move_mouse_relative(dx: int, dy: int):
    """Move mouse cursor relatively via Win32 SendInput + mouse_event fallback."""
    inp = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=int(dx),
            dy=int(dy),
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE,
            time=0,
            dwExtraInfo=None,
        ),
    )
    sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    if not sent:
        user32.mouse_event(MOUSEEVENTF_MOVE, int(dx), int(dy), 0, 0)


def macro_worker():
    """High-precision background loop for hotkeys and mouse pull-down compensation."""
    global running
    prev_hotkey_down = False
    prev_fkeys_down = [False] * 8
    accum_x = 0.0
    accum_y = 0.0

    while running:
        with state_lock:
            enabled = macro_state["enabled"]
            hotkey_name = macro_state["hotkey"]
            req_ads = macro_state["requireAds"]
            pull_x = float(macro_state["x"])
            pull_y = float(macro_state["y"])
            tick_ms = max(1, int(macro_state["tick"]))

        # Global Toggle Hotkey (e.g. Home)
        vk = get_vk_code(hotkey_name)
        is_hotkey_down = (user32.GetAsyncKeyState(vk) & 0x8000) != 0
        if is_hotkey_down and not prev_hotkey_down:
            with state_lock:
                macro_state["enabled"] = not macro_state["enabled"]
                enabled = macro_state["enabled"]
            play_beep_async(900 if enabled else 440, 85)
        prev_hotkey_down = is_hotkey_down

        # Global Slot Switching via F1-F8 (unless F1-F8 is bound as main toggle key)
        for i in range(8):
            f_vk = 0x70 + i  # VK_F1 .. VK_F8
            if f_vk == vk:
                continue
            f_down = (user32.GetAsyncKeyState(f_vk) & 0x8000) != 0
            if f_down and not prev_fkeys_down[i]:
                with state_lock:
                    macro_state["activeSlot"] = i
                    slot = macro_state["slots"][i]
                    macro_state["x"] = slot["x"]
                    macro_state["y"] = slot["y"]
                    macro_state["tick"] = slot["tick"]
                play_beep_async(600 + i * 50, 60)
            prev_fkeys_down[i] = f_down

        if enabled:
            lmb_down = (user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000) != 0
            rmb_down = (user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000) != 0

            should_pull = lmb_down and (rmb_down if req_ads else True)
            if should_pull and not is_maddox_ui_focused():
                step_x = (pull_x / 7.0) + accum_x
                step_y = (pull_y / 7.0) + accum_y

                ix = int(round(step_x))
                iy = int(round(step_y))

                accum_x = step_x - ix
                accum_y = step_y - iy

                if ix != 0 or iy != 0:
                    move_mouse_relative(ix, iy)

                time.sleep(tick_ms / 1000.0)
                continue
            else:
                accum_x = 0.0
                accum_y = 0.0

        time.sleep(0.008)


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
        global running
        if self.path == "/api/state":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body)
                with state_lock:
                    for k in ("enabled", "hotkey", "activeSlot", "requireAds", "soundEnabled", "x", "y", "tick"):
                        if k in data:
                            macro_state[k] = data[k]
                    if "slots" in data and isinstance(data["slots"], list):
                        macro_state["slots"] = data["slots"]
                    else:
                        idx = macro_state.get("activeSlot", 0)
                        if 0 <= idx < len(macro_state["slots"]):
                            macro_state["slots"][idx]["x"] = macro_state["x"]
                            macro_state["slots"][idx]["y"] = macro_state["y"]
                            macro_state["slots"][idx]["tick"] = macro_state["tick"]
                save_config_to_disk()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                self.send_error(400, str(e))
        elif self.path == "/api/shutdown":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"bye":true}')
            running = False
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self.send_error(404)


def launch_app_window(url: str):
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
                "--window-size=1060,720",
                "--disable-extensions",
            ])
            return
    os.startfile(url)


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    url = f"http://127.0.0.1:{PORT}/"
    if is_port_in_use(PORT):
        launch_app_window(url)
        return

    load_saved_config()
    worker = threading.Thread(target=macro_worker, daemon=True)
    worker.start()

    server = HTTPServer(("127.0.0.1", PORT), MacroHTTPHandler)
    launch_app_window(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
