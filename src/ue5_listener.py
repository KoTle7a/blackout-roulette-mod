"""Monitor PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe for player alcohol blackout."""

import math
import time
from dataclasses import dataclass
from typing import Callable

from platform_compat import find_visible_window_for_pid, get_window_rect
from screen_watch import probe_center_screen_luma, screen_capture_available, wait_for_black_screen_guarded
from ue5_memory import (
    DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET,
    IS_LINUX,
    MAX_USER_ADDRESS,
    MIN_USER_ADDRESS,
    DrinkerStatusSnapshot,
    NON_LIVE_OBJECT_FLAGS,
    RF_ARCHETYPE_OBJECT,
    RF_CLASS_DEFAULT_OBJECT,
    UE5ProcessReader,
    find_pids_by_name,
    get_module_base,
    get_module_base_with_error,
    is_valid_user_address,
    linux_ptrace_hint,
    newest_pids_first,
)

NON_INSTANCE_FLAGS = NON_LIVE_OBJECT_FLAGS
USTRUCT_SUPERSTRUCT_OFFSET = DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET

MAX_VALID_ALCOHOL = 10000
PERCENT_BUST_THRESHOLD = 0.999


def is_subclass_of(
    reader: UE5ProcessReader,
    cls_ptr: int,
    target_cls: int,
    cache: dict[tuple[int, int], bool],
) -> bool:
    """Return True if cls_ptr equals target_cls or inherits from it via UStruct::SuperStruct."""
    if not cls_ptr or not target_cls:
        return False
    if cls_ptr == target_cls:
        return True
    key = (cls_ptr, target_cls)
    if key in cache:
        return cache[key]

    super_off = getattr(reader, "superstruct_offset", USTRUCT_SUPERSTRUCT_OFFSET)
    cur = cls_ptr
    matched = False
    visited: set[int] = set()
    for _ in range(24):
        if cur == target_cls:
            matched = True
            break
        if not is_valid_user_address(cur) or cur in visited:
            break
        visited.add(cur)
        try:
            cur = reader.read_u64(cur + super_off)
        except (OSError, OverflowError):
            break

    cache[key] = matched
    return matched


def classify_drinker_owner(
    reader: UE5ProcessReader,
    outer_addr: int,
    outer_cls: int,
    sc_player: int,
    sc_bartender: int,
    subclass_cache: dict[tuple[int, int], bool],
) -> str:
    """Classify a DrinkerStatusComponent's outer actor as 'player', 'bartender', or 'other'."""
    if is_subclass_of(reader, outer_cls, sc_bartender, subclass_cache):
        return "bartender"
    if is_subclass_of(reader, outer_cls, sc_player, subclass_cache):
        return "player"

    # Fallback via FNamePool if owner is a Blueprint wrapper/controller/state
    if getattr(reader, "fname_blocks_offset", None) is not None:
        outer_cls_name = reader.get_object_name(outer_cls).lower()
        outer_name = reader.get_object_name(outer_addr).lower()
        combined = f"{outer_cls_name} {outer_name}"
        if "bartender" in combined or "fam" in outer_cls_name:
            return "bartender"
        if "player" in combined:
            return "player"
    return "other"


def find_all_status_components(
    reader: UE5ProcessReader,
    sc_status: int,
    sc_player: int,
    sc_bartender: int,
    subclass_cache: dict[tuple[int, int], bool],
) -> list[tuple[str, int, int, int]]:
    """Return all live (role, comp_addr, outer_addr, flags) for UBCS_DrinkerStatusComponent (including BP subclasses)."""
    hits = reader.iter_live_uobjects({sc_status}, include_subclasses=True, exclude_flags=NON_INSTANCE_FLAGS)
    results: list[tuple[str, int, int, int]] = []
    for obj_addr, flags, _, outer_addr in hits:
        if flags & NON_INSTANCE_FLAGS:
            continue
        if not is_valid_user_address(outer_addr):
            continue
        try:
            outer_flags = reader.read_u32(outer_addr + 0x08)
            if outer_flags & NON_INSTANCE_FLAGS:
                continue
            outer_cls = reader.read_u64(outer_addr + 0x10)
        except (OSError, OverflowError):
            continue

        role = classify_drinker_owner(reader, outer_addr, outer_cls, sc_player, sc_bartender, subclass_cache)
        results.append((role, obj_addr, outer_addr, flags))
    return results


