# Blackout Roulette

![Version](https://img.shields.io/badge/version-0.0.1-crimson)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![License](https://img.shields.io/badge/license-MIT-green)

A fan-made crossover mod that seamlessly connects **Drunken Goddess Reflux** (`PUKEY GODDESS SHOT TRICK`, UE 5.8) and **Buckshot Roulette** (Godot 4.1.1).

Pass out from drinking in *Drunken Goddess Reflux* → wake up at the table in *Buckshot Roulette* facing **Famm (Femme Soule)** instead of the Dealer. Win all 3 rounds to restore your pre-bust save and return to the bar; lose and wake back up right at your defeat moment in the first game.

> **Disclaimer:** Unofficial fan-made mod, not affiliated with the developers or publishers of either game. This repository contains **zero copyrighted game code or assets** — all script patches (`src/buckshot_patch/patch_rules.py`), Famm spritesheets, and transition audio are applied/generated locally on your PC from your own legally installed copies of both games on first launch.

## Features / Возможности

- **User-friendly GUI Launcher:** double-click `BlackoutRoulette.bat` to auto-detect both games, customize your table name and match mode, and start playing.
- **Non-invasive UE5 memory listener:** detects player blackout (`bBusted` / alcohol overflow) without modifying *Drunken Goddess Reflux* binaries, suppresses draws/false triggers, and waits for the natural black-screen fade.
- **Zero-flicker crossover & return:** freezes *Drunken Goddess Reflux* (`NtSuspendProcess`), covers the screen with a DPI-aware fullscreen black overlay + defibrillator audio, and returns seamlessly without flashing the desktop.
- **Famm (Femme Soule) replaces the Dealer:**
  - 9 reactive animated states (`idle`, `greet`, `aim`, `drink`, `smug`, `hurt`, `nervous`, `cuffed`, `defeat`).
  - White gloves on 3D hands (items and shells keep original textures).
  - Replaces `DEALER` with `FAMM` (`ФАММ` in Russian) on the health monitor and target selector.
  - Non-repeating shuffle-bag dialogue lines across all **17 languages** supported by *Buckshot Roulette*, with a higher-pitched feminine dialogue voice.
- **Two-way outcome loop:**
  - **Lose in Buckshot Roulette:** unfreezes *Drunken Goddess Reflux* directly at the defeat moment.
  - **Win all 3 rounds:** restores your pre-bust save backup and returns you to the bar.

## Tested Game Versions / Проверенные версии игр

- **Drunken Goddess Reflux (`PUKEY GODDESS SHOT TRICK`):** UE 5.8 (`++UE5+Release-5.8-CL-58902052`, Steam AppID `4150720`)
- **Buckshot Roulette:** `v2.2.0 hotfix 6` (Godot 4.1.1, Steam AppID `2835570`)

## Requirements / Требования

- **Windows 10 / 11 (64-bit)**
- **Python 3.10+** (check *Add Python to PATH* during install)
- Legally installed copies of **Drunken Goddess Reflux** and **Buckshot Roulette** (Steam)

## Quick Start / Быстрый старт

1. Download the latest release zip from [**Releases**](https://github.com/KoTle7a/blackout-roulette-mod/releases) (or clone [this repository](https://github.com/KoTle7a/blackout-roulette-mod)) and extract it to any folder (e.g. `C:\Games\BlackoutRoulette`).
2. Make sure **Steam** is running.
3. Double-click **`BlackoutRoulette.bat`** to open the launcher and press **ИГРАТЬ / PLAY**.

On first run, the launcher will automatically:
1. Install Python dependencies (`PyQt6`, `Pillow`, `imageio-ffmpeg`).
2. Create `config.json` from `config.example.json` and auto-detect both games via Steam libraries / common folders (or let you pick them with *Browse...*).
3. Build `mods/buckshot_blackout.pck`, extract Famm spritesheets into `assets/fam_dealer/`, and mix `assets/transition.wav` locally from your installed games.

## CLI Commands / Команды консоли

```bat
py src\launcher.py --test-transition   :: Test overlay, audio, and Famm table without Game 1
py src\launcher.py --attach            :: Attach to an already-running Drunken Goddess Reflux
py src\launcher.py --monitor-only      :: Print live alcohol values without triggering transition
py src\launcher.py --rebuild-pck       :: Force rebuild mods/buckshot_blackout.pck
py src\launcher.py --rebuild-sprites   :: Force re-extract assets/fam_dealer spritesheets
py src\launcher.py --no-loop           :: Exit after one Buckshot Roulette match
py tools\env_check.py                  :: Diagnose detected paths and installed packages
```

## Troubleshooting / Решение проблем

- **Antivirus / Windows Defender warning:** The mod reads *Drunken Goddess Reflux* memory (`ReadProcessMemory`) and suspends/resumes its process (`NtSuspendProcess`). See [`SECURITY.md`](SECURITY.md) for details.
- **Cannot read Game 1 memory:** If *Drunken Goddess Reflux* is running as Administrator, launch `BlackoutRoulette.bat` as Administrator too.
- **Buckshot Roulette updated on Steam:** Click **Пересобрать патч** in the launcher (or run `py src\launcher.py --rebuild-pck`).
- **Optional custom voice clips:** Drop `.wav` or `.mp3` clips into `assets\fam_voice\` (see `assets\fam_voice\README.txt`).
