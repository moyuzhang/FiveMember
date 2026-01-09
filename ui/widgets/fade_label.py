from PyQt5.QtCore import Qt, QPropertyAnimation, pyqtProperty
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QWidget, QLabel, QVBoxLayout, QGraphicsOpacityEffect


class FadeInOutLabel(QWidget):
    """淡入淡出提示标签"""

    def __init__(self, text, duration=2000):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self.label = QLabel(text, self)
        self.label.setFont(QFont('Arial', 60))
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("""
            color: Salmon;
            padding: 10px;
            border-radius: 10px;
        """)

        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.adjustSize()

        self.opacity_effect = QGraphicsOpacityEffect()
        self.setGraphicsEffect(self.opacity_effect)

        self.animation = QPropertyAnimation(self, b"opacity")
        self.animation.setDuration(duration)
        self.animation.setStartValue(0)
        self.animation.setKeyValueAt(0.1, 1)
        self.animation.setKeyValueAt(0.9, 1)
        self.animation.setEndValue(0)
        self.animation.finished.connect(self.close)
        self.animation.start()

    @pyqtProperty(float)
    def opacity(self):
        return self.opacity_effect.opacity()

    @opacity.setter
    def opacity(self, opacity):
        self.opacity_effect.setOpacity(opacity)
