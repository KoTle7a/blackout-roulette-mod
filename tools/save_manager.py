"""Savegame backup/restore and optional GVAS inspection helpers for PUKEY GODDESS SHOT TRICK."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import tempfile
from contextlib import contextmanager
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


def _inventory(folder: Path) -> dict[str, str] | None:
    """Distinguish a missing directory at backup time from a damaged snapshot."""
    try:
        folder.stat()
    except FileNotFoundError:
        return None
    files = {}

    def on_error(error: OSError) -> None:
        raise error

    for directory, _, names in os.walk(folder, onerror=on_error):
        for name in names:
            path = Path(directory) / name
            digest = hashlib.sha256()
            with path.open("rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
            files[path.relative_to(folder).as_posix()] = digest.hexdigest()
    return files


@contextmanager
def _stage_trees(destinations: list[Path]):
    """Stage every folder on its destination volume before swapping any live saves."""
    staged: list[tuple[Path, Path]] = []
    changed: list[tuple[Path, Path]] = []
    try:
        for dst in destinations:
            dst.parent.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(dir=dst.parent, prefix=f".{dst.name}."))
            staged.append((work, dst))
        yield [work / "new" for work, _ in staged]

        for work, dst in staged:
            if dst.exists():
                dst.rename(work / "old")
            changed.append((work, dst))
            if (work / "new").exists():
                (work / "new").rename(dst)
    except BaseException:
        for work, dst in reversed(changed):
            if dst.exists():
                dst.rename(work / "new")
            if (work / "old").exists():
                (work / "old").rename(dst)
        raise
    else:
        for work, _ in staged:
            shutil.rmtree(work / "old", ignore_errors=True)
    finally:
        for work, _ in staged:
            # Leave the original recoverable even if a rollback itself failed.
            if not (work / "old").exists():
                shutil.rmtree(work, ignore_errors=True)


def _copy_tree(src: Path, dst: Path) -> int:
    """Copy into a fresh staging directory, propagating the first I/O error."""
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in src.iterdir():
        if path.is_symlink():
            raise ValueError(f"Unexpected link in save directory: {path}")
        if path.is_dir():
            count += _copy_tree(path, dst / path.name)
        else:
            shutil.copy2(path, dst / path.name)
            count += 1
    return count


def _sync_tree(src: Path, dst: Path) -> int:
    with _stage_trees([dst]) as (stage,):
        return _copy_tree(src, stage)


def backup_saves(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> dict[str, int]:
    """Publish saves and their inventory as one generation, keeping unrelated files."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    targets = list(targets)
    with _stage_trees([backup_dir / "current"]) as (stage,):
        stage.mkdir()
        manifest = {}
        for key, src in targets:
            src = src.resolve()
            if backup_dir.resolve().is_relative_to(src) or src.is_relative_to(backup_dir.resolve()):
                raise ValueError("Save and backup folders must be separate")
            try:
                src.stat()
            except FileNotFoundError:
                manifest[key] = None
                continue
            _copy_tree(src, stage / key)
            manifest[key] = _inventory(stage / key)
        (stage / "snapshot.json").write_text(json.dumps(manifest), encoding="utf-8")
    return {key: len(files or {}) for key, files in manifest.items()}


def _checked_snapshot(backup_dir: Path, targets: list[tuple[str, Path]]) -> dict:
    root = backup_dir / "current"
    try:
        manifest = json.loads((root / "snapshot.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or set(manifest) != {key for key, _ in targets}:
            return {}
        if any(_inventory(root / key) != files for key, files in manifest.items()):
            return {}
        return manifest if any(files is not None for files in manifest.values()) else {}
    except (OSError, ValueError):
        return {}


def has_backup(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> bool:
    return bool(_checked_snapshot(backup_dir, list(targets)))


def restore_saves(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    targets: Iterable[tuple[str, Path]] = BACKUP_TARGETS,
) -> dict[str, int]:
    """Only remove a new folder when the verified snapshot recorded its absence."""
    targets = list(targets)
    manifest = _checked_snapshot(backup_dir, targets)
    if not manifest:
        raise RuntimeError("Save backup is missing or incomplete. Live saves were left untouched.")
    changes = [(key, dst) for key, dst in targets if manifest[key] is not None or dst.exists()]
    with _stage_trees([dst for _, dst in changes]) as staged:
        for (key, _), stage in zip(changes, staged):
            if manifest[key] is not None:
                _copy_tree(backup_dir / "current" / key, stage)
                if _inventory(stage) != manifest[key]:
                    raise RuntimeError("Save backup changed during restore")
    return {key: len(files or {}) for key, files in manifest.items()}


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