def find_player_status_components(
    reader: UE5ProcessReader,
    sc_status: int,
    sc_player: int,
    sc_bartender: int,
    subclass_cache: dict[tuple[int, int], bool],
) -> list[tuple[int, int]]:
    """Locate all live (status_comp_addr, outer_addr) attached to the player drinker."""
    all_comps = find_all_status_components(reader, sc_status, sc_player, sc_bartender, subclass_cache)
    return [(comp_addr, outer_addr) for role, comp_addr, outer_addr, _ in all_comps if role == "player"]


def find_player_status_component(
    reader: UE5ProcessReader,
    sc_status: int,
    sc_player: int,
    sc_bartender: int,
    subclass_cache: dict[tuple[int, int], bool],
) -> tuple[int, int] | None:
    """Backward-compatible helper returning the best live player DrinkerStatusComponent."""
    comps = find_player_status_components(reader, sc_status, sc_player, sc_bartender, subclass_cache)
    if not comps:
        return None
    # Prefer an active battle component (0 < alcohol_max <= MAX_VALID_ALCOHOL)
    for comp_addr, outer_addr in comps:
        try:
            snap = reader.read_drinker_status(comp_addr, outer_addr)
            if 0 < snap.alcohol_max <= MAX_VALID_ALCOHOL:
                return comp_addr, outer_addr
        except OSError:
            continue
    return comps[0]


@dataclass
class ComponentTracker:
    """Tracks healthy -> bust transition state for a single live DrinkerStatusComponent."""

    armed: bool = False
    draw_suppressed: bool = False
    busted_since: float | None = None
    overdose_since: float | None = None
    last_state: tuple[int, int, bool, int] | None = None
    last_log_t: float = 0.0


def is_drinker_busted(snap: DrinkerStatusSnapshot | None) -> bool:
    """Return True if a live drinker component is in alcohol bust state."""
    if snap is None:
        return False
    if not (0 < snap.alcohol_max <= MAX_VALID_ALCOHOL):
        return False
    valid_pct = math.isfinite(snap.alcohol_percent) and 0.0 <= snap.alcohol_percent <= 100.0
    return (
        snap.busted
        or snap.alcohol_current >= snap.alcohol_max
        or (valid_pct and snap.alcohol_percent >= PERCENT_BUST_THRESHOLD)
    )


