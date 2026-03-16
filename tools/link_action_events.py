import json
import math
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clashroyalebuildabot.utils.serialization import sanitize_json_value


RAW_ROOT = (
    PROJECT_ROOT / "clashroyalebuildabot" / "debug" / "dataset" / "raw"
)
HIGH_CONFIDENCE = 0.8
LOW_CONFIDENCE = 0.55
MAX_FRAME_DELTA_SEC = 2.0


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
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event_type") == "board_clicked":
                events.append(event)
    return events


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


def frame_match_score(record, event):
    frame_ts = float(record.get("timestamp", 0.0))
    event_ts = float(event.get("timestamp", 0.0))
    time_delta = abs(frame_ts - event_ts)

    selected_card = record.get("click_selected_card")
    selected_penalty = 0.15
    if selected_card is not None:
        selected_penalty = (
            0.0 if selected_card.get("slot") == event.get("slot") else 0.4
        )
    return time_delta + selected_penalty


def event_confidence(time_delta, tile_distance):
    distance_term = min(tile_distance, 5) / 5.0
    time_term = min(time_delta, MAX_FRAME_DELTA_SEC) / MAX_FRAME_DELTA_SEC
    confidence = 1.0 - (0.55 * distance_term) - (0.45 * time_term)
    return max(0.05, confidence)


def link_session(session_dir: Path):
    frames = load_session_frames(session_dir)
    events = load_action_events(session_dir)
    if not frames or not events:
        return {"session": str(session_dir), "linked": 0, "seen_events": len(events)}

    best_per_frame = {}
    for event in events:
        event_ts = float(event.get("timestamp", 0.0))
        candidate_frames = [
            (json_path, record)
            for json_path, record in frames
            if abs(float(record.get("timestamp", 0.0)) - event_ts)
            <= MAX_FRAME_DELTA_SEC
        ]
        if not candidate_frames:
            continue

        json_path, record = min(
            candidate_frames,
            key=lambda pair: frame_match_score(pair[1], event),
        )
        best_action, tile_distance = nearest_action(record, event)
        if best_action is None:
            continue

        time_delta = abs(float(record.get("timestamp", 0.0)) - event_ts)
        confidence = event_confidence(time_delta, tile_distance)
        existing = best_per_frame.get(json_path)
        if existing is None or confidence > existing["confidence"]:
            best_per_frame[json_path] = {
                "event": event,
                "action": best_action,
                "confidence": confidence,
            }

    linked = 0
    for json_path, payload in best_per_frame.items():
        with open(json_path, encoding="utf-8") as file:
            record = json.load(file)

        record["event_action"] = payload["action"]
        record["event_action_confidence"] = payload["confidence"]
        record["event_action_source"] = payload["event"]
        if record.get("label_status") in {None, "unlabeled"}:
            if payload["confidence"] >= HIGH_CONFIDENCE:
                record["label_status"] = "event_labeled"
            elif payload["confidence"] >= LOW_CONFIDENCE:
                record["label_status"] = "event_low_confidence"
        record = sanitize_json_value(record)

        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)
        linked += 1

    return {"session": str(session_dir), "linked": linked, "seen_events": len(events)}


def main():
    target = RAW_ROOT
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])

    sessions = [target] if (target / "action_events.jsonl").exists() else sorted(
        path for path in target.iterdir() if path.is_dir()
    )

    total_linked = 0
    total_events = 0
    for session_dir in sessions:
        result = link_session(session_dir)
        total_linked += result["linked"]
        total_events += result["seen_events"]
        print(
            f"{session_dir.name}: linked {result['linked']} frames from {result['seen_events']} board_clicked events"
        )

    print(f"Total linked frames: {total_linked}")
    print(f"Total board_clicked events: {total_events}")


if __name__ == "__main__":
    main()
