"""Blackout Roulette v0.0.4 — Atmospheric PyQt6 Mod Launcher (RU / EN)."""

from __future__ import annotations

import ctypes
import json
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QProcess, QProcessEnvironment, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

MOD_VERSION = "0.0.4"
SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from path_resolver import default_steam_common_dir, resolve_runtime_paths
from platform_compat import IS_LINUX, enable_child_subreaper, root_launcher_error
from ue5_memory import find_pids_by_name, resume_pids

if hasattr(ctypes, "WinDLL"):
    try:
        _user32 = ctypes.WinDLL("user32", use_last_error=True)
        if hasattr(_user32, "SetProcessDpiAwarenessContext"):
            _user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass

STRINGS: dict[str, dict[str, str]] = {
    "ru": {
        "win_title": f"Blackout Roulette — Launcher v{MOD_VERSION}",
        "banner_sub": f"DRUNKEN GODDESS REFLUX × BUCKSHOT ROULETTE   |   MOD LAUNCHER v{MOD_VERSION}",
        "status_ready": "●  ГОТОВ К ЗАПУСКУ",
        "status_running": "●  МОД АКТИВЕН",
        "sec_paths": "ПУТИ К ИГРАМ",
        "sec_settings": "НАСТРОЙКИ МАТЧА",
        "sec_log": "ЖУРНАЛ РАБОТЫ",
        "g1_title": "1. Drunken Goddess Reflux (.exe)",
        "g2_title": "2. Buckshot Roulette (.exe)",
        "g1_placeholder": "Укажите путь к PUKEY_GODDESS_SHOT_TRICK.exe",
        "g2_placeholder": "Укажите путь к Buckshot Roulette.exe",
        "found": "✓  Найдена",
        "not_found": "✗  Не найдена",
        "browse": "Обзор...",
        "table_name": "Имя за столом:",
        "match_mode": "Матч в рулетке:",
        "mode_full": "Полный матч (3 раунда)",
        "mode_single": "Быстрый матч (1 раунд)",
        "chk_gloves": "Белые перчатки Фамм",
        "chk_lines": "Реплики Фамм",
        "chk_loop": "Возврат в первую игру",
        "btn_play": "▶  ИГРАТЬ",
        "btn_stop": "■  Остановить",
        "btn_test": "Тест перехода",
        "btn_rebuild": "Пересобрать патч",
        "btn_clear": "Очистить",
        "tip_test": "Проверить оверлей, звук и стол с Фамм без первой игры",
        "tip_rebuild": "Пересобрать .pck и спрайты Фамм (например, после обновления игр)",
        "tip_lang": "Переключить язык лаунчера и обеих игр (RU / EN)",
        "pick_g1": "Выберите PUKEY_GODDESS_SHOT_TRICK.exe",
        "pick_g2": "Выберите Buckshot Roulette.exe",
        "err_title": "Игра не найдена",
        "err_g1": "Укажите путь к Drunken Goddess Reflux (PUKEY_GODDESS_SHOT_TRICK.exe).",
        "err_g2": "Укажите путь к Buckshot Roulette.exe.",
        "log_init": "Инициализация лаунчера...",
        "log_check": "Проверка путей к исполняемым файлам...",
        "log_ok": "НАЙДЕНО",
        "log_missing": "НЕ НАЙДЕНО",
        "log_cfg_ok": "Конфигурация загружена. Язык игр: Русский.",
        "log_summary": "Имя игрока: {name}  |  Режим: {mode}",
        "log_ready": "Лаунчер готов к запуску. Нажмите «ИГРАТЬ».",
        "log_start": "Запуск мода ({mode})...",
        "log_mode_normal": "обычный режим",
        "log_done": "Процесс завершён (код {code}).",
        "log_stopped": "Остановлено пользователем.",
        "log_lang_changed": "Язык лаунчера и игр изменён на Русский (RU).",
    },
    "en": {
        "win_title": f"Blackout Roulette — Launcher v{MOD_VERSION}",
        "banner_sub": f"DRUNKEN GODDESS REFLUX × BUCKSHOT ROULETTE   |   MOD LAUNCHER v{MOD_VERSION}",
        "status_ready": "●  READY TO LAUNCH",
        "status_running": "●  MOD RUNNING",
        "sec_paths": "GAME PATHS",
        "sec_settings": "MATCH SETTINGS",
        "sec_log": "ACTIVITY LOG",
        "g1_title": "1. Drunken Goddess Reflux (.exe)",
        "g2_title": "2. Buckshot Roulette (.exe)",
        "g1_placeholder": "Select PUKEY_GODDESS_SHOT_TRICK.exe",
        "g2_placeholder": "Select Buckshot Roulette.exe",
        "found": "✓  Found",
        "not_found": "✗  Not Found",
        "browse": "Browse...",
        "table_name": "Table Name:",
        "match_mode": "Roulette Match:",
        "mode_full": "Full Match (3 Rounds)",
        "mode_single": "Quick Match (1 Round)",
        "chk_gloves": "Famm's White Gloves",
        "chk_lines": "Famm's Dialogue",
        "chk_loop": "Return to Game 1",
        "btn_play": "▶  PLAY",
        "btn_stop": "■  Stop",
        "btn_test": "Test Transition",
        "btn_rebuild": "Rebuild Patch",
        "btn_clear": "Clear",
        "tip_test": "Test overlay, audio, and Famm's table without launching Game 1",
        "tip_rebuild": "Rebuild .pck and Famm spritesheets (e.g. after a Steam update)",
        "tip_lang": "Switch language for the launcher and both games (EN / RU)",
        "pick_g1": "Select PUKEY_GODDESS_SHOT_TRICK.exe",
        "pick_g2": "Select Buckshot Roulette.exe",
        "err_title": "Game Not Found",
        "err_g1": "Please select Drunken Goddess Reflux (PUKEY_GODDESS_SHOT_TRICK.exe).",
        "err_g2": "Please select Buckshot Roulette.exe.",
        "log_init": "Initializing launcher...",
        "log_check": "Checking game executable paths...",
        "log_ok": "FOUND",
        "log_missing": "NOT FOUND",
        "log_cfg_ok": "Configuration loaded. Game language: English.",
        "log_summary": "Player name: {name}  |  Mode: {mode}",
        "log_ready": "Launcher is ready. Click PLAY to start.",
        "log_start": "Launching mod ({mode})...",
        "log_mode_normal": "standard mode",
        "log_done": "Process exited (code {code}).",
        "log_stopped": "Stopped by user.",
        "log_lang_changed": "Launcher and game language switched to English (EN).",
    },
}

