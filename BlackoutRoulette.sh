#!/usr/bin/env bash
# Blackout Roulette launcher for Linux (Steam + Proton).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

if [ "$(id -u)" = "0" ]; then
    cat >&2 <<'ROOTMSG'
[Blackout Roulette] Do not run the launcher as root (via sudo) — it cannot work that way.
  Wine/Proton refuses to use a prefix owned by another user, so Game 1 fails with:
    wine: '<prefix>' is not owned by you
  Also every generated file (.venv, config.json, mods/*.pck, assets/*) is left owned by root.
  Start it as your desktop user instead: ./BlackoutRoulette.sh
  If files were already created as root, fix the owner once:
    sudo chown -R "$(id -un):$(id -gn)" <mod folder>
ROOTMSG
    exit 1
fi

find_python() {
    for candidate in python3 python; do
        command -v "$candidate" >/dev/null 2>&1 || continue
        if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

deps_ok() {
    "$1" -c 'import PyQt6, PIL, imageio_ffmpeg' >/dev/null 2>&1
}

if [ -x "$PWD/.venv/bin/python" ] && deps_ok "$PWD/.venv/bin/python"; then
    PY="$PWD/.venv/bin/python"
else
    PY="$(find_python)" || {
        echo "[Blackout Roulette] Python 3.10+ not found. Install it with your package manager." >&2
        exit 1
    }
fi

if ! deps_ok "$PY"; then
    echo "[Blackout Roulette] Installing required Python packages..."
    if "$PY" -m venv .venv >/dev/null 2>&1 && [ -x ".venv/bin/python" ]; then
        PY="$PWD/.venv/bin/python"
        "$PY" -m pip install --upgrade pip >/dev/null 2>&1 || true
        "$PY" -m pip install -r requirements.txt || {
            echo "[Blackout Roulette] Failed to install dependencies into .venv." >&2
            exit 1
        }
    else
        "$PY" -m pip install --user -r requirements.txt || "$PY" -m pip install -r requirements.txt || {
            echo "[Blackout Roulette] Failed to install dependencies." >&2
            echo "Hint: install python3-pyqt6, python3-pillow and python3-imageio-ffmpeg from your distro." >&2
            exit 1
        }
    fi
fi

if [ -r /proc/sys/kernel/yama/ptrace_scope ]; then
    scope="$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo 0)"
    if [ "$scope" != "0" ]; then
        echo "[Blackout Roulette] NOTE: kernel.yama.ptrace_scope=$scope."
        echo "  The launcher registers itself as a child subreaper, so the game it starts stays in"
        echo "  its process tree and memory reading works without root. Loosening the policy is only"
        echo "  needed for --attach to a game launched by Steam:"
        echo "    sudo sysctl kernel.yama.ptrace_scope=0   # until reboot"
        echo "  Do not start this launcher with sudo -E: Wine/Proton cannot use your prefix as root."
        echo
    fi
fi

if [ "$#" -eq 0 ]; then
    exec "$PY" src/gui_launcher.py
else
    exec "$PY" src/launcher.py "$@"
fi
