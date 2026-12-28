"""Screen-print palette and small, resolution-independent launcher icons."""

from functools import lru_cache

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

PAPER = "#f4e3c9"
MUTED = "#b5ada4"
RED = "#ff5747"
GREEN = "#9dcda9"
GOLD = "#ffca88"

STYLE = """
QWidget {
    font-family: "Segoe UI", "Noto Sans", "DejaVu Sans";
    font-size: 14px;
    color: #f5ebdc;
}
QMainWindow, QStackedWidget, QMessageBox { background: #161514; }
QLabel { background: transparent; }
QLabel#heading { font-size: 24px; font-weight: 750; }
QLabel#caption { color: #c4bcb0; font-size: 12px; font-weight: 700; letter-spacing: 1.15px; }
QLabel#game { font-size: 16px; font-weight: 650; }
QLabel#path, QLabel#status { font-size: 13px; color: #bcb4aa; }
QFrame#line { background: #35312d; }
QPushButton, QLineEdit {
    background: #211f1e; color: #f1e6d6;
    border: 1px solid #45413d; border-radius: 7px;
    font-size: 15px; font-weight: 600; padding: 0 12px;
}
QLineEdit { padding: 0 12px; font-size: 16px; letter-spacing: 0.6px;
    selection-background-color: #963729; selection-color: white; }
QLineEdit:focus { border-color: #e6ba89; background: #272320; }
QPushButton:hover { background: #302d29; border-color: #847668; }
QPushButton:pressed { background: #191817; }
QPushButton:checked { background: #38211d; border-color: #ed5946; color: #ff8877; }
QPushButton:checked:hover { background: #472621; }
QPushButton#primary {
    background: #ff503d; border: 2px solid #ff503d; color: #1b100d;
    font-size: 18px; font-weight: 800; letter-spacing: 1.5px;
}
QPushButton#primary:hover { background: #ff6853; border-color: #ff6853; }
QPushButton#primary:pressed { background: #e54334; border-color: #e54334; }
QPushButton#stop { font-weight: 700; letter-spacing: 1px; border-color: #84655c; }
QPushButton#settings { color: #d7cebf; background: transparent; border: 1px solid transparent;
    font-size: 14px; padding: 0 5px; }
QPushButton#settings:hover { background: #302c27; }
QPushButton#small, QMessageBox QPushButton { font-size: 13px; min-height: 32px; }
QPushButton#done { background: #ff503d; color: #1b100d; border-color: #ff503d; }
QPushButton#done:hover { background: #ff6853; }
QPushButton:focus, QPushButton#settings:focus, QPushButton#primary:focus,
QPushButton#stop:focus, QPushButton#done:focus { border-color: #f4d8ac; }
QPushButton:disabled, QPushButton#settings:disabled, QLineEdit:disabled {
    color: #8d857d; border-color: #383431; background: #1e1c1b;
}
QCheckBox { spacing: 9px; font-size: 14px; }
QCheckBox:focus { color: #ffbe95; }
QTextEdit, QPlainTextEdit { background: #231f1e; color: #f4dfcb; }
"""

_PATHS = {
    "user": '<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/>',
    "settings": '<path d="M3 7h3m6 0h9M3 17h9m6 0h3"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>',
    "play": '<path fill="COLOR" d="M6 3.5 20 12 6 20.5Z"/>',
    "stop": '<rect fill="COLOR" x="5" y="5" width="14" height="14" rx="1"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 2.8 2.8 5.3-5.6"/>',
    "warn": '<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 3v.2"/>',
    "busy": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "folder": '<path d="M2 6a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2Z"/>',
    "one": '<path d="M9 19V5l1-2h4l1 2v14M8 20h8M9 15h6"/>',
    "three": ''.join(f'<path d="M{x} 19V5l1-2h2l1 2v14m-5 1h6m-5-5h4"/>' for x in (3, 10, 17)),
}


@lru_cache(maxsize=32)
def icon(name: str, color: str = PAPER) -> QIcon:
    data = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        + _PATHS[name].replace("COLOR", color) + "</svg>"
    )
    pixmap = QPixmap(72, 72)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(data.encode()).render(painter)
    painter.end()
    return QIcon(pixmap)