DARK_STYLE = """
QMainWindow, QDialog, QWidget {
    background-color: #0d1017;
    color: #e2e8f0;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QFrame#banner {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #2b0f16, stop: 0.45 #17131d, stop: 1 #0f131c
    );
    border-bottom: 1px solid #252b3b;
}
QLabel#bannerTitle {
    font-size: 25px;
    font-weight: 800;
    color: #ffffff;
    letter-spacing: 1px;
    background: transparent;
}
QLabel#bannerSub {
    font-size: 11px;
    font-weight: 600;
    color: #9aa4b8;
    letter-spacing: 0.6px;
    background: transparent;
}
QLabel#secHeader {
    font-size: 11px;
    font-weight: 700;
    color: #8b95a8;
    letter-spacing: 1px;
}
QFrame#card {
    background-color: #151923;
    border: 1px solid #252c3d;
    border-radius: 10px;
}
QLabel#cardTitle {
    font-size: 13px;
    font-weight: 700;
    color: #f1f5f9;
    background: transparent;
}
QLabel#pillReady {
    background-color: #0f2e22;
    color: #4ade80;
    border: 1px solid #1f6b47;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 700;
}
QLabel#pillRun {
    background-color: #36220d;
    color: #fbbf24;
    border: 1px solid #8a5216;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 700;
}
QLabel#tagOk {
    background-color: #0f2c20;
    color: #4ade80;
    border: 1px solid #1d5d40;
    border-radius: 6px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#tagErr {
    background-color: #321318;
    color: #f87171;
    border: 1px solid #7f2530;
    border-radius: 6px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLineEdit, QComboBox {
    background-color: #0c0f15;
    border: 1px solid #2b3245;
    border-radius: 7px;
    padding: 7px 10px;
    color: #f1f5f9;
    selection-background-color: #c93838;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #d93842;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QPlainTextEdit#logBox {
    background-color: #0a0c12;
    border: 1px solid #23293a;
    border-radius: 8px;
    padding: 8px 10px;
    color: #cbd5e1;
}
QCheckBox {
    spacing: 8px;
    color: #dbe3f0;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0c0f15;
}
QCheckBox::indicator:checked {
    background-color: #3b82f6;
    border-color: #60a5fa;
}
QPushButton {
    background-color: #1e2433;
    color: #e2e8f0;
    border: 1px solid #323b52;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #283044;
    border-color: #465270;
}
QPushButton:pressed {
    background-color: #171c28;
}
QPushButton:disabled {
    background-color: #151924;
    color: #556075;
    border-color: #222838;
}
QPushButton#playBtn {
    background: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 0, stop: 0 #dc2626, stop: 1 #b91c1c);
    border: 1px solid #ef4444;
    color: #ffffff;
    font-size: 14px;
    font-weight: 700;
    padding: 11px 22px;
    border-radius: 8px;
}
QPushButton#playBtn:hover {
    background: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 0, stop: 0 #ef4444, stop: 1 #dc2626);
}
QPushButton#stopBtn {
    background-color: #5c3416;
    border: 1px solid #9a5723;
    color: #fde68a;
    font-weight: 700;
    padding: 11px 16px;
    border-radius: 8px;
}
QPushButton#stopBtn:hover {
    background-color: #73411c;
}
QPushButton#stopBtn:disabled {
    background-color: #261a12;
    border-color: #3d281a;
    color: #6e5745;
}
QPushButton#langBtn {
    background-color: #1c2230;
    border: 1px solid #343e54;
    color: #e2e8f0;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 700;
}
QPushButton#langBtn:hover {
    border-color: #ef4444;
}
QPushButton#ghostBtn {
    background: transparent;
    border: none;
    color: #94a3b8;
    padding: 2px 6px;
    font-size: 12px;
}
QPushButton#ghostBtn:hover {
    color: #f1f5f9;
}
"""


