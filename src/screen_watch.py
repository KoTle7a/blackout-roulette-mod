"""Win32 GDI screen-brightness watcher for waiting until Game 1 fades to black."""

import ctypes
import ctypes.wintypes as wt
import time
from typing import Callable

from platform_compat import IS_LINUX, capture_screen_image, screen_capture_available
from ue5_memory import find_pids_by_name

if hasattr(ctypes, "WinDLL"):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    if hasattr(user32, "SetProcessDpiAwarenessContext"):
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.ReleaseDC.restype = ctypes.c_int

    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
    gdi32.SetStretchBltMode.restype = ctypes.c_int
    gdi32.SetBrushOrgEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    gdi32.SetBrushOrgEx.restype = wt.BOOL
    gdi32.StretchBlt.argtypes = [
        wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD,
    ]
    gdi32.StretchBlt.restype = wt.BOOL
    gdi32.GetDIBits.argtypes = [
        wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int
else:  # pragma: no cover - non-Windows test stubs
    user32 = None
    gdi32 = None

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SRCCOPY = 0x00CC0020
COLORONCOLOR = 3
HALFTONE = 4
DIB_RGB_COLORS = 0
GRID_W = 8
GRID_H = 6


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wt.DWORD * 3),
    ]


def compute_luma_metrics_bgra(pixel_bytes: bytes) -> tuple[float, float, float]:
    """Compute (avg_luma, p90_luma, max_luma) over top-down 32-bit BGRA/BGRX pixels in range 0..255."""
    total_pixels = len(pixel_bytes) // 4
    if total_pixels <= 0:
        return (255.0, 255.0, 255.0)
    lumas: list[float] = []
    for i in range(0, total_pixels * 4, 4):
        b = pixel_bytes[i]
        g = pixel_bytes[i + 1]
        r = pixel_bytes[i + 2]
        lumas.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
    lumas.sort()
    p90_idx = min(len(lumas) - 1, int(len(lumas) * 0.90))
    return (sum(lumas) / len(lumas), lumas[p90_idx], lumas[-1])


def compute_luma_stats_bgra(pixel_bytes: bytes) -> tuple[float, float]:
    """Compute (avg_luma, max_luma) over top-down 32-bit BGRA/BGRX pixels in range 0..255."""
    avg_luma, _, max_luma = compute_luma_metrics_bgra(pixel_bytes)
    return (avg_luma, max_luma)


_DPI_AWARE_DONE = False


def _ensure_dpi_aware() -> None:
    """Use real screen pixel coordinates even when Windows DPI scaling is enabled."""
    global _DPI_AWARE_DONE
    if _DPI_AWARE_DONE or user32 is None:
        return
    _DPI_AWARE_DONE = True
    try:
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        elif hasattr(user32, "SetProcessDPIAware"):
            user32.SetProcessDPIAware()
    except Exception:
        pass


def _probe_linux_screen_luma(
    grid_w: int = GRID_W,
    grid_h: int = GRID_H,
    region: tuple[int, int, int, int] | None = None,
) -> tuple[float, float, float] | None:
    """Capture the central 80% of the game window/screen with PIL/grim and return (avg, p90, max)."""
    image = capture_screen_image()
    if image is None:
        return None
    try:
        from PIL import Image

        width, height = image.size
        if width <= 0 or height <= 0:
            return None
        left, top, right, bottom = 0, 0, width, height
        if region is not None:
            rl, rt, rr, rb = region
            cl = max(0, min(width, int(rl)))
            ct = max(0, min(height, int(rt)))
            cr = max(0, min(width, int(rr)))
            cb = max(0, min(height, int(rb)))
            if cr - cl >= 16 and cb - ct >= 16:
                left, top, right, bottom = cl, ct, cr, cb
        rw, rh = right - left, bottom - top
        box = (
            left + int(rw * 0.10),
            top + int(rh * 0.10),
            max(left + int(rw * 0.10) + 1, left + int(rw * 0.90)),
            max(top + int(rh * 0.10) + 1, top + int(rh * 0.90)),
        )
        small = image.crop(box).convert("RGB").resize((grid_w, grid_h), Image.Resampling.HAMMING)
        pixels = list(small.getdata())
        lumas = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in pixels]
        if not lumas:
            return None
        lumas.sort()
        p90_idx = min(len(lumas) - 1, int(len(lumas) * 0.90))
        return (sum(lumas) / len(lumas), lumas[p90_idx], lumas[-1])
    except Exception:
        return None


