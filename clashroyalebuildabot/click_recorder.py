import ctypes
import platform
import threading
import time
from collections import deque
from dataclasses import dataclass

from clashroyalebuildabot.constants import DISPLAY_CARD_DELTA_X
from clashroyalebuildabot.constants import DISPLAY_CARD_HEIGHT
from clashroyalebuildabot.constants import DISPLAY_CARD_INIT_X
from clashroyalebuildabot.constants import DISPLAY_CARD_WIDTH
from clashroyalebuildabot.constants import DISPLAY_CARD_Y
from clashroyalebuildabot.constants import DISPLAY_HEIGHT
from clashroyalebuildabot.constants import DISPLAY_WIDTH
from clashroyalebuildabot.constants import TILE_HEIGHT
from clashroyalebuildabot.constants import TILE_INIT_X
from clashroyalebuildabot.constants import TILE_INIT_Y
from clashroyalebuildabot.constants import TILE_WIDTH


@dataclass
class ClickEvent:
    timestamp: float
    kind: str
    x: float
    y: float
    slot: int | None = None
    tile_x: int | None = None
    tile_y: int | None = None


@dataclass
class ClickIntent:
    timestamp: float
    slot: int
    board_x: float
    board_y: float
    tile_x: int
    tile_y: int


@dataclass
class ActionEvent:
    timestamp: float
    event_type: str
    slot: int | None = None
    display_x: float | None = None
    display_y: float | None = None
    tile_x: int | None = None
    tile_y: int | None = None


