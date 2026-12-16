"""Pre-flight environment checker for the BlackoutRoulette crossover mod workspace."""

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def check_module(name: str) -> str:
    try:
        importlib.import_module(name)
        return "OK"
    except Exception as exc:
        return f"MISSING/ERR ({exc})"


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    src_dir = str(root / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    from path_resolver import find_proton_path, resolve_runtime_paths

    cfg_path = root / "config.json"
    if not cfg_path.is_file():
        cfg_path = root / "config.example.json"
    cfg = resolve_runtime_paths(json.loads(cfg_path.read_text(encoding="utf-8")), root)

    print("=== BlackoutRoulette Environment Check ===")
    print(f"Workspace: {root}")
    print(f"Platform: {sys.platform}")
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")

    p1 = cfg["games"]["drunken_goddess_reflux"]
    p2 = cfg["games"]["buckshot_roulette"]

    print("\n[Game 1: Drunken Goddess Reflux]")
    for key in ("launcher_exe", "shipping_exe", "local_appdata_saved", "usna_appdata"):
        p = Path(p1[key])
        print(f"  {key}: {'OK' if p.exists() else 'MISSING'} -> {p}")

    print("\n[Game 2: Buckshot Roulette]")
    for key in ("exe_path", "user_data_dir"):
        p = Path(p2[key])
        print(f"  {key}: {'OK' if p.exists() else 'NOT YET CREATED (never launched)' if key == 'user_data_dir' else 'MISSING'} -> {p}")

    print("\n[Tools & Binaries]")
    ffmpeg_p = Path(cfg["tools"]["ffmpeg_exe"])
    print(f"  ffmpeg: {'OK' if ffmpeg_p.exists() else 'MISSING'} -> {ffmpeg_p}")
    if sys.platform.startswith("linux"):
        proton = find_proton_path(cfg)
        print(f"  proton: {'OK' if proton else 'MISSING'} -> {proton or 'install Proton in Steam'}")
        try:
            scope = Path("/proc/sys/kernel/yama/ptrace_scope").read_text().strip()
            if scope == "0":
                note = "(OK)"
            else:
                note = "(OK for games the launcher spawns; needed only for --attach)"
            print(f"  ptrace_scope: {scope} {note}")
        except OSError:
            print("  ptrace_scope: not exposed by this kernel")
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            print("  WARNING: running as root — Proton cannot use a prefix owned by another user, use your desktop user")
        for tool in ("xdotool", "wmctrl", "grim", "spectacle"):
            print(f"  {tool}: {shutil.which(tool) or 'NOT IN PATH'}")
    for cmd in ("dotnet", "git", "godot", "gdre_tools"):
        print(f"  {cmd}: {shutil.which(cmd) or 'NOT IN PATH'}")

    try:
        dotnet_ver = subprocess.check_output(["dotnet", "--list-sdks"], text=True, stderr=subprocess.STDOUT).strip()
        print("  dotnet SDKs:", "; ".join(dotnet_ver.splitlines()))
    except Exception as exc:
        print(f"  dotnet SDKs: ERR ({exc})")

    print("\n[Python Packages]")
    for mod in ("PyQt6", "PyQt6.QtMultimedia", "tkinter", "winsound", "ctypes", "pefile", "PIL", "imageio_ffmpeg", "psutil", "pymem", "win32api", "pygame", "PySide6.QtCore"):
        print(f"  {mod:20s}: {check_module(mod)}")

    print("\n[Extracted Workspace Assets]")
    sfx_dir = root / "assets" / "sfx"
    ref_scripts = root / "reference" / "buckshot_scripts"
    ue5_ref = root / "reference" / "ue5_bacchus_symbols.txt"
    print(f"  assets/sfx files: {len(list(sfx_dir.glob('*.wav')))} wav, {len(list(sfx_dir.glob('*.ogg')))} ogg")
    print(f"  reference/buckshot_scripts: {len(list(ref_scripts.glob('*.gd')))} .gd files")
    print(f"  reference/ue5_bacchus_symbols.txt: {'OK' if ue5_ref.exists() else 'MISSING'}")


if __name__ == "__main__":
    main()
