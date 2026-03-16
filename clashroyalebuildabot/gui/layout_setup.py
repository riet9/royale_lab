import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QLinearGradient
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QCheckBox
from PyQt6.QtWidgets import QComboBox
from PyQt6.QtWidgets import QDoubleSpinBox
from PyQt6.QtWidgets import QFormLayout
from PyQt6.QtWidgets import QFrame
from PyQt6.QtWidgets import QGridLayout
from PyQt6.QtWidgets import QGroupBox
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QLineEdit
from PyQt6.QtWidgets import QPushButton
from PyQt6.QtWidgets import QTabWidget
from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QWidget

from clashroyalebuildabot.constants import SRC_DIR
from clashroyalebuildabot.gui.gameplay_widget import ImageStreamWindow
from clashroyalebuildabot.gui.utils import save_config

PLAY_TEXT = ">"
PAUSE_TEXT = "||"
STOP_TEXT = "[]"
COSMETICS_DIR = os.path.normpath(os.path.join(SRC_DIR, "..", "cosmetics"))
HERO_BACKGROUND_PATH = os.path.join(COSMETICS_DIR, "background.png")
HERO_LOGO_PATH = os.path.join(COSMETICS_DIR, "logo.png")


class HeroFrame(QFrame):
    def __init__(self, background_path):
        super().__init__()
        self._background = QPixmap(background_path) if os.path.isfile(background_path) else None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._background and not self._background.isNull():
            scaled = self._background.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        else:
            painter.fillRect(self.rect(), QColor("#10202f"))

        overlay = QLinearGradient(0, 0, self.width(), self.height())
        overlay.setColorAt(0.0, QColor(10, 18, 28, 180))
        overlay.setColorAt(0.4, QColor(8, 16, 25, 145))
        overlay.setColorAt(1.0, QColor(7, 13, 20, 205))
        painter.fillRect(self.rect(), overlay)

        super().paintEvent(event)


