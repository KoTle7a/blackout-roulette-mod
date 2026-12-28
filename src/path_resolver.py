"""Portable path auto-detection for public distribution of Blackout Roulette."""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore[assignment]

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")

G1_LAUNCHER = "PUKEY_GODDESS_SHOT_TRICK.exe"
G1_SHIPPING = "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
G2_WINDOWS = "Buckshot Roulette.exe"
G2_LINUX = "Buckshot Roulette.x86_64"


def game_binary_valid(path: Path, game: int) -> bool:
    names = (G1_LAUNCHER, G1_SHIPPING) if game == 1 else (
        (G2_LINUX, G2_WINDOWS) if IS_LINUX else (G2_WINDOWS,)
    )
    return path.name.casefold() in {name.casefold() for name in names} and path.is_file()


def shipping_for(launcher: Path) -> Path:
    shipping = launcher.parent / "PUKEY_GODDESS_SHOT_TRICK" / "Binaries" / "Win64" / G1_SHIPPING
    return shipping if shipping.is_file() else launcher


def _is_unset_or_missing(raw: str | None, expect_dir: bool = False) -> bool:
    if not raw:
        return True
    s = str(raw).strip()
    if not s or s.lower() == "auto":
        return True
    p = Path(s)
    return not (p.is_dir() if expect_dir else p.is_file())


def _linux_steam_roots() -> list[Path]:
    """Common Linux Steam client roots (native, Snap and Flatpak installs)."""
    home = Path.home()
    return [
        home / ".steam" / "steam",
        home / ".steam" / "root",
        home / ".local" / "share" / "Steam",
        home / "snap" / "steam" / "common" / ".local" / "share" / "Steam",
        home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
    ]


def _steam_roots() -> list[Path]:
    """Return candidate Steam client installation roots for the current OS."""
    roots: list[Path] = []
    if IS_WINDOWS and winreg is not None:
        for hive, subkey, val_name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, val_name)
                    if val:
                        roots.append(Path(str(val)))
            except OSError:
                continue
        roots.extend([
            Path(r"C:\Program Files (x86)\Steam"),
            Path(r"C:\Program Files\Steam"),
            Path(r"D:\Steam"),
            Path(r"D:\SteamLibrary"),
            Path(r"E:\SteamLibrary"),
        ])
    if IS_LINUX or not IS_WINDOWS:
        roots.extend(_linux_steam_roots())
    return roots


def get_steam_library_dirs() -> list[Path]:
    """Discover Steam installation and all libraryfolders.vdf roots."""
    roots: list[Path] = []
    seen: set[Path] = set()

    def _add(path: Path) -> None:
        if not path.exists():
            return
        try:
            norm = path.resolve()
        except OSError:
            return
        if norm not in seen:
            seen.add(norm)
            roots.append(norm)

    for sp in _steam_roots():
        _add(sp)
        vdf = sp / "steamapps" / "libraryfolders.vdf"
        if not vdf.is_file():
            continue
        try:
            text = vdf.read_text(encoding="utf-8", errors="ignore")
            for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                lib = Path(match.group(1).replace("\\\\", "\\"))
                _add(lib)
        except OSError:
            continue
    return roots


def default_steam_common_dir() -> Path:
    """Best default folder for the 'Browse...' dialog when picking a game."""
    for lib in get_steam_library_dirs():
        common = lib / "steamapps" / "common"
        if common.is_dir():
            return common
    return Path.home()


def steam_client_root() -> Path:
    """Return the Steam client install root used by Proton's runtime environment."""
    for root in _steam_roots():
        if (root / "steamapps").is_dir():
            try:
                return root.resolve()
            except OSError:
                return root
    return _linux_steam_roots()[0]


def compatdata_dir(appid: int | str) -> Path:
    """Return ``steamapps/compatdata/<appid>`` for the first library that has it."""
    fallback: Path | None = None
    for lib in get_steam_library_dirs():
        candidate = lib / "steamapps" / "compatdata" / str(appid)
        if fallback is None:
            fallback = candidate
        if candidate.is_dir():
            return candidate
    return fallback or (steam_client_root() / "steamapps" / "compatdata" / str(appid))


def _proton_prefixes(appid: int | str) -> list[Path]:
    """Return Proton/Wine prefixes (``pfx`` directories) for a Steam app id."""
    prefixes: list[Path] = []
    seen: set[Path] = set()

    def _add(path: Path) -> None:
        if not path.is_dir():
            return
        try:
            norm = path.resolve()
        except OSError:
            return
        if norm not in seen:
            seen.add(norm)
            prefixes.append(path)

    _add(compatdata_dir(appid) / "pfx")
    env_prefix = os.environ.get("WINEPREFIX")
    if env_prefix:
        _add(Path(env_prefix))
    _add(Path.home() / ".wine")
    return prefixes


