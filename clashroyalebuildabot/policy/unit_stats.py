from dataclasses import dataclass
from pathlib import Path
import csv

from .card_roles import get_card_role


@dataclass(frozen=True)
class UnitStats:
    name: str
    elixir: float
    hp_11: int
    dps_11: int
    threat_value: float
    spell_value: float
    cleanup_by_tower: bool = False
    low_impact: bool = False


UNIT_STATS = {
    # Current deck / common control cards
    "giant": UnitStats("giant", 5.0, 4091, 254, 3.4, 1.6),
    "knight": UnitStats("knight", 3.0, 1993, 202, 1.7, 1.0),
    "minipekka": UnitStats("minipekka", 4.0, 1361, 942, 2.8, 1.35),
    "musketeer": UnitStats("musketeer", 4.0, 720, 239, 2.2, 1.9),
    "archer": UnitStats("archer", 1.5, 321, 107, 0.85, 0.7),
    "archers": UnitStats("archers", 3.0, 642, 214, 1.55, 1.35),
    "minion": UnitStats("minion", 1.0, 230, 163, 0.65, 0.55, cleanup_by_tower=True),
    "minions": UnitStats("minions", 3.0, 690, 489, 1.95, 1.65),
    "baby_dragon": UnitStats("baby_dragon", 4.0, 1521, 133, 2.0, 1.8),
    "wizard": UnitStats("wizard", 5.0, 838, 281, 2.2, 2.0),
    "firecracker": UnitStats("firecracker", 3.0, 304, 119, 1.5, 1.35),
    "dart_goblin": UnitStats("dart_goblin", 3.0, 261, 160, 1.55, 1.4),
    "bomber": UnitStats("bomber", 2.0, 398, 144, 1.1, 0.95),
    "valkyrie": UnitStats("valkyrie", 4.0, 1908, 221, 1.9, 1.2),
    "prince": UnitStats("prince", 5.0, 1615, 392, 2.9, 1.5),
    "pekka": UnitStats("pekka", 7.0, 3760, 816, 3.4, 1.75),
    "mega_knight": UnitStats("mega_knight", 7.0, 3905, 240, 3.25, 1.8),
    # Win conditions / tanks
    "hog_rider": UnitStats("hog_rider", 4.0, 1696, 318, 3.0, 1.5),
    "ram_rider": UnitStats("ram_rider", 5.0, 1730, 220, 2.7, 1.5),
    "battle_ram": UnitStats("battle_ram", 4.0, 968, 220, 2.2, 1.2),
    "balloon": UnitStats("balloon", 5.0, 1696, 798, 3.5, 1.85),
    "lava_hound": UnitStats("lava_hound", 7.0, 3811, 45, 2.6, 1.4),
    "royal_giant": UnitStats("royal_giant", 6.0, 2544, 338, 3.25, 1.7),
    "golem": UnitStats("golem", 8.0, 5028, 281, 3.7, 1.9),
    "giant_skeleton": UnitStats("giant_skeleton", 6.0, 2666, 266, 2.8, 1.45),
    # Buildings
    "cannon": UnitStats("cannon", 3.0, 954, 140, 1.5, 1.0),
    "tesla": UnitStats("tesla", 4.0, 1009, 181, 1.8, 1.15),
    "bomb_tower": UnitStats("bomb_tower", 4.0, 1552, 84, 1.8, 1.1),
    "goblin_hut": UnitStats("goblin_hut", 5.0, 1228, 0, 1.9, 1.5),
    "barbarian_hut": UnitStats("barbarian_hut", 7.0, 1667, 0, 2.3, 1.7),
    "furnace": UnitStats("furnace", 4.0, 1003, 0, 1.6, 1.2),
    "tombstone": UnitStats("tombstone", 3.0, 440, 0, 1.2, 0.95),
    "inferno_tower": UnitStats("inferno_tower", 5.0, 1452, 0, 2.4, 1.55),
    # Cheap swarm / low-value targets
    "goblin": UnitStats("goblin", 0.7, 267, 159, 0.55, 0.35, cleanup_by_tower=True, low_impact=True),
    "spear_goblin": UnitStats("spear_goblin", 0.5, 110, 81, 0.35, 0.2, cleanup_by_tower=True, low_impact=True),
    "skeleton": UnitStats("skeleton", 0.25, 81, 81, 0.18, 0.08, cleanup_by_tower=True, low_impact=True),
    "bat": UnitStats("bat", 0.5, 81, 81, 0.3, 0.18, cleanup_by_tower=True, low_impact=True),
    "fire_spirit": UnitStats("fire_spirit", 1.0, 109, 207, 0.45, 0.2, cleanup_by_tower=True, low_impact=True),
    "ice_spirit": UnitStats("ice_spirit", 1.0, 190, 91, 0.35, 0.18, cleanup_by_tower=True, low_impact=True),
    "heal_spirit": UnitStats("heal_spirit", 1.0, 190, 91, 0.3, 0.16, cleanup_by_tower=True, low_impact=True),
    "lava_pup": UnitStats("lava_pup", 0.7, 135, 83, 0.32, 0.16, cleanup_by_tower=True, low_impact=True),
    # Medium troops that still matter for spells/defense
    "barbarian": UnitStats("barbarian", 1.0, 670, 191, 0.9, 0.65),
    "guard": UnitStats("guard", 1.0, 440, 122, 0.75, 0.5),
    "hunter": UnitStats("hunter", 4.0, 838, 448, 2.1, 1.8),
    "electro_wizard": UnitStats("electro_wizard", 4.0, 590, 192, 2.0, 1.75),
    "executioner": UnitStats("executioner", 5.0, 1093, 190, 2.2, 1.9),
    "flying_machine": UnitStats("flying_machine", 4.0, 551, 171, 1.75, 1.55),
    "cannon_cart": UnitStats("cannon_cart", 5.0, 1730, 212, 2.3, 1.7),
}


