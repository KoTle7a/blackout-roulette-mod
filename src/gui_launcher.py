"""Blackout Roulette desktop launcher (Russian / English)."""

from __future__ import annotations

import codecs
import ctypes
import shutil
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

from PyQt6.QtCore import QEvent, QLocale, QProcess, QProcessEnvironment, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from launcher_style import GOLD, GREEN, MUTED, PAPER, RED, STYLE, icon
from mod_config import DATA_DIR, FROZEN, ROOT_DIR, TEMPLATE, read_config, write_config
from path_resolver import (
    G1_LAUNCHER, G1_SHIPPING, G2_LINUX, G2_WINDOWS, IS_LINUX,
    default_steam_common_dir, game_binary_valid, resolve_runtime_paths, shipping_for,
)

from platform_compat import enable_child_subreaper, root_launcher_error

GAMES = ("Drunken Goddess Reflux", "Buckshot Roulette")
TEXT = {
    "name": ("Имя за столом", "Table name"),
    "name_hint": ("До 6 символов", "Up to 6 characters"),
    "mode": ("Длительность матча", "Match length"),
    "one": ("1 раунд", "1 round"),
    "three": ("3 раунда", "3 rounds"),
    "play": ("Играть", "Play"),
    "locate": ("Указать игры", "Locate games"),
    "locate_one": ("Указать игру", "Locate game"),
    "ready": ("Обе игры найдены", "Both games found"),
    "missing": ("Укажите пути к обеим играм", "Locate both games to play"),
    "missing_one": ("Не найдена {game}", "{game} not found"),
    "settings": ("Настройки", "Settings"),
    "browse": ("Выбрать", "Browse"),
    "select": ("Выберите файл {file}", "Select {file}"),
    "language": ("Язык меню и игр", "Menu and game language"),
    "lines": ("Реплики Фамм", "Famm’s dialogue"),
    "gloves": ("Белые перчатки Фамм", "Famm’s white gloves"),
    "loop": ("Повторять переход после каждого поражения", "Return to the table after each blackout"),
    "test": ("Тест перехода", "Test transition"),
    "rebuild": ("Пересобрать мод", "Rebuild mod"),
    "done": ("Готово", "Done"),
    "stop": ("Остановить мод", "Stop mod"),
    "cancel": ("Отменить сборку", "Cancel build"),
    "end_test": ("Завершить тест", "End test"),
    "stopping": ("Завершение…", "Stopping…"),
    "starting": ("Подготовка к запуску…", "Preparing to launch…"),
    "patch": ("Собираем патч Buckshot Roulette…", "Building the Buckshot Roulette patch…"),
    "sprites": ("Подготовка анимаций", "Preparing animations"),
    "audio": ("Подготовка звука…", "Preparing audio…"),
    "listening": ("Мод активен · Drunken Goddess Reflux", "Mod active · Drunken Goddess Reflux"),
    "table": ("Мод активен · Buckshot Roulette", "Mod active · Buckshot Roulette"),
    "returning": ("Возвращаемся в бар…", "Returning to the bar…"),
    "rebuilt": ("Мод собран", "Mod rebuilt"),
    "failed": ("Не удалось запустить мод. Проверьте файлы игр в Steam и попробуйте снова.",
               "Could not start the mod. Verify the game files in Steam and try again."),
    "mismatch": ("Версия Buckshot Roulette не подходит для этого патча.",
                 "This patch does not support the installed Buckshot Roulette version."),
    "config_error": ("Не удалось сохранить настройки. Проверьте, доступна ли папка для записи.",
                     "Could not save settings. Check that the mod folder is writable."),
    "config_reset": ("Настройки повреждены. Исходный файл сохранён в {file}.",
                     "Settings were damaged. The original file was saved as {file}."),
    "files": ("Обе игры должны быть установлены в Steam. Проверьте пути в настройках.",
              "Both games must be installed. Check their locations in Settings."),
    "access": ("Нет доступа к игре или папке мода. Проверьте права и запустите обе программы с одинаковыми правами.",
               "Access denied. Check folder permissions and run the game and launcher at the same privilege level."),
    "busy_game": ("Сначала закройте Buckshot Roulette.", "Close Buckshot Roulette first."),
    "busy_mod": ("Мод уже запущен в другом окне.", "The mod is already running in another window."),
    "proton": ("Установите Proton в Steam.", "Install Proton in Steam."),
    "saves": ("Не удалось восстановить сохранения. Проверьте резервную копию в saves_backup.",
              "Could not restore the saves. Check the backup in saves_backup."),
    "space": ("Недостаточно места на диске для сборки мода.", "There is not enough disk space to build the mod."),
    "timeout": ("Не удалось подключиться к игре. Проверьте, запущен ли Steam.",
                "Could not connect to the game. Check that Steam is running."),
}