def _proton_user_dirs(prefix: Path) -> list[Path]:
    """Return per-user directories inside a Wine prefix (usually ``steamuser``)."""
    users_dir = prefix / "drive_c" / "users"
    if not users_dir.is_dir():
        return [users_dir / "steamuser"]
    users = [p for p in users_dir.iterdir() if (p / "AppData").is_dir()]
    users.sort(key=lambda p: (p.name != "steamuser", p.name))
    return users or [users_dir / "steamuser"]


def _first_existing_or_default(candidates: list[Path], default: Path) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0] if candidates else default


def _windows_appdata_dirs() -> tuple[Path, Path]:
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    roaming = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    return local, roaming


def find_buckshot_exe() -> Path | None:
    """Locate a runnable Buckshot Roulette binary across all Steam libraries."""
    if IS_WINDOWS:
        rel_candidates = (
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette_windows/Buckshot Roulette.exe"),
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette.exe"),
        )
    else:
        rel_candidates = (
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette_linux/Buckshot Roulette.x86_64"),
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette.x86_64"),
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette_windows/Buckshot Roulette.exe"),
            Path("steamapps/common/Buckshot Roulette/Buckshot Roulette.exe"),
        )
    libraries = get_steam_library_dirs()
    for rel in rel_candidates:
        for lib in libraries:
            cand = lib / rel
            if cand.is_file():
                return cand
    return None


def find_drunken_goddess_paths(root_dir: Path) -> tuple[Path | None, Path | None]:
    """Locate PUKEY_GODDESS_SHOT_TRICK.exe and Shipping exe across common install locations."""
    search_bases: list[Path] = []
    for lib in get_steam_library_dirs():
        search_bases.append(lib / "steamapps" / "common")

    home = Path.home()
    search_bases.extend([
        root_dir.parent,
        home / "Downloads",
        home / "Documents" / "Downloads",
        home / "Desktop",
        Path(r"C:\Games"),
        Path(r"D:\Games"),
        Path(r"E:\Games"),
    ])

    folder_names = (
        "PUKEY GODDESS SHOT TRICK",
        "PUKEY GODDESS SHOT",
        "Drunken Goddess Reflux",
        "PUKEY_GODDESS_SHOT_TRICK",
    )

    def _probe_g1_folder(folder: Path) -> tuple[Path, Path] | None:
        if not folder.is_dir():
            return None
        launcher = folder / "PUKEY_GODDESS_SHOT_TRICK.exe"
        shipping = folder / "PUKEY_GODDESS_SHOT_TRICK" / "Binaries" / "Win64" / "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
        if launcher.is_file() or shipping.is_file():
            return (
                launcher if launcher.is_file() else shipping,
                shipping if shipping.is_file() else launcher,
            )
        return None

    for base in search_bases:
        if not base.exists():
            continue
        for fname in folder_names:
            hit = _probe_g1_folder(base / fname)
            if hit is not None:
                return hit
        try:
            for sub in base.iterdir():
                hit = _probe_g1_folder(sub)
                if hit is not None:
                    return hit
        except OSError:
            continue
    return None, None


def find_proton_path(cfg: dict | None = None) -> Path | None:
    """Locate the Proton launcher script (Linux only)."""
    if not IS_LINUX:
        return None
    raw = str((cfg or {}).get("tools", {}).get("proton_path", "auto") or "auto").strip()
    if raw.lower() != "auto":
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            candidate = candidate / "proton"
        if candidate.is_file():
            return candidate
    system = shutil.which("proton")
    if system:
        return Path(system)

    candidates: list[tuple[float, Path]] = []
    for lib in get_steam_library_dirs():
        common = lib / "steamapps" / "common"
        if not common.is_dir():
            continue
        try:
            for folder in common.iterdir():
                proton = folder / "proton"
                if folder.is_dir() and folder.name.startswith("Proton") and proton.is_file():
                    try:
                        mtime = proton.stat().st_mtime
                    except OSError:
                        mtime = 0.0
                    candidates.append((mtime, proton))
        except OSError:
            continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def find_ffmpeg_exe() -> Path | None:
    """Locate ffmpeg executable via PATH or imageio_ffmpeg package."""
    if getattr(sys, "frozen", False):
        binaries = Path(sys._MEIPASS) / "imageio_ffmpeg" / "binaries"
        bundled = next(binaries.glob("ffmpeg-*.exe"), None)
        if bundled:
            return bundled
    which = shutil.which("ffmpeg")
    if which:
        return Path(which)
    try:
        import imageio_ffmpeg  # type: ignore

        exe = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if exe.is_file():
            return exe
    except Exception:
        pass
    return None


def normalize_rel_path(value: str | None) -> str | None:
    """Convert Windows-style relative separators to the host separator on POSIX."""
    if IS_WINDOWS or not value or not isinstance(value, str):
        return value
    if value.lower() == "auto":
        return value
    candidate = Path(value)
    if candidate.is_absolute():
        return value
    return value.replace("\\", "/")


