"""Inspect PUKEY_GODDESS_SHOT_TRICK (UE 5.8 /Script/Bacchus) and export verified symbols and assets."""

import argparse
import re
import struct
from pathlib import Path

try:
    import pefile
except ImportError as exc:
    raise SystemExit("Optional dev dependency 'pefile' is required. Install with: pip install -r requirements-dev.txt") from exc

DEFAULT_GAME_ROOT = Path("PUKEY GODDESS SHOT TRICK")


def read_utoc_tokens(utoc_path: Path) -> tuple[dict, list[str]]:
    """Read FIoStoreTocHeader metadata and extract ASCII asset/directory tokens."""
    data = utoc_path.read_bytes()
    hdr = data[:144]
    version_byte = hdr[16]
    hdr_size, entry_count, comp_block_count, _, _, _, _, dir_idx_size, _ = struct.unpack("<IIIIIIIII", hdr[20:56])
    enc_guid = hdr[64:80].hex()
    container_flags = struct.unpack("<I", hdr[80:84])[0]
    meta_size = entry_count * 33
    dir_end = len(data) - meta_size
    dir_start = dir_end - dir_idx_size
    dir_blob = data[dir_start:dir_end]
    tokens = sorted(set(m.decode("utf-8", errors="ignore") for m in re.findall(rb"[A-Za-z0-9_./-]{3,120}", dir_blob)))
    meta = {
        "version": version_byte,
        "hdr_size": hdr_size,
        "entries": entry_count,
        "comp_blocks": comp_block_count,
        "dir_idx_size": dir_idx_size,
        "enc_guid": enc_guid,
        "flags": container_flags,
        "compressed": bool(container_flags & 1),
        "encrypted": bool(container_flags & 2),
        "signed": bool(container_flags & 4),
        "indexed": bool(container_flags & 8),
    }
    return meta, tokens


