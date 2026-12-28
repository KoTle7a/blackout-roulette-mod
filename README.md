# Blackout Roulette

![Version](https://img.shields.io/badge/version-1.0.0-crimson)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20%7C%20Linux%20(Proton)-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![License](https://img.shields.io/badge/license-MIT-green)

A fan-made crossover mod that seamlessly connects **Drunken Goddess Reflux** (`PUKEY GODDESS SHOT TRICK`, UE 5.8) and **Buckshot Roulette** (Godot 4.1.1).

Pass out from drinking in *Drunken Goddess Reflux* → wake up at the table in *Buckshot Roulette* facing **Famm (Femme Soule)** instead of the Dealer. Win the selected match to restore your pre-bust save and return to the bar. If you lose, the mod resumes the first game at the moment of defeat.

> **Disclaimer:** Unofficial fan-made mod, not affiliated with the developers or publishers of either game. This repository contains **zero copyrighted game code or assets** — all script patches (`src/buckshot_patch/patch_rules.py`), Famm spritesheets, and transition audio are applied/generated locally on your PC from your own legally installed copies of both games on first launch.

<img width="640" height="360" alt="blackout_crossover_github_under10mb" src="https://github.com/user-attachments/assets/edc8e04b-03ef-4e9a-9319-61702d3acf32" />

## Быстрый запуск на Windows

1. Установите обе игры в Steam. Закройте Buckshot Roulette и оставьте Steam запущенным.
2. Распакуйте **BlackoutRoulette-1.0.0-Windows-x64.zip** целиком в папку с правом записи. Сохраните папку `_internal` рядом с `BlackoutRoulette.exe`.
3. Откройте **BlackoutRoulette.exe**. Если игра не найдена, нажмите **Указать игру** и выберите её исполняемый файл.
4. Введите имя до шести символов, выберите один или три раунда и нажмите **Играть**. Дождитесь окончания первой сборки.

Лаунчер сам создаст патч, анимации и звук из установленных копий игр. Python и FFmpeg уже входят в Windows-сборку. Понадобится место для локального патча размером около 740 МБ и временных файлов. После обновления игры откройте **Настройки → Пересобрать мод**.

При остановке мода матч за столом закрывается. Приостановленная первая игра продолжает работу. Чтобы передать мод другому игроку, отправьте исходный ZIP. После запуска распакованная папка содержит локальные данные игр и резервные копии.

## Features / Возможности

- **User-friendly GUI Launcher:** open `BlackoutRoulette.exe` on Windows or run `./BlackoutRoulette.sh` on Linux to auto-detect both games, customize your table name and match mode, and start playing.
- **Cross-platform orchestration:** Windows runs both games natively; Linux runs *Drunken Goddess Reflux* through **Proton** and uses the **native Linux build** of *Buckshot Roulette* when available.
- **Non-invasive UE5 memory listener:** detects player blackout (`bBusted` / alcohol overflow) without modifying *Drunken Goddess Reflux* binaries, suppresses draws/false triggers, and waits for the natural black-screen fade.
- **Zero-flicker crossover & return:** freezes *Drunken Goddess Reflux* (`NtSuspendProcess` on Windows, `SIGSTOP` on Linux), covers the active game display(s) with a DPI-aware fullscreen black overlay + defibrillator audio without blacking out unrelated monitors, and returns seamlessly without flashing the desktop.
- **Famm (Femme Soule) replaces the Dealer:**
  - 9 reactive animated states (`idle`, `greet`, `aim`, `drink`, `smug`, `hurt`, `nervous`, `cuffed`, `defeat`).
  - Atmospheric Godot 4.1.1 shader & dynamic table lighting (`fam_atmosphere`) preserving her warm rose-pink bar palette, grounding shadows, and fading smoothly into a dim silhouette when knocked back into the dark.
  - White gloves on 3D hands (items and shells keep original textures).
  - Replaces `DEALER` with `FAMM` (`ФАММ` in Russian) on the health monitor and target selector.
  - Non-repeating shuffle-bag dialogue lines across all **17 languages** supported by *Buckshot Roulette*, with a higher-pitched feminine dialogue voice.
- **Two-way outcome loop:**
  - **Lose in Buckshot Roulette:** unfreezes *Drunken Goddess Reflux* directly at the defeat moment.
  - **Win a 1- or 3-round match:** restores your pre-bust save backup and returns you to the bar.

## Tested Game Versions / Проверенные версии игр

- **Drunken Goddess Reflux (`PUKEY GODDESS SHOT TRICK`):** UE 5.8 (`++UE5+Release-5.8-CL-58902052`, Steam AppID `4150720`)
- **Buckshot Roulette:** `v2.2.0 hotfix 6` (Godot 4.1.1, Steam AppID `2835570`)
- **Linux:** Steam client + Proton 11.0, native `Buckshot Roulette.x86_64` build (tested on Wayland/XWayland)

## Requirements / Требования

### Windows
- **Windows 10 / 11 (64-bit)**
- The Windows x64 ZIP includes Python and FFmpeg. The optional Python ZIP requires **64-bit Python 3.10+** on PATH.
- Legally installed copies of **Drunken Goddess Reflux** and **Buckshot Roulette** (Steam)

### Linux
- **Linux x86_64** with Steam and **Proton 9.0+** (Proton 11.0 recommended)
- **Python 3.10+**, plus `python3-venv` if your distro splits it out
- PyQt6, Pillow and `imageio-ffmpeg` (the launcher script installs them into `.venv` if needed)
- Optional but recommended: `xdotool` (window focus/minimize) and `grim` (screen-brightness watching on Wayland)
- Legally installed copies of both games (Steam). *Buckshot Roulette* uses its native Linux build; *Drunken Goddess Reflux* runs through Proton.

> **Linux support is experimental.** The crossover logic is identical to Windows, but desktop integration (window focus, Wayland screen capture, `ptrace` permissions) depends on your distribution.

## Quick Start / Быстрый старт

1. Extract the entire release ZIP to a writable folder.
2. Install both games in Steam. Keep Steam running and close Buckshot Roulette.
3. On Windows, open **BlackoutRoulette.exe** and keep `_internal` beside it. In the Python edition, run **BlackoutRoulette.bat** on Windows or **./BlackoutRoulette.sh** on Linux.
4. Set your name and select one or three rounds. Press **PLAY**. If discovery fails, use **Settings** to select each game executable.

The launcher builds the local pack, animations and sound from your installations. It keeps the original Buckshot Roulette save slots separate from the mod. **Stop mod** closes the mod's table and resumes a suspended first game. Share only the original release ZIP, since the used installation now includes local game files and backups.

### Linux: memory access (ptrace)

The mod reads Game 1's memory, which needs `ptrace` access. With the default restricted policy (`kernel.yama.ptrace_scope=1`) a process may only read memory of its own descendants. Proton detaches the game process from the launcher (it gets re-parented to `systemd --user`), so the launcher registers itself as a **child subreaper** (`PR_SET_CHILD_SUBREAPER` in `platform_compat.enable_child_subreaper()`): the detached game is adopted by the launcher again and stays readable — no `sudo` and no sysctl changes needed.

You only need to loosen the policy when you attach to a game that **Steam** started (`--attach`), or if you still hit `Access denied ... ptrace`:

```bash
# For the current session only (resets on reboot):
sudo sysctl kernel.yama.ptrace_scope=0
```

To make it permanent (single-user machine you trust):

```bash
echo 'kernel.yama.ptrace_scope = 0' | sudo tee /etc/sysctl.d/99-blackout-roulette.conf
sudo sysctl --system
```

> **Do not run the launcher itself with `sudo` / `sudo -E`.** Wine and Proton refuse to use a prefix owned by another user, so Game 1 fails with `wine: '.../compatdata/<appid>/pfx' is not owned by you`, and every generated file (`config.json`, `mods/*.pck`, `assets/*`) ends up owned by root. If that already happened, fix it once with `sudo chown -R "$USER:$USER" ~/blackout-roulette-mod` and start the launcher normally.

`--test-transition` does not need memory access and works without this step.

## CLI Commands / Команды консоли (Python)

```bat
:: Windows
py src\launcher.py --test-transition   :: Test overlay, audio, and Famm table without Game 1
py src\launcher.py --attach            :: Attach to an already-running Drunken Goddess Reflux
py src\launcher.py --monitor-only      :: Print live alcohol values without triggering transition
py src\launcher.py --rebuild-pck       :: Force rebuild mods/buckshot_blackout.pck
py src\launcher.py --rebuild-sprites   :: Force re-extract assets/fam_dealer spritesheets
py src\launcher.py --rebuild-only      :: Rebuild PCK/sprites/audio and exit
py src\launcher.py --no-loop           :: Exit after one Buckshot Roulette match
py tools\env_check.py                  :: Diagnose detected paths and installed packages
```

```bash
# Linux
./BlackoutRoulette.sh --test-transition
./BlackoutRoulette.sh --attach
./BlackoutRoulette.sh --monitor-only
./BlackoutRoulette.sh --rebuild-pck
./BlackoutRoulette.sh --rebuild-sprites
./BlackoutRoulette.sh --no-loop
python3 tools/env_check.py
```

## Linux Notes / Заметки по Linux

- **Proton:** the launcher starts *Drunken Goddess Reflux* directly through the newest Proton found in your Steam libraries (or `tools.proton_path` in `config.json`). It does not use `steam -applaunch`, so the game inherits the mod's environment.
- **Buckshot Roulette:** Steam ships a native `Buckshot Roulette.x86_64`; the launcher prefers it and passes the patched PCK with `--main-pack`. A Windows `.exe` in the config is automatically launched through Proton instead.
- **Saves:** Proton save folders are resolved inside `steamapps/compatdata/<appid>/pfx/drive_c/users/...`; Buckshot's native `user://` data lives in `~/.local/share/godot/app_userdata/Buckshot Roulette`.
- **Screen brightness watcher:** X11 uses Pillow directly. On Wayland install `grim` (or `spectacle`) for the black-screen wait; without it the transition still fires from the memory signal, just without waiting for the in-game fade.
- **Window focus:** `xdotool` or `wmctrl` is used when available. On pure Wayland without XWayland the overlay still covers the screen, but the game window cannot be enumerated.

## Troubleshooting / Решение проблем

- **Antivirus / Windows Defender warning:** The mod reads *Drunken Goddess Reflux* memory (`ReadProcessMemory`) and suspends/resumes its process (`NtSuspendProcess`). See [`SECURITY.md`](SECURITY.md) for details.
- **Linux: "Access denied ... ptrace"**: only needed for `--attach`; see *Linux: memory access (ptrace)* above.
- **Linux: `wine: '.../pfx' is not owned by you`**: the launcher was started with `sudo`. Run it as your desktop user (`./BlackoutRoulette.sh`); Proton cannot use a prefix owned by another account.
- **Linux: `Proton was not found`**: install/update Proton in Steam (`Steam → Settings → Compatibility`), or set `tools.proton_path` to `.../steamapps/common/Proton 11.0/proton`.
- **Cannot read Game 1 memory on Windows:** If *Drunken Goddess Reflux* is running as Administrator, launch `BlackoutRoulette.bat` as Administrator too.
- **Buckshot Roulette updated on Steam:** Choose **Settings → Rebuild mod** or run `--rebuild-only` from the Python edition.