def evaluate_blackout_trigger(
    snap: DrinkerStatusSnapshot,
    tracker: ComponentTracker,
    now: float,
    bust_confirm_s: float = 0.20,
) -> str | None:
    """Evaluate multi-signal player alcohol blackout rules.

    Returns a non-empty reason string when a confirmed player alcohol blackout occurs, or None otherwise.
    Guards against title screen / exploration (alcohol_max <= 0), uninitialized memory, draws, and 1-frame glitches.
    """
    valid_max = 0 < snap.alcohol_max <= MAX_VALID_ALCOHOL
    valid_pct = math.isfinite(snap.alcohol_percent) and 0.0 <= snap.alcohol_percent <= 100.0
    if not valid_max:
        tracker.busted_since = None
        tracker.overdose_since = None
        return None

    is_healthy = (
        0 <= snap.alcohol_current < snap.alcohol_max
        and not snap.busted
        and (not valid_pct or snap.alcohol_percent < PERCENT_BUST_THRESHOLD)
    )
    if is_healthy:
        tracker.armed = True
        tracker.draw_suppressed = False
        tracker.busted_since = None
        tracker.overdose_since = None
        return None

    if tracker.draw_suppressed:
        tracker.busted_since = None
        tracker.overdose_since = None
        return None

    # Signal 1: Explicit bBusted flag (+0x0120)
    if snap.busted:
        if tracker.busted_since is None:
            tracker.busted_since = now
        if tracker.armed and (now - tracker.busted_since + 1e-6) >= min(bust_confirm_s, 0.10):
            return f"bBusted=True (alcohol={snap.alcohol_current}/{snap.alcohol_max})"
        if snap.alcohol_current >= snap.alcohol_max and (now - tracker.busted_since + 1e-6) >= bust_confirm_s:
            return f"bBusted=True & alcohol>={snap.alcohol_max}"
    else:
        tracker.busted_since = None

    # Signal 2 & 3: AlcoholCurrent >= AlcoholMax OR AlcoholCurrentPercent >= 1.0
    is_cur_over = snap.alcohol_current >= snap.alcohol_max
    is_pct_over = valid_pct and snap.alcohol_percent >= PERCENT_BUST_THRESHOLD
    if is_cur_over or is_pct_over:
        if tracker.overdose_since is None:
            tracker.overdose_since = now
        elapsed = now - tracker.overdose_since
        if tracker.armed and (elapsed + 1e-6) >= bust_confirm_s:
            if is_cur_over:
                return f"AlcoholCurrent({snap.alcohol_current})>=AlcoholMax({snap.alcohol_max})"
            return f"AlcoholPercent({snap.alcohol_percent * 100:.1f}%)>=100%"
        # Fallback if user attached mid-bust (never observed healthy first)
        if not tracker.armed and is_cur_over and is_pct_over and (elapsed + 1e-6) >= max(0.5, bust_confirm_s):
            return f"mid-bust attach alcohol={snap.alcohol_current}/{snap.alcohol_max} ({snap.alcohol_percent * 100:.1f}%)"
    else:
        tracker.overdose_since = None

    return None


_REQUIRED_UE5_CLASSES = (
    "BCS_DrinkerStatusComponent",
    "BCS_Drinker_Player",
    "BCS_Drinker_Bartender",
    "BCS_Drinker",
)
_OPTIONAL_UE5_CLASSES = ("BCS_DeathCallWidget",)


def _is_access_denied_error(err_code: int, exc: Exception | None = None) -> bool:
    if err_code == 5:
        return True
    if isinstance(exc, PermissionError):
        return True
    return exc is not None and "err=5" in str(exc)


def _permission_error(process_name: str, pid: int, action: str) -> PermissionError:
    if IS_LINUX:
        return PermissionError(
            f"Access denied while {action} {process_name} (pid={pid}). {linux_ptrace_hint()}"
        )
    return PermissionError(
        f"Access denied (WinError 5) {action} {process_name} (pid={pid}). "
        "If Drunken Goddess Reflux or Steam runs as Administrator, run BlackoutRoulette.bat "
        "as Administrator too and check Windows Defender / antivirus exclusions."
    )