def read_pak_non_engine_paths(pak_path: Path) -> tuple[dict, list[str]]:
    """Parse UE5 Pak v12 FullDirectoryIndex and return non-Engine file paths."""
    with pak_path.open("rb") as f:
        psize = pak_path.stat().st_size
        f.seek(max(0, psize - 300))
        tail = f.read(300)
        idx = tail.rfind(b"\xe1\x12\x6f\x5a")
        footer = tail[idx - 17:idx + 44]
        enc_byte = footer[16]
        _, ver, idx_off, idx_size = struct.unpack("<IIQQ", footer[17:41])
        f.seek(idx_off)
        idx_data = f.read(idx_size)
        pos = 0
        mp_len = struct.unpack("<i", idx_data[pos:pos + 4])[0]
        pos += 4 + mp_len
        num_entries = struct.unpack("<I", idx_data[pos:pos + 4])[0]
        pos += 4 + 8
        has_path_hash = struct.unpack("<I", idx_data[pos:pos + 4])[0]
        pos += 4
        if has_path_hash:
            pos += 16 + 20
        has_full_dir = struct.unpack("<I", idx_data[pos:pos + 4])[0]
        pos += 4
        fd_off, fd_sz = struct.unpack("<QQ", idx_data[pos:pos + 16])
        f.seek(fd_off)
        fd_data = f.read(fd_sz)

    p = 0
    dir_count = struct.unpack("<I", fd_data[p:p + 4])[0]
    p += 4
    paths: list[str] = []
    for _ in range(dir_count):
        dlen = struct.unpack("<i", fd_data[p:p + 4])[0]
        p += 4
        if dlen < 0:
            dname = fd_data[p:p + (-dlen) * 2].decode("utf-16le", "replace").rstrip("\x00")
            p += (-dlen) * 2
        else:
            dname = fd_data[p:p + dlen].decode("utf-8", "replace").rstrip("\x00")
            p += dlen
        fcount = struct.unpack("<I", fd_data[p:p + 4])[0]
        p += 4
        for _ in range(fcount):
            flen = struct.unpack("<i", fd_data[p:p + 4])[0]
            p += 4
            if flen < 0:
                fname = fd_data[p:p + (-flen) * 2].decode("utf-16le", "replace").rstrip("\x00")
                p += (-flen) * 2
            else:
                fname = fd_data[p:p + flen].decode("utf-8", "replace").rstrip("\x00")
                p += flen
            p += 4  # encoded offset
            if not dname.startswith("Engine/"):
                paths.append(dname + fname)

    meta = {"version": ver, "encrypted_index": bool(enc_byte), "entries": num_entries}
    return meta, sorted(paths)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export UE5 /Script/Bacchus symbol reference.")
    parser.add_argument("--game-root", default=str(DEFAULT_GAME_ROOT))
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "reference" / "ue5_bacchus_symbols.txt"))
    args = parser.parse_args()

    root = Path(args.game_root)
    exe_path = root / r"PUKEY_GODDESS_SHOT_TRICK\Binaries\Win64\PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
    utoc_path = root / r"PUKEY_GODDESS_SHOT_TRICK\Content\Paks\PUKEY_GODDESS_SHOT_TRICK-Windows.utoc"
    pak_path = root / r"PUKEY_GODDESS_SHOT_TRICK\Content\Paks\PUKEY_GODDESS_SHOT_TRICK-Windows.pak"

    pe = pefile.PE(str(exe_path), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    dlls = [e.dll.decode("ascii", "ignore") for e in pe.DIRECTORY_ENTRY_IMPORT]

    eb = exe_path.read_bytes()
    rtti_count = len(re.findall(rb"\.\?AV[A-Za-z0-9_@]+BCS_[A-Za-z0-9_@]+@@", eb))

    ascii_toks = set(m.decode("ascii") for m in re.findall(rb"[A-Za-z_][A-Za-z0-9_]{3,90}", eb))
    u16_toks = set(m.group(0).decode("utf-16le", "ignore") for m in re.finditer(rb"(?:[A-Za-z0-9_./]\x00){4,110}", eb))
    all_toks = ascii_toks | u16_toks

    bcs_classes = sorted(t for t in all_toks if re.match(r"^(?:[UAEF]?BCS_)[A-Za-z0-9_]+$", t))
    alcohol_toks = sorted(t for t in all_toks if "alcohol" in t.lower() and "close" not in t.lower())
    death_toks = sorted(t for t in all_toks if any(k in t.lower() for k in ("deathcall", "blackout", "overkill", "endmaingame", "losesearch", "tripdeath", "lose", "retry")) and "close" not in t.lower() and len(t) < 75)
    bacchus_cvars = sorted(t for t in all_toks if t.startswith("Bacchus.") and len(t) > 9)

    utoc_meta, utoc_tokens = read_utoc_tokens(utoc_path)
    pak_meta, pak_paths = read_pak_non_engine_paths(pak_path)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as out:
        out.write("# PUKEY GODDESS SHOT TRICK (Drunken Goddess Reflux) - UE 5.8 Reference\n\n")
        out.write(f"Shipping EXE: {exe_path}\n")
        out.write(f"ImageBase: {hex(pe.OPTIONAL_HEADER.ImageBase)}\n")
        out.write(f"MSVC RTTI BCS_ symbols: {rtti_count} (Shipping compiled with /GR-)\n")
        out.write(f"Imported DLLs ({len(dlls)}): {', '.join(dlls)}\n\n")
        out.write(f"PAK metadata: {pak_meta}\n")
        out.write(f"UTOC metadata: {utoc_meta}\n\n")

        out.write("## Bacchus.* CVars / GameplayTags\n")
        for t in bacchus_cvars:
            out.write(f"  {t}\n")

        out.write("\n## Alcohol-related reflection tokens\n")
        for t in alcohol_toks:
            out.write(f"  {t}\n")

        out.write("\n## Death / Blackout / Lose / Retry tokens\n")
        for t in death_toks[:200]:
            out.write(f"  {t}\n")

        out.write(f"\n## All BCS_ classes/structs/enums ({len(bcs_classes)})\n")
        for t in bcs_classes:
            out.write(f"  {t}\n")

        out.write(f"\n## Non-Engine PAK files ({len(pak_paths)})\n")
        for p in pak_paths:
            out.write(f"  {p}\n")

        out.write("\n## Filtered UTOC asset tokens (Death/Lose/MainGame/Widget/Blueprint)\n")
        utoc_filtered = [
            t for t in utoc_tokens
            if any(k in t.lower() for k in ("death", "lose", "black", "drunk", "maingame", "entry.umap", "wb_", "wbp_", "bp_", "cs_"))
        ]
        for t in utoc_filtered[:250]:
            out.write(f"  {t}\n")

    print(f"Wrote UE5 Bacchus reference -> {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