def _normalize_config_paths(cfg: dict) -> None:
    if IS_WINDOWS:
        return
    g1 = cfg.get("games", {}).get("drunken_goddess_reflux", {})
    br = cfg.get("games", {}).get("buckshot_roulette", {})
    tr = cfg.get("transition", {})
    for container, keys in (
        (g1, ("save_backup_dir",)),
        (br, ("patched_pck_path", "fam_voice_dir", "result_file")),
        (tr, ("audio_file", "sfx_sources_dir")),
    ):
        for key in keys:
            if key in container:
                container[key] = normalize_rel_path(container[key])


def _linux_g1_appdata(appid: int | str, rel: str, fallback: Path) -> Path:
    candidates: list[Path] = []
    for prefix in _proton_prefixes(appid):
        for user in _proton_user_dirs(prefix):
            candidates.append(user / rel)
    return _first_existing_or_default(candidates, fallback)


def resolve_runtime_paths(cfg: dict, root_dir: Path, *, discover_tools: bool = True) -> dict:
    """Fill missing or foreign-PC paths in cfg using Steam/AppData/PATH discovery."""
    _normalize_config_paths(cfg)
    g1 = cfg.setdefault("games", {}).setdefault("drunken_goddess_reflux", {})
    br = cfg["games"].setdefault("buckshot_roulette", {})
    tools = cfg.setdefault("tools", {})
    g1_appid = str(g1.get("steam_appid", 4150720))
    br_appid = str(br.get("steam_appid", 2835570))

    if _is_unset_or_missing(g1.get("launcher_exe")):
        launcher, shipping = find_drunken_goddess_paths(root_dir)
        if launcher is not None:
            g1["launcher_exe"] = str(launcher)
            g1["shipping_exe"] = str(shipping)
        elif not _is_unset_or_missing(g1.get("shipping_exe")):
            g1["launcher_exe"] = g1["shipping_exe"]
    elif _is_unset_or_missing(g1.get("shipping_exe")):
        g1["shipping_exe"] = str(shipping_for(Path(g1["launcher_exe"])))

    if _is_unset_or_missing(br.get("exe_path")):
        b_exe = find_buckshot_exe()
        if b_exe is not None:
            br["exe_path"] = str(b_exe)

    local_appdata, roaming_appdata = _windows_appdata_dirs()
    if IS_LINUX:
        g1_local = _linux_g1_appdata(
            g1_appid,
            Path("AppData/Local/PUKEY_GODDESS_SHOT_TRICK/Saved"),
            local_appdata / "PUKEY_GODDESS_SHOT_TRICK" / "Saved",
        )
        g1_roaming = _linux_g1_appdata(
            g1_appid,
            Path("AppData/Roaming/USNA"),
            roaming_appdata / "USNA",
        )
    else:
        g1_local = local_appdata / "PUKEY_GODDESS_SHOT_TRICK" / "Saved"
        g1_roaming = roaming_appdata / "USNA"

    if _is_unset_or_missing(g1.get("local_appdata_saved"), expect_dir=True):
        g1["local_appdata_saved"] = str(g1_local)
    if _is_unset_or_missing(g1.get("usna_appdata"), expect_dir=True):
        g1["usna_appdata"] = str(g1_roaming)

    native_linux = IS_LINUX and str(br.get("exe_path", "")).lower().endswith(".x86_64")
    if IS_LINUX:
        if native_linux:
            xdg_data = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
            br_default_user_dir = xdg_data / "godot" / "app_userdata" / "Buckshot Roulette"
        else:
            br_default_user_dir = _linux_g1_appdata(
                br_appid,
                Path("AppData/Roaming/Godot/app_userdata/Buckshot Roulette"),
                roaming_appdata / "Godot" / "app_userdata" / "Buckshot Roulette",
            )
    else:
        br_default_user_dir = roaming_appdata / "Godot" / "app_userdata" / "Buckshot Roulette"

    if br.get("process_name", "") in ("", "auto", G2_WINDOWS, G2_LINUX):
        br["process_name"] = G2_LINUX if native_linux else G2_WINDOWS

    if _is_unset_or_missing(br.get("user_data_dir"), expect_dir=True):
        br["user_data_dir"] = str(br_default_user_dir)

    if not discover_tools:
        return cfg

    if IS_LINUX and _is_unset_or_missing(tools.get("proton_path")):
        proton = find_proton_path(cfg)
        if proton is not None:
            tools["proton_path"] = str(proton)

    if _is_unset_or_missing(tools.get("ffmpeg_exe")):
        ff = find_ffmpeg_exe()
        if ff is not None:
            tools["ffmpeg_exe"] = str(ff)

    return cfg