def button(handler, name: str = "", height: int = 42) -> QPushButton:
    btn = QPushButton()
    btn.setObjectName(name)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedHeight(height)
    btn.setIconSize(QSize(19, 19))
    btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    btn.clicked.connect(handler)
    return btn


def separator() -> QFrame:
    line = QFrame()
    line.setObjectName("line")
    line.setFixedHeight(1)
    return line


def label(name: str, text: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


class Poster(QWidget):
    def __init__(self, height: int) -> None:
        super().__init__()
        self.art = QPixmap(str(DATA_DIR / "assets" / "launcher.png"))
        self.setFixedHeight(height)
        self.setAccessibleName("Blackout Roulette")

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.art.isNull():
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "BLACKOUT ROULETTE")
        else:
            painter.drawPixmap(self.rect(), self.art)
        painter.end()


class Switch(QCheckBox):
    """Keep checkbox keyboard and screen-reader behavior with a larger indicator."""

    def __init__(self) -> None:
        super().__init__()
        self.setStyleSheet("QCheckBox::indicator { width: 34px; height: 20px; background: transparent; }")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        y = (self.height() - 18) // 2
        p.setBrush(QColor(RED if self.isChecked() else "#57514c"))
        p.drawRoundedRect(1, y, 32, 18, 9, 9)
        p.setBrush(QColor("#1b100d" if self.isChecked() else PAPER))
        p.drawEllipse(18 if self.isChecked() else 4, y + 3, 12, 12)
        p.end()


