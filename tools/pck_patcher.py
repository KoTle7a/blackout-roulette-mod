"""Build and verify a standalone Godot 4.1.1 .pck override from Buckshot Roulette.exe."""

import argparse
import hashlib
import os
import struct
from pathlib import Path

DEFAULT_EXE = r"C:\Program Files (x86)\Steam\steamapps\common\Buckshot Roulette\Buckshot Roulette_windows\Buckshot Roulette.exe"


def align16(n: int) -> int:
    return (n + 15) & ~15


def parse_embedded_pck(exe_path: Path) -> tuple[int, tuple[int, int, int, int], int, int, list[dict]]:
    """Parse Godot 4 embedded PCK header and entry table from an executable."""
    size = exe_path.stat().st_size
    if size < 112:
        raise RuntimeError("Buckshot executable is too small to contain an embedded PCK")
    with exe_path.open("rb") as f:
        f.seek(size - 12)
        tail = f.read(12)
        if tail[8:12] != b"GDPC":
            raise RuntimeError("Embedded GDPC footer not found at end of exe")
        pck_size = struct.unpack("<Q", tail[:8])[0]
        pck_offset = size - 12 - pck_size
        if pck_size < 100 or pck_offset < 0:
            raise RuntimeError("Invalid embedded PCK size")
        f.seek(pck_offset)
        if f.read(4) != b"GDPC":
            raise RuntimeError("Invalid GDPC magic at embedded PCK start")
        fmt_ver, maj, min_, patch = struct.unpack("<IIII", f.read(16))
        if fmt_ver != 2:
            raise RuntimeError(f"Unsupported PCK format version {fmt_ver}")
        flags, file_base = struct.unpack("<IQ", f.read(12))
        if flags & 1:
            raise RuntimeError("Encrypted PCK directory is not supported")
        if flags & 2:
            file_base += pck_offset
        f.read(64)
        file_count = struct.unpack("<I", f.read(4))[0]
        entries: list[dict] = []
        for _ in range(file_count):
            plen = struct.unpack("<I", f.read(4))[0]
            if not 0 < plen <= 65536:
                raise RuntimeError("Invalid embedded PCK path length")
            raw_path = f.read(plen)
            res_path = raw_path.rstrip(b"\x00").decode("utf-8", errors="replace")
            offset, fsize = struct.unpack("<QQ", f.read(16))
            md5 = f.read(16)
            eflags = struct.unpack("<I", f.read(4))[0]
            if file_base + offset + fsize > size - 12:
                raise RuntimeError(f"Truncated embedded PCK entry: {res_path}")
            entries.append({
                "path": res_path,
                "raw_path": raw_path,
                "abs_offset": file_base + offset,
                "size": fsize,
                "md5": md5,
                "flags": eflags,
            })
        return pck_offset, (fmt_ver, maj, min_, patch), flags, file_base, entries


