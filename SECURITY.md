# Security & Antivirus Note

## Why This Mod Uses Windows Memory & Process APIs

Blackout Roulette reads game state from **Drunken Goddess Reflux** (`PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe`) using standard Windows APIs:

- `OpenProcess` (`PROCESS_VM_READ | PROCESS_QUERY_INFORMATION`) and `ReadProcessMemory` — read-only inspection of alcohol / blackout state without patching Game 1 binaries.
- `NtSuspendProcess` / `NtResumeProcess` — freezes Game 1 while you play the Buckshot Roulette table and unfreezes it when you return.

Because these APIs are also used by debuggers and cheats, Windows Defender or third-party antivirus software may flag compiled executables. Distributing and running from readable Python source code (`.py`) lets anyone audit every line before running.

## Reporting a Vulnerability

If you discover a security issue in the launcher or patching scripts, please open a private security advisory on GitHub rather than a public issue.
