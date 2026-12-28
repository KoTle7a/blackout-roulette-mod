"""Main orchestrator launcher for the Blackout Roulette crossover mod."""

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

from PyQt6.QtCore import QLockFile

SRC_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SRC_DIR.parent / "tools"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from mod_config import FROZEN, ROOT_DIR, read_config, write_config
from overlay import (
    find_target_window,
    find_visible_window_for_pid,
    minimize_windows_for_pids,
    restore_window_for_pids,
    run_transition_overlay,
)
from path_resolver import (
    compatdata_dir,
    default_steam_common_dir,
    find_proton_path,
    game_binary_valid,
    normalize_rel_path,
    resolve_runtime_paths,
    shipping_for,
    steam_client_root,
)
from platform_compat import (
    IS_LINUX,
    IS_WINDOWS,
    enable_child_subreaper,
    game_visible_path,
    get_window_monitor_rect,
    root_launcher_error,
    send_enter_key,
)
from pck_patcher import build_patched_pck
from save_manager import backup_saves, has_backup, restore_saves
from ue5_listener import find_all_status_components, wait_for_player_blackout
from ue5_memory import (
    UE5ProcessReader,
    find_pids_by_name,
    get_module_base,
    newest_pids_first,
    resume_pids,
    suspend_pids,
    terminate_pids,
)

_stop = threading.Event()


class LaunchCancelled(Exception):
    """The GUI requested a clean shutdown."""


def _watch_parent() -> None:
    # QProcess closes its input pipe on Stop, window close or parent exit.
    try:
        os.read(0, 1)
    finally:
        _stop.set()


def check_cancel() -> None:
    if _stop.is_set():
        raise LaunchCancelled()


