r"""Extract Femme Soule (Fam) reactive MP4 loops from UE5 Pak v12 and build 4x4 RGBA spritesheets.

Generates 9 reactive emotion sheets in assets/fam_dealer/:
  - fam_idle.png     (default calm/playful loop)
  - fam_greet.png    (Fam arrives at table)
  - fam_aim.png      (Fam grabs the shotgun / takes her turn)
  - fam_drink.png    (Fam uses beer, cigarettes, or medicine)
  - fam_smug.png     (player takes damage or Fam survives a blank)
  - fam_hurt.png     (shot with live shell — temporary reaction!)
  - fam_nervous.png  (Fam at 1 HP, misses with blank, or player aims at her)
  - fam_cuffed.png   (Fam is handcuffed)
  - fam_defeat.png   (Fam at 0 HP)

Usage:
    py tools\extract_fam_sprites.py
    py tools\extract_fam_sprites.py --list-clips
    py tools\extract_fam_sprites.py --hurt T_FAM_PUKE_A_03.mp4 --smug T_FAM_WIN_A_TYPEB.mp4
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent

CLIP_PRESETS: dict[str, list[str]] = {
    "idle": [
        "T_FAM_STANDBY_A_TYPEA_01.mp4",
        "T_FAM_STANDBY_A_TYPEA_02.mp4",
        "T_FAM_STANDBY_A_TYPEB.mp4",
    ],
    "greet": [
        "T_FAM_BOW_A.mp4",
        "T_FAM_CHEERS_A_TYPEA.mp4",
    ],
    "aim": [
        "T_FAM_SUGGEST_A_TYPEA.mp4",
        "T_FAM_SUGGEST_A_TYPEB.mp4",
        "T_FAM_RULE_CUTIN.mp4",
    ],
    "drink": [
        "T_FAM_DRINK_A_TYPEA_01.mp4",
        "T_FAM_DRINK_A_TYPEA_02.mp4",
        "T_FAM_CHEERS_A_TYPEA.mp4",
    ],
    "smug": [
        "T_FAM_WIN_A_TYPEB.mp4",
        "T_FAM_YES_A_TYPEA.mp4",
        "T_FAM_CHEERS_A_TYPEA.mp4",
    ],
    "hurt": [
        "T_FAM_PUKE_A_03.mp4",
        "T_FAM_PUKE_A_04.mp4",
        "T_FAM_STANDBY_A_TYPEC_01.mp4",
    ],
    "nervous": [
        "T_FAM_STANDBY_A_TYPEB.mp4",
        "T_FAM_STANDBY_A_TYPEB_02.mp4",
        "T_FAM_STANDBY_A_TYPEA_CLOSE.mp4",
    ],
    "cuffed": [
        "T_FAM_STANDBY_A_TYPEA_CLOSE.mp4",
        "T_FAM_STANDBY_A_TYPEB_02.mp4",
    ],
    "defeat": [
        "T_FAM_RESULT_A_TYPEC.mp4",
        "T_FAM_PUKE_A_05.mp4",
        "T_FAM_PUKE_A_04.mp4",
    ],
}


def _read_fstring(buf: bytes, pos: int) -> tuple[str, int]:
    slen = struct.unpack_from("<i", buf, pos)[0]
    pos += 4
    if slen < 0:
        n = (-slen) * 2
        s = buf[pos : pos + n].decode("utf-16le", errors="replace").rstrip("\x00")
        return s, pos + n
    s = buf[pos : pos + slen].decode("utf-8", errors="replace").rstrip("\x00")
    return s, pos + slen


def _parse_pak_v12_entries(pak_path: Path) -> dict[str, tuple[int, int, int]]:
    """Parse UE5 Pak v12 index and return {full_path: (offset, size, comp_method)}."""
    with pak_path.open("rb") as f:
        psize = pak_path.stat().st_size
        f.seek(max(0, psize - 320))
        tail = f.read(320)
        magic_idx = tail.rfind(b"\xe1\x12\x6f\x5a")
        if magic_idx < 17:
            raise ValueError(f"UE5 PAK magic not found in {pak_path}")
        footer = tail[magic_idx - 17 : magic_idx + 44]
        _, ver, idx_off, idx_size = struct.unpack("<IIQQ", footer[17:41])
        if ver < 11:
            raise ValueError(f"Unsupported PAK version {ver} (expected >= 11)")

        f.seek(idx_off)
        idx_data = f.read(idx_size)

        pos = 0
        _, pos = _read_fstring(idx_data, pos)
        pos += 4 + 8

        has_path_hash = struct.unpack_from("<I", idx_data, pos)[0]
        pos += 4
        if has_path_hash:
            pos += 8 + 8 + 20

        has_full_dir = struct.unpack_from("<I", idx_data, pos)[0]
        pos += 4
        if not has_full_dir:
            raise ValueError("PAK does not contain a FullDirectoryIndex")
        fd_off, fd_sz = struct.unpack_from("<QQ", idx_data, pos)
        pos += 16 + 20

        enc_size = struct.unpack_from("<I", idx_data, pos)[0]
        pos += 4
        enc_entries = idx_data[pos : pos + enc_size]

        f.seek(fd_off)
        fd_data = f.read(fd_sz)

    entries: dict[str, tuple[int, int, int]] = {}
    p = 0
    dir_count = struct.unpack_from("<I", fd_data, p)[0]
    p += 4
    for _ in range(dir_count):
        dname, p = _read_fstring(fd_data, p)
        fcount = struct.unpack_from("<I", fd_data, p)[0]
        p += 4
        for _ in range(fcount):
            fname, p = _read_fstring(fd_data, p)
            enc_off = struct.unpack_from("<i", fd_data, p)[0]
            p += 4
            if enc_off < 0 or enc_off + 4 > len(enc_entries):
                continue

            flags = struct.unpack_from("<I", enc_entries, enc_off)[0]
            ep = enc_off + 4
            comp_method = (flags >> 23) & 0x3F
            is_off_32 = bool(flags & (1 << 31))
            is_uncomp_32 = bool(flags & (1 << 30))
            is_size_32 = bool(flags & (1 << 29))

            if is_off_32:
                offset = struct.unpack_from("<I", enc_entries, ep)[0]
                ep += 4
            else:
                offset = struct.unpack_from("<Q", enc_entries, ep)[0]
                ep += 8

            if is_uncomp_32:
                uncomp_size = struct.unpack_from("<I", enc_entries, ep)[0]
                ep += 4
            else:
                uncomp_size = struct.unpack_from("<Q", enc_entries, ep)[0]
                ep += 8

            if comp_method != 0:
                if is_size_32:
                    comp_size = struct.unpack_from("<I", enc_entries, ep)[0]
                else:
                    comp_size = struct.unpack_from("<Q", enc_entries, ep)[0]
            else:
                comp_size = uncomp_size

            entries[dname + fname] = (offset, comp_size, comp_method)

    return entries


def extract_mp4_from_pak(
    pak_path: Path,
    entries: dict[str, tuple[int, int, int]],
    candidates: list[str],
    out_mp4: Path,
) -> str:
    """Locate the first matching candidate MP4 in PAK and write raw MP4 bytes to out_mp4."""
    matched_key = None
    for cand in candidates:
        cand_low = cand.lower()
        for k in entries:
            if k.lower().endswith(cand_low):
                matched_key = k
                break
        if matched_key:
            break
    if not matched_key:
        raise FileNotFoundError(f"None of {candidates} found in {pak_path}")

    offset, size, comp_method = entries[matched_key]
    if comp_method != 0:
        raise RuntimeError(f"{matched_key} is compressed (method={comp_method}); expected uncompressed MP4")

    with pak_path.open("rb") as f:
        f.seek(offset)
        probe = f.read(160)
        ftyp_pos = probe.find(b"ftyp")
        data_start = (offset + ftyp_pos - 4) if ftyp_pos >= 4 else (offset + 53)
        f.seek(data_start)
        raw = f.read(size)

    out_mp4.write_bytes(raw)
    return matched_key


def key_dark_background(img: Image.Image, luma_low: int = 22, luma_high: int = 56) -> Image.Image:
    """Auto-detect chroma green (#00FF00) or dark background and key to clean RGBA with despill."""
    rgba = img.convert("RGBA")
    px = rgba.load()
    w, h = rgba.size

    samples_r: list[int] = []
    samples_g: list[int] = []
    samples_b: list[int] = []
    for x in range(0, w, max(1, w // 16)):
        for y in (2, 6, h - 3):
            r, g, b, _ = px[x, y]
            samples_r.append(r)
            samples_g.append(g)
            samples_b.append(b)
    samples_r.sort()
    samples_g.sort()
    samples_b.sort()
    mid = len(samples_g) // 2
    bg_r = samples_r[mid] if samples_r else 0
    bg_g = samples_g[mid] if samples_g else 0
    bg_b = samples_b[mid] if samples_b else 0

    is_green_screen = bg_g > bg_r + 40 and bg_g > bg_b + 40
    if is_green_screen:
        for y in range(h):
            bot_fade = min(1.0, (h - 1 - y) / (h * 0.12)) if y > h * 0.88 else 1.0
            for x in range(w):
                r, g, b, _ = px[x, y]
                max_rb = r if r > b else b
                excess = g - max_rb
                if excess >= 55:
                    px[x, y] = (r, g, b, 0)
                    continue
                if excess <= 14:
                    alpha = 1.0
                    out_g = g
                else:
                    alpha = (55 - excess) / 41.0
                    out_g = min(g, max_rb + 6)
                a = int(max(0.0, min(1.0, alpha * bot_fade)) * 255)
                px[x, y] = (r, out_g, b, a)
        return rgba

    border_lumas = [(299 * r + 587 * g + 114 * b) // 1000 for r, g, b in zip(samples_r, samples_g, samples_b)]
    bg_ref = sorted(border_lumas)[len(border_lumas) // 2] if border_lumas else 12
    lo = max(luma_low, min(40, bg_ref + 10))
    hi = max(lo + 22, luma_high)

    for y in range(h):
        top_fade = min(1.0, y / (h * 0.12)) if y < h * 0.12 else 1.0
        bot_fade = min(1.0, (h - 1 - y) / (h * 0.14)) if y > h * 0.86 else 1.0
        y_fade = top_fade * bot_fade
        for x in range(w):
            r, g, b, _ = px[x, y]
            luma = (299 * r + 587 * g + 114 * b) // 1000
            if luma <= lo:
                alpha = 0.0
            elif luma >= hi:
                alpha = 1.0
            else:
                alpha = (luma - lo) / float(hi - lo)

            edge_dist = min(x, w - 1 - x)
            side_fade = min(1.0, edge_dist / (w * 0.14)) if edge_dist < w * 0.14 else 1.0
            a = int(max(0.0, min(1.0, alpha * side_fade * y_fade)) * 255)
            px[x, y] = (r, g, b, a)

    return rgba


def build_spritesheet(
    ffmpeg_exe: str,
    mp4_path: Path,
    out_png: Path,
    cols: int = 4,
    rows: int = 4,
    frame_size: int = 384,
    duration_s: float = 2.0,
) -> None:
    """Decode cols*rows frames from mp4_path via ffmpeg and pack into a transparent RGBA spritesheet."""
    total_frames = cols * rows
    fps = total_frames / max(0.5, duration_s)

    with tempfile.TemporaryDirectory(prefix="fam_frames_") as td:
        td_path = Path(td)
        pattern = str(td_path / "frame_%03d.png")
        vf = (
            f"fps={fps:.3f},"
            f"crop=min(iw\\,ih):min(iw\\,ih):(iw-min(iw\\,ih))/2:(ih-min(iw\\,ih))/2,"
            f"scale={frame_size}:{frame_size}:flags=lanczos"
        )
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(mp4_path),
            "-t",
            f"{duration_s + 0.25:.2f}",
            "-vf",
            vf,
            "-frames:v",
            str(total_frames),
            pattern,
        ]
        subprocess.run(cmd, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        frames = sorted(td_path.glob("frame_*.png"))
        if not frames:
            raise RuntimeError(f"ffmpeg extracted 0 frames from {mp4_path}")
        while len(frames) < total_frames:
            frames.append(frames[-1])

        sheet = Image.new("RGBA", (cols * frame_size, rows * frame_size), (0, 0, 0, 0))
        for idx, fp in enumerate(frames[:total_frames]):
            img = key_dark_background(Image.open(fp))
            cx = (idx % cols) * frame_size
            cy = (idx // cols) * frame_size
            sheet.paste(img, (cx, cy))

        out_png.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_png, format="PNG", optimize=True)


def _resolve_pak_and_ffmpeg(cfg: dict) -> tuple[Path, str]:
    import sys
    src_dir = str(ROOT_DIR / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    from path_resolver import find_ffmpeg_exe, resolve_runtime_paths

    resolved = resolve_runtime_paths(cfg, ROOT_DIR)
    g1 = resolved["games"]["drunken_goddess_reflux"]
    launcher_exe = Path(str(g1.get("launcher_exe", "")))
    candidates = [
        launcher_exe.parent / "PUKEY_GODDESS_SHOT_TRICK" / "Content" / "Paks" / "PUKEY_GODDESS_SHOT_TRICK-Windows.pak",
        launcher_exe.parent.parent.parent / "Content" / "Paks" / "PUKEY_GODDESS_SHOT_TRICK-Windows.pak",
    ]
    pak_path = next((p for p in candidates if p.is_file()), candidates[0])
    if not pak_path.is_file():
        raise FileNotFoundError(f"UE5 PAK not found: {pak_path}")

    raw_ff = str(resolved.get("tools", {}).get("ffmpeg_exe", "")).strip()
    if raw_ff and raw_ff.lower() != "auto" and Path(raw_ff).is_file():
        ffmpeg_exe = raw_ff
    else:
        ff = find_ffmpeg_exe()
        if ff is None:
            raise FileNotFoundError("ffmpeg not found. Install imageio-ffmpeg or add ffmpeg to PATH.")
        ffmpeg_exe = str(ff)
    return pak_path, ffmpeg_exe


def extract_all_fam_sprites(
    cfg: dict,
    out_dir: Path | None = None,
    frame_size: int = 384,
    overrides: dict[str, str] | None = None,
    check_cancel: Callable[[], None] = lambda: None,
) -> int:
    pak_path, ffmpeg_exe = _resolve_pak_and_ffmpeg(cfg)
    print(f"[Fam] Parsing PAK index: {pak_path}")
    entries = _parse_pak_v12_entries(pak_path)
    target_dir = out_dir or (ROOT_DIR / "assets" / "fam_dealer")
    target_dir.mkdir(parents=True, exist_ok=True)
    generated = 0
    with tempfile.TemporaryDirectory(prefix="fam_mp4_") as td:
        td_path = Path(td)
        for index, (state, defaults) in enumerate(CLIP_PRESETS.items(), 1):
            check_cancel()
            print(f"[Status] sprites {index}/{len(CLIP_PRESETS)}")
            ov = (overrides or {}).get(state, "").strip()
            candidates = [ov] + defaults if ov else defaults
            mp4_tmp = td_path / f"fam_{state}.mp4"
            out_png = target_dir / f"fam_{state}.png"
            try:
                matched = extract_mp4_from_pak(pak_path, entries, candidates, mp4_tmp)
                print(f"[Fam] {state:8s} <- {Path(matched).name}")
                build_spritesheet(ffmpeg_exe, mp4_tmp, out_png, frame_size=frame_size)
                print(f"[Fam] Saved -> {out_png}")
                generated += 1
            except Exception as exc:
                print(f"[Fam] WARN: skipped '{state}': {exc}")
    print(f"[Fam] Done! Generated {generated}/{len(CLIP_PRESETS)} reactive spritesheets.")
    return generated


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract reactive Fam spritesheets from Drunken Goddess Reflux PAK.")
    parser.add_argument("--config", default=str(ROOT_DIR / "config.json"))
    parser.add_argument("--out-dir", default=str(ROOT_DIR / "assets" / "fam_dealer"))
    parser.add_argument("--frame-size", type=int, default=384)
    parser.add_argument("--list-clips", action="store_true", help="Print all available T_FAM_*.mp4 clips and exit")
    for state in CLIP_PRESETS:
        parser.add_argument(f"--{state}", default="", help=f"Override MP4 filename for '{state}' state")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.is_file() and cfg_path == ROOT_DIR / "config.json":
        cfg_path = ROOT_DIR / "config.example.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if args.list_clips:
        pak_path, _ = _resolve_pak_and_ffmpeg(cfg)
        entries = _parse_pak_v12_entries(pak_path)
        clips = sorted(k for k in entries if k.lower().endswith(".mp4") and "t_fam_" in k.lower())
        print(f"Found {len(clips)} Fam MP4 clips:")
        for c in clips:
            print(" ", Path(c).name)
        return

    overrides = {state: getattr(args, state, "") for state in CLIP_PRESETS}
    extract_all_fam_sprites(cfg, out_dir=Path(args.out_dir), frame_size=args.frame_size, overrides=overrides)


if __name__ == "__main__":
    main()
