from __future__ import annotations

import ctypes
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"

try:
    import ctypes.wintypes as wt
except ImportError:
    wt = None  # type: ignore[assignment]


user32 = None
if IS_WINDOWS and hasattr(ctypes, "WinDLL"):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if hasattr(user32, "SetProcessDpiAwarenessContext"):
        try:
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        except Exception:
            pass

    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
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
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.PostMessageW.restype = wt.BOOL

SW_MINIMIZE = 6
SW_RESTORE = 9
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_RETURN = 0x0D


def _win_find_window(pid: int, title_substring: str, ignore_minimized: bool) -> int | None:
    if user32 is None:
        return None
    matched_hwnd: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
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




def _run_quiet(cmd: list[str], timeout: float = 2.0) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def _session_is_wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get(
        "XDG_SESSION_TYPE", ""
    ).lower() == "wayland"


def _xdotool_available() -> bool:
    return shutil.which("xdotool") is not None


def _wmctrl_available() -> bool:
    return shutil.which("wmctrl") is not None


def window_tools_available() -> bool:
    """Return True when the current platform can enumerate other apps' windows."""
    if IS_WINDOWS:
        return True
    if IS_LINUX:
        return _xdotool_available() or _wmctrl_available()
    return False


def _linux_window_is_minimized(hwnd: int) -> bool:
    state = _run_quiet(["xdotool", "getwindowmapstate", str(hwnd)]).strip().lower()
    return bool(state) and "viewable" not in state


def _linux_find_window(pid: int, title_substring: str, ignore_minimized: bool) -> int | None:
    if _xdotool_available():
        ids = _run_quiet(["xdotool", "search", "--pid", str(pid)]).split()
        for raw_id in ids:
            try:
                hwnd = int(raw_id)
            except ValueError:
                continue
            if title_substring:
                title = _run_quiet(["xdotool", "getwindowname", str(hwnd)]).strip()
                if title_substring.lower() not in title.lower():
                    continue
            if ignore_minimized and _linux_window_is_minimized(hwnd):
                continue
            return hwnd
    if _wmctrl_available():
        for line in _run_quiet(["wmctrl", "-lp"]).splitlines():
            parts = line.split(None, 4)
            if len(parts) < 5:
                continue
            try:
                win_pid = int(parts[2])
                hwnd = int(parts[0], 16)
            except ValueError:
                continue
            if win_pid != pid:
                continue
            if title_substring and title_substring.lower() not in parts[4].lower():
                continue
            return hwnd
    return None


# ---------------------------------------------------------------------------
# Public window API
# ---------------------------------------------------------------------------

def find_visible_window_for_pid(
    pid: int,
    title_substring: str = "",
    ignore_minimized: bool = False,
) -> int | None:
    """Return a window handle for pid that is visible (and optionally title-matching)."""
    if IS_WINDOWS:
        return _win_find_window(pid, title_substring, ignore_minimized)
    if IS_LINUX:
        return _linux_find_window(pid, title_substring, ignore_minimized)
    return None


def find_visible_window_by_title(
    title_substring: str,
    ignore_minimized: bool = False,
) -> int | None:
    """Find a visible window by title on Linux (X11/XWayland), or None."""
    if not IS_LINUX or not title_substring:
        return None
    if _xdotool_available():
        for raw_id in _run_quiet(["xdotool", "search", "--name", title_substring]).split():
            try:
                hwnd = int(raw_id)
            except ValueError:
                continue
            if ignore_minimized and _linux_window_is_minimized(hwnd):
                continue
            return hwnd
    if _wmctrl_available():
        for line in _run_quiet(["wmctrl", "-l"]).splitlines():
            parts = line.split(None, 3)
            if len(parts) < 4:
                continue
            if title_substring.lower() not in parts[3].lower():
                continue
            try:
                hwnd = int(parts[0], 16)
            except ValueError:
                continue
            return hwnd
    return None


def minimize_windows_for_pids(pids: list[int]) -> None:
    """Minimize visible windows belonging to the given PIDs."""
    for pid in pids:
        hwnd = find_visible_window_for_pid(pid, ignore_minimized=True)
        if not hwnd:
            continue
        if IS_WINDOWS and user32 is not None:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
        elif IS_LINUX:
            if _xdotool_available():
                _run_quiet(["xdotool", "windowminimize", str(hwnd)])
            elif _wmctrl_available():
                _run_quiet(["wmctrl", "-i", "-r", hex(hwnd), "-b", "add,hidden"])


