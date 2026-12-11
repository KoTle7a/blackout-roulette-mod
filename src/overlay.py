"""Fullscreen TopMost black transition overlay with fade-in, audio playback, and fade-out."""

import ctypes
import ctypes.wintypes as wt
from pathlib import Path
from typing import Callable

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore[assignment]

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt, QUrl
from PyQt6.QtGui import QColor, QGuiApplication, QPalette
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QApplication, QWidget

if hasattr(ctypes, "WinDLL"):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if hasattr(user32, "SetProcessDpiAwarenessContext"):
        try:
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
else:
    user32 = None  # type: ignore[assignment]

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM) if hasattr(ctypes, "WINFUNCTYPE") else None
if user32 is not None:
    user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
    user32.EnumWindows.restype = wt.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsWindowVisible.restype = wt.BOOL
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsIconic.restype = wt.BOOL
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetForegroundWindow.restype = wt.BOOL
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wt.BOOL


def find_visible_window_for_pid(
    pid: int,
    title_substring: str = "",
    ignore_minimized: bool = False,
) -> int | None:
    """Return an HWND belonging to pid that is visible (and optionally matches title / non-minimized)."""
    matched_hwnd: list[int] = []

    @WNDENUMPROC
    def _cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        if ignore_minimized and user32.IsIconic(hwnd):
            return True
        win_pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value != pid:
            return True
        if title_substring:
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if title_substring.lower() not in buf.value.lower():
                return True
        matched_hwnd.append(hwnd)
        return False

    user32.EnumWindows(_cb, 0)
    return matched_hwnd[0] if matched_hwnd else None


def minimize_windows_for_pids(pids: list[int]) -> None:
    """Minimize visible windows belonging to the given PIDs (call before NtSuspendProcess)."""
    for pid in pids:
        hwnd = find_visible_window_for_pid(pid, ignore_minimized=True)
        if hwnd:
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE


def restore_window_for_pids(pids: list[int], title_substring: str = "") -> int | None:
    """Restore and focus the first window matching the given PIDs."""
    for pid in pids:
        hwnd = find_visible_window_for_pid(pid, title_substring=title_substring) or find_visible_window_for_pid(pid)
        if hwnd:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return hwnd
    return None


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

        # Cover entire virtual geometry across monitors
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.virtualGeometry())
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
        try:
            self._audio_out = QAudioOutput(self)
            self._audio_out.setVolume(1.0)
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio_out)
            self._player.setSource(QUrl.fromLocalFile(str(audio_path.resolve())))
            self._player.play()
        except Exception:
            pass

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
        for pid in pids_to_check:
            hwnd = find_visible_window_for_pid(
                pid, target_window_title, ignore_minimized=require_non_minimized
            ) or find_visible_window_for_pid(pid, ignore_minimized=require_non_minimized)
            if hwnd:
                return hwnd
        return None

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
        if hwnd:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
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