def _attach_ue5_reader(
    process_name: str,
    startup_timeout_s: float,
    log: Callable[[str], None],
    check_cancel: Callable[[], None] = lambda: None,
) -> tuple[UE5ProcessReader, int]:
    """Attach to Game 1, resolve UE5 RVAs via signature scan, and fail fast on WinError 5."""
    deadline = time.monotonic() + startup_timeout_s
    saw_pid = False
    access_denied_since: float | None = None
    last_err_msg = ""
    rva_cache: dict[int, tuple[list[int], set[int], list[int]]] = {}

    while time.monotonic() < deadline:
        check_cancel()
        pids = newest_pids_first(find_pids_by_name(process_name))
        if not pids:
            access_denied_since = None
            time.sleep(0.25)
            continue

        saw_pid = True
        pid = 0
        base = None
        mod_err = 0
        for candidate in pids:
            base, mod_err = get_module_base_with_error(candidate, process_name)
            if not base:
                base = get_module_base(candidate, process_name)
            if base:
                pid = candidate
                break
        if not base:
            if _is_access_denied_error(mod_err):
                now = time.monotonic()
                if access_denied_since is None:
                    access_denied_since = now
                elif (now - access_denied_since) >= 2.0:
                    raise _permission_error(process_name, pid or pids[0], "opening")
            else:
                last_err_msg = f"module {process_name} not loaded yet (err={mod_err})"
            time.sleep(0.25)
            continue

        r: UE5ProcessReader | None = None
        try:
            r = UE5ProcessReader(pid, base)
            if hasattr(r, "resolve_runtime_rvas"):
                if pid in rva_cache:
                    gu_cands, gu_scanned, fn_cands = rva_cache[pid]
                    r._guobject_array_candidates = list(gu_cands)
                    r._guobject_scanned = set(gu_scanned)
                    r._fname_pool_candidates = list(fn_cands)
                    r.rva_fname_pool = fn_cands[0]
                    if hasattr(r, "select_live_guobject_array"):
                        r.select_live_guobject_array()
                else:
                    r.resolve_runtime_rvas()
                    rva_cache[pid] = (
                        list(getattr(r, "_guobject_array_candidates", [r.rva_guobject_array])),
                        set(getattr(r, "_guobject_scanned", set())),
                        list(getattr(r, "_fname_pool_candidates", [r.rva_fname_pool])),
                    )

            obj_ptr, num_el = r.get_guobject_array_info()
            access_denied_since = None
            if obj_ptr and num_el > 5000:
                mode = getattr(r, "discovery_mode", "static")
                gu_rva = getattr(r, "rva_guobject_array", 0)
                fn_rva = getattr(r, "rva_fname_pool", 0)
                extra = f", mode={mode}, guobj=+{gu_rva:#x}, fname=+{fn_rva:#x}" if gu_rva else ""
                log(f"[UE5] Attached to {process_name} (pid={pid}, base={base:#x}, UObjects={num_el}{extra})")
                return r, pid
            last_err_msg = f"UE5 objects initializing (obj_ptr={obj_ptr:#x}, num_el={num_el})"
            r.close()
        except OSError as exc:
            if r is not None:
                r.close()
            if _is_access_denied_error(0, exc):
                now = time.monotonic()
                if access_denied_since is None:
                    access_denied_since = now
                elif (now - access_denied_since) >= 2.0:
                    raise _permission_error(process_name, pid, "reading memory of") from exc
            else:
                last_err_msg = str(exc)
        time.sleep(0.25)

    if not saw_pid:
        raise TimeoutError(
            f"Game process '{process_name}' did not start within {startup_timeout_s:.0f}s. "
            "Verify the Game 1 .exe path in the launcher and check if Steam blocked/delayed launch."
        )
    raise TimeoutError(
        f"Timed out waiting for {process_name} to initialize UE5 objects ({last_err_msg or 'GUObjectArray unreadable'}). "
        "If Drunken Goddess Reflux just updated, share this log so signatures/offsets can be checked."
    )


