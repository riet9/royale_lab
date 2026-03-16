from dataclasses import dataclass


@dataclass(frozen=True)
class CardRole:
    name: str
    elixir: int
    role: str
    is_air_unit: bool = False
    targets_air: bool = False
    targets_ground: bool = True
    targets_buildings_only: bool = False
    is_frontline: bool = False
    is_backline_support: bool = False
    is_defensive_anchor: bool = False
    hp_class: int = 0
    dps_class: int = 0
    splash_class: int = 0
    meta_tier: str = "C"
    is_wincon: bool = False
    is_cycle_card: bool = False
    is_spell: bool = False
    is_building: bool = False

    @property
    def is_tank(self):
        return self.role in {
            "heavy_tank",
            "super_tank",
            "air_tank",
            "siege_tank",
            "anti_tank",
        }

    @property
    def is_mini_tank(self):
        return self.role in {
            "mini_tank",
            "splash_mini_tank",
            "anti_tank_mini",
            "hybrid_wincon",
            "bridge_wincon",
        }

    @property
    def is_support(self):
        return self.is_backline_support or self.role in {
            "ranged_support",
            "cheap_support",
            "air_support",
            "air_splash_support",
            "ranged_splash_support",
        }

    @property
    def is_splash(self):
        return self.splash_class > 0


CARD_ROLES = {
    # Current deck
    "giant": CardRole(
        name="giant",
        elixir=5,
        role="heavy_tank",
        targets_ground=False,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=8,
        dps_class=2,
        splash_class=0,
        meta_tier="A",
        is_wincon=True,
    ),
    "knight": CardRole(
        name="knight",
        elixir=3,
        role="mini_tank",
        targets_ground=True,
        is_frontline=True,
        is_defensive_anchor=True,
        hp_class=5,
        dps_class=4,
        splash_class=0,
        meta_tier="S",
        is_cycle_card=True,
    ),
    "minipekka": CardRole(
        name="minipekka",
        elixir=4,
        role="anti_tank_mini",
        targets_ground=True,
        is_frontline=True,
        is_defensive_anchor=True,
        hp_class=4,
        dps_class=8,
        splash_class=0,
        meta_tier="S",
    ),
    "musketeer": CardRole(
        name="musketeer",
        elixir=4,
        role="ranged_support",
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=3,
        dps_class=6,
        splash_class=0,
        meta_tier="S",
    ),
    "archers": CardRole(
        name="archers",
        elixir=3,
        role="cheap_support",
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=3,
        dps_class=5,
        splash_class=0,
        meta_tier="A",
        is_cycle_card=True,
    ),
    "minions": CardRole(
        name="minions",
        elixir=3,
        role="air_support",
        is_air_unit=True,
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=2,
        dps_class=5,
        splash_class=0,
        meta_tier="B",
    ),
    "fireball": CardRole(
        name="fireball",
        elixir=4,
        role="medium_spell",
        targets_air=True,
        targets_ground=True,
        is_defensive_anchor=False,
        hp_class=0,
        dps_class=0,
        splash_class=6,
        meta_tier="S",
        is_spell=True,
    ),
    "arrows": CardRole(
        name="arrows",
        elixir=3,
        role="swarm_spell",
        targets_air=True,
        targets_ground=True,
        hp_class=0,
        dps_class=0,
        splash_class=5,
        meta_tier="S",
        is_spell=True,
        is_cycle_card=True,
    ),
    # Common threats / counters
    "hog_rider": CardRole(
        name="hog_rider",
        elixir=4,
        role="ground_wincon",
        targets_ground=True,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=6,
        dps_class=6,
        splash_class=0,
        meta_tier="S",
        is_wincon=True,
    ),
    "ram_rider": CardRole(
        name="ram_rider",
        elixir=5,
        role="hybrid_wincon",
        targets_ground=True,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=6,
        dps_class=5,
        splash_class=0,
        meta_tier="A",
        is_wincon=True,
    ),
    "battle_ram": CardRole(
        name="battle_ram",
        elixir=4,
        role="bridge_wincon",
        targets_ground=True,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=5,
        dps_class=4,
        splash_class=0,
        meta_tier="A",
        is_wincon=True,
    ),
    "balloon": CardRole(
        name="balloon",
        elixir=5,
        role="air_wincon",
        is_air_unit=True,
        targets_air=False,
        targets_ground=False,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=6,
        dps_class=9,
        splash_class=0,
        meta_tier="A",
        is_wincon=True,
    ),
    "lava_hound": CardRole(
        name="lava_hound",
        elixir=7,
        role="air_tank",
        is_air_unit=True,
        targets_air=False,
        targets_ground=False,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=9,
        dps_class=1,
        splash_class=0,
        meta_tier="A",
        is_wincon=True,
    ),
    "golem": CardRole(
        name="golem",
        elixir=8,
        role="super_tank",
        targets_ground=False,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=10,
        dps_class=2,
        splash_class=0,
        meta_tier="S",
        is_wincon=True,
    ),
    "pekka": CardRole(
        name="pekka",
        elixir=7,
        role="anti_tank",
        targets_ground=True,
        is_frontline=True,
        is_defensive_anchor=True,
        hp_class=8,
        dps_class=10,
        splash_class=0,
        meta_tier="S",
    ),
    "royal_giant": CardRole(
        name="royal_giant",
        elixir=6,
        role="siege_tank",
        targets_ground=False,
        targets_buildings_only=True,
        is_frontline=True,
        hp_class=7,
        dps_class=5,
        splash_class=0,
        meta_tier="S",
        is_wincon=True,
    ),
    "mega_knight": CardRole(
        name="mega_knight",
        elixir=7,
        role="anti_tank",
        targets_ground=True,
        is_frontline=True,
        is_defensive_anchor=True,
        hp_class=8,
        dps_class=7,
        splash_class=4,
        meta_tier="A",
    ),
    "baby_dragon": CardRole(
        name="baby_dragon",
        elixir=4,
        role="air_splash_support",
        is_air_unit=True,
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=5,
        dps_class=4,
        splash_class=5,
        meta_tier="A",
    ),
    "wizard": CardRole(
        name="wizard",
        elixir=5,
        role="ranged_splash_support",
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=3,
        dps_class=6,
        splash_class=6,
        meta_tier="B",
    ),
    "firecracker": CardRole(
        name="firecracker",
        elixir=3,
        role="ranged_splash_support",
        targets_air=True,
        targets_ground=True,
        is_backline_support=True,
        hp_class=2,
        dps_class=4,
        splash_class=5,
        meta_tier="A",
        is_cycle_card=True,
    ),
    "cannon": CardRole(
        name="cannon",
        elixir=3,
        role="ground_building",
        targets_ground=True,
        is_defensive_anchor=True,
        hp_class=5,
        dps_class=4,
        splash_class=0,
        meta_tier="S",
        is_building=True,
    ),
    "tesla": CardRole(
        name="tesla",
        elixir=4,
        role="versatile_building",
        targets_air=True,
        targets_ground=True,
        is_defensive_anchor=True,
        hp_class=5,
        dps_class=5,
        splash_class=0,
        meta_tier="S",
        is_building=True,
    ),
    "bomb_tower": CardRole(
        name="bomb_tower",
        elixir=4,
        role="splash_building",
        targets_ground=True,
        is_defensive_anchor=True,
        hp_class=6,
        dps_class=3,
        splash_class=5,
        meta_tier="A",
        is_building=True,
    ),
    "the_log": CardRole(
        name="the_log",
        elixir=2,
        role="ground_spell",
        targets_air=False,
        targets_ground=True,
        hp_class=0,
        dps_class=0,
        splash_class=5,
        meta_tier="S",
        is_spell=True,
        is_cycle_card=True,
    ),
    "zap": CardRole(
        name="zap",
        elixir=2,
        role="reset_spell",
        targets_air=True,
        targets_ground=True,
        hp_class=0,
        dps_class=0,
        splash_class=3,
        meta_tier="A",
        is_spell=True,
        is_cycle_card=True,
    ),
}


