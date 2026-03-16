def set_styles(window):
    window.setStyleSheet(
        """
        QMainWindow {
            background-color: #081019;
        }
        QLabel {
            color: #e5edf5;
            padding: 2px;
            background: transparent;
        }
        #topBar {
            background: transparent;
            border: 1px solid rgba(55, 93, 122, 150);
            border-radius: 26px;
        }
        #brandShell {
            background-color: rgba(7, 17, 28, 145);
            border: 1px solid rgba(121, 203, 255, 70);
            border-radius: 22px;
        }
        #heroLogo {
            background: transparent;
        }
        #eyebrowLabel {
            color: #8ce6ff;
            font-size: 10.5pt;
            font-weight: 700;
            letter-spacing: 2px;
        }
        #heroTitle {
            color: #ffffff;
            font-size: 23pt;
            font-weight: 900;
        }
        #heroSubtitle {
            color: #d8ebf7;
            font-size: 10.5pt;
        }
        #heroChip {
            background-color: rgba(10, 33, 50, 190);
            border: 1px solid rgba(118, 212, 255, 70);
            border-radius: 999px;
            padding: 6px 12px;
            color: #d7f4ff;
            font-size: 9pt;
            font-weight: 700;
        }
        #repoLink {
            color: #86dbff;
            font-weight: 600;
        }
        #savedDeckLabel {
            color: #9fd9ff;
        }
        #statusBadge {
            background-color: rgba(11, 30, 45, 220);
            color: #f3fbff;
            border: 1px solid rgba(132, 214, 255, 120);
            border-radius: 12px;
            padding: 8px 12px;
            font-weight: 700;
        }
        #infoPanel {
            background-color: rgba(9, 21, 31, 200);
            border: 1px solid rgba(102, 188, 255, 80);
            border-radius: 22px;
        }
        #infoPanelTitle {
            color: #ffffff;
            font-size: 11pt;
            font-weight: 800;
        }
        #infoPanelBody {
            color: #dbe9f3;
            font-size: 9.5pt;
        }
        #infoPanelHint {
            color: #88b2c8;
            font-size: 9pt;
        }
        QPushButton {
            border: none;
            padding: 10px 14px;
            border-radius: 14px;
            font-weight: 800;
            color: #eef7ff;
            background-color: #123047;
        }
        QPushButton:hover {
            background-color: #1b4463;
        }
        QPushButton:pressed {
            background-color: #102536;
        }
        #primaryRoundButton, #secondaryRoundButton {
            min-width: 56px;
            max-width: 56px;
            min-height: 56px;
            max-height: 56px;
            border-radius: 18px;
            font-size: 18pt;
        }
        #primaryRoundButton {
            background-color: #1da573;
            border: 1px solid rgba(126, 255, 210, 120);
        }
        #primaryRoundButton:hover {
            background-color: #26b781;
        }
        #secondaryRoundButton {
            background-color: #2f6aa7;
            border: 1px solid rgba(138, 205, 255, 110);
        }
        #secondaryRoundButton:hover {
            background-color: #3a7cc0;
        }
        #accentButton {
            background-color: #1f8ef5;
            padding: 10px 16px;
        }
        #accentButton:hover {
            background-color: #44a2f9;
        }
        #mainTabs::pane {
            border: 1px solid #152635;
            background: #09131c;
            border-radius: 22px;
            margin-top: 10px;
        }
        QTabBar::tab {
            background: rgba(13, 24, 34, 215);
            color: #8fa8bb;
            padding: 11px 18px;
            border-top-left-radius: 14px;
            border-top-right-radius: 14px;
            margin-right: 8px;
            font-weight: 700;
        }
        QTabBar::tab:selected {
            background: #12324a;
            color: #ffffff;
            border-bottom: 3px solid #6ce0ff;
        }
        #logDisplay {
            background-color: #071019;
            color: #d5e4ef;
            font-family: Consolas, monospace;
            border: 1px solid #183041;
            border-radius: 16px;
            padding: 12px;
        }
        QGroupBox {
            color: #f1f6fb;
            font-weight: 700;
            font-size: 10.5pt;
            margin-top: 8px;
        }
        QGroupBox#settingsCard {
            background-color: #0b1620;
            border: 1px solid #1b3040;
            border-radius: 20px;
            padding: 14px;
        }
        QGroupBox#settingsCard::title {
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 6px;
        }
        QCheckBox {
            color: #deebf4;
            spacing: 8px;
        }
        QCheckBox::indicator {
            width: 18px;
            height: 18px;
            border-radius: 6px;
            border: 1px solid #33526d;
            background: #0b141d;
        }
        QCheckBox::indicator:checked {
            background: #2a8dff;
            border: 1px solid #60b2ff;
        }
        QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {
            background-color: #09131b;
            color: #f0f6fb;
            border: 1px solid #20394c;
            border-radius: 10px;
            padding: 8px 10px;
            selection-background-color: #2a8dff;
        }
        QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
            border: 1px solid #59d7ff;
        }
        QComboBox::drop-down {
            border: none;
            width: 24px;
        }
        QComboBox QAbstractItemView {
            background-color: #0d1721;
            color: #eef7ff;
            selection-background-color: #1f6fb1;
            border: 1px solid #284155;
        }
        QFrame {
            background-color: transparent;
        }
    """
    )
