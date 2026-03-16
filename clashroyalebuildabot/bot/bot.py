import random
import threading
import time
from collections import deque
from dataclasses import dataclass

import keyboard
from loguru import logger

from clashroyalebuildabot.constants import ALL_TILES
from clashroyalebuildabot.constants import ALLY_TILES
from clashroyalebuildabot.constants import DISPLAY_CARD_DELTA_X
from clashroyalebuildabot.constants import DISPLAY_CARD_HEIGHT
from clashroyalebuildabot.constants import DISPLAY_CARD_INIT_X
from clashroyalebuildabot.constants import DISPLAY_CARD_WIDTH
from clashroyalebuildabot.constants import DISPLAY_CARD_Y
from clashroyalebuildabot.constants import DISPLAY_HEIGHT
from clashroyalebuildabot.constants import LEFT_PRINCESS_TILES
from clashroyalebuildabot.constants import RIGHT_PRINCESS_TILES
from clashroyalebuildabot.constants import TILE_HEIGHT
from clashroyalebuildabot.constants import TILE_INIT_X
from clashroyalebuildabot.constants import TILE_INIT_Y
from clashroyalebuildabot.constants import TILE_WIDTH
from clashroyalebuildabot.data_logger import DataLogger
from clashroyalebuildabot.detectors.detector import Detector
from clashroyalebuildabot.emulator.emulator import Emulator
from clashroyalebuildabot.namespaces import Screens
from clashroyalebuildabot.policy import get_card_role
from clashroyalebuildabot.policy import get_unit_stats
from clashroyalebuildabot.policy import ModelPolicy
from clashroyalebuildabot.policy import build_tactical_context
from clashroyalebuildabot.visualizer import Visualizer
from error_handling import WikifiedError

pause_event = threading.Event()
pause_event.set()
is_paused_logged = False
is_resumed_logged = True


@dataclass(frozen=True)
class _WaitCard:
    name: str = "wait"
    target_anywhere: bool = False
    cost: int = 0
    units: tuple = ()
    id_: int = -2


class WaitAction:
    CARD = _WaitCard()

    def __init__(self):
        self.index = -1
        self.tile_x = -1
        self.tile_y = -1

    def __repr__(self):
        return "wait"

    def calculate_score(self, state):
        return [0]


@dataclass
class PendingActionOutcome:
    json_path: str
    action_name: str
    is_spell: bool
    started_at: float
    due_at: float
    initial_enemy_hp: float
    initial_ally_hp: float
    initial_allies: int
    initial_enemies: int
    initial_elixir: float


@dataclass
class TacticalPlan:
    intent: str
    lane: str
    expires_at: float


