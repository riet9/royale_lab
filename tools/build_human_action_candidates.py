import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clashroyalebuildabot.utils.serialization import sanitize_json_value


RAW_ROOT = (
    PROJECT_ROOT / "clashroyalebuildabot" / "debug" / "dataset" / "raw"
)
HIGH_CONFIDENCE = 0.78
LOW_CONFIDENCE = 0.58
FRAME_WINDOW_BEFORE_SEC = 1.0
FRAME_WINDOW_AFTER_SEC = 1.5
PAIR_MAX_GAP_SEC = 8.0
HUMAN_CANDIDATES_FILENAME = "human_action_candidates.jsonl"


def load_session_frames(session_dir: Path):
    frames = []
    for json_path in sorted(session_dir.glob("frame_*.json")):
        try:
            with open(json_path, encoding="utf-8") as file:
                record = json.load(file)
        except json.JSONDecodeError:
            continue
        frames.append((json_path, record))
    return frames


def load_action_events(session_dir: Path):
    events_path = session_dir / "action_events.jsonl"
    if not events_path.exists():
        return []

    events = []
    with open(events_path, encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def session_already_processed(session_dir: Path):
    return (session_dir / HUMAN_CANDIDATES_FILENAME).exists()


def pair_human_actions(events):
    actions = []
    selected_event = None
    action_id = 0

    for event in events:
        event_type = event.get("event_type")
        if event_type == "card_selected":
            selected_event = event
            continue

        if event_type != "board_clicked" or selected_event is None:
            continue

        if selected_event.get("slot") != event.get("slot"):
            continue

        if float(event.get("timestamp", 0.0)) - float(
            selected_event.get("timestamp", 0.0)
        ) > PAIR_MAX_GAP_SEC:
            selected_event = None
            continue

        action_id += 1
        actions.append(
            {
                "action_id": f"human_{action_id:05d}",
                "selected_event": selected_event,
                "board_event": event,
            }
        )
        selected_event = None
    return actions


def card_name_at_slot(record, slot):
    state = record.get("state", {})
    cards = state.get("cards", [])
    card_idx = int(slot) + 1
    if 0 <= card_idx < len(cards):
        return cards[card_idx]
    return None


def frame_score(record, selected_event, board_event):
    frame_ts = float(record.get("timestamp", 0.0))
    selected_ts = float(selected_event.get("timestamp", 0.0))
    event_ts = float(board_event.get("timestamp", 0.0))
    time_delta = abs(frame_ts - event_ts)

    selected_card = record.get("click_selected_card")
    selected_bonus = 0.0
    if selected_card is not None:
        if selected_card.get("slot") == board_event.get("slot"):
            selected_bonus = -0.15
        else:
            selected_bonus = 0.25

    in_game_bonus = -0.1 if record.get("state", {}).get("screen") == "in_game" else 0.3
    between_bonus = -0.12 if selected_ts <= frame_ts <= event_ts + 0.25 else 0.12
    return time_delta + selected_bonus + in_game_bonus + between_bonus


def confidence_score(
    time_delta,
    tile_distance,
    frame_record,
    selected_event,
    board_event,
    matched_action,
):
    time_term = max(0.0, 1.0 - min(time_delta, 1.5) / 1.5)
    tile_term = max(0.0, 1.0 - min(tile_distance, 6) / 6.0)

    selected_card = frame_record.get("click_selected_card")
    selected_term = 0.0
    if selected_card is not None:
        selected_term = (
            1.0 if selected_card.get("slot") == board_event.get("slot") else 0.0
        )

    slot_card_name = card_name_at_slot(frame_record, board_event.get("slot"))
    card_term = 0.0
    if slot_card_name and matched_action is not None:
        card_term = 1.0 if slot_card_name == matched_action.get("card") else 0.0

    frame_ts = float(frame_record.get("timestamp", 0.0))
    selected_ts = float(selected_event.get("timestamp", 0.0))
    board_ts = float(board_event.get("timestamp", 0.0))
    between_term = 1.0 if selected_ts <= frame_ts <= board_ts + 0.25 else 0.0

    return (
        0.35 * time_term
        + 0.25 * tile_term
        + 0.15 * selected_term
        + 0.15 * card_term
        + 0.10 * between_term
    )


def best_frame_action_pair(nearby_frames, selected_event, board_event):
    best = None
    for json_path, record in nearby_frames:
        matched_action, tile_distance = nearest_action(record, board_event)
        if matched_action is None:
            continue
        score = frame_score(record, selected_event, board_event)
        slot_card_name = card_name_at_slot(record, board_event.get("slot"))
        if slot_card_name == matched_action.get("card"):
            score -= 0.15
        elif slot_card_name not in (None, "blank"):
            score += 0.1

        candidate = (score, json_path, record, matched_action, tile_distance)
        if best is None or candidate[0] < best[0]:
            best = candidate
    return best


def nearest_action(record, event):
    slot = event.get("slot")
    slot_actions = [
        action
        for action in record.get("candidate_actions", [])
        if action.get("slot") == slot
    ]
    if not slot_actions:
        return None, None

    best_action = min(
        slot_actions,
        key=lambda action: abs(action.get("tile_x", 0) - event.get("tile_x", 0))
        + abs(action.get("tile_y", 0) - event.get("tile_y", 0)),
    )
    distance = abs(best_action.get("tile_x", 0) - event.get("tile_x", 0)) + abs(
        best_action.get("tile_y", 0) - event.get("tile_y", 0)
    )
    return best_action, distance


def build_candidates_for_session(session_dir: Path, force=False):
    if session_already_processed(session_dir) and not force:
        return {
            "session": str(session_dir),
            "actions": 0,
            "linked": 0,
            "skipped": True,
        }

    frames = load_session_frames(session_dir)
    events = load_action_events(session_dir)
    human_actions = pair_human_actions(events)
    if not frames or not human_actions:
        return {
            "session": str(session_dir),
            "actions": 0,
            "linked": 0,
            "skipped": False,
        }

    frame_lookup = {json_path: record for json_path, record in frames}
    candidates = []
    linked = 0

    for action in human_actions:
        selected_event = action["selected_event"]
        board_event = action["board_event"]
        event_ts = float(board_event.get("timestamp", 0.0))
        nearby_frames = [
            (json_path, record)
            for json_path, record in frames
            if (event_ts - FRAME_WINDOW_BEFORE_SEC)
            <= float(record.get("timestamp", 0.0))
            <= (event_ts + FRAME_WINDOW_AFTER_SEC)
        ]
        if not nearby_frames:
            continue

        best_pair = best_frame_action_pair(nearby_frames, selected_event, board_event)
        if best_pair is None:
            continue
        _, best_frame_path, best_frame_record, best_action, tile_distance = best_pair

        time_delta = abs(float(best_frame_record.get("timestamp", 0.0)) - event_ts)
        confidence = confidence_score(
            time_delta,
            tile_distance,
            best_frame_record,
            selected_event,
            board_event,
            best_action,
        )

        nearby_jsons = [
            str(path)
            for path, _ in sorted(
                nearby_frames,
                key=lambda pair: abs(float(pair[1].get("timestamp", 0.0)) - event_ts),
            )[:5]
        ]
        candidate = {
            "action_id": action["action_id"],
            "selected_event": selected_event,
            "board_event": board_event,
            "candidate_action": best_action,
            "matched_frame_json": str(best_frame_path),
            "matched_frame_image": best_frame_record.get("image_path"),
            "nearby_frames": nearby_jsons,
            "confidence": confidence,
            "time_delta_sec": time_delta,
            "tile_distance": tile_distance,
            "slot_card_name": card_name_at_slot(best_frame_record, board_event.get("slot")),
        }
        candidates.append(candidate)

        frame_record = dict(frame_lookup[best_frame_path])
        frame_record["human_action_id"] = action["action_id"]
        frame_record["human_action_candidate"] = best_action
        frame_record["human_action_confidence"] = confidence
        frame_record["human_action_source"] = {
            "selected_event": selected_event,
            "board_event": board_event,
            "nearby_frames": nearby_jsons,
            "time_delta_sec": time_delta,
            "tile_distance": tile_distance,
            "slot_card_name": card_name_at_slot(best_frame_record, board_event.get("slot")),
        }
        if frame_record.get("label_status") in {None, "unlabeled"}:
            if confidence >= HIGH_CONFIDENCE:
                frame_record["label_status"] = "human_action_candidate"
            elif confidence >= LOW_CONFIDENCE:
                frame_record["label_status"] = "human_action_low_confidence"

        frame_record = sanitize_json_value(frame_record)
        with open(best_frame_path, "w", encoding="utf-8") as file:
            json.dump(frame_record, file, indent=2)
        linked += 1

    candidates_path = session_dir / HUMAN_CANDIDATES_FILENAME
    with open(candidates_path, "w", encoding="utf-8") as file:
        for candidate in candidates:
            file.write(json.dumps(sanitize_json_value(candidate), ensure_ascii=False) + "\n")

    return {
        "session": str(session_dir),
        "actions": len(human_actions),
        "linked": linked,
        "skipped": False,
    }


def main():
    target = RAW_ROOT
    force = False
    if len(sys.argv) > 1:
        for arg in sys.argv[1:]:
            if arg == "--force":
                force = True
            else:
                target = Path(arg)

    sessions = [target] if (target / "action_events.jsonl").exists() else sorted(
        path for path in target.iterdir() if path.is_dir()
    )

    total_actions = 0
    total_linked = 0
    total_skipped = 0
    for session_dir in sessions:
        result = build_candidates_for_session(session_dir, force=force)
        if result["skipped"]:
            total_skipped += 1
            print(f"{session_dir.name}: skipped (human action candidates already exist)")
            continue
        total_actions += result["actions"]
        total_linked += result["linked"]
        print(
            f"{session_dir.name}: built {result['linked']} human action candidates from {result['actions']} paired human actions"
        )

    print(f"Total paired human actions: {total_actions}")
    print(f"Total linked human action candidates: {total_linked}")
    print(f"Total skipped sessions: {total_skipped}")


if __name__ == "__main__":
    main()