def _game_command(
    cfg: dict,
    exe_path: Path,
    extra_args: list[str],
    appid: int | str,
    extra_env: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build a native command on Windows or a Proton command for Wine .exe files on Linux."""
    env = os.environ.copy()
    if appid:
        env["SteamAppId"] = str(appid)
        env["SteamGameId"] = str(appid)
    if extra_env:
        env.update(extra_env)
    exe_path = Path(exe_path)
    if IS_WINDOWS or not IS_LINUX or exe_path.suffix.lower() != ".exe":
        return [str(exe_path), *extra_args], env
    proton = find_proton_path(cfg)
    if proton is None:
        raise RuntimeError(
            "Proton was not found. Install 'Proton 9.0' or newer in Steam, or set "
            "tools.proton_path in config.json to the Proton launcher script."
        )
    env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(steam_client_root())
    env["STEAM_COMPAT_DATA_PATH"] = str(compatdata_dir(appid))
    return [str(proton), "run", str(exe_path), *extra_args], env


def load_config(config_path: Path) -> dict:
    cfg = read_config(config_path)
    if not config_path.is_file():
        write_config(config_path, cfg)
    return resolve_runtime_paths(cfg, ROOT_DIR)


def _prompt_missing_game_paths(cfg: dict, config_path: Path, need_game1: bool = True, need_game2: bool = True) -> None:
    """If auto-detection didn't find Game 1 or Buckshot exe on a new PC, ask once and save."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    br = cfg["games"]["buckshot_roulette"]
    missing_g1 = need_game1 and not game_binary_valid(Path(g1["launcher_exe"]), 1)
    missing_g2 = need_game2 and not game_binary_valid(Path(br["exe_path"]), 2)
    if not (missing_g1 or missing_g2):
        return

    updated = False
    try:
        from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

        _app = QApplication.instance() or QApplication([])
        if missing_g1:
            QMessageBox.information(
                None,
                "Blackout Roulette — Первый запуск",
                "Не удалось автоматически найти Drunken Goddess Reflux.\n"
                "Укажите файл PUKEY_GODDESS_SHOT_TRICK.exe.",
            )
            chosen, _ = QFileDialog.getOpenFileName(
                None,
                "Выберите PUKEY_GODDESS_SHOT_TRICK.exe",
                str(Path.home()),
                "Executable (*.exe)",
            )
            if chosen and game_binary_valid(Path(chosen), 1):
                p = Path(chosen)
                g1["launcher_exe"] = str(p)
                g1["shipping_exe"] = str(shipping_for(p))
                updated = True
        if missing_g2:
            QMessageBox.information(
                None,
                "Blackout Roulette — Первый запуск",
                "Не удалось автоматически найти Buckshot Roulette.\n"
                "Укажите файл Buckshot Roulette.exe.",
            )
            chosen, _ = QFileDialog.getOpenFileName(
                None,
                "Выберите Buckshot Roulette.exe",
                str(default_steam_common_dir()),
                "Executable (*.exe *.x86_64)",
            )
            if chosen and game_binary_valid(Path(chosen), 2):
                br["exe_path"] = str(Path(chosen))
                updated = True
    except Exception:
        pass

    if updated:
        write_config(config_path, cfg)
        print(f"[Setup] Saved discovered game paths -> {config_path}")


def _resolve_root_path(raw: str | Path) -> Path:
    text = normalize_rel_path(str(raw)) or str(raw)
    p = Path(text)
    return p if p.is_absolute() else (ROOT_DIR / p)


def get_save_backup_config(cfg: dict) -> tuple[bool, Path, list[tuple[str, Path]]]:
    """Resolve save backup toggle, backup directory, and UE5/USNA save targets from config."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    enabled = bool(g1.get("backup_save_before_bust", True))
    backup_dir = _resolve_root_path(g1.get("save_backup_dir", "saves_backup"))
    targets: list[tuple[str, Path]] = []
    if g1.get("local_appdata_saved"):
        targets.append(("local", Path(g1["local_appdata_saved"]) / "SaveGames"))
    if g1.get("usna_appdata"):
        appid = str(g1.get("steam_appid", 4150720))
        targets.append(("usna", Path(g1["usna_appdata"]) / "apps" / appid))
    return enabled, backup_dir, targets


def ensure_patched_pck(cfg: dict, force_rebuild: bool = False) -> Path:
    """Build mods/buckshot_blackout.pck on the fly using runtime patch rules (zero copyrighted scripts)."""
    from buckshot_patch.patch_rules import PATCH_RULES, apply_script_patches

    br = cfg["games"]["buckshot_roulette"]
    pck_path = _resolve_root_path(br["patched_pck_path"])
    rules_file = SRC_DIR / "buckshot_patch" / "patch_rules.py"
    patcher_file = TOOLS_DIR / "pck_patcher.py"
    exe_file = Path(str(br.get("exe_path", "")))
    stale = True
    if pck_path.is_file():
        deps = (Path(sys.executable), exe_file) if FROZEN else (rules_file, patcher_file, exe_file)
        pck_mtime = pck_path.stat().st_mtime_ns
        stale = any(dep.is_file() and dep.stat().st_mtime_ns > pck_mtime for dep in deps)
        if not stale and not force_rebuild:
            from pck_patcher import standalone_pck_complete
            stale = not standalone_pck_complete(pck_path)
    if force_rebuild or stale:
        print("[Status] patch")
        print(f"[Setup] Building patched Buckshot PCK -> {pck_path} ...")
        text_patchers = {res_path: apply_script_patches for res_path in PATCH_RULES}
        summary = build_patched_pck(Path(br["exe_path"]), pck_path, text_patchers=text_patchers)
        print(f"[Setup] Built PCK ({summary['total_entries']} entries, {summary['replaced_count']} patched).")
    return pck_path


def ensure_fam_sprites(cfg: dict, force_rebuild: bool = False) -> Path:
    """Auto-extract Femme Soule spritesheets from Game 1 PAK on first launch."""
    fam_dir = ROOT_DIR / "assets" / "fam_dealer"
    from extract_fam_sprites import CLIP_PRESETS, extract_all_fam_sprites
    from PIL import Image

    def valid_sheet(path: Path) -> bool:
        try:
            with Image.open(path) as sheet:
                if sheet.format != "PNG" or sheet.width != sheet.height or sheet.width % 4:
                    return False
                sheet.verify()
            return True
        except (OSError, ValueError, SyntaxError):
            return False

    files = [fam_dir / f"fam_{state}.png" for state in CLIP_PRESETS]
    if force_rebuild or not all(valid_sheet(path) for path in files):
        print("[Status] sprites")
        fam_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fam_dir) as temp:
            count = extract_all_fam_sprites(cfg, out_dir=Path(temp), check_cancel=check_cancel)
            if count != len(files) or not all(valid_sheet(Path(temp) / p.name) for p in files):
                raise RuntimeError(f"Incomplete Famm sprites ({count}/{len(files)})")
            check_cancel()
            for path in files:
                (Path(temp) / path.name).replace(path)
    return fam_dir


def _audio_ready(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size <= 44:
        return False
    if path.suffix.lower() != ".wav":
        return True
    try:
        with wave.open(str(path), "rb") as audio:
            if not audio.getnframes():
                return False
            audio.setpos(audio.getnframes() - 1)
            return len(audio.readframes(1)) == audio.getnchannels() * audio.getsampwidth()
    except (OSError, EOFError, wave.Error):
        return False


def ensure_transition_audio(cfg: dict, force_rebuild: bool = False) -> Path:
    """Keep the last working transition until the replacement is ready."""
    audio_path = _resolve_root_path(cfg["transition"]["audio_file"])
    if not _audio_ready(audio_path) or (force_rebuild and audio_path.suffix.lower() == ".wav"):
        from build_transition_audio import build_transition_wav
        print("[Status] audio")
        print(f"[Setup] Building transition audio -> {audio_path} ...")
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=audio_path.parent) as temp:
            settings = dict(cfg["transition"], audio_file=str(Path(temp) / "transition.wav"))
            sfx = _resolve_root_path(settings["sfx_sources_dir"])
            if force_rebuild or any(p.is_file() and not _audio_ready(p) for p in sfx.glob("*.wav")):
                settings["sfx_sources_dir"] = str(Path(temp) / "sfx")
            built = build_transition_wav(ROOT_DIR, cfg=dict(cfg, transition=settings))
            if not _audio_ready(built):
                raise RuntimeError("Incomplete transition audio")
            built.replace(audio_path)
    return audio_path


def close_game1(cfg: dict, suspended: tuple[list[int], list[int]] | None = None) -> None:
    """Close Drunken Goddess Reflux cleanly."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    ship_name = g1["process_name"]
    boot_name = Path(g1["launcher_exe"]).name
    pids = list(dict.fromkeys(find_pids_by_name(ship_name) + find_pids_by_name(boot_name)))
    if suspended is not None:
        pids = [pid for pid in pids if pid in suspended[0] or pid in suspended[1]]
    if pids:
        print(f"[Orchestrator] Closing Game 1 PIDs: {pids}")
        terminate_pids(pids)


def suspend_game1(cfg: dict) -> tuple[list[int], list[int]]:
    """Minimize Game 1 windows under black overlay and suspend UE5 threads cleanly."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    ship_name = g1["process_name"]
    boot_name = Path(g1["launcher_exe"]).name
    ship_pids = newest_pids_first(find_pids_by_name(ship_name))
    boot_pids = [pid for pid in find_pids_by_name(boot_name) if pid not in ship_pids]
    if len(ship_pids) != 1 or len(boot_pids) > 1:
        raise RuntimeError("Expected one running instance of Drunken Goddess Reflux")
    all_pids = ship_pids + boot_pids
    minimize_windows_for_pids(all_pids)
    print(f"[Orchestrator] Suspending Game 1 PIDs: {all_pids}")
    suspended = suspend_pids(all_pids)
    if ship_pids[0] not in suspended:
        resume_pids(suspended)
        restore_window_for_pids(all_pids)
        raise PermissionError("Could not suspend Drunken Goddess Reflux")
    return ship_pids, [pid for pid in boot_pids if pid in suspended]


def resume_game1(ship_pids: list[int], boot_pids: list[int]) -> int | None:
    """Resume frozen Game 1 processes and restore main window."""
    all_pids = boot_pids + ship_pids
    if all_pids:
        print(f"[Orchestrator] Resuming Game 1 PIDs: {all_pids}")
        resume_pids(all_pids)
        restore_window_for_pids(ship_pids + boot_pids)
    return ship_pids[0] if ship_pids else (boot_pids[0] if boot_pids else None)


def close_buckshot(cfg: dict, proc: subprocess.Popen | None = None) -> None:
    """Terminate Buckshot Roulette cleanly behind the opaque overlay."""
    br = cfg["games"]["buckshot_roulette"]
    if proc is None or proc.poll() is not None:
        return
    pids = [proc.pid]
    if IS_LINUX and Path(br["exe_path"]).suffix.lower() == ".exe":
        # Under Proton proc is the wrapper. The actual game runs in a Wine child.
        pids += find_pids_by_name(br["process_name"])
    if pids:
        terminate_pids(pids)
    proc.wait(timeout=5)


def launch_buckshot_process(
    cfg: dict,
    pck_path: Path,
    result_file: Path | None = None,
) -> subprocess.Popen:
    """Launch Buckshot Roulette directly into the table revival scene via --main-pack."""
    br = cfg["games"]["buckshot_roulette"]
    exe_path = Path(br["exe_path"])
    native = not (IS_LINUX and exe_path.suffix.lower() == ".exe")
    extra_env = {
        "BLACKOUT_ROULETTE": "1",
        "BLACKOUT_PLAYER_NAME": str(br.get("player_name", "PLAYER")),
        "BLACKOUT_START_BATCH": str(br.get("start_batch", 0)),
        "BLACKOUT_FAM_DIR": game_visible_path(ROOT_DIR / "assets" / "fam_dealer", native),
        "BLACKOUT_FAM_VOICE_DIR": game_visible_path(
            _resolve_root_path(br.get("fam_voice_dir", "assets/fam_voice")), native
        ),
        "BLACKOUT_FAM_WHITE_GLOVES": "1" if br.get("fam_white_gloves", True) else "0",
        "BLACKOUT_FAM_LINES": "1" if br.get("fam_lines", True) else "0",
        "BLACKOUT_FAM_ATMOSPHERE": "1" if br.get("fam_atmosphere", True) else "0",
        "BLACKOUT_SINGLE_ROUND": "1" if br.get("single_round_roulette", False) else "0",
    }
    if br.get("fam_brightness") is not None:
        extra_env["BLACKOUT_FAM_BRIGHTNESS"] = str(br["fam_brightness"])
    if br.get("fam_saturation") is not None:
        extra_env["BLACKOUT_FAM_SATURATION"] = str(br["fam_saturation"])
    lang = str(cfg.get("language", "")).strip().lower()
    if lang in ("ru", "en"):
        extra_env["BLACKOUT_LANGUAGE"] = lang.upper()
    if result_file is not None:
        result_file.parent.mkdir(parents=True, exist_ok=True)
        if result_file.exists():
            result_file.unlink()
        extra_env["BLACKOUT_RESULT_FILE"] = game_visible_path(result_file, native)

    visible_pck = game_visible_path(pck_path, native)
    raw_args = br.get("launch_args")
    args = [str(a) for a in raw_args] if isinstance(raw_args, list) and raw_args else ["--fullscreen"]
    split = args.index("--") if "--" in args else len(args)
    engine_args = [a for a in args[:split] if a != "--blackout-crossover"]
    user_args = args[split + 1:]
    if "--main-pack" in engine_args:
        pos = engine_args.index("--main-pack") + 1
        if pos < len(engine_args) and not engine_args[pos].startswith("--"):
            engine_args[pos] = visible_pck
        else:
            engine_args.insert(pos, visible_pck)
    else:
        engine_args.extend(["--main-pack", visible_pck])
    if "--blackout-crossover" not in user_args:
        user_args.append("--blackout-crossover")
    args = [*engine_args, "--", *user_args]
    cmd, env = _game_command(
        cfg,
        exe_path,
        args,
        br.get("steam_appid", 2835570),
        extra_env=extra_env,
    )
    if result_file is None:
        env.pop("BLACKOUT_RESULT_FILE", None)
    print(f"[Orchestrator] Launching Buckshot Roulette: {cmd}")
    return subprocess.Popen(cmd, cwd=str(exe_path.parent), env=env)


def launch_buckshot(cfg: dict, pck_path: Path, result_file: Path | None = None) -> int:
    """Launch Buckshot Roulette and return its PID."""
    return launch_buckshot_process(cfg, pck_path, result_file=result_file).pid


def start_game1(cfg: dict) -> int:
    """Launch Drunken Goddess Reflux with the selected language and return its launcher PID."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    launcher_exe = Path(g1["launcher_exe"])
    shipping_exe = Path(str(g1.get("shipping_exe", "")))
    game_exe = launcher_exe
    if IS_LINUX and shipping_exe.is_file():
        # The Windows bootstrapper is unnecessary under Proton; start the game directly.
        game_exe = shipping_exe
    elif not launcher_exe.is_file() and shipping_exe.is_file():
        game_exe = shipping_exe
    if not game_exe.is_file():
        raise FileNotFoundError(f"Game 1 launcher not found: {game_exe}")
    args: list[str] = []
    lang = str(cfg.get("language", "")).strip().lower()
    if lang in ("ru", "en"):
        # Select the language for this session without rewriting the player's INI.
        args.append(f"-culture={lang}")
    cmd, env = _game_command(cfg, game_exe, args, g1.get("steam_appid", 4150720))
    print(f"[Orchestrator] Starting Drunken Goddess Reflux: {cmd}")
    proc = subprocess.Popen(cmd, cwd=str(game_exe.parent), env=env)
    return proc.pid


def _extract_godot_screen_index(launch_args: object) -> int | None:
    """Return explicit Godot --screen N index from config launch_args if specified."""
    if not isinstance(launch_args, list):
        return None
    items = [str(x) for x in launch_args]
    for i, item in enumerate(items):
        if item == "--screen" and i + 1 < len(items):
            try:
                return int(items[i + 1])
            except ValueError:
                return None
        if item.startswith("--screen="):
            try:
                return int(item.split("=", 1)[1])
            except ValueError:
                return None
    return None


def _find_game1_monitor_rect(
    cfg: dict,
    ship_pids: list[int] | None = None,
    boot_pids: list[int] | None = None,
) -> tuple[int, int, int, int] | None:
    """Resolve physical monitor bounds for Game 1's window (active or minimized)."""
    g1 = cfg["games"]["drunken_goddess_reflux"]
    ship_name = g1["process_name"]
    boot_name = Path(g1["launcher_exe"]).name
    pids = list(ship_pids or []) + newest_pids_first(find_pids_by_name(ship_name)) + list(boot_pids or []) + find_pids_by_name(boot_name)
    dedup: list[int] = []
    for pid in pids:
        if pid and pid not in dedup:
            dedup.append(pid)
    hwnd = find_target_window(dedup, "", require_non_minimized=True) or find_target_window(
        dedup, "", require_non_minimized=False
    )
    return get_window_monitor_rect(hwnd)


def _find_buckshot_monitor_rect(
    cfg: dict,
    buckshot_proc: subprocess.Popen | None = None,
) -> tuple[int, int, int, int] | None:
    """Resolve physical monitor bounds for Buckshot Roulette's live window."""
    br = cfg["games"]["buckshot_roulette"]
    pids: list[int] = []
    if buckshot_proc is not None and buckshot_proc.poll() is None:
        pids.append(buckshot_proc.pid)
    for pid in find_pids_by_name(br["process_name"]):
        if pid not in pids:
            pids.append(pid)
    hwnd = find_target_window(pids, "Buckshot", require_non_minimized=False)
    return get_window_monitor_rect(hwnd)


def run_crossover_transition(
    cfg: dict,
    pck_path: Path,
    audio_path: Path,
    fade_in_ms_override: int | None = None,
    result_file: Path | None = None,
    handle_game1: bool = True,
) -> tuple[subprocess.Popen | None, tuple[list[int], list[int]], tuple[int, int, int, int] | None]:
    """Display black TopMost screen + audio on game display(s), suspend/close Game 1, launch Game 2, then fade out."""
    tr = cfg["transition"]
    g1 = cfg["games"]["drunken_goddess_reflux"]
    br = cfg["games"]["buckshot_roulette"]
    suspend_mode = bool(g1.get("suspend_on_crossover", True))
    launched: list[subprocess.Popen] = []
    suspended_holder: list[tuple[list[int], list[int]]] = [([], [])]

    g1_rect = _find_game1_monitor_rect(cfg) if handle_game1 else None
    target_rects = [g1_rect] if g1_rect is not None else []
    screen_idx = _extract_godot_screen_index(br.get("launch_args"))
    target_indices = [screen_idx] if screen_idx is not None else []
    raw_args = br.get("launch_args")
    has_explicit_fullscreen = not isinstance(raw_args, list) or "--fullscreen" in [str(a) for a in raw_args]
    include_primary = (not target_indices) and (g1_rect is None or has_explicit_fullscreen)

    def on_blackout() -> int | None:
        if find_pids_by_name(br["process_name"]):
            raise RuntimeError("Buckshot Roulette is already running")
        if handle_game1:
            if suspend_mode:
                suspended_holder[0] = suspend_game1(cfg)
            else:
                close_game1(cfg)
        proc = launch_buckshot_process(cfg, pck_path, result_file=result_file)
        launched.append(proc)
        return proc.pid

    try:
        run_transition_overlay(
            audio_file=audio_path,
            bg_hex=tr.get("overlay_color", "#000000"),
            fade_in_ms=fade_in_ms_override if fade_in_ms_override is not None else int(tr.get("fade_in_ms", 250)),
            hold_min_ms=int(tr.get("hold_min_ms", 2500)),
            fade_out_ms=int(tr.get("fade_out_ms", 900)),
            max_wait_ms=int(tr.get("max_wait_second_game_ms", 15000)),
            on_blackout_reached=on_blackout,
            target_window_title="Buckshot",
            target_monitor_rects=target_rects,
            target_screen_indices=target_indices,
            include_primary_screen=include_primary,
            check_cancel=check_cancel,
        )
    except BaseException:
        ship_pids, boot_pids = suspended_holder[0]
        try:
            if launched:
                close_buckshot(cfg, launched[0])
        finally:
            if ship_pids or boot_pids:
                resume_game1(ship_pids, boot_pids)
        raise
    return (launched[0] if launched else None), suspended_holder[0], g1_rect


def wait_for_buckshot_result(
    buckshot_proc: subprocess.Popen | None,
    result_file: Path,
    poll_s: float = 0.1,
) -> str:
    """Poll result_file while Buckshot stays open so the return overlay can raise before closing it."""
    if buckshot_proc is None:
        return _read_and_clear_result(result_file)

    while buckshot_proc.poll() is None:
        check_cancel()
        if result_file.exists():
            try:
                text = result_file.read_text(encoding="utf-8", errors="ignore").strip().lower()
            except OSError:
                text = ""
            if text in ("win", "lose"):
                try:
                    result_file.unlink(missing_ok=True)
                except OSError:
                    pass
                return text
        time.sleep(poll_s)

    return _read_and_clear_result(result_file)


def _player_component_live(ship_name: str, state: dict | None = None) -> bool:
    """Return True if Game 1 has loaded into gameplay with a live [PLAYER] status component."""
    pids = newest_pids_first(find_pids_by_name(ship_name))
    if not pids:
        return False
    pid = 0
    base = None
    for candidate in pids:
        base = get_module_base(candidate, ship_name)
        if base:
            pid = candidate
            break
    if not base:
        return False

    reader: UE5ProcessReader | None = state.get("reader") if state is not None else None
    if reader is not None and state is not None and state.get("pid") != pid:
        try:
            reader.close()
        except Exception:
            pass
        reader = None
        state.clear()

    own_reader = state is None
    try:
        if reader is None:
            reader = UE5ProcessReader(pid, base)
            reader.resolve_runtime_rvas()
            if state is not None:
                state["pid"] = pid
                state["reader"] = reader
                state["classes"] = {}
                state["super_ready"] = False
                state["subclass_cache"] = {}

        _ptr, num_el = reader.get_guobject_array_info()
        if num_el < 5000:
            return False

        classes = state["classes"] if state is not None else {}
        if not classes:
            resolved = reader.resolve_required_classes(
                ("BCS_DrinkerStatusComponent", "BCS_Drinker_Player", "BCS_Drinker_Bartender", "BCS_Drinker"),
            )
            if not (
                resolved.get("BCS_DrinkerStatusComponent")
                and resolved.get("BCS_Drinker_Player")
                and resolved.get("BCS_Drinker_Bartender")
                and resolved.get("BCS_Drinker")
            ):
                return False
            classes.update(resolved)

        sc_status = classes["BCS_DrinkerStatusComponent"]
        sc_player = classes["BCS_Drinker_Player"]
        sc_bartender = classes["BCS_Drinker_Bartender"]
        sc_drinker = classes["BCS_Drinker"]
        if state is None or not state.get("super_ready"):
            reader.detect_superstruct_offset(sc_player, sc_drinker, sc_bartender)
            if state is not None:
                state["super_ready"] = True

        sub_cache = state["subclass_cache"] if state is not None else {}
        hits = find_all_status_components(reader, sc_status, sc_player, sc_bartender, sub_cache)
        return any(role == "player" for role, _, _, _ in hits)
    except OSError:
        if state is not None and state.get("reader") is not None:
            try:
                state["reader"].close()
            except Exception:
                pass
            state.clear()
        return False
    finally:
        if own_reader and reader is not None:
            reader.close()


def _auto_continue_game1_worker(ship_name: str, done_flag: list[bool], timeout_s: float = 12.0) -> None:
    """Wait for Game 1 main menu after restart and send Enter to press focused 'Continue'."""
    deadline = time.monotonic() + timeout_s
    menu_ready_at: float | None = None
    last_enter_at = 0.0
    probe_state: dict = {}

    try:
        while time.monotonic() < deadline:
            if _player_component_live(ship_name, state=probe_state):
                return
            pids = newest_pids_first(find_pids_by_name(ship_name))
            if pids:
                hwnd = find_visible_window_for_pid(pids[0], ignore_minimized=True)
                if hwnd:
                    now = time.monotonic()
                    if menu_ready_at is None:
                        menu_ready_at = now + 2.2
                    elif now >= menu_ready_at and (now - last_enter_at) >= 0.75:
                        send_enter_key(hwnd)
                        last_enter_at = now
            time.sleep(0.25)
    finally:
        if probe_state.get("reader") is not None:
            try:
                probe_state["reader"].close()
            except Exception:
                pass
        done_flag[0] = True


def run_return_to_game1_transition(
    cfg: dict,
    on_blackout_action,
    max_wait_ms_override: int | None = None,
    ready_check=None,
    buckshot_proc: subprocess.Popen | None = None,
    game1_monitor_rect: tuple[int, int, int, int] | None = None,
    suspended_pids: tuple[list[int], list[int]] | None = None,
) -> None:
    """Raise opaque black overlay over Buckshot/Game 1 display(s), swap/resume Game 1 underneath, then fade out."""
    tr = cfg["transition"]
    g1 = cfg["games"]["drunken_goddess_reflux"]
    ship_name = g1["process_name"]
    ship_pids, boot_pids = suspended_pids or ([], [])
    target_rects: list[tuple[int, int, int, int]] = []
    br_rect = _find_buckshot_monitor_rect(cfg, buckshot_proc=buckshot_proc)
    if br_rect is not None:
        target_rects.append(br_rect)
    g1_rect = _find_game1_monitor_rect(cfg, ship_pids=ship_pids, boot_pids=boot_pids) or game1_monitor_rect
    if g1_rect is not None and g1_rect not in target_rects:
        target_rects.append(g1_rect)
    max_wait = (
        max_wait_ms_override
        if max_wait_ms_override is not None
        else int(tr.get("max_wait_return_game_ms", 20000))
    )
    run_transition_overlay(
        audio_file=None,
        bg_hex=tr.get("overlay_color", "#000000"),
        fade_in_ms=int(tr.get("return_fade_in_ms", 250)),
        hold_min_ms=int(tr.get("return_hold_ms", 900)),
        fade_out_ms=int(tr.get("return_fade_out_ms", 800)),
        max_wait_ms=max_wait,
        on_blackout_reached=on_blackout_action,
        target_window_title="",
        target_pid_getter=lambda: (newest_pids_first(find_pids_by_name(ship_name)) or [None])[0],
        require_non_minimized=True,
        ready_check=ready_check,
        target_monitor_rects=target_rects,
        include_primary_screen=(not target_rects),
        check_cancel=check_cancel,
    )


def _read_and_clear_result(result_file: Path) -> str:
    if not result_file.exists():
        return ""
    try:
        text = result_file.read_text(encoding="utf-8", errors="ignore").strip().lower()
    except FileNotFoundError:
        return ""
    try:
        result_file.unlink(missing_ok=True)
    except OSError:
        pass
    return text if text in ("win", "lose") else ""


def main() -> None:
    root_error = root_launcher_error()
    if root_error:
        print(f"[ERROR] {root_error}", file=sys.stderr)
        raise SystemExit(1)
    enable_child_subreaper()

    parser = argparse.ArgumentParser(description="Blackout Roulette crossover launcher")
    parser.add_argument("--config", default=str(ROOT_DIR / "config.json"))
    parser.add_argument("--rebuild-pck", action="store_true", help="Force rebuild mods/buckshot_blackout.pck")
    parser.add_argument("--rebuild-sprites", action="store_true", help="Force re-extract assets/fam_dealer spritesheets")
    parser.add_argument("--rebuild-only", action="store_true", help="Rebuild patch/sprites/audio and exit without launching games")
    parser.add_argument("--attach", action="store_true", help="Attach to already-running Game 1 instead of launching it")
    parser.add_argument("--monitor-only", action="store_true", help="Print live alcohol/busted values without triggering")
    parser.add_argument("--test-transition", action="store_true", help="Skip Game 1 and test overlay + audio + Buckshot directly")
    parser.add_argument("--no-loop", action="store_true", help="Stop monitoring after the first return")
    parser.add_argument("--gui", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.gui:
        threading.Thread(target=_watch_parent, daemon=True).start()
    lock = QLockFile(str(ROOT_DIR / ".blackout.lock"))
    lock.setStaleLockTime(0)
    try:
        if not lock.tryLock(0):
            if lock.error() == QLockFile.LockError.LockFailedError:
                raise RuntimeError("Blackout Roulette is already running")
            raise PermissionError(f"Cannot write to {ROOT_DIR}")
        _run(args)
    except LaunchCancelled:
        print("[Status] stopped")
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    finally:
        if lock.isLocked():
            lock.unlock()


def _run(args: argparse.Namespace) -> None:
    cfg_path = Path(args.config)
    cfg = load_config(cfg_path)
    need_game1 = not args.test_transition or args.rebuild_only
    need_game2 = not args.monitor_only or args.test_transition or args.rebuild_only
    if not args.gui:
        _prompt_missing_game_paths(cfg, cfg_path, need_game1, need_game2)
    g1 = cfg["games"]["drunken_goddess_reflux"]
    br = cfg["games"]["buckshot_roulette"]
    if need_game1 and not game_binary_valid(Path(g1["launcher_exe"]), 1):
        raise FileNotFoundError("Drunken Goddess Reflux")
    if need_game2 and not game_binary_valid(Path(br["exe_path"]), 2):
        raise FileNotFoundError("Buckshot Roulette")
    check_cancel()
    if need_game2:
        if find_pids_by_name(br["process_name"]):
            raise RuntimeError("Buckshot Roulette is already running")
        pck_path = ensure_patched_pck(cfg, force_rebuild=args.rebuild_pck or args.rebuild_only)
        check_cancel()
        if need_game1 or game_binary_valid(Path(g1["launcher_exe"]), 1):
            ensure_fam_sprites(cfg, force_rebuild=args.rebuild_sprites or args.rebuild_only)
        check_cancel()
        audio_path = ensure_transition_audio(cfg, force_rebuild=args.rebuild_only)
        check_cancel()

    if args.rebuild_only:
        print("[Setup] Rebuild complete.")
        return

    if args.test_transition:
        print("[Status] table")
        proc, _, _ = run_crossover_transition(cfg, pck_path, audio_path, result_file=None, handle_game1=False)
        if args.gui and proc is not None:
            try:
                while proc.poll() is None:
                    check_cancel()
                    time.sleep(0.1)
                if proc.returncode:
                    raise RuntimeError(f"Buckshot Roulette exited with code {proc.returncode}")
            finally:
                close_buckshot(cfg, proc)
        return

    tr = cfg["transition"]
    ship_name = g1["process_name"]
    result_file = _resolve_root_path(br.get("result_file", "mods/blackout_result.txt"))
    backup_enabled, backup_dir, backup_targets = get_save_backup_config(cfg)
    loop_enabled = bool(tr.get("loop_on_return", True)) and not args.no_loop

    def _on_player_armed() -> None:
        nonlocal backup_ready
        if not backup_enabled or not backup_targets:
            return
        counts = backup_saves(backup_dir, backup_targets)
        backup_ready = has_backup(backup_dir, backup_targets)
        print(f"[Save] Pre-bust backup saved -> {backup_dir} ({counts})")

    suspended_ship: list[int] = []
    suspended_boot: list[int] = []
    suppressed_comps: set[int] = set()
    round_idx = 0
    buckshot_proc = None

    try:
        while True:
            check_cancel()
            backup_ready = False
            print("[Status] listening")
            if round_idx == 0 and not args.attach and not find_pids_by_name(ship_name):
                start_game1(cfg)

            use_black_wait = bool(g1.get("wait_for_black_screen", True))
            snap = wait_for_player_blackout(
                process_name=ship_name,
                poll_interval_s=float(g1.get("poll_interval_ms", 50)) / 1000.0,
                rescan_interval_s=float(g1.get("rescan_interval_ms", 1000)) / 1000.0,
                startup_timeout_s=float(g1.get("startup_timeout_ms", 60000)) / 1000.0,
                bust_confirm_s=float(g1.get("bust_confirm_ms", 200)) / 1000.0,
                trigger_delay_s=float(g1.get("trigger_delay_ms", 0)) / 1000.0,
                wait_for_black_screen=use_black_wait,
                min_post_bust_delay_s=float(g1.get("min_post_bust_delay_ms", 400)) / 1000.0,
                black_confirm_s=float(g1.get("black_confirm_ms", 150)) / 1000.0,
                black_luma_threshold=float(g1.get("black_luma_threshold", 18)),
                black_max_luma_threshold=float(g1.get("black_max_luma_threshold", 35)),
                blackout_screen_timeout_s=float(g1.get("blackout_screen_timeout_ms", 4500)) / 1000.0,
                on_armed=_on_player_armed,
                suppressed_comp_addrs=suppressed_comps,
                monitor_only=args.monitor_only,
                check_cancel=check_cancel,
            )
            if snap is None or args.monitor_only:
                break

            check_cancel()
            print("[Status] table")
            buckshot_proc, (suspended_ship, suspended_boot), g1_rect = run_crossover_transition(
                cfg,
                pck_path,
                audio_path,
                fade_in_ms_override=(50 if use_black_wait else None),
                result_file=result_file,
                handle_game1=True,
            )

            outcome = wait_for_buckshot_result(buckshot_proc, result_file)
            check_cancel()
            if not outcome:
                print("[Orchestrator] Buckshot exited without match result; stopping crossover loop.")
                if suspended_ship or suspended_boot:
                    resume_game1(suspended_ship, suspended_boot)
                    suspended_ship, suspended_boot = [], []
                if buckshot_proc and buckshot_proc.returncode:
                    raise RuntimeError(f"Buckshot Roulette exited with code {buckshot_proc.returncode}")
                break

            print("[Status] returning")
            print(f"[Orchestrator] Buckshot match finished with outcome='{outcome}'.")
            if outcome == "win" and backup_ready and not has_backup(backup_dir, backup_targets):
                raise RuntimeError("Save backup is missing or incomplete. Live saves were left untouched.")
            if outcome == "lose" and (suspended_ship or suspended_boot):
                # Player lost at Fam's table: suppress re-trigger on this component until a fresh healthy round starts
                suppressed_comps = {snap.obj_addr}

                def _return_on_lose() -> int | None:
                    nonlocal suspended_ship, suspended_boot
                    close_buckshot(cfg, buckshot_proc)
                    pid = resume_game1(suspended_ship, suspended_boot)
                    suspended_ship, suspended_boot = [], []
                    return pid

                print("[Orchestrator] Returning directly to frozen defeat moment in Game 1...")
                run_return_to_game1_transition(
                    cfg,
                    _return_on_lose,
                    max_wait_ms_override=5000,
                    buckshot_proc=buckshot_proc,
                    game1_monitor_rect=g1_rect,
                    suspended_pids=(suspended_ship, suspended_boot),
                )
            else:
                suppressed_comps = set()
                continue_done = [False]

                def _return_on_win() -> int | None:
                    nonlocal suspended_ship, suspended_boot
                    close_buckshot(cfg, buckshot_proc)
                    if suspended_ship or suspended_boot:
                        close_game1(cfg, (suspended_ship, suspended_boot))
                    deadline = time.monotonic() + 5.0
                    while find_pids_by_name(ship_name) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    if find_pids_by_name(ship_name):
                        raise RuntimeError("Game 1 is still running. Saves were not overwritten.")
                    suspended_ship, suspended_boot = [], []
                    if outcome == "win" and backup_ready:
                        restored = restore_saves(backup_dir, backup_targets)
                        print(f"[Save] Restored pre-bust Game 1 save on win ({restored}).")
                    else:
                        print("[Save] No pre-bust backup or non-suspend lose; launching Game 1 cleanly.")
                    pid = start_game1(cfg)
                    if outcome == "win":
                        threading.Thread(
                            target=_auto_continue_game1_worker,
                            args=(ship_name, continue_done, 12.0),
                            daemon=True,
                        ).start()
                    else:
                        continue_done[0] = True
                    return pid

                run_return_to_game1_transition(
                    cfg,
                    _return_on_win,
                    ready_check=lambda: continue_done[0],
                    buckshot_proc=buckshot_proc,
                    game1_monitor_rect=g1_rect,
                    suspended_pids=(suspended_ship, suspended_boot),
                )

            if not loop_enabled:
                break
            round_idx += 1
    finally:
        try:
            if buckshot_proc is not None and buckshot_proc.poll() is None:
                close_buckshot(cfg, buckshot_proc)
        finally:
            if suspended_ship or suspended_boot:
                resume_game1(suspended_ship, suspended_boot)


if __name__ == "__main__":
    main()
