from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from app.ui.icons import rounded_pen


class ComboBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(rounded_pen(self.palette().color(QPalette.ColorRole.ButtonText), 1.3))
        x, y = self.width() - 15, self.height() / 2
        arrow = QPainterPath(QPointF(x - 3, y - 1))
        arrow.lineTo(x, y + 2)
        arrow.lineTo(x + 3, y - 1)
        painter.drawPath(arrow)


def label(text: str, role: str, *, wrap: bool = False, parent=None) -> QLabel:
    element = QLabel(text, parent)
    element.setProperty("role", role)
    element.setTextFormat(Qt.TextFormat.PlainText)
    element.setWordWrap(wrap)
    return element


def card(parent: QWidget, *, margin: int = 16, spacing: int = 6):
    frame = QFrame(parent)
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return frame, layout


def button(text: str, role: str, parent: QWidget) -> QPushButton:
    element = QPushButton(text, parent)
    element.setProperty("role", role)
    element.setCursor(Qt.CursorShape.PointingHandCursor)
    return element