def probe_center_screen_luma(
    grid_w: int = GRID_W,
    grid_h: int = GRID_H,
    region: tuple[int, int, int, int] | None = None,
) -> tuple[float, float, float] | None:
    """Capture the central 80% of the target window (or primary screen) into an 8x6 HALFTONE grid."""
    if IS_LINUX:
        return _probe_linux_screen_luma(grid_w, grid_h, region=region)
    if user32 is None or gdi32 is None:
        return None
    _ensure_dpi_aware()
    if region is not None and (region[2] - region[0]) >= 16 and (region[3] - region[1]) >= 16:
        base_x, base_y = int(region[0]), int(region[1])
        sw, sh = int(region[2] - region[0]), int(region[3] - region[1])
    else:
        base_x, base_y = 0, 0
        sw = user32.GetSystemMetrics(SM_CXSCREEN)
        sh = user32.GetSystemMetrics(SM_CYSCREEN)
    if sw <= 0 or sh <= 0:
        return None

    src_x = base_x + int(sw * 0.10)
    src_y = base_y + int(sh * 0.10)
    src_w = max(1, int(sw * 0.80))
    src_h = max(1, int(sh * 0.80))

    hdc_screen = user32.GetDC(0)
    if not hdc_screen:
        return None
    hdc_mem = None
    hbmp = None
    old_bmp = None
    try:
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
        if not hdc_mem:
            return None
        hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, grid_w, grid_h)
        if not hbmp:
            return None
        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)
        gdi32.SetStretchBltMode(hdc_mem, HALFTONE)
        gdi32.SetBrushOrgEx(hdc_mem, 0, 0, None)
        if not gdi32.StretchBlt(
            hdc_mem, 0, 0, grid_w, grid_h,
            hdc_screen, src_x, src_y, src_w, src_h,
            SRCCOPY,
        ):
            return None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = grid_w
        bmi.bmiHeader.biHeight = -grid_h  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        buf = (ctypes.c_ubyte * (grid_w * grid_h * 4))()
        rows = gdi32.GetDIBits(hdc_mem, hbmp, 0, grid_h, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        if rows != grid_h:
            return None
        return compute_luma_metrics_bgra(bytes(buf))
    finally:
        if hdc_mem and old_bmp:
            gdi32.SelectObject(hdc_mem, old_bmp)
        if hbmp:
            gdi32.DeleteObject(hbmp)
        if hdc_mem:
            gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_screen)


