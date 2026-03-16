import csv
import json
import sys
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

CURATED_ROOT = (
    PROJECT_ROOT / "clashroyalebuildabot" / "debug" / "dataset" / "curated"
)
RAW_ROOT = PROJECT_ROOT / "clashroyalebuildabot" / "debug" / "dataset" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "training" / "artifacts"
DEFAULT_TOP_K = 32

DATASET_MODES = {"cleaned", "noisy"}
DEFAULT_MODE = "cleaned"

NOISY_STATUS_CONFIG = {
    "manual_labeled": ("chosen_action", 1.0),
    "auto_labeled": ("auto_chosen_action", 0.75),
    "auto_low_confidence": ("auto_chosen_action", 0.45),
    "event_labeled": ("event_action", 0.8),
    "event_low_confidence": ("event_action", 0.55),
    "human_action_candidate": ("human_action_candidate", 0.9),
    "human_action_low_confidence": ("human_action_candidate", 0.6),
    "bot_played": ("bot_chosen_action", 0.35),
}


def default_dataset_root(mode: str) -> Path:
    return CURATED_ROOT if mode == "cleaned" else RAW_ROOT


def default_output_paths(mode: str):
    output_csv = OUTPUT_DIR / f"imitation_dataset_{mode}.csv"
    output_summary = OUTPUT_DIR / f"imitation_dataset_{mode}.summary.json"
    return output_csv, output_summary


def load_records(dataset_root: Path):
    for json_path in sorted(dataset_root.rglob("frame_*.json")):
        with open(json_path, encoding="utf-8") as file:
            record = json.load(file)
        yield json_path, record


def lane_from_tile(tile_x):
    if tile_x <= 7:
        return "left"
    if tile_x >= 10:
        return "right"
    return "center"


def board_pressure(units):
    left = 0
    right = 0
    center = 0
    for unit in units:
        lane = lane_from_tile(unit["tile_x"])
        if lane == "left":
            left += 1
        elif lane == "right":
            right += 1
        else:
            center += 1
    return left, right, center


def unit_count_features(prefix, units):
    counts = Counter(unit["unit"] for unit in units)
    features = {f"{prefix}_unit_count_total": len(units)}
    left, right, center = board_pressure(units)
    features[f"{prefix}_lane_left_count"] = left
    features[f"{prefix}_lane_right_count"] = right
    features[f"{prefix}_lane_center_count"] = center

    for unit_name, count in sorted(counts.items()):
        features[f"{prefix}_unit_{unit_name}_count"] = count
    return features


def build_state_features(state):
    numbers = state.get("numbers", {})
    cards = list(state.get("cards", []))
    ready = set(state.get("ready", []))
    allies = state.get("allies", [])
    enemies = state.get("enemies", [])

    features = {
        "screen": state.get("screen"),
        "elixir": numbers.get("elixir", 0),
        "left_enemy_princess_hp": numbers.get("left_enemy_princess_hp", 0),
        "right_enemy_princess_hp": numbers.get("right_enemy_princess_hp", 0),
        "left_ally_princess_hp": numbers.get("left_ally_princess_hp", 0),
        "right_ally_princess_hp": numbers.get("right_ally_princess_hp", 0),
        "hand_next_card": cards[0] if len(cards) > 0 else "blank",
    }

    hand_cards = cards[1:5]
    for idx in range(4):
        card_name = hand_cards[idx] if idx < len(hand_cards) else "blank"
        features[f"hand_slot_{idx}_card"] = card_name
        features[f"hand_slot_{idx}_ready"] = int(idx in ready)

    features.update(unit_count_features("ally", allies))
    features.update(unit_count_features("enemy", enemies))
    return features


def build_action_features(action):
    tile_x = action.get("tile_x", 0)
    tile_y = action.get("tile_y", 0)
    features = {
        "action_card": action.get("card"),
        "action_slot": action.get("slot"),
        "action_tile_x": tile_x,
        "action_tile_y": tile_y,
        "action_lane": lane_from_tile(tile_x),
        "action_is_backline": int(tile_y <= 5),
        "action_is_bridge": int(14 <= tile_y <= 17),
        "action_is_deep": int(tile_y >= 20),
        "action_score_0": 0,
        "action_score_1": 0,
        "action_score_2": 0,
    }
    score = action.get("heuristic_score")
    if isinstance(score, list):
        for idx, value in enumerate(score[:3]):
            features[f"action_score_{idx}"] = value
    elif isinstance(score, (int, float)):
        features["action_score_0"] = score
    return features