def setup_top_bar(main_window):
    top_bar = HeroFrame(HERO_BACKGROUND_PATH)
    top_bar.setObjectName("topBar")
    top_bar_layout = QHBoxLayout(top_bar)
    top_bar_layout.setContentsMargins(28, 26, 28, 26)
    top_bar_layout.setSpacing(22)

    logo_text_layout = QHBoxLayout()
    logo_text_layout.setSpacing(22)

    logo_label = QLabel()

    if os.path.isfile(HERO_LOGO_PATH):
        logo_pixmap = QPixmap(HERO_LOGO_PATH).scaled(
            156,
            156,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        logo_label.setPixmap(logo_pixmap)
    logo_label.setFixedSize(156, 156)
    logo_label.setObjectName("heroLogo")
    logo_text_layout.addWidget(logo_label)

    text_layout = QVBoxLayout()
    text_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
    text_layout.setSpacing(6)

    eyebrow = QLabel("RIET9 ROYALE LAB")
    eyebrow.setObjectName("eyebrowLabel")
    text_layout.addWidget(eyebrow)

    server_name = QLabel("Riet9 Arena Console")
    server_name.setObjectName("heroTitle")
    text_layout.addWidget(server_name)

    subtitle = QLabel(
        "A custom Clash Royale bot workspace for live vision, tactical testing, deck capture, and faster iteration."
    )
    subtitle.setObjectName("heroSubtitle")
    subtitle.setWordWrap(True)
    text_layout.addWidget(subtitle)

    chip_row = QHBoxLayout()
    chip_row.setSpacing(8)
    for chip_text in ("Live Vision", "Deck Capture", "Tactical Core"):
        chip = QLabel(chip_text)
        chip.setObjectName("heroChip")
        chip_row.addWidget(chip)
    chip_row.addStretch()
    text_layout.addLayout(chip_row)

    url = "https://github.com/riet9"
    server_details = QLabel(f'<a href="{url}">{url}</a>')
    server_details.setOpenExternalLinks(True)
    server_details.setObjectName("repoLink")
    text_layout.addWidget(server_details)

    main_window.server_id_label = QLabel("Status: Stopped")
    main_window.server_id_label.setObjectName("statusBadge")
    text_layout.addWidget(main_window.server_id_label)

    logo_text_layout.addLayout(text_layout)

    brand_shell = QFrame()
    brand_shell.setObjectName("brandShell")
    brand_shell_layout = QHBoxLayout(brand_shell)
    brand_shell_layout.setContentsMargins(16, 16, 16, 16)
    brand_shell_layout.setSpacing(0)
    brand_shell_layout.addLayout(logo_text_layout)

    top_bar_layout.addWidget(brand_shell, stretch=3)

    info_panel = QFrame()
    info_panel.setObjectName("infoPanel")
    info_panel_layout = QVBoxLayout(info_panel)
    info_panel_layout.setContentsMargins(18, 16, 18, 16)
    info_panel_layout.setSpacing(8)

    info_title = QLabel("Operator Notes")
    info_title.setObjectName("infoPanelTitle")
    info_panel_layout.addWidget(info_title)

    info_body = QLabel(
        "Use fast gameplay mode for live matches, then switch to visualizer and dataset logging only when you want to inspect failures."
    )
    info_body.setObjectName("infoPanelBody")
    info_body.setWordWrap(True)
    info_panel_layout.addWidget(info_body)

    helper_note = QLabel("Built for rapid deck iteration and bot debugging.")
    helper_note.setObjectName("infoPanelHint")
    helper_note.setWordWrap(True)
    info_panel_layout.addWidget(helper_note)

    top_bar_layout.addWidget(info_panel, stretch=2)

    button_layout = QHBoxLayout()
    button_layout.setAlignment(Qt.AlignmentFlag.AlignRight)
    button_layout.setSpacing(12)

    main_window.play_pause_button = QPushButton(PAUSE_TEXT)
    main_window.play_pause_button.setFont(QFont("Arial", 16))
    main_window.play_pause_button.setObjectName("secondaryRoundButton")
    main_window.play_pause_button.clicked.connect(
        main_window.toggle_pause_resume_and_display
    )

    button_layout.addWidget(main_window.play_pause_button)
    main_window.play_pause_button.hide()

    main_window.start_stop_button = QPushButton(PLAY_TEXT)
    main_window.start_stop_button.setFont(QFont("Arial", 16))
    main_window.start_stop_button.setObjectName("primaryRoundButton")
    main_window.start_stop_button.clicked.connect(
        main_window.toggle_start_stop
    )

    button_layout.addWidget(main_window.start_stop_button)

    top_bar_layout.addStretch()
    top_bar_layout.addLayout(button_layout)

    return top_bar


def setup_tabs(main_window):
    tab_widget = QTabWidget()
    tab_widget.setObjectName("mainTabs")

    logs_tab = QWidget()
    logs_layout = QVBoxLayout(logs_tab)
    logs_layout.setContentsMargins(16, 16, 16, 16)
    main_window.log_display = QTextEdit()
    main_window.log_display.setReadOnly(True)
    main_window.log_display.setObjectName("logDisplay")
    logs_layout.addWidget(main_window.log_display)
    tab_widget.addTab(logs_tab, "Logs")

    main_window.visualize_tab = ImageStreamWindow()
    main_window.visualize_tab.update_active_state(
        main_window.config["visuals"]["show_images"]
    )
    tab_widget.addTab(main_window.visualize_tab, "Visualize")

    settings_tab = QWidget()
    settings_layout = QGridLayout(settings_tab)
    settings_layout.setContentsMargins(18, 18, 18, 18)
    settings_layout.setHorizontalSpacing(18)
    settings_layout.setVerticalSpacing(18)

    bot_group = QGroupBox("Bot ")
    bot_group.setObjectName("settingsCard")
    bot_layout = QFormLayout()
    bot_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    bot_layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)
    bot_layout.setHorizontalSpacing(12)
    bot_layout.setVerticalSpacing(10)
    main_window.log_level_dropdown = QComboBox()
    main_window.log_level_dropdown.addItems(
        ["INFO", "DEBUG", "WARNING", "ERROR", "CRITICAL"]
    )
    main_window.log_level_dropdown.setCurrentText(
        main_window.config["bot"]["log_level"]
    )
    bot_layout.addRow("Log Level:", main_window.log_level_dropdown)

    main_window.policy_mode_dropdown = QComboBox()
    main_window.policy_mode_dropdown.addItems(["heuristic", "model"])
    main_window.policy_mode_dropdown.setCurrentText(
        main_window.config["bot"].get("policy_mode", "heuristic")
    )
    bot_layout.addRow("Policy Mode:", main_window.policy_mode_dropdown)

    main_window.model_profile_dropdown = QComboBox()
    main_window.model_profile_dropdown.addItems(["cleaned", "noisy", "custom"])
    main_window.model_profile_dropdown.setCurrentText(
        main_window.config.get("policy", {}).get("model_profile", "cleaned")
    )
    bot_layout.addRow("Model Profile:", main_window.model_profile_dropdown)

    main_window.model_profile_info_label = QLabel("")
    main_window.model_profile_info_label.setWordWrap(True)
    main_window.model_profile_info_label.setStyleSheet("color: #9bb4d1;")
    bot_layout.addRow("Model Files:", main_window.model_profile_info_label)

    main_window.saved_deck_label = QLabel("Saved deck: not set")
    main_window.saved_deck_label.setWordWrap(True)
    main_window.saved_deck_label.setObjectName("savedDeckLabel")
    bot_layout.addRow("Saved Deck:", main_window.saved_deck_label)

    main_window.save_current_deck_button = QPushButton("Save Current Deck")
    main_window.save_current_deck_button.setObjectName("accentButton")
    main_window.save_current_deck_button.clicked.connect(
        main_window.save_current_deck_from_collection
    )
    bot_layout.addRow("Deck Capture:", main_window.save_current_deck_button)

    main_window.adb_ip_input = QLineEdit()
    main_window.adb_ip_input.setText(main_window.config["adb"]["ip"])
    main_window.device_serial_input = QLineEdit()
    main_window.device_serial_input.setText(
        main_window.config["adb"]["device_serial"]
    )
    bot_layout.addRow("ADB IP Address:", main_window.adb_ip_input)
    bot_layout.addRow("Device Serial:", main_window.device_serial_input)

    bot_group.setLayout(bot_layout)

    visuals_group = QGroupBox("Visuals Settings")
    visuals_group.setObjectName("settingsCard")
    visuals_layout = QFormLayout()
    visuals_layout.setVerticalSpacing(10)
    main_window.save_labels_checkbox = QCheckBox(
        "Save labels to /debug folder"
    )
    main_window.save_labels_checkbox.setChecked(
        main_window.config["visuals"]["save_labels"]
    )
    main_window.save_images_checkbox = QCheckBox(
        "Save labeled images to /debug folder"
    )
    main_window.save_images_checkbox.setChecked(
        main_window.config["visuals"]["save_images"]
    )
    main_window.show_images_checkbox = QCheckBox("Enable visualizer")
    main_window.show_images_checkbox.setChecked(
        main_window.config["visuals"]["show_images"]
    )
    visuals_layout.addRow(main_window.save_labels_checkbox)
    visuals_layout.addRow(main_window.save_images_checkbox)
    visuals_layout.addRow(main_window.show_images_checkbox)
    visuals_group.setLayout(visuals_layout)

    dataset_group = QGroupBox("Dataset Settings")
    dataset_group.setObjectName("settingsCard")
    dataset_layout = QFormLayout()
    dataset_layout.setVerticalSpacing(10)

    main_window.dataset_enabled_checkbox = QCheckBox("Enable dataset logging")
    main_window.dataset_enabled_checkbox.setChecked(
        main_window.config["dataset"]["enabled"]
    )
    dataset_layout.addRow(main_window.dataset_enabled_checkbox)

    main_window.collect_only_checkbox = QCheckBox("Collect only")
    main_window.collect_only_checkbox.setChecked(
        main_window.config["dataset"]["collect_only"]
    )
    dataset_layout.addRow(main_window.collect_only_checkbox)

    main_window.click_capture_checkbox = QCheckBox("Enable click capture")
    main_window.click_capture_checkbox.setChecked(
        main_window.config["dataset"]["click_capture_enabled"]
    )
    dataset_layout.addRow(main_window.click_capture_checkbox)

    dataset_group.setLayout(dataset_layout)

    save_config_group = QGroupBox()
    save_config_group.setObjectName("settingsCard")
    save_config_layout = QHBoxLayout()
    save_config_button = QPushButton("Save config to file")
    save_config_button.setObjectName("accentButton")
    save_config_button.clicked.connect(
        lambda: save_config(main_window.update_config())
    )
    save_config_layout.addWidget(save_config_button)
    save_config_group.setLayout(save_config_layout)
    save_config_group.setMaximumHeight(50)

    ingame_group = QGroupBox("Ingame Settings")
    ingame_group.setObjectName("settingsCard")
    ingame_layout = QFormLayout()
    ingame_layout.setVerticalSpacing(10)

    main_window.play_action_delay_input = QDoubleSpinBox()
    main_window.play_action_delay_input.setRange(0.1, 5.0)
    main_window.play_action_delay_input.setSingleStep(0.1)
    main_window.play_action_delay_input.setValue(
        main_window.config["ingame"]["play_action"]
    )
    ingame_layout.addRow(
        "Action Delay (sec):", main_window.play_action_delay_input
    )

    main_window.prequeue_elixir_margin_input = QDoubleSpinBox()
    main_window.prequeue_elixir_margin_input.setRange(0.0, 3.0)
    main_window.prequeue_elixir_margin_input.setSingleStep(0.1)
    main_window.prequeue_elixir_margin_input.setValue(
        main_window.config["ingame"].get("prequeue_elixir_margin", 0.0)
    )
    ingame_layout.addRow(
        "Prequeue Margin:", main_window.prequeue_elixir_margin_input
    )

    main_window.load_deck_checkbox = QCheckBox("Load deck on startup")
    main_window.load_deck_checkbox.setChecked(
        main_window.config["bot"]["load_deck"]
    )
    ingame_layout.addRow(main_window.load_deck_checkbox)

    main_window.auto_start_game_checkbox = QCheckBox("Auto start games")
    main_window.auto_start_game_checkbox.setChecked(
        main_window.config["bot"]["auto_start_game"]
    )
    ingame_layout.addRow(main_window.auto_start_game_checkbox)

    ingame_group.setLayout(ingame_layout)

    settings_layout.addWidget(bot_group, 0, 0)
    settings_layout.addWidget(visuals_group, 1, 0)
    settings_layout.addWidget(dataset_group, 2, 0)
    settings_layout.addWidget(save_config_group, 3, 0)
    settings_layout.addWidget(ingame_group, 0, 1, 4, 1)

    tab_widget.addTab(settings_tab, "Settings")

    return tab_widget