def _calibrate_reader_classes(
    reader: UE5ProcessReader,
    process_name: str,
    log: Callable[[str], None] | None = None,
    check_cancel: Callable[[], None] = lambda: None,
    timeout_s: float = 60.0,
) -> tuple[int, int, int, int, int] | None:
    """Resolve required BCS_* UClass pointers and calibrate SuperStruct / FNamePool / property offsets."""
    sc_status = sc_player = sc_bartender = sc_drinker = sc_death_widget = 0
    deadline = time.monotonic() + timeout_s
    while not (sc_status and sc_player and sc_bartender and sc_drinker):
        check_cancel()
        if time.monotonic() >= deadline:
            raise TimeoutError("Could not identify Game 1 classes. Check the installed game version.")
        if not find_pids_by_name(process_name):
            return None
        if hasattr(reader, "resolve_required_classes"):
            classes = reader.resolve_required_classes(_REQUIRED_UE5_CLASSES, _OPTIONAL_UE5_CLASSES)
            sc_status = classes.get("BCS_DrinkerStatusComponent", 0)
            sc_player = classes.get("BCS_Drinker_Player", 0)
            sc_bartender = classes.get("BCS_Drinker_Bartender", 0)
            sc_drinker = classes.get("BCS_Drinker", 0)
            sc_death_widget = classes.get("BCS_DeathCallWidget", 0)
        else:
            sc_status = reader.get_static_class("BCS_DrinkerStatusComponent")
            sc_player = reader.get_static_class("BCS_Drinker_Player")
            sc_bartender = reader.get_static_class("BCS_Drinker_Bartender")
            sc_drinker = reader.get_static_class("BCS_Drinker")
            sc_death_widget = reader.get_static_class("BCS_DeathCallWidget")
        if not (sc_status and sc_player and sc_bartender and sc_drinker):
            time.sleep(0.2)

    super_off = reader.detect_superstruct_offset(sc_player, sc_drinker, sc_bartender)
    if getattr(reader, "fname_blocks_offset", None) is None:
        reader.calibrate_fname_pool(sc_status, "BCS_DrinkerStatusComponent")
    fname_off = getattr(reader, "fname_blocks_offset", None)
    field_offs = reader.calibrate_drinker_status_offsets(sc_status)
    if log is not None:
        fn_rva = getattr(reader, "rva_fname_pool", 0)
        log(
            f"[UE5] Calibrated: SuperStruct=+{super_off:#x}, "
            f"FNamePool={f'+{fn_rva:#x} Blocks+{fname_off:#x}' if fname_off is not None else 'disabled'}, "
            f"Classes(status={sc_status:#x}, player={sc_player:#x}), "
            f"Fields(cur=+{field_offs['AlcoholCurrent']:#x}, max=+{field_offs['AlcoholMax']:#x}, "
            f"pct=+{field_offs['AlcoholCurrentPercent']:#x}, busted=+{field_offs['bBusted']:#x}, "
            f"sealed=+{field_offs['bFamDefeatSealedOnCheer']:#x})"
        )
    return sc_status, sc_player, sc_bartender, sc_drinker, sc_death_widget


