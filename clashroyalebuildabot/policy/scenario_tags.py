from clashroyalebuildabot.policy.card_roles import get_card_role
from clashroyalebuildabot.policy.tactical_context import build_tactical_context


SPELL_TOWER_DAMAGE = {
    "arrows": 111.0,
    "fireball": 210.0,
    "log": 58.0,
    "zap": 75.0,
    "rocket": 370.0,
    "lightning": 318.0,
    "poison": 160.0,
}


def _enemy_building_count(state, lane):
    count = 0
    for det in state.enemies:
        det_lane = "left" if det.position.tile_x <= 8 else "right"
        if det_lane != lane:
            continue
        role = get_card_role(det.unit.name)
        if role.is_building or role.is_defensive_anchor:
            count += 1
    return count


def _open_enemy_lane(state, lane):
    if lane == "left":
        return float(state.numbers.left_enemy_princess_hp.number) <= 0
    if lane == "right":
        return float(state.numbers.right_enemy_princess_hp.number) <= 0
    return False


def _tower_finish_available(state, lane):
    enemy_hp = (
        float(state.numbers.left_enemy_princess_hp.number)
        if lane == "left"
        else float(state.numbers.right_enemy_princess_hp.number)
    )
    if enemy_hp <= 0:
        return False

    max_spell_damage = 0.0
    for card in state.cards[1:5]:
        if card.name == "blank":
            continue
        max_spell_damage = max(max_spell_damage, SPELL_TOWER_DAMAGE.get(card.name, 0.0))
    return max_spell_damage > 0 and enemy_hp <= max_spell_damage


def _has_role_in_hand(state, attr_name):
    for card in state.cards[1:5]:
        if card.name == "blank":
            continue
        if getattr(get_card_role(card.name), attr_name, False):
            return True
    return False


def build_scenario_tags(state, tactical_context=None):
    context = tactical_context or build_tactical_context(state)
    tags = []

    tags.append(f"phase_{context.phase}")

    if context.should_wait:
        tags.append("wait_window")

    if context.tower_in_danger_left:
        tags.append("tower_danger_left")
    if context.tower_in_danger_right:
        tags.append("tower_danger_right")

    if context.enemy_pressure_left > context.enemy_pressure_right + 1:
        tags.append("enemy_pressure_left")
    if context.enemy_pressure_right > context.enemy_pressure_left + 1:
        tags.append("enemy_pressure_right")

    if context.ally_pressure_left > context.ally_pressure_right + 1:
        tags.append("ally_pressure_left")
    if context.ally_pressure_right > context.ally_pressure_left + 1:
        tags.append("ally_pressure_right")

    if context.support_exposed_left:
        tags.append("support_exposed_left")
    if context.support_exposed_right:
        tags.append("support_exposed_right")

    if context.frontline_window_left:
        tags.append("frontline_window_left")
    if context.frontline_window_right:
        tags.append("frontline_window_right")

    if context.enemy_swarm_left >= 2:
        tags.append("enemy_swarm_left")
    if context.enemy_swarm_right >= 2:
        tags.append("enemy_swarm_right")

    if context.enemy_air_left >= 1:
        tags.append("enemy_air_left")
    if context.enemy_air_right >= 1:
        tags.append("enemy_air_right")

    if _enemy_building_count(state, "left") > 0:
        tags.append("enemy_building_left")
    if _enemy_building_count(state, "right") > 0:
        tags.append("enemy_building_right")

    if _open_enemy_lane(state, "left"):
        tags.append("open_enemy_left")
    if _open_enemy_lane(state, "right"):
        tags.append("open_enemy_right")

    if _tower_finish_available(state, "left"):
        tags.append("tower_finish_left")
    if _tower_finish_available(state, "right"):
        tags.append("tower_finish_right")

    if _has_role_in_hand(state, "is_wincon"):
        tags.append("wincon_in_hand")
    if _has_role_in_hand(state, "is_backline_support"):
        tags.append("support_in_hand")
    if _has_role_in_hand(state, "is_frontline") or _has_role_in_hand(state, "is_tank"):
        tags.append("frontline_in_hand")

    return sorted(set(tags))
