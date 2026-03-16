import os

import numpy as np

from clashroyalebuildabot.constants import DETECTOR_UNITS
from clashroyalebuildabot.constants import DISPLAY_HEIGHT
from clashroyalebuildabot.constants import DISPLAY_WIDTH
from clashroyalebuildabot.constants import MODELS_DIR
from clashroyalebuildabot.constants import SCREENSHOT_HEIGHT
from clashroyalebuildabot.constants import SCREENSHOT_WIDTH
from clashroyalebuildabot.constants import TILE_HEIGHT
from clashroyalebuildabot.constants import TILE_INIT_X
from clashroyalebuildabot.constants import TILE_INIT_Y
from clashroyalebuildabot.constants import TILE_WIDTH
from clashroyalebuildabot.detectors.onnx_detector import OnnxDetector
from clashroyalebuildabot.detectors.side_detector import SideDetector
from clashroyalebuildabot.namespaces.units import Position
from clashroyalebuildabot.namespaces.units import UnitDetection


class UnitDetector(OnnxDetector):
    MIN_CONF = 0.35
    CLASS_MIN_CONF = {
        "barbarian": 0.46,
        "elite_barbarian": 0.5,
        "cannon": 0.36,
        "barbarian_hut": 0.4,
        "goblin_hut": 0.4,
        "tesla": 0.42,
        "inferno_tower": 0.42,
        "bomb_tower": 0.42,
        "mortar": 0.42,
        "heal_spirit": 0.6,
        "lava_pup": 0.6,
        "ram_rider": 0.6,
    }
    MIN_BOX_WIDTH = 8
    MIN_BOX_HEIGHT = 8
    MIN_SIDE_BOX_WIDTH = 14
    MIN_SIDE_BOX_HEIGHT = 14
    NMS_IOU_THRESHOLD = 0.5
    MAX_NMS_CANDIDATES = 80
    UNIT_Y_START = 0.05
    UNIT_Y_END = 0.80

    def __init__(self, model_path, cards):
        super().__init__(model_path)
        self.cards = cards

        self.side_detector = SideDetector(
            os.path.join(MODELS_DIR, "side.onnx")
        )
        self.possible_ally_names = self._get_possible_ally_names()

    @staticmethod
    def _get_tile_xy(bbox):
        x = (bbox[0] + bbox[2]) * DISPLAY_WIDTH / (2 * SCREENSHOT_WIDTH)
        y = bbox[3] * DISPLAY_HEIGHT / SCREENSHOT_HEIGHT
        tile_x = round(((x - TILE_INIT_X) / TILE_WIDTH) - 0.5)
        tile_y = round(
            ((DISPLAY_HEIGHT - TILE_INIT_Y - y) / TILE_HEIGHT) - 0.5
        )
        return tile_x, tile_y

    def _get_possible_ally_names(self):
        possible_ally_names = set()
        for card in self.cards:
            for unit in card.units:
                possible_ally_names.add(unit.name)
        return possible_ally_names

    def _calculate_side(self, image, bbox, name):
        if name not in self.possible_ally_names:
            side = "enemy"
        else:
            if not self._is_valid_side_bbox(bbox):
                return "enemy"
            crop = image.crop(bbox)
            side = self.side_detector.run(crop)
        return side

    def _preprocess(self, image):
        image = image.crop(
            (
                0,
                self.UNIT_Y_START * image.height,
                image.width,
                self.UNIT_Y_END * image.height,
            )
        )
        image, padding = self.resize_pad_transpose_and_scale(image)
        image = np.expand_dims(image, axis=0)
        return image, padding

    @staticmethod
    def _clip_bbox(bbox, width, height):
        l, t, r, b = bbox
        l = max(0, min(width - 1, l))
        r = max(0, min(width - 1, r))
        t = max(0, min(height - 1, t))
        b = max(0, min(height - 1, b))
        return l, t, r, b

    @classmethod
    def _is_valid_bbox(cls, bbox):
        l, t, r, b = bbox
        return (r - l) >= cls.MIN_BOX_WIDTH and (b - t) >= cls.MIN_BOX_HEIGHT

    @classmethod
    def _is_valid_side_bbox(cls, bbox):
        l, t, r, b = bbox
        return (r - l) >= cls.MIN_SIDE_BOX_WIDTH and (
            b - t
        ) >= cls.MIN_SIDE_BOX_HEIGHT

    @staticmethod
    def _bbox_iou(lhs, rhs):
        l1, t1, r1, b1 = lhs
        l2, t2, r2, b2 = rhs
        inter_l = max(l1, l2)
        inter_t = max(t1, t2)
        inter_r = min(r1, r2)
        inter_b = min(b1, b2)
        inter_w = max(0, inter_r - inter_l)
        inter_h = max(0, inter_b - inter_t)
        inter_area = inter_w * inter_h
        if inter_area == 0:
            return 0.0

        lhs_area = max(0, r1 - l1) * max(0, b1 - t1)
        rhs_area = max(0, r2 - l2) * max(0, b2 - t2)
        union_area = lhs_area + rhs_area - inter_area
        if union_area <= 0:
            return 0.0
        return inter_area / union_area

    def _apply_nms(self, pred, width, height):
        processed = []
        for p in pred:
            l, t, r, b, conf, cls = p
            bbox = self._clip_bbox(
                (round(l), round(t), round(r), round(b)),
                width,
                height,
            )
            if not self._is_valid_bbox(bbox):
                continue
            processed.append((*bbox, float(conf), int(cls)))

        processed.sort(key=lambda item: item[4], reverse=True)
        processed = processed[: self.MAX_NMS_CANDIDATES]
        kept = []
        for candidate in processed:
            candidate_bbox = candidate[:4]
            candidate_cls = candidate[5]
            if any(
                kept_item[5] == candidate_cls
                and self._bbox_iou(candidate_bbox, kept_item[:4])
                > self.NMS_IOU_THRESHOLD
                for kept_item in kept
            ):
                continue
            kept.append(candidate)
        return kept

    def _post_process(self, pred, width, height, image):
        pred[:, [1, 3]] *= self.UNIT_Y_END - self.UNIT_Y_START
        pred[:, [1, 3]] += self.UNIT_Y_START * height
        pred = self._apply_nms(pred, width, height)

        allies = []
        enemies = []
        for p in pred:
            l, t, r, b, conf, cls = p
            bbox = (l, t, r, b)
            unit = DETECTOR_UNITS[cls]
            if conf < self.CLASS_MIN_CONF.get(unit.name, self.MIN_CONF):
                continue

            tile_x, tile_y = self._get_tile_xy(bbox)
            position = Position(bbox, conf, tile_x, tile_y)
            unit_detection = UnitDetection(unit, position)

            side = self._calculate_side(image, bbox, unit.name)
            if side == "ally":
                allies.append(unit_detection)
            else:
                enemies.append(unit_detection)

        return allies, enemies

    def run(self, image):
        height, width = image.height, image.width
        np_image, padding = self._preprocess(image)
        pred = self._infer(np_image)[0]
        pred = pred[pred[:, 4] > self.MIN_CONF]
        pred = self.fix_bboxes(pred, width, height, padding)
        allies, enemies = self._post_process(pred, width, height, image)
        return allies, enemies
