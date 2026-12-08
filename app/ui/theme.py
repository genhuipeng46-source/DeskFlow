from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    canvas: str
    side: str
    surface: str
    line: str
    text: str
    muted: str
    accent: str
    accent_bg: str
    action: str
    hover: str
    hero: str
    art: str
    danger: str


LIGHT = Theme(
    "#F6F8FC", "#FFFFFF", "#FFFFFF", "#E0E6F0", "#17233B", "#56657B",
    "#345DAD", "#EAF0FD", "#345BA8", "#F1F5FB", "#EAF1FF", "#8DA8DB", "#A7253E",
)
DARK = Theme(
    "#121923", "#17202C", "#1B2533", "#344154", "#EDF2FB", "#ACB9CE",
    "#A8C3FF", "#26395A", "#345BA8", "#243144", "#1C2C48", "#6689C8", "#FF9CAE",
)


def apply_theme(app: QApplication, theme: Theme) -> None:
    palette = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: theme.canvas,
        QPalette.ColorRole.WindowText: theme.text,
        QPalette.ColorRole.Base: theme.surface,
        QPalette.ColorRole.AlternateBase: theme.hover,
        QPalette.ColorRole.Text: theme.text,
        QPalette.ColorRole.Button: theme.surface,
        QPalette.ColorRole.ButtonText: theme.text,
        QPalette.ColorRole.Highlight: theme.accent_bg,
        QPalette.ColorRole.HighlightedText: theme.accent,
        QPalette.ColorRole.ToolTipBase: theme.surface,
        QPalette.ColorRole.ToolTipText: theme.text,
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QWidget {{ font-family: "Microsoft YaHei UI"; color: {theme.text}; }}
        QMainWindow, QWidget#Canvas, QScrollArea {{ background: {theme.canvas}; }}
        QScrollArea {{ border: 0; }}
        QFrame#Sidebar {{ background: {theme.side}; border-right: 1px solid {theme.line}; }}
        QFrame[role="card"] {{ background: {theme.surface}; border: 1px solid {theme.line};
            border-radius: 14px; }}
        QFrame#Hero {{ background: {theme.hero}; border: 1px solid {theme.line};
            border-radius: 18px; }}
        QLabel[role="brand"] {{ font-size: 20px; font-weight: 700; }}
        QLabel[role="title"] {{ font-size: 29px; font-weight: 700; }}
        QLabel[role="section"] {{ font-size: 16px; font-weight: 700; }}
        QLabel[role="cardTitle"] {{ font-size: 14px; font-weight: 600; }}
        QLabel[role="muted"] {{ color: {theme.muted}; }}
        QLabel[role="value"] {{ font-size: 20px; font-weight: 600; }}
        QLabel[role="time"] {{ font-size: 52px; font-weight: 600; color: {theme.text}; }}
        QLabel[role="date"] {{ font-size: 14px; color: {theme.accent}; font-weight: 600; }}
        QLabel[role="error"] {{ color: {theme.danger}; }}
        QLabel[role="tile"] {{ background: {theme.accent_bg}; border-radius: 9px; }}
        QPushButton {{ background: {theme.surface}; border: 1px solid {theme.line};
            padding: 8px 15px; border-radius: 8px; min-height: 22px; text-align: center; }}
        QPushButton:hover {{ background: {theme.hover}; }}
        QPushButton:focus, QComboBox:focus {{ border-color: {theme.accent}; }}
        QPushButton[role="primary"] {{ background: {theme.action}; color: white; font-weight: 600; }}
        QPushButton[role="petClose"] {{ padding: 0; min-width: 26px; min-height: 25px;
            color: {theme.muted}; font-size: 16px; }}
        QPushButton[role="primary"]:hover {{ background: #294C91; }}
        QPushButton[role="quiet"], QPushButton[role="quietEntry"] {{ color: {theme.accent};
            background: transparent; border-color: transparent; padding: 2px 5px; }}
        QPushButton[role="quietEntry"] {{ text-align: left; }}
        QPushButton[role="quiet"]:hover, QPushButton[role="quietEntry"]:hover {{ background: {theme.hover}; }}
        QPushButton[role="nav"] {{ background: transparent; border: 1px solid transparent;
            text-align: left; padding: 8px 12px; font-size: 14px; }}
        QPushButton[role="nav"]:hover {{ background: {theme.hover}; }}
        QPushButton[role="nav"]:checked {{ background: {theme.accent_bg};
            color: {theme.accent}; font-weight: 600; }}
        QPushButton[role="nav"]:focus {{ border-color: {theme.accent}; }}
        QPushButton[role="link"] {{ padding: 0; min-height: 64px; border-radius: 14px; }}
        QLabel[role="linkArrow"] {{ border: 1px solid {theme.line}; border-radius: 8px; }}
        QScrollBar:vertical {{ background: {theme.canvas}; width: 9px; margin: 2px 0; }}
        QScrollBar::handle:vertical {{ background: {theme.art}; border-radius: 4px; min-height: 20px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QPushButton[role="danger"] {{ color: {theme.danger}; }}
        QPushButton:disabled {{ color: {theme.muted}; background: {theme.canvas}; }}
        QPlainTextEdit, QTextBrowser, QDateTimeEdit, QLineEdit, QSpinBox {{ background: {theme.surface}; border: 1px solid {theme.line};
            padding: 6px 9px; border-radius: 7px; }}
        QPlainTextEdit:focus, QTextBrowser:focus, QDateTimeEdit:focus, QLineEdit:focus, QSpinBox:focus {{ border-color: {theme.accent}; }}
        QSlider::groove:horizontal {{ background: {theme.line}; height: 6px; border-radius: 3px; }}
        QSlider::sub-page:horizontal {{ background: {theme.accent}; border-radius: 3px; }}
        QSlider::handle:horizontal {{ background: {theme.accent}; width: 16px; margin: -5px 0;
            border-radius: 8px; }}
        QSlider:focus::handle:horizontal {{ border: 2px solid {theme.surface}; }}
        QTreeWidget, QListWidget {{ background: {theme.surface}; alternate-background-color: {theme.hover};
            border: 1px solid {theme.line}; border-radius: 8px; }}
        QTreeWidget::item {{ height: 28px; }}
        QListWidget::item {{ padding: 6px 8px; border-radius: 5px; }}
        QHeaderView::section {{ color: {theme.muted}; background: {theme.hover};
            border: 0; border-bottom: 1px solid {theme.line}; padding: 7px; }}
        QComboBox {{ background: {theme.surface}; border: 1px solid {theme.line};
            border-radius: 8px; min-height: 21px; padding: 7px 12px; }}
        QComboBox::drop-down {{ border: 0; width: 25px; }}
        QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
        QComboBox QAbstractItemView {{ background: {theme.surface}; color: {theme.text};
            selection-background-color: {theme.accent_bg}; selection-color: {theme.accent}; }}
        QMenu {{ background: {theme.surface}; border: 1px solid {theme.line}; padding: 4px; }}
        QMenu::item {{ padding: 7px 22px; border-radius: 5px; }}
        QMenu::item:selected {{ background: {theme.accent_bg}; color: {theme.accent}; }}
        QMenu::separator {{ height: 1px; background: {theme.line}; margin: 4px 8px; }}
        QToolTip {{ background: {theme.surface}; color: {theme.text}; border: 1px solid {theme.line}; }}
    """)
