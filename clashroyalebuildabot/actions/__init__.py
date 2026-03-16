from .archers_action import ArchersAction
from .arrows_action import ArrowsAction
from .baby_dragon_action import BabyDragonAction
from .bats_action import BatsAction
from .cannon_action import CannonAction
from .fireball_action import FireballAction
from .giant_action import GiantAction
from .goblin_barrel_action import GoblinBarrelAction
from .knight_action import KnightAction
from .minions_action import MinionsAction
from .minipekka_action import MinipekkaAction
from .musketeer_action import MusketeerAction
from .wait_action import WaitAction
from .witch_action import WitchAction
from .zap_action import ZapAction

DEFAULT_ACTION_CARD_NAMES = [
    "archers",
    "arrows",
    "minions",
    "fireball",
    "giant",
    "knight",
    "musketeer",
    "minipekka",
]

ACTION_CLASS_BY_CARD_NAME = {
    action_class.CARD.name: action_class
    for action_class in [
        ArchersAction,
        ArrowsAction,
        BabyDragonAction,
        BatsAction,
        CannonAction,
        FireballAction,
        GiantAction,
        GoblinBarrelAction,
        KnightAction,
        MinionsAction,
        MinipekkaAction,
        MusketeerAction,
        WitchAction,
        ZapAction,
    ]
}


def build_actions_from_card_names(card_names):
    if len(card_names) != 8:
        raise ValueError("Deck must contain exactly 8 cards.")
    missing = [name for name in card_names if name not in ACTION_CLASS_BY_CARD_NAME]
    if missing:
        raise ValueError(
            "Unsupported cards in saved deck: " + ", ".join(sorted(set(missing)))
        )
    return [ACTION_CLASS_BY_CARD_NAME[name] for name in card_names]

__all__ = [
    "ACTION_CLASS_BY_CARD_NAME",
    "ArchersAction",
    "ArrowsAction",
    "BatsAction",
    "CannonAction",
    "DEFAULT_ACTION_CARD_NAMES",
    "FireballAction",
    "GiantAction",
    "GoblinBarrelAction",
    "BabyDragonAction",
    "build_actions_from_card_names",
    "KnightAction",
    "MinionsAction",
    "MinipekkaAction",
    "MusketeerAction",
    "WaitAction",
    "WitchAction",
    "ZapAction",
]
