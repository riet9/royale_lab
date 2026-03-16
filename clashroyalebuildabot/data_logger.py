import json
import os
import time

from loguru import logger

from clashroyalebuildabot.click_recorder import ClickRecorder
from clashroyalebuildabot.constants import DEBUG_DIR
from clashroyalebuildabot.policy import build_scenario_tags
from clashroyalebuildabot.utils.serialization import serialize_action
from clashroyalebuildabot.utils.serialization import sanitize_json_value
from clashroyalebuildabot.utils.serialization import serialize_state


class DataLogger:
    def __init__(self, config):
        dataset_config = config.get("dataset", {})
        self.enabled = dataset_config.get("enabled", False)
        self.collect_only = dataset_config.get("collect_only", False)
        self.auto_label_actions = dataset_config.get(
            "auto_label_actions", True
        )
        self.click_capture_enabled = dataset_config.get(
            "click_capture_enabled", False
        )
        self.click_capture_window_keywords = dataset_config.get(
            "click_capture_window_keywords", ["ldplayer", "clash royale"]
        )
        self.click_capture_game_bounds = dataset_config.get(
            "click_capture_game_bounds"
        )
        self.click_capture_generate_labels = dataset_config.get(
            "click_capture_generate_labels", False
        )
        self.click_label_confidence_threshold = dataset_config.get(
            "click_label_confidence_threshold", 0.85
        )
        self.click_label_low_confidence_threshold = dataset_config.get(
            "click_label_low_confidence_threshold", 0.6
        )
        self.save_interval_sec = dataset_config.get("save_interval_sec", 0.75)
        self.save_only_ingame = dataset_config.get("save_only_ingame", True)
        self.save_screenshots = dataset_config.get("save_screenshots", True)
        self.auto_label_confidence_threshold = dataset_config.get(
            "auto_label_confidence_threshold", 0.7
        )
        self.filter_uninteresting_frames = dataset_config.get(
            "filter_uninteresting_frames", True
        )
        self.dedupe_frames = dataset_config.get("dedupe_frames", True)
        self.output_dir = os.path.join(
            DEBUG_DIR, dataset_config.get("output_dir", "dataset")
        )
        self.raw_dir = os.path.join(self.output_dir, "raw")
        self.curated_dir = os.path.join(self.output_dir, "curated")
        self.last_saved_at = 0.0
        self.frame_idx = 0
        self.session_dir = None
        self.action_events_path = None
        self.previous_snapshot = None
        self.last_saved_signature = None
        self.latest_json_path = None
        self.latest_frame_open_for_bot_action = False
        self.click_recorder = ClickRecorder(
            enabled=self.click_capture_enabled,
            window_keywords=self.click_capture_window_keywords,
            game_bounds=self.click_capture_game_bounds,
        )

        if not self.enabled:
            return

        session_name = time.strftime("session_%Y%m%d_%H%M%S")
        os.makedirs(self.raw_dir, exist_ok=True)
        os.makedirs(self.curated_dir, exist_ok=True)
        self.session_dir = os.path.join(self.raw_dir, session_name)
        os.makedirs(self.session_dir, exist_ok=True)
        self.action_events_path = os.path.join(
            self.session_dir, "action_events.jsonl"
        )
        logger.info(f"Dataset logging enabled: {self.session_dir}")

    def _append_action_events(self):
        if not self.click_capture_enabled or self.action_events_path is None:
            return

        events = self.click_recorder.drain_action_events()
        if not events:
            return

        with open(self.action_events_path, "a", encoding="utf-8") as file:
            for event in events:
                file.write(
                    json.dumps(sanitize_json_value(event), ensure_ascii=False) + "\n"
                )

    @staticmethod
    def _same_unit_detection(lhs, rhs):
        if lhs.unit.name != rhs.unit.name:
            return False
        return (
            abs(lhs.position.tile_x - rhs.position.tile_x) <= 1
            and abs(lhs.position.tile_y - rhs.position.tile_y) <= 1
        )

    @classmethod
    def _find_new_allies(cls, previous_state, current_state):
        previous_allies = list(previous_state.allies)
        new_allies = []
        for current_ally in current_state.allies:
            match_idx = next(
                (
                    idx
                    for idx, previous_ally in enumerate(previous_allies)
                    if cls._same_unit_detection(current_ally, previous_ally)
                ),
                None,
            )
            if match_idx is None:
                new_allies.append(current_ally)
                continue
            previous_allies.pop(match_idx)
        return new_allies

    @staticmethod
    def _infer_played_slot(previous_state, current_state):
        changed_slots = []
        for slot in previous_state.ready:
            previous_card = previous_state.cards[slot + 1].name
            current_card = current_state.cards[slot + 1].name
            if previous_card != current_card:
                changed_slots.append(slot)

        if len(changed_slots) == 1:
            return changed_slots[0]
        return None

    @staticmethod
    def _tile_distance(action, unit_detection):
        return abs(action.tile_x - unit_detection.position.tile_x) + abs(
            action.tile_y - unit_detection.position.tile_y
        )

    def _infer_chosen_action(self, previous_snapshot, current_state):
        if not self.auto_label_actions:
            return None, 0.0

        previous_state = previous_snapshot["state"]
        previous_actions = previous_snapshot["actions"]
        if (
            not previous_state.screen
            or previous_state.screen.name != "in_game"
            or not current_state.screen
            or current_state.screen.name != "in_game"
        ):
            return None, 0.0

        played_slot = self._infer_played_slot(previous_state, current_state)
        if played_slot is None:
            return None, 0.0

        slot_actions = [
            action for action in previous_actions if action.index == played_slot
        ]
        if not slot_actions:
            return None, 0.0

        card_units = {unit.name for unit in slot_actions[0].CARD.units}
        if not card_units:
            best_action = max(
                slot_actions, key=lambda action: self._primary_score(action.calculate_score(previous_state)) if hasattr(action, "calculate_score") else 0
            )
            return serialize_action(best_action), 0.35

        new_allies = self._find_new_allies(previous_state, current_state)
        matching_allies = [
            ally for ally in new_allies if ally.unit.name in card_units
        ]
        if not matching_allies:
            return None, 0.0

        best_action = min(
            slot_actions,
            key=lambda action: min(
                self._tile_distance(action, ally) for ally in matching_allies
            ),
        )
        best_distance = min(
            self._tile_distance(best_action, ally) for ally in matching_allies
        )
        confidence = max(0.1, 1.0 - (best_distance / 8.0))
        if len(matching_allies) > 1:
            confidence = min(1.0, confidence + 0.1)
        return serialize_action(best_action), confidence

    @staticmethod
    def _update_record(json_path, chosen_action, confidence, confidence_threshold):
        with open(json_path, encoding="utf-8") as file:
            record = json.load(file)

        record["auto_chosen_action"] = chosen_action
        record["auto_label_confidence"] = confidence
        if record.get("label_status") in {None, "unlabeled"}:
            if chosen_action is None:
                record["label_status"] = "unlabeled"
            elif confidence >= confidence_threshold:
                record["label_status"] = "auto_labeled"
            else:
                record["label_status"] = "auto_low_confidence"
        record = sanitize_json_value(record)

        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)

    @staticmethod
    def _update_record_with_click_label(
        json_path,
        chosen_action,
        confidence,
        confidence_threshold,
        low_confidence_threshold,
    ):
        with open(json_path, encoding="utf-8") as file:
            record = json.load(file)

        record["click_chosen_action"] = chosen_action
        record["click_label_confidence"] = confidence
        if record.get("label_status") in {None, "unlabeled"}:
            if confidence >= confidence_threshold:
                record["label_status"] = "click_labeled"
            elif confidence >= low_confidence_threshold:
                record["label_status"] = "click_low_confidence"
        record = sanitize_json_value(record)

        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)

    @staticmethod
    def _primary_score(score):
        if isinstance(score, (list, tuple)) and score:
            return score[0]
        if isinstance(score, (int, float)):
            return score
        return 0

    @staticmethod
    def _unit_signature(units):
        return tuple(
            sorted(
                (
                    det.unit.name,
                    det.position.tile_x // 2,
                    det.position.tile_y // 2,
                )
                for det in units
            )
        )

    def _state_signature(self, state, action_scores):
        hand = tuple(card.name for card in state.cards[1:])
        ready = tuple(int(idx) for idx in state.ready)
        best_score = max(
            (self._primary_score(score) for score in action_scores),
            default=0,
        )
        return (
            state.screen.name if state.screen else None,
            hand,
            ready,
            round(float(state.numbers.elixir.number)),
            round(best_score, 2),
            self._unit_signature(state.allies),
            self._unit_signature(state.enemies),
        )

    @staticmethod
    def _has_real_hand(state):
        return any(card.name != "blank" for card in state.cards[1:])

    @staticmethod
    def _has_board_pressure(state):
        return bool(state.allies or state.enemies)

    def _has_positive_action(self, action_scores):
        return any(self._primary_score(score) > 0 for score in action_scores)

    def _should_log_frame(self, state, actions, action_scores):
        if not actions:
            return self.click_recorder.has_recent_activity()

        if not self._has_real_hand(state):
            return False

        if self.click_recorder.has_recent_activity():
            return True

        if not self.filter_uninteresting_frames:
            return True

        has_board_pressure = self._has_board_pressure(state)
        has_positive_action = self._has_positive_action(action_scores)
        enough_elixir = float(state.numbers.elixir.number) >= 3
        has_multiple_ready_cards = len(state.ready) >= 2

        if not has_board_pressure and not has_positive_action:
            return False

        if not has_board_pressure and not enough_elixir:
            return False

        if not has_board_pressure and not has_multiple_ready_cards:
            return False

        return True

    def maybe_log(self, screenshot, state, actions, action_scores):
        if not self.enabled:
            return False

        self.latest_frame_open_for_bot_action = False
        self._append_action_events()

        if self.save_only_ingame and (
            not state.screen or state.screen.name != "in_game"
        ):
            return False

        if not self._should_log_frame(state, actions, action_scores):
            return False

        state_signature = self._state_signature(state, action_scores)
        if self.dedupe_frames and state_signature == self.last_saved_signature:
            return False

        now = time.time()
        active_interval = (
            min(self.save_interval_sec, 0.2)
            if self.click_recorder.has_recent_activity()
            else self.save_interval_sec
        )
        if now - self.last_saved_at < active_interval:
            return False

        self.last_saved_at = now
        self.frame_idx += 1
        frame_name = f"frame_{self.frame_idx:06d}"
        image_path = None
        if self.save_screenshots:
            image_path = os.path.join(self.session_dir, f"{frame_name}.png")
            screenshot.save(image_path)

        record = {
            "frame_id": self.frame_idx,
            "timestamp": now,
            "image_path": image_path,
            "state": serialize_state(state),
            "scenario_tags": build_scenario_tags(state),
            "candidate_actions": [
                serialize_action(action, score)
                for action, score in zip(actions, action_scores)
            ],
            "chosen_action": None,
            "auto_chosen_action": None,
            "auto_label_confidence": 0.0,
            "click_chosen_action": None,
            "click_label_confidence": 0.0,
            "click_selected_card": self.click_recorder.snapshot_selected_card(),
            "bot_chosen_action": None,
            "bot_policy_mode": None,
            "bot_decision_score": None,
            "label_status": "unlabeled",
        }
        record = sanitize_json_value(record)
        json_path = os.path.join(self.session_dir, f"{frame_name}.json")
        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)
        self.latest_json_path = json_path
        self.latest_frame_open_for_bot_action = True

        if self.previous_snapshot is not None:
            chosen_action, confidence = self._infer_chosen_action(
                self.previous_snapshot, state
            )
            if chosen_action is not None:
                self._update_record(
                    self.previous_snapshot["json_path"],
                    chosen_action,
                    confidence,
                    self.auto_label_confidence_threshold,
                )
            if self.click_capture_generate_labels:
                click_action, click_confidence = self.click_recorder.consume_action(
                    self.previous_snapshot["actions"]
                )
                if click_action is not None and (
                    click_confidence >= self.click_label_low_confidence_threshold
                ):
                    self._update_record_with_click_label(
                        self.previous_snapshot["json_path"],
                        click_action,
                        click_confidence,
                        self.click_label_confidence_threshold,
                        self.click_label_low_confidence_threshold,
                    )

        self.previous_snapshot = {
            "state": state,
            "actions": list(actions),
            "json_path": json_path,
        }
        self.last_saved_signature = state_signature
        return True

    def record_bot_action(self, action, policy_mode, decision_score=None):
        if (
            not self.enabled
            or self.latest_json_path is None
            or not self.latest_frame_open_for_bot_action
        ):
            return False

        try:
            with open(self.latest_json_path, encoding="utf-8") as file:
                record = json.load(file)
        except (OSError, json.JSONDecodeError):
            return False

        record["bot_chosen_action"] = serialize_action(action)
        record["bot_policy_mode"] = policy_mode
        record["bot_decision_score"] = decision_score
        if record.get("label_status") in {None, "unlabeled"}:
            record["label_status"] = "bot_played"
        record = sanitize_json_value(record)

        with open(self.latest_json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)
        json_path = self.latest_json_path
        self.latest_frame_open_for_bot_action = False
        return json_path

    def record_bot_outcome(
        self,
        json_path,
        outcome_score,
        outcome_breakdown,
        outcome_horizon_sec,
    ):
        if not self.enabled or not json_path:
            return False

        try:
            with open(json_path, encoding="utf-8") as file:
                record = json.load(file)
        except (OSError, json.JSONDecodeError):
            return False

        record["bot_outcome_score"] = outcome_score
        record["bot_outcome_breakdown"] = sanitize_json_value(
            outcome_breakdown
        )
        record["bot_outcome_horizon_sec"] = outcome_horizon_sec
        record = sanitize_json_value(record)

        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)
        return True
