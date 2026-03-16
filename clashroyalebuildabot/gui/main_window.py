from threading import Thread
from pathlib import Path

from loguru import logger
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QMainWindow
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QWidget

from clashroyalebuildabot import Bot
from clashroyalebuildabot.actions import ACTION_CLASS_BY_CARD_NAME
from clashroyalebuildabot.actions import DEFAULT_ACTION_CARD_NAMES
from clashroyalebuildabot.detectors import DeckDetector
from clashroyalebuildabot.emulator.emulator import Emulator
from clashroyalebuildabot.bot.bot import pause_event
from clashroyalebuildabot.gui.animations import start_play_button_animation
from clashroyalebuildabot.gui.layout_setup import PAUSE_TEXT
from clashroyalebuildabot.gui.layout_setup import PLAY_TEXT
from clashroyalebuildabot.gui.layout_setup import STOP_TEXT
from clashroyalebuildabot.gui.layout_setup import setup_tabs
from clashroyalebuildabot.gui.layout_setup import setup_top_bar
from clashroyalebuildabot.gui.styles import set_styles
from clashroyalebuildabot.utils.logger import colorize_log
from clashroyalebuildabot.utils.logger import setup_logger
from clashroyalebuildabot.gui.utils import save_config
from error_handling import WikifiedError


