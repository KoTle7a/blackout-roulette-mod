"""Portable path auto-detection for public distribution of Blackout Roulette."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore[assignment]


def _is_unset_or_missing(raw: str | None, expect_dir: bool = False) -> bool:
    if not raw:
        return True
    s = str(raw).strip()
    if not s or s.lower() == "auto":
        return True
    p = Path(s)
    return not (p.is_dir() if expect_dir else p.exists())


def get_steam_library_dirs() -> list[Path]:
    """Discover Steam installation and all libraryfolders.vdf roots on Windows."""
    roots: list[Path] = []
    steam_paths: list[Path] = []

    if winreg is not None:
        for hive, subkey, val_name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, val_name)
                    if val:
                        steam_paths.append(Path(str(val)))
            except OSError:
                continue

    steam_paths.extend([
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(r"D:\Steam"),
        Path(r"D:\SteamLibrary"),
        Path(r"E:\SteamLibrary"),
    ])

    seen: set[Path] = set()
    for sp in steam_paths:
        if not sp.exists():
            continue
        norm = sp.resolve()
        if norm not in seen:
            seen.add(norm)
            roots.append(norm)
        vdf = norm / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="ignore")
                for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                    lib = Path(match.group(1).replace("\\\\", "\\"))
                    if lib.exists():
                        rlib = lib.resolve()
                        if rlib not in seen:
                            seen.add(rlib)
                            roots.append(rlib)
            except OSError:
                pass
    return roots


def find_buckshot_exe() -> Path | None:
    """Locate Buckshot Roulette.exe across all Steam libraries."""
    rel_candidates = (
        Path("steamapps/common/Buckshot Roulette/Buckshot Roulette_windows/Buckshot Roulette.exe"),
        Path("steamapps/common/Buckshot Roulette/Buckshot Roulette.exe"),
    )
    for lib in get_steam_library_dirs():
        for rel in rel_candidates:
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


def find_ffmpeg_exe() -> Path | None:
    """Locate ffmpeg executable via PATH or imageio_ffmpeg package."""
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


def resolve_runtime_paths(cfg: dict, root_dir: Path) -> dict:
    """Fill missing or foreign-PC paths in cfg using Steam/AppData/PATH discovery."""
    g1 = cfg.setdefault("games", {}).setdefault("drunken_goddess_reflux", {})
    br = cfg["games"].setdefault("buckshot_roulette", {})
    tools = cfg.setdefault("tools", {})

    if _is_unset_or_missing(g1.get("launcher_exe")) or _is_unset_or_missing(g1.get("shipping_exe")):
        launcher, shipping = find_drunken_goddess_paths(root_dir)
        if launcher is not None and _is_unset_or_missing(g1.get("launcher_exe")):
            g1["launcher_exe"] = str(launcher)
        if shipping is not None and _is_unset_or_missing(g1.get("shipping_exe")):
            g1["shipping_exe"] = str(shipping)

    local_appdata = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    roaming_appdata = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))

    if _is_unset_or_missing(g1.get("local_appdata_saved"), expect_dir=True):
        g1["local_appdata_saved"] = str(local_appdata / "PUKEY_GODDESS_SHOT_TRICK" / "Saved")
    if _is_unset_or_missing(g1.get("usna_appdata"), expect_dir=True):
        g1["usna_appdata"] = str(roaming_appdata / "USNA")

    if _is_unset_or_missing(br.get("exe_path")):
        b_exe = find_buckshot_exe()
        if b_exe is not None:
            br["exe_path"] = str(b_exe)
    if _is_unset_or_missing(br.get("user_data_dir"), expect_dir=True):
        br["user_data_dir"] = str(roaming_appdata / "Godot" / "app_userdata" / "Buckshot Roulette")

    if _is_unset_or_missing(tools.get("ffmpeg_exe")):
        ff = find_ffmpeg_exe()
        if ff is not None:
            tools["ffmpeg_exe"] = str(ff)

    return cfg
