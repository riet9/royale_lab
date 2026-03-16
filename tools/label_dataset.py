import json
import math
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PyQt6.QtCore import Qt
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QBrush
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPen
from PyQt6.QtGui import QPixmap
from PyQt6.QtGui import QShortcut
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QCheckBox
from PyQt6.QtWidgets import QComboBox
from PyQt6.QtWidgets import QFormLayout
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QListWidget
from PyQt6.QtWidgets import QListWidgetItem
from PyQt6.QtWidgets import QMainWindow
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtWidgets import QPushButton
from PyQt6.QtWidgets import QSpinBox
from PyQt6.QtWidgets import QSplitter
from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QWidget

from clashroyalebuildabot.constants import DISPLAY_HEIGHT
from clashroyalebuildabot.constants import DISPLAY_WIDTH
from clashroyalebuildabot.constants import TILE_HEIGHT
from clashroyalebuildabot.constants import TILE_INIT_X
from clashroyalebuildabot.constants import TILE_INIT_Y
from clashroyalebuildabot.constants import TILE_WIDTH


DATASET_ROOT = Path(
    r"D:\Programms\CR_bot\ClashRoyaleBuildABot-main\clashroyalebuildabot\debug\dataset\raw"
)
CURATED_ROOT = Path(
    r"D:\Programms\CR_bot\ClashRoyaleBuildABot-main\clashroyalebuildabot\debug\dataset\curated"
)
SCREENSHOT_WIDTH = 368
SCREENSHOT_HEIGHT = 652
UNKNOWN_CARD = "(unknown)"
DECK_CARDS = [
    "archers",
    "arrows",
    "fireball",
    "giant",
    "knight",
    "minions",
    "minipekka",
    "musketeer",
    "blank",
]


def load_records(dataset_root: Path):
    records = []
    for json_path in sorted(dataset_root.rglob("frame_*.json")):
        try:
            with open(json_path, encoding="utf-8") as file:
                record = json.load(file)
        except json.JSONDecodeError:
            continue

        records.append(
            {
                "json_path": json_path,
                "record": record,
            }
        )
    return records


def score_sort_key(action):
    score = action.get("heuristic_score")
    if score is None:
        return (float("-inf"),)
    if not isinstance(score, list):
        score = [score]

    normalized = []
    for value in score:
        if isinstance(value, (int, float)):
            if math.isinf(value):
                normalized.append(10**9 if value > 0 else -(10**9))
            else:
                normalized.append(value)
        else:
            normalized.append(float("-inf"))
    return tuple(normalized)


def tile_to_screenshot_point(tile_x, tile_y):
    display_x = TILE_INIT_X + (tile_x + 0.5) * TILE_WIDTH
    display_y = DISPLAY_HEIGHT - TILE_INIT_Y - (tile_y + 0.5) * TILE_HEIGHT
    screenshot_x = display_x * SCREENSHOT_WIDTH / DISPLAY_WIDTH
    screenshot_y = display_y * SCREENSHOT_HEIGHT / DISPLAY_HEIGHT
    return screenshot_x, screenshot_y