class Bot:
    WEAK_SWARM_KEYWORDS = (
        "skeleton",
        "goblin",
        "spear_goblin",
        "minion",
        "bat",
        "fire_spirit",
        "ice_spirit",
        "heal_spirit",
    )
    SUPPORT_DANGER_TILE_Y = 15
    CRISIS_THREAT_WEIGHTS = {
        "hog_rider": 1.0,
        "ram_rider": 1.0,
        "battle_ram": 0.95,
        "minipekka": 0.9,
        "prince": 0.9,
        "mega_knight": 0.9,
        "balloon": 0.95,
        "lava_hound": 0.85,
        "royal_giant": 0.9,
        "giant": 0.8,
        "golem": 0.85,
    }
    THREAT_RESPONSE_MATRIX = {
        "hog_rider": {
            "prefer_building": 1.25,
            "prefer_anchor": 0.95,
            "prefer_frontline": 0.75,
            "prefer_support": 0.15,
        },
        "ram_rider": {
            "prefer_building": 1.05,
            "prefer_anchor": 0.95,
            "prefer_frontline": 0.8,
            "prefer_support": 0.15,
        },
        "battle_ram": {
            "prefer_building": 1.05,
            "prefer_anchor": 0.9,
            "prefer_frontline": 0.75,
            "prefer_support": 0.1,
        },
        "balloon": {
            "prefer_anti_air_support": 1.15,
            "prefer_anti_air_spell": 0.45,
            "punish_no_air": 0.8,
        },
        "lava_hound": {
            "prefer_anti_air_support": 1.0,
            "prefer_anti_air_spell": 0.35,
            "punish_no_air": 0.8,
        },
        "mega_knight": {
            "prefer_anchor": 1.0,
            "prefer_frontline": 0.95,
            "prefer_building": 0.75,
        },
        "royal_giant": {
            "prefer_anchor": 1.0,
            "prefer_building": 0.9,
            "prefer_frontline": 0.8,
        },
        "giant": {
            "prefer_anchor": 0.95,
            "prefer_frontline": 0.9,
            "prefer_building": 0.7,
        },
        "golem": {
            "prefer_anchor": 0.95,
            "prefer_frontline": 0.9,
            "prefer_building": 0.7,
        },
        "minipekka": {
            "prefer_anchor": 1.0,
            "prefer_frontline": 0.9,
            "prefer_support": 0.15,
        },
        "prince": {
            "prefer_anchor": 1.0,
            "prefer_frontline": 0.95,
            "prefer_support": 0.1,
        },
    }
    SPELL_VALUE_BY_COST = {
        2: 1.5,
        3: 2.0,
        4: 2.5,
        5: 3.0,
        6: 3.5,
    }
    HIGH_PRIORITY_FIREBALL_TARGETS = {
        "musketeer",
        "wizard",
        "electro_wizard",
        "executioner",
        "firecracker",
        "dart_goblin",
        "flying_machine",
        "magic_archer",
        "witch",
        "mother_witch",
        "hunter",
        "princess",
    }
    OPENING_WAIT_UNTIL_ELIXIR = 7.0
    START_PUSH_MIN_ELIXIR = 5.0
    SUPPORT_PUSH_MIN_ELIXIR = 3.0
    FRONTLINE_SUPPORT_MIN_ELIXIR = 3.0
    CYCLE_SAFE_MIN_ELIXIR = 6.0
    CHEAP_CYCLE_MAX_COST = 3
    OUTCOME_HORIZON_SEC = 3.5
    PLAN_TTL_SEC = 4.5
    BRIDGE_FRONTLINE_MIN_Y = 14
    SPELL_TOWER_DAMAGE = {
        "arrows": 111.0,
        "fireball": 210.0,
        "log": 58.0,
        "zap": 75.0,
        "rocket": 370.0,
        "lightning": 318.0,
        "poison": 160.0,
    }
    is_paused_logged = False
    is_resumed_logged = True

    def __init__(self, actions, config):
        self.actions = actions
        self.auto_start = config["bot"]["auto_start_game"]
        self.end_of_game_clicked = False
        self.bypass_end_of_game_clicked = False
        self.should_run = True

        cards = [action.CARD for action in actions]
        if len(cards) != 8:
            raise WikifiedError(
                "005", f"Must provide 8 cards but {len(cards)} was given"
            )
        self.cards_to_actions = dict(zip(cards, actions))

        self.visualizer = Visualizer(**config["visuals"])
        self.emulator = Emulator(**config["adb"])
        self.detector = Detector(cards=cards)
        self.data_logger = DataLogger(config)
        self.collect_only = self.data_logger.collect_only
        self.policy_mode = config.get("bot", {}).get("policy_mode", "heuristic")
        policy_config = config.get("policy", {})
        self.model_policy = ModelPolicy(
            enabled=self.policy_mode == "model",
            shortlist_top_k=policy_config.get("model_shortlist_top_k", 32),
            model_weights_path=policy_config.get("model_weights_path"),
            model_metadata_path=policy_config.get("model_metadata_path"),
        )
        self.state = None
        self.last_screenshot = None
        self.play_action_delay = config.get("ingame", {}).get("play_action", 1)
        self.prequeue_elixir_margin = config.get("ingame", {}).get(
            "prequeue_elixir_margin", 1.0
        )
        self.tactical_context = None
        self.current_intent = "wait"
        self.recent_actions = deque(maxlen=5)
        self.pending_action_outcomes = deque()
        self.last_push_lane = "left"
        self.current_plan = None
        self.enemy_elixir_estimate = 5.0
        self.enemy_elixir_last_ts = time.time()
        self.enemy_elixir_confidence = 0.25
        self.ingame_started_at = None
        self.step_idx = 0
        self.next_action_at = 0.0
        self.next_screen_action_at = 0.0
        self.last_pipeline_timings = {}
        self.slow_stage_thresholds = {
            "screenshot": 0.8,
            "detector": 0.9,
            "tactical_context": 0.2,
            "visualizer": 0.35,
            "dataset": 0.4,
            "step": 1.6,
        }

        keyboard_thread = threading.Thread(
            target=self._handle_keyboard_shortcut, daemon=True
        )
        keyboard_thread.start()

        if config["bot"]["load_deck"]:
            self.emulator.load_deck(cards)

    @staticmethod
    def _log_and_wait(prefix, delay):
        suffix = ""
        if delay > 1:
            suffix = "s"
        message = f"{prefix}. Waiting for {delay} second{suffix}."
        logger.info(message)

    def _schedule_action_cooldown(self, delay):
        self.next_action_at = max(self.next_action_at, time.time() + delay)

    def _schedule_screen_cooldown(self, delay):
        self.next_screen_action_at = max(
            self.next_screen_action_at, time.time() + delay
        )

    def _action_cooldown_active(self):
        remaining = self.next_action_at - time.time()
        if remaining <= 0:
            return False
        if self.step_idx % 25 == 0:
            logger.debug(
                f"Action cooldown active for {remaining:.2f}s; continuing to scan."
            )
        return True

    def _screen_cooldown_active(self):
        remaining = self.next_screen_action_at - time.time()
        if remaining <= 0:
            return False
        if self.step_idx % 25 == 0:
            logger.debug(
                f"Screen cooldown active for {remaining:.2f}s; continuing to scan."
            )
        return True

    @staticmethod
    def _handle_keyboard_shortcut():
        while True:
            keyboard.wait("ctrl+p")
            Bot.pause_or_resume()

    @staticmethod
    def pause_or_resume():
        if pause_event.is_set():
            logger.info("Bot paused.")
            pause_event.clear()
            Bot.is_paused_logged = True
            Bot.is_resumed_logged = False
        else:
            logger.info("Bot resumed.")
            pause_event.set()
            Bot.is_resumed_logged = True
            Bot.is_paused_logged = False

    @staticmethod
    def _get_nearest_tile(x, y):
        tile_x = round(((x - TILE_INIT_X) / TILE_WIDTH) - 0.5)
        tile_y = round(
            ((DISPLAY_HEIGHT - TILE_INIT_Y - y) / TILE_HEIGHT) - 0.5
        )
        return tile_x, tile_y

    @staticmethod
    def _get_tile_centre(tile_x, tile_y):
        x = TILE_INIT_X + (tile_x + 0.5) * TILE_WIDTH
        y = DISPLAY_HEIGHT - TILE_INIT_Y - (tile_y + 0.5) * TILE_HEIGHT
        return x, y

    @staticmethod
    def _get_card_centre(card_n):
        x = (
            DISPLAY_CARD_INIT_X
            + DISPLAY_CARD_WIDTH / 2
            + card_n * DISPLAY_CARD_DELTA_X
        )
        y = DISPLAY_CARD_Y + DISPLAY_CARD_HEIGHT / 2
        return x, y

    def _get_valid_tiles(self):
        tiles = ALLY_TILES
        if self.state.numbers.left_enemy_princess_hp.number == 0:
            tiles += LEFT_PRINCESS_TILES
        if self.state.numbers.right_enemy_princess_hp.number == 0:
            tiles += RIGHT_PRINCESS_TILES
        return tiles

    def get_actions(self):
        if not self.state:
            return []
        valid_tiles = self._get_valid_tiles()
        actions = []
        seen_slots = set()

        # Keep detector-ready slots first, but also allow near-ready cards
        # from hand using the prequeue margin below.
        candidate_slots = list(self.state.ready)
        for i, card in enumerate(self.state.cards[1:5]):
            if card.name == "blank":
                continue
            if i not in candidate_slots:
                candidate_slots.append(i)

        for i in candidate_slots:
            if i in seen_slots:
                continue
            seen_slots.add(i)
            card = self.state.cards[i + 1]
            if card.name == "blank":
                continue
            if (
                self.state.numbers.elixir.number + self.prequeue_elixir_margin
                < card.cost
            ):
                continue

            tiles = ALL_TILES if card.target_anywhere else valid_tiles
            card_actions = [
                self.cards_to_actions[card](i, x, y) for (x, y) in tiles
            ]
            actions.extend(card_actions)

        actions.append(WaitAction())
        return actions

    def _score_wait_action(self):
        if self.tactical_context is None:
            return (0,)
        if self._get_crisis_side() is not None:
            return (0,)
        if (
            self.tactical_context.support_exposed_left
            or self.tactical_context.support_exposed_right
        ):
            return (0,)
        current_elixir = float(self.state.numbers.elixir.number)
        if self._should_hold_for_frontline_setup():
            return (2.6,)
        if self._should_hold_for_stronger_combo():
            return (2.9,)
        if current_elixir < self.OPENING_WAIT_UNTIL_ELIXIR:
            return (2.2,)
        if self._elixir_advantage() <= -2.0 and self.tactical_context.phase == "opening":
            return (2.4,)
        if self.tactical_context.should_wait:
            return (2.0,)
        if (
            self.tactical_context.phase == "opening"
            and not self.tactical_context.spell_targets_available
        ):
            return (0.6,)
        return (0,)

    def set_state(self):
        previous_state = self.state
        pipeline_started_at = time.time()
        screenshot = self.emulator.take_screenshot()
        screenshot_done_at = time.time()
        self.last_screenshot = screenshot
        self.state = self.detector.run(screenshot)
        detector_done_at = time.time()
        if self.state.screen and self.state.screen.name == "in_game":
            if self.ingame_started_at is None:
                self.ingame_started_at = time.time()
            self._update_enemy_elixir_estimate(previous_state, self.state)
        else:
            self.ingame_started_at = None
            self._reset_enemy_elixir_tracker()
        self.tactical_context = build_tactical_context(self.state)
        tactical_done_at = time.time()
        self.visualizer.run(screenshot, self.state)
        visualizer_done_at = time.time()
        self.last_pipeline_timings = {
            "screenshot": screenshot_done_at - pipeline_started_at,
            "detector": detector_done_at - screenshot_done_at,
            "tactical_context": tactical_done_at - detector_done_at,
            "visualizer": visualizer_done_at - tactical_done_at,
            "frame_age": self.emulator.last_frame_age_sec,
            "capture_mode": self.emulator.last_capture_mode,
            "capture_call": self.emulator.last_screenshot_duration_sec,
        }

    def play_action(self, action):
        if isinstance(action, WaitAction):
            return
        card_centre = self._get_card_centre(action.index)
        tile_centre = self._get_tile_centre(action.tile_x, action.tile_y)
        self.emulator.click(*card_centre)
        self.emulator.click(*tile_centre)

    def _handle_play_pause_in_step(self):
        if not pause_event.is_set():
            if not Bot.is_paused_logged:
                logger.info("Bot paused.")
                Bot.is_paused_logged = True
                Bot.is_resumed_logged = False
            time.sleep(0.2)
            return False
        if not Bot.is_resumed_logged:
            logger.info("Bot resumed.")
            Bot.is_resumed_logged = True
            Bot.is_paused_logged = False
        return True

    @staticmethod
    def _normalize_score(score):
        if isinstance(score, (list, tuple)):
            return tuple(score)
        return (score,)

    @staticmethod
    def _primary_score(score):
        if isinstance(score, (list, tuple)) and score:
            return float(score[0])
        if isinstance(score, (int, float)):
            return float(score)
        return 0.0

    def _maybe_log_dataset(self, actions, action_scores):
        if self.last_screenshot is None:
            return

        started_at = time.time()
        logged = self.data_logger.maybe_log(
            screenshot=self.last_screenshot,
            state=self.state,
            actions=actions,
            action_scores=action_scores,
        )
        self.last_pipeline_timings["dataset"] = time.time() - started_at
        if logged:
            logger.debug("Saved dataset snapshot.")

    def _log_pipeline_health(self, step_duration):
        timings = dict(self.last_pipeline_timings)
        timings["step"] = step_duration
        capture_mode = timings.get("capture_mode", "unknown")
        frame_age = timings.get("frame_age")
        stage_parts = []
        for key in (
            "screenshot",
            "detector",
            "tactical_context",
            "visualizer",
            "dataset",
            "step",
        ):
            value = timings.get(key)
            if value is None:
                continue
            stage_parts.append(f"{key}={value:.3f}s")
        if frame_age is not None:
            stage_parts.append(f"frame_age={frame_age:.3f}s")
        stage_parts.append(f"capture={capture_mode}")

        slow_reasons = []
        for key, threshold in self.slow_stage_thresholds.items():
            value = timings.get(key)
            if value is not None and value >= threshold:
                slow_reasons.append(f"{key}={value:.3f}s")
        if frame_age is not None and frame_age >= 0.8:
            slow_reasons.append(f"frame_age={frame_age:.3f}s")

        if slow_reasons:
            logger.warning(
                "Slow bot pipeline: {} | {}".format(
                    ", ".join(slow_reasons), ", ".join(stage_parts)
                )
            )
        elif self.step_idx % 25 == 0:
            logger.info("Pipeline timings: {}".format(", ".join(stage_parts)))

    @staticmethod
    def _tower_hp_totals(state):
        numbers = state.numbers
        enemy_hp = float(numbers.left_enemy_princess_hp.number) + float(
            numbers.right_enemy_princess_hp.number
        )
        ally_hp = float(numbers.left_ally_princess_hp.number) + float(
            numbers.right_ally_princess_hp.number
        )
        return enemy_hp, ally_hp

    def _make_pending_action_outcome(self, json_path, action):
        enemy_hp, ally_hp = self._tower_hp_totals(self.state)
        now = time.time()
        return PendingActionOutcome(
            json_path=json_path,
            action_name=self._action_card_name(action),
            is_spell=self._is_spell_action(action),
            started_at=now,
            due_at=now + self.OUTCOME_HORIZON_SEC,
            initial_enemy_hp=enemy_hp,
            initial_ally_hp=ally_hp,
            initial_allies=len(self.state.allies),
            initial_enemies=len(self.state.enemies),
            initial_elixir=float(self.state.numbers.elixir.number),
        )

    def _score_action_outcome(self, pending):
        current_enemy_hp, current_ally_hp = self._tower_hp_totals(self.state)
        damage_dealt = max(0.0, pending.initial_enemy_hp - current_enemy_hp)
        damage_taken = max(0.0, pending.initial_ally_hp - current_ally_hp)
        ally_delta = len(self.state.allies) - pending.initial_allies
        enemy_delta = pending.initial_enemies - len(self.state.enemies)
        current_elixir = float(self.state.numbers.elixir.number)
        elixir_delta = current_elixir - pending.initial_elixir

        score = 0.0
        score += damage_dealt * 8.0
        score -= damage_taken * 8.5
        score += max(0, ally_delta) * 0.35
        score -= max(0, -ally_delta) * 0.15
        score += max(0, enemy_delta) * 0.25
        score -= max(0, -enemy_delta) * 0.05

        if pending.is_spell and damage_dealt <= 0.01 and enemy_delta <= 0:
            score -= 1.0
        if (
            not pending.is_spell
            and damage_dealt <= 0.01
            and ally_delta < 0
            and enemy_delta <= 0
        ):
            score -= 0.5
        if pending.initial_elixir >= 9.5 and elixir_delta < -2.5:
            score += 0.15

        breakdown = {
            "damage_dealt": round(damage_dealt, 4),
            "damage_taken": round(damage_taken, 4),
            "ally_delta": ally_delta,
            "enemy_delta": enemy_delta,
            "elixir_delta": round(elixir_delta, 3),
            "is_spell": pending.is_spell,
            "action_name": pending.action_name,
        }
        return round(score, 4), breakdown

    def _evaluate_pending_action_outcomes(self):
        if not self.pending_action_outcomes or self.state is None:
            return

        now = time.time()
        keep = deque()
        while self.pending_action_outcomes:
            pending = self.pending_action_outcomes.popleft()
            if now < pending.due_at:
                keep.append(pending)
                continue

            if not self.state.screen or self.state.screen.name != "in_game":
                keep.append(pending)
                continue

            outcome_score, breakdown = self._score_action_outcome(pending)
            self.data_logger.record_bot_outcome(
                pending.json_path,
                outcome_score,
                breakdown,
                round(now - pending.started_at, 3),
            )
        self.pending_action_outcomes = keep

    @staticmethod
    def _action_lane(action):
        if getattr(action, "tile_x", -1) < 0:
            return "center"
        if action.tile_x <= 8:
            return "left"
        if action.tile_x >= 9:
            return "right"
        return "center"

    def _get_crisis_side(self):
        if not self.state:
            return None

        left_score = 0.0
        right_score = 0.0
        for det in self.state.enemies:
            unit_name = det.unit.name
            threat_weight = self.CRISIS_THREAT_WEIGHTS.get(unit_name)
            if threat_weight is None:
                continue

            tile_y = det.position.tile_y
            if tile_y > 18:
                continue

            if tile_y <= 10:
                threat_weight += 0.35
            elif tile_y <= 14:
                threat_weight += 0.15

            if det.position.tile_x <= 8:
                left_score += threat_weight
            else:
                right_score += threat_weight

        if left_score < 0.9 and right_score < 0.9:
            return None
        return "left" if left_score >= right_score else "right"

    def _defense_priority_side(self):
        if not self.state or self.tactical_context is None:
            return None

        if (
            self.tactical_context.tower_in_danger_left
            and not self.tactical_context.tower_in_danger_right
        ):
            return "left"
        if (
            self.tactical_context.tower_in_danger_right
            and not self.tactical_context.tower_in_danger_left
        ):
            return "right"

        left_score = 0.0
        right_score = 0.0
        for det in self.state.enemies:
            lane = "left" if det.position.tile_x <= 8 else "right"
            base = self._enemy_detection_lane_threat(det)

            if lane == "left":
                left_score += base
            else:
                right_score += base

        if left_score <= 0 and right_score <= 0:
            return None
        return "left" if left_score >= right_score else "right"

    def _get_primary_crisis_threat(self, side):
        if not self.state or side is None:
            return None

        best_name = None
        best_weight = None
        for det in self.state.enemies:
            det_side = "left" if det.position.tile_x <= 8 else "right"
            if det_side != side:
                continue

            unit_name = det.unit.name
            threat_weight = self.CRISIS_THREAT_WEIGHTS.get(unit_name)
            if threat_weight is None:
                continue

            if best_weight is None or threat_weight > best_weight:
                best_weight = threat_weight
                best_name = unit_name
        return best_name

    def _get_primary_lane_threat(self, side):
        if not self.state or side is None:
            return None

        best_det = None
        best_score = float("-inf")
        for det in self.state.enemies:
            det_side = "left" if det.position.tile_x <= 8 else "right"
            if det_side != side:
                continue

            role = get_card_role(det.unit.name)
            score = self._enemy_detection_lane_threat(det)
            if det.unit.name in {"minipekka", "prince", "pekka", "mega_knight"}:
                score += 0.6
            if role.is_backline_support and det.position.tile_y <= 13:
                score += 0.35

            if score > best_score:
                best_score = score
                best_det = det
        return best_det

    @staticmethod
    def _action_card_name(action):
        return getattr(action.CARD, "name", "")

    def _is_spell_action(self, action):
        return bool(getattr(action.CARD, "target_anywhere", False)) and not getattr(
            action.CARD, "units", ()
        )

    def _is_tank_action(self, action):
        card_name = self._action_card_name(action)
        role = get_card_role(card_name)
        return role.is_tank or role.is_mini_tank

    def _is_support_action(self, action):
        card_name = self._action_card_name(action)
        return get_card_role(card_name).is_support

    def _is_cycle_action(self, action):
        if self._is_spell_action(action):
            return False
        role = get_card_role(self._action_card_name(action))
        return role.is_cycle_card or getattr(action.CARD, "cost", 99) <= self.CHEAP_CYCLE_MAX_COST

    def _is_building_action(self, action):
        return get_card_role(self._action_card_name(action)).is_building

    def _targets_air_action(self, action):
        if self._is_spell_action(action):
            return True
        return get_card_role(self._action_card_name(action)).targets_air

    def _is_frontline_action(self, action):
        return get_card_role(self._action_card_name(action)).is_frontline

    def _is_backline_support_action(self, action):
        return get_card_role(self._action_card_name(action)).is_backline_support

    def _is_defensive_anchor_action(self, action):
        return get_card_role(self._action_card_name(action)).is_defensive_anchor

    def _is_wincon_action(self, action):
        return get_card_role(self._action_card_name(action)).is_wincon

    def _is_air_support_action(self, action):
        role = get_card_role(self._action_card_name(action))
        return role.is_backline_support and role.is_air_unit

    def _is_heavy_non_wincon_action(self, action):
        role = get_card_role(self._action_card_name(action))
        return (
            not role.is_wincon
            and (role.is_tank or role.role in {"anti_tank", "heavy_tank", "super_tank"})
            and getattr(action.CARD, "cost", 0) >= 6
        )

    def _is_melee_frontline_action(self, action):
        card_name = self._action_card_name(action)
        role = get_card_role(card_name)
        if card_name == "giant":
            return True
        return (
            role.is_frontline
            and not role.is_backline_support
            and not role.is_air_unit
        ) or role.is_mini_tank or role.is_tank

    def _is_frontline_setup_action(self, action):
        return self._is_melee_frontline_action(action) or self._is_wincon_action(action)

    def _frontline_card_in_hand(self):
        if not self.state:
            return False
        for card in self.state.cards[1:5]:
            if card.name == "blank":
                continue
            role = get_card_role(card.name)
            if role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon:
                return True
        return False

    def _giant_in_hand(self):
        if not self.state:
            return False
        return any(card.name == "giant" for card in self.state.cards[1:5])

    def _spell_tower_damage(self, card_name):
        return float(self.SPELL_TOWER_DAMAGE.get(card_name, 0.0))

    @staticmethod
    def _same_unit_detection(lhs, rhs):
        if lhs.unit.name != rhs.unit.name:
            return False
        return (
            abs(lhs.position.tile_x - rhs.position.tile_x) <= 1
            and abs(lhs.position.tile_y - rhs.position.tile_y) <= 1
        )

    @classmethod
    def _find_new_enemies(cls, previous_state, current_state):
        previous_enemies = list(previous_state.enemies)
        new_enemies = []
        for current_enemy in current_state.enemies:
            match_idx = next(
                (
                    idx
                    for idx, previous_enemy in enumerate(previous_enemies)
                    if cls._same_unit_detection(current_enemy, previous_enemy)
                ),
                None,
            )
            if match_idx is None:
                new_enemies.append(current_enemy)
                continue
            previous_enemies.pop(match_idx)
        return new_enemies

    def _reset_enemy_elixir_tracker(self):
        self.enemy_elixir_estimate = 5.0
        self.enemy_elixir_last_ts = time.time()
        self.enemy_elixir_confidence = 0.25

    def _enemy_elixir_regen_interval(self):
        if self.ingame_started_at is None:
            return 2.8
        elapsed = max(0.0, time.time() - self.ingame_started_at)
        if elapsed >= 120.0:
            return 1.4
        return 2.8

    def _enemy_elixir_signal_weight(self):
        return 0.35 + 0.65 * max(0.0, min(1.0, float(self.enemy_elixir_confidence)))

    def _update_enemy_elixir_estimate(self, previous_state, current_state):
        now = time.time()
        elapsed = max(0.0, now - float(self.enemy_elixir_last_ts or now))
        self.enemy_elixir_last_ts = now

        # Coarse approximation: let enemy regenerate over time, then subtract
        # newly detected fresh deployments on their half.
        self.enemy_elixir_estimate = min(
            10.0,
            float(self.enemy_elixir_estimate)
            + (elapsed / self._enemy_elixir_regen_interval()),
        )
        self.enemy_elixir_confidence = max(
            0.15, min(1.0, float(self.enemy_elixir_confidence) + elapsed * 0.02)
        )

        if previous_state is None:
            return

        spent = 0.0
        meaningful_detections = 0
        for det in self._find_new_enemies(previous_state, current_state):
            role = get_card_role(det.unit.name)
            if det.position.tile_y < 14 and not role.is_building:
                continue
            if role.elixir <= 0:
                continue
            if (
                det.position.tile_y < 17
                and not role.is_building
                and not role.is_wincon
                and not role.is_backline_support
                and not role.is_frontline
            ):
                continue
            spent += max(0.0, float(role.elixir))
            meaningful_detections += 1

        if spent > 0:
            self.enemy_elixir_estimate = max(
                0.0, float(self.enemy_elixir_estimate) - spent
            )
            self.enemy_elixir_confidence = min(
                1.0,
                float(self.enemy_elixir_confidence) + 0.12 * meaningful_detections,
            )
        else:
            self.enemy_elixir_confidence = max(
                0.15, float(self.enemy_elixir_confidence) - 0.015
            )

    def _elixir_advantage(self):
        if self.state is None:
            return 0.0
        raw_advantage = float(self.state.numbers.elixir.number) - float(
            self.enemy_elixir_estimate
        )
        return raw_advantage * self._enemy_elixir_signal_weight()

    def _tower_finish_lane(self):
        if not self.state:
            return None
        best_lane = None
        best_overkill = None
        for lane in ("left", "right"):
            enemy_hp = (
                float(self.state.numbers.left_enemy_princess_hp.number)
                if lane == "left"
                else float(self.state.numbers.right_enemy_princess_hp.number)
            )
            if enemy_hp <= 0:
                continue
            for card in self.state.cards[1:5]:
                if card.name == "blank":
                    continue
                damage = self._spell_tower_damage(card.name)
                if damage <= 0 or damage < enemy_hp:
                    continue
                overkill = damage - enemy_hp
                if best_overkill is None or overkill < best_overkill:
                    best_overkill = overkill
                    best_lane = lane
        return best_lane

    def _is_tower_finish_target(self, action, lane):
        if not self._is_spell_action(action):
            return False
        if self._action_lane(action) != lane:
            return False
        tile_y = getattr(action, "tile_y", -1)
        return tile_y >= 20

    def _has_any_ally_frontline(self):
        return any(
            get_card_role(det.unit.name).is_frontline
            or get_card_role(det.unit.name).is_tank
            or get_card_role(det.unit.name).is_mini_tank
            or get_card_role(det.unit.name).is_wincon
            for det in self.state.allies
        )

    def _has_any_ally_support(self):
        return any(
            get_card_role(det.unit.name).is_backline_support for det in self.state.allies
        )

    def _should_hold_for_frontline_setup(self):
        if self.tactical_context is None or self.state is None:
            return False
        if self._get_crisis_side() is not None:
            return False
        if self.tactical_context.phase != "opening":
            return False
        current_elixir = float(self.state.numbers.elixir.number)
        if current_elixir < 4:
            return False
        if self._has_any_ally_frontline():
            return False
        if not (self._giant_in_hand() or self._frontline_card_in_hand()):
            return False
        return self._has_any_ally_support() or self._backline_support_in_hand()

    def _should_hold_for_stronger_combo(self):
        if self.tactical_context is None or self.state is None:
            return False
        if self._get_crisis_side() is not None:
            return False
        if self.tactical_context.phase not in {"opening", "counterpush"}:
            return False
        current_elixir = float(self.state.numbers.elixir.number)
        if current_elixir < 5:
            return False
        if not self._giant_in_hand():
            return False
        if not self._backline_support_in_hand():
            return False
        if self._has_any_ally_frontline():
            return False
        return True

    @staticmethod
    def _lane_pressure_value(units, lane):
        return sum(
            1
            for det in units
            if ("left" if det.position.tile_x <= 8 else "right") == lane
        )

    @staticmethod
    def _unit_spell_value(unit_name):
        return get_unit_stats(unit_name).spell_value

    def _enemy_detection_lane_threat(self, det):
        role = get_card_role(det.unit.name)
        stats = get_unit_stats(det.unit.name)
        tile_y = float(det.position.tile_y)
        urgency = max(0.0, 20.0 - tile_y) / 6.0

        base = stats.threat_value + urgency
        if role.is_wincon:
            base += 0.5
        if role.is_air_unit:
            base += 0.1
        if role.is_backline_support and tile_y <= 14:
            base += 0.15
        return base

    def _enemy_spell_value_sum(self, detections):
        return sum(self._unit_spell_value(det.unit.name) for det in detections)

    def _enemy_threat_value_sum(self, detections):
        return sum(self._enemy_detection_lane_threat(det) for det in detections)

    def _ally_detection_push_value(self, det):
        role = get_card_role(det.unit.name)
        stats = get_unit_stats(det.unit.name)
        tile_y = float(det.position.tile_y)

        value = max(0.25, stats.elixir * 0.2)
        if role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon:
            value += 0.7
        if role.is_backline_support:
            value += 0.5
        if role.is_air_unit:
            value += 0.1
        if tile_y >= 14:
            value += 0.15
        return value

    def _lane_enemy_threat_value(self, lane):
        if not self.state:
            return 0.0
        return sum(
            self._enemy_detection_lane_threat(det)
            for det in self.state.enemies
            if ("left" if det.position.tile_x <= 8 else "right") == lane
        )

    def _lane_ally_value(self, lane):
        if not self.state:
            return 0.0
        return sum(
            self._ally_detection_push_value(det)
            for det in self.state.allies
            if ("left" if det.position.tile_x <= 8 else "right") == lane
        )

    def _targets_are_low_value_cleanup(self, detections, tile_y):
        if not detections or tile_y > 13:
            return False

        total_threat = self._enemy_threat_value_sum(detections)
        total_spell_value = self._enemy_spell_value_sum(detections)
        meaningful = 0
        cleanupable = 0
        for det in detections:
            role = get_card_role(det.unit.name)
            stats = get_unit_stats(det.unit.name)
            if role.is_wincon or role.is_backline_support:
                meaningful += 1
            if stats.cleanup_by_tower or stats.low_impact:
                cleanupable += 1

        return (
            meaningful == 0
            and cleanupable == len(detections)
            and total_threat < 2.3
            and total_spell_value < 2.2
        )

    def _enemy_units_near_action(self, action, radius=None):
        radius = radius or getattr(action, "RADIUS", 2.5)
        nearby = []
        for det in self.state.enemies:
            distance = ((action.tile_x - det.position.tile_x) ** 2 + (action.tile_y - det.position.tile_y + 2) ** 2) ** 0.5
            if distance <= max(1.0, radius - 0.5):
                nearby.append(det)
        return nearby

    def _allies_near_detection(self, det, radius=3.0):
        nearby = []
        for ally in self.state.allies:
            distance = (
                (ally.position.tile_x - det.position.tile_x) ** 2
                + (ally.position.tile_y - det.position.tile_y) ** 2
            ) ** 0.5
            if distance <= radius:
                nearby.append(ally)
        return nearby

    def _is_dying_cleanup_target(self, det):
        role = get_card_role(det.unit.name)
        stats = get_unit_stats(det.unit.name)
        nearby_allies = self._allies_near_detection(det)
        if not nearby_allies:
            return False

        ally_count = len(nearby_allies)
        ally_dps = sum(get_unit_stats(ally.unit.name).dps_11 for ally in nearby_allies)
        tile_y = float(det.position.tile_y)

        if role.is_backline_support and ally_count >= 2:
            return True
        if stats.hp_11 <= 350 and ally_count >= 1:
            return True
        if stats.hp_11 <= 900 and ally_count >= 2 and ally_dps >= 280:
            return True
        if (
            (role.is_frontline or role.is_tank or role.is_mini_tank)
            and tile_y <= 13
            and ally_count >= 3
            and ally_dps >= 420
        ):
            return True
        return False

    def _late_spell_cleanup_penalty(self, action, detections):
        if not self._is_spell_action(action) or not detections:
            return 0.0

        dying_targets = sum(1 for det in detections if self._is_dying_cleanup_target(det))
        if dying_targets == 0:
            return 0.0

        penalty = 0.0
        if action.CARD.name == "arrows":
            penalty += 1.7 * dying_targets
            if len(detections) == dying_targets:
                penalty += 1.8
        elif action.CARD.name == "fireball":
            penalty += 1.1 * dying_targets
            if len(detections) <= 2 and len(detections) == dying_targets:
                penalty += 1.2
        return penalty

    def _enemy_supports_on_lane(self, lane):
        supports = []
        for det in self.state.enemies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue
            if get_card_role(det.unit.name).is_backline_support:
                supports.append(det)
        return supports

    def _melee_vs_enemy_support_penalty(self, action):
        if isinstance(action, WaitAction) or self._is_spell_action(action):
            return 0.0
        if not self._is_melee_frontline_action(action):
            return 0.0

        lane = self._action_lane(action)
        if lane not in {"left", "right"}:
            return 0.0

        enemy_supports = self._enemy_supports_on_lane(lane)
        if not enemy_supports:
            return 0.0

        nearest_gap = min(
            abs(det.position.tile_y - action.tile_y) for det in enemy_supports
        )
        penalty = 0.0
        if nearest_gap >= 7:
            penalty += 0.9
        elif nearest_gap >= 5:
            penalty += 0.45

        if self._action_card_name(action) in {"knight", "minipekka"} and nearest_gap >= 6:
            penalty += 0.35
        return penalty

    def _spell_strategic_value(self, action, score):
        if not self._is_spell_action(action):
            return 0.0

        nearby = self._enemy_units_near_action(action)
        if not nearby:
            return 0.0

        lane = self._action_lane(action)
        current_elixir = float(self.state.numbers.elixir.number)
        hit_score = float(score[1]) if isinstance(score, (list, tuple)) and len(score) > 1 else 0.0
        weak_count = sum(
            1
            for det in nearby
            if any(keyword in det.unit.name for keyword in self.WEAK_SWARM_KEYWORDS)
        )
        total_spell_value = self._enemy_spell_value_sum(nearby)
        total_threat = self._enemy_threat_value_sum(nearby)
        air_count = sum(1 for det in nearby if get_card_role(det.unit.name).is_air_unit)
        support_count = sum(
            1 for det in nearby if get_card_role(det.unit.name).is_backline_support
        )
        high_priority_fireball_targets = sum(
            1 for det in nearby if det.unit.name in self.HIGH_PRIORITY_FIREBALL_TARGETS
        )
        near_our_tower = sum(1 for det in nearby if det.position.tile_y <= 13)
        near_enemy_tower = sum(1 for det in nearby if det.position.tile_y >= 19)
        cleanup_window = self._targets_are_low_value_cleanup(
            nearby, getattr(action, "tile_y", -1)
        )
        late_cleanup_penalty = self._late_spell_cleanup_penalty(action, nearby)

        strategic_value = (hit_score * 0.35) + (total_spell_value * 0.55) + (
            total_threat * 0.35
        )
        if action.CARD.name == "arrows":
            strategic_value += weak_count * 0.55
            strategic_value += air_count * 0.4
            strategic_value += support_count * 0.35
            if total_spell_value < 1.8:
                strategic_value -= 1.6
            if total_threat < 1.8:
                strategic_value -= 1.2
            if len(nearby) <= 1:
                strategic_value -= 2.2
            if len(nearby) <= 2 and weak_count == 0:
                strategic_value -= 2.0
            if weak_count <= 2 and near_our_tower >= len(nearby):
                strategic_value -= 1.6
            if weak_count <= 2 and support_count == 0 and air_count == 0:
                strategic_value -= 1.2
            if weak_count <= 1 and air_count == 0 and support_count == 0:
                strategic_value -= 1.5
            if cleanup_window:
                strategic_value -= 2.4
            if late_cleanup_penalty > 0:
                strategic_value -= late_cleanup_penalty
            if weak_count >= 3:
                strategic_value += 0.8
            if near_enemy_tower and weak_count >= 2:
                strategic_value += 0.5
        elif action.CARD.name == "fireball":
            strategic_value += support_count * 0.75
            strategic_value += total_spell_value * 0.25
            strategic_value += high_priority_fireball_targets * 0.85
            if near_enemy_tower and len(nearby) >= 2:
                strategic_value += 0.5
            if len(nearby) == 1 and current_elixir <= 5:
                strategic_value -= 0.9
            if len(nearby) == 1 and support_count == 0:
                strategic_value -= 1.0
            if total_spell_value < 2.2 and support_count == 0:
                strategic_value -= 1.1
            if total_spell_value < 2.9 and high_priority_fireball_targets == 0:
                strategic_value -= 1.35
            if len(nearby) <= 2 and high_priority_fireball_targets == 0 and near_enemy_tower == 0:
                strategic_value -= 1.25
            if cleanup_window:
                strategic_value -= 1.8
            if late_cleanup_penalty > 0:
                strategic_value -= late_cleanup_penalty

        if (
            lane == "left"
            and self.tactical_context is not None
            and (
                self.tactical_context.frontline_window_left
                or self.tactical_context.enemy_swarm_left >= 2
            )
            and weak_count >= 2
        ):
            strategic_value += 0.8
        if (
            lane == "right"
            and self.tactical_context is not None
            and (
                self.tactical_context.frontline_window_right
                or self.tactical_context.enemy_swarm_right >= 2
            )
            and weak_count >= 2
        ):
            strategic_value += 0.8

        return strategic_value

    def _spell_misplay_penalty(self, action):
        if not self._is_spell_action(action):
            return 0.0

        nearby = self._enemy_units_near_action(action)
        lane = self._action_lane(action)
        tile_y = getattr(action, "tile_y", -1)
        total_spell_value = self._enemy_spell_value_sum(nearby)
        total_threat = self._enemy_threat_value_sum(nearby)
        weak_count = sum(
            1
            for det in nearby
            if any(keyword in det.unit.name for keyword in self.WEAK_SWARM_KEYWORDS)
        )
        late_cleanup_penalty = self._late_spell_cleanup_penalty(action, nearby)

        penalty = 0.0
        if not nearby:
            penalty += 2.5

        crisis_side = self._get_crisis_side()
        if crisis_side is not None and lane not in {crisis_side, "center"}:
            penalty += 2.0

        if self.current_intent.startswith("defend_"):
            defend_lane = self.current_intent.split("_", 1)[1]
            if lane not in {defend_lane, "center"}:
                penalty += 2.0

        # On our side of the arena, require a genuinely good defensive reason.
        if tile_y <= 13:
            if len(nearby) <= 1:
                penalty += 1.6
            elif weak_count <= 2:
                penalty += 1.0
            if self._targets_are_low_value_cleanup(nearby, tile_y):
                penalty += 2.2
            if late_cleanup_penalty > 0:
                penalty += late_cleanup_penalty

        if action.CARD.name == "arrows":
            if len(nearby) == 1 and not get_card_role(nearby[0].unit.name).is_air_unit:
                penalty += 3.0
            if len(nearby) == 1 and (
                get_card_role(nearby[0].unit.name).is_frontline
                or get_card_role(nearby[0].unit.name).is_tank
                or get_card_role(nearby[0].unit.name).is_mini_tank
            ):
                penalty += 3.5
            if total_spell_value < 1.9:
                penalty += 1.3
            if total_threat < 1.8:
                penalty += 1.0
            if weak_count <= 2 and len(nearby) <= 2:
                penalty += 1.25
            air_count = sum(
                1 for det in nearby if get_card_role(det.unit.name).is_air_unit
            )
            support_count = sum(
                1
                for det in nearby
                if get_card_role(det.unit.name).is_backline_support
            )
            if len(nearby) <= 2 and weak_count == 0 and air_count == 0 and support_count == 0:
                penalty += 2.0
        elif action.CARD.name == "fireball":
            support_count = sum(
                1
                for det in nearby
                if get_card_role(det.unit.name).is_backline_support
            )
            high_priority_fireball_targets = sum(
                1 for det in nearby if det.unit.name in self.HIGH_PRIORITY_FIREBALL_TARGETS
            )
            if len(nearby) <= 1 and support_count == 0:
                penalty += 1.4
            if total_spell_value < 2.3:
                penalty += 0.8
            if len(nearby) <= 2 and high_priority_fireball_targets == 0 and total_spell_value < 2.9:
                penalty += 2.0

        return penalty

    def _support_face_penalty(self, action):
        if (
            isinstance(action, WaitAction)
            or self._is_spell_action(action)
            or not self._is_backline_support_action(action)
        ):
            return 0.0

        lane = self._action_lane(action)
        enemy_lane_pressure = self._lane_enemy_threat_value(lane)
        ally_lane_pressure = self._lane_ally_value(lane)
        has_frontline = (
            self.tactical_context.ally_tank_left if lane == "left" else self.tactical_context.ally_tank_right
        ) if self.tactical_context is not None else False

        penalty = 0.0
        if action.tile_y >= self.SUPPORT_DANGER_TILE_Y and not has_frontline:
            penalty += 1.1
        if enemy_lane_pressure > ally_lane_pressure + 1.1 and action.tile_y >= 13:
            penalty += 0.6
        if enemy_lane_pressure >= 2.9 and not has_frontline and action.tile_y >= 12:
            penalty += 0.45
        return penalty

    def _lane_has_ally_frontline(self, lane):
        return any(
            ("left" if det.position.tile_x <= 8 else "right") == lane
            and (
                get_card_role(det.unit.name).is_frontline
                or get_card_role(det.unit.name).is_tank
                or get_card_role(det.unit.name).is_mini_tank
                or get_card_role(det.unit.name).is_wincon
            )
            for det in self.state.allies
        )

    def _lane_has_ally_support(self, lane):
        return any(
            ("left" if det.position.tile_x <= 8 else "right") == lane
            and get_card_role(det.unit.name).is_backline_support
            for det in self.state.allies
        )

    def _furthest_ally_support_y(self, lane):
        best = None
        for det in self.state.allies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue
            if get_card_role(det.unit.name).is_backline_support:
                best = det.position.tile_y if best is None else max(best, det.position.tile_y)
        return best

    def _furthest_ally_frontline_y(self, lane):
        best = None
        for det in self.state.allies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue
            role = get_card_role(det.unit.name)
            if role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon:
                best = det.position.tile_y if best is None else max(best, det.position.tile_y)
        return best

    def _support_follow_distance_adjustment(self, action):
        if isinstance(action, WaitAction) or self._is_spell_action(action):
            return 0.0
        if not self._is_backline_support_action(action):
            return 0.0

        lane = self._action_lane(action)
        if lane not in {"left", "right"}:
            return 0.0

        frontline_y = self._furthest_ally_frontline_y(lane)
        if frontline_y is None:
            if self._lane_has_ally_support(lane):
                return -0.6
            return 0.0

        gap = frontline_y - action.tile_y
        if 1 <= gap <= 4:
            return 0.75
        if 5 <= gap <= 7:
            return 0.35
        if gap < 0:
            return -1.0
        if gap >= 8:
            return -0.5
        return 0.0

    def _frontline_conversion_position_adjustment(self, action):
        if isinstance(action, WaitAction) or self._is_spell_action(action):
            return 0.0
        if not self._is_frontline_setup_action(action):
            return 0.0

        lane = self._action_lane(action)
        if lane not in {"left", "right"}:
            return 0.0

        support_y = self._furthest_ally_support_y(lane)
        if support_y is None or support_y < 17 or not self._is_open_enemy_lane(lane):
            return 0.0

        gap = getattr(action, "tile_y", -1) - support_y
        if 0 <= gap <= 3:
            return 1.1
        if -1 <= gap <= 4:
            return 0.45
        if gap <= -4:
            return -1.0
        if gap >= 5:
            return -0.5
        return 0.0

    def _lane_push_stage(self, lane):
        has_frontline = self._lane_has_ally_frontline(lane)
        has_support = self._lane_has_ally_support(lane)
        if has_frontline and has_support:
            return "frontline_support"
        if has_frontline:
            return "frontline_only"
        if has_support:
            return "support_only"
        return "empty"

    def _lane_enemy_pressure(self, lane):
        return self._lane_enemy_threat_value(lane) / 1.7

    def _push_builder_adjustment(self, action):
        if isinstance(action, WaitAction):
            return 0.0

        lane = self._action_lane(action)
        if lane not in {"left", "right"}:
            return 0.0

        stage = self._lane_push_stage(lane)
        has_frontline = stage in {"frontline_only", "frontline_support"}
        has_support = stage in {"support_only", "frontline_support"}
        enemy_pressure = self._lane_enemy_pressure(lane)
        is_spell = self._is_spell_action(action)
        is_frontline = self._is_frontline_action(action)
        is_support = self._is_backline_support_action(action)
        is_wincon = self._is_wincon_action(action)

        adjustment = 0.0

        if self.current_intent.startswith("start_push_"):
            if stage == "empty":
                if is_wincon:
                    adjustment += 1.15
                elif is_frontline:
                    adjustment += 0.75
                elif is_support:
                    adjustment -= 1.0
                if self._should_hold_for_stronger_combo() and is_support:
                    adjustment -= 0.8
            elif stage == "support_only":
                if is_frontline or is_wincon:
                    adjustment += 1.35
                elif is_support:
                    adjustment -= 1.2
            elif stage == "frontline_only":
                if is_support:
                    adjustment += 0.85
                elif is_frontline and not is_wincon:
                    adjustment -= 0.35
            elif stage == "frontline_support":
                if is_spell:
                    adjustment += 0.45
                elif is_support:
                    adjustment -= 0.7

        elif self.current_intent.startswith("support_push_"):
            if stage == "frontline_only" and is_support:
                adjustment += 0.95
            if stage == "frontline_support" and is_support:
                adjustment -= 0.9
            if stage in {"empty", "support_only"} and is_support:
                adjustment -= 0.9
            if self._should_hold_for_stronger_combo() and is_support:
                adjustment -= 0.7

        elif self.current_intent.startswith("frontline_"):
            if is_frontline:
                adjustment += 1.0
            elif is_support:
                adjustment -= 1.0

        elif self.current_intent.startswith("defend_"):
            if enemy_pressure <= 1 and has_support and is_frontline:
                adjustment += 0.45
            if enemy_pressure >= 2 and is_support and not has_frontline:
                adjustment -= 0.45

        return adjustment

    def _frontline_followup_adjustment(self, action):
        if isinstance(action, WaitAction) or self._is_spell_action(action):
            return 0.0

        lane = self._action_lane(action)
        support_exposed = False
        frontline_window = False
        ally_pressure = 0
        if self.tactical_context is not None:
            if lane == "left":
                support_exposed = self.tactical_context.support_exposed_left
                frontline_window = self.tactical_context.frontline_window_left
                ally_pressure = self.tactical_context.ally_pressure_left
            elif lane == "right":
                support_exposed = self.tactical_context.support_exposed_right
                frontline_window = self.tactical_context.frontline_window_right
                ally_pressure = self.tactical_context.ally_pressure_right

        if not support_exposed:
            return 0.0

        if self._is_melee_frontline_action(action) and 10 <= action.tile_y <= 17:
            bonus = 1.2 + min(0.4, ally_pressure * 0.2)
            if frontline_window:
                bonus += 0.55
            if self._action_card_name(action) == "giant":
                bonus += 0.45
            return bonus
        if self._is_backline_support_action(action):
            return -1.25 if frontline_window else -0.9
        return 0.0

    def _best_push_side(self):
        left_hp = float(self.state.numbers.left_enemy_princess_hp.number)
        right_hp = float(self.state.numbers.right_enemy_princess_hp.number)
        if left_hp <= 0 < right_hp:
            return "right"
        if right_hp <= 0 < left_hp:
            return "left"

        left_score = self._push_lane_score("left")
        right_score = self._push_lane_score("right")
        if left_score == right_score:
            return "right" if self.last_push_lane == "left" else "left"
        return "left" if left_score > right_score else "right"

    def _push_lane_score(self, lane):
        if lane == "left":
            enemy_hp = float(self.state.numbers.left_enemy_princess_hp.number)
            support_present = (
                self.tactical_context.support_present_left
                if self.tactical_context is not None
                else False
            )
        else:
            enemy_hp = float(self.state.numbers.right_enemy_princess_hp.number)
            support_present = (
                self.tactical_context.support_present_right
                if self.tactical_context is not None
                else False
            )

        score = 0.0
        score += (1.0 - enemy_hp) * 1.8
        score += self._lane_push_value(lane) * 0.8
        score -= self._lane_threat_score(lane) * 0.9
        score -= self._lane_enemy_building_count(lane) * 1.8
        if self._lane_enemy_building_count(lane) > 0 and self._lane_enemy_building_count("right" if lane == "left" else "left") == 0:
            score -= 0.85
        if self._is_open_enemy_lane(lane):
            score += 2.3
        if support_present:
            score += 0.6
        if self._plan_lane() == lane:
            score += 0.45
        if lane != self.last_push_lane:
            score += 0.15
        return round(score, 3)

    def _lane_threat_score(self, lane):
        if not self.state:
            return 0.0

        score = 0.0
        for det in self.state.enemies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue

            score += self._enemy_detection_lane_threat(det)
        return score

    def _should_prefer_defense_over_attack(self):
        if not self.state or self.tactical_context is None:
            return None
        if self.tactical_context.phase == "opening":
            return None

        left_threat = self._lane_threat_score("left")
        right_threat = self._lane_threat_score("right")
        best_threat_side = "left" if left_threat >= right_threat else "right"
        best_threat = max(left_threat, right_threat)
        best_push = max(self._push_lane_score("left"), self._push_lane_score("right"))

        if best_threat >= max(2.8, best_push + 1.0):
            return best_threat_side
        return None

    def _lane_enemy_building_count(self, lane):
        if not self.state:
            return 0

        count = 0
        for det in self.state.enemies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue
            role = get_card_role(det.unit.name)
            if role.is_building or role.is_defensive_anchor:
                count += 1
        return count

    def _is_open_enemy_lane(self, lane):
        if not self.state:
            return False
        if lane == "left":
            return float(self.state.numbers.left_enemy_princess_hp.number) <= 0
        if lane == "right":
            return float(self.state.numbers.right_enemy_princess_hp.number) <= 0
        return False

    def _push_tile_bounds(self, lane, mode="push"):
        open_lane = self._is_open_enemy_lane(lane)
        if mode == "frontline":
            return (
                (self.BRIDGE_FRONTLINE_MIN_Y, 22)
                if open_lane
                else (self.BRIDGE_FRONTLINE_MIN_Y, 17)
            )
        if mode == "support":
            return (10, 20) if open_lane else (10, 16)
        if mode == "cycle":
            return (10, 18) if open_lane else (10, 15)
        return (13, 22) if open_lane else (13, 17)

    def _single_threat_defense_side(self):
        if not self.state:
            return None

        best = None
        best_score = 0.0
        for det in self.state.enemies:
            tile_y = float(det.position.tile_y)
            if tile_y > 16:
                continue

            danger = self._enemy_detection_lane_threat(det)

            if det.unit.name in {"minipekka", "pekka", "prince", "mega_knight"}:
                danger += 0.7

            if danger > best_score:
                best_score = danger
                best = "left" if det.position.tile_x <= 8 else "right"

        if best_score >= 1.85:
            return best
        return None

    def _lane_push_value(self, lane):
        if not self.state:
            return 0.0

        score = 0.0
        for det in self.state.allies:
            det_lane = "left" if det.position.tile_x <= 8 else "right"
            if det_lane != lane:
                continue

            score += self._ally_detection_push_value(det)
        return score

    def _active_push_lane(self):
        left_value = self._lane_push_value("left")
        right_value = self._lane_push_value("right")
        if left_value >= 1.8 and left_value >= right_value + 0.5:
            return "left"
        if right_value >= 1.8 and right_value >= left_value + 0.5:
            return "right"
        return None

    def _plan_lane(self):
        if self.current_plan is None:
            return None
        if time.time() >= self.current_plan.expires_at:
            self.current_plan = None
            return None
        return self.current_plan.lane

    def _plan_matches_board(self):
        lane = self._plan_lane()
        if lane is None:
            return False
        return self._lane_push_value(lane) > 0.0

    def _refresh_plan(self, intent):
        if not intent.startswith(("start_push_", "support_push_", "frontline_")):
            return
        lane = intent.rsplit("_", 1)[-1]
        if lane not in {"left", "right"}:
            return
        self.current_plan = TacticalPlan(
            intent=intent,
            lane=lane,
            expires_at=time.time() + self.PLAN_TTL_SEC,
        )

    @staticmethod
    def _is_home_corner(action):
        return action.tile_y <= 9 and action.tile_x in {0, 1, 2, 3, 12, 13, 14, 15, 16}

    @staticmethod
    def _is_king_front_cluster(action):
        return 6 <= action.tile_x <= 10 and action.tile_y <= 8

    def _spatial_adjustment(self, action):
        if isinstance(action, WaitAction) or self._is_spell_action(action):
            return 0.0

        adjustment = 0.0
        tile_y = getattr(action, "tile_y", -1)
        lane = self._action_lane(action)
        open_lane = lane in {"left", "right"} and self._is_open_enemy_lane(lane)

        if self.current_intent.startswith("start_push_"):
            push_lane = self.current_intent.split("_", 2)[2]
            if tile_y < 12:
                adjustment -= 0.8
            elif 14 <= tile_y <= 17:
                adjustment += 0.45
            if open_lane and lane == push_lane:
                if 18 <= tile_y <= 22:
                    adjustment += 0.9
                elif tile_y >= 23:
                    adjustment += 0.35
            if lane == push_lane and 2 <= action.tile_x <= 6 and push_lane == "left":
                adjustment += 0.15
            if lane == push_lane and 10 <= action.tile_x <= 14 and push_lane == "right":
                adjustment += 0.15

        elif self.current_intent.startswith("support_push_"):
            push_lane = self.current_intent.split("_", 2)[2]
            if tile_y < 9:
                adjustment -= 0.7
            elif 10 <= tile_y <= 15:
                adjustment += 0.35
            if open_lane and lane == push_lane and 16 <= tile_y <= 20:
                adjustment += 0.55
            if lane != push_lane:
                adjustment -= 0.4

        elif self.current_intent.startswith("frontline_"):
            push_lane = self.current_intent.split("_", 1)[1]
            if tile_y < 9:
                adjustment -= 0.75
            elif 10 <= tile_y <= 15:
                adjustment += 0.55
            if open_lane and lane == push_lane and 16 <= tile_y <= 22:
                adjustment += 0.95
            if lane != push_lane:
                adjustment -= 0.5

        elif self.current_intent.startswith("defend_"):
            defend_lane = self.current_intent.split("_", 1)[1]
            if lane == defend_lane and 8 <= tile_y <= 12:
                adjustment += 0.3
            if tile_y < 6:
                adjustment -= 0.35

        elif self.current_intent == "cycle_safe":
            if tile_y < 10:
                adjustment -= 0.7
            elif 10 <= tile_y <= 14:
                adjustment += 0.2

        if self._is_home_corner(action):
            adjustment -= 0.9
        if self._is_king_front_cluster(action):
            adjustment -= 0.6

        return adjustment

    def _tank_in_hand(self):
        if not self.state:
            return False
        for card in self.state.cards[1:5]:
            if card.name == "blank":
                continue
            role = get_card_role(card.name)
            if role.is_tank or role.is_mini_tank or role.is_wincon:
                return True
        return False

    def _wincon_in_hand(self):
        if not self.state:
            return False
        for card in self.state.cards[1:5]:
            if card.name == "blank":
                continue
            if get_card_role(card.name).is_wincon:
                return True
        return False

    def _backline_support_in_hand(self):
        if not self.state:
            return False
        for card in self.state.cards[1:5]:
            if card.name == "blank":
                continue
            if get_card_role(card.name).is_backline_support:
                return True
        return False

    def _best_frontline_card_in_hand(self):
        if not self.state:
            return None

        best_name = None
        best_score = float("-inf")
        for card in self.state.cards[1:5]:
            if card.name == "blank":
                continue
            role = get_card_role(card.name)
            if not (role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon):
                continue

            stats = get_unit_stats(card.name)
            score = stats.threat_value + stats.elixir * 0.2
            if card.name == "giant":
                score += 1.6
            elif role.is_wincon:
                score += 0.9
            elif card.name in {"knight", "minipekka"}:
                score += 0.5

            if score > best_score:
                best_score = score
                best_name = card.name
        return best_name

    def _convertible_support_lane(self):
        if not self.state or self.tactical_context is None:
            return None
        if self._get_crisis_side() is not None:
            return None

        current_elixir = float(self.state.numbers.elixir.number)
        best_frontline = self._best_frontline_card_in_hand()
        if best_frontline is None:
            return None

        best_frontline_cost = next(
            (float(card.cost) for card in self.state.cards[1:5] if card.name == best_frontline),
            99.0,
        )
        if current_elixir < best_frontline_cost:
            return None

        candidates = []
        for lane in ("left", "right"):
            if not self._lane_has_ally_support(lane):
                continue
            if self._lane_has_ally_frontline(lane):
                continue

            ally_value = self._lane_ally_value(lane)
            enemy_threat = self._lane_enemy_threat_value(lane)
            frontline_window = (
                self.tactical_context.frontline_window_left
                if lane == "left"
                else self.tactical_context.frontline_window_right
            )
            support_exposed = (
                self.tactical_context.support_exposed_left
                if lane == "left"
                else self.tactical_context.support_exposed_right
            )

            if ally_value < 1.0:
                continue
            if enemy_threat > ally_value + 1.4:
                continue

            score = ally_value - enemy_threat
            if frontline_window:
                score += 1.2
            if support_exposed:
                score += 0.9
            if best_frontline == "giant":
                score += 0.8
            candidates.append((score, lane))

        if not candidates:
            return None
        candidates.sort(reverse=True)
        if candidates[0][0] < 0.8:
            return None
        return candidates[0][1]

    def _choose_intent(self):
        crisis_side = self._get_crisis_side()
        if crisis_side is not None:
            self.current_plan = None
            return f"defend_{crisis_side}"

        if self.tactical_context is None:
            return "wait"

        single_threat_side = self._single_threat_defense_side()
        if single_threat_side is not None:
            self.current_plan = None
            return f"defend_{single_threat_side}"

        value_defense_side = self._should_prefer_defense_over_attack()
        if value_defense_side is not None:
            self.current_plan = None
            return f"defend_{value_defense_side}"

        convertible_lane = self._convertible_support_lane()
        if convertible_lane is not None:
            return f"frontline_{convertible_lane}"

        if self.tactical_context.phase == "defend":
            self.current_plan = None
            defense_side = self._defense_priority_side()
            if defense_side is not None:
                return f"defend_{defense_side}"
            if self.tactical_context.enemy_pressure_left >= self.tactical_context.enemy_pressure_right:
                return "defend_left"
            return "defend_right"

        finish_lane = self._tower_finish_lane()
        if finish_lane is not None:
            self.current_plan = None
            return f"tower_finish_{finish_lane}"

        planned_lane = self._plan_lane()
        if (
            planned_lane in {"left", "right"}
            and self._plan_matches_board()
            and self._lane_threat_score(planned_lane) <= 1.6
        ):
            if self.tactical_context.phase == "support_push":
                return f"support_push_{planned_lane}"
            if self.tactical_context.frontline_window_left or self.tactical_context.frontline_window_right:
                return f"frontline_{planned_lane}"
            return f"start_push_{planned_lane}"

        if self.tactical_context.phase == "support_push":
            if self.tactical_context.ally_tank_left and not self.tactical_context.ally_tank_right:
                return "support_push_left"
            if self.tactical_context.ally_tank_right and not self.tactical_context.ally_tank_left:
                return "support_push_right"
            return f"support_push_{self._best_push_side()}"

        current_elixir = float(self.state.numbers.elixir.number)
        elixir_advantage = self._elixir_advantage()
        if (
            self._frontline_card_in_hand()
            and self.tactical_context.support_exposed_left
            and not self.tactical_context.support_exposed_right
            and self.tactical_context.frontline_window_left
            and current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR
        ):
            return "frontline_left"
        if (
            self._frontline_card_in_hand()
            and self.tactical_context.support_exposed_right
            and not self.tactical_context.support_exposed_left
            and self.tactical_context.frontline_window_right
            and current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR
        ):
            return "frontline_right"
        if (
            self._frontline_card_in_hand()
            and self.tactical_context.support_exposed_left
            and self.tactical_context.support_exposed_right
            and current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR
        ):
            return f"frontline_{self._best_push_side()}"

        if self.tactical_context.frontline_window_left and not self.tactical_context.frontline_window_right:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR:
                return "frontline_left"
        if self.tactical_context.frontline_window_right and not self.tactical_context.frontline_window_left:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR:
                return "frontline_right"
        if self.tactical_context.frontline_window_left and self.tactical_context.frontline_window_right:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR:
                return f"frontline_{self._best_push_side()}"

        if self.tactical_context.support_exposed_left and not self.tactical_context.support_exposed_right:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR + 1:
                return "frontline_left"
        if self.tactical_context.support_exposed_right and not self.tactical_context.support_exposed_left:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR + 1:
                return "frontline_right"
        if self.tactical_context.support_exposed_left and self.tactical_context.support_exposed_right:
            if current_elixir >= self.FRONTLINE_SUPPORT_MIN_ELIXIR + 1:
                return f"frontline_{self._best_push_side()}"

        if self.tactical_context.phase in {"start_push", "counterpush"}:
            if (
                elixir_advantage <= -2.0
                and self.tactical_context.phase != "counterpush"
                and not self.tactical_context.frontline_window_left
                and not self.tactical_context.frontline_window_right
            ):
                return "cycle_safe"
            return f"start_push_{self._best_push_side()}"

        if self.tactical_context.should_wait:
            return "wait"
        if current_elixir < self.OPENING_WAIT_UNTIL_ELIXIR:
            return "wait"
        if (
            elixir_advantage <= -2.0
            and not self.tactical_context.frontline_window_left
            and not self.tactical_context.frontline_window_right
        ):
            return "cycle_safe"
        if (
            elixir_advantage >= 2.0
            and self._wincon_in_hand()
            and current_elixir >= self.START_PUSH_MIN_ELIXIR
        ):
            return f"start_push_{self._best_push_side()}"
        if self._wincon_in_hand() and current_elixir >= self.START_PUSH_MIN_ELIXIR:
            return f"start_push_{self._best_push_side()}"
        if self._tank_in_hand() and current_elixir >= self.START_PUSH_MIN_ELIXIR + 1:
            return f"start_push_{self._best_push_side()}"
        return "cycle_safe"

    def _intent_allows_action(self, action):
        intent = self.current_intent
        current_elixir = float(self.state.numbers.elixir.number)

        if isinstance(action, WaitAction):
            return intent in {"wait", "cycle_safe"} and self._get_crisis_side() is None

        if intent.startswith("defend_"):
            defend_lane = intent.split("_", 1)[1]
            return self._defense_candidate_allowed(action, defend_lane)

        if intent.startswith("tower_finish_"):
            finish_lane = intent.split("_", 2)[2]
            if not self._is_spell_action(action):
                return False
            if not self._is_tower_finish_target(action, finish_lane):
                return False
            damage = self._spell_tower_damage(self._action_card_name(action))
            enemy_hp = (
                float(self.state.numbers.left_enemy_princess_hp.number)
                if finish_lane == "left"
                else float(self.state.numbers.right_enemy_princess_hp.number)
            )
            return damage >= enemy_hp > 0

        if intent.startswith("support_push_"):
            push_lane = intent.split("_", 2)[2]
            if current_elixir < self.SUPPORT_PUSH_MIN_ELIXIR:
                return False
            return self._support_push_candidate_allowed(action, push_lane)

        if intent.startswith("frontline_"):
            push_lane = intent.split("_", 1)[1]
            if current_elixir < self.FRONTLINE_SUPPORT_MIN_ELIXIR:
                return False
            return self._push_candidate_allowed(
                action, push_lane, require_frontline=True
            )

        if intent.startswith("start_push_"):
            push_lane = intent.split("_", 2)[2]
            if current_elixir < self.START_PUSH_MIN_ELIXIR:
                return False
            return self._push_candidate_allowed(action, push_lane)

        if intent == "cycle_safe":
            if current_elixir < self.CYCLE_SAFE_MIN_ELIXIR:
                return False
            if self._is_spell_action(action):
                return False
            if self._is_tank_action(action) or self._is_wincon_action(action):
                return False
            if self._is_defensive_anchor_action(action):
                return False
            if (
                self.tactical_context is not None
                and self.tactical_context.phase == "opening"
                and not self._has_any_ally_frontline()
                and self._frontline_card_in_hand()
                and self._is_backline_support_action(action)
            ):
                return False
            return self._is_cycle_action(action) and 9 <= action.tile_y <= 15

        return True

    def _spell_candidate_allowed(self, action):
        if not self._is_spell_action(action):
            return False

        nearby = self._enemy_units_near_action(action)
        if not nearby:
            return False

        lane = self._action_lane(action)
        tile_y = getattr(action, "tile_y", -1)
        total_spell_value = self._enemy_spell_value_sum(nearby)
        total_threat = self._enemy_threat_value_sum(nearby)
        weak_count = sum(
            1
            for det in nearby
            if any(keyword in det.unit.name for keyword in self.WEAK_SWARM_KEYWORDS)
        )
        support_count = sum(
            1
            for det in nearby
            if get_card_role(det.unit.name).is_backline_support
        )
        high_priority_fireball_targets = sum(
            1 for det in nearby if det.unit.name in self.HIGH_PRIORITY_FIREBALL_TARGETS
        )
        air_count = sum(
            1 for det in nearby if get_card_role(det.unit.name).is_air_unit
        )
        if self._targets_are_low_value_cleanup(nearby, tile_y):
            return False
        if self._late_spell_cleanup_penalty(action, nearby) >= 2.0:
            return False
        if (
            action.CARD.name == "arrows"
            and len(nearby) == 1
            and (
                not get_card_role(nearby[0].unit.name).is_air_unit
                or get_card_role(nearby[0].unit.name).is_frontline
                or get_card_role(nearby[0].unit.name).is_tank
                or get_card_role(nearby[0].unit.name).is_mini_tank
            )
        ):
            return False

        crisis_side = self._get_crisis_side()
        if crisis_side is not None:
            if lane not in {crisis_side, "center"}:
                return False
            if action.CARD.name == "arrows":
                return (
                    weak_count >= 3
                    or air_count >= 2
                    or support_count >= 1
                    or total_threat >= 2.2
                )
            return (
                weak_count >= 3
                or support_count >= 1
                or air_count >= 2
                or len(nearby) >= 3
                or total_threat >= 2.5
            )

        if self.current_intent.startswith("defend_"):
            defend_lane = self.current_intent.split("_", 1)[1]
            if lane not in {defend_lane, "center"}:
                return False
            if action.CARD.name == "arrows":
                return (
                    weak_count >= 3
                    or air_count >= 2
                    or support_count >= 1 and len(nearby) >= 2
                    or total_threat >= 2.3
                )
            return (
                weak_count >= 3
                or air_count >= 2
                or support_count >= 1
                or (
                    tile_y <= 13
                    and len(nearby) >= 2
                    and self._lane_threat_score(defend_lane) >= 2.0
                )
                or total_spell_value >= 2.5
            )

        if self.current_intent.startswith(
            ("start_push_", "support_push_", "frontline_")
        ):
            push_lane = self.current_intent.rsplit("_", 1)[-1]
            if lane not in {push_lane, "center"}:
                return False
            if action.CARD.name == "arrows":
                return (
                    weak_count >= 3
                    or (tile_y >= 19 and weak_count >= 2)
                    or air_count >= 2
                    or support_count >= 1 and len(nearby) >= 2
                    or total_spell_value >= 2.4
                )
            if action.CARD.name == "fireball":
                return (
                    support_count >= 1 and len(nearby) >= 2
                ) or (
                    tile_y >= 19 and len(nearby) >= 2 and total_spell_value >= 3.0
                ) or high_priority_fireball_targets >= 1 or total_spell_value >= 3.3
            return len(nearby) >= 2 and total_spell_value >= 2.0

        return False

    def _defense_candidate_allowed(self, action, defend_lane):
        if self._is_spell_action(action):
            return self._spell_candidate_allowed(action)

        action_lane = self._action_lane(action)
        is_anchor = self._is_defensive_anchor_action(action)
        if action_lane != defend_lane and not (
            is_anchor and action_lane == "center"
        ):
            return False
        if getattr(action, "tile_y", 99) > 13:
            return False
        if self._is_wincon_action(action):
            return False
        return (
            self._is_defensive_anchor_action(action)
            or self._is_tank_action(action)
            or self._is_support_action(action)
        )

    def _push_candidate_allowed(self, action, push_lane, require_frontline=False):
        if self._is_spell_action(action):
            return self._spell_candidate_allowed(action)

        if self._action_lane(action) != push_lane:
            return False

        tile_y = getattr(action, "tile_y", -1)
        stage = self._lane_push_stage(push_lane)
        push_min_y, push_max_y = self._push_tile_bounds(push_lane, "push")
        frontline_min_y, frontline_max_y = self._push_tile_bounds(push_lane, "frontline")
        support_min_y, support_max_y = self._push_tile_bounds(push_lane, "support")
        cycle_min_y, cycle_max_y = self._push_tile_bounds(push_lane, "cycle")
        if require_frontline:
            return self._is_frontline_setup_action(action) and frontline_min_y <= tile_y <= frontline_max_y

        if stage == "support_only":
            if self._is_frontline_setup_action(action):
                return frontline_min_y <= tile_y <= frontline_max_y
            return False

        if stage == "frontline_support":
            if self._is_spell_action(action):
                return self._spell_candidate_allowed(action)
            if self._is_backline_support_action(action):
                return False
            if self._is_wincon_action(action):
                return max(14, frontline_min_y) <= tile_y <= frontline_max_y
            return self._is_cycle_action(action) and max(11, cycle_min_y) <= tile_y <= cycle_max_y

        if self._is_wincon_action(action) or self._is_frontline_action(action):
            return push_min_y <= tile_y <= push_max_y
        if self._is_backline_support_action(action):
            return stage == "frontline_only" and support_min_y <= tile_y <= support_max_y
        return self._is_cycle_action(action) and cycle_min_y <= tile_y <= cycle_max_y

    def _support_push_candidate_allowed(self, action, push_lane):
        if self._is_spell_action(action):
            return self._spell_candidate_allowed(action)

        if self._action_lane(action) != push_lane:
            return False

        tile_y = getattr(action, "tile_y", -1)
        stage = self._lane_push_stage(push_lane)
        frontline_min_y, frontline_max_y = self._push_tile_bounds(push_lane, "frontline")
        support_min_y, support_max_y = self._push_tile_bounds(push_lane, "support")
        if stage == "support_only":
            if self._is_frontline_setup_action(action):
                return frontline_min_y <= tile_y <= frontline_max_y
            return False
        if stage == "frontline_support":
            if self._is_backline_support_action(action):
                return False
            if self._is_spell_action(action):
                return self._spell_candidate_allowed(action)
            return self._is_frontline_setup_action(action) and max(12, frontline_min_y) <= tile_y <= frontline_max_y
        if self._is_backline_support_action(action):
            return support_min_y <= tile_y <= support_max_y
        if self._is_frontline_setup_action(action):
            return max(12, frontline_min_y) <= tile_y <= frontline_max_y
        return False

    def _spell_has_value(self, action, score):
        is_spell = self._is_spell_action(action)
        if not is_spell:
            return True

        if not self._spell_candidate_allowed(action):
            return False

        primary = self._primary_score(score)
        strategic_value = self._spell_strategic_value(action, score)
        min_value = self.SPELL_VALUE_BY_COST.get(action.CARD.cost, action.CARD.cost)
        return max(primary, strategic_value) >= min_value

    def _crisis_counter_adjustment(self, action):
        crisis_side = self._get_crisis_side()
        if crisis_side is None:
            return 0.0

        lane = self._action_lane(action)
        if lane not in {crisis_side, "center"}:
            return -0.4 if not self._is_spell_action(action) else 0.0

        threat = self._get_primary_crisis_threat(crisis_side)
        if threat is None:
            return 0.0

        adjustment = 0.0
        is_building = self._is_building_action(action)
        is_frontline = self._is_frontline_action(action)
        is_support = self._is_backline_support_action(action)
        is_anchor = self._is_defensive_anchor_action(action)
        targets_air = self._targets_air_action(action)
        is_spell = self._is_spell_action(action)

        response = self.THREAT_RESPONSE_MATRIX.get(threat, {})
        if response.get("prefer_building") and is_building:
            adjustment += response["prefer_building"]
        if response.get("prefer_anchor") and is_anchor:
            adjustment += response["prefer_anchor"]
        if response.get("prefer_frontline") and is_frontline:
            adjustment += response["prefer_frontline"]
        if response.get("prefer_support") and is_support:
            adjustment += response["prefer_support"]
        if response.get("prefer_anti_air_support") and is_support and targets_air:
            adjustment += response["prefer_anti_air_support"]
        if response.get("prefer_anti_air_spell") and is_spell and targets_air:
            adjustment += response["prefer_anti_air_spell"]
        if response.get("punish_no_air") and not targets_air and not is_spell:
            adjustment -= response["punish_no_air"]

        return adjustment

    def _repeat_penalty(self, action):
        if getattr(action, "tile_x", -1) < 0:
            return 0.0

        matching = 0
        for previous_action in list(self.recent_actions)[-3:]:
            same_card = previous_action.CARD.name == action.CARD.name
            near_same_tile = (
                abs(previous_action.tile_x - action.tile_x) <= 1
                and abs(previous_action.tile_y - action.tile_y) <= 1
            )
            if same_card and near_same_tile:
                matching += 1

        if matching >= 2:
            return 1.0
        if matching == 1:
            return 0.35
        return 0.0

    def _spell_score_adjustment(self, action, score_value):
        if not self._is_spell_action(action):
            return score_value

        adjusted = float(score_value)
        strategic_value = self._spell_strategic_value(action, (score_value,))
        adjusted = max(adjusted, strategic_value)

        if self.current_intent.startswith("tower_finish_"):
            finish_lane = self.current_intent.rsplit("_", 1)[-1]
            if self._is_tower_finish_target(action, finish_lane):
                adjusted += 4.0
            else:
                adjusted = max(0.0, adjusted - 4.0)
        elif self.current_intent.startswith("defend_"):
            defend_lane = self.current_intent.split("_", 1)[1]
            lane = self._action_lane(action)
            if lane == defend_lane:
                adjusted += 0.35
            elif lane == "center":
                adjusted += 0.1

        elif self.current_intent.startswith(("start_push_", "support_push_", "frontline_")):
            push_lane = self.current_intent.rsplit("_", 1)[-1]
            lane = self._action_lane(action)
            if lane == push_lane:
                adjusted += 0.15
            if action.CARD.name == "arrows":
                adjusted += 0.1
            elif action.CARD.name == "fireball":
                adjusted += 0.2

        return adjusted

    def _defense_score_adjustment(self, action, score_value):
        if not self.current_intent.startswith("defend_"):
            return score_value

        adjusted = float(score_value)
        defend_lane = self.current_intent.split("_", 1)[1]
        primary_threat = self._get_primary_lane_threat(defend_lane)
        lane = self._action_lane(action)
        tile_y = getattr(action, "tile_y", -1)

        if self._is_spell_action(action):
            if lane == defend_lane:
                adjusted += 0.15
            return adjusted

        if self._is_defensive_anchor_action(action):
            adjusted += 0.8
        elif self._is_tank_action(action):
            adjusted += 0.55
        elif self._is_support_action(action):
            adjusted += 0.3

        if lane in {defend_lane, "center"} and 8 <= tile_y <= 12:
            adjusted += 0.3
        if lane == "center" and self._is_defensive_anchor_action(action):
            adjusted += 0.3
        if tile_y < 7 and not self._is_defensive_anchor_action(action):
            adjusted -= 0.25

        if primary_threat is not None:
            threat_role = get_card_role(primary_threat.unit.name)
            threat_tile_y = float(primary_threat.position.tile_y)
            preferred_reactive_band = 11 if threat_tile_y <= 11 else 9
            if tile_y >= preferred_reactive_band:
                adjusted += 0.25

            if threat_role.is_air_unit:
                if self._targets_air_action(action):
                    adjusted += 0.8
                else:
                    adjusted -= 1.1

            if primary_threat.unit.name in {"minipekka", "prince", "pekka"}:
                if self._is_defensive_anchor_action(action):
                    adjusted += 0.75
                elif self._is_tank_action(action):
                    adjusted += 0.55
                elif self._is_support_action(action):
                    adjusted -= 0.25

            if primary_threat.unit.name in {"hog_rider", "ram_rider", "battle_ram"}:
                if self._is_defensive_anchor_action(action):
                    adjusted += 0.95
                elif self._is_tank_action(action):
                    adjusted += 0.35

            if threat_role.is_backline_support and self._is_support_action(action):
                adjusted += 0.15

        if lane != defend_lane and lane != "center":
            adjusted -= 0.8

        return adjusted

    def _push_score_adjustment(self, action, score_value):
        adjusted = float(score_value)
        lane = self._action_lane(action)
        push_lane = (
            self.current_intent.rsplit("_", 1)[-1]
            if self.current_intent.startswith(("start_push_", "support_push_", "frontline_"))
            else None
        )
        stage = (
            self._lane_push_stage(push_lane)
            if push_lane in {"left", "right"}
            else None
        )
        opening_hold = self._should_hold_for_frontline_setup()
        has_any_frontline = self._has_any_ally_frontline()
        convertible_lane = self._convertible_support_lane()
        best_frontline_name = self._best_frontline_card_in_hand()
        active_push_lane = self._active_push_lane()

        if self.current_intent.startswith("start_push_"):
            if self._is_wincon_action(action):
                adjusted = max(adjusted, 1.85)
            elif self._is_melee_frontline_action(action):
                adjusted = max(adjusted, 1.35)
            elif self._is_backline_support_action(action):
                adjusted = max(0.0, adjusted - 0.65)
            if opening_hold and self._giant_in_hand():
                if self._action_card_name(action) == "giant":
                    adjusted += 1.4
                elif self._is_backline_support_action(action) and not has_any_frontline:
                    adjusted = max(0.0, adjusted - 1.35)
            if self._should_hold_for_stronger_combo():
                if self._action_card_name(action) == "giant":
                    adjusted += 1.1
                elif self._is_backline_support_action(action) and not has_any_frontline:
                    adjusted = max(0.0, adjusted - 1.4)
            if stage == "support_only" and self._is_frontline_setup_action(action):
                adjusted += 0.85
            if stage == "empty" and self._is_air_support_action(action):
                adjusted = max(0.0, adjusted - 0.9)
            if stage == "empty" and self._is_backline_support_action(action) and self._frontline_card_in_hand():
                adjusted = max(0.0, adjusted - 1.0)
            if self._is_heavy_non_wincon_action(action) and not self._is_wincon_action(action):
                adjusted = max(0.0, adjusted - 0.85)
            if lane == convertible_lane:
                if self._is_frontline_setup_action(action):
                    adjusted += 1.0
                    if self._action_card_name(action) == best_frontline_name:
                        adjusted += 0.7
                    if self._action_card_name(action) == "giant":
                        adjusted += 0.9
                elif self._is_backline_support_action(action):
                    adjusted = max(0.0, adjusted - 1.3)
                elif self._is_spell_action(action):
                    adjusted = max(0.0, adjusted - 0.8)

        elif self.current_intent.startswith("support_push_"):
            if self._is_backline_support_action(action):
                adjusted = max(adjusted, 1.35)
            elif self._is_melee_frontline_action(action):
                adjusted = max(adjusted, 1.0)
            if stage == "support_only" and self._is_frontline_setup_action(action):
                adjusted += 0.95
            if opening_hold and self._is_backline_support_action(action) and not has_any_frontline:
                adjusted = max(0.0, adjusted - 1.4)
            if stage == "frontline_support" and self._is_backline_support_action(action):
                adjusted = max(0.0, adjusted - 1.0)
            if lane == convertible_lane:
                if self._is_frontline_setup_action(action):
                    adjusted += 1.2
                    if self._action_card_name(action) == best_frontline_name:
                        adjusted += 0.8
                    if self._action_card_name(action) == "giant":
                        adjusted += 1.0
                elif self._is_backline_support_action(action):
                    adjusted = max(0.0, adjusted - 1.5)
                elif self._is_spell_action(action):
                    adjusted = max(0.0, adjusted - 1.0)

        elif self.current_intent.startswith("frontline_"):
            if self._is_frontline_setup_action(action):
                adjusted = max(adjusted, 2.0)
                if opening_hold and self._giant_in_hand() and self._action_card_name(action) == "giant":
                    adjusted += 0.9
                if self._action_card_name(action) in {"knight", "minipekka"}:
                    adjusted += 0.4
                if lane == convertible_lane:
                    adjusted += 1.0
                    if self._action_card_name(action) == best_frontline_name:
                        adjusted += 0.9
                    if self._action_card_name(action) == "giant":
                        adjusted += 1.2
            elif self._is_backline_support_action(action):
                adjusted = max(0.0, adjusted - 1.2)
                if lane == convertible_lane:
                    adjusted = max(0.0, adjusted - 1.0)
            elif self._is_spell_action(action) and lane == convertible_lane:
                adjusted = max(0.0, adjusted - 1.0)

        elif self.current_intent == "cycle_safe" and self._is_cycle_action(action):
            adjusted = max(adjusted, 0.8)
            if opening_hold and self._is_backline_support_action(action):
                adjusted = max(0.0, adjusted - 1.2)

        if (
            active_push_lane in {"left", "right"}
            and lane in {"left", "right"}
            and lane != active_push_lane
            and self.current_intent.startswith(("start_push_", "support_push_", "frontline_"))
        ):
            if self._is_backline_support_action(action):
                adjusted = max(0.0, adjusted - 1.4)
            elif self._is_spell_action(action):
                adjusted = max(0.0, adjusted - 0.9)
            elif self._is_frontline_setup_action(action):
                adjusted = max(0.0, adjusted - 0.7)

        return adjusted

    def _adjust_action_score(self, action, score):
        score = list(score if isinstance(score, (list, tuple)) else [score])
        if not score:
            score = [0.0]

        if isinstance(action, WaitAction):
            return tuple(score)

        if not self._spell_has_value(action, score):
            score[0] = 0.0
            return tuple(score)

        repeat_penalty = self._repeat_penalty(action)
        if repeat_penalty > 0:
            score[0] = max(0.0, float(score[0]) - repeat_penalty)

        support_face_penalty = self._support_face_penalty(action)
        if support_face_penalty > 0:
            score[0] = max(0.0, float(score[0]) - support_face_penalty)

        spell_misplay_penalty = self._spell_misplay_penalty(action)
        if spell_misplay_penalty > 0:
            score[0] = max(0.0, float(score[0]) - spell_misplay_penalty)

        crisis_side = self._get_crisis_side()
        is_spell = self._is_spell_action(action)
        if crisis_side is not None:
            lane = self._action_lane(action)
            if lane == crisis_side and action.tile_y <= 12:
                score[0] = float(score[0]) + 0.75
            elif lane != crisis_side and not is_spell:
                score[0] = max(0.0, float(score[0]) - 0.5)
            score[0] = float(score[0]) + self._crisis_counter_adjustment(action)

        if not self._intent_allows_action(action):
            score[0] = 0.0
            return tuple(score)

        score[0] = self._spell_score_adjustment(action, score[0])
        score[0] = self._defense_score_adjustment(action, score[0])
        score[0] = self._push_score_adjustment(action, score[0])

        planned_lane = self._plan_lane()
        action_lane = self._action_lane(action)
        if (
            planned_lane in {"left", "right"}
            and action_lane in {"left", "right"}
            and self.current_intent.startswith(("start_push_", "support_push_", "frontline_"))
        ):
            if action_lane == planned_lane:
                score[0] = float(score[0]) + 0.35
            else:
                score[0] = max(0.0, float(score[0]) - 0.45)

        score[0] = max(0.0, float(score[0]) + self._push_builder_adjustment(action))
        score[0] = max(
            0.0,
            float(score[0]) - self._melee_vs_enemy_support_penalty(action),
        )
        score[0] = max(
            0.0,
            float(score[0]) + self._support_follow_distance_adjustment(action),
        )
        score[0] = max(
            0.0,
            float(score[0]) + self._frontline_followup_adjustment(action),
        )
        score[0] = max(
            0.0,
            float(score[0]) + self._frontline_conversion_position_adjustment(action),
        )
        score[0] = max(0.0, float(score[0]) + self._spatial_adjustment(action))

        return tuple(score)

    def step(self):
        step_started_at = time.time()
        self.step_idx += 1
        if not self._handle_play_pause_in_step():
            return
        old_screen = self.state.screen if self.state else None
        self.set_state()
        self._evaluate_pending_action_outcomes()
        new_screen = self.state.screen
        if new_screen != old_screen:
            logger.info(f"New screen state: {new_screen}")

        if new_screen == Screens.UNKNOWN:
            if not self._screen_cooldown_active():
                self._log_and_wait("Unknown screen", 2)
                self._schedule_screen_cooldown(2)
            self._log_pipeline_health(time.time() - step_started_at)
            return

        if new_screen == Screens.END_OF_GAME:
            if not self.end_of_game_clicked:
                if not self._screen_cooldown_active():
                    self.emulator.click(*self.state.screen.click_xy)
                    self.end_of_game_clicked = True
                    self._log_and_wait("Clicked END_OF_GAME screen", 2)
                    self._schedule_screen_cooldown(2)
            self._log_pipeline_health(time.time() - step_started_at)
            return
        self.end_of_game_clicked = False

        if new_screen == Screens.BYPASS_END_OF_GAME:
            if not self.bypass_end_of_game_clicked:
                if not self._screen_cooldown_active():
                    self.emulator.click(*self.state.screen.click_xy)
                    self.bypass_end_of_game_clicked = True
                    self._log_and_wait("Clicked BYPASS_END_OF_GAME screen", 2)
                    self._schedule_screen_cooldown(2)
            self._log_pipeline_health(time.time() - step_started_at)
            return
        self.bypass_end_of_game_clicked = False

        if self.auto_start and new_screen == Screens.LOBBY:
            if not self._screen_cooldown_active():
                self.emulator.click(*self.state.screen.click_xy)
                self._log_and_wait("Starting game", 2)
                self._schedule_screen_cooldown(2)
            self._log_pipeline_health(time.time() - step_started_at)
            return

        self._handle_game_step()
        self._log_pipeline_health(time.time() - step_started_at)

    def _handle_game_step(self):
        actions = self.get_actions()
        self.current_intent = self._choose_intent()
        self._refresh_plan(self.current_intent)
        action_scores = []
        for action in actions:
            if isinstance(action, WaitAction):
                score = self._score_wait_action()
            else:
                score = self._normalize_score(action.calculate_score(self.state))
            action_scores.append(self._adjust_action_score(action, score))
        self._maybe_log_dataset(actions, action_scores)

        if self.collect_only:
            if not self._action_cooldown_active():
                self._log_and_wait(
                    "Collect-only mode active", self.play_action_delay
                )
                self._schedule_action_cooldown(self.play_action_delay)
            return

        if not actions:
            if not self._action_cooldown_active():
                self._log_and_wait(
                    "No actions available", self.play_action_delay
                )
                self._schedule_action_cooldown(self.play_action_delay)
            return

        best_action = None
        best_score = (0,)

        if self.policy_mode == "model" and self.model_policy.available:
            best_action, model_score, _ = self.model_policy.choose_action(
                self.state, actions, action_scores
            )
            if best_action is not None:
                best_score = (model_score,)

        if best_action is None:
            scored_actions = list(zip(actions, action_scores))
            random.shuffle(scored_actions)
            for action, score in scored_actions:
                if score > best_score:
                    best_action = action
                    best_score = score

        if best_action is None or best_score[0] == 0:
            if not self._action_cooldown_active():
                self._log_and_wait(
                    "No good actions available", self.play_action_delay
                )
                self._schedule_action_cooldown(self.play_action_delay)
            return

        bot_action_json_path = self.data_logger.record_bot_action(
            best_action,
            self.policy_mode,
            best_score[0],
        )
        if isinstance(best_action, WaitAction):
            if not self._action_cooldown_active():
                self._log_and_wait(
                    f"Waiting with score {best_score} in phase {self.tactical_context.phase if self.tactical_context else 'unknown'} intent {self.current_intent}",
                    self.play_action_delay,
                )
                self._schedule_action_cooldown(self.play_action_delay)
            return
        if self._action_cooldown_active():
            return
        self.recent_actions.append(best_action)
        best_lane = self._action_lane(best_action)
        if (
            self.current_intent.startswith(("start_push_", "support_push_", "frontline_"))
            and best_lane in {"left", "right"}
        ):
            self.last_push_lane = best_lane
        if bot_action_json_path:
            self.pending_action_outcomes.append(
                self._make_pending_action_outcome(
                    bot_action_json_path, best_action
                )
            )
        self.play_action(best_action)
        self._log_and_wait(
            f"Playing {best_action} with score {best_score} in phase {self.tactical_context.phase if self.tactical_context else 'unknown'} intent {self.current_intent}",
            self.play_action_delay,
        )
        self._schedule_action_cooldown(self.play_action_delay)

    def run(self):
        try:
            while self.should_run:
                if not pause_event.is_set():
                    time.sleep(0.1)
                    continue

                self.step()
            logger.info("Thanks for using CRBAB, see you next time!")
        except KeyboardInterrupt:
            logger.info("Thanks for using CRBAB, see you next time!")

    def stop(self):
        self.should_run = False
