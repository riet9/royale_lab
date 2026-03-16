from copy import deepcopy
import os
import time

from loguru import logger

from clashroyalebuildabot.constants import MODELS_DIR
from clashroyalebuildabot.detectors.card_detector import CardDetector
from clashroyalebuildabot.detectors.number_detector import NumberDetector
from clashroyalebuildabot.detectors.screen_detector import ScreenDetector
from clashroyalebuildabot.detectors.unit_detector import UnitDetector
from clashroyalebuildabot.namespaces import State
from clashroyalebuildabot.namespaces.cards import Cards
from clashroyalebuildabot.namespaces.numbers import NumberDetection
from clashroyalebuildabot.namespaces.numbers import Numbers
from clashroyalebuildabot.namespaces.screens import Screens
from clashroyalebuildabot.namespaces.units import NAME2UNIT
from clashroyalebuildabot.namespaces.units import Position
from clashroyalebuildabot.namespaces.units import UnitDetection
from error_handling import WikifiedError


class Detector:
    DECK_SIZE = 8
    GHOST_TRACK_MAX_TILE_DELTA = 1
    GHOST_TRACK_MAX_BBOX_DELTA = 10
    GHOST_TRACK_TRIGGER_FRAMES = 6
    GHOST_TRACK_MAX_AVG_CONF = 0.62
    TRACK_MATCH_MAX_TILE_DELTA = 2
    TRACK_MATCH_MAX_BBOX_DELTA = 18
    TRACK_MAX_MISSED = 2
    TRACK_MIN_AGE_FOR_PERSIST = 2
    TRACK_MIN_AVG_CONF_FOR_PERSIST = 0.52
    TRACK_CLASS_SWAP_MIN_CONF = 0.72
    BUILDING_TRACK_MAX_MISSED = 4
    BUILDING_TRACK_MIN_AGE_FOR_PERSIST = 1
    BUILDING_TRACK_MIN_AVG_CONF_FOR_PERSIST = 0.38

    def __init__(self, cards):
        if len(cards) != self.DECK_SIZE:
            raise WikifiedError(
                "005", f"You must specify all {self.DECK_SIZE} of your cards"
            )

        self.cards = deepcopy(cards)

        self.card_detector = CardDetector(self.cards)
        self.number_detector = NumberDetector()
        self.unit_detector = UnitDetector(
            os.path.join(MODELS_DIR, "units_M_480x352.onnx"), self.cards
        )
        self.screen_detector = ScreenDetector()
        self.default_state = self._build_default_state()
        self._ghost_tracks = {"ally": {}, "enemy": {}}
        self._unit_tracks = {"ally": {}, "enemy": {}}
        self._next_track_id = 1

    @staticmethod
    def _build_default_numbers():
        default_number = NumberDetection((0, 0, 0, 0), 0)
        return Numbers(
            left_enemy_princess_hp=default_number,
            right_enemy_princess_hp=default_number,
            left_ally_princess_hp=default_number,
            right_ally_princess_hp=default_number,
            elixir=default_number,
        )

    def _build_default_state(self):
        return State(
            allies=[],
            enemies=[],
            numbers=self._build_default_numbers(),
            cards=tuple([Cards.BLANK] * CardDetector.HAND_SIZE),
            ready=[],
            screen=Screens.UNKNOWN,
        )

    @staticmethod
    def _bbox_close(lhs, rhs, max_delta):
        return all(abs(int(a) - int(b)) <= max_delta for a, b in zip(lhs, rhs))

    @staticmethod
    def _swarm_family(name):
        if "skeleton" in name:
            return "skeleton"
        if "goblin" in name:
            return "goblin"
        if "barbarian" in name:
            return "barbarian"
        if "minion" in name or "bat" in name:
            return "air_swarm"
        return None

    @classmethod
    def _same_family(cls, lhs_name, rhs_name):
        lhs_family = cls._swarm_family(lhs_name)
        rhs_family = cls._swarm_family(rhs_name)
        return lhs_family is not None and lhs_family == rhs_family

    @staticmethod
    def _make_detection_from_track(track):
        unit = NAME2UNIT.get(track["name"])
        if unit is None:
            return None
        position = Position(
            tuple(track["bbox"]),
            float(track["avg_conf"]),
            int(track["tile_x"]),
            int(track["tile_y"]),
        )
        return UnitDetection(unit, position)

    @classmethod
    def _track_matches_detection(cls, track, det):
        if (
            abs(det.position.tile_x - track["tile_x"]) > cls.TRACK_MATCH_MAX_TILE_DELTA
            or abs(det.position.tile_y - track["tile_y"]) > cls.TRACK_MATCH_MAX_TILE_DELTA
        ):
            return False
        return cls._bbox_close(
            det.position.bbox, track["bbox"], cls.TRACK_MATCH_MAX_BBOX_DELTA
        )

    @classmethod
    def _track_match_score(cls, track, det):
        tile_dist = abs(det.position.tile_x - track["tile_x"]) + abs(
            det.position.tile_y - track["tile_y"]
        )
        bbox_dist = sum(
            abs(int(a) - int(b)) for a, b in zip(det.position.bbox, track["bbox"])
        )
        name_penalty = 0 if det.unit.name == track["name"] else 6
        family_penalty = (
            0
            if det.unit.name == track["name"]
            or cls._same_family(det.unit.name, track["name"])
            else 10
        )
        return tile_dist * 8 + bbox_dist + max(name_penalty, family_penalty)

    def _update_track_from_detection(self, track, det):
        count = track["count"] + 1
        avg_conf = (
            track["avg_conf"] * track["count"] + float(det.position.conf)
        ) / count
        return {
            "id": track["id"],
            "name": det.unit.name,
            "tile_x": int(det.position.tile_x),
            "tile_y": int(det.position.tile_y),
            "bbox": tuple(det.position.bbox),
            "count": count,
            "avg_conf": avg_conf,
            "category": det.unit.category,
            "missed": 0,
        }

    def _build_track_from_detection(self, det):
        track = {
            "id": self._next_track_id,
            "name": det.unit.name,
            "tile_x": int(det.position.tile_x),
            "tile_y": int(det.position.tile_y),
            "bbox": tuple(det.position.bbox),
            "count": 1,
            "avg_conf": float(det.position.conf),
            "category": det.unit.category,
            "missed": 0,
        }
        self._next_track_id += 1
        return track

    def _stabilize_detections(self, dets, side):
        existing_tracks = self._unit_tracks[side]
        updated_tracks = {}
        matched_track_ids = set()
        stabilized = []

        for det in dets:
            best_track_id = None
            best_track = None
            best_score = None
            for track_id, track in existing_tracks.items():
                if track_id in matched_track_ids:
                    continue
                if not self._track_matches_detection(track, det):
                    continue
                score = self._track_match_score(track, det)
                if best_score is None or score < best_score:
                    best_score = score
                    best_track_id = track_id
                    best_track = track

            if best_track is None:
                new_track = self._build_track_from_detection(det)
                updated_tracks[new_track["id"]] = new_track
                matched_track_ids.add(new_track["id"])
                stabilized.append(det)
                continue

            matched_track_ids.add(best_track_id)
            keep_previous_label = (
                det.unit.name != best_track["name"]
                and self._same_family(det.unit.name, best_track["name"])
                and best_track["count"] >= self.TRACK_MIN_AGE_FOR_PERSIST
                and best_track["avg_conf"] >= self.TRACK_MIN_AVG_CONF_FOR_PERSIST
                and float(det.position.conf) < self.TRACK_CLASS_SWAP_MIN_CONF
            )

            if keep_previous_label:
                preserved_track = {
                    **best_track,
                    "tile_x": int(det.position.tile_x),
                    "tile_y": int(det.position.tile_y),
                    "bbox": tuple(det.position.bbox),
                    "count": best_track["count"] + 1,
                    "avg_conf": (
                        best_track["avg_conf"] * best_track["count"]
                        + float(det.position.conf)
                    )
                    / (best_track["count"] + 1),
                    "missed": 0,
                }
                updated_tracks[best_track_id] = preserved_track
                preserved_detection = self._make_detection_from_track(preserved_track)
                if preserved_detection is not None:
                    stabilized.append(preserved_detection)
                else:
                    stabilized.append(det)
                continue

            updated_track = self._update_track_from_detection(best_track, det)
            updated_tracks[best_track_id] = updated_track
            stabilized.append(det)

        for track_id, track in existing_tracks.items():
            if track_id in matched_track_ids:
                continue
            missed = track["missed"] + 1
            max_missed = (
                self.BUILDING_TRACK_MAX_MISSED
                if track["category"] == "building"
                else self.TRACK_MAX_MISSED
            )
            if missed > max_missed:
                continue
            persisted_track = {**track, "missed": missed}
            updated_tracks[track_id] = persisted_track
            if track["category"] == "building":
                should_persist = (
                    track["count"] >= self.BUILDING_TRACK_MIN_AGE_FOR_PERSIST
                    and track["avg_conf"]
                    >= self.BUILDING_TRACK_MIN_AVG_CONF_FOR_PERSIST
                )
            else:
                should_persist = (
                    track["count"] >= self.TRACK_MIN_AGE_FOR_PERSIST
                    and track["avg_conf"] >= self.TRACK_MIN_AVG_CONF_FOR_PERSIST
                )
            if should_persist:
                persisted_detection = self._make_detection_from_track(persisted_track)
                if persisted_detection is not None:
                    stabilized.append(persisted_detection)

        self._unit_tracks[side] = updated_tracks
        return stabilized

    @classmethod
    def _same_detection_track(cls, lhs, rhs):
        return (
            lhs.unit.name == rhs["name"]
            and abs(lhs.position.tile_x - rhs["tile_x"]) <= cls.GHOST_TRACK_MAX_TILE_DELTA
            and abs(lhs.position.tile_y - rhs["tile_y"]) <= cls.GHOST_TRACK_MAX_TILE_DELTA
            and cls._bbox_close(lhs.position.bbox, rhs["bbox"], cls.GHOST_TRACK_MAX_BBOX_DELTA)
        )

    def _filter_static_ghosts(self, dets, side):
        updated_tracks = {}
        filtered = []

        for det in dets:
            matched_track = None
            for track_key, track in self._ghost_tracks[side].items():
                if self._same_detection_track(det, track):
                    matched_track = (track_key, track)
                    break

            if matched_track is None:
                track_key = (
                    det.unit.name,
                    int(det.position.tile_x),
                    int(det.position.tile_y),
                )
                track = {
                    "name": det.unit.name,
                    "tile_x": int(det.position.tile_x),
                    "tile_y": int(det.position.tile_y),
                    "bbox": tuple(det.position.bbox),
                    "count": 1,
                    "avg_conf": float(det.position.conf),
                    "category": det.unit.category,
                }
            else:
                track_key, previous = matched_track
                count = previous["count"] + 1
                avg_conf = (
                    previous["avg_conf"] * previous["count"] + float(det.position.conf)
                ) / count
                track = {
                    "name": det.unit.name,
                    "tile_x": int(det.position.tile_x),
                    "tile_y": int(det.position.tile_y),
                    "bbox": tuple(det.position.bbox),
                    "count": count,
                    "avg_conf": avg_conf,
                    "category": det.unit.category,
                }

            updated_tracks[track_key] = track
            is_static_ghost = (
                track["category"] == "troop"
                and track["count"] >= self.GHOST_TRACK_TRIGGER_FRAMES
                and track["avg_conf"] <= self.GHOST_TRACK_MAX_AVG_CONF
            )
            if not is_static_ghost:
                filtered.append(det)

        self._ghost_tracks[side] = updated_tracks
        return filtered

    def _reset_temporal_tracks(self):
        self._ghost_tracks = {"ally": {}, "enemy": {}}
        self._unit_tracks = {"ally": {}, "enemy": {}}

    @staticmethod
    def _run_detector(detector_name, detector_fn, default_value):
        try:
            return detector_fn()
        except Exception as e:
            logger.error(f"{detector_name} failed: {str(e)}")
            return default_value

    def run(self, image):
        logger.debug("Setting state...")
        retries = 3
        for attempt in range(retries):
            try:
                cards, ready = self._run_detector(
                    "Card detection",
                    lambda: self.card_detector.run(image),
                    (self.default_state.cards, self.default_state.ready),
                )
                allies, enemies = self._run_detector(
                    "Unit detection",
                    lambda: self.unit_detector.run(image),
                    (self.default_state.allies, self.default_state.enemies),
                )
                allies = self._stabilize_detections(allies, "ally")
                enemies = self._stabilize_detections(enemies, "enemy")
                allies = self._filter_static_ghosts(allies, "ally")
                enemies = self._filter_static_ghosts(enemies, "enemy")
                numbers = self._run_detector(
                    "Number detection",
                    lambda: self.number_detector.run(image),
                    self.default_state.numbers,
                )
                screen = self._run_detector(
                    "Screen detection",
                    lambda: self.screen_detector.run(image),
                    self.default_state.screen,
                )
                if not screen or screen.name != "in_game":
                    self._reset_temporal_tracks()
                return State(allies, enemies, numbers, cards, ready, screen)
            except Exception as e:
                logger.error(
                    f"Detection failed on attempt {attempt + 1}: {str(e)}"
                )
                if attempt < retries - 1:
                    time.sleep(1)

        logger.error("All detection attempts failed. Returning default state.")
        return self.default_state
