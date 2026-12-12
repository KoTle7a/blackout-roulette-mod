# Changelog

All notable changes to **Blackout Roulette** will be documented in this file.

## [0.0.3] - 2026-12-12

### Added / Fixed
- Experimental **Linux (Steam + Proton)** support contributed by [@ArThirtyFour](https://github.com/ArThirtyFour) in [#1](https://github.com/KoTle7a/blackout-roulette-mod/pull/1):
  - New `BlackoutRoulette.sh` launcher script and `src/platform_compat.py` cross-platform abstraction layer.
  - Linux `/proc/<pid>/mem` & `/proc/<pid>/maps` UE5 reader, `SIGSTOP`/`SIGCONT` process freezing, Proton prefix / save discovery, and native `Buckshot Roulette.x86_64` launch support.
  - X11 / Wayland (`grim` / `spectacle`) screen-brightness watching, `xdotool`/`wmctrl` window management, and `paplay`/`pw-play`/`aplay` audio fallback.
- Made `PyQt6.QtMultimedia` optional in `src/overlay.py` so headless/minimal Linux setups fall back to system audio players instead of failing on missing `libva-drm.so.2`.
- Added `ubuntu-latest` alongside `windows-latest` in `.github/workflows/ci.yml` and fixed Windows compatibility across the new Linux unit tests.

## [0.0.2] - 2026-12-12

### Added / Fixed
- Pure-Python PE64 `.text` signature scanner in `src/ue5_memory.py` (`discover_ue5_rvas_from_pe_bytes`, `scan_memory_for_ue5_rvas`) to automatically locate `GUObjectArray` and `FNamePool` across *Drunken Goddess Reflux* game updates (such as Steam Ver.1.0.1) without hardcoded RVAs.
- Dynamic `UClass` resolution (`discover_uclasses`, `resolve_required_classes`) resolving all `BCS_*` classes by `FName` directly from `GUObjectArray`, eliminating fragile static class RVAs.
- Fast-fail `WinError 5` (`Access Denied`) and clear attach error diagnostics in `src/ue5_listener.py` and `src/launcher.py` instead of waiting 60 seconds silently.
- Expanded Game 1 folder auto-detection in `src/path_resolver.py` (including `"PUKEY GODDESS SHOT"` and 1-level subdirectory probing).
- Added 4 unit tests covering PE64 signature scanning, shifted dynamic `UClass` resolution, fast-fail `WinError 5`, and folder auto-detection.

## [0.0.1] - 2026-12-11

### Added
- PyQt6 GUI launcher (`src/gui_launcher.py`, `BlackoutRoulette.bat`) with RU/EN interface, automatic Steam library path detection, table nickname, and 1-round / 3-round match modes.
- Non-invasive UE 5.8 memory listener (`src/ue5_memory.py`, `src/ue5_listener.py`) with two-phase black-screen confirmation (`src/screen_watch.py`) and draw/victory suppression.
- Seamless DPI-aware TopMost fullscreen transition overlay (`src/overlay.py`) with locally mixed defibrillator audio (`tools/build_transition_audio.py`).
- Zero-copyright runtime Godot 4.1.1 `.pck` patcher (`tools/pck_patcher.py`, `src/buckshot_patch/patch_rules.py`) and Famm (Femme Soule) Dealer replacement with 9 reactive states, white gloves, and 17-language dialogue.
- Pre-bust save backup and win-restore loop (`tools/save_manager.py`).
- Unit test suite (`tests/test_blackout_roulette.py`) and GitHub Actions CI workflow.