def restore_and_focus_window(hwnd: int | None) -> None:
    """Restore (if minimized) and raise a window to the foreground."""
    if not hwnd:
        return
    if IS_WINDOWS and user32 is not None:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
    elif IS_LINUX:
        if _xdotool_available():
            _run_quiet(["xdotool", "windowmap", str(hwnd)])
            _run_quiet(["xdotool", "windowactivate", "--sync", str(hwnd)])
        elif _wmctrl_available():
            _run_quiet(["wmctrl", "-i", "-r", hex(hwnd), "-b", "remove,hidden"])
            _run_quiet(["wmctrl", "-i", "-a", hex(hwnd)])


def restore_window_for_pids(pids: list[int], title_substring: str = "") -> int | None:
    """Restore and focus the first window matching the given PIDs."""
    for pid in pids:
        hwnd = find_visible_window_for_pid(pid, title_substring=title_substring) or find_visible_window_for_pid(
            pid
        )
        if hwnd:
            restore_and_focus_window(hwnd)
            return hwnd
    return None


def send_enter_key(hwnd: int | None) -> bool:
    """Send a single Enter key press to a window."""
    if not hwnd:
        return False
    if IS_WINDOWS and user32 is not None:
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0)
        user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0)
        return True
    if IS_LINUX and _xdotool_available():
        _run_quiet(["xdotool", "key", "--window", str(hwnd), "Return"])
        return True
    return False


def process_alive(pid: int | None) -> bool:
    """Best-effort liveness check for a process id."""
    if not pid:
        return False
    if IS_WINDOWS:
        return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


# ---------------------------------------------------------------------------
# Screen capture
# ---------------------------------------------------------------------------

def _pil_available() -> bool:
    return importlib.util.find_spec("PIL") is not None


def screen_capture_available() -> bool:
    """Return True when a screenshot of the desktop can be taken."""
    if IS_WINDOWS:
        return True
    if not IS_LINUX:
        return False
    if _session_is_wayland():
        return shutil.which("grim") is not None or shutil.which("spectacle") is not None
    return bool(os.environ.get("DISPLAY")) and _pil_available()


def capture_screen_image():
    """Return a PIL Image of the primary desktop, or None when unsupported."""
    if IS_WINDOWS or (IS_LINUX and not _session_is_wayland()):
        if os.environ.get("DISPLAY") or IS_WINDOWS:
            try:
                from PIL import ImageGrab

                return ImageGrab.grab()
            except Exception:
                pass
    if IS_LINUX:
        if shutil.which("grim"):
            try:
                proc = subprocess.run(
                    ["grim", "-t", "png", "-"], capture_output=True, timeout=4
                )
                if proc.returncode == 0 and proc.stdout:
                    from PIL import Image

                    return Image.open(io.BytesIO(proc.stdout)).convert("RGB")
            except Exception:
                pass
        if shutil.which("spectacle"):
            try:
                from PIL import Image

                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                    tmp_path = Path(tmp.name)
                try:
                    proc = subprocess.run(
                        ["spectacle", "-b", "-n", "-o", str(tmp_path)],
                        capture_output=True,
                        timeout=8,
                    )
                    if proc.returncode == 0:
                        # spectacle can return before the PNG is fully flushed.
                        deadline = time.monotonic() + 3.0
                        while time.monotonic() < deadline:
                            try:
                                if tmp_path.is_file() and tmp_path.stat().st_size > 0:
                                    return Image.open(tmp_path).convert("RGB")
                            except OSError:
                                pass
                            time.sleep(0.05)
                finally:
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
            except Exception:
                pass
    return None


# ---------------------------------------------------------------------------
# Wine / Proton helpers
# ---------------------------------------------------------------------------

def is_windows_executable(path: str | Path) -> bool:
    return Path(path).suffix.lower() in (".exe", ".bat", ".cmd")


def to_wine_path(path: str | Path) -> str:
    """Convert a Linux host path into a Wine ``Z:`` drive path."""
    text = Path(path).resolve().as_posix()
    return "Z:" + text.replace("/", "\\")


def game_visible_path(path: str | Path, native: bool) -> str:
    """Return a path the target game can open: host path or Wine path."""
    if native or IS_WINDOWS:
        return str(path)
    return to_wine_path(path)
