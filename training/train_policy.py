import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

ARTIFACTS_DIR = PROJECT_ROOT / "training" / "artifacts"
DEFAULT_MODE = "cleaned"
DATASET_CSV = ARTIFACTS_DIR / f"imitation_dataset_{DEFAULT_MODE}.csv"

GROUP_KEY = "source_json"
LABEL_KEY = "label"
WEIGHT_KEY = "sample_weight"
IGNORE_COLUMNS = {
    "source_json",
    "timestamp",
    "frame_id",
    "label",
    "sample_weight",
    "label_source",
}
CATEGORICAL_COLUMNS = {
    "screen",
    "hand_next_card",
    "hand_slot_0_card",
    "hand_slot_1_card",
    "hand_slot_2_card",
    "hand_slot_3_card",
    "action_card",
    "action_lane",
    "label_source",
}
HASH_DIM = 512
EPOCHS = 12
LEARNING_RATE = 0.03
L2_REG = 1e-4
SEED = 7


def artifact_paths(mode: str):
    return {
        "weights": ARTIFACTS_DIR / f"policy_{mode}_weights.npz",
        "metadata": ARTIFACTS_DIR / f"policy_{mode}_metadata.json",
        "report": ARTIFACTS_DIR / f"policy_{mode}_report.json",
    }


def stable_hash(text: str) -> int:
    value = 2166136261
    for char in text:
        value ^= ord(char)
        value *= 16777619
        value &= 0xFFFFFFFF
    return value


def load_rows(csv_path: Path):
    with open(csv_path, encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)


def split_groups(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row[GROUP_KEY]].append(row)

    group_keys = sorted(grouped)
    rng = np.random.default_rng(SEED)
    rng.shuffle(group_keys)

    split_idx = max(1, int(len(group_keys) * 0.8))
    if split_idx >= len(group_keys) and len(group_keys) > 1:
        split_idx = len(group_keys) - 1

    train_keys = set(group_keys[:split_idx])
    test_keys = set(group_keys[split_idx:])
    if not test_keys:
        test_keys = train_keys

    train_rows = [row for row in rows if row[GROUP_KEY] in train_keys]
    test_rows = [row for row in rows if row[GROUP_KEY] in test_keys]
    return train_rows, test_rows


def infer_numeric_columns(rows):
    columns = [column for column in rows[0].keys() if column not in IGNORE_COLUMNS]
    numeric_columns = []
    for column in columns:
        if column in CATEGORICAL_COLUMNS:
            continue
        try:
            for row in rows[: min(len(rows), 64)]:
                float(row[column])
            numeric_columns.append(column)
        except (TypeError, ValueError):
            continue
    return sorted(numeric_columns)


def build_design_matrix(rows, numeric_columns):
    n_rows = len(rows)
    n_features = HASH_DIM + len(numeric_columns)
    matrix = np.zeros((n_rows, n_features), dtype=np.float32)
    labels = np.zeros(n_rows, dtype=np.float32)
    weights = np.ones(n_rows, dtype=np.float32)

    for row_idx, row in enumerate(rows):
        for col_idx, column in enumerate(numeric_columns):
            raw_value = row.get(column, 0)
            try:
                value = float(raw_value)
                if not np.isfinite(value):
                    value = 0.0
                matrix[row_idx, HASH_DIM + col_idx] = value
            except (TypeError, ValueError):
                matrix[row_idx, HASH_DIM + col_idx] = 0.0

        for column in CATEGORICAL_COLUMNS:
            value = row.get(column)
            if value in (None, ""):
                continue
            hash_idx = stable_hash(f"{column}={value}") % HASH_DIM
            matrix[row_idx, hash_idx] += 1.0

        labels[row_idx] = float(row[LABEL_KEY])
        try:
            weights[row_idx] = float(row.get(WEIGHT_KEY, 1.0))
        except (TypeError, ValueError):
            weights[row_idx] = 1.0

    return matrix, labels, weights


def compute_normalization(train_x, test_x, numeric_columns):
    if not numeric_columns:
        return train_x, test_x, [], []

    numeric_slice = slice(HASH_DIM, HASH_DIM + len(numeric_columns))
    train_x[:, numeric_slice] = np.nan_to_num(
        train_x[:, numeric_slice], nan=0.0, posinf=0.0, neginf=0.0
    )
    test_x[:, numeric_slice] = np.nan_to_num(
        test_x[:, numeric_slice], nan=0.0, posinf=0.0, neginf=0.0
    )
    means = train_x[:, numeric_slice].mean(axis=0)
    stds = train_x[:, numeric_slice].std(axis=0)
    stds = np.where(stds < 1e-6, 1.0, stds)

    train_x[:, numeric_slice] = (train_x[:, numeric_slice] - means) / stds
    test_x[:, numeric_slice] = (test_x[:, numeric_slice] - means) / stds
    return train_x, test_x, means.tolist(), stds.tolist()


def group_row_indices(rows):
    grouped = defaultdict(list)
    for idx, row in enumerate(rows):
        grouped[row[GROUP_KEY]].append(idx)
    return list(grouped.values())


def softmax(values):
    shifted = values - np.max(values)
    exp_values = np.exp(np.clip(shifted, -30.0, 30.0))
    total = np.sum(exp_values)
    if total <= 0:
        return np.full_like(exp_values, 1.0 / len(exp_values))
    return exp_values / total