def build_patched_pck(
    src_exe: Path,
    out_pck: Path,
    replacements: dict[str, Path] | None = None,
    text_patchers: dict[str, object] | None = None,
) -> dict:
    """Create a standalone Godot .pck containing all original files plus byte replacements."""
    if out_pck.resolve() == src_exe.resolve():
        raise ValueError("The patch output cannot overwrite the game executable")
    _, ver_tuple, flags, _, entries = parse_embedded_pck(src_exe)
    fmt_ver, maj, min_, patch = ver_tuple

    # Normalize replacement & in-memory patcher keys to res://...
    norm_repl: dict[str, bytes] = {}
    for k, local_path in (replacements or {}).items():
        res_key = k if k.startswith("res://") else f"res://{k.lstrip('/')}"
        norm_repl[res_key] = Path(local_path).read_bytes()

    norm_patchers: dict[str, object] = {}
    for k, fn in (text_patchers or {}).items():
        res_key = k if k.startswith("res://") else f"res://{k.lstrip('/')}"
        norm_patchers[res_key] = fn

    known_paths = {e["path"] for e in entries}
    missing = [k for k in (set(norm_repl) | set(norm_patchers)) if k not in known_paths]
    if missing:
        raise KeyError(f"Patch/replacement target(s) not found in PCK: {missing}")

    # Precompute header size (standalone PCK starts at offset 0)
    # 4 (GDPC) + 16 (ver) + 12 (flags, file_base) + 64 (reserved) + 4 (count)
    dir_bytes_len = 0
    prepared = []
    for e in entries:
        path_bytes = e["path"].encode("utf-8") + b"\x00"
        # Godot pads path string length to 4 bytes
        pad_path = path_bytes + b"\x00" * ((4 - (len(path_bytes) % 4)) % 4)
        dir_bytes_len += 4 + len(pad_path) + 8 + 8 + 16 + 4
        prepared.append((e, pad_path))

    header_end = 100 + dir_bytes_len
    new_file_base = align16(header_end)

    # Calculate new relative offsets and sizes
    rel_cursor = 0
    replaced_count = 0
    layout = []
    with src_exe.open("rb") as f_src:
        for e, pad_path in prepared:
            if e["path"] in norm_repl:
                payload = norm_repl[e["path"]]
                new_size = len(payload)
                new_md5 = hashlib.md5(payload).digest()
                replaced_count += 1
                source_kind = ("bytes", payload)
            elif e["path"] in norm_patchers:
                f_src.seek(e["abs_offset"])
                orig_bytes = f_src.read(e["size"])
                orig_text = orig_bytes.decode("utf-8")
                patch_fn = norm_patchers[e["path"]]
                patched_text = patch_fn(e["path"], orig_text)  # type: ignore[operator]
                payload = patched_text.encode("utf-8")
                new_size = len(payload)
                new_md5 = hashlib.md5(payload).digest()
                replaced_count += 1
                source_kind = ("bytes", payload)
            else:
                new_size = e["size"]
                new_md5 = e["md5"]
                source_kind = ("copy", e["abs_offset"], e["size"])
            rel_offset = align16(rel_cursor)
            layout.append((pad_path, rel_offset, new_size, new_md5, e["flags"], source_kind))
            rel_cursor = rel_offset + new_size

        out_pck.parent.mkdir(parents=True, exist_ok=True)
        tmp_pck = out_pck.with_name(f"{out_pck.name}.{os.getpid()}.tmp")
        try:
            with tmp_pck.open("wb") as f_out:
                f_out.write(b"GDPC")
                f_out.write(struct.pack("<IIII", fmt_ver, maj, min_, patch))
                # Clear rel_base flag if unused; file_base is absolute from file start (0)
                f_out.write(struct.pack("<IQ", flags & ~2, new_file_base))
                f_out.write(b"\x00" * 64)
                f_out.write(struct.pack("<I", len(layout)))

                for pad_path, rel_offset, new_size, new_md5, eflags, _ in layout:
                    f_out.write(struct.pack("<I", len(pad_path)))
                    f_out.write(pad_path)
                    f_out.write(struct.pack("<QQ", rel_offset, new_size))
                    f_out.write(new_md5)
                    f_out.write(struct.pack("<I", eflags))

                pad_gap = new_file_base - f_out.tell()
                if pad_gap > 0:
                    f_out.write(b"\x00" * pad_gap)

                for _, rel_offset, new_size, _, _, source_kind in layout:
                    cur_pos = f_out.tell()
                    target_pos = new_file_base + rel_offset
                    if target_pos > cur_pos:
                        f_out.write(b"\x00" * (target_pos - cur_pos))
                    if source_kind[0] == "bytes":
                        f_out.write(source_kind[1])
                    else:
                        _, src_off, src_sz = source_kind
                        f_src.seek(src_off)
                        remaining = src_sz
                        while remaining > 0:
                            chunk = f_src.read(min(4 * 1024 * 1024, remaining))
                            if not chunk:
                                raise EOFError("Unexpected EOF while copying PCK payload")
                            f_out.write(chunk)
                            remaining -= len(chunk)

            os.replace(tmp_pck, out_pck)
        except BaseException:
            try:
                if tmp_pck.exists():
                    tmp_pck.unlink()
            except OSError:
                pass
            raise

    return {
        "out_pck": str(out_pck),
        "total_entries": len(layout),
        "replaced_count": replaced_count,
        "pck_bytes": out_pck.stat().st_size,
    }


