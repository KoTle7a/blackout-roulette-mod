#!/usr/bin/env bash
# Blackout Roulette launcher for Linux (Steam + Proton).
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1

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

if [ "$(id -u)" != "0" ] && [ -r /proc/sys/kernel/yama/ptrace_scope ]; then
    scope="$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo 0)"
    if [ "$scope" != "0" ]; then
        echo "[Blackout Roulette] NOTE: kernel.yama.ptrace_scope=$scope blocks reading the Proton game's memory."
        echo "  Run once per session: sudo sysctl kernel.yama.ptrace_scope=0"
        echo "  Or start this launcher with sudo -E (same idea as 'Run as Administrator' on Windows)."
        echo
    fi
fi

if [ "$#" -eq 0 ]; then
    exec "$PY" src/gui_launcher.py
else
    exec "$PY" src/launcher.py "$@"
fi
