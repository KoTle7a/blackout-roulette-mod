"""Fullscreen TopMost black transition overlay with fade-in, audio playback, and fade-out."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Callable

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore[assignment]

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QTimer, Qt, QUrl
from PyQt6.QtGui import QColor, QGuiApplication, QPalette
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
    """Frameless TopMost black screen covering the virtual desktop with opacity fade."""

    def __init__(self, bg_hex: str = "#000000") -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor(bg_hex))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.setCursor(Qt.CursorShape.BlankCursor)

        # Cover the whole virtual desktop across all monitors
        screens = QGuiApplication.screens()
        if screens:
            geometry = QRect(screens[0].geometry())
            for screen in screens[1:]:
                geometry = geometry.united(screen.geometry())
            self.setGeometry(geometry)
        else:
            self.setGeometry(0, 0, 1920, 1080)

        self.setWindowOpacity(0.0)
        self._anim: QPropertyAnimation | None = None
        self._player: QMediaPlayer | None = None
        self._audio_out: QAudioOutput | None = None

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
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(duration_ms)
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(target_opacity)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        if on_finished:
            self._anim.finished.connect(on_finished)
        self._anim.start()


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
) -> None:
    """Show black overlay, invoke handoff when opaque, wait for target window, then fade out."""
    app = QApplication.instance() or QApplication([])
    overlay = BlackoutOverlayWindow(bg_hex=bg_hex)
    overlay.showFullScreen()
    overlay.raise_()
    overlay.play_audio(audio_file)

    state = {
        "target_pid": None,
        "min_hold_done": False,
        "window_ready": False,
        "fading_out": False,
        "elapsed_wait_ms": 0,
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

        def _finish_fade() -> None:
            overlay.hide()
            overlay.close()
            overlay.deleteLater()
            app.quit()

        overlay.fade_to(0.0, fade_out_ms, on_finished=_finish_fade)

    poll_timer = QTimer()
    poll_timer.setInterval(100)

    def poll_target_window() -> None:
        state["elapsed_wait_ms"] += 100
        if not state["window_ready"]:
            if _resolve_target_hwnd():
                if ready_check is None or ready_check():
                    state["window_ready"] = True
            elif (
                IS_LINUX
                and not window_tools_available()
                and state["target_pid"]
                and process_alive(state["target_pid"])
            ):
                # Wayland without xdotool/wmctrl: assume the process is on screen.
                state["window_ready"] = True
        if state["elapsed_wait_ms"] >= max_wait_ms:
            state["window_ready"] = True
        if state["window_ready"] and state["min_hold_done"]:
            poll_timer.stop()
            maybe_begin_fade_out()

    poll_timer.timeout.connect(poll_target_window)

    def after_fade_in() -> None:
        state["target_pid"] = on_blackout_reached()
        QTimer.singleShot(hold_min_ms, _mark_min_hold)
        poll_timer.start()

    def _mark_min_hold() -> None:
        state["min_hold_done"] = True
        maybe_begin_fade_out()

    overlay.fade_to(1.0, fade_in_ms, on_finished=after_fade_in)
    app.exec()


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
