from PyQt6.QtGui import QImage
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QWidget


class ImageStreamWindow(QWidget):
    def __init__(self):
        super().__init__()

        self.image = QLabel(self)
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumHeight(420)
        self.image.setStyleSheet(
            """
            QLabel {
                background: #09111a;
                border: 1px solid #203242;
                border-radius: 16px;
                color: #89a6bb;
            }
            """
        )
        self.inactiveIndicator = QLabel(self)
        self.inactiveIndicator.setText(
            "Live visualizer is disabled. Enable it in Settings when you need frame debugging."
        )
        self.inactiveIndicator.setStyleSheet(
            """
            QLabel {
                background-color: #6d4b16;
                color: #ffe9bf;
                border: 1px solid #9b6e24;
                border-radius: 12px;
                padding: 8px 12px;
                font-weight: 600;
            }
            """
        )
        self.inactiveIndicator.setMaximumHeight(42)
        layout = QVBoxLayout()
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)
        layout.addWidget(self.inactiveIndicator)
        layout.addWidget(self.image)
        self.setLayout(layout)

    def update_frame(self, annotated_image):
        height, width, _ = annotated_image.shape
        bytes_per_line = 3 * width
        q_image = QImage(
            annotated_image.data.tobytes(),
            width,
            height,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )

        pixmap = QPixmap.fromImage(q_image)
        self.image.setPixmap(
            pixmap.scaled(
                self.image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        pixmap = self.image.pixmap()
        if pixmap is None:
            return
        self.image.setPixmap(
            pixmap.scaled(
                self.image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def update_active_state(self, active):
        if not active:
            self.inactiveIndicator.show()
        else:
            self.inactiveIndicator.hide()
        self.image.clear()
