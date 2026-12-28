"""Build assets/transition.wav by mixing ear-ringing, heartbeat, defib bootup, and defib discharge."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
TOOLS_DIR = ROOT_DIR / "tools"
for _p in (str(SRC_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from path_resolver import find_ffmpeg_exe, resolve_runtime_paths


def _build_synthetic_fallback(ffmpeg: Path, out_wav: Path) -> Path:
    """Fallback dark ringing + pulse if Buckshot SFX cannot be extracted."""
    fc = (
        "sine=frequency=4150:sample_rate=44100:duration=3.0,"
        "volume=0.03,afade=t=in:st=0:d=0.35,afade=t=out:st=1.6:d=1.4[ring];"
        "sine=frequency=55:sample_rate=44100:duration=4.5,"
        "tremolo=f=1.3:d=0.9,volume=0.35,afade=t=out:st=3.5:d=1.0[hb];"
        "[ring][hb]amix=inputs=2:duration=longest:normalize=0,atrim=0:4.5,alimiter=limit=0.95[out]"
    )
    res = subprocess.run(
        [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-filter_complex", fc, "-map", "[out]", "-ac", "2", "-ar", "44100", str(out_wav)],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg synthetic audio fallback failed: {res.stderr}")
    return out_wav


def build_transition_wav(root: Path, cfg: dict | None = None) -> Path:
    if cfg is None:
        cfg_raw = json.loads((root / "config.json").read_text(encoding="utf-8"))
        cfg = resolve_runtime_paths(cfg_raw, root)
    else:
        cfg = resolve_runtime_paths(cfg, root)

    raw_ff = str(cfg.get("tools", {}).get("ffmpeg_exe", "")).strip()
    ffmpeg = Path(raw_ff) if raw_ff and raw_ff.lower() != "auto" and Path(raw_ff).is_file() else find_ffmpeg_exe()
    if ffmpeg is None or not Path(ffmpeg).exists():
        raise FileNotFoundError("ffmpeg executable not found. Install imageio-ffmpeg or add ffmpeg to PATH.")
    ffmpeg = Path(ffmpeg)

    sfx_raw = Path(cfg["transition"]["sfx_sources_dir"])
    sfx_dir = sfx_raw if sfx_raw.is_absolute() else (root / sfx_raw)
    out_raw = Path(cfg["transition"]["audio_file"])
    out_wav = out_raw if out_raw.is_absolute() else (root / out_raw)
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    heartbeat = sfx_dir / "heartbeat_effect.wav"
    bootup = sfx_dir / "defib_bootup.wav"
    discharge = sfx_dir / "defib_discharge.wav"

    if not all(p.is_file() for p in (heartbeat, bootup, discharge)):
        br_exe = Path(str(cfg.get("games", {}).get("buckshot_roulette", {}).get("exe_path", "")))
        if br_exe.is_file():
            try:
                from extract_buckshot_assets import extract_transition_sfx
                print(f"[Setup] Extracting transition SFX from {br_exe.name} ...")
                extract_transition_sfx(br_exe, sfx_dir, ffmpeg)
            except Exception as exc:
                print(f"[Setup] WARN: could not extract Buckshot SFX ({exc}); using synthetic transition audio.")
                return _build_synthetic_fallback(ffmpeg, out_wav)
        else:
            return _build_synthetic_fallback(ffmpeg, out_wav)

    for p in (heartbeat, bootup, discharge):
        if not p.exists():
            return _build_synthetic_fallback(ffmpeg, out_wav)

    filter_complex = (
        "sine=frequency=4150:sample_rate=44100:duration=3.0,"
        "volume=0.03,"
        "afade=t=in:st=0:d=0.35,"
        "afade=t=out:st=1.6:d=1.4[ring];"
        "[0:a]aresample=44100,atrim=0:4.8,afade=t=out:st=3.6:d=1.2,volume=1.1[hb];"
        "[1:a]aresample=44100,atrim=0:2.0,afade=t=in:st=0:d=0.25,afade=t=out:st=1.7:d=0.3,"
        "volume=0.8,adelay=500|500[boot];"
        "[2:a]aresample=44100,volume=1.25,adelay=2200|2200[shock];"
        "[ring][hb][boot][shock]amix=inputs=4:duration=longest:normalize=0,"
        "atrim=0:5.2,afade=t=out:st=4.4:d=0.8,alimiter=limit=0.95[out]"
    )

    cmd = [
        str(ffmpeg),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i", str(heartbeat),
        "-i", str(bootup),
        "-i", str(discharge),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-ac", "2",
        "-ar", "44100",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg mix failed: {res.stderr}")
    return out_wav


if __name__ == "__main__":
    out = build_transition_wav(ROOT_DIR)
    print(f"Built transition audio: {out} ({out.stat().st_size} bytes)")