class ClickRecorder:
    def __init__(self, enabled=True, window_keywords=None, game_bounds=None):
        self.enabled = enabled and platform.system().lower() == "windows"
        self.window_keywords = [
            keyword.lower()
            for keyword in (window_keywords or ["ldplayer", "clash royale"])
        ]
        self.game_bounds = self._normalize_bounds(game_bounds)
        self.completed_intents = deque(maxlen=16)
        self.pending_action_events = deque(maxlen=64)
        self.selected_card_event = None
        self.recent_activity_sec = 1.25
        self.last_left_down = False
        self.thread = None
        self.stop_event = threading.Event()

        if not self.enabled:
            return

        self.user32 = ctypes.windll.user32
        self.thread = threading.Thread(target=self._poll_loop, daemon=True)
        self.thread.start()

    @staticmethod
    def _normalize_bounds(game_bounds):
        if not game_bounds:
            return None

        try:
            left = float(game_bounds["left"])
            top = float(game_bounds["top"])
            right = float(game_bounds["right"])
            bottom = float(game_bounds["bottom"])
        except (KeyError, TypeError, ValueError):
            return None

        if right <= left or bottom <= top:
            return None
        return {
            "left": left,
            "top": top,
            "right": right,
            "bottom": bottom,
        }

    def stop(self):
        self.stop_event.set()

    def _poll_loop(self):
        while not self.stop_event.is_set():
            try:
                self._poll_once()
            except Exception:
                pass
            time.sleep(0.03)

    def _poll_once(self):
        left_down = bool(self.user32.GetAsyncKeyState(0x01) & 0x8000)
        if not left_down or self.last_left_down:
            self.last_left_down = left_down
            return

        self.last_left_down = True
        hwnd = self.user32.GetForegroundWindow()
        if not hwnd:
            return

        title = self._window_title(hwnd).lower()
        if not any(keyword in title for keyword in self.window_keywords):
            return

        client_point = self._get_client_point(hwnd)
        if client_point is None:
            return

        display_x, display_y = self._to_display_coords(hwnd, *client_point)
        if display_x is None or display_y is None:
            return

        event = self._build_event(display_x, display_y)
        if event is not None:
            self._handle_event(event)

    def _handle_event(self, event):
        if event.kind == "card":
            # The latest card click always wins: this mirrors how players
            # reselect another card before placing anything.
            self.selected_card_event = event
            self.pending_action_events.append(
                ActionEvent(
                    timestamp=event.timestamp,
                    event_type="card_selected",
                    slot=int(event.slot),
                    display_x=float(event.x),
                    display_y=float(event.y),
                )
            )
            return

        if event.kind != "board" or self.selected_card_event is None:
            return

        # A board click only matters if there is an actively selected card.
        self.pending_action_events.append(
            ActionEvent(
                timestamp=event.timestamp,
                event_type="board_clicked",
                slot=int(self.selected_card_event.slot),
                display_x=float(event.x),
                display_y=float(event.y),
                tile_x=int(event.tile_x),
                tile_y=int(event.tile_y),
            )
        )
        self.completed_intents.append(
            ClickIntent(
                timestamp=event.timestamp,
                slot=int(self.selected_card_event.slot),
                board_x=event.x,
                board_y=event.y,
                tile_x=int(event.tile_x),
                tile_y=int(event.tile_y),
            )
        )
        self.selected_card_event = None

    def snapshot_selected_card(self):
        if self.selected_card_event is None:
            return None
        return {
            "timestamp": float(self.selected_card_event.timestamp),
            "slot": int(self.selected_card_event.slot),
            "display_x": float(self.selected_card_event.x),
            "display_y": float(self.selected_card_event.y),
        }

    def drain_action_events(self):
        events = []
        while self.pending_action_events:
            event = self.pending_action_events.popleft()
            events.append(
                {
                    "timestamp": float(event.timestamp),
                    "event_type": event.event_type,
                    "slot": int(event.slot) if event.slot is not None else None,
                    "display_x": (
                        float(event.display_x)
                        if event.display_x is not None
                        else None
                    ),
                    "display_y": (
                        float(event.display_y)
                        if event.display_y is not None
                        else None
                    ),
                    "tile_x": int(event.tile_x) if event.tile_x is not None else None,
                    "tile_y": int(event.tile_y) if event.tile_y is not None else None,
                }
            )
        return events

    def _window_title(self, hwnd):
        buffer = ctypes.create_unicode_buffer(256)
        self.user32.GetWindowTextW(hwnd, buffer, 256)
        return buffer.value

    def _get_client_point(self, hwnd):
        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        point = POINT()
        if not self.user32.GetCursorPos(ctypes.byref(point)):
            return None
        if not self.user32.ScreenToClient(hwnd, ctypes.byref(point)):
            return None
        return point.x, point.y

    def _to_display_coords(self, hwnd, client_x, client_y):
        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        rect = RECT()
        if not self.user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None, None

        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return None, None

        bounds = self.game_bounds or {
            "left": 0.0,
            "top": 0.0,
            "right": float(width),
            "bottom": float(height),
        }
        if not (
            bounds["left"] <= client_x <= bounds["right"]
            and bounds["top"] <= client_y <= bounds["bottom"]
        ):
            return None, None

        game_width = bounds["right"] - bounds["left"]
        game_height = bounds["bottom"] - bounds["top"]
        if game_width <= 0 or game_height <= 0:
            return None, None

        local_x = client_x - bounds["left"]
        local_y = client_y - bounds["top"]
        display_x = local_x * DISPLAY_WIDTH / game_width
        display_y = local_y * DISPLAY_HEIGHT / game_height
        return display_x, display_y

    @staticmethod
    def _nearest_tile(display_x, display_y):
        tile_x = round(((display_x - TILE_INIT_X) / TILE_WIDTH) - 0.5)
        tile_y = round(
            ((DISPLAY_HEIGHT - TILE_INIT_Y - display_y) / TILE_HEIGHT) - 0.5
        )
        return tile_x, tile_y

    @staticmethod
    def _card_slot(display_x, display_y):
        for slot in range(4):
            x0 = DISPLAY_CARD_INIT_X + slot * DISPLAY_CARD_DELTA_X
            x1 = x0 + DISPLAY_CARD_WIDTH
            y0 = DISPLAY_CARD_Y
            y1 = y0 + DISPLAY_CARD_HEIGHT
            if x0 <= display_x <= x1 and y0 <= display_y <= y1:
                return slot
        return None

    def _build_event(self, display_x, display_y):
        slot = self._card_slot(display_x, display_y)
        if slot is not None:
            return ClickEvent(
                timestamp=time.time(),
                kind="card",
                x=display_x,
                y=display_y,
                slot=slot,
            )

        tile_x, tile_y = self._nearest_tile(display_x, display_y)
        if 0 <= tile_x <= 17 and 0 <= tile_y <= 31:
            return ClickEvent(
                timestamp=time.time(),
                kind="board",
                x=display_x,
                y=display_y,
                tile_x=tile_x,
                tile_y=tile_y,
            )
        return None

    def has_recent_activity(self, max_age_sec=None):
        if not self.enabled:
            return False

        now = time.time()
        max_age = max_age_sec or self.recent_activity_sec
        if (
            self.selected_card_event is not None
            and now - self.selected_card_event.timestamp <= max_age
        ):
            return True
        return any(
            now - intent.timestamp <= max_age
            for intent in self.completed_intents
        )

    def consume_action(self, actions, max_age_sec=2.0):
        if not self.enabled:
            return None, 0.0

        now = time.time()
        recent_intents = [
            intent
            for intent in list(self.completed_intents)
            if now - intent.timestamp <= max_age_sec
        ]
        if not recent_intents:
            return None, 0.0

        intent = recent_intents[-1]

        candidate_actions = [
            action
            for action in actions
            if action.index == intent.slot
        ]
        if not candidate_actions:
            return None, 0.0

        best_action = min(
            candidate_actions,
            key=lambda action: abs(action.tile_x - intent.tile_x)
            + abs(action.tile_y - intent.tile_y),
        )
        distance = abs(best_action.tile_x - intent.tile_x) + abs(
            best_action.tile_y - intent.tile_y
        )
        confidence = max(0.05, 1.0 - distance / 4.0)
        try:
            self.completed_intents.remove(intent)
        except ValueError:
            pass
        return (
            {
                "card": best_action.CARD.name,
                "slot": int(best_action.index),
                "tile_x": int(best_action.tile_x),
                "tile_y": int(best_action.tile_y),
            },
            confidence,
        )
