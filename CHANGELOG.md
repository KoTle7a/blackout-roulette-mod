# Changelog

All notable changes to **Blackout Roulette** will be documented in this file.

## [1.0.0] - 2026-12-28

- Added a standalone Windows launcher and a small Python edition. Both archives build game-specific data locally on first use.
- Simplified the home screen to name, match length and a single start or stop action. Settings include language, game locations, dialogue, gloves, repeat play, transition testing and rebuilding.
- Separated the mod's Buckshot progress, unlocks and statistics from the original slots. The first game receives its language through a launch argument.
- Added verified save snapshots, rollback across save locations and clean cancellation during a crossover.
- Added pack directory checks, sprite and audio validation, and support for repairing incomplete builds.
- Hardened Linux Proton memory access (`PR_SET_CHILD_SUBREAPER`, non-root launcher guard, and canonical address bounds checks contributed by [@ArThirtyFour](https://github.com/ArThirtyFour) in [#2](https://github.com/KoTle7a/blackout-roulette-mod/pull/2)).

## [0.0.4] - 2026-12-13

### Visual Improvements
- Atmospheric Godot 4.1.1 Spatial `ShaderMaterial` + dynamic table `OmniLight3D` (`BlackoutFamLight`) for Famm in `src/buckshot_patch/patch_rules.py` (`_create_fam_atmosphere_material`), replacing flat unshaded `modulate` rendering:
  - Compensates *Buckshot Roulette*'s heavy `WorldEnvironment` desaturation (`adjustment_saturation = 0.26`) and 7-level posterization so Famm preserves her warm rose-pink bar contrast and uniform brightness across all 9 states without washed-out highlights or dark disparities between animations.
  - Supports 4×4 spritesheet frame-local coordinates via `fract(UV * vec2(4.0, 4.0))`, correct billboard normals (`MODELVIEW_NORMAL_MATRIX`), chroma-key halo cleanup, subtle edge vignette, and bottom table shadow grounding.
  - Keeps `BlackoutFamLight` anchored at the table (`DealerIntelligence` node) and smoothly attenuates `depth_dim` down to a subtle distant silhouette (`0.28`) when Famm flies back into the dark (`dealer fly away`) and brightens back up on `dealer return to table`.
- Added `"fam_atmosphere": true` in `config.example.json`, `BLACKOUT_FAM_ATMOSPHERE` (plus optional `fam_brightness` / `fam_saturation` -> `BLACKOUT_FAM_BRIGHTNESS` / `BLACKOUT_FAM_SATURATION` tuning overrides) in `src/launcher.py`.

### Transition, Multi-Monitor & Stability Fixes
- Fixed multi-monitor / mixed-DPI blackout overlay in `src/overlay.py` and `src/platform_compat.py` (`_BlackoutOverlayController`, `resolve_target_screens`, `get_window_monitor_rect`, `raise_topmost_fullscreen_window`):
  - Uses dedicated per-display fullscreen TopMost windows so Windows taskbar and desktop edges never peek through on mixed-DPI setups.
  - Targets only the monitor(s) where *Drunken Goddess Reflux* was running and/or where *Buckshot Roulette* launches, leaving unrelated secondary monitors untouched.
- Improved UE5 blackout transition reliability and responsiveness in `src/ue5_listener.py` and `src/screen_watch.py`:
  - Probes the actual *Drunken Goddess Reflux* window region via `get_window_rect` (multi-monitor & windowed safe) with a prompt memory-signal fallback when screen capture is blocked.
  - Prevents false `"player recovered"` cancellations after `min_post_bust_delay_s` (proceeding cleanly on `"post-bust state reset"`) and ignores stale pre-existing defeated bartender components awaiting UE5 GC.
  - Reuses the `UE5ProcessReader` session in `_auto_continue_game1_worker` when returning after a win (`src/launcher.py`).
- Improved launcher/tooling safety: Windows `Python 3.10+` & batch `errorlevel` check (`BlackoutRoulette.bat`), local `.venv` detection (`BlackoutRoulette.sh`), `PLAYER` table-name default (`config.example.json`, `src/gui_launcher.py`), `--rebuild-only` rebuild button (`src/gui_launcher.py`, `src/launcher.py`), `launch_args` / mtime-aware `.pck` rebuild checks (`src/launcher.py`), atomic `.pck` writes (`tools/pck_patcher.py`), and rollback-safe save syncing (`tools/save_manager.py`).
- Added unit tests for atmosphere shader, `launch_args`, WAV bit-depth guard, save rollback safety, multi-monitor overlay targeting, window-region probing, and UE5 bust stability in `tests/test_blackout_roulette.py`.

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