CSV_NAME_MAP = {
    "archer queen": "archer_queen",
    "battle healer": "battle_healer",
    "battle ram": "battle_ram",
    "cannon cart": "cannon_cart",
    "dark prince": "dark_prince",
    "dart goblin": "dart_goblin",
    "electro dragon": "electro_dragon",
    "electro giant": "electro_giant",
    "electro spirit": "electro_spirit",
    "electro wizard": "electro_wizard",
    "elite barbarians": "elite_barbarians",
    "elixir golem": "elixir_golem",
    "executioner": "executioner",
    "firecracker": "firecracker",
    "fire spirit": "fire_spirit",
    "flying machine": "flying_machine",
    "giant skeleton": "giant_skeleton",
    "goblin brawler": "brawler",
    "goblin gang": "goblin_gang",
    "goblin giant": "goblin_giant",
    "golden knight": "golden_knight",
    "guardienne": "guardienne",
    "guards": "guards",
    "heal spirit": "heal_spirit",
    "hog rider": "hog_rider",
    "ice golem": "ice_golem",
    "ice spirit": "ice_spirit",
    "ice wizard": "ice_wizard",
    "inferno dragon": "inferno_dragon",
    "lava hound": "lava_hound",
    "lava pup": "lava_pup",
    "little prince": "little_prince",
    "magic archer": "magic_archer",
    "mega knight": "mega_knight",
    "mega minion": "mega_minion",
    "mighty miner": "mighty_miner",
    "mini p.e.k.k.a.": "minipekka",
    "mini p.e.k.k.a": "minipekka",
    "mother witch": "mother_witch",
    "night witch": "night_witch",
    "p.e.k.k.a.": "pekka",
    "p.e.k.k.a": "pekka",
    "phoenix egg": "phoenix_egg",
    "ram rider": "ram_rider",
    "rascal boy": "rascal_boy",
    "rascal girl": "rascal_girl",
    "royal ghost": "royal_ghost",
    "royal hogs": "royal_hogs",
    "royal recruit": "royal_recruit",
    "royal recruits": "royal_recruits",
    "skeleton barrel": "skeleton_barrel",
    "skeleton king": "skeleton_king",
    "skeletons": "skeleton",
    "spear goblins": "spear_goblin",
    "wall breakers": "wall_breakers",
}

CSV_STATS_PATH = Path(__file__).with_name("data") / "troop_stats_level11.csv"
_CSV_STATS_CACHE = None


def _parse_number(raw, fallback=0.0):
    if raw is None:
        return fallback
    text = str(raw).strip()
    if not text or text.upper() == "N/A":
        return fallback
    text = text.replace(",", "")
    normalized = []
    dot_used = False
    for ch in text:
        if ch.isdigit():
            normalized.append(ch)
        elif ch == "." and not dot_used:
            normalized.append(ch)
            dot_used = True
        elif normalized:
            break
    try:
        return float("".join(normalized)) if normalized else fallback
    except ValueError:
        return fallback