def score_sort_key(action):
    score = action.get("heuristic_score")
    if score is None:
        return (float("-inf"),)
    if not isinstance(score, list):
        score = [score]

    normalized = []
    for value in score:
        if isinstance(value, (int, float)):
            if value == float("inf"):
                normalized.append(10**9)
            elif value == float("-inf"):
                normalized.append(-(10**9))
            else:
                normalized.append(value)
        else:
            normalized.append(float("-inf"))
    return tuple(normalized)


def shortlist_actions(candidate_actions, chosen_action, top_k):
    sorted_actions = sorted(
        candidate_actions, key=score_sort_key, reverse=True
    )
    shortlisted = list(sorted_actions[:top_k])
    if chosen_action not in shortlisted:
        shortlisted.append(chosen_action)
    return shortlisted


def flatten_row(base_features, action_features, label, metadata):
    row = {}
    row.update(metadata)
    row.update(base_features)
    row.update(action_features)
    row["label"] = label
    return row


def training_target(record: dict, mode: str):
    if mode == "cleaned":
        if record.get("label_status") != "manual_labeled":
            return None, None, None
        return record.get("chosen_action"), "manual_labeled", 1.0

    status = record.get("label_status")
    action_field, sample_weight = NOISY_STATUS_CONFIG.get(status, (None, None))
    if action_field is None:
        return None, None, None
    return record.get(action_field), status, sample_weight


def build_rows(record_path: Path, record: dict, top_k: int, mode: str):
    chosen_action, label_source, sample_weight = training_target(record, mode)
    candidate_actions = record.get("candidate_actions", [])
    if not chosen_action or not candidate_actions:
        return []

    state = record.get("state", {})
    state_features = build_state_features(state)
    shortlisted_actions = shortlist_actions(
        candidate_actions, chosen_action, top_k
    )

    rows = []
    metadata = {
        "source_json": str(record_path),
        "frame_id": record.get("frame_id"),
        "timestamp": record.get("timestamp"),
        "candidate_count_full": len(candidate_actions),
        "candidate_count_shortlist": len(shortlisted_actions),
        "label_source": label_source,
        "sample_weight": sample_weight,
    }
    for action in shortlisted_actions:
        label = int(action == chosen_action)
        row = flatten_row(
            state_features,
            build_action_features(action),
            label,
            metadata,
        )
        rows.append(row)
    return rows


def write_csv(rows, output_csv: Path):
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row})
    with open(output_csv, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_summary(summary: dict, output_summary: Path):
    output_summary.parent.mkdir(parents=True, exist_ok=True)
    with open(output_summary, "w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2)


def main():
    mode = DEFAULT_MODE
    dataset_root = default_dataset_root(mode)
    output_csv, output_summary = default_output_paths(mode)
    top_k = DEFAULT_TOP_K

    if len(sys.argv) > 1:
        first_arg = sys.argv[1]
        if first_arg in DATASET_MODES:
            mode = first_arg
            dataset_root = default_dataset_root(mode)
            output_csv, output_summary = default_output_paths(mode)
        else:
            dataset_root = Path(first_arg)
    if len(sys.argv) > 2:
        second_arg = sys.argv[2]
        if second_arg in DATASET_MODES:
            mode = second_arg
            dataset_root = default_dataset_root(mode)
            output_csv, output_summary = default_output_paths(mode)
        else:
            output_csv = Path(second_arg)
            output_summary = output_csv.with_suffix(".summary.json")
    if len(sys.argv) > 3:
        top_k = int(sys.argv[3])

    used_frames = 0
    total_frames = 0
    total_rows = 0
    positive_rows = 0
    all_rows = []
    label_source_counts = Counter()

    for json_path, record in load_records(dataset_root):
        total_frames += 1
        rows = build_rows(json_path, record, top_k, mode)
        if not rows:
            continue
        used_frames += 1
        total_rows += len(rows)
        positive_rows += sum(row["label"] for row in rows)
        label_source_counts[rows[0]["label_source"]] += 1
        all_rows.extend(rows)

    if not all_rows:
        print(f"No usable records found for mode '{mode}'.")
        return

    write_csv(all_rows, output_csv)
    summary = {
        "mode": mode,
        "dataset_root": str(dataset_root),
        "output_csv": str(output_csv),
        "total_frames_seen": total_frames,
        "frames_used": used_frames,
        "rows_written": total_rows,
        "positive_rows": positive_rows,
        "negative_rows": total_rows - positive_rows,
        "top_k_shortlist": top_k,
        "label_source_counts": dict(label_source_counts),
    }
    write_summary(summary, output_summary)

    print(f"Wrote {total_rows} rows to {output_csv}")
    print(f"Used {used_frames} frames out of {total_frames} for mode '{mode}'")


if __name__ == "__main__":
    main()