def standalone_pck_complete(pck_path: Path) -> bool:
    """Fast startup check of the directory and payload bounds, without rehashing the game."""
    size = pck_path.stat().st_size
    try:
        with pck_path.open("rb") as f:
            magic, fmt, flags, base, count = struct.unpack("<4sI12xIQ64xI", f.read(100))
            if magic != b"GDPC" or fmt != 2 or flags & 3 or not 100 < base <= size:
                return False
            if not 0 < count <= (base - 100) // 40:
                return False
            end = 0
            for _ in range(count):
                length, = struct.unpack("<I", f.read(4))
                if not 0 < length <= 65536 or f.tell() + length + 36 > base:
                    return False
                f.seek(length, 1)
                offset, length = struct.unpack("<QQ20x", f.read(36))
                if offset != align16(end):
                    return False
                end = offset + length
            return align16(f.tell()) == base and base + end == size
    except struct.error:
        return False


def verify_standalone_pck(pck_path: Path) -> tuple[int, int]:
    """Verify GDPC header, alignment, and MD5 checksums of every file in a standalone .pck."""
    with pck_path.open("rb") as f:
        if f.read(4) != b"GDPC":
            raise RuntimeError("Invalid GDPC magic")
        fmt_ver, _, _, _ = struct.unpack("<IIII", f.read(16))
        flags, file_base = struct.unpack("<IQ", f.read(12))
        f.read(64)
        file_count = struct.unpack("<I", f.read(4))[0]
        rows = []
        for _ in range(file_count):
            plen = struct.unpack("<I", f.read(4))[0]
            path_str = f.read(plen).rstrip(b"\x00").decode("utf-8", errors="replace")
            rel_off, sz = struct.unpack("<QQ", f.read(16))
            md5 = f.read(16)
            f.read(4)
            rows.append((path_str, rel_off, sz, md5))
        verified = 0
        for path_str, rel_off, sz, md5 in rows:
            f.seek(file_base + rel_off)
            data = f.read(sz)
            if len(data) != sz:
                raise RuntimeError(f"Size mismatch for {path_str}")
            if hashlib.md5(data).digest() != md5:
                raise RuntimeError(f"MD5 mismatch for {path_str}")
            verified += 1
        return file_count, verified


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect or patch Buckshot Roulette Godot 4.1.1 PCK.")
    parser.add_argument("--src-exe", default=DEFAULT_EXE, help="Path to Buckshot Roulette.exe")
    parser.add_argument("--out-pck", help="Output standalone .pck path")
    parser.add_argument(
        "--replace",
        action="append",
        default=[],
        metavar="RES_PATH=LOCAL_FILE",
        help="Replace a res:// file inside the PCK (repeatable)",
    )
    parser.add_argument("--verify", action="store_true", help="Verify all MD5 checksums after building")
    parser.add_argument("--info", action="store_true", help="Print embedded PCK metadata only")
    args = parser.parse_args()

    src_exe = Path(args.src_exe)
    if args.info:
        pck_off, ver, flags, file_base, entries = parse_embedded_pck(src_exe)
        print(f"Embedded PCK offset={pck_off}, Godot={ver[1]}.{ver[2]}.{ver[3]}, fmt={ver[0]}, flags={flags:#x}, file_base={file_base}, entries={len(entries)}")
        return

    if not args.out_pck:
        parser.error("--out-pck is required unless --info is specified")

    replacements: dict[str, Path] = {}
    for item in args.replace:
        if "=" not in item:
            parser.error(f"Invalid --replace argument (expected RES_PATH=LOCAL_FILE): {item}")
        res_k, local_f = item.split("=", 1)
        replacements[res_k] = Path(local_f)

    summary = build_patched_pck(src_exe, Path(args.out_pck), replacements)
    print("Built patched PCK:", summary)
    if args.verify:
        total, ok = verify_standalone_pck(Path(args.out_pck))
        print(f"Verified standalone PCK: {ok}/{total} files passed size + MD5 checks")


if __name__ == "__main__":
    main()