def wait_for_player_blackout(
    process_name: str,
    poll_interval_s: float = 0.05,
    rescan_interval_s: float = 1.0,
    startup_timeout_s: float = 60.0,
    bust_confirm_s: float = 0.20,
    trigger_delay_s: float = 0.0,
    monitor_only: bool = False,
    wait_for_black_screen: bool = True,
    min_post_bust_delay_s: float = 0.4,
    black_confirm_s: float = 0.15,
    black_luma_threshold: float = 18.0,
    black_max_luma_threshold: float = 35.0,
    blackout_screen_timeout_s: float = 4.5,
    sample_luma: Callable[[], tuple[float, ...] | None] = probe_center_screen_luma,
    on_armed: Callable[[], None] | None = None,
    suppressed_comp_addrs: set[int] | None = None,
    log: Callable[[str], None] = print,
    check_cancel: Callable[[], None] = lambda: None,
) -> DrinkerStatusSnapshot | None:
    """Block until the player loses by alcohol overdose, or return None if the game exits normally."""
    reader, attached_pid = _attach_ue5_reader(process_name, startup_timeout_s, log, check_cancel)

    try:
        calibrated = _calibrate_reader_classes(reader, process_name, log, check_cancel, startup_timeout_s)
        if calibrated is None:
            return None
        sc_status, sc_player, sc_bartender, sc_drinker, sc_death_widget = calibrated

        subclass_cache: dict[tuple[int, int], bool] = {}
        tracked_comps: dict[int, tuple[str, int]] = {}  # comp_addr -> (role, outer_addr)
        trackers: dict[int, ComponentTracker] = {}
        remaining_suppressed: set[int] = set(suppressed_comp_addrs or ())
        stale_busted_bartenders: set[int] = set()
        seen_death_widgets: set[int] = set()
        last_scan_t = -10.0
        attached_at = time.monotonic()
        ever_tracked_components = False

        if sample_luma is probe_center_screen_luma:
            def _active_luma_probe() -> tuple[float, ...] | None:
                hwnd = find_visible_window_for_pid(attached_pid, ignore_minimized=True)
                reg = get_window_rect(hwnd) if hwnd else None
                return probe_center_screen_luma(region=reg)
            effective_luma_probe = _active_luma_probe
        else:
            effective_luma_probe = sample_luma

        while True:
            check_cancel()
            live_pids = newest_pids_first(find_pids_by_name(process_name))
            if not live_pids:
                if not ever_tracked_components and (time.monotonic() - attached_at) < 15.0:
                    log("[UE5] Process exited during startup; waiting up to 10s for Steam relaunch...")
                    relaunch_deadline = time.monotonic() + 10.0
                    while time.monotonic() < relaunch_deadline:
                        check_cancel()
                        time.sleep(0.25)
                        live_pids = newest_pids_first(find_pids_by_name(process_name))
                        if live_pids:
                            break
                if not live_pids:
                    log(f"[UE5] {process_name} exited normally.")
                    return None
            if attached_pid not in live_pids:
                log(f"[UE5] Process PID changed ({attached_pid} -> {live_pids[0]}), re-attaching...")
                reader.close()
                try:
                    reader, attached_pid = _attach_ue5_reader(process_name, 30.0, log, check_cancel)
                except TimeoutError:
                    log(f"[UE5] {process_name} exited normally.")
                    return None
                recal = _calibrate_reader_classes(reader, process_name, log, check_cancel, startup_timeout_s)
                if recal is None:
                    return None
                sc_status, sc_player, sc_bartender, sc_drinker, sc_death_widget = recal
                attached_at = time.monotonic()
                subclass_cache.clear()
                tracked_comps.clear()
                trackers.clear()
                stale_busted_bartenders.clear()
                seen_death_widgets.clear()
                last_scan_t = -10.0

            now = time.monotonic()
            effective_rescan = min(rescan_interval_s, 0.5)

            if (now - last_scan_t) >= effective_rescan:
                last_scan_t = now
                try:
                    found = find_all_status_components(reader, sc_status, sc_player, sc_bartender, subclass_cache)
                    new_map: dict[int, tuple[str, int]] = {}
                    for role, comp_addr, outer_addr, flags in found:
                        if role not in ("player", "bartender"):
                            continue
                        new_map[comp_addr] = (role, outer_addr)
                        if comp_addr not in tracked_comps:
                            cls_name = reader.get_object_name(reader.read_u64(comp_addr + 0x10))
                            out_name = reader.get_object_name(outer_addr)
                            out_cls_name = reader.get_object_name(reader.read_u64(outer_addr + 0x10))
                            log(
                                f"[UE5] Found [{role.upper()}] DrinkerStatusComponent @ {comp_addr:#x} "
                                f"(cls={cls_name or '?'}, outer={out_name or '?'}<{out_cls_name or '?'}>, fl={flags:#x})"
                            )
                    # Prune gone components
                    for stale in list(trackers.keys()):
                        if stale not in new_map:
                            trackers.pop(stale, None)
                    for b_stale in list(stale_busted_bartenders):
                        if b_stale not in new_map:
                            stale_busted_bartenders.discard(b_stale)
                    tracked_comps = new_map
                    if new_map:
                        ever_tracked_components = True

                    if monitor_only and sc_death_widget:
                        dw_hits = reader.iter_live_uobjects(
                            {sc_death_widget}, include_subclasses=True, exclude_flags=NON_INSTANCE_FLAGS
                        )
                        for dw_addr, dw_flags, dw_cls, _ in dw_hits:
                            if dw_addr not in seen_death_widgets:
                                seen_death_widgets.add(dw_addr)
                                dw_name = reader.get_object_name(dw_addr)
                                dw_cls_name = reader.get_object_name(dw_cls)
                                log(
                                    f"[UE5][DIAG] Live DeathCallWidget @ {dw_addr:#x} "
                                    f"(name={dw_name or '?'}, cls={dw_cls_name or '?'}, fl={dw_flags:#x})"
                                )
                except OSError:
                    pass

            player_snaps: list[tuple[int, int, DrinkerStatusSnapshot]] = []
            bartender_snaps: list[tuple[int, int, DrinkerStatusSnapshot]] = []
            for comp_addr, (role, outer_addr) in list(tracked_comps.items()):
                try:
                    comp_flags = reader.read_u32(comp_addr + 0x08)
                    comp_cls = reader.read_u64(comp_addr + 0x10)
                    if (comp_flags & NON_INSTANCE_FLAGS) or not is_subclass_of(reader, comp_cls, sc_status, subclass_cache):
                        tracked_comps.pop(comp_addr, None)
                        trackers.pop(comp_addr, None)
                        stale_busted_bartenders.discard(comp_addr)
                        continue
                    snap = reader.read_drinker_status(comp_addr, outer_addr)
                except OSError:
                    tracked_comps.pop(comp_addr, None)
                    trackers.pop(comp_addr, None)
                    stale_busted_bartenders.discard(comp_addr)
                    continue

                if role == "player":
                    player_snaps.append((comp_addr, outer_addr, snap))
                else:
                    bartender_snaps.append((comp_addr, outer_addr, snap))
                    if 0 < snap.alcohol_max <= MAX_VALID_ALCOHOL and not is_drinker_busted(snap):
                        stale_busted_bartenders.discard(comp_addr)

            any_bartender_busted = any(
                is_drinker_busted(b_snap)
                for b_addr, _, b_snap in bartender_snaps
                if b_addr not in stale_busted_bartenders
            )

            if monitor_only:
                for comp_addr, _, b_snap in bartender_snaps:
                    b_tracker = trackers.setdefault(comp_addr, ComponentTracker())
                    pct_tenths = int(round(b_snap.alcohol_percent * 1000)) if math.isfinite(b_snap.alcohol_percent) else -1
                    b_key = (b_snap.alcohol_current, b_snap.alcohol_max, b_snap.busted, pct_tenths)
                    if b_key != b_tracker.last_state or (now - b_tracker.last_log_t) >= 2.0:
                        b_tracker.last_state = b_key
                        b_tracker.last_log_t = now
                        pct_str = f"{b_snap.alcohol_percent * 100:.1f}%" if math.isfinite(b_snap.alcohol_percent) else "NaN"
                        log(
                            f"[UE5] [BARTENDER] @ {comp_addr:#x} alcohol={b_snap.alcohol_current}/{b_snap.alcohol_max} "
                            f"({pct_str}) busted={b_snap.busted} sealed={b_snap.sealed_on_cheer} armed={b_tracker.armed}"
                        )

            for comp_addr, outer_addr, snap in player_snaps:
                is_new_tracker = comp_addr not in trackers
                tracker = trackers.setdefault(comp_addr, ComponentTracker())
                if is_new_tracker and comp_addr in remaining_suppressed:
                    tracker.draw_suppressed = True
                    remaining_suppressed.discard(comp_addr)
                pct_tenths = int(round(snap.alcohol_percent * 1000)) if math.isfinite(snap.alcohol_percent) else -1
                state_key = (snap.alcohol_current, snap.alcohol_max, snap.busted, pct_tenths)

                prev_armed = tracker.armed
                reason = evaluate_blackout_trigger(snap, tracker, now, bust_confirm_s=bust_confirm_s)
                if not prev_armed and tracker.armed:
                    # Any bartender already busted before this player fight became healthy is a prior defeated NPC, not a draw
                    for b_addr, _, b_snap in bartender_snaps:
                        if is_drinker_busted(b_snap):
                            stale_busted_bartenders.add(b_addr)
                    any_bartender_busted = any(
                        is_drinker_busted(b_snap)
                        for b_addr, _, b_snap in bartender_snaps
                        if b_addr not in stale_busted_bartenders
                    )
                    if not monitor_only and on_armed is not None:
                        on_armed()
                draw_blocked = bool(reason and any_bartender_busted)
                if draw_blocked:
                    tracker.draw_suppressed = True
                    tracker.busted_since = None
                    tracker.overdose_since = None
                    reason = None
                    log("[UE5] Draw detected (both player and bartender busted) — skipping transition.")

                should_log = state_key != tracker.last_state or (monitor_only and (now - tracker.last_log_t) >= 2.0)
                if should_log:
                    tracker.last_state = state_key
                    tracker.last_log_t = now
                    pct_str = f"{snap.alcohol_percent * 100:.1f}%" if math.isfinite(snap.alcohol_percent) else "NaN"
                    if monitor_only and draw_blocked:
                        extra = " [DRAW SUPPRESSED]"
                    elif monitor_only and reason:
                        extra = f" [WOULD TRIGGER: {reason}]"
                    else:
                        extra = ""
                    log(
                        f"[UE5] [PLAYER] @ {comp_addr:#x} alcohol={snap.alcohol_current}/{snap.alcohol_max} "
                        f"({pct_str}) busted={snap.busted} sealed={snap.sealed_on_cheer} armed={tracker.armed}{extra}"
                    )

                if reason and not monitor_only:
                    if not wait_for_black_screen:
                        snap.trigger_reason = reason
                        log(f"[UE5] BLACKOUT TRIGGERED! reason={reason}")
                        if trigger_delay_s > 0:
                            time.sleep(trigger_delay_s)
                        return snap

                    log(f"[UE5] BLACKOUT TRIGGERED! reason={reason}; waiting for stable black screen...")
                    wait_start = time.monotonic()

                    def _should_cancel() -> str | None:
                        check_cancel()
                        if not find_pids_by_name(process_name):
                            return "game process exited"
                        if (time.monotonic() - wait_start) < min_post_bust_delay_s:
                            try:
                                cur_player = reader.read_drinker_status(comp_addr, outer_addr)
                                if (
                                    not is_drinker_busted(cur_player)
                                    and 0 < cur_player.alcohol_max <= MAX_VALID_ALCOHOL
                                ):
                                    return "player recovered before blackout"
                            except OSError:
                                pass

                        for b_addr, (b_role, b_outer) in list(tracked_comps.items()):
                            if b_role != "bartender" or b_addr in stale_busted_bartenders:
                                continue
                            try:
                                b_flags = reader.read_u32(b_addr + 0x08)
                                if b_flags & NON_INSTANCE_FLAGS:
                                    continue
                                cur_bartender = reader.read_drinker_status(b_addr, b_outer)
                                if is_drinker_busted(cur_bartender):
                                    return "draw detected (bartender also busted)"
                            except OSError:
                                continue
                        return None

                    def _should_proceed_early() -> str | None:
                        try:
                            p_flags = reader.read_u32(comp_addr + 0x08)
                            if p_flags & NON_INSTANCE_FLAGS:
                                return "battle component torn down"
                            cur_player = reader.read_drinker_status(comp_addr, outer_addr)
                            if (
                                not is_drinker_busted(cur_player)
                                and 0 < cur_player.alcohol_max <= MAX_VALID_ALCOHOL
                            ):
                                return "post-bust state reset"
                        except OSError:
                            return "battle component unreadable"
                        return None

                    proceed = wait_for_black_screen_guarded(
                        sample_luma=effective_luma_probe,
                        should_cancel=_should_cancel,
                        should_proceed_early=_should_proceed_early,
                        min_delay_s=min_post_bust_delay_s,
                        confirm_s=black_confirm_s,
                        timeout_s=blackout_screen_timeout_s,
                        avg_threshold=black_luma_threshold,
                        max_threshold=black_max_luma_threshold,
                        poll_s=poll_interval_s,
                        clock_fn=time.monotonic,
                        sleep_fn=time.sleep,
                        log=log,
                        proceed_when_probe_missing=True,
                    )
                    if not proceed:
                        # Suppress repeated triggers if player remains busted during a draw animation
                        try:
                            latest = reader.read_drinker_status(comp_addr, outer_addr)
                            if is_drinker_busted(latest):
                                tracker.draw_suppressed = True
                        except OSError:
                            pass
                        tracker.busted_since = None
                        tracker.overdose_since = None
                        break

                    snap.trigger_reason = reason
                    return snap

            time.sleep(poll_interval_s)
    finally:
        reader.close()