def make_game_badge(kind: str, size: int = 46) -> QPixmap:
    """Render an original stylized icon badge (no copyrighted game assets)."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, size, size)
    if kind == "g1":
        grad.setColorAt(0.0, QColor("#3f121d"))
        grad.setColorAt(1.0, QColor("#180d16"))
        border = QColor("#8f2438")
        accent = QColor("#f43f5e")
        glyph = "I"
    else:
        grad.setColorAt(0.0, QColor("#292218"))
        grad.setColorAt(1.0, QColor("#121318"))
        border = QColor("#785c32")
        accent = QColor("#f59e0b")
        glyph = "II"

    p.setBrush(grad)
    p.setPen(QPen(border, 1.5))
    p.drawRoundedRect(1, 1, size - 2, size - 2, 9, 9)

    p.setPen(accent)
    font = QFont("Segoe UI", 14, QFont.Weight.Bold)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, glyph)
    p.end()
    return pix


class LanguageDialog(QDialog):
    """First-run modal letting the user pick English or Russian for the launcher and both games."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.selected_lang = "en"
        self.setWindowTitle(f"Blackout Roulette v{MOD_VERSION}")
        self.setFixedSize(410, 210)
        self.setStyleSheet(DARK_STYLE)
        self.setModal(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(14)

        title = QLabel("BLACKOUT ROULETTE")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #ffffff; letter-spacing: 1px;")
        lay.addWidget(title)

        sub = QLabel("Select Language  /  Выберите язык\n(applies to launcher and both games)")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("font-size: 12px; color: #94a3b8;")
        lay.addWidget(sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        btn_en = QPushButton("English")
        btn_en.setObjectName("playBtn")
        btn_en.clicked.connect(lambda: self._choose("en"))
        btn_row.addWidget(btn_en)

        btn_ru = QPushButton("Русский")
        btn_ru.setObjectName("playBtn")
        btn_ru.clicked.connect(lambda: self._choose("ru"))
        btn_row.addWidget(btn_ru)

        lay.addLayout(btn_row)

    def _choose(self, lang: str) -> None:
        self.selected_lang = lang
        self.accept()


class BlackoutLauncherWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.cfg_path = ROOT_DIR / "config.json"
        self.cfg: dict = {}
        self.lang: str = "en"
        self.proc: QProcess | None = None

        self.resize(840, 690)
        self.setMinimumSize(760, 620)
        self.setStyleSheet(DARK_STYLE)

        self._load_raw_config()
        if self.lang not in ("ru", "en"):
            dlg = LanguageDialog()
            dlg.exec()
            self.lang = dlg.selected_lang
            self.cfg["language"] = self.lang
            self._write_config_file()

        self._build_ui()
        self._apply_language_texts()
        self._populate_fields()
        self._log_startup_status()

    def t(self, key: str) -> str:
        return STRINGS.get(self.lang, STRINGS["en"]).get(key, key)

    # ---------------- UI ----------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_lay = QVBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # Top Atmospheric Banner
        banner = QFrame()
        banner.setObjectName("banner")
        b_lay = QHBoxLayout(banner)
        b_lay.setContentsMargins(22, 16, 22, 16)
        b_lay.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.lbl_title = QLabel("BLACKOUT ROULETTE")
        self.lbl_title.setObjectName("bannerTitle")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setObjectName("bannerSub")
        title_col.addWidget(self.lbl_title)
        title_col.addWidget(self.lbl_sub)
        b_lay.addLayout(title_col, 1)

        self.lbl_status_pill = QLabel("")
        self.lbl_status_pill.setObjectName("pillReady")
        b_lay.addWidget(self.lbl_status_pill)

        self.btn_lang = QPushButton("EN / RU")
        self.btn_lang.setObjectName("langBtn")
        self.btn_lang.clicked.connect(self._toggle_language)
        b_lay.addWidget(self.btn_lang)

        root_lay.addWidget(banner)

        # Body Content
        body = QWidget()
        main = QVBoxLayout(body)
        main.setContentsMargins(20, 14, 20, 16)
        main.setSpacing(12)

        # Section: Game Paths
        self.lbl_sec_paths = QLabel("")
        self.lbl_sec_paths.setObjectName("secHeader")
        main.addWidget(self.lbl_sec_paths)

        self.ed_g1, self.lbl_g1_title, self.lbl_g1_tag, self.btn_g1_browse = self._make_game_card("g1", self._browse_game1)
        main.addWidget(self._card_g1)

        self.ed_g2, self.lbl_g2_title, self.lbl_g2_tag, self.btn_g2_browse = self._make_game_card("g2", self._browse_game2)
        main.addWidget(self._card_g2)

        # Section: Match Settings
        self.lbl_sec_settings = QLabel("")
        self.lbl_sec_settings.setObjectName("secHeader")
        main.addWidget(self.lbl_sec_settings)

        opts_card = QFrame()
        opts_card.setObjectName("card")
        o_lay = QVBoxLayout(opts_card)
        o_lay.setContentsMargins(16, 12, 16, 12)
        o_lay.setSpacing(10)

        row_top = QHBoxLayout()
        row_top.setSpacing(10)
        self.lbl_table_name = QLabel("")
        row_top.addWidget(self.lbl_table_name)
        self.ed_name = QLineEdit("PLAYER")
        self.ed_name.setMaximumWidth(175)
        self.ed_name.setMaxLength(6)
        row_top.addWidget(self.ed_name)

        row_top.addSpacing(16)
        self.lbl_match_mode = QLabel("")
        row_top.addWidget(self.lbl_match_mode)
        self.cb_mode = QComboBox()
        self.cb_mode.setMinimumWidth(205)
        self.cb_mode.addItems(["", ""])
        row_top.addWidget(self.cb_mode)
        row_top.addStretch()
        o_lay.addLayout(row_top)

        row_chk = QHBoxLayout()
        row_chk.setSpacing(18)
        self.chk_gloves = QCheckBox()
        self.chk_lines = QCheckBox()
        self.chk_loop = QCheckBox()
        row_chk.addWidget(self.chk_gloves)
        row_chk.addWidget(self.chk_lines)
        row_chk.addWidget(self.chk_loop)
        row_chk.addStretch()
        o_lay.addLayout(row_chk)
        main.addWidget(opts_card)

        # Action Buttons
        actions = QHBoxLayout()
        actions.setSpacing(10)

        self.btn_play = QPushButton("")
        self.btn_play.setObjectName("playBtn")
        self.btn_play.clicked.connect(lambda: self._run_launcher([]))
        actions.addWidget(self.btn_play, 3)

        self.btn_stop = QPushButton("")
        self.btn_stop.setObjectName("stopBtn")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_launcher)
        actions.addWidget(self.btn_stop, 2)

        self.btn_test = QPushButton("")
        self.btn_test.clicked.connect(lambda: self._run_launcher(["--test-transition"]))
        actions.addWidget(self.btn_test, 1)

        self.btn_rebuild = QPushButton("")
        self.btn_rebuild.clicked.connect(lambda: self._run_launcher(["--rebuild-pck", "--rebuild-sprites", "--rebuild-only"]))
        actions.addWidget(self.btn_rebuild, 1)

        main.addLayout(actions)

        # Activity Log
        log_hdr = QHBoxLayout()
        self.lbl_sec_log = QLabel("")
        self.lbl_sec_log.setObjectName("secHeader")
        self.btn_clear = QPushButton("")
        self.btn_clear.setObjectName("ghostBtn")
        self.btn_clear.clicked.connect(lambda: self.log_view.clear())
        log_hdr.addWidget(self.lbl_sec_log)
        log_hdr.addStretch()
        log_hdr.addWidget(self.btn_clear)
        main.addLayout(log_hdr)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logBox")
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        main.addWidget(self.log_view, 1)

        root_lay.addWidget(body, 1)

    def _make_game_card(self, kind: str, browse_cb) -> tuple[QLineEdit, QLabel, QLabel, QPushButton]:
        card = QFrame()
        card.setObjectName("card")
        h = QHBoxLayout(card)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_game_badge(kind, 46))
        icon_lbl.setFixedSize(46, 46)
        h.addWidget(icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(6)

        top = QHBoxLayout()
        title_lbl = QLabel("")
        title_lbl.setObjectName("cardTitle")
        tag_lbl = QLabel("")
        tag_lbl.setObjectName("tagErr")
        top.addWidget(title_lbl)
        top.addStretch()
        top.addWidget(tag_lbl)
        col.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        edit = QLineEdit()
        edit.textChanged.connect(self._update_path_statuses)
        btn = QPushButton("")
        btn.clicked.connect(browse_cb)
        row.addWidget(edit, 1)
        row.addWidget(btn)
        col.addLayout(row)

        h.addLayout(col, 1)
        if kind == "g1":
            self._card_g1 = card
        else:
            self._card_g2 = card
        return edit, title_lbl, tag_lbl, btn

    # ---------------- Language & Config ----------------

    def _apply_language_texts(self) -> None:
        self.setWindowTitle(self.t("win_title"))
        self.lbl_sub.setText(self.t("banner_sub"))
        self.btn_lang.setText("RU" if self.lang == "ru" else "EN")
        self.btn_lang.setToolTip(self.t("tip_lang"))

        running = self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning
        self.lbl_status_pill.setText(self.t("status_running") if running else self.t("status_ready"))

        self.lbl_sec_paths.setText(self.t("sec_paths"))
        self.lbl_sec_settings.setText(self.t("sec_settings"))
        self.lbl_sec_log.setText(self.t("sec_log"))

        self.lbl_g1_title.setText(self.t("g1_title"))
        self.lbl_g2_title.setText(self.t("g2_title"))
        self.ed_g1.setPlaceholderText(self.t("g1_placeholder"))
        self.ed_g2.setPlaceholderText(self.t("g2_placeholder"))
        self.btn_g1_browse.setText(self.t("browse"))
        self.btn_g2_browse.setText(self.t("browse"))

        self.lbl_table_name.setText(self.t("table_name"))
        self.lbl_match_mode.setText(self.t("match_mode"))
        cur_idx = max(0, self.cb_mode.currentIndex())
        self.cb_mode.setItemText(0, self.t("mode_full"))
        self.cb_mode.setItemText(1, self.t("mode_single"))
        self.cb_mode.setCurrentIndex(cur_idx)

        self.chk_gloves.setText(self.t("chk_gloves"))
        self.chk_lines.setText(self.t("chk_lines"))
        self.chk_loop.setText(self.t("chk_loop"))

        self.btn_play.setText(self.t("btn_play"))
        self.btn_stop.setText(self.t("btn_stop"))
        self.btn_test.setText(self.t("btn_test"))
        self.btn_test.setToolTip(self.t("tip_test"))
        self.btn_rebuild.setText(self.t("btn_rebuild"))
        self.btn_rebuild.setToolTip(self.t("tip_rebuild"))
        self.btn_clear.setText(self.t("btn_clear"))

        self._update_path_statuses()

    def _toggle_language(self) -> None:
        self.lang = "en" if self.lang == "ru" else "ru"
        self.cfg["language"] = self.lang
        self._save_config()
        self._apply_language_texts()
        self._log(self.t("log_lang_changed"))

    def _load_raw_config(self) -> None:
        if not self.cfg_path.is_file():
            example = ROOT_DIR / "config.example.json"
            if example.is_file():
                self.cfg_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            raw = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        self.cfg = resolve_runtime_paths(raw, ROOT_DIR)
        self.cfg["version"] = MOD_VERSION
        self.lang = str(self.cfg.get("language", "")).strip().lower()

    def _write_config_file(self) -> None:
        self.cfg_path.write_text(json.dumps(self.cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def _populate_fields(self) -> None:
        g1 = self.cfg.get("games", {}).get("drunken_goddess_reflux", {})
        br = self.cfg.get("games", {}).get("buckshot_roulette", {})
        tr = self.cfg.get("transition", {})

        g1_path = str(g1.get("launcher_exe", ""))
        g2_path = str(br.get("exe_path", ""))
        self.ed_g1.setText("" if g1_path.lower() == "auto" else g1_path)
        self.ed_g2.setText("" if g2_path.lower() == "auto" else g2_path)
        self.ed_name.setText((str(br.get("player_name", "PLAYER")) or "PLAYER")[:6])
        self.cb_mode.setCurrentIndex(1 if br.get("single_round_roulette", False) else 0)
        self.chk_gloves.setChecked(bool(br.get("fam_white_gloves", True)))
        self.chk_lines.setChecked(bool(br.get("fam_lines", True)))
        self.chk_loop.setChecked(bool(tr.get("loop_on_return", True)))
        self._update_path_statuses()

    def _save_config(self) -> None:
        self.cfg["version"] = MOD_VERSION
        self.cfg["language"] = self.lang
        g1 = self.cfg.setdefault("games", {}).setdefault("drunken_goddess_reflux", {})
        br = self.cfg["games"].setdefault("buckshot_roulette", {})
        tr = self.cfg.setdefault("transition", {})

        g1_val = self.ed_g1.text().strip()
        if g1_val:
            p = Path(g1_val)
            g1["launcher_exe"] = str(p)
            ship = p.parent / "PUKEY_GODDESS_SHOT_TRICK" / "Binaries" / "Win64" / "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
            g1["shipping_exe"] = str(ship) if ship.is_file() else str(p)
        else:
            g1["launcher_exe"] = "auto"
            g1["shipping_exe"] = "auto"

        g2_val = self.ed_g2.text().strip()
        br["exe_path"] = g2_val if g2_val else "auto"
        br["player_name"] = (self.ed_name.text().strip() or "PLAYER")[:6]
        br["single_round_roulette"] = self.cb_mode.currentIndex() == 1
        br["fam_white_gloves"] = self.chk_gloves.isChecked()
        br["fam_lines"] = self.chk_lines.isChecked()
        tr["loop_on_return"] = self.chk_loop.isChecked()
        self._write_config_file()

    def _set_tag(self, lbl: QLabel, ok: bool) -> None:
        lbl.setText(self.t("found") if ok else self.t("not_found"))
        lbl.setObjectName("tagOk" if ok else "tagErr")
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def _update_path_statuses(self) -> None:
        p1 = Path(self.ed_g1.text().strip()) if self.ed_g1.text().strip() else None
        p2 = Path(self.ed_g2.text().strip()) if self.ed_g2.text().strip() else None
        self._set_tag(self.lbl_g1_tag, p1 is not None and p1.is_file())
        self._set_tag(self.lbl_g2_tag, p2 is not None and p2.is_file())

    def _log(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{ts}] {text}")

    def _log_startup_status(self) -> None:
        self._log(self.t("log_init"))
        self._log(f"Platform: {'Linux (Steam/Proton)' if IS_LINUX else 'Windows'}")
        self._log(self.t("log_check"))
        ok1 = bool(self.ed_g1.text().strip()) and Path(self.ed_g1.text().strip()).is_file()
        ok2 = bool(self.ed_g2.text().strip()) and Path(self.ed_g2.text().strip()).is_file()
        self._log(f"Drunken Goddess Reflux (.exe) — {self.t('log_ok') if ok1 else self.t('log_missing')}")
        self._log(f"Buckshot Roulette (.exe) — {self.t('log_ok') if ok2 else self.t('log_missing')}")
        self._log(self.t("log_cfg_ok"))
        self._log(self.t("log_summary").format(name=self.ed_name.text().strip() or "PLAYER", mode=self.cb_mode.currentText()))
        self._log(self.t("log_ready"))

    def _browse_game1(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            self.t("pick_g1"),
            str(Path(self.ed_g1.text()).parent if self.ed_g1.text() else Path.home()),
            "Executable (*.exe)",
        )
        if chosen:
            self.ed_g1.setText(chosen)

    def _browse_game2(self) -> None:
        start_dir = str(Path(self.ed_g2.text()).parent) if self.ed_g2.text() else str(default_steam_common_dir())
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            self.t("pick_g2"),
            start_dir,
            "Executable (*.exe *.x86_64)",
        )
        if chosen:
            self.ed_g2.setText(chosen)

    # ---------------- Process Control ----------------

    def _set_running(self, running: bool) -> None:
        self.lbl_status_pill.setText(self.t("status_running") if running else self.t("status_ready"))
        self.lbl_status_pill.setObjectName("pillRun" if running else "pillReady")
        self.lbl_status_pill.style().unpolish(self.lbl_status_pill)
        self.lbl_status_pill.style().polish(self.lbl_status_pill)

        self.btn_play.setEnabled(not running)
        self.btn_test.setEnabled(not running)
        self.btn_rebuild.setEnabled(not running)
        self.btn_stop.setEnabled(running)

    def _run_launcher(self, extra_args: list[str]) -> None:
        if self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning:
            return

        need_g1 = "--test-transition" not in extra_args
        p1 = Path(self.ed_g1.text().strip()) if self.ed_g1.text().strip() else None
        p2 = Path(self.ed_g2.text().strip()) if self.ed_g2.text().strip() else None

        if need_g1 and (p1 is None or not p1.is_file()):
            QMessageBox.warning(self, self.t("err_title"), self.t("err_g1"))
            return
        if p2 is None or not p2.is_file():
            QMessageBox.warning(self, self.t("err_title"), self.t("err_g2"))
            return

        self._save_config()

        args = ["-u", str(SRC_DIR / "launcher.py")] + extra_args
        if not self.chk_loop.isChecked() and "--no-loop" not in args and "--test-transition" not in args:
            args.append("--no-loop")

        mode_label = " ".join(extra_args) if extra_args else self.t("log_mode_normal")
        self._log(self.t("log_start").format(mode=mode_label))

        proc = QProcess(self)
        proc.setWorkingDirectory(str(ROOT_DIR))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._on_output)
        proc.finished.connect(self._on_finished)
        self.proc = proc
        self._set_running(True)
        proc.start(sys.executable, args)

    def _on_output(self) -> None:
        if self.proc is None:
            return
        chunk = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace").rstrip()
        if chunk:
            self.log_view.appendPlainText(chunk)

    def _on_finished(self, code: int, _status) -> None:
        self._log(self.t("log_done").format(code=code))
        self.proc = None
        self._set_running(False)

    def _resume_suspended_game1(self) -> None:
        """Ensure Game 1 is not left frozen if launcher.py is killed mid-crossover."""
        try:
            g1 = self.cfg.get("games", {}).get("drunken_goddess_reflux", {})
            ship_name = str(g1.get("process_name", "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"))
            boot_name = Path(str(g1.get("launcher_exe", "PUKEY_GODDESS_SHOT_TRICK.exe"))).name
            pids = find_pids_by_name(ship_name)
            if boot_name and boot_name.lower() != "auto":
                pids += find_pids_by_name(boot_name)
            if pids:
                resume_pids(pids)
        except Exception:
            pass

    def _stop_launcher(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.waitForFinished(1500)
            self._resume_suspended_game1()
            self._log(self.t("log_stopped"))

    def closeEvent(self, event) -> None:
        if self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1500)
            self._resume_suspended_game1()
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    root_error = root_launcher_error()
    if root_error:
        QMessageBox.critical(None, f"Blackout Roulette — Launcher v{MOD_VERSION}", root_error)
        sys.exit(1)
    enable_child_subreaper()
    win = BlackoutLauncherWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