class BlackoutLauncherWindow(QMainWindow):
    def __init__(self, config_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Blackout Roulette")
        self.setWindowIcon(QIcon(str(DATA_DIR / "assets" / "launcher.ico")))
        self.setStyleSheet(STYLE)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self.cfg_path = config_path or ROOT_DIR / "config.json"
        self.proc: QProcess | None = None
        self.closing = False
        self.stopping = False
        self.testing = False
        self.rebuilding = False
        self.status = ""
        self.progress = ""
        self.log_tail = ""
        self.cfg = self._read_settings()
        self.original = deepcopy(self.cfg)
        lang = str(self.cfg.get("language", "")).lower()
        self.lang = lang if lang in ("ru", "en") else self._system_language()
        runtime = resolve_runtime_paths(deepcopy(self.cfg), ROOT_DIR, discover_tools=False)
        self.paths = [
            Path(str(runtime["games"]["drunken_goddess_reflux"]["launcher_exe"])),
            Path(str(runtime["games"]["buckshot_roulette"]["exe_path"])),
        ]
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        area = self.screen().availableGeometry()
        width = min(744, max(540, area.width() - 48), max(540, int((area.height() - 282) * 2.6)))
        poster_height = round(width / 2.6)
        self._home_page(poster_height)
        self._settings_page()
        self._populate()
        self._translate()
        self.setFixedSize(width, poster_height + 226)
        QShortcut(QKeySequence("Escape"), self, activated=self._back)
        if sys.platform == "win32":
            # Use the system title bar and keep the standard close/minimize controls.
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(self.winId())), 20, ctypes.byref(dark), ctypes.sizeof(dark)
            )

    @staticmethod
    def _system_language() -> str:
        return "ru" if QLocale.system().language() == QLocale.Language.Russian else "en"

    def t(self, key: str) -> str:
        return TEXT[key][self.lang == "en"]

    def _read_settings(self) -> dict:
        try:
            return read_config(self.cfg_path)
        except ValueError:
            with tempfile.NamedTemporaryFile(dir=self.cfg_path.parent, prefix="config-", suffix=".bak", delete=False) as f:
                backup = Path(f.name)
            shutil.copyfile(self.cfg_path, backup)
            QTimer.singleShot(0, lambda: self._alert(self.t("config_reset").format(file=backup.name)))
            return read_config(TEMPLATE)

    def _home_page(self, poster_height: int) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(Poster(poster_height))
        layout.addWidget(separator())
        body = QVBoxLayout()
        body.setContentsMargins(25, 21, 25, 13)
        body.setSpacing(0)
        fields = QHBoxLayout()
        fields.setSpacing(20)
        name = QVBoxLayout()
        name.setSpacing(8)
        self.name_label = label("caption")
        name.addWidget(self.name_label)
        self.ed_name = QLineEdit()
        self.ed_name.setFixedHeight(46)
        self.ed_name.setPlaceholderText("PLAYER")
        palette = self.ed_name.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
        self.ed_name.setPalette(palette)
        self.ed_name.setMaxLength(6)
        self.ed_name.setMinimumWidth(90)
        self.ed_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        leading = self.ed_name.addAction(icon("user", MUTED), QLineEdit.ActionPosition.LeadingPosition)
        leading.setEnabled(False)
        self.ed_name.returnPressed.connect(self._primary)
        self.name_label.setBuddy(self.ed_name)
        name.addWidget(self.ed_name)
        fields.addLayout(name, 2)
        match = QVBoxLayout()
        match.setSpacing(8)
        self.mode_label = label("caption")
        match.addWidget(self.mode_label)
        choices = QHBoxLayout()
        choices.setSpacing(8)
        self.mode = QButtonGroup(self)
        for i in range(2):
            btn = button(self._mode_icons, "round", 46)
            btn.setCheckable(True)
            self.mode.addButton(btn, i)
            choices.addWidget(btn, 1)
        match.addLayout(choices)
        fields.addLayout(match, 3)
        body.addLayout(fields)
        body.addSpacing(20)
        self.btn_play = button(self._primary, "primary", 55)
        self.btn_play.setIconSize(QSize(21, 21))
        body.addWidget(self.btn_play)
        body.addStretch()
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.state_icon = QLabel()
        self.state_icon.setFixedSize(18, 18)
        self.lbl_status = label("status")
        self.lbl_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.btn_settings = button(self._open_settings, "settings", 32)
        self.btn_settings.setIcon(icon("settings", PAPER))
        footer.addWidget(self.state_icon)
        footer.addWidget(self.lbl_status, 1)
        footer.addWidget(self.btn_settings)
        body.addLayout(footer)
        layout.addLayout(body, 1)
        self.pages.addWidget(page)
        self.btn_play.setFocus(Qt.FocusReason.OtherFocusReason)

    def _settings_page(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(10)
        header = QHBoxLayout()
        self.header = label("heading")
        header.addWidget(self.header, 1)
        self.lang_label = label("status")
        header.addWidget(self.lang_label)
        self.languages = QButtonGroup(self)
        for i, lang in enumerate(("ru", "en")):
            btn = button(lambda _, code=lang: self._set_language(code), "small", 34)
            btn.setCheckable(True)
            btn.setText(lang.upper())
            btn.setAccessibleName(("Русский", "English")[i])
            self.languages.addButton(btn, i)
            header.addWidget(btn)
        layout.addLayout(header)
        layout.addStretch()
        layout.addWidget(separator())
        self.path_rows = []
        for i, title in enumerate(GAMES):
            layout.addStretch()
            row = QHBoxLayout()
            row.setSpacing(12)
            status = QLabel()
            status.setFixedSize(24, 24)
            row.addWidget(status)
            info = QVBoxLayout()
            info.setSpacing(4)
            info.addWidget(label("game", title))
            path = label("path")
            path.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            info.addWidget(path)
            row.addLayout(info, 1)
            browse = button(lambda _, index=i: self._browse(index), "small", 36)
            browse.setIcon(icon("folder"))
            row.addWidget(browse)
            self.path_rows.append((status, path, browse))
            layout.addLayout(row)
            layout.addStretch()
        layout.addWidget(separator())
        layout.addStretch()
        self.chk_lines = Switch()
        self.chk_gloves = Switch()
        self.chk_loop = Switch()
        for checkbox in (self.chk_lines, self.chk_gloves, self.chk_loop):
            layout.addWidget(checkbox)
        layout.addStretch()
        layout.addWidget(separator())
        layout.addStretch()
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.btn_test = button(lambda: self._start(["--test-transition"]), "small")
        self.btn_rebuild = button(lambda: self._start(["--rebuild-only"]), "small")
        self.btn_done = button(self._back, "done")
        self.btn_done.setMinimumWidth(106)
        footer.addWidget(self.btn_test)
        footer.addWidget(self.btn_rebuild)
        footer.addStretch()
        footer.addWidget(self.btn_done)
        layout.addLayout(footer)
        self.pages.addWidget(page)

    def _populate(self) -> None:
        br = self.cfg["games"]["buckshot_roulette"]
        name = str(br["player_name"] or "")[:6]
        self.ed_name.setText("" if name == "PLAYER" else name)
        self.mode.button(0 if br["single_round_roulette"] else 1).setChecked(True)
        self.chk_gloves.setChecked(bool(br["fam_white_gloves"]))
        self.chk_lines.setChecked(bool(br["fam_lines"]))
        self.chk_loop.setChecked(bool(self.cfg["transition"]["loop_on_return"]))

    def _save(self) -> bool:
        self.cfg["language"] = self.lang
        br = self.cfg["games"]["buckshot_roulette"]
        br["player_name"] = self.ed_name.text().strip() or "PLAYER"
        br["single_round_roulette"] = self.mode.checkedId() == 0
        br["fam_white_gloves"] = self.chk_gloves.isChecked()
        br["fam_lines"] = self.chk_lines.isChecked()
        self.cfg["transition"]["loop_on_return"] = self.chk_loop.isChecked()
        if self.cfg != self.original or not self.cfg_path.is_file():
            try:
                write_config(self.cfg_path, self.cfg)
            except OSError as exc:
                self._alert(self.t("config_error"), str(exc))
                return False
            self.original = deepcopy(self.cfg)
        return True

    def _set_language(self, lang: str) -> None:
        self.lang = lang
        self._translate()

    def _mode_icons(self) -> None:
        for i, key in enumerate(("one", "three")):
            btn = self.mode.button(i)
            btn.setIcon(icon(key, "#ff8877" if btn.isChecked() else MUTED))

    def _translate(self) -> None:
        self.name_label.setText(self.t("name").upper())
        self.ed_name.setAccessibleName(self.t("name"))
        self.ed_name.setToolTip(self.t("name_hint"))
        self.mode_label.setText(self.t("mode").upper())
        for i, key in enumerate(("one", "three")):
            self.mode.button(i).setText(" " + self.t(key))
        self._mode_icons()
        self.header.setText(self.t("settings"))
        self.btn_settings.setText(" " + self.t("settings"))
        self.lang_label.setText(self.t("language") + "  ")
        self.languages.button(int(self.lang == "en")).setChecked(True)
        for i, (_, _, browse) in enumerate(self.path_rows):
            browse.setText(" " + self.t("browse"))
            browse.setAccessibleName(self.t("browse") + " " + GAMES[i])
        self.chk_gloves.setText(self.t("gloves"))
        self.chk_lines.setText(self.t("lines"))
        self.chk_loop.setText(self.t("loop"))
        self.btn_test.setText(self.t("test"))
        self.btn_rebuild.setText(self.t("rebuild"))
        self.btn_done.setText(self.t("done"))
        self._refresh()

    def _open_settings(self) -> None:
        if self.proc is None:
            self.pages.setCurrentIndex(1)
            self._refresh()

    def _back(self) -> None:
        if self.pages.currentIndex() == 1 and self._save():
            self.pages.setCurrentIndex(0)
            self._refresh()

    @staticmethod
    def _filenames(i: int) -> tuple[str, ...]:
        if i == 0:
            return G1_LAUNCHER, G1_SHIPPING
        return (G2_LINUX, G2_WINDOWS) if IS_LINUX else (G2_WINDOWS,)

    def _browse(self, i: int) -> None:
        current = self.paths[i]
        start = current.parent if current.is_file() else default_steam_common_dir()
        extensions = "*.exe *.x86_64" if i == 1 and IS_LINUX else "*.exe"
        chosen, _ = QFileDialog.getOpenFileName(self, GAMES[i], str(start), f"{GAMES[i]} ({extensions})")
        if not chosen:
            return
        selected = Path(chosen)
        if not game_binary_valid(selected, i + 1):
            self._alert(self.t("select").format(file=" / ".join(self._filenames(i))))
            return
        self.paths[i] = selected
        if i == 0:
            game = self.cfg["games"]["drunken_goddess_reflux"]
            game["launcher_exe"] = str(selected)
            game["shipping_exe"] = str(shipping_for(selected))
        else:
            self.cfg["games"]["buckshot_roulette"]["exe_path"] = str(selected)
        self.status = ""
        self._refresh()

    def _missing(self) -> list[int]:
        return [i for i, path in enumerate(self.paths) if not game_binary_valid(path, i + 1)]

    def _refresh(self) -> None:
        missing = self._missing()
        running = self.proc is not None
        for i, (badge, path, _) in enumerate(self.path_rows):
            good = i not in missing
            badge.setPixmap(icon("check" if good else "warn", GREEN if good else GOLD).pixmap(22, 22))
            full = str(self.paths[i]) if good else self.t("select").format(file=self._filenames(i)[0])
            path.setToolTip(full)
            path.setText(path.fontMetrics().elidedText(full, Qt.TextElideMode.ElideMiddle, max(path.width() - 3, 220)))
            path.setStyleSheet("color: #bcb4aa" if good else "color: " + GOLD)
        self.btn_test.setEnabled(not running and 1 not in missing)
        self.btn_rebuild.setEnabled(not running and not missing)
        self.btn_settings.setEnabled(not running)
        self.ed_name.setEnabled(not running)
        for btn in self.mode.buttons():
            btn.setEnabled(not running)
        if running:
            message = self.t("stopping" if self.stopping else self.status or "starting")
            if self.status == "sprites" and not self.stopping:
                message += "  " + self.progress
            badge_name, color = "busy", GOLD
            action = "end_test" if self.testing else "stop"
            if self.rebuilding or self.status in ("patch", "sprites", "audio"):
                action = "cancel"
            if self.stopping:
                action = "stopping"
            action_icon = icon("stop", RED)
        elif missing:
            message = self.t("missing") if len(missing) == 2 else self.t("missing_one").format(game=GAMES[missing[0]])
            badge_name, color = "warn", GOLD
            action = "locate" if len(missing) == 2 else "locate_one"
            action_icon = icon("folder", "#1b100d")
        else:
            message = self.t("rebuilt" if self.status == "rebuilt" else "ready")
            badge_name, color = "check", GREEN
            action, action_icon = "play", icon("play", "#1b100d")
        self.lbl_status.setText(message)
        self.state_icon.setPixmap(icon(badge_name, color).pixmap(18, 18))
        self.btn_play.setEnabled(not self.stopping)
        self.btn_play.setText(" " + self.t(action).upper())
        self.btn_play.setIcon(action_icon)
        self.btn_play.setObjectName("stop" if running else "primary")
        self.btn_play.style().unpolish(self.btn_play)
        self.btn_play.style().polish(self.btn_play)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and hasattr(self, "path_rows"):
            self._refresh()

    def _primary(self) -> None:
        if self.proc is not None:
            self._stop()
        elif self._missing():
            self._open_settings()
        else:
            self._start([])

    def _start(self, options: list[str]) -> None:
        if self.proc is not None:
            return
        missing = self._missing()
        if 1 in missing or (0 in missing and "--test-transition" not in options):
            self._open_settings()
            return
        if not self._save():
            return
        self.pages.setCurrentIndex(0)
        self.log_tail = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.status = "starting"
        self.progress = ""
        self.testing = "--test-transition" in options
        self.rebuilding = "--rebuild-only" in options
        args = ["--gui", "--config", str(self.cfg_path), *options]
        if not FROZEN:
            args[:0] = ["-u", str(Path(__file__).with_name("launcher.py"))]
        proc = QProcess(self)
        proc.setWorkingDirectory(str(ROOT_DIR))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._output)
        proc.finished.connect(self._finished)
        proc.errorOccurred.connect(self._process_error)
        self.proc = proc
        self._refresh()
        proc.start(sys.executable, args)

    def _output(self) -> None:
        if self.proc is None:
            return
        chunk = self.decoder.decode(bytes(self.proc.readAllStandardOutput()))
        self.log_tail = (self.log_tail + chunk)[-12000:]
        if self.stopping:
            return
        for line in reversed(self.log_tail.splitlines()):
            if line.startswith("[Status] "):
                key, _, progress = line[9:].strip().partition(" ")
                if key in TEXT and (self.status, self.progress) != (key, progress):
                    self.status = key
                    self.progress = progress
                    self._refresh()
                break

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if self.proc is not None and error == QProcess.ProcessError.FailedToStart:
            self.log_tail = self.proc.errorString()
            self._finished(1, QProcess.ExitStatus.CrashExit)

    def _finished(self, code: int, exit_status: QProcess.ExitStatus) -> None:
        if self.proc is None:
            return
        self._output()
        self.proc.deleteLater()
        self.proc = None
        success = code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        self.status = "rebuilt" if self.rebuilding and success and not self.stopping else ""
        self.stopping = False
        self._refresh()
        if not success:
            self._alert(self._error_message(), self.log_tail)
        if self.closing:
            self.close()

    def _error_message(self) -> str:
        for marker, key in (
            ("Buckshot Roulette is already running", "busy_game"),
            ("Blackout Roulette is already running", "busy_mod"),
            ("Save backup", "saves"), ("PermissionError", "access"), ("TimeoutError", "timeout"),
            ("Proton was not found", "proton"), ("FileNotFoundError", "files"),
            ("Errno 28", "space"), ("WinError 112", "space"),
            ("PCK", "mismatch"), ("Patch anchor", "mismatch"), ("GDPC", "mismatch"),
        ):
            if marker in self.log_tail:
                return self.t(key)
        return self.t("failed")

    def _alert(self, message: str, details: str = "") -> None:
        box = QMessageBox(QMessageBox.Icon.Warning, self.windowTitle(), message, parent=self)
        if details:
            box.setDetailedText(details.strip())
        box.exec()

    def _stop(self) -> None:
        if self.proc is not None and not self.stopping:
            self.stopping = True
            self._refresh()
            self.proc.closeWriteChannel()

    def closeEvent(self, event) -> None:
        if self.proc is not None:
            event.ignore()
            self.closing = True
            self._stop()
            return
        if not self.closing:
            self._save()
        super().closeEvent(event)


def main() -> None:
    if FROZEN and "--gui" in sys.argv:
        from launcher import main as worker
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding="utf-8", line_buffering=True)
        worker()
        return
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    root_error = root_launcher_error()
    if root_error:
        QMessageBox.critical(None, "Blackout Roulette", root_error)
        sys.exit(1)
    enable_child_subreaper()
    try:
        win = BlackoutLauncherWindow()
    except OSError as exc:
        QMessageBox.warning(None, "Blackout Roulette", str(exc))
        return
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
