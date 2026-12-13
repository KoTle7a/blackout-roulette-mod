"""Savegame backup/restore and optional GVAS inspection helpers for PUKEY GODDESS SHOT TRICK."""

from __future__ import annotations

import os
import shutil
import struct
from pathlib import Path
from typing import Iterable


DEFAULT_LOCAL_SAVES = (
    Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    / "PUKEY_GODDESS_SHOT_TRICK"
    / "Saved"
    / "SaveGames"
)
DEFAULT_USNA_SAVES = (
    Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    / "USNA"
    / "apps"
    / "4150720"
)
DEFAULT_BACKUP_DIR = Path(__file__).resolve().parent.parent / "saves_backup"

BACKUP_TARGETS: tuple[tuple[str, Path], ...] = (
    ("local", DEFAULT_LOCAL_SAVES),
    ("usna", DEFAULT_USNA_SAVES),
)


def _sync_tree(src: Path, dst: Path) -> int:
    """Replace dst cleanly with a staged copy of src when src exists, returning copied file count."""
    if not src.exists():
        if dst.exists():
            shutil.rmtree(dst)
        return 0

    dst.parent.mkdir(parents=True, exist_ok=True)
    pid = os.getpid()
    tmp_dst = dst.parent / f".{dst.name}.tmp_{pid}"
    old_dst = dst.parent / f".{dst.name}.old_{pid}"
    if tmp_dst.exists():
        shutil.rmtree(tmp_dst)
    if old_dst.exists():
        shutil.rmtree(old_dst)

    count = 0
    try:
        tmp_dst.mkdir(parents=True, exist_ok=True)
        for item in src.rglob("*"):
            rel = item.relative_to(src)
            target = tmp_dst / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif item.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
                count += 1
    except BaseException:
        shutil.rmtree(tmp_dst, ignore_errors=True)
        raise

    had_old = False
    try:
        if dst.exists():
            dst.rename(old_dst)
            had_old = True
        tmp_dst.rename(dst)
    except BaseException:
        if had_old and old_dst.exists() and not dst.exists():
            try:
                old_dst.rename(dst)
            except OSError:
                pass
        shutil.rmtree(tmp_dst, ignore_errors=True)
        raise

    if had_old and old_dst.exists():
        shutil.rmtree(old_dst, ignore_errors=True)
    return count


def backup_saves(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> dict[str, int]:
    """Snapshot UE5 SaveGames and USNA state cleanly before bust overwrite occurs."""
    counts: dict[str, int] = {}
    backup_dir.mkdir(parents=True, exist_ok=True)
    for key, src in targets:
        counts[key] = _sync_tree(src, backup_dir / key)
    return counts


def has_backup(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> bool:
    """Return True if at least one backup target directory exists."""
    return any((backup_dir / key).exists() for key, _ in targets)


def restore_saves(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> dict[str, int]:
    """Restore UE5 saves from backup, removing post-bust files if the backed-up folder was empty."""
    counts: dict[str, int] = {}
    for key, dst in targets:
        snap = backup_dir / key
        if snap.exists():
            counts[key] = _sync_tree(snap, dst)
        else:
            if dst.exists():
                shutil.rmtree(dst)
            counts[key] = 0
    return counts


def patch_gvas_int_property(data: bytes, prop_name: str, new_value: int) -> tuple[bytes, int]:
    """Replace IntProperty values matching <prop_name> inside raw GVAS bytes."""
    name_bytes = prop_name.encode("ascii") + b"\x00"
    type_bytes = b"IntProperty\x00"
    needle = name_bytes + struct.pack("<I", len(type_bytes)) + type_bytes
    out = bytearray(data)
    replaced = 0
    pos = 0
    while True:
        idx = data.find(needle, pos)
        if idx < 0:
            break
        # GVAS UE5 layout after type_bytes: int32 size (4) + int32 array_index (4) + has_guid (1) [+ guid(16)] + int32 val
        header_off = idx + len(needle)
        if header_off + 9 >= len(out):
            break
        size_val, _arr_idx = struct.unpack_from("<ii", out, header_off)
        if size_val == 4:
            has_guid = out[header_off + 8]
            val_off = header_off + 9 + (16 if has_guid else 0)
            if val_off + 4 <= len(out):
                struct.pack_into("<i", out, val_off, int(new_value))
                replaced += 1
        pos = idx + len(needle)
    return bytes(out), replaced
