"""Extract plain-text GDScripts, asset inventory, and Ogg/WAV audio from Buckshot Roulette's embedded PCK."""

import argparse
import struct
import subprocess
from pathlib import Path

DEFAULT_EXE = r"C:\Program Files (x86)\Steam\steamapps\common\Buckshot Roulette\Buckshot Roulette_windows\Buckshot Roulette.exe"


def ogg_crc(data: bytes) -> int:
    """Compute unreflected CRC-32 (0x04C11DB7) for an Ogg page."""
    crc = 0
    for b in data:
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (crc & 0x80000000) else (crc << 1) & 0xFFFFFFFF
    return crc


def make_ogg_page(packets: list[bytes], header_type: int, granule_pos: int, serial: int, seq_no: int) -> bytes:
    """Wrap raw Vorbis packets into a valid framed OggS page."""
    lacing = bytearray()
    payload = bytearray()
    for pkt in packets:
        n = len(pkt)
        while n >= 255:
            lacing.append(255)
            n -= 255
        lacing.append(n)
        payload.extend(pkt)
    hdr = bytearray(b"OggS")
    hdr.append(0)
    hdr.append(header_type)
    hdr.extend(struct.pack("<qIII", granule_pos, serial, seq_no, 0))
    hdr.append(len(lacing))
    hdr.extend(lacing)
    page = bytes(hdr + payload)
    crc = ogg_crc(page)
    mutable = bytearray(page)
    struct.pack_into("<I", mutable, 22, crc)
    return bytes(mutable)


def read_pck_index(exe_path: Path) -> tuple[int, dict[str, tuple[int, int, int]]]:
    """Read Godot 4 embedded PCK directory entries: {res_path: (abs_offset, size, flags)}."""
    size = exe_path.stat().st_size
    with exe_path.open("rb") as f:
        f.seek(size - 12)
        tail = f.read(12)
        if tail[8:12] != b"GDPC":
            raise RuntimeError("Embedded GDPC footer not found")
        pck_size = struct.unpack("<Q", tail[:8])[0]
        pck_offset = size - 12 - pck_size
        f.seek(pck_offset)
        if f.read(4) != b"GDPC":
            raise RuntimeError("GDPC header magic mismatch")
        fmt_ver, maj, min_, patch = struct.unpack("<IIII", f.read(16))
        flags, file_base = struct.unpack("<IQ", f.read(12))
        f.read(64)
        file_count = struct.unpack("<I", f.read(4))[0]
        entries: dict[str, tuple[int, int, int]] = {}
        for _ in range(file_count):
            plen = struct.unpack("<I", f.read(4))[0]
            raw_path = f.read(plen).rstrip(b"\x00").decode("utf-8", errors="replace")
            offset, fsize = struct.unpack("<QQ", f.read(16))
            f.read(16)
            eflags = struct.unpack("<I", f.read(4))[0] if fmt_ver >= 2 else 0
            entries[raw_path] = (file_base + offset, fsize, eflags)
        return pck_offset, entries


def decode_oggvorbisstr(blob: bytes) -> bytes:
    """Extract OggPacketSequence from a Godot 4 .oggvorbisstr RSRC blob and return valid .ogg bytes."""
    idx = blob.find(b"OggPacketSequence\x00")
    if idx == -1:
        raise ValueError("OggPacketSequence marker not found in resource")
    pos = idx + len(b"OggPacketSequence\x00")
    prop_count = struct.unpack("<I", blob[pos:pos + 4])[0]
    pos += 4

    pages_packets: list[list[bytes]] = []
    granules: list[int] = []
    for _ in range(prop_count):
        _, vtype = struct.unpack("<II", blob[pos:pos + 8])
        pos += 8
        if vtype == 30:  # Array
            arr_len = struct.unpack("<I", blob[pos:pos + 4])[0] & 0x7FFFFFFF
            pos += 4
            for _p in range(arr_len):
                et = struct.unpack("<I", blob[pos:pos + 4])[0]
                pos += 4
                if et != 30:
                    raise ValueError(f"Expected inner Array type 30, got {et}")
                inner_len = struct.unpack("<I", blob[pos:pos + 4])[0] & 0x7FFFFFFF
                pos += 4
                pkts: list[bytes] = []
                for _k in range(inner_len):
                    kt = struct.unpack("<I", blob[pos:pos + 4])[0]
                    pos += 4
                    if kt not in (29, 31):
                        raise ValueError(f"Expected PackedByteArray type 29/31, got {kt}")
                    blen = struct.unpack("<I", blob[pos:pos + 4])[0]
                    pos += 4
                    pkts.append(blob[pos:pos + blen])
                    pos += blen + ((4 - (blen % 4)) % 4)
                pages_packets.append(pkts)
        elif vtype == 48:  # PackedInt64Array
            glen = struct.unpack("<I", blob[pos:pos + 4])[0]
            pos += 4
            granules = list(struct.unpack(f"<{glen}q", blob[pos:pos + 8 * glen]))
            pos += 8 * glen
        elif vtype in (3, 4):  # float / double
            pos += 4 if vtype == 4 else 8
        elif vtype == 1:  # VARIANT_NIL (e.g. null script)
            pass
        else:
            raise ValueError(f"Unsupported Variant type {vtype} in OggPacketSequence")

    if not pages_packets or len(granules) != len(pages_packets):
        raise ValueError(f"Mismatched pages ({len(pages_packets)}) vs granules ({len(granules)})")

    out = bytearray()
    serial = 0x1337BEEF
    for seq, (pkts, gran) in enumerate(zip(pages_packets, granules)):
        htype = (0x02 if seq == 0 else 0) | (0x04 if seq == len(pages_packets) - 1 else 0)
        out.extend(make_ogg_page(pkts, htype, gran, serial, seq))
    return bytes(out)