def wait_for_black_screen_guarded(
    sample_luma: Callable[[], tuple[float, ...] | None] = probe_center_screen_luma,
    should_cancel: Callable[[], str | None] | None = None,
    should_proceed_early: Callable[[], str | None] | None = None,
    min_delay_s: float = 0.4,
    confirm_s: float = 0.15,
    timeout_s: float = 4.5,
    avg_threshold: float = 18.0,
    max_threshold: float = 35.0,
    poll_s: float = 0.05,
    clock_fn: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
    proceed_when_probe_missing: bool = False,
) -> bool:
    """Wait until screen stays dark for confirm_s after min_delay_s (or scene changes post-bust).

    Returns True to proceed with transition, or False if cancelled (e.g. draw, recovery, or exit).
    """
    start = clock_fn()
    min_delay = max(0.0, float(min_delay_s))
    confirm_dur = max(0.0, float(confirm_s))
    max_timeout = max(min_delay, float(timeout_s))
    poll_interval = max(0.01, float(poll_s))
    dark_since: float | None = None
    missing_probe_since: float | None = None

    while True:
        if should_cancel is not None:
            cancel_reason = should_cancel()
            if cancel_reason:
                log(f"[UE5] Transition cancelled during blackout wait: {cancel_reason}")
                return False

        now = clock_fn()
        elapsed = now - start
        if elapsed >= max_timeout:
            log("[UE5] Black screen wait timed out while player still busted — proceeding.")
            return True

        if elapsed >= min_delay:
            if should_proceed_early is not None:
                early_reason = should_proceed_early()
                if early_reason:
                    log(f"[UE5] Post-bust scene transition detected ({early_reason}) at {elapsed:.2f}s — proceeding.")
                    return True

            stats = sample_luma()
            if stats is not None:
                missing_probe_since = None
                if len(stats) >= 3:
                    avg_luma, bound_luma, max_luma = stats[0], stats[1], stats[2]
                else:
                    avg_luma, bound_luma = stats[0], stats[1]
                    max_luma = bound_luma
                if avg_luma <= avg_threshold and bound_luma <= max_threshold:
                    if dark_since is None:
                        dark_since = now
                    if (now - dark_since + (1e-6 if confirm_dur > 0 else 0.0)) >= confirm_dur:
                        log(
                            f"[UE5] Confirmed black screen (avg={avg_luma:.1f}, p90/bound={bound_luma:.1f}, max={max_luma:.1f}) "
                            f"for {(now - dark_since) * 1000:.0f} ms."
                        )
                        return True
                else:
                    dark_since = None
            else:
                dark_since = None
                if proceed_when_probe_missing:
                    if missing_probe_since is None:
                        missing_probe_since = now
                    elif (now - missing_probe_since) >= 0.2:
                        log(
                            "[UE5] Screen capture is unavailable on this desktop; "
                            "proceeding on the memory blackout signal alone."
                        )
                        return True

        sleep_fn(poll_interval)


def wait_for_black_screen(
    process_name: str = "",
    min_post_bust_delay_ms: int = 400,
    black_confirm_ms: int = 150,
    black_luma_threshold: float = 18.0,
    max_luma_threshold: float = 35.0,
    timeout_ms: int = 4500,
    poll_interval_ms: int = 50,
    probe_fn: Callable[[], tuple[float, ...] | None] = probe_center_screen_luma,
    is_alive_fn: Callable[[], bool] | None = None,
    clock_fn: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> str:
    """Compatibility wrapper waiting until screen stays dark for black_confirm_ms or timeout expires."""
    if is_alive_fn is None:
        is_alive_fn = (lambda: bool(find_pids_by_name(process_name))) if process_name else (lambda: True)

    log(
        f"[BlackScreen] Bust detected; waiting >= {min_post_bust_delay_ms}ms before black-screen watch "
        f"(confirm={black_confirm_ms}ms, avg<={black_luma_threshold}, bound<={max_luma_threshold:.0f}, timeout={timeout_ms}ms)."
    )

    reason_box = ["black_screen"]

    def _should_cancel() -> str | None:
        if not is_alive_fn():
            reason_box[0] = "process_exited"
            return "game process exited"
        return None

    t_check_timeout = clock_fn()
    ok = wait_for_black_screen_guarded(
        sample_luma=probe_fn,
        should_cancel=_should_cancel,
        min_delay_s=min_post_bust_delay_ms / 1000.0,
        confirm_s=black_confirm_ms / 1000.0,
        timeout_s=timeout_ms / 1000.0,
        avg_threshold=black_luma_threshold,
        max_threshold=float(max_luma_threshold),
        poll_s=poll_interval_ms / 1000.0,
        clock_fn=clock_fn,
        sleep_fn=sleep_fn,
        log=log,
        proceed_when_probe_missing=True,
    )
    if not ok:
        return reason_box[0]
    if (clock_fn() - t_check_timeout) * 1000.0 >= timeout_ms:
        return "timeout"
    return "black_screen"
