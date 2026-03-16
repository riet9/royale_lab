import os

import numpy as np
from PIL import Image

from clashroyalebuildabot.constants import IMAGES_DIR


class DeckDetector:
    # Coordinates are scaled to 720x1280 and approximate the 8 cards shown on
    # the Decks/Collection screen.
    DECK_CARD_CONFIG = [
        (26, 300, 164, 494),
        (191, 300, 329, 494),
        (356, 300, 494, 494),
        (521, 300, 659, 494),
        (26, 521, 164, 715),
        (191, 521, 329, 715),
        (356, 521, 494, 715),
        (521, 521, 659, 715),
    ]
    HASH_SIZE = 12
    MULTI_HASH_SCALE = 0.355
    MULTI_HASH_INTERCEPT = 163

    def __init__(self):
        self.card_names = self._load_card_names()
        self.card_hashes = self._calculate_card_hashes()

    @staticmethod
    def _load_card_names():
        cards_dir = os.path.join(IMAGES_DIR, "cards")
        names = []
        for filename in os.listdir(cards_dir):
            if not filename.endswith(".jpg"):
                continue
            name = os.path.splitext(filename)[0]
            if name in {"blank", "card_champion_unknown", "card_legendary_unknown"}:
                continue
            if "_ev" in name:
                continue
            names.append(name)
        return sorted(set(names))

    def _calculate_hash(self, image):
        return np.array(
            image.resize(
                (self.HASH_SIZE, self.HASH_SIZE), Image.Resampling.BILINEAR
            ).convert("L"),
            dtype=np.float32,
        ).ravel()

    def _calculate_multi_hash(self, image):
        gray_image = self._calculate_hash(image)
        light_image = (
            self.MULTI_HASH_SCALE * gray_image + self.MULTI_HASH_INTERCEPT
        )
        dark_image = (
            gray_image - self.MULTI_HASH_INTERCEPT
        ) / self.MULTI_HASH_SCALE
        return np.vstack([gray_image, light_image, dark_image]).astype(np.float32)

    def _calculate_card_hashes(self):
        hashes = np.zeros(
            (len(self.card_names), 3, self.HASH_SIZE * self.HASH_SIZE),
            dtype=np.float32,
        )
        for i, name in enumerate(self.card_names):
            path = os.path.join(IMAGES_DIR, "cards", f"{name}.jpg")
            pil_image = Image.open(path)
            hashes[i] = self._calculate_multi_hash(pil_image)
        return hashes

    @staticmethod
    def _scale_bbox(bbox, image):
        return (
            int(bbox[0] * image.width / 720),
            int(bbox[1] * image.height / 1280),
            int(bbox[2] * image.width / 720),
            int(bbox[3] * image.height / 1280),
        )

    @staticmethod
    def _focus_crop(crop):
        width, height = crop.size
        return crop.crop(
            (
                int(width * 0.08),
                int(height * 0.14),
                int(width * 0.92),
                int(height * 0.82),
            )
        )

    def detect_current_deck(self, image):
        detected = []
        confidences = []
        for bbox in self.DECK_CARD_CONFIG:
            crop = image.crop(self._scale_bbox(bbox, image))
            crop = self._focus_crop(crop)
            crop_hash = self._calculate_multi_hash(crop)
            diffs = np.mean(
                np.abs(self.card_hashes - crop_hash[np.newaxis, :, :]),
                axis=(1, 2),
            )
            best_idx = int(np.argmin(diffs))
            detected.append(self.card_names[best_idx])
            confidences.append(float(diffs[best_idx]))
        return detected, confidences