TRANSITION_SFX_TARGETS = [
    ("res://.godot/imported/defib discharge.ogg", "defib_discharge"),
    ("res://.godot/imported/defib bootup.ogg", "defib_bootup"),
    ("res://.godot/imported/heartbeat effect.ogg", "heartbeat_effect"),
]


def extract_transition_sfx(exe_path: Path, sfx_dir: Path, ffmpeg_exe: str | Path) -> list[Path]:
    """Extract only the 3 Buckshot Roulette SFX clips needed to mix assets/transition.wav."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    _, entries = read_pck_index(exe_path)
    created: list[Path] = []
    with exe_path.open("rb") as f:
        for prefix, name in TRANSITION_SFX_TARGETS:
            wav_out = sfx_dir / f"{name}.wav"
            if wav_out.is_file():
                created.append(wav_out)
                continue
            matched = [k for k in entries if k.startswith(prefix) and k.endswith(".oggvorbisstr")]
            if not matched:
                raise FileNotFoundError(f"Transition SFX not found in Buckshot PCK: {prefix}")
            off, sz, _ = entries[matched[0]]
            f.seek(off)
            ogg_bytes = decode_oggvorbisstr(f.read(sz))
            ogg_out = sfx_dir / f"{name}.ogg"
            ogg_out.write_bytes(ogg_bytes)
            proc = subprocess.run(
                [str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error", "-i", str(ogg_out), str(wav_out)],
                capture_output=True,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode != 0:
                raise RuntimeError(f"ffmpeg failed on {name}: {proc.stderr}")
            created.append(wav_out)
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract Buckshot Roulette scripts, inventory, and SFX.")
    parser.add_argument("--exe", default=DEFAULT_EXE, help="Path to Buckshot Roulette.exe")
    parser.add_argument("--out-root", default=str(Path(__file__).resolve().parent.parent), help="Workspace root")
    args = parser.parse_args()

    exe_path = Path(args.exe)
    out_root = Path(args.out_root)
    scripts_dir = out_root / "reference" / "buckshot_scripts"
    sfx_dir = out_root / "assets" / "sfx"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    _, entries = read_pck_index(exe_path)

    # 1. Dump inventory
    inv_path = out_root / "reference" / "buckshot_pck_entries.txt"
    with inv_path.open("w", encoding="utf-8") as inv:
        inv.write(f"# Buckshot Roulette PCK entries ({len(entries)} total)\n")
        for k, (_, sz, fl) in sorted(entries.items()):
            if any(k.endswith(ext) for ext in (".gd", ".scn", ".oggvorbisstr", ".sample", ".cfg", ".binary")):
                inv.write(f"{k}\t{sz}\tflags={fl}\n")

    # 2. Extract singleplayer scripts + MP_CommandLineChecker.gd
    extracted_scripts = 0
    with exe_path.open("rb") as f:
        for res_path, (off, sz, _) in sorted(entries.items()):
            if res_path.startswith("res://scripts/") and res_path.endswith(".gd"):
                rel = res_path.removeprefix("res://scripts/")
                target = scripts_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                f.seek(off)
                target.write_bytes(f.read(sz))
                extracted_scripts += 1
        mp_cli = "res://multiplayer/scripts/global scripts/MP_CommandLineChecker.gd"
        if mp_cli in entries:
            off, sz, _ = entries[mp_cli]
            f.seek(off)
            (scripts_dir / "MP_CommandLineChecker.gd").write_bytes(f.read(sz))
            extracted_scripts += 1

    # 3. Extract key audio files to .ogg and .wav
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    audio_targets = [
        ("res://.godot/imported/defib discharge.ogg", "defib_discharge"),
        ("res://.godot/imported/defib bootup.ogg", "defib_bootup"),
        ("res://.godot/imported/heartbeat effect.ogg", "heartbeat_effect"),
        ("res://.godot/imported/heartbeat effect2.ogg", "heartbeat_effect2"),
        ("res://.godot/imported/mp_player self revive1.ogg", "mp_player_self_revive"),
        ("res://.godot/imported/player death medicine.ogg", "player_death_medicine"),
    ]
    extracted_sfx = 0
    with exe_path.open("rb") as f:
        for prefix, name in audio_targets:
            matched = [k for k in entries if k.startswith(prefix) and k.endswith(".oggvorbisstr")]
            if not matched:
                print(f"[WARN] Audio prefix not found: {prefix}")
                continue
            off, sz, _ = entries[matched[0]]
            f.seek(off)
            ogg_bytes = decode_oggvorbisstr(f.read(sz))
            ogg_out = sfx_dir / f"{name}.ogg"
            wav_out = sfx_dir / f"{name}.wav"
            ogg_out.write_bytes(ogg_bytes)
            proc = subprocess.run([ffmpeg, "-y", "-i", str(ogg_out), str(wav_out)], capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"ffmpeg failed on {name}: {proc.stderr}")
            extracted_sfx += 1

    print(f"Extracted {extracted_scripts} GDScripts -> {scripts_dir}")
    print(f"Extracted {extracted_sfx} OGG+WAV SFX -> {sfx_dir}")
    print(f"Wrote PCK inventory -> {inv_path}")


if __name__ == "__main__":
    main()
