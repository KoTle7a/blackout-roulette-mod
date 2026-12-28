"""Build redistributable archives from a clean staging area, even on a gaming PC."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "BlackoutRoulette"
VERSION = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))["version"]
ART = ("assets/launcher.png", "assets/launcher.ico")
DATA = (*ART, "config.example.json")
SOURCES = (
    "src/gui_launcher.py", "src/launcher_style.py", "src/mod_config.py", "src/launcher.py",
    "src/path_resolver.py", "src/platform_compat.py", "src/overlay.py", "src/screen_watch.py",
    "src/ue5_listener.py", "src/ue5_memory.py", "src/buckshot_patch/__init__.py",
    "src/buckshot_patch/patch_rules.py", "tools/pck_patcher.py", "tools/save_manager.py",
    "tools/build_transition_audio.py", "tools/extract_buckshot_assets.py", "tools/extract_fam_sprites.py",
)
PORTABLE = (
    *DATA, *SOURCES, "BlackoutRoulette.bat", "BlackoutRoulette.sh", "requirements.txt",
    "LICENSE", "README.md", "SECURITY.md", "tools/env_check.py", "assets/fam_voice/README.txt",
)


def check_member(name: str) -> None:
    """Reject generated content and user data before writing anything to the ZIP."""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Bad archive path: {name}")
    parts = {part.lower() for part in path.parts}
    if parts & {"mods", "saves_backup", "fam_dealer", "sfx", "reference", "config.json", ".git"}:
        raise ValueError(f"Private or generated path: {name}")
    if path.suffix.lower() in {
        ".pck", ".pak", ".ucas", ".utoc", ".sav", ".shell", ".gd", ".tscn", ".mp4",
        ".wav", ".ogg", ".mp3", ".log", ".bak", ".tmp", ".webp", ".jpeg", ".jpg",
    } or (path.suffix.lower() == ".png" and path.name != "launcher.png"):
        raise ValueError(f"Unexpected game data: {name}")
    if path.suffix.lower() == ".exe" and path.name != f"{PACKAGE}.exe" and not path.name.startswith("ffmpeg-"):
        raise ValueError(f"Unexpected executable: {name}")


def pack(folder: Path, edition: str) -> Path:
    out = ROOT / "dist" / f"{PACKAGE}-{VERSION}-{edition}.zip"
    out.parent.mkdir(exist_ok=True)
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        archive = Path(temp) / out.name
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for path in files:
                name = path.relative_to(folder).as_posix()
                check_member(name)
                if path.is_symlink():
                    raise ValueError(f"Unexpected link: {name}")
                member = f"{PACKAGE}/{name}"
                if name.endswith(".sh"):
                    info = zipfile.ZipInfo(member)
                    info.create_system = 3
                    info.external_attr = 0o100755 << 16
                    z.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
                else:
                    z.write(path, member)
        with zipfile.ZipFile(archive) as z:
            if bad := z.testzip():
                raise RuntimeError(f"Bad ZIP member: {bad}")
        archive.replace(out)
    print(f"{out.name} ({len(files)} files, {out.stat().st_size:,} bytes)")
    return out


def build_windows(work: Path, source: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("Run the Windows build on Windows")
    # Never point the bundler at the installed games or the live assets tree.
    command = [
        sys.executable, "-m", "PyInstaller", "--windowed", "--onedir", "--noupx",
        "--name", PACKAGE, "--icon", str(source / ART[1]),
        "--paths", str(source / "src"), "--paths", str(source / "tools"),
        "--exclude-module", "tkinter", "--exclude-module", "numpy",
        "--exclude-module", "PyQt6.QtMultimedia", "--exclude-module", "pytest",
        "--log-level", "WARN",
    ]
    for item in DATA:
        command.extend(["--add-data", f"{source / item}{os.pathsep}{Path(item).parent}"])
    subprocess.run([*command, str(source / "src/gui_launcher.py")], cwd=work, check=True)
    folder = work / "dist" / PACKAGE
    licenses = folder / "_internal" / "licenses"
    licenses.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "LICENSE", licenses / "BlackoutRoulette.txt")
    for name in ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "Pillow", "imageio-ffmpeg"):
        package = distribution(name)
        for item in package.files or ():
            if item.name.upper() in ("LICENSE", "LICENSE.TXT"):
                shutil.copyfile(item.locate(), licenses / f"{name}.txt")
                break
    if not any(folder.rglob("ffmpeg-*.exe")):
        raise RuntimeError("Missing bundled FFmpeg")
    pack(folder, "Windows-x64")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="Also bundle the launcher and Python runtime")
    args = parser.parse_args()
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build) as temp:
        work = Path(temp)
        source = work / "source"
        for item in PORTABLE:
            check_member(item)
            dest = source / item
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / item, dest)
        pack(source, "Python")
        if args.windows:
            build_windows(work, source)


if __name__ == "__main__":
    main()
