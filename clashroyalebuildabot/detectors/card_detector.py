import os

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from clashroyalebuildabot.constants import CARD_CONFIG
from clashroyalebuildabot.constants import IMAGES_DIR
from clashroyalebuildabot.namespaces.cards import Cards
from error_handling import WikifiedError


class CardDetector:
    HAND_SIZE = 5
    MULTI_HASH_SCALE = 0.355
    MULTI_HASH_INTERCEPT = 163

    def __init__(self, cards, hash_size=8, grey_std_threshold=5):
        self.cards = list(cards)
        self.hash_size = hash_size
        self.grey_std_threshold = grey_std_threshold

        self.cards.extend([Cards.BLANK for _ in range(5)])
        self.card_hashes = self._calculate_card_hashes()

    def _calculate_multi_hash(self, image):
        gray_image = self._calculate_hash(image)
        light_image = (
            self.MULTI_HASH_SCALE * gray_image + self.MULTI_HASH_INTERCEPT
        )
        dark_image = (
            gray_image - self.MULTI_HASH_INTERCEPT
        ) / self.MULTI_HASH_SCALE
        multi_hash = np.vstack([gray_image, light_image, dark_image]).astype(
            np.float32
        )
        return multi_hash

    def _calculate_hash(self, image):
        return np.array(
            image.resize(
                (self.hash_size, self.hash_size), Image.Resampling.BILINEAR
            ).convert("L"),
            dtype=np.float32,
        ).ravel()

    def _calculate_card_hashes(self):
        card_hashes = np.zeros(
            (
                len(self.cards),
                3,
                self.hash_size * self.hash_size,
            ),
            dtype=np.float32,
        )
        try:
            for i, card in enumerate(self.cards):
                path = os.path.join(IMAGES_DIR, "cards", f"{card.name}.jpg")
                pil_image = Image.open(path)
                card_hashes[i] = self._calculate_multi_hash(pil_image)
        except Exception as e:
            raise WikifiedError(
                "005", "Can't load cards and their images."
            ) from e
        return card_hashes

    def _detect_cards(self, image):
        crops = [image.crop(position) for position in CARD_CONFIG]
        crop_hashes = np.array(
            [self._calculate_multi_hash(crop) for crop in crops],
            dtype=np.float32,
        )
        hash_diffs = np.mean(
            np.abs(
                crop_hashes[:, np.newaxis, :, :]
                - self.card_hashes[np.newaxis, :, :, :]
            ),
            axis=(2, 3),
        )
        crop_idx, card_idx = linear_sum_assignment(hash_diffs)
        cards = [Cards.BLANK] * len(crops)
        for crop_i, card_i in zip(crop_idx, card_idx):
            cards[crop_i] = self.cards[card_i]

        return cards, crops

    def _detect_if_ready(self, crops):
        ready = []
        for i, crop in enumerate(crops[1:]):
            std = np.mean(np.std(np.array(crop), axis=2))
            if std > self.grey_std_threshold:
                ready.append(i)
        return ready

    def run(self, image):
        cards, crops = self._detect_cards(image)
        ready = self._detect_if_ready(crops)
        return cards, ready
