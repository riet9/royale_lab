import ctypes
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clashroyalebuildabot.gui.utils import load_config
from clashroyalebuildabot.gui.utils import save_config


WINDOW_KEYWORDS = ("ldplayer", "clash royale")


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def window_title(user32, hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buffer, 256)
    return buffer.value


def get_client_point(user32, hwnd):
    point = POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return None
    if not user32.ScreenToClient(hwnd, ctypes.byref(point)):
        return None
    return point.x, point.y


def wait_for_left_click(user32):
    last_left_down = False
    while True:
        left_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        if left_down and not last_left_down:
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                title = window_title(user32, hwnd).lower()
                if any(keyword in title for keyword in WINDOW_KEYWORDS):
                    point = get_client_point(user32, hwnd)
                    if point is not None:
                        while bool(user32.GetAsyncKeyState(0x01) & 0x8000):
                            time.sleep(0.01)
                        return hwnd, point
        last_left_down = left_down
        time.sleep(0.02)


def main():
    user32 = ctypes.windll.user32
    print("Click capture calibration")
    print("")
    print("1. Bring the LDPlayer window to the front.")
    print("2. Click the TOP-LEFT corner of the actual Clash Royale game area.")
    print("3. Click the BOTTOM-RIGHT corner of the actual Clash Royale game area.")
    print("")
    print("Ignore the LDPlayer top tabs and right sidebar.")
    print("")
    input("Press Enter when ready...")

    print("Waiting for top-left click inside LDPlayer...")
    hwnd1, top_left = wait_for_left_click(user32)
    print(f"Captured top-left: {top_left}")

    print("Waiting for bottom-right click inside LDPlayer...")
    hwnd2, bottom_right = wait_for_left_click(user32)
    print(f"Captured bottom-right: {bottom_right}")

    if hwnd1 != hwnd2:
        print("Window changed between clicks. Please run calibration again.")
        return

    left = min(top_left[0], bottom_right[0])
    top = min(top_left[1], bottom_right[1])
    right = max(top_left[0], bottom_right[0])
    bottom = max(top_left[1], bottom_right[1])

    config = load_config()
    dataset_config = config.setdefault("dataset", {})
    dataset_config["click_capture_game_bounds"] = {
        "left": int(left),
        "top": int(top),
        "right": int(right),
        "bottom": int(bottom),
    }
    save_config(config)

    print("")
    print("Saved click capture bounds to config.yaml:")
    print(dataset_config["click_capture_game_bounds"])
    print("")
    print("Restart the bot before testing click capture again.")


if __name__ == "__main__":
    main()
