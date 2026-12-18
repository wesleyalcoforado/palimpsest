"""Darkroom look: a dark neutral window, raised cards, a blue accent, icon buttons."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QAbstractButton

BG, PANEL, CARD, CHIP, CHIP_HOVER = "#1a1b1e", "#232428", "#2c2d32", "#34353b", "#3f4047"
BORDER, TEXT, MUTED, ACCENT, ACCENT_HOVER = "#111214", "#e6e7ea", "#8a8c94", "#4da3ff", "#6ab4ff"

QSS = f"""
* {{ outline: none; }}
QWidget {{ color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QMenuBar {{ background: {PANEL}; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu {{ background: {CARD}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px; }}

QPushButton, QToolButton {{
    padding: 6px 12px; border-radius: 8px; background: {CHIP}; border: 1px solid transparent;
}}
QToolButton {{ padding: 5px; }}
QPushButton:hover, QToolButton:hover {{ background: {CHIP_HOVER}; border-color: #55565e; }}
QPushButton:pressed, QToolButton:pressed {{ background: {BG}; }}
QPushButton:checked, QToolButton:checked {{ background: {ACCENT}; color: white; border-color: {ACCENT}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #6b6d75; background: {PANEL}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton[primary="true"] {{ background: {ACCENT}; color: white; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton[primary="true"]:disabled {{ background: #2d4a6b; color: #8aa; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QToolButton[autoRaise="true"] {{ background: transparent; }}
QToolButton[autoRaise="true"]:hover {{ background: {CHIP}; }}
QToolButton::menu-indicator {{ image: none; }}

#bar {{ background: #202125; border-bottom: 1px solid {BORDER}; }}
#statusBar {{ background: #17181a; border-top: 1px solid {BORDER}; color: {MUTED}; }}
#strip {{ background: {PANEL}; border: 1px solid {BORDER}; }}
#strip QListWidget {{ background: transparent; border: none; }}
#sidePanel {{ background: {PANEL}; border-left: 1px solid {BORDER}; }}
#canvas {{ background: qradialgradient(cx:0.5, cy:0.5, radius:0.9, fx:0.5, fy:0.5,
            stop:0 #26272b, stop:1 #16171a); }}
#segment {{ background: {CHIP}; border-radius: 10px; }}

QFrame#card {{ background: {CARD}; border: 1px solid #38393f; border-radius: 12px; }}
#toast {{ background: rgba(14,15,18,215); color: #e8e9ed; border: 1px solid #38393f; border-radius: 10px; padding: 8px 14px; }}
#cardTitle {{ font-weight: 600; }}
#panelTitle {{ font-size: 14px; font-weight: 700; }}
#badge {{ background: {ACCENT}; color: white; border-radius: 10px; font-size: 11px; font-weight: 700; }}
QLabel#message {{ color: {MUTED}; padding: 24px; }}
QLabel#status {{ color: {MUTED}; padding: 2px 4px; }}
QLabel#hint {{ color: {MUTED}; font-size: 11px; }}
QLabel#warning {{ color: #ff7b72; font-weight: 600; }}

QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ border-radius: 8px; padding: 4px; }}
QListWidget::item:hover {{ background: #2a2b30; }}
QListWidget::item:selected {{ background: #25405f; border: 1px solid {ACCENT}; color: white; }}

QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: #46474e; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {ACCENT}; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 8px;
    background: white; border: 2px solid {ACCENT}; }}
QSlider::handle:horizontal:hover {{ background: #dbeaff; }}
QSlider:disabled {{ opacity: .4; }}
QSlider::sub-page:horizontal:disabled {{ background: #55565e; }}

QComboBox, QLineEdit, QSpinBox, QPlainTextEdit {{
    background: {CHIP}; border: 1px solid #44454c; border-radius: 7px; padding: 4px 8px; }}
QComboBox:hover, QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {CARD}; selection-background-color: {ACCENT}; }}
QProgressBar {{ background: #3a3b41; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
QScrollBar:vertical {{ width: 10px; background: transparent; }}
QScrollBar::handle:vertical {{ background: #4a4b52; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: #4a4b52; border-radius: 5px; min-width: 30px; }}
QScrollArea {{ background: transparent; border: none; }}
"""


class _HandCursor(QObject):
    """Buttons show a pointing hand, so they read as clickable."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Polish and isinstance(obj, QAbstractButton):
            obj.setCursor(Qt.PointingHandCursor)
        return False


def apply(app) -> None:
    app._hand_cursor = _HandCursor(app)
    app.installEventFilter(app._hand_cursor)
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.Base, QColor("#16171a"))
    pal.setColor(QPalette.AlternateBase, QColor(PANEL))
    pal.setColor(QPalette.Button, QColor(CHIP))
    pal.setColor(QPalette.WindowText, QColor(TEXT))
    pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.ToolTipBase, QColor(CARD))
    pal.setColor(QPalette.ToolTipText, QColor(TEXT))
    pal.setColor(QPalette.PlaceholderText, QColor(MUTED))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#6b6d75"))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#6b6d75"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