def train_ranker(train_x, train_y, train_weights, train_groups):
    rng = np.random.default_rng(SEED)
    weights = np.zeros(train_x.shape[1], dtype=np.float32)
    bias = 0.0

    for _ in range(EPOCHS):
        shuffled_groups = list(train_groups)
        rng.shuffle(shuffled_groups)
        for group_indices in shuffled_groups:
            group_x = train_x[group_indices]
            group_y = train_y[group_indices]
            group_w = train_weights[group_indices]
            if group_x.shape[0] < 2 or group_y.sum() != 1:
                continue

            logits = group_x @ weights + bias
            probs = softmax(logits)
            row_weights = np.where(group_y > 0.5, group_w, 1.0)
            error = (probs - group_y) * row_weights

            grad_w = group_x.T @ error
            grad_b = float(error.sum())

            weights -= LEARNING_RATE * (grad_w + L2_REG * weights)
            bias -= LEARNING_RATE * grad_b

    return weights, bias


def evaluate_ranker(rows, x, y, weights, bias):
    grouped = defaultdict(list)
    for idx, row in enumerate(rows):
        grouped[row[GROUP_KEY]].append(idx)

    top1_correct = 0
    losses = []
    valid_groups = 0

    for group_indices in grouped.values():
        group_x = x[group_indices]
        group_y = y[group_indices]
        if group_x.shape[0] < 2 or group_y.sum() != 1:
            continue
        logits = group_x @ weights + bias
        probs = softmax(logits)

        chosen_idx = int(np.argmax(group_y))
        pred_idx = int(np.argmax(probs))
        top1_correct += int(chosen_idx == pred_idx)
        losses.append(-math.log(max(float(probs[chosen_idx]), 1e-9)))
        valid_groups += 1

    group_top1 = top1_correct / max(valid_groups, 1)
    mean_loss = float(np.mean(losses)) if losses else 0.0
    return group_top1, mean_loss, valid_groups


def save_model(mode, weights, bias, numeric_columns, means, stds):
    paths = artifact_paths(mode)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(
        paths["weights"],
        weights=weights,
        bias=np.array([bias], dtype=np.float32),
        means=np.array(means, dtype=np.float32),
        stds=np.array(stds, dtype=np.float32),
    )
    metadata = {
        "mode": mode,
        "model_type": "hashed_logistic_regression",
        "hash_dim": HASH_DIM,
        "categorical_columns": sorted(CATEGORICAL_COLUMNS),
        "numeric_columns": numeric_columns,
        "training_objective": "group_softmax_ranker",
        "epochs": EPOCHS,
        "learning_rate": LEARNING_RATE,
        "l2_reg": L2_REG,
    }
    with open(paths["metadata"], "w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2)
    return paths


def save_report(mode, report):
    paths = artifact_paths(mode)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(paths["report"], "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    return paths


def infer_mode_from_csv(csv_path: Path):
    stem = csv_path.stem
    if stem.endswith("_noisy"):
        return "noisy"
    if stem.endswith("_cleaned"):
        return "cleaned"
    return DEFAULT_MODE


def main():
    csv_path = DATASET_CSV
    mode = DEFAULT_MODE

    if len(sys.argv) > 1:
        csv_path = Path(sys.argv[1])
        mode = infer_mode_from_csv(csv_path)
    if len(sys.argv) > 2:
        mode = sys.argv[2]

    rows = load_rows(csv_path)
    if not rows:
        print("Dataset CSV is empty.")
        return

    train_rows, test_rows = split_groups(rows)
    numeric_columns = infer_numeric_columns(rows)

    train_x, train_y, train_weights = build_design_matrix(train_rows, numeric_columns)
    test_x, test_y, _ = build_design_matrix(test_rows, numeric_columns)
    train_x, test_x, means, stds = compute_normalization(
        train_x, test_x, numeric_columns
    )
    train_groups = group_row_indices(train_rows)

    weights, bias = train_ranker(train_x, train_y, train_weights, train_groups)
    train_top1, train_loss, train_group_count = evaluate_ranker(
        train_rows, train_x, train_y, weights, bias
    )
    test_top1, test_loss, test_group_count = evaluate_ranker(
        test_rows, test_x, test_y, weights, bias
    )

    paths = save_model(mode, weights, bias, numeric_columns, means, stds)
    report = {
        "mode": mode,
        "dataset_csv": str(csv_path),
        "train_rows": len(train_rows),
        "test_rows": len(test_rows),
        "train_groups": train_group_count,
        "test_groups": test_group_count,
        "numeric_feature_count": len(numeric_columns),
        "categorical_hash_dim": HASH_DIM,
        "train_rank_loss": train_loss,
        "test_rank_loss": test_loss,
        "train_group_top1_accuracy": train_top1,
        "test_group_top1_accuracy": test_top1,
        "model_weights_path": str(paths["weights"]),
        "model_metadata_path": str(paths["metadata"]),
    }
    save_report(mode, report)

    print(
        "Training complete."
        f" mode={mode}"
        f" test_top1={test_top1:.3f}"
        f" test_rank_loss={test_loss:.3f}"
    )
    print(f"Saved weights to {paths['weights']}")
    print(f"Saved report to {paths['report']}")


if __name__ == "__main__":
    main()