class MainWindow(QMainWindow):
    MODEL_ARTIFACTS_DIR = (
        Path(__file__).resolve().parents[2] / "training" / "artifacts"
    )

    def __init__(self, config, actions):
        try:
            super().__init__()
            self.config = config
            self.actions = actions
            self.bot = None
            self.bot_thread = None
            self.is_running = False

            self.setWindowTitle("Riet9 Royale Lab")
            self.setGeometry(100, 100, 900, 600)

            logo_path = Path(__file__).resolve().parents[2] / "cosmetics" / "logo.png"
            if logo_path.is_file():
                self.setWindowIcon(QIcon(str(logo_path)))
            else:
                transparent_pixmap = QPixmap(1, 1)
                transparent_pixmap.fill(Qt.GlobalColor.transparent)
                self.setWindowIcon(QIcon(transparent_pixmap))

            main_widget = QWidget(self)
            self.setCentralWidget(main_widget)
            main_layout = QVBoxLayout(main_widget)

            top_bar = setup_top_bar(self)
            tab_widget = setup_tabs(self)

            main_layout.addWidget(top_bar)
            main_layout.addWidget(tab_widget)

            set_styles(self)
            self.model_profile_dropdown.currentTextChanged.connect(
                self.refresh_model_profile_info
            )
            self.refresh_model_profile_info()
            self.refresh_saved_deck_info()
            start_play_button_animation(self)
        except Exception as e:
            raise WikifiedError("004", "Error in GUI initialization.") from e

    def log_handler_function(self, message):
        formatted_message = colorize_log(message)
        self.log_display.append(formatted_message)
        QApplication.processEvents()
        self.log_display.verticalScrollBar().setValue(
            self.log_display.verticalScrollBar().maximum()
        )

    def toggle_start_stop(self):
        if self.is_running:
            self.stop_bot()
            self.glow_animation.start()
        else:
            self.start_bot()
            self.glow_animation.stop()

    def toggle_pause_resume_and_display(self):
        if not self.bot:
            return
        if pause_event.is_set():
            self.play_pause_button.setText(PLAY_TEXT)
        else:
            self.play_pause_button.setText(PAUSE_TEXT)
        self.bot.pause_or_resume()

    def start_bot(self):
        if self.is_running:
            return
        self.update_config()
        self.is_running = True
        self.bot_thread = Thread(target=self.bot_task)
        self.bot_thread.daemon = True
        self.bot_thread.start()
        self.start_stop_button.setText(STOP_TEXT)
        self.play_pause_button.setText(PAUSE_TEXT)
        self.play_pause_button.show()
        self.server_id_label.setText("Status: Running")
        logger.info("Starting bot")

    def stop_bot(self):
        if self.bot:
            self.bot.stop()
        self.is_running = False
        self.start_stop_button.setText(PLAY_TEXT)
        self.play_pause_button.hide()
        self.server_id_label.setText("Status: Stopped")
        logger.info("Bot stopped")

    def restart_bot(self):
        if self.is_running:
            self.stop_bot()
        self.update_config()
        self.start_bot()

    def _apply_model_profile_config(self):
        policy_config = self.config.setdefault("policy", {})
        profile = self.model_profile_dropdown.currentText()
        policy_config["model_profile"] = profile

        if profile == "custom":
            return

        weights_path, metadata_path = self._resolve_model_profile_paths(profile)
        policy_config["model_weights_path"] = str(weights_path)
        policy_config["model_metadata_path"] = str(metadata_path)

    def _resolve_model_profile_paths(self, profile):
        if profile == "custom":
            policy_config = self.config.setdefault("policy", {})
            weights_path = policy_config.get("model_weights_path") or "(custom: not set)"
            metadata_path = policy_config.get("model_metadata_path") or "(custom: not set)"
            return weights_path, metadata_path

        return (
            self.MODEL_ARTIFACTS_DIR / f"policy_{profile}_weights.npz",
            self.MODEL_ARTIFACTS_DIR / f"policy_{profile}_metadata.json",
        )

    @staticmethod
    def _format_model_path_status(label, path_value):
        if isinstance(path_value, Path):
            status = "found" if path_value.exists() else "missing"
            return f"{label}: {path_value.name} ({status})"
        return f"{label}: {path_value}"

    def refresh_model_profile_info(self):
        profile = self.model_profile_dropdown.currentText()
        weights_path, metadata_path = self._resolve_model_profile_paths(profile)
        profile_label = f"Profile: {profile}"
        weights_label = self._format_model_path_status("Weights", weights_path)
        metadata_label = self._format_model_path_status("Metadata", metadata_path)

        if isinstance(weights_path, Path) and isinstance(metadata_path, Path):
            info_color = "#7fd18b" if weights_path.exists() and metadata_path.exists() else "#e6b35a"
        else:
            info_color = "#9bb4d1"

        self.model_profile_info_label.setText(
            f"{profile_label}\n{weights_label}\n{metadata_label}"
        )
        self.model_profile_info_label.setStyleSheet(f"color: {info_color};")

    def refresh_saved_deck_info(self):
        card_names = (
            self.config.get("bot", {}).get("current_deck")
            or DEFAULT_ACTION_CARD_NAMES
        )
        supported = [
            name for name in card_names if name in ACTION_CLASS_BY_CARD_NAME
        ]
        unsupported = [
            name for name in card_names if name not in ACTION_CLASS_BY_CARD_NAME
        ]
        deck_text = ", ".join(card_names)
        if unsupported:
            deck_text += " | unsupported: " + ", ".join(unsupported)
            color = "#f0b35f"
        elif len(supported) == 8:
            color = "#7fd18b"
        else:
            color = "#9bb4d1"
        self.saved_deck_label.setText(deck_text)
        self.saved_deck_label.setStyleSheet(f"color: {color};")

    def save_current_deck_from_collection(self):
        try:
            adb_config = dict(self.config.get("adb", {}))
            adb_config["use_screenrecord"] = False
            emulator = Emulator(**adb_config)
            screenshot = emulator.take_screenshot()
            detector = DeckDetector()
            card_names, confidences = detector.detect_current_deck(screenshot)
            self.config.setdefault("bot", {})["current_deck"] = card_names
            save_config(self.config)
            self.refresh_saved_deck_info()
            avg_diff = sum(confidences) / max(1, len(confidences))
            unsupported = [
                name for name in card_names if name not in ACTION_CLASS_BY_CARD_NAME
            ]
            if unsupported:
                logger.warning(
                    "Saved current deck, but some cards are not supported by actions yet: "
                    + ", ".join(unsupported)
                )
            logger.info(
                "Saved current deck from Collection: "
                + ", ".join(card_names)
                + f" (avg diff {avg_diff:.1f})"
            )
        except Exception as e:
            logger.error(f"Failed to save current deck from Collection: {e}")
            raise WikifiedError("003", "Could not save current deck.") from e

    def update_config(self) -> dict:
        self.config["visuals"][
            "save_labels"
        ] = self.save_labels_checkbox.isChecked()
        self.config["visuals"][
            "save_images"
        ] = self.save_images_checkbox.isChecked()
        self.config["visuals"][
            "show_images"
        ] = self.show_images_checkbox.isChecked()
        self.visualize_tab.update_active_state(
            self.config["visuals"]["show_images"]
        )
        self.config["bot"]["load_deck"] = self.load_deck_checkbox.isChecked()
        self.config["bot"][
            "auto_start_game"
        ] = self.auto_start_game_checkbox.isChecked()
        self.config["bot"][
            "policy_mode"
        ] = self.policy_mode_dropdown.currentText()
        self._apply_model_profile_config()
        self.refresh_model_profile_info()
        self.refresh_saved_deck_info()
        log_level_changed = (
            self.config["bot"]["log_level"]
            != self.log_level_dropdown.currentText()
        )
        self.config["bot"]["log_level"] = self.log_level_dropdown.currentText()
        if log_level_changed:
            setup_logger(self, self.config)
        self.config["ingame"]["play_action"] = round(
            float(self.play_action_delay_input.value()), 2
        )
        self.config["ingame"]["prequeue_elixir_margin"] = round(
            float(self.prequeue_elixir_margin_input.value()), 2
        )
        self.config["dataset"][
            "enabled"
        ] = self.dataset_enabled_checkbox.isChecked()
        self.config["dataset"][
            "collect_only"
        ] = self.collect_only_checkbox.isChecked()
        self.config["dataset"][
            "click_capture_enabled"
        ] = self.click_capture_checkbox.isChecked()
        self.config["adb"]["ip"] = self.adb_ip_input.text()
        self.config["adb"]["device_serial"] = self.device_serial_input.text()
        return self.config

    def bot_task(self):
        try:
            self.bot = Bot(actions=self.actions, config=self.config)
            self.bot.visualizer.frame_ready.connect(
                self.visualize_tab.update_frame
            )
            self.bot.run()
            self.stop_bot()
        except WikifiedError:
            self.stop_bot()
            raise
        except Exception as e:
            self.stop_bot()
            raise WikifiedError("003", "Bot crashed.") from e

    def append_log(self, message):
        self.log_display.append(message)
