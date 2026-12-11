# Changelog

All notable changes to **Blackout Roulette** will be documented in this file.

## [0.0.1] - 2026-12-11

### Added
- PyQt6 GUI launcher (`src/gui_launcher.py`, `BlackoutRoulette.bat`) with RU/EN interface, automatic Steam library path detection, table nickname, and 1-round / 3-round match modes.
- Non-invasive UE 5.8 memory listener (`src/ue5_memory.py`, `src/ue5_listener.py`) with two-phase black-screen confirmation (`src/screen_watch.py`) and draw/victory suppression.
- Seamless DPI-aware TopMost fullscreen transition overlay (`src/overlay.py`) with locally mixed defibrillator audio (`tools/build_transition_audio.py`).
- Zero-copyright runtime Godot 4.1.1 `.pck` patcher (`tools/pck_patcher.py`, `src/buckshot_patch/patch_rules.py`) and Famm (Femme Soule) Dealer replacement with 9 reactive states, white gloves, and 17-language dialogue.
- Pre-bust save backup and win-restore loop (`tools/save_manager.py`).
- Unit test suite (`tests/test_blackout_roulette.py`) and GitHub Actions CI workflow.
