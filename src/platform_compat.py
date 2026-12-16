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


PR_SET_CHILD_SUBREAPER = 36


def enable_child_subreaper() -> bool:
    """Make orphaned descendants re-parent to this process instead of systemd --user.

    Proton hands the game over to a detached Wine process, so it stops being a descendant
    of the launcher. With kernel.yama.ptrace_scope=1 restricted ptrace only allows
    descendants to read /proc/<pid>/mem, which made the mod fail with "Access denied".
    As a child subreaper we adopt those detached processes, keeping the default policy happy
    without running anything as root.
    """
    if not IS_LINUX:
        return False
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        prctl = libc.prctl
        prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
        prctl.restype = ctypes.c_int
        return prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0
    except (OSError, AttributeError):
        return False


def root_launcher_error() -> str | None:
    """Explain why the launcher must not be started as root on Linux.

    Wine/Proton refuses a prefix owned by another user, so Game 1 dies with
    "wine: '<prefix>' is not owned by you" and every generated file ends up root-owned.
    ptrace access for games this launcher spawns itself works without root, so sudo only breaks things.
    """
    if not IS_LINUX or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return None
    sudo_user = os.environ.get("SUDO_USER", "").strip()
    env_user = os.environ.get("USER", "").strip()
    user = sudo_user or (env_user if env_user and env_user != "root" else "")
    user_label = user or "your desktop user"
    chown_owner = f"{user}:" if user else '"$(id -un):$(id -gn)"'
    return (
        "The launcher is running as root (sudo), which cannot work: Wine/Proton refuses a prefix "
        f"owned by another user, so Game 1 fails with \"wine: '<prefix>' is not owned by you\". "
        f"Close it and start the launcher as {user_label} (./BlackoutRoulette.sh). If a sudo run already "
        f"created root-owned files, fix them once with: sudo chown -R {chown_owner} \"$PWD\""
    )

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

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD),
            ("rcMonitor", wt.RECT),
            ("rcWork", wt.RECT),
            ("dwFlags", wt.DWORD),
        ]

    class _WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [
            ("length", wt.UINT),
            ("flags", wt.UINT),
            ("showCmd", wt.UINT),
            ("ptMinPosition", wt.POINT),
            ("ptMaxPosition", wt.POINT),
            ("rcNormalPosition", wt.RECT),
        ]

    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    user32.GetWindowPlacement.argtypes = [wt.HWND, ctypes.POINTER(_WINDOWPLACEMENT)]
    user32.GetWindowPlacement.restype = wt.BOOL
    user32.SetWindowPos.argtypes = [
        wt.HWND,
        wt.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wt.UINT,
    ]
    user32.SetWindowPos.restype = wt.BOOL
    user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    user32.MonitorFromWindow.restype = wt.HMONITOR
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(wt.RECT), wt.DWORD]
    user32.MonitorFromRect.restype = wt.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wt.BOOL
else:
    _MONITORINFO = None  # type: ignore[assignment,misc]
    _WINDOWPLACEMENT = None  # type: ignore[assignment,misc]

SW_MINIMIZE = 6
SW_RESTORE = 9
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_RETURN = 0x0D
_HWND_TOPMOST = wt.HWND(-1) if (IS_WINDOWS and wt is not None) else None
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_MONITOR_DEFAULTTONEAREST = 0x00000002


def _win_find_window(pid: int, title_substring: str, ignore_minimized: bool) -> int | None:
    if user32 is None or wt is None:
        return None
    primary_hwnd: list[int] = []
    fallback_hwnd: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def _cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        is_iconic = bool(user32.IsIconic(hwnd))
        if ignore_minimized and is_iconic:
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
        if is_iconic:
            primary_hwnd.append(hwnd)
            return False
        rect = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            if (rect.right - rect.left) >= 64 and (rect.bottom - rect.top) >= 64:
                primary_hwnd.append(hwnd)
                return False
        if not fallback_hwnd:
            fallback_hwnd.append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    if primary_hwnd:
        return primary_hwnd[0]
    return fallback_hwnd[0] if fallback_hwnd else None


