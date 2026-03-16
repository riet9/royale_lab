from dataclasses import dataclass

from clashroyalebuildabot.policy.card_roles import get_card_role


@dataclass(frozen=True)
class TacticalContext:
    phase: str
    enemy_pressure_left: int
    enemy_pressure_right: int
    ally_pressure_left: int
    ally_pressure_right: int
    ally_tank_left: bool
    ally_tank_right: bool
    support_present_left: bool
    support_present_right: bool
    support_exposed_left: bool
    support_exposed_right: bool
    frontline_window_left: bool
    frontline_window_right: bool
    enemy_swarm_left: int
    enemy_swarm_right: int
    enemy_air_left: int
    enemy_air_right: int
    tower_in_danger_left: bool
    tower_in_danger_right: bool
    spell_targets_available: bool
    should_wait: bool


def _lane_from_tile(tile_x):
    if tile_x <= 8:
        return "left"
    return "right"


def _lane_stats(units):
    stats = {
        "left": {
            "pressure": 0,
            "frontline": False,
            "support": False,
            "swarm": 0,
            "air": 0,
        },
        "right": {
            "pressure": 0,
            "frontline": False,
            "support": False,
            "swarm": 0,
            "air": 0,
        },
    }

    for det in units:
        lane = _lane_from_tile(det.position.tile_x)
        role = get_card_role(det.unit.name)
        stats[lane]["pressure"] += 1

        if role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon:
            stats[lane]["frontline"] = True
        if role.is_backline_support:
            stats[lane]["support"] = True
        if role.is_air_unit:
            stats[lane]["air"] += 1
        if role.hp_class <= 3 and not role.is_frontline and not role.is_building:
            stats[lane]["swarm"] += 1

    return stats


def _lane_threat(units, lane):
    threat = 0.0
    for det in units:
        det_lane = _lane_from_tile(det.position.tile_x)
        if det_lane != lane:
            continue

        role = get_card_role(det.unit.name)
        tile_y = float(det.position.tile_y)
        urgency = max(0.0, 20.0 - tile_y) / 6.0
        value = 0.35 + urgency
        if role.is_wincon:
            value += 0.8
        if role.is_frontline or role.is_tank or role.is_mini_tank:
            value += 0.45
        if role.is_backline_support:
            value += 0.2
        if role.is_air_unit:
            value += 0.15
        threat += value
    return threat


def build_tactical_context(state):
    filtered_enemies = [det for det in state.enemies if det.position.tile_y <= 16]
    enemy_stats = _lane_stats(filtered_enemies)
    ally_stats = _lane_stats(state.allies)
    enemy_threat_left = _lane_threat(filtered_enemies, "left")
    enemy_threat_right = _lane_threat(filtered_enemies, "right")

    enemy_pressure_left = enemy_stats["left"]["pressure"]
    enemy_pressure_right = enemy_stats["right"]["pressure"]
    ally_pressure_left = ally_stats["left"]["pressure"]
    ally_pressure_right = ally_stats["right"]["pressure"]

    ally_tank_left = ally_stats["left"]["frontline"]
    ally_tank_right = ally_stats["right"]["frontline"]
    support_present_left = ally_stats["left"]["support"]
    support_present_right = ally_stats["right"]["support"]
    support_exposed_left = support_present_left and not ally_tank_left
    support_exposed_right = support_present_right and not ally_tank_right
    frontline_window_left = (
        support_exposed_left
        and ally_pressure_left >= enemy_pressure_left
        and enemy_pressure_left <= 2
    )
    frontline_window_right = (
        support_exposed_right
        and ally_pressure_right >= enemy_pressure_right
        and enemy_pressure_right <= 2
    )

    enemy_swarm_left = enemy_stats["left"]["swarm"]
    enemy_swarm_right = enemy_stats["right"]["swarm"]
    enemy_air_left = enemy_stats["left"]["air"]
    enemy_air_right = enemy_stats["right"]["air"]

    left_hp = float(state.numbers.left_ally_princess_hp.number)
    right_hp = float(state.numbers.right_ally_princess_hp.number)
    tower_in_danger_left = left_hp > 0 and (
        left_hp <= 1200
        or enemy_pressure_left >= 2
        or enemy_air_left >= 2
        or enemy_threat_left >= 1.8
    )
    tower_in_danger_right = right_hp > 0 and (
        right_hp <= 1200
        or enemy_pressure_right >= 2
        or enemy_air_right >= 2
        or enemy_threat_right >= 1.8
    )
    spell_targets_available = any(det.position.tile_y <= 18 for det in state.enemies)

    if tower_in_danger_left or tower_in_danger_right:
        phase = "defend"
    elif (ally_tank_left and support_present_left) or (
        ally_tank_right and support_present_right
    ):
        phase = "support_push"
    elif (
        frontline_window_left
        or frontline_window_right
        or ally_pressure_left
        or ally_pressure_right
    ):
        phase = "counterpush"
    elif float(state.numbers.elixir.number) >= 9:
        phase = "start_push"
    else:
        phase = "opening"

    should_wait = (
        phase == "opening"
        and not spell_targets_available
        and not ally_tank_left
        and not ally_tank_right
        and float(state.numbers.elixir.number) < 9
    )

    return TacticalContext(
        phase=phase,
        enemy_pressure_left=enemy_pressure_left,
        enemy_pressure_right=enemy_pressure_right,
        ally_pressure_left=ally_pressure_left,
        ally_pressure_right=ally_pressure_right,
        ally_tank_left=ally_tank_left,
        ally_tank_right=ally_tank_right,
        support_present_left=support_present_left,
        support_present_right=support_present_right,
        support_exposed_left=support_exposed_left,
        support_exposed_right=support_exposed_right,
        frontline_window_left=frontline_window_left,
        frontline_window_right=frontline_window_right,
        enemy_swarm_left=enemy_swarm_left,
        enemy_swarm_right=enemy_swarm_right,
        enemy_air_left=enemy_air_left,
        enemy_air_right=enemy_air_right,
        tower_in_danger_left=tower_in_danger_left,
        tower_in_danger_right=tower_in_danger_right,
        spell_targets_available=spell_targets_available,
        should_wait=should_wait,
    )