def _normalize_csv_name(name: str) -> str:
    key = name.strip().lower()
    if key in CSV_NAME_MAP:
        return CSV_NAME_MAP[key]
    return (
        key.replace(".", "")
        .replace("'", "")
        .replace("-", "_")
        .replace(" ", "_")
    )


def _load_csv_stats():
    global _CSV_STATS_CACHE
    if _CSV_STATS_CACHE is not None:
        return _CSV_STATS_CACHE

    stats = {}
    if not CSV_STATS_PATH.exists():
        _CSV_STATS_CACHE = stats
        return stats

    with CSV_STATS_PATH.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            unit_name = _normalize_csv_name(row.get("name", ""))
            if not unit_name:
                continue
            elixir = _parse_number(row.get("elixir"), 0.0)
            hp_11 = int(_parse_number(row.get("hp_11"), 0.0))
            dps_11 = int(_parse_number(row.get("dps_11"), 0.0))
            count = max(1, int(_parse_number(row.get("count"), 1.0)))
            stats[unit_name] = {
                "elixir": elixir,
                "hp_11": hp_11,
                "dps_11": dps_11,
                "count": count,
            }

    _CSV_STATS_CACHE = stats
    return stats


def _infer_unit_stats(unit_name: str) -> UnitStats:
    role = get_card_role(unit_name)
    elixir = float(role.elixir or 3)

    hp_map = {
        0: 0,
        1: 90,
        2: 220,
        3: 420,
        4: 800,
        5: 1300,
        6: 1800,
        7: 2500,
        8: 3300,
        9: 4300,
        10: 5200,
    }
    dps_map = {
        0: 0,
        1: 70,
        2: 110,
        3: 150,
        4: 190,
        5: 240,
        6: 320,
        7: 450,
        8: 650,
        9: 850,
        10: 1100,
    }

    hp_11 = hp_map.get(role.hp_class, 800)
    dps_11 = dps_map.get(role.dps_class, 190)

    threat = max(0.45, elixir * 0.55)
    if role.is_wincon:
        threat += 1.0
    if role.is_frontline or role.is_tank or role.is_mini_tank:
        threat += 0.45
    if role.is_backline_support:
        threat += 0.35
    if role.is_air_unit:
        threat += 0.15
    if role.is_building:
        threat += 0.15

    spell_value = max(0.25, elixir * 0.38)
    if role.is_backline_support:
        spell_value += 0.4
    if role.is_air_unit:
        spell_value += 0.15
    if role.is_splash:
        spell_value += 0.1
    if role.is_building:
        spell_value += 0.15

    cleanup_by_tower = role.hp_class <= 2 and role.dps_class <= 3 and not role.is_wincon
    low_impact = cleanup_by_tower or (elixir <= 1.5 and not role.is_backline_support)

    return UnitStats(
        name=unit_name,
        elixir=elixir,
        hp_11=hp_11,
        dps_11=dps_11,
        threat_value=round(threat, 3),
        spell_value=round(spell_value, 3),
        cleanup_by_tower=cleanup_by_tower,
        low_impact=low_impact,
    )


def get_unit_stats(unit_name: str) -> UnitStats:
    base = UNIT_STATS.get(unit_name, _infer_unit_stats(unit_name))
    csv_stats = _load_csv_stats().get(unit_name)
    if not csv_stats:
        return base

    hp_11 = int(csv_stats["hp_11"] or base.hp_11)
    dps_11 = int(csv_stats["dps_11"] or base.dps_11)
    elixir = float(csv_stats["elixir"] or base.elixir)
    count = int(csv_stats.get("count", 1) or 1)

    threat = max(base.threat_value, elixir * 0.5)
    spell_value = max(base.spell_value, elixir * 0.34)
    if count >= 3:
        threat += 0.2
        spell_value += 0.35
    if count >= 5:
        threat += 0.2
        spell_value += 0.35

    cleanup_by_tower = base.cleanup_by_tower or (
        hp_11 <= 250 and dps_11 <= 110 and count <= 4 and not get_card_role(unit_name).is_wincon
    )
    low_impact = base.low_impact or (
        elixir <= 2 and dps_11 <= 120 and not get_card_role(unit_name).is_backline_support
    )

    return UnitStats(
        name=base.name,
        elixir=elixir,
        hp_11=hp_11,
        dps_11=dps_11,
        threat_value=round(threat, 3),
        spell_value=round(spell_value, 3),
        cleanup_by_tower=cleanup_by_tower,
        low_impact=low_impact,
    )
