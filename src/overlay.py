"""Fullscreen TopMost black transition overlay with fade-in, audio playback, and fade-out."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore[assignment]

from PyQt6.QtCore import QEasingCurve, QEventLoop, QObject, QPoint, QRect, QTimer, QUrl, QVariantAnimation, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPalette, QScreen
from PyQt6.QtWidgets import QApplication, QWidget

try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError:
    QAudioOutput = None  # type: ignore[assignment,misc]
    QMediaPlayer = None  # type: ignore[assignment,misc]

from platform_compat import (
    IS_LINUX,
    find_visible_window_by_title,
    find_visible_window_for_pid as _find_visible_window_for_pid,
    minimize_windows_for_pids as _minimize_windows_for_pids,
    process_alive,
    raise_topmost_fullscreen_window,
    restore_and_focus_window,
    restore_window_for_pids as _restore_window_for_pids,
    window_tools_available,
)


def find_visible_window_for_pid(
    pid: int,
    title_substring: str = "",
    ignore_minimized: bool = False,
) -> int | None:
    """Return a window handle belonging to pid that is visible (optionally title-matching)."""
    return _find_visible_window_for_pid(pid, title_substring, ignore_minimized)


def minimize_windows_for_pids(pids: list[int]) -> None:
    """Minimize visible windows belonging to the given PIDs (call before suspending)."""
    _minimize_windows_for_pids(pids)


def restore_window_for_pids(pids: list[int], title_substring: str = "") -> int | None:
    """Restore and focus the first window matching the given PIDs."""
    return _restore_window_for_pids(pids, title_substring)


def find_target_window(
    pids: list[int],
    title_substring: str = "",
    require_non_minimized: bool = False,
) -> int | None:
    """Find the handoff window by PID, then by title when it is not up yet."""
    for pid in pids:
        hwnd = find_visible_window_for_pid(
            pid, title_substring, ignore_minimized=require_non_minimized
        ) or find_visible_window_for_pid(pid, ignore_minimized=require_non_minimized)
        if hwnd:
            return hwnd
    if title_substring:
        return find_visible_window_by_title(title_substring, ignore_minimized=require_non_minimized)
    return None


def _play_with_system_player(audio_path: Path) -> bool:
    """Fallback audio playback on Linux when QtMultimedia is unavailable."""
    for player in ("paplay", "pw-play", "aplay"):
        exe = shutil.which(player)
        if not exe:
            continue
        try:
            subprocess.Popen(
                [exe, str(audio_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            continue
    return False


class BlackoutOverlayWindow(QWidget):
    """Frameless TopMost black screen covering a single display with opacity fade."""

    def __init__(self, bg_hex: str = "#000000", screen: QScreen | None = None) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor(bg_hex))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.setCursor(Qt.CursorShape.BlankCursor)

        self.target_screen: QScreen | None = None
        self.bound_geometry = QRect()
        self.bind_to_screen(screen)

        self.setWindowOpacity(0.0)
        self._anim: QVariantAnimation | None = None
        self._player: QMediaPlayer | None = None
        self._audio_out: QAudioOutput | None = None

    def bind_to_screen(self, screen: QScreen | None = None) -> None:
        """Attach this overlay to a dedicated QScreen to avoid mixed-DPI virtual gaps."""
        if screen is None:
            screens = QGuiApplication.screens()
            screen = screens[0] if screens else None
        self.target_screen = screen
        if screen is not None:
            if hasattr(self, "setScreen"):
                self.setScreen(screen)
            geom = QRect(screen.geometry())
            self.bound_geometry = geom
            self.setGeometry(geom)
            handle = self.windowHandle()
            if handle is not None and hasattr(handle, "setScreen"):
                handle.setScreen(screen)
        else:
            geom = QRect(0, 0, 1920, 1080)
            self.bound_geometry = geom
            self.setGeometry(geom)

    def raise_topmost(self) -> None:
        """Raise above sibling Qt windows and re-assert Win32 HWND_TOPMOST without activating."""
        self.raise_()
        if self.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
            raise_topmost_fullscreen_window(int(self.winId()))

    def show_fullscreen_topmost(self) -> None:
        """Show fullscreen strictly on target_screen so mixed-DPI monitors never clip."""
        self.bind_to_screen(self.target_screen)
        self.showFullScreen()
        self.raise_topmost()

    def play_audio(self, audio_path: Path | None) -> None:
        """Play transition WAV/MP3 asynchronously via QtMultimedia with winsound fallback."""
        if audio_path is None or not audio_path.exists():
            return
        if winsound is not None and audio_path.suffix.lower() == ".wav":
            try:
                winsound.PlaySound(str(audio_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
                return
            except Exception:
                pass
        if QAudioOutput is None or QMediaPlayer is None:
            if IS_LINUX:
                _play_with_system_player(audio_path)
            return
        try:
            self._audio_out = QAudioOutput(self)
            self._audio_out.setVolume(1.0)
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio_out)
            self._player.setSource(QUrl.fromLocalFile(str(audio_path.resolve())))
            self._player.play()
        except Exception:
            if IS_LINUX:
                _play_with_system_player(audio_path)

    def fade_to(self, target_opacity: float, duration_ms: int, on_finished: Callable[[], None] | None = None) -> None:
        if duration_ms <= 0:
            self.setWindowOpacity(target_opacity)
            if on_finished:
                on_finished()
            return
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration_ms)
        self._anim.setStartValue(float(self.windowOpacity()))
        self._anim.setEndValue(float(target_opacity))
        self._anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._anim.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        if on_finished:
            self._anim.finished.connect(on_finished)
        self._anim.start()


def _match_screen_for_rect(
    screens: list[QScreen],
    rect: tuple[int, int, int, int],
) -> QScreen | None:
    """Resolve a monitor/window rect to its matching QScreen across mixed-DPI layouts."""
    if not screens:
        return None
    left, top, right, bottom = rect
    cx = (left + right) // 2
    cy = (top + bottom) // 2

    for scr in screens:
        g = scr.geometry()
        if g.x() == left and g.y() == top:
            return scr

    for scr in screens:
        g = scr.geometry()
        dpr = float(scr.devicePixelRatio() or 1.0)
        phys = QRect(g.x(), g.y(), round(g.width() * dpr), round(g.height() * dpr))
        if phys.contains(cx, cy):
            return scr

    hit = QGuiApplication.screenAt(QPoint(cx, cy)) if QGuiApplication.instance() is not None else None
    if hit is not None:
        return hit
    for scr in screens:
        if QRect(scr.geometry()).contains(cx, cy):
            return scr

    def _dist2(scr: QScreen) -> float:
        g = scr.geometry()
        dpr = float(scr.devicePixelRatio() or 1.0)
        sx = g.x() + (g.width() * dpr) / 2.0
        sy = g.y() + (g.height() * dpr) / 2.0
        return (sx - cx) ** 2 + (sy - cy) ** 2

    return min(screens, key=_dist2)


def resolve_target_screens(
    target_monitor_rects: list[tuple[int, int, int, int]] | None = None,
    target_screen_indices: list[int] | None = None,
    include_primary_screen: bool = False,
) -> list[QScreen]:
    """Return deduplicated QScreens strictly for the game monitor(s), never unrelated displays."""
    screens = list(QGuiApplication.screens())
    if not screens:
        return []

    chosen: list[QScreen] = []

    def _add(scr: QScreen | None) -> None:
        if scr is not None and not any(existing == scr for existing in chosen):
            chosen.append(scr)

    for rect in target_monitor_rects or ():
        _add(_match_screen_for_rect(screens, rect))

    for idx in target_screen_indices or ():
        if 0 <= int(idx) < len(screens):
            _add(screens[int(idx)])

    if include_primary_screen or not chosen:
        _add(QGuiApplication.primaryScreen() or screens[0])

    return chosen


class _BlackoutOverlayController(QObject):
    """Manage fullscreen TopMost overlay windows for the active game display(s) only."""

    def __init__(
        self,
        app: QApplication,
        bg_hex: str = "#000000",
        target_screens: list[QScreen] | None = None,
    ) -> None:
        super().__init__()
        self._app = app
        self._bg_hex = bg_hex
        self._opacity = 0.0
        self._closed = False
        self._anim: QVariantAnimation | None = None
        self.windows: list[BlackoutOverlayWindow] = []
        self._watched_screens: list[QScreen] = []
        self._target_screens: list[QScreen] | None = list(target_screens) if target_screens else None
        self._audio_host: BlackoutOverlayWindow | None = None

        self._app.screenAdded.connect(self._on_screens_changed)
        self._app.screenRemoved.connect(self._on_screens_changed)

    def _on_screens_changed(self, *_args: object) -> None:
        if not self._closed:
            self.sync_screens(force_show=False)

    def _watch_screen(self, screen: QScreen) -> None:
        if any(s == screen for s in self._watched_screens):
            return
        self._watched_screens.append(screen)
        screen.geometryChanged.connect(self._on_screens_changed)
        screen.physicalDotsPerInchChanged.connect(self._on_screens_changed)

    def _desired_screens(self) -> list[QScreen | None]:
        screens = list(QGuiApplication.screens())
        if not screens:
            return [None]
        if self._target_screens:
            active = [scr for scr in screens if any(t == scr for t in self._target_screens)]
            if active:
                return list(active)
        primary = QGuiApplication.primaryScreen()
        return [primary if (primary is not None and any(s == primary for s in screens)) else screens[0]]

    def sync_screens(self, force_show: bool = False) -> None:
        """Create/update one fullscreen overlay window per target QScreen."""
        if self._closed:
            return
        desired = self._desired_screens()
        for scr in desired:
            if scr is not None:
                self._watch_screen(scr)

        remaining = list(self.windows)
        next_windows: list[BlackoutOverlayWindow] = []
        for scr in desired:
            match_idx = next(
                (i for i, w in enumerate(remaining) if w.target_screen == scr),
                None,
            )
            if match_idx is not None:
                win = remaining.pop(match_idx)
                geom_changed = scr is not None and win.bound_geometry != QRect(scr.geometry())
                if force_show or geom_changed:
                    win.bind_to_screen(scr)
                need_show = force_show or geom_changed
            else:
                win = BlackoutOverlayWindow(bg_hex=self._bg_hex, screen=scr)
                need_show = True
            win.setWindowOpacity(self._opacity)
            next_windows.append(win)
            if need_show:
                win.show_fullscreen_topmost()

        for stale in remaining:
            stale.hide()
            stale.close()
            stale.deleteLater()

        self.windows = next_windows
        if self._audio_host not in self.windows:
            self._audio_host = self.windows[0] if self.windows else None

    def show_all(self) -> None:
        self.sync_screens(force_show=True)
        self.raise_all()

    def raise_all(self) -> None:
        for win in self.windows:
            win.raise_topmost()

    def set_opacity(self, value: float) -> None:
        self._opacity = max(0.0, min(1.0, float(value)))
        for win in self.windows:
            win.setWindowOpacity(self._opacity)

    def play_audio(self, audio_path: Path | None) -> None:
        if not self.windows:
            self.sync_screens(force_show=False)
        if self._audio_host is not None:
            self._audio_host.play_audio(audio_path)

    def fade_to(self, target_opacity: float, duration_ms: int, on_finished: Callable[[], None] | None = None) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        if duration_ms <= 0:
            self.set_opacity(target_opacity)
            if on_finished:
                on_finished()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(duration_ms)
        anim.setStartValue(float(self._opacity))
        anim.setEndValue(float(target_opacity))
        anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        anim.valueChanged.connect(lambda v: self.set_opacity(float(v)))
        if on_finished:
            anim.finished.connect(on_finished)
        self._anim = anim
        anim.start()

    def close_all(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        for sig, slot in (
            (self._app.screenAdded, self._on_screens_changed),
            (self._app.screenRemoved, self._on_screens_changed),
        ):
            try:
                sig.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        for scr in self._watched_screens:
            try:
                sigs = (scr.geometryChanged, scr.physicalDotsPerInchChanged)
            except RuntimeError:
                continue
            for sig in sigs:
                try:
                    sig.disconnect(self._on_screens_changed)
                except (TypeError, RuntimeError):
                    pass
        self._watched_screens.clear()
        for win in self.windows:
            win.hide()
            win.close()
            win.deleteLater()
        self.windows.clear()
        self._audio_host = None


def run_transition_overlay(
    audio_file: Path | None,
    bg_hex: str,
    fade_in_ms: int,
    hold_min_ms: int,
    fade_out_ms: int,
    max_wait_ms: int,
    on_blackout_reached: Callable[[], int | None],
    target_window_title: str = "Buckshot",
    target_pid_getter: Callable[[], int | None] | None = None,
    require_non_minimized: bool = False,
    ready_check: Callable[[], bool] | None = None,
    target_monitor_rects: list[tuple[int, int, int, int]] | None = None,
    target_screen_indices: list[int] | None = None,
    include_primary_screen: bool = False,
    check_cancel: Callable[[], None] = lambda: None,
) -> None:
    """Show black overlay on involved display(s), invoke handoff when opaque, wait for target window, then fade out."""
    app = QApplication.instance() or QApplication([])
    target_screens = resolve_target_screens(
        target_monitor_rects=target_monitor_rects,
        target_screen_indices=target_screen_indices,
        include_primary_screen=include_primary_screen,
    )
    overlay = _BlackoutOverlayController(app=app, bg_hex=bg_hex, target_screens=target_screens)
    loop = QEventLoop()
    callback_error: list[BaseException] = []
    state = {
        "target_pid": None,
        "min_hold_done": False,
        "window_ready": False,
        "fading_out": False,
        "started": None,
    }

    def _resolve_target_hwnd() -> int | None:
        pids_to_check: list[int] = []
        if target_pid_getter is not None:
            dyn_pid = target_pid_getter()
            if dyn_pid:
                pids_to_check.append(dyn_pid)
        if state["target_pid"] and state["target_pid"] not in pids_to_check:
            pids_to_check.append(state["target_pid"])
        return find_target_window(
            pids_to_check, target_window_title, require_non_minimized=require_non_minimized
        )

    def maybe_begin_fade_out() -> None:
        if state["fading_out"]:
            return
        if not (state["min_hold_done"] and state["window_ready"]):
            return
        state["fading_out"] = True
        hwnd = _resolve_target_hwnd()
        if not hwnd and state["target_pid"]:
            hwnd = find_visible_window_for_pid(state["target_pid"], target_window_title) or find_visible_window_for_pid(
                state["target_pid"]
            )
        restore_and_focus_window(hwnd)
        overlay.raise_all()

        overlay.fade_to(0.0, fade_out_ms, on_finished=loop.quit)

    poll_timer = QTimer()
    poll_timer.setInterval(50)

    def guarded(callback):
        # Exceptions escaping a PyQt slot can abort the process with Game 1 frozen.
        def call() -> None:
            try:
                check_cancel()
                callback()
            except BaseException as exc:
                callback_error.append(exc)
                loop.quit()
        return call

    def poll_target_window() -> None:
        if state["started"] is None or state["fading_out"]:
            return
        elapsed_ms = (time.monotonic() - state["started"]) * 1000
        state["min_hold_done"] = elapsed_ms >= hold_min_ms
        overlay.sync_screens(force_show=False)
        overlay.raise_all()
        if not state["window_ready"]:
            if _resolve_target_hwnd():
                if ready_check is None or ready_check():
                    state["window_ready"] = True
            elif (
                IS_LINUX
                and not window_tools_available()
                and state["target_pid"]
                and process_alive(state["target_pid"])
                and (ready_check is None or ready_check())
            ):
                # Wayland without xdotool/wmctrl: assume the process is on screen.
                state["window_ready"] = True
        if elapsed_ms >= max_wait_ms:
            state["window_ready"] = True
        maybe_begin_fade_out()

    poll_timer.timeout.connect(guarded(poll_target_window))

    def after_fade_in() -> None:
        state["target_pid"] = on_blackout_reached()
        state["started"] = time.monotonic()
        overlay.sync_screens(force_show=False)
        overlay.raise_all()

    try:
        overlay.show_all()
        overlay.play_audio(audio_file)
        poll_timer.start()
        overlay.fade_to(1.0, fade_in_ms, on_finished=guarded(after_fade_in))
        if not callback_error:
            loop.exec()
    finally:
        poll_timer.stop()
        overlay.close_all()
    if callback_error:
        raise callback_error[0]


if __name__ == "__main__":
    root_dir = Path(__file__).resolve().parent.parent
    wav_path = root_dir / "assets" / "transition.wav"
    print(f"[Overlay Self-Test] audio={wav_path if wav_path.is_file() else 'none'}")
    run_transition_overlay(
        audio_file=wav_path if wav_path.is_file() else None,
        bg_hex="#000000",
        fade_in_ms=250,
        hold_min_ms=1400,
        fade_out_ms=600,
        max_wait_ms=1500,
        on_blackout_reached=lambda: None,
        target_window_title="",
    )