def get_window_rect(hwnd: int | None) -> tuple[int, int, int, int] | None:
    """Return physical (left, top, right, bottom) bounds for a non-minimized game window."""
    if not hwnd:
        return None
    if IS_WINDOWS and user32 is not None and wt is not None:
        try:
            hwnd_arg = int(hwnd)
            if not user32.IsWindowVisible(hwnd_arg) or user32.IsIconic(hwnd_arg):
                return None
            rect = wt.RECT()
            if user32.GetWindowRect(hwnd_arg, ctypes.byref(rect)):
                if (rect.right - rect.left) >= 64 and (rect.bottom - rect.top) >= 64:
                    return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            pass
        return None
    if IS_LINUX and _xdotool_available():
        out = _run_quiet(["xdotool", "getwindowgeometry", "--shell", str(int(hwnd))])
        if out:
            vals: dict[str, int] = {}
            for line in out.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    try:
                        vals[k.strip().upper()] = int(v.strip())
                    except ValueError:
                        pass
            if all(k in vals for k in ("X", "Y", "WIDTH", "HEIGHT")):
                if vals["WIDTH"] >= 64 and vals["HEIGHT"] >= 64:
                    return (vals["X"], vals["Y"], vals["X"] + vals["WIDTH"], vals["Y"] + vals["HEIGHT"])
    return None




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


def get_window_monitor_rect(hwnd: int | None) -> tuple[int, int, int, int] | None:
    """Return physical (left, top, right, bottom) bounds of the monitor hosting hwnd."""
    if not hwnd:
        return None
    if IS_WINDOWS and user32 is not None and wt is not None and _MONITORINFO is not None:
        try:
            hwnd_arg = int(hwnd)
            hmon = None
            if user32.IsIconic(hwnd_arg) and _WINDOWPLACEMENT is not None:
                wp = _WINDOWPLACEMENT()
                wp.length = ctypes.sizeof(_WINDOWPLACEMENT)
                if user32.GetWindowPlacement(hwnd_arg, ctypes.byref(wp)):
                    hmon = user32.MonitorFromRect(ctypes.byref(wp.rcNormalPosition), _MONITOR_DEFAULTTONEAREST)
            if not hmon:
                hmon = user32.MonitorFromWindow(hwnd_arg, _MONITOR_DEFAULTTONEAREST)
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                mon = mi.rcMonitor
                return (int(mon.left), int(mon.top), int(mon.right), int(mon.bottom))
        except Exception:
            pass
        return None
    if IS_LINUX and _xdotool_available():
        out = _run_quiet(["xdotool", "getwindowgeometry", "--shell", str(int(hwnd))])
        if out:
            vals: dict[str, int] = {}
            for line in out.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    try:
                        vals[k.strip().upper()] = int(v.strip())
                    except ValueError:
                        pass
            if all(k in vals for k in ("X", "Y", "WIDTH", "HEIGHT")):
                return (vals["X"], vals["Y"], vals["X"] + vals["WIDTH"], vals["Y"] + vals["HEIGHT"])
    return None


def raise_topmost_fullscreen_window(hwnd: int | None) -> None:
    """Keep a native overlay window HWND_TOPMOST and matched to its monitor's physical bounds."""
    if not IS_WINDOWS or user32 is None or wt is None or _MONITORINFO is None or not hwnd:
        return
    try:
        hwnd_arg = int(hwnd)
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        hmon = user32.MonitorFromWindow(hwnd_arg, _MONITOR_DEFAULTTONEAREST)
        cur = wt.RECT()
        if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)) and user32.GetWindowRect(hwnd_arg, ctypes.byref(cur)):
            mon = mi.rcMonitor
            if (
                cur.left != mon.left
                or cur.top != mon.top
                or cur.right != mon.right
                or cur.bottom != mon.bottom
            ):
                user32.SetWindowPos(
                    hwnd_arg,
                    _HWND_TOPMOST,
                    mon.left,
                    mon.top,
                    mon.right - mon.left,
                    mon.bottom - mon.top,
                    _SWP_NOACTIVATE,
                )
                return
        user32.SetWindowPos(
            hwnd_arg,
            _HWND_TOPMOST,
            0,
            0,
            0,
            0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
        )
    except Exception:
        pass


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
