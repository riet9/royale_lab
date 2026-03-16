import json
from collections import Counter
from pathlib import Path

import numpy as np
from loguru import logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_DIR = PROJECT_ROOT / "training" / "artifacts"
DEFAULT_MODEL_WEIGHTS = DEFAULT_MODEL_DIR / "policy_baseline_weights.npz"
DEFAULT_MODEL_METADATA = DEFAULT_MODEL_DIR / "policy_baseline_metadata.json"


class ModelPolicy:
    def __init__(
        self,
        enabled=True,
        shortlist_top_k=32,
        model_weights_path=None,
        model_metadata_path=None,
    ):
        self.enabled = enabled
        self.shortlist_top_k = shortlist_top_k
        self.model_weights_path = Path(model_weights_path or DEFAULT_MODEL_WEIGHTS)
        self.model_metadata_path = Path(
            model_metadata_path or DEFAULT_MODEL_METADATA
        )
        self.available = False

        if not self.enabled:
            return

        try:
            self._load()
            self.available = True
            logger.info(
                f"Model policy enabled with shortlist_top_k={self.shortlist_top_k}"
            )
        except Exception as e:
            logger.warning(f"Model policy unavailable, using heuristic fallback: {e}")

    def _load(self):
        with open(self.model_metadata_path, encoding="utf-8") as file:
            metadata = json.load(file)

        weights_blob = np.load(self.model_weights_path)
        self.weights = weights_blob["weights"].astype(np.float32)
        self.bias = float(weights_blob["bias"][0])
        self.means = weights_blob["means"].astype(np.float32)
        self.stds = weights_blob["stds"].astype(np.float32)
        self.hash_dim = int(metadata["hash_dim"])
        self.numeric_columns = list(metadata["numeric_columns"])
        self.categorical_columns = set(metadata["categorical_columns"])

    @staticmethod
    def stable_hash(text: str) -> int:
        value = 2166136261
        for char in text:
            value ^= ord(char)
            value *= 16777619
            value &= 0xFFFFFFFF
        return value

    @staticmethod
    def lane_from_tile(tile_x):
        if tile_x <= 7:
            return "left"
        if tile_x >= 10:
            return "right"
        return "center"

    def _board_pressure(self, units):
        left = 0
        right = 0
        center = 0
        for unit in units:
            lane = self.lane_from_tile(unit.position.tile_x)
            if lane == "left":
                left += 1
            elif lane == "right":
                right += 1
            else:
                center += 1
        return left, right, center

    def _unit_count_features(self, prefix, units):
        counts = Counter(unit.unit.name for unit in units)
        features = {f"{prefix}_unit_count_total": len(units)}
        left, right, center = self._board_pressure(units)
        features[f"{prefix}_lane_left_count"] = left
        features[f"{prefix}_lane_right_count"] = right
        features[f"{prefix}_lane_center_count"] = center
        for unit_name, count in sorted(counts.items()):
            features[f"{prefix}_unit_{unit_name}_count"] = count
        return features

    def build_state_features(self, state, candidate_count_full, candidate_count_shortlist):
        cards = list(state.cards)
        hand_cards = cards[1:5]
        features = {
            "screen": state.screen.name if state.screen else None,
            "elixir": float(state.numbers.elixir.number),
            "left_enemy_princess_hp": float(state.numbers.left_enemy_princess_hp.number),
            "right_enemy_princess_hp": float(state.numbers.right_enemy_princess_hp.number),
            "left_ally_princess_hp": float(state.numbers.left_ally_princess_hp.number),
            "right_ally_princess_hp": float(state.numbers.right_ally_princess_hp.number),
            "hand_next_card": cards[0].name if len(cards) > 0 else "blank",
            "candidate_count_full": candidate_count_full,
            "candidate_count_shortlist": candidate_count_shortlist,
        }

        ready = set(state.ready)
        for idx in range(4):
            card_name = hand_cards[idx].name if idx < len(hand_cards) else "blank"
            features[f"hand_slot_{idx}_card"] = card_name
            features[f"hand_slot_{idx}_ready"] = int(idx in ready)

        features.update(self._unit_count_features("ally", state.allies))
        features.update(self._unit_count_features("enemy", state.enemies))
        return features

    def build_action_features(self, action, heuristic_score):
        tile_x = int(action.tile_x)
        tile_y = int(action.tile_y)
        features = {
            "action_card": action.CARD.name,
            "action_slot": int(action.index),
            "action_tile_x": tile_x,
            "action_tile_y": tile_y,
            "action_lane": self.lane_from_tile(tile_x),
            "action_is_backline": int(tile_y <= 5),
            "action_is_bridge": int(14 <= tile_y <= 17),
            "action_is_deep": int(tile_y >= 20),
            "action_score_0": 0.0,
            "action_score_1": 0.0,
            "action_score_2": 0.0,
        }
        if isinstance(heuristic_score, (list, tuple)):
            for idx, value in enumerate(list(heuristic_score)[:3]):
                features[f"action_score_{idx}"] = float(value)
        else:
            features["action_score_0"] = float(heuristic_score)
        return features

    def _score_sort_key(self, score):
        if score is None:
            return (float("-inf"),)
        if not isinstance(score, (list, tuple)):
            score = [score]
        normalized = []
        for value in score:
            if isinstance(value, (int, float)):
                if value == float("inf"):
                    normalized.append(10**9)
                elif value == float("-inf"):
                    normalized.append(-(10**9))
                else:
                    normalized.append(float(value))
            else:
                normalized.append(float("-inf"))
        return tuple(normalized)

    def shortlist(self, actions, heuristic_scores):
        scored_actions = list(zip(actions, heuristic_scores))
        scored_actions.sort(key=lambda item: self._score_sort_key(item[1]), reverse=True)
        return scored_actions[: self.shortlist_top_k]

    def _vectorize(self, features):
        n_features = self.hash_dim + len(self.numeric_columns)
        vector = np.zeros(n_features, dtype=np.float32)

        for idx, column in enumerate(self.numeric_columns):
            value = float(features.get(column, 0.0))
            if not np.isfinite(value):
                value = 0.0
            if idx < len(self.means) and idx < len(self.stds):
                value = (value - self.means[idx]) / self.stds[idx]
            vector[self.hash_dim + idx] = value

        for column in self.categorical_columns:
            value = features.get(column)
            if value in (None, ""):
                continue
            hash_idx = self.stable_hash(f"{column}={value}") % self.hash_dim
            vector[hash_idx] += 1.0
        return vector

    def choose_action(self, state, actions, heuristic_scores):
        if not self.available or not actions:
            return None, None, []

        shortlisted = self.shortlist(actions, heuristic_scores)
        if not shortlisted:
            return None, None, []

        state_features = self.build_state_features(
            state=state,
            candidate_count_full=len(actions),
            candidate_count_shortlist=len(shortlisted),
        )

        model_scores = []
        best_action = None
        best_score = None
        for action, heuristic_score in shortlisted:
            features = {}
            features.update(state_features)
            features.update(self.build_action_features(action, heuristic_score))
            vector = self._vectorize(features)
            score = float(vector @ self.weights + self.bias)
            model_scores.append((action, score))
            if best_score is None or score > best_score:
                best_action = action
                best_score = score

        return best_action, best_score, model_scores