def get_card_role(card_name):
    role = CARD_ROLES.get(card_name)
    if role is not None:
        return role

    if card_name == "blank":
        return CardRole(
            name="blank",
            elixir=99,
            role="blank",
            targets_ground=False,
            hp_class=0,
            dps_class=0,
            splash_class=0,
            meta_tier="C",
        )

    inferred = {
        "is_air_unit": False,
        "targets_air": False,
        "targets_ground": True,
        "targets_buildings_only": False,
        "is_frontline": False,
        "is_backline_support": False,
        "is_defensive_anchor": False,
        "hp_class": 4,
        "dps_class": 4,
        "splash_class": 0,
        "meta_tier": "B",
        "is_wincon": False,
        "is_cycle_card": False,
        "is_spell": False,
        "is_building": False,
        "role": "unknown",
    }

    if any(keyword in card_name for keyword in ("giant", "golem", "pekka", "prince", "knight", "valkyrie")):
        inferred["role"] = "heavy_tank"
        inferred["is_frontline"] = True
        inferred["hp_class"] = 6

    if any(keyword in card_name for keyword in ("archer", "musketeer", "wizard", "witch", "dragon", "minion", "dart")):
        inferred["role"] = "ranged_support"
        inferred["is_backline_support"] = True
        inferred["targets_air"] = True

    if any(keyword in card_name for keyword in ("hog", "ram", "balloon", "graveyard", "miner")):
        inferred["role"] = "wincon"
        inferred["is_wincon"] = True
        inferred["is_frontline"] = True

    if any(keyword in card_name for keyword in ("log", "zap", "arrows", "fireball", "rocket", "poison", "lightning", "freeze")):
        inferred["role"] = "spell"
        inferred["is_spell"] = True
        inferred["targets_air"] = True
        inferred["hp_class"] = 0
        inferred["dps_class"] = 0
        inferred["splash_class"] = 4

    if any(keyword in card_name for keyword in ("cannon", "tesla", "tower", "hut", "xbow", "mortar", "tombstone", "cage")):
        inferred["role"] = "building"
        inferred["is_building"] = True
        inferred["is_defensive_anchor"] = True

    if any(keyword in card_name for keyword in ("balloon", "dragon", "minion", "hound", "phoenix", "bat")):
        inferred["is_air_unit"] = True

    return CardRole(
        name=card_name,
        elixir=0,
        role=inferred["role"],
        is_air_unit=inferred["is_air_unit"],
        targets_air=inferred["targets_air"],
        targets_ground=inferred["targets_ground"],
        targets_buildings_only=inferred["targets_buildings_only"],
        is_frontline=inferred["is_frontline"],
        is_backline_support=inferred["is_backline_support"],
        is_defensive_anchor=inferred["is_defensive_anchor"],
        hp_class=inferred["hp_class"],
        dps_class=inferred["dps_class"],
        splash_class=inferred["splash_class"],
        meta_tier=inferred["meta_tier"],
        is_wincon=inferred["is_wincon"],
        is_cycle_card=inferred["is_cycle_card"],
        is_spell=inferred["is_spell"],
        is_building=inferred["is_building"],
    )


def is_tank_card(card_name):
    role = get_card_role(card_name)
    return role.is_tank or role.is_mini_tank


def is_support_card(card_name):
    return get_card_role(card_name).is_support


def is_cycle_card(card_name):
    return get_card_role(card_name).is_cycle_card


def is_wincon_card(card_name):
    return get_card_role(card_name).is_wincon
