import numpy as np

from clashroyalebuildabot.namespaces.numbers import Numbers


def sanitize_json_value(value):
    if isinstance(value, dict):
        return {
            str(key): sanitize_json_value(inner_value)
            for key, inner_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_json_value(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def serialize_unit_detection(det):
    return sanitize_json_value(
        {
        "unit": det.unit.name,
        "bbox": list(det.position.bbox),
        "conf": float(det.position.conf),
        "tile_x": int(det.position.tile_x),
        "tile_y": int(det.position.tile_y),
        }
    )


def serialize_numbers(numbers: Numbers):
    return sanitize_json_value(
        {
        "left_enemy_princess_hp": float(
            numbers.left_enemy_princess_hp.number
        ),
        "right_enemy_princess_hp": float(
            numbers.right_enemy_princess_hp.number
        ),
        "left_ally_princess_hp": float(numbers.left_ally_princess_hp.number),
        "right_ally_princess_hp": float(
            numbers.right_ally_princess_hp.number
        ),
        "elixir": float(numbers.elixir.number),
        }
    )


def serialize_state(state):
    return sanitize_json_value(
        {
        "screen": state.screen.name if state.screen else None,
        "numbers": serialize_numbers(state.numbers),
        "cards": [card.name for card in state.cards],
        "ready": [int(index) for index in state.ready],
        "allies": [serialize_unit_detection(det) for det in state.allies],
        "enemies": [serialize_unit_detection(det) for det in state.enemies],
        }
    )


def serialize_action(action, score=None):
    payload = {
        "card": action.CARD.name,
        "slot": int(action.index),
        "tile_x": int(action.tile_x),
        "tile_y": int(action.tile_y),
    }
    if score is not None:
        payload["heuristic_score"] = list(score)
    return sanitize_json_value(payload)