class ClickableImageLabel(QLabel):
    clicked = pyqtSignal(float, float)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._display_pixmap = None
        self._pixmap_offset_x = 0
        self._pixmap_offset_y = 0
        self._pixmap_width = 0
        self._pixmap_height = 0

    def set_display_pixmap(self, pixmap):
        self._display_pixmap = pixmap
        if pixmap is None:
            self._pixmap_offset_x = 0
            self._pixmap_offset_y = 0
            self._pixmap_width = 0
            self._pixmap_height = 0
            self.clear()
            return

        self._pixmap_width = pixmap.width()
        self._pixmap_height = pixmap.height()
        self._pixmap_offset_x = max((self.width() - self._pixmap_width) // 2, 0)
        self._pixmap_offset_y = max((self.height() - self._pixmap_height) // 2, 0)
        self.setPixmap(pixmap)

    def mousePressEvent(self, event):
        if (
            self._display_pixmap is None
            or event.button() != Qt.MouseButton.LeftButton
        ):
            return super().mousePressEvent(event)

        x = event.position().x() - self._pixmap_offset_x
        y = event.position().y() - self._pixmap_offset_y
        if not (0 <= x <= self._pixmap_width and 0 <= y <= self._pixmap_height):
            return super().mousePressEvent(event)

        screenshot_x = x * SCREENSHOT_WIDTH / self._pixmap_width
        screenshot_y = y * SCREENSHOT_HEIGHT / self._pixmap_height
        self.clicked.emit(screenshot_x, screenshot_y)
        super().mousePressEvent(event)


class DatasetLabeler(QMainWindow):
    def __init__(self, dataset_root: Path):
        super().__init__()
        self.dataset_root = dataset_root
        self.curated_root = CURATED_ROOT
        self.records = load_records(dataset_root)
        self.current_index = 0
        self.base_pixmap = None
        self.visible_actions = []
        self.filtered_actions = []
        self.last_click_point = None
        self.filtered_record_indices = []

        self.setWindowTitle("CRBAB Dataset Labeler")
        self.resize(1440, 940)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QHBoxLayout(central_widget)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)

        left_widget = QWidget()
        left_panel = QVBoxLayout(left_widget)

        middle_widget = QWidget()
        middle_panel = QVBoxLayout(middle_widget)

        right_widget = QWidget()
        right_panel = QVBoxLayout(right_widget)

        splitter.addWidget(left_widget)
        splitter.addWidget(middle_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([220, 760, 460])

        self.progress_label = QLabel()
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        left_panel.addWidget(self.progress_label)

        self.status_summary_label = QLabel()
        self.status_summary_label.setWordWrap(True)
        left_panel.addWidget(self.status_summary_label)

        self.status_legend_label = QLabel()
        self.status_legend_label.setWordWrap(True)
        self.status_legend_label.setTextFormat(Qt.TextFormat.RichText)
        left_panel.addWidget(self.status_legend_label)

        self.hide_completed_checkbox = QCheckBox("Hide completed")
        self.hide_completed_checkbox.setChecked(False)
        self.hide_completed_checkbox.stateChanged.connect(
            self.populate_records_list
        )
        left_panel.addWidget(self.hide_completed_checkbox)

        self.records_list = QListWidget()
        self.records_list.currentRowChanged.connect(self.on_record_selected)
        left_panel.addWidget(self.records_list, stretch=1)

        self.image_label = ClickableImageLabel("No image")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(720, 780)
        self.image_label.setStyleSheet("background-color: #222; color: white;")
        self.image_label.clicked.connect(self.select_nearest_action_from_click)
        middle_panel.addWidget(self.image_label, stretch=1)

        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        right_panel.addWidget(self.info_label)

        filter_layout = QFormLayout()
        right_panel.addLayout(filter_layout)

        self.card_filter = QComboBox()
        self.card_filter.currentIndexChanged.connect(self.refresh_actions_list)
        filter_layout.addRow("Card", self.card_filter)

        self.status_filter = QComboBox()
        self.status_filter.addItems(
            [
                "All statuses",
                "unlabeled",
                "bot_played",
                "rejected_bot",
                "human_action_candidate",
                "human_action_low_confidence",
                "auto_labeled",
                "auto_low_confidence",
                "click_labeled",
                "click_low_confidence",
                "event_labeled",
                "event_low_confidence",
                "manual_labeled",
                "reviewed_unlabeled",
                "skipped",
            ]
        )
        self.status_filter.currentIndexChanged.connect(
            self.populate_records_list
        )
        filter_layout.addRow("Status", self.status_filter)

        self.top_only_checkbox = QCheckBox("Show only top actions")
        self.top_only_checkbox.setChecked(True)
        self.top_only_checkbox.stateChanged.connect(self.refresh_actions_list)
        filter_layout.addRow("", self.top_only_checkbox)

        self.top_n_spinbox = QSpinBox()
        self.top_n_spinbox.setRange(1, 50)
        self.top_n_spinbox.setValue(12)
        self.top_n_spinbox.valueChanged.connect(self.refresh_actions_list)
        filter_layout.addRow("Top N", self.top_n_spinbox)

        self.actions_summary = QTextEdit()
        self.actions_summary.setReadOnly(True)
        self.actions_summary.setMaximumHeight(130)
        right_panel.addWidget(self.actions_summary)

        cards_editor_layout = QFormLayout()
        right_panel.addLayout(cards_editor_layout)

        self.next_card_edit = QComboBox()
        self._populate_card_editor_combo(self.next_card_edit)
        cards_editor_layout.addRow("Next", self.next_card_edit)

        self.hand_card_edits = []
        for idx in range(4):
            combo = QComboBox()
            self._populate_card_editor_combo(combo)
            self.hand_card_edits.append(combo)
            cards_editor_layout.addRow(f"Hand {idx}", combo)

        self.save_cards_button = QPushButton("Save Cards")
        self.save_cards_button.clicked.connect(self.save_card_corrections)
        right_panel.addWidget(self.save_cards_button)

        self.click_hint_label = QLabel(
            "Tip: click on the board image to auto-select the nearest action."
        )
        self.click_hint_label.setWordWrap(True)
        right_panel.addWidget(self.click_hint_label)

        self.shortcuts_hint_label = QLabel(
            "Shortcuts: A = Save Label, S = Accept Bot, D = Reject Bot, "
            "F = Accept Auto, X = Mark Unknown, C = Skip, Q = Previous, E = Next"
        )
        self.shortcuts_hint_label.setWordWrap(True)
        right_panel.addWidget(self.shortcuts_hint_label)

        self.actions_list = QListWidget()
        self.actions_list.currentItemChanged.connect(
            self.update_selected_action_preview
        )
        right_panel.addWidget(self.actions_list, stretch=1)

        button_row = QHBoxLayout()
        right_panel.addLayout(button_row)

        self.save_button = QPushButton("Save Label")
        self.save_button.clicked.connect(self.save_label)
        button_row.addWidget(self.save_button)

        self.accept_bot_button = QPushButton("Accept Bot")
        self.accept_bot_button.clicked.connect(self.accept_bot_label)
        button_row.addWidget(self.accept_bot_button)

        self.reject_bot_button = QPushButton("Reject Bot")
        self.reject_bot_button.clicked.connect(self.reject_bot_label)
        button_row.addWidget(self.reject_bot_button)

        self.accept_auto_button = QPushButton("Accept Auto")
        self.accept_auto_button.clicked.connect(self.accept_auto_label)
        button_row.addWidget(self.accept_auto_button)

        self.skip_button = QPushButton("Skip")
        self.skip_button.clicked.connect(self.skip_record)
        button_row.addWidget(self.skip_button)

        self.clear_button = QPushButton("Mark Unknown")
        self.clear_button.clicked.connect(self.clear_label)
        button_row.addWidget(self.clear_button)

        self.prev_button = QPushButton("Previous")
        self.prev_button.clicked.connect(self.prev_record)
        button_row.addWidget(self.prev_button)

        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self.next_record)
        button_row.addWidget(self.next_button)

        self.populate_records_list()
        self.setup_shortcuts()
        self.load_current_record()

    def setup_shortcuts(self):
        shortcut_bindings = [
            ("a", self.save_label),
            ("s", self.accept_bot_label),
            ("d", self.reject_bot_label),
            ("f", self.accept_auto_label),
            ("x", self.clear_label),
            ("c", self.skip_record),
            ("q", self.prev_record),
            ("e", self.next_record),
        ]
        self.shortcuts = []
        for key, handler in shortcut_bindings:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(handler)
            self.shortcuts.append(shortcut)

    @staticmethod
    def status_display(status):
        mapping = {
            "manual_labeled": "[L]",
            "bot_played": "[B]",
            "rejected_bot": "[R]",
            "human_action_candidate": "[H]",
            "human_action_low_confidence": "[h]",
            "reviewed_unlabeled": "[?]",
            "auto_labeled": "[A]",
            "auto_low_confidence": "[a]",
            "click_labeled": "[C]",
            "click_low_confidence": "[c]",
            "event_labeled": "[E]",
            "event_low_confidence": "[e]",
            "skipped": "[S]",
            "unlabeled": "[ ]",
        }
        return mapping.get(status, "[ ]")

    @staticmethod
    def status_colors(status):
        mapping = {
            "manual_labeled": ("#16351f", "#8ff0a4"),
            "bot_played": ("#3a2612", "#ffbe7a"),
            "rejected_bot": ("#4a1616", "#ff9c9c"),
            "human_action_candidate": ("#0f3240", "#8fe7ff"),
            "human_action_low_confidence": ("#24364a", "#b8d7ff"),
            "reviewed_unlabeled": ("#4a3a16", "#ffd86b"),
            "auto_labeled": ("#17324a", "#8ad4ff"),
            "auto_low_confidence": ("#3a2448", "#d6a6ff"),
            "click_labeled": ("#12383a", "#83f2ee"),
            "click_low_confidence": ("#4a3414", "#ffd08a"),
            "event_labeled": ("#14324a", "#8ab4ff"),
            "event_low_confidence": ("#2f2748", "#cdb8ff"),
            "skipped": ("#303030", "#bdbdbd"),
            "unlabeled": ("#1f1f1f", "#f2f2f2"),
        }
        return mapping.get(status, ("#1f1f1f", "#f2f2f2"))

    def populate_records_list(self):
        current_json = None
        if self.records and 0 <= self.current_index < len(self.records):
            current_json = self.records[self.current_index]["json_path"]

        self.records_list.blockSignals(True)
        self.records_list.clear()
        self.filtered_record_indices = []
        counts = {}
        hide_completed = self.hide_completed_checkbox.isChecked()
        selected_status = self.status_filter.currentText()
        for idx, entry in enumerate(self.records):
            record = entry["record"]
            status = record.get("label_status", "unlabeled")
            counts[status] = counts.get(status, 0) + 1
            if hide_completed and status in {
                "manual_labeled",
                "rejected_bot",
                "reviewed_unlabeled",
                "human_action_candidate",
                "human_action_low_confidence",
                "auto_labeled",
                "auto_low_confidence",
                "click_labeled",
                "click_low_confidence",
                "event_labeled",
                "event_low_confidence",
            }:
                continue
            if (
                selected_status != "All statuses"
                and status != selected_status
            ):
                continue
            label = (
                f"{self.status_display(status)} "
                f"{entry['json_path'].stem}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, idx)
            bg_color, fg_color = self.status_colors(status)
            item.setBackground(QBrush(QColor(bg_color)))
            item.setForeground(QBrush(QColor(fg_color)))
            self.records_list.addItem(item)
            self.filtered_record_indices.append(idx)

        summary_parts = [
            f"Labeled: {counts.get('manual_labeled', 0)}",
            f"Bot: {counts.get('bot_played', 0)}",
            f"Rejected: {counts.get('rejected_bot', 0)}",
            f"Human: {counts.get('human_action_candidate', 0)}",
            f"Human low: {counts.get('human_action_low_confidence', 0)}",
            f"Unknown: {counts.get('reviewed_unlabeled', 0)}",
            f"Skipped: {counts.get('skipped', 0)}",
            f"Auto: {counts.get('auto_labeled', 0)}",
            f"Auto low: {counts.get('auto_low_confidence', 0)}",
            f"Click: {counts.get('click_labeled', 0)}",
            f"Click low: {counts.get('click_low_confidence', 0)}",
            f"Event: {counts.get('event_labeled', 0)}",
            f"Event low: {counts.get('event_low_confidence', 0)}",
            f"Open: {counts.get('unlabeled', 0)}",
        ]
        self.status_summary_label.setText("\n".join(summary_parts))
        self.status_legend_label.setText(self._status_legend_html())

        target_row = 0
        if current_json is not None:
            for row, record_index in enumerate(self.filtered_record_indices):
                if self.records[record_index]["json_path"] == current_json:
                    target_row = row
                    break
        if self.filtered_record_indices:
            self.records_list.setCurrentRow(target_row)
        self.records_list.blockSignals(False)

    def load_current_record(self):
        if not self.records:
            self.progress_label.setText("No records found.")
            self.status_summary_label.setText("")
            self.info_label.setText("")
            self.actions_summary.setPlainText("")
            self.actions_list.clear()
            self.records_list.clear()
            self.image_label.setText("No data")
            return

        entry = self.records[self.current_index]
        record = entry["record"]
        self.progress_label.setText(
            f"Record {self.current_index + 1} / {len(self.records)}"
        )

        image_path = record.get("image_path")
        self.base_pixmap = None
        self.last_click_point = None
        if image_path and os.path.exists(image_path):
            self.base_pixmap = QPixmap(image_path)
            self.render_image()
        else:
            self.image_label.clear()
            self.image_label.setText("Missing image")

        state = record.get("state", {})
        numbers = state.get("numbers", {})
        cards = state.get("cards", [])
        cards_text = ", ".join(cards) if cards else "(none)"
        status = record.get("label_status", "unknown")
        scenario_tags = record.get("scenario_tags", [])
        outcome_breakdown = record.get("bot_outcome_breakdown") or {}
        self.info_label.setTextFormat(Qt.TextFormat.RichText)
        self.info_label.setText(
            "<br>".join(
                [
                    f"JSON: {entry['json_path'].name}",
                    f"Screen: {state.get('screen')}",
                    f"Cards: {cards_text}",
                    f"Ready: {state.get('ready', [])}",
                    f"Elixir: {numbers.get('elixir')}",
                    f"Scenarios: {self._scenario_tags_summary(scenario_tags)}",
                    f"Current label status: {self._status_badge_html(status)}",
                    f"Auto chosen: {self._chosen_action_summary(record.get('auto_chosen_action'))}",
                    f"Auto confidence: {record.get('auto_label_confidence', 0.0)}",
                    f"Bot chosen: {self._chosen_action_summary(record.get('bot_chosen_action'))}",
                    f"Bot mode: {record.get('bot_policy_mode', '-')}",
                    f"Bot score: {record.get('bot_decision_score', '-')}",
                    f"Bot outcome: {record.get('bot_outcome_score', '-')}",
                    f"Outcome horizon: {record.get('bot_outcome_horizon_sec', '-')}",
                    f"Outcome details: {self._bot_outcome_summary(outcome_breakdown)}",
                    f"Human chosen: {self._chosen_action_summary(record.get('human_action_candidate'))}",
                    f"Human confidence: {record.get('human_action_confidence', 0.0)}",
                    f"Click chosen: {self._chosen_action_summary(record.get('click_chosen_action'))}",
                    f"Click confidence: {record.get('click_label_confidence', 0.0)}",
                    f"Event chosen: {self._chosen_action_summary(record.get('event_action'))}",
                    f"Event confidence: {record.get('event_action_confidence', 0.0)}",
                    f"Chosen action: {self._chosen_action_summary(record.get('chosen_action'))}",
                ]
            )
        )
        self.accept_auto_button.setEnabled(
            record.get("auto_chosen_action") is not None
        )
        self.accept_bot_button.setEnabled(
            record.get("bot_chosen_action") is not None
        )

        self.populate_card_editor()
        self.populate_filters()
        self.refresh_actions_list()
        self.records_list.blockSignals(True)
        self.records_list.setCurrentRow(self.current_index)
        self.records_list.blockSignals(False)

    @staticmethod
    def _chosen_action_summary(chosen_action):
        if not chosen_action:
            return "-"
        return (
            f"{chosen_action.get('card', UNKNOWN_CARD)} "
            f"slot {chosen_action.get('slot', '?')} "
            f"@ ({chosen_action.get('tile_x', '?')}, {chosen_action.get('tile_y', '?')})"
        )

    @staticmethod
    def _scenario_tags_summary(tags):
        if not tags:
            return "-"
        return ", ".join(tags)

    @staticmethod
    def _status_badge_html(status):
        bg_color, fg_color = DatasetLabeler.status_colors(status)
        return (
            f"<span style=\"background:{bg_color}; color:{fg_color}; "
            f"padding:2px 8px; border-radius:6px; font-weight:600;\">"
            f"{status}</span>"
        )

    def _status_legend_html(self):
        statuses = [
            "manual_labeled",
            "bot_played",
            "rejected_bot",
            "human_action_candidate",
            "human_action_low_confidence",
            "auto_labeled",
            "auto_low_confidence",
            "click_labeled",
            "click_low_confidence",
            "event_labeled",
            "event_low_confidence",
            "reviewed_unlabeled",
            "skipped",
            "unlabeled",
        ]
        parts = [
            f"{self._status_badge_html(status)}"
            for status in statuses
        ]
        return " ".join(parts)

    @staticmethod
    def _bot_outcome_summary(breakdown):
        if not breakdown:
            return "-"

        parts = []
        if "damage_dealt" in breakdown:
            parts.append(f"deal {breakdown['damage_dealt']}")
        if "damage_taken" in breakdown:
            parts.append(f"take {breakdown['damage_taken']}")
        if "ally_delta" in breakdown:
            parts.append(f"ally {breakdown['ally_delta']:+}")
        if "enemy_delta" in breakdown:
            parts.append(f"enemy {breakdown['enemy_delta']:+}")
        if breakdown.get("is_spell"):
            parts.append("spell")

        return ", ".join(parts) if parts else "-"

    def populate_filters(self):
        record = self.records[self.current_index]["record"]
        cards = sorted(
            {
                action.get("card", UNKNOWN_CARD)
                for action in record.get("candidate_actions", [])
            }
        )
        preferred_action = self._preferred_action(record)
        preferred_card = (
            preferred_action.get("card")
            if preferred_action is not None
            else "All cards"
        )

        self.card_filter.blockSignals(True)
        self.card_filter.clear()
        self.card_filter.addItem("All cards")
        for card in cards:
            self.card_filter.addItem(card)
        restore_idx = self.card_filter.findText(preferred_card)
        self.card_filter.setCurrentIndex(max(restore_idx, 0))
        self.card_filter.blockSignals(False)

    @staticmethod
    def _populate_card_editor_combo(combo):
        combo.clear()
        for card in DECK_CARDS:
            combo.addItem(card)

    def populate_card_editor(self):
        record = self.records[self.current_index]["record"]
        state = record.get("state", {})
        cards = list(state.get("cards", []))

        next_card = cards[0] if len(cards) > 0 else "blank"
        self.next_card_edit.blockSignals(True)
        idx = self.next_card_edit.findText(next_card)
        self.next_card_edit.setCurrentIndex(max(idx, 0))
        self.next_card_edit.blockSignals(False)

        hand_cards = cards[1:5]
        for slot_idx, combo in enumerate(self.hand_card_edits):
            card_name = hand_cards[slot_idx] if slot_idx < len(hand_cards) else "blank"
            combo.blockSignals(True)
            idx = combo.findText(card_name)
            combo.setCurrentIndex(max(idx, 0))
            combo.blockSignals(False)

    def refresh_actions_list(self):
        if not self.records:
            return

        record = self.records[self.current_index]["record"]
        candidate_actions = list(record.get("candidate_actions", []))
        indexed_actions = [
            (idx, action) for idx, action in enumerate(candidate_actions)
        ]

        selected_card = self.card_filter.currentText()
        if selected_card and selected_card != "All cards":
            indexed_actions = [
                (idx, action)
                for idx, action in indexed_actions
                if action.get("card") == selected_card
            ]

        grouped_counts = {}
        for _, action in indexed_actions:
            card = action.get("card", UNKNOWN_CARD)
            grouped_counts[card] = grouped_counts.get(card, 0) + 1

        summary_lines = []
        for card, count in sorted(grouped_counts.items()):
            summary_lines.append(f"{card}: {count}")
        self.actions_summary.setPlainText(
            "\n".join(summary_lines) if summary_lines else "No candidate actions."
        )

        indexed_actions.sort(key=lambda item: score_sort_key(item[1]), reverse=True)
        self.filtered_actions = list(indexed_actions)

        preferred_actions = [
            self._preferred_action(record),
        ]
        preferred_index = None
        for preferred_action in preferred_actions:
            if preferred_action is None:
                continue
            preferred_index = self._nearest_action_index_in_pairs(
                indexed_actions, preferred_action
            )
            if preferred_index is not None:
                break

        if self.top_only_checkbox.isChecked():
            indexed_actions = indexed_actions[: self.top_n_spinbox.value()]
            if preferred_index is not None and all(
                original_idx != preferred_index for original_idx, _ in indexed_actions
            ):
                for original_idx, action in self.filtered_actions:
                    if original_idx == preferred_index:
                        indexed_actions.append((original_idx, action))
                        break

        self.visible_actions = indexed_actions
        self.actions_list.blockSignals(True)
        self.actions_list.clear()
        for original_idx, action in indexed_actions:
            score = action.get("heuristic_score")
            score_text = (
                f"{score}" if score is not None else "-"
            )
            text = (
                f"#{original_idx}  {action.get('card', UNKNOWN_CARD)}"
                f"  s{action.get('slot', '?')}"
                f"  @ ({action.get('tile_x', '?')}, {action.get('tile_y', '?')})"
                f"  score {score_text}"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, action)
            self.actions_list.addItem(item)
        self.actions_list.blockSignals(False)

        selected_row = None
        for preferred_action in preferred_actions:
            if preferred_action is None:
                continue
            for row in range(self.actions_list.count()):
                item = self.actions_list.item(row)
                action = item.data(Qt.ItemDataRole.UserRole)
                if action == preferred_action:
                    selected_row = row
                    break
            if selected_row is None:
                nearest_row = self._nearest_action_row(preferred_action)
                if nearest_row is not None:
                    selected_row = nearest_row
            if selected_row is not None:
                break

        if selected_row is not None:
            self.actions_list.setCurrentRow(selected_row)
        elif self.actions_list.count() > 0:
            self.actions_list.setCurrentRow(0)
        else:
            self.render_image()

    def _nearest_action_row(self, preferred_action):
        preferred_card = preferred_action.get("card")
        preferred_slot = preferred_action.get("slot")
        preferred_tile_x = preferred_action.get("tile_x")
        preferred_tile_y = preferred_action.get("tile_y")
        if (
            preferred_card is None
            or preferred_slot is None
            or preferred_tile_x is None
            or preferred_tile_y is None
        ):
            return None

        best_row = None
        best_distance = None
        for row in range(self.actions_list.count()):
            item = self.actions_list.item(row)
            action = item.data(Qt.ItemDataRole.UserRole)
            if (
                action.get("card") != preferred_card
                or action.get("slot") != preferred_slot
            ):
                continue
            distance = abs(action.get("tile_x", 0) - preferred_tile_x) + abs(
                action.get("tile_y", 0) - preferred_tile_y
            )
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_row = row
        return best_row

    @staticmethod
    def _preferred_action(record):
        return (
            record.get("chosen_action")
            or record.get("human_action_candidate")
            or record.get("bot_chosen_action")
            or record.get("event_action")
            or record.get("auto_chosen_action")
            or record.get("click_chosen_action")
        )

    @staticmethod
    def _action_distance(lhs, rhs):
        if lhs.get("card") != rhs.get("card") or lhs.get("slot") != rhs.get("slot"):
            return None
        return abs(lhs.get("tile_x", 0) - rhs.get("tile_x", 0)) + abs(
            lhs.get("tile_y", 0) - rhs.get("tile_y", 0)
        )

    def _nearest_action_index_in_pairs(self, action_pairs, preferred_action):
        best_index = None
        best_distance = None
        for original_idx, action in action_pairs:
            distance = self._action_distance(action, preferred_action)
            if distance is None:
                continue
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_index = original_idx
        return best_index

    def render_image(self, selected_action=None):
        if self.base_pixmap is None:
            return

        pixmap = QPixmap(self.base_pixmap)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.last_click_point is not None:
            click_x, click_y = self.last_click_point
            click_pen = QPen(QColor("#00c2ff"), 4)
            painter.setPen(click_pen)
            painter.drawEllipse(round(click_x) - 12, round(click_y) - 12, 24, 24)

        if selected_action is not None:
            x, y = tile_to_screenshot_point(
                selected_action["tile_x"], selected_action["tile_y"]
            )
            outer_pen = QPen(QColor("#ff2d55"), 6)
            painter.setPen(outer_pen)
            painter.drawEllipse(round(x) - 18, round(y) - 18, 36, 36)
            painter.fillRect(round(x) - 2, round(y) - 22, 4, 44, QColor("#ff2d55"))
            painter.fillRect(round(x) - 22, round(y) - 2, 44, 4, QColor("#ff2d55"))
        painter.end()

        scaled = pixmap.scaled(
            self.image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_label.set_display_pixmap(scaled)

    def update_selected_action_preview(self):
        selected = self.actions_list.currentItem()
        if selected is None:
            self.render_image()
            return
        action = selected.data(Qt.ItemDataRole.UserRole)
        self.render_image(action)

    def select_nearest_action_from_click(self, screenshot_x, screenshot_y):
        if not self.filtered_actions:
            return

        self.last_click_point = (screenshot_x, screenshot_y)
        best_idx = None
        best_distance = None
        for original_idx, action in self.filtered_actions:
            action_x, action_y = tile_to_screenshot_point(
                action["tile_x"], action["tile_y"]
            )
            distance = math.hypot(action_x - screenshot_x, action_y - screenshot_y)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_idx = original_idx

        if best_idx is None:
            self.render_image()
            return

        visible_row = None
        for row in range(self.actions_list.count()):
            item = self.actions_list.item(row)
            if item.text().startswith(f"#{best_idx}  "):
                visible_row = row
                break

        if visible_row is None and self.top_only_checkbox.isChecked():
            self.top_only_checkbox.setChecked(False)
            for row in range(self.actions_list.count()):
                item = self.actions_list.item(row)
                if item.text().startswith(f"#{best_idx}  "):
                    visible_row = row
                    break

        if visible_row is not None:
            self.actions_list.setCurrentRow(visible_row)
        else:
            self.render_image()

    def _write_record(self, record):
        entry = self.records[self.current_index]
        with open(entry["json_path"], "w", encoding="utf-8") as file:
            json.dump(record, file, indent=2)
        entry["record"] = record
        self.populate_records_list()
        self.load_current_record()

    def _curated_json_path(self, raw_json_path: Path):
        try:
            relative_path = raw_json_path.relative_to(self.dataset_root)
        except ValueError:
            relative_path = Path(raw_json_path.name)
        return self.curated_root / relative_path

    def _write_curated_record(
        self, raw_record, chosen_action, label_status, annotation_source
    ):
        raw_json_path = self.records[self.current_index]["json_path"]
        curated_json_path = self._curated_json_path(raw_json_path)
        curated_json_path.parent.mkdir(parents=True, exist_ok=True)

        curated_record = dict(raw_record)
        curated_record["source_json"] = str(raw_json_path)
        curated_record["chosen_action"] = chosen_action
        curated_record["label_status"] = label_status
        curated_record["annotation_source"] = annotation_source

        with open(curated_json_path, "w", encoding="utf-8") as file:
            json.dump(curated_record, file, indent=2)

    def save_card_corrections(self):
        record = dict(self.records[self.current_index]["record"])
        state = dict(record.get("state", {}))
        cards = list(state.get("cards", []))
        while len(cards) < 5:
            cards.append("blank")

        old_cards = list(cards)
        cards[0] = self.next_card_edit.currentText()
        for idx, combo in enumerate(self.hand_card_edits, start=1):
            cards[idx] = combo.currentText()

        state["cards"] = cards
        record["state"] = state
        record["cards_corrected"] = True

        slot_card_updates = {}
        for idx in range(1, min(len(cards), 5)):
            old_card = old_cards[idx] if idx < len(old_cards) else "blank"
            new_card = cards[idx]
            if old_card != new_card:
                slot_card_updates[idx - 1] = new_card

        if slot_card_updates:
            updated_actions = []
            for action in record.get("candidate_actions", []):
                updated_action = dict(action)
                slot = updated_action.get("slot")
                if slot in slot_card_updates:
                    updated_action["card"] = slot_card_updates[slot]
                updated_actions.append(updated_action)
            record["candidate_actions"] = updated_actions

            for field_name in [
                "chosen_action",
                "human_action_candidate",
                "bot_chosen_action",
                "auto_chosen_action",
                "click_chosen_action",
                "event_action",
            ]:
                action = record.get(field_name)
                if not action:
                    continue
                updated_action = dict(action)
                slot = updated_action.get("slot")
                if slot in slot_card_updates:
                    updated_action["card"] = slot_card_updates[slot]
                    record[field_name] = updated_action

        self._write_record(record)

    def save_label(self):
        selected = self.actions_list.currentItem()
        if selected is None:
            QMessageBox.warning(self, "No selection", "Choose an action first.")
            return

        action = selected.data(Qt.ItemDataRole.UserRole)
        record = dict(self.records[self.current_index]["record"])
        record["chosen_action"] = action
        record["label_status"] = "manual_labeled"
        record["annotation_source"] = "manual"
        self._write_curated_record(
            record,
            chosen_action=action,
            label_status="manual_labeled",
            annotation_source="manual",
        )
        self._write_record(record)
        self.next_record()

    def accept_auto_label(self):
        record = dict(self.records[self.current_index]["record"])
        auto_action = record.get("auto_chosen_action")
        if auto_action is None:
            QMessageBox.warning(
                self, "No auto label", "There is no auto-labeled action to accept."
            )
            return

        record["chosen_action"] = auto_action
        record["label_status"] = "manual_labeled"
        record["annotation_source"] = "accepted_auto"
        self._write_curated_record(
            record,
            chosen_action=auto_action,
            label_status="manual_labeled",
            annotation_source="accepted_auto",
        )
        self._write_record(record)
        self.next_record()

    def accept_bot_label(self):
        record = dict(self.records[self.current_index]["record"])
        bot_action = record.get("bot_chosen_action")
        if bot_action is None:
            QMessageBox.warning(
                self, "No bot label", "There is no bot action to accept."
            )
            return

        record["chosen_action"] = bot_action
        record["label_status"] = "manual_labeled"
        record["annotation_source"] = "accepted_bot"
        self._write_curated_record(
            record,
            chosen_action=bot_action,
            label_status="manual_labeled",
            annotation_source="accepted_bot",
        )
        self._write_record(record)
        self.next_record()

    def reject_bot_label(self):
        record = dict(self.records[self.current_index]["record"])
        bot_action = record.get("bot_chosen_action")
        if bot_action is None:
            QMessageBox.warning(
                self, "No bot label", "There is no bot action to reject."
            )
            return

        record["chosen_action"] = None
        record["label_status"] = "rejected_bot"
        record["annotation_source"] = "rejected_bot"
        record["rejected_action"] = bot_action
        self._write_curated_record(
            record,
            chosen_action=None,
            label_status="rejected_bot",
            annotation_source="rejected_bot",
        )
        self._write_record(record)
        self.next_record()

    def clear_label(self):
        record = dict(self.records[self.current_index]["record"])
        record["chosen_action"] = None
        record["label_status"] = "reviewed_unlabeled"
        record["annotation_source"] = "manual_unknown"
        self._write_curated_record(
            record,
            chosen_action=None,
            label_status="reviewed_unlabeled",
            annotation_source="manual_unknown",
        )
        self._write_record(record)
        self.next_record()

    def skip_record(self):
        record = dict(self.records[self.current_index]["record"])
        if record.get("label_status") == "unlabeled":
            record["label_status"] = "skipped"
            record["annotation_source"] = "manual_skip"
            self._write_curated_record(
                record,
                chosen_action=record.get("chosen_action"),
                label_status="skipped",
                annotation_source="manual_skip",
            )
            self._write_record(record)
        self.next_record()

    def next_record(self):
        if not self.records:
            return
        if self.filtered_record_indices:
            try:
                current_filtered_pos = self.filtered_record_indices.index(
                    self.current_index
                )
            except ValueError:
                current_filtered_pos = -1

            if current_filtered_pos + 1 < len(self.filtered_record_indices):
                self.current_index = self.filtered_record_indices[
                    current_filtered_pos + 1
                ]
                self.load_current_record()
                return

        self.current_index = min(self.current_index + 1, len(self.records) - 1)
        self.load_current_record()

    def prev_record(self):
        if not self.records:
            return
        if self.filtered_record_indices:
            try:
                current_filtered_pos = self.filtered_record_indices.index(
                    self.current_index
                )
            except ValueError:
                current_filtered_pos = len(self.filtered_record_indices)

            if current_filtered_pos - 1 >= 0:
                self.current_index = self.filtered_record_indices[
                    current_filtered_pos - 1
                ]
                self.load_current_record()
                return

        self.current_index = max(self.current_index - 1, 0)
        self.load_current_record()

    def on_record_selected(self, row):
        if row < 0 or row >= len(self.filtered_record_indices):
            return
        selected_index = self.filtered_record_indices[row]
        if selected_index == self.current_index:
            return
        self.current_index = selected_index
        self.load_current_record()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_selected_action_preview()


def main():
    dataset_root = DATASET_ROOT
    if len(sys.argv) > 1:
        dataset_root = Path(sys.argv[1])

    app = QApplication(sys.argv)
    window = DatasetLabeler(dataset_root)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
