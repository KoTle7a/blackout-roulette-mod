"""Pure-Python Windows x64 ReadProcessMemory reader for UE 5.8 (/Script/Bacchus)."""

import ctypes
import ctypes.wintypes as wt
import errno
import os
import re
import signal
import struct
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_TERMINATE = 0x0001
PROCESS_SUSPEND_RESUME = 0x0800
TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

RF_CLASS_DEFAULT_OBJECT = 0x00000010
RF_ARCHETYPE_OBJECT = 0x00000020
RF_FINISH_DESTROYED = 0x20000000
RF_BEGIN_DESTROYED = 0x40000000
NON_LIVE_OBJECT_FLAGS = (
    RF_CLASS_DEFAULT_OBJECT
    | RF_ARCHETYPE_OBJECT
    | RF_BEGIN_DESTROYED
    | RF_FINISH_DESTROYED
)

DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET = 0x40
MIN_USER_ADDRESS = 0x10000
MAX_USER_ADDRESS = 0x7FFFFFFFFFFF


def is_valid_user_address(addr: int, size: int = 1) -> bool:
    """Return True if [addr, addr + size) lies within canonical 64-bit user space."""
    if size < 0 or addr < MIN_USER_ADDRESS:
        return False
    if size == 0:
        return addr <= MAX_USER_ADDRESS
    return addr + size - 1 <= MAX_USER_ADDRESS

try:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
except Exception:
    kernel32 = None

try:
    ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
except Exception:
    ntdll = None


def linux_ptrace_hint() -> str:
    """Human-readable instructions for granting read access to Wine processes."""
    scope = ""
    try:
        scope = Path("/proc/sys/kernel/yama/ptrace_scope").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    scope_line = f"Current kernel.yama.ptrace_scope={scope}. " if scope else ""
    return (
        f"{scope_line}The launcher normally registers itself as a child subreaper so the game Proton "
        "detaches stays in its process tree and memory reading works with the default policy. If you "
        "see this error anyway (for example with --attach to a game that Steam launched), loosen the "
        "policy for the current session with: sudo sysctl kernel.yama.ptrace_scope=0 (permanent: "
        "'kernel.yama.ptrace_scope = 0' in /etc/sysctl.d/99-blackout-roulette.conf, then "
        "'sudo sysctl --system'). Only do this on a single-user machine you trust. Do not run the "
        "whole launcher as root: Wine/Proton refuses a prefix owned by another user."
    )


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("th32ModuleID", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("GlblcntUsage", wt.DWORD),
        ("ProccntUsage", wt.DWORD),
        ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
        ("modBaseSize", wt.DWORD),
        ("hModule", wt.HMODULE),
        ("szModule", wt.WCHAR * 256),
        ("szExePath", wt.WCHAR * 260),
    ]


if kernel32 is not None:
    kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
    kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wt.BOOL
    kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wt.BOOL
    kernel32.Module32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    kernel32.Module32FirstW.restype = wt.BOOL
    kernel32.Module32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    kernel32.Module32NextW.restype = wt.BOOL
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.ReadProcessMemory.argtypes = [
        wt.HANDLE,
        wt.LPCVOID,
        wt.LPVOID,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.ReadProcessMemory.restype = wt.BOOL
    kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    kernel32.TerminateProcess.restype = wt.BOOL
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.restype = wt.BOOL
    if hasattr(kernel32, "QueryFullProcessImageNameW"):
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wt.HANDLE,
            wt.DWORD,
            wt.LPWSTR,
            ctypes.POINTER(wt.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

if ntdll is not None:
    ntdll.NtSuspendProcess.argtypes = [wt.HANDLE]
    ntdll.NtSuspendProcess.restype = wt.LONG
    ntdll.NtResumeProcess.argtypes = [wt.HANDLE]
    ntdll.NtResumeProcess.restype = wt.LONG


# Verified static RVAs for PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe (++UE5+Release-5.8-CL-58902052)
RVA_GUOBJECTARRAY_OBJECTS = 0x8916980  # FUObjectItem** Objects; +0x08 = int32 NumElements
RVA_FNAMEPOOL = 0x8848980

RVA_STATIC_CLASS = {
    "BCS_DrinkerStatusComponent": 0x8AF7458,
    "BCS_Drinker_Player": 0x8AF7C20,
    "BCS_Drinker_Bartender": 0x8AF7A88,
    "BCS_Drinker": 0x8AF7608,
    "BCS_ChobiDeathCallSubsystem": 0x8AF7560,
    "BCS_DeathCallWidget": 0x8AF7968,
    "BCS_MainGameDirector": 0x8AF8B30,
    "BCS_MainGameSubsystem": 0x8AF8D40,
    "BCS_GamePhaseSubsystem": 0x8AF85A8,
    "BCS_ViewModel_MainGameDrinkerStatus": 0x8AFAB78,
    "BCS_ChobiCommand_ShowDeathCall": 0x8AF6460,
    "BCS_ChobiCommand_EndMainGame": 0x8AF5140,
}

# Verified FProperty offsets inside UBCS_DrinkerStatusComponent (++UE5+Release-5.8-CL-58902052)
OFF_DRINKER_BUSTED = 0x0120           # bool (bBusted)
OFF_ALCOHOL_SEALED_ON_CHEER = 0x0121  # bool (bFamDefeatSealedOnCheer)
OFF_ALCOHOL_CURRENT = 0x0124          # int32 (AlcoholCurrent)
OFF_ALCOHOL_PREVIOUS = 0x0128         # int32 (AlcoholPrevious)
OFF_ALCOHOL_MAX = 0x012C              # int32 (AlcoholMax)
OFF_ALCOHOL_PERCENT = 0x0130          # float (AlcoholCurrentPercent, [0.0..1.0])

DEFAULT_DRINKER_STATUS_OFFSETS: dict[str, int] = {
    "bBusted": OFF_DRINKER_BUSTED,
    "bFamDefeatSealedOnCheer": OFF_ALCOHOL_SEALED_ON_CHEER,
    "AlcoholCurrent": OFF_ALCOHOL_CURRENT,
    "AlcoholMax": OFF_ALCOHOL_MAX,
    "AlcoholCurrentPercent": OFF_ALCOHOL_PERCENT,
}


_WINE_LOADER_NAMES = frozenset(
    {
        "wine",
        "wine64",
        "wine-preloader",
        "wine64-preloader",
        "wine64-preloader.so",
    }
)


def _linux_comm_matches(comm: str, target: str) -> bool:
    """Match a kernel ``comm`` value against a possibly longer executable name."""
    if not comm:
        return False
    if comm == target:
        return True
    # Linux truncates comm to 15 characters (TASK_COMM_LEN - 1).
    return len(comm) == 15 and target.startswith(comm)


def _linux_find_pids_by_name(exe_name: str) -> list[int]:
    """Return PIDs of the actual target process (native binary or Wine-hosted game).

    A plain cmdline substring check is not safe here: Proton wrapper scripts and
    ``steam.exe`` relay processes also carry the game path in their arguments.
    Wine sets ``comm`` from the Windows image name, and the PE image itself is
    mapped at file offset 0 inside the real game process, so those two signals
    are used instead.
    """
    target = exe_name.lower()
    if not target:
        return []
    pids: list[int] = []
    own_pid = os.getpid()
    proc_root = Path("/proc")
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == own_pid:
            continue
        try:
            exe_base = Path(os.readlink(entry / "exe")).name.lower()
        except OSError:
            continue

        matched = exe_base == target
        if not matched:
            try:
                comm = (entry / "comm").read_text(encoding="utf-8", errors="ignore").strip().lower()
            except OSError:
                comm = ""
            matched = _linux_comm_matches(comm, target)

        if not matched and (exe_base in _WINE_LOADER_NAMES or "preloader" in exe_base):
            try:
                maps_text = (entry / "maps").read_text(encoding="utf-8", errors="ignore")
            except OSError:
                maps_text = ""
            matched = parse_linux_maps_module_base(maps_text, target) is not None

        if matched:
            pids.append(pid)
    return pids


def find_pids_by_name(exe_name: str) -> list[int]:
    """Return PIDs matching exe_name (case-insensitive)."""
    if kernel32 is None:
        if IS_LINUX:
            return _linux_find_pids_by_name(exe_name)
        return []
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return []
    pids: list[int] = []
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
            target = exe_name.lower()
            while True:
                if pe.szExeFile.lower() == target:
                    pids.append(int(pe.th32ProcessID))
                if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                    break
    finally:
        kernel32.CloseHandle(snap)
    return pids


def parse_linux_maps_path_for_base(maps_text: str, base: int) -> Path | None:
    """Return the file mapped at ``base`` with offset 0, or None."""
    for line in maps_text.splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) < 6:
            continue
        try:
            start = int(parts[0].split("-", 1)[0], 16)
            offset = int(parts[2], 16)
        except (ValueError, IndexError):
            continue
        if start != base or offset != 0:
            continue
        path = parts[5].strip()
        if path.endswith(" (deleted)"):
            path = path[: -len(" (deleted)")]
        if path.startswith("/"):
            return Path(path)
    return None


def parse_linux_maps_module_base(maps_text: str, module_name: str) -> int | None:
    """Return the image base of a module from /proc/<pid>/maps text, or None.

    Wine may map the same PE file at several places (a relay process can map the
    headers as data), so a plain "first offset 0" rule is not reliable. A real
    Win64 image has an executable section mapping at ``base + 0x1000``; a relay
    that only parsed the headers does not. Pick the offset-0 mapping with that
    continuation, preferring the most contiguous file-backed mappings.
    """
    target = module_name.lower()
    all_entries: list[tuple[int, int, str, int]] = []  # (start, end, perms, offset)
    module_entries: list[tuple[int, int, int]] = []  # (start, end, offset)
    for line in maps_text.splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) < 5:
            continue
        try:
            start_s, end_s = parts[0].split("-", 1)
            start = int(start_s, 16)
            end = int(end_s, 16)
            offset = int(parts[2], 16)
        except (ValueError, IndexError):
            continue
        perms = parts[1]
        all_entries.append((start, end, perms, offset))
        if len(parts) < 6:
            continue
        path = parts[5].strip()
        if path.endswith(" (deleted)"):
            path = path[: -len(" (deleted)")]
        basename = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if basename == target:
            module_entries.append((start, end, offset))

    candidates = [entry for entry in module_entries if entry[2] == 0]
    if target.endswith(".exe"):
        candidates = [
            entry
            for entry in candidates
            if any(start <= entry[0] + 0x1000 < end and "x" in perms for start, end, perms, _off in all_entries)
        ]
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0][0]

    def _score(entry: tuple[int, int, int]) -> tuple[int, int]:
        base = entry[0]
        contiguous = sum(1 for start, _end, offset in module_entries if start == base + offset)
        return (contiguous, base)

    return max(candidates, key=_score)[0]


def get_module_base_with_error(pid: int, module_name: str) -> tuple[int | None, int]:
    """Return (base_address, error_code) for module_name inside pid."""
    if kernel32 is None:
        if not IS_LINUX:
            return None, 0
        try:
            maps_text = Path(f"/proc/{pid}/maps").read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            return None, exc.errno or errno.ENOENT
        base = parse_linux_maps_module_base(maps_text, module_name)
        return (base, 0) if base else (None, errno.ENOENT)
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE_VALUE:
        return None, ctypes.get_last_error()
    try:
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(MODULEENTRY32W)
        if kernel32.Module32FirstW(snap, ctypes.byref(me)):
            target = module_name.lower()
            while True:
                if me.szModule.lower() == target:
                    base = ctypes.cast(me.modBaseAddr, ctypes.c_void_p).value if me.modBaseAddr else None
                    return base, 0
                if not kernel32.Module32NextW(snap, ctypes.byref(me)):
                    break
    finally:
        kernel32.CloseHandle(snap)
    return None, 0


def get_module_base(pid: int, module_name: str) -> int | None:
    """Return base address of module_name inside pid."""
    base, _ = get_module_base_with_error(pid, module_name)
    return base


# UE 5.8 x64 pattern for inlined FUObjectArray::IndexToObject (matches NumElements at +0x08 and Objects at +0x00)
_GUOBJECTARRAY_PRIMARY_RE = re.compile(
    rb"\x3b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<num>.{4})"
    rb"\x7d.\x8b.\x0f\xb7.\x48\xc1.\x10"
    rb"[\x48\x4c]\x8d.\x40"
    rb"[\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<obj>.{4})",
    re.DOTALL,
)
_GUOBJECTARRAY_FALLBACK_RE = re.compile(
    rb"(?:[\x41\x44\x48\x4c])?\x3b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<num>.{4})"
    rb"(?:\x7d.|\x73.|\x0f[\x83\x8d].{4}).{0,12}?"
    rb"[\x48\x49]\xc1.\x10.{0,8}?"
    rb"[\x48\x49\x4c\x4d]\x8d[\x04\x0c\x14\x1c\x24\x2c\x34\x3c][\x40\x49\x52\x5b\x64\x6d\x76\x7f]"
    rb"[\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<obj>.{4})",
    re.DOTALL,
)

# UE 5.8 x64 pattern for FNamePool::Get() magic-static singleton initialization
_FNAMEPOOL_PRIMARY_RE = re.compile(
    rb"\x74[\x07-\x12][\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<p1>.{4})"
    rb"\xeb[\x0c-\x24][\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<p2>.{4})\xe8",
    re.DOTALL,
)
_FNAMEPOOL_FALLBACK_RE = re.compile(
    rb"\x74[\x07-\x20].{0,8}?[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<p1>.{4})"
    rb"\xeb[\x0c-\x30].{0,8}?[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](?P<p2>.{4}).{0,6}?\xe8",
    re.DOTALL,
)


def parse_pe64_sections(pe_bytes: bytes) -> dict[str, tuple[int, int, int, int]]:
    """Parse PE64 section headers into {name: (virtual_addr, virtual_size, raw_offset, raw_size)}."""
    if len(pe_bytes) < 0x100 or pe_bytes[:2] != b"MZ":
        raise ValueError("Not a valid MZ/PE binary")
    e_lfanew = struct.unpack_from("<I", pe_bytes, 0x3C)[0]
    if e_lfanew + 24 > len(pe_bytes) or pe_bytes[e_lfanew : e_lfanew + 4] != b"PE\x00\x00":
        raise ValueError("Invalid PE header signature")
    num_sections = struct.unpack_from("<H", pe_bytes, e_lfanew + 6)[0]
    opt_size = struct.unpack_from("<H", pe_bytes, e_lfanew + 20)[0]
    sec_off = e_lfanew + 24 + opt_size
    if sec_off + num_sections * 40 > len(pe_bytes):
        raise ValueError("Truncated PE section headers")
    sections: dict[str, tuple[int, int, int, int]] = {}
    for i in range(num_sections):
        off = sec_off + i * 40
        name = pe_bytes[off : off + 8].rstrip(b"\x00").decode("ascii", "ignore")
        vsize, va, rsize, roff = struct.unpack_from("<IIII", pe_bytes, off + 8)
        sections[name] = (va, vsize, roff, rsize)
    return sections


def scan_text_for_ue5_rvas(
    t_bytes: bytes,
    t_va: int,
    d_start: int,
    d_end: int,
) -> tuple[list[int], list[int]]:
    """Scan x64 .text bytes for GUObjectArray.Objects and FNamePool RVAs ranked by consensus votes."""
    gu_votes: Counter[int] = Counter()
    for regex in (_GUOBJECTARRAY_PRIMARY_RE, _GUOBJECTARRAY_FALLBACK_RE):
        for m in regex.finditer(t_bytes):
            disp_num = struct.unpack("<i", m.group("num"))[0]
            disp_obj = struct.unpack("<i", m.group("obj"))[0]
            rva_num = t_va + m.end("num") + disp_num
            rva_obj = t_va + m.end("obj") + disp_obj
            if rva_num == rva_obj + 8 and d_start <= rva_obj < d_end:
                gu_votes[rva_obj] += 1
        if gu_votes:
            break

    fn_votes: Counter[int] = Counter()
    for regex in (_FNAMEPOOL_PRIMARY_RE, _FNAMEPOOL_FALLBACK_RE):
        for m in regex.finditer(t_bytes):
            d1 = struct.unpack("<i", m.group("p1"))[0]
            d2 = struct.unpack("<i", m.group("p2"))[0]
            r1 = t_va + m.end("p1") + d1
            r2 = t_va + m.end("p2") + d2
            if r1 == r2 and d_start <= r1 < d_end:
                fn_votes[r1] += 1
        if fn_votes:
            break

    return [rva for rva, _ in gu_votes.most_common()], [rva for rva, _ in fn_votes.most_common()]


def discover_ue5_rvas_from_pe_bytes(pe_bytes: bytes) -> tuple[list[int], list[int]]:
    """Extract ordered candidate RVAs for (GUObjectArray.Objects, FNamePool) from PE64 file bytes."""
    sections = parse_pe64_sections(pe_bytes)
    if ".text" not in sections or ".data" not in sections:
        return [], []
    t_va, _, t_raw, t_rsize = sections[".text"]
    d_va, d_vsize, _, _ = sections[".data"]
    t_bytes = pe_bytes[t_raw : t_raw + t_rsize]
    return scan_text_for_ue5_rvas(t_bytes, t_va, d_va, d_va + d_vsize)


def discover_ue5_rvas_from_exe(exe_path: Path) -> tuple[list[int], list[int]]:
    """Extract ordered candidate RVAs for (GUObjectArray.Objects, FNamePool) from a shipping .exe on disk."""
    return discover_ue5_rvas_from_pe_bytes(exe_path.read_bytes())


def _linux_signal_pids(pids: list[int], sig: int) -> list[int]:
    sent: list[int] = []
    for pid in pids:
        try:
            os.kill(pid, sig)
            sent.append(pid)
        except ProcessLookupError:
            continue
        except PermissionError:
            continue
    return sent


def terminate_pids(pids: list[int]) -> None:
    """Terminate processes cleanly (TerminateProcess on Windows, SIGTERM/SIGKILL on Linux)."""
    if kernel32 is None:
        if not IS_LINUX:
            return
        targets = list(dict.fromkeys(p for p in pids if p > 0))
        _linux_signal_pids(targets, signal.SIGTERM)
        deadline = time.monotonic() + 2.0
        remaining = list(targets)
        while remaining and time.monotonic() < deadline:
            remaining = [p for p in remaining if _linux_pid_alive(p)]
            if remaining:
                time.sleep(0.05)
        if remaining:
            _linux_signal_pids(remaining, signal.SIGKILL)
        return
    for pid in pids:
        h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if h:
            try:
                kernel32.TerminateProcess(h, 0)
            finally:
                kernel32.CloseHandle(h)


def _linux_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="ignore")
        rparen = stat.rfind(")")
        if rparen >= 0:
            fields = stat[rparen + 2 :].split()
            # Adopted subreaper children stay zombies ('Z') until reaped; treat them as dead.
            if fields and fields[0] in ("Z", "X", "x"):
                return False
    except OSError:
        pass
    return True


def linux_pid_start_time(pid: int) -> int:
    """Return the kernel start time of pid (clock ticks since boot) or -1."""
    if not IS_LINUX:
        return -1
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return -1
    # Field 2 (comm) may contain spaces and parentheses; split after the last ')'.
    rparen = stat.rfind(")")
    if rparen < 0:
        return -1
    fields = stat[rparen + 2 :].split()
    if len(fields) < 20:
        return -1
    try:
        return int(fields[19])  # starttime is field 22 overall (fields[19] here)
    except ValueError:
        return -1


def newest_pids_first(pids: list[int]) -> list[int]:
    """Order PIDs newest-first on Linux so a stale game instance is never preferred."""
    if not IS_LINUX or len(pids) < 2:
        return list(pids)
    return sorted(pids, key=linux_pid_start_time, reverse=True)


def suspend_pids(pids: list[int]) -> list[int]:
    """Freeze each target process (NtSuspendProcess on Windows, SIGSTOP on Linux)."""
    if kernel32 is None:
        if not IS_LINUX:
            return []
        return _linux_signal_pids(list(dict.fromkeys(pids)), signal.SIGSTOP)
    if ntdll is None:
        return []
    suspended: list[int] = []
    for pid in pids:
        h = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
        if h:
            try:
                if ntdll.NtSuspendProcess(h) == 0:
                    suspended.append(pid)
            finally:
                kernel32.CloseHandle(h)
    return suspended


def resume_pids(pids: list[int]) -> list[int]:
    """Thaw previously suspended processes (NtResumeProcess on Windows, SIGCONT on Linux)."""
    if kernel32 is None:
        if not IS_LINUX:
            return []
        return _linux_signal_pids(list(dict.fromkeys(pids)), signal.SIGCONT)
    if ntdll is None:
        return []
    resumed: list[int] = []
    for pid in pids:
        h = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
        if h:
            try:
                if ntdll.NtResumeProcess(h) == 0:
                    resumed.append(pid)
            finally:
                kernel32.CloseHandle(h)
    return resumed


@dataclass
class DrinkerStatusSnapshot:
    obj_addr: int
    outer_addr: int
    outer_class: int
    alcohol_current: int
    alcohol_max: int
    alcohol_percent: float
    busted: bool
    sealed_on_cheer: bool
    obj_name: str = ""
    class_name: str = ""
    outer_name: str = ""
    outer_class_name: str = ""
    trigger_reason: str = ""


class UE5ProcessReader:
    """Read live UObjects, FNames, and Bacchus gameplay state from PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe."""

    def __init__(self, pid: int, module_base: int) -> None:
        self.pid = pid
        self.base = module_base
        self._linux_fd: int | None = None
        if kernel32 is None:
            if not IS_LINUX:
                raise OSError("Process memory reading is only supported on Windows and Linux")
            mem_path = f"/proc/{pid}/mem"
            try:
                self._linux_fd = os.open(mem_path, os.O_RDONLY)
            except PermissionError as exc:
                raise PermissionError(
                    f"Access denied opening {mem_path}. {linux_ptrace_hint()}"
                ) from exc
            except OSError as exc:
                raise OSError(f"Could not open {mem_path}: {exc}") from exc
            self.handle = self._linux_fd
        else:
            self.handle = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
            if not self.handle:
                raise OSError(f"OpenProcess failed for pid={pid}: err={ctypes.get_last_error()}")
        self.superstruct_offset: int = DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET
        self.rva_guobject_array: int = RVA_GUOBJECTARRAY_OBJECTS
        self.rva_fname_pool: int = RVA_FNAMEPOOL
        self._guobject_array_candidates: list[int] = [RVA_GUOBJECTARRAY_OBJECTS]
        self._guobject_scanned: set[int] = set()
        self._fname_pool_candidates: list[int] = [RVA_FNAMEPOOL]
        self.uclass_cache: dict[str, int] = {}
        self.discovery_mode: str = "static"
        self.fname_blocks_offset: int | None = None
        self.drinker_offsets: dict[str, int] = dict(DEFAULT_DRINKER_STATUS_OFFSETS)
        self._fname_block_cache: dict[int, int] = {}
        self._fname_str_cache: dict[int, str] = {}
        self._subclass_cache: dict[tuple[int, int], bool] = {}

    def get_image_path(self) -> Path | None:
        """Return the executable/module path on disk for the attached process, or None if unavailable."""
        if kernel32 is None:
            if not IS_LINUX:
                return None
            try:
                maps_text = Path(f"/proc/{self.pid}/maps").read_text(encoding="utf-8", errors="ignore")
            except OSError:
                maps_text = ""
            mapped = parse_linux_maps_path_for_base(maps_text, self.base)
            if mapped is not None and mapped.is_file():
                return mapped
            try:
                return Path(os.readlink(f"/proc/{self.pid}/exe"))
            except OSError:
                return None
        if not self.handle or not hasattr(kernel32, "QueryFullProcessImageNameW"):
            return None
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(self.handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value)
        return None

    def scan_memory_for_ue5_rvas(self) -> tuple[list[int], list[int]]:
        """Fallback: scan live .text section via ReadProcessMemory when executable on disk is inaccessible."""
        hdr = self.read_bytes(self.base, 0x1000)
        sections = parse_pe64_sections(hdr)
        if ".text" not in sections or ".data" not in sections:
            return [], []
        t_va, t_vsize, _, _ = sections[".text"]
        d_va, d_vsize, _, _ = sections[".data"]
        chunks: list[bytes] = []
        chunk_sz = 4 * 1024 * 1024
        offset = 0
        while offset < t_vsize:
            to_read = min(chunk_sz, t_vsize - offset)
            chunks.append(self.read_bytes(self.base + t_va + offset, to_read))
            offset += to_read
        return scan_text_for_ue5_rvas(b"".join(chunks), t_va, d_va, d_va + d_vsize)

    def _validate_guobject_array_rva(self, rva: int) -> bool:
        try:
            objects_ptr = self.read_u64(self.base + rva)
            num_elements = self.read_i32(self.base + rva + 0x08)
            if not (is_valid_user_address(objects_ptr, 8) and 5000 <= num_elements <= 2_000_000):
                return False
            chunk0 = self.read_u64(objects_ptr)
            return is_valid_user_address(chunk0, 8)
        except OSError:
            return False

    def select_live_guobject_array(self) -> int:
        """Pick the first GUObjectArray candidate RVA that resolves to live UE5 chunks."""
        candidates = list(dict.fromkeys(
            getattr(self, "_guobject_array_candidates", [self.rva_guobject_array])
            + [RVA_GUOBJECTARRAY_OBJECTS]
        ))
        scanned = getattr(self, "_guobject_scanned", set())
        for rva in candidates:
            if self._validate_guobject_array_rva(rva):
                self.rva_guobject_array = rva
                self.discovery_mode = "signature" if rva in scanned else "static"
                return rva
        self.rva_guobject_array = candidates[0]
        self.discovery_mode = "signature" if candidates[0] in scanned else "static"
        return self.rva_guobject_array

    def resolve_runtime_rvas(self) -> tuple[int, int]:
        """Resolve GUObjectArray and FNamePool RVAs dynamically via PE signature scan, with static fallback."""
        gu_scanned: list[int] = []
        fn_scanned: list[int] = []
        img = self.get_image_path()
        if img is not None and img.is_file():
            try:
                gu_scanned, fn_scanned = discover_ue5_rvas_from_exe(img)
            except Exception:
                gu_scanned, fn_scanned = [], []
        if not gu_scanned or not fn_scanned:
            try:
                m_gu, m_fn = self.scan_memory_for_ue5_rvas()
                if not gu_scanned:
                    gu_scanned = m_gu
                if not fn_scanned:
                    fn_scanned = m_fn
            except Exception:
                pass

        self._guobject_scanned = set(gu_scanned)
        self._guobject_array_candidates = list(dict.fromkeys(gu_scanned + [RVA_GUOBJECTARRAY_OBJECTS]))
        self._fname_pool_candidates = list(dict.fromkeys(fn_scanned + [RVA_FNAMEPOOL]))
        self.rva_fname_pool = self._fname_pool_candidates[0]
        self.select_live_guobject_array()
        return self.rva_guobject_array, self.rva_fname_pool

    def close(self) -> None:
        if kernel32 is None:
            if self._linux_fd is not None:
                try:
                    os.close(self._linux_fd)
                except OSError:
                    pass
                self._linux_fd = None
                self.handle = None
            return
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None

    def read_bytes(self, addr: int, size: int) -> bytes:
        if not is_valid_user_address(addr, size):
            raise OSError(f"Read address out of range at {addr:#x} size={size}")
        if kernel32 is None:
            if self._linux_fd is None:
                raise OSError("Process memory handle is closed")
            try:
                data = os.pread(self._linux_fd, size, addr)
            except (OSError, OverflowError) as exc:
                raise OSError(f"pread failed at {addr:#x} size={size}: {exc}") from exc
            if len(data) != size:
                raise OSError(f"pread short read at {addr:#x}: got {len(data)} of {size} bytes")
            return data
        buf = (ctypes.c_char * size)()
        read = ctypes.c_size_t(0)
        ok = kernel32.ReadProcessMemory(self.handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(read))
        if not ok or read.value != size:
            raise OSError(f"ReadProcessMemory failed at {addr:#x} size={size}: err={ctypes.get_last_error()}")
        return bytes(buf)

    def read_u64(self, addr: int) -> int:
        return struct.unpack("<Q", self.read_bytes(addr, 8))[0]

    def read_i32(self, addr: int) -> int:
        return struct.unpack("<i", self.read_bytes(addr, 4))[0]

    def read_u32(self, addr: int) -> int:
        return struct.unpack("<I", self.read_bytes(addr, 4))[0]

    def read_u16(self, addr: int) -> int:
        return struct.unpack("<H", self.read_bytes(addr, 2))[0]

    def read_f32(self, addr: int) -> float:
        return struct.unpack("<f", self.read_bytes(addr, 4))[0]

    def read_u8(self, addr: int) -> int:
        return self.read_bytes(addr, 1)[0]

    def get_static_class(self, name: str) -> int:
        if name in getattr(self, "uclass_cache", {}):
            return self.uclass_cache[name]
        return self.read_u64(self.base + RVA_STATIC_CLASS[name])

    def get_guobject_array_info(self) -> tuple[int, int]:
        """Return (Objects** ptr, NumElements)."""
        rva = getattr(self, "rva_guobject_array", RVA_GUOBJECTARRAY_OBJECTS)
        objects_ptr = self.read_u64(self.base + rva)
        num_elements = self.read_i32(self.base + rva + 0x08)
        return objects_ptr, num_elements

    def detect_superstruct_offset(
        self,
        child_cls_a: int,
        parent_cls: int,
        child_cls_b: int = 0,
    ) -> int:
        """Auto-detect UStruct::SuperStruct offset using known C++ inheritance (e.g. Player/Bartender -> Drinker)."""
        if child_cls_a and parent_cls:
            for off in range(0x28, 0x90, 8):
                try:
                    val_a = self.read_u64(child_cls_a + off)
                except OSError:
                    continue
                if val_a != parent_cls:
                    continue
                if child_cls_b:
                    try:
                        val_b = self.read_u64(child_cls_b + off)
                    except OSError:
                        continue
                    if val_b != parent_cls:
                        continue
                self.superstruct_offset = off
                self._subclass_cache.clear()
                return off
        self.superstruct_offset = DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET
        return self.superstruct_offset

    def is_subclass_of(self, cls_ptr: int, target_cls: int) -> bool:
        """Return True if cls_ptr equals target_cls or inherits from it via UStruct::SuperStruct."""
        if not cls_ptr or not target_cls:
            return False
        if cls_ptr == target_cls:
            return True
        key = (cls_ptr, target_cls)
        cached = self._subclass_cache.get(key)
        if cached is not None:
            return cached

        cur = cls_ptr
        matched = False
        visited: set[int] = set()
        for _ in range(24):
            if cur == target_cls:
                matched = True
                break
            if not is_valid_user_address(cur) or cur in visited:
                break
            visited.add(cur)
            try:
                cur = self.read_u64(cur + self.superstruct_offset)
            except (OSError, OverflowError):
                break

        self._subclass_cache[key] = matched
        return matched

    def _decode_fname_with_blocks_offset(
        self,
        comp_idx: int,
        blocks_offset: int,
        fname_rva: int | None = None,
    ) -> str | None:
        block_idx = comp_idx >> 16
        entry_offset = (comp_idx & 0xFFFF) * 2
        if block_idx >= 8192:
            return None
        pool_rva = fname_rva if fname_rva is not None else getattr(self, "rva_fname_pool", RVA_FNAMEPOOL)
        block_ptr = self.read_u64(self.base + pool_rva + blocks_offset + block_idx * 8)
        if not is_valid_user_address(block_ptr):
            return None
        entry_addr = block_ptr + entry_offset
        header = self.read_u16(entry_addr)
        is_wide = bool(header & 1)
        length = header >> 6
        if length <= 0 or length > 256:
            return None
        if is_wide:
            raw = self.read_bytes(entry_addr + 2, length * 2)
            return raw.decode("utf-16le", errors="replace")
        raw = self.read_bytes(entry_addr + 2, length)
        return raw.decode("utf-8", errors="replace")

    def calibrate_fname_pool(
        self,
        known_obj_addr: int,
        expected_name: str,
        exact: bool = False,
    ) -> int | None:
        """Verify FNamePool RVA and Blocks[] offset against a known UClass/UObject name."""
        if not known_obj_addr:
            return None
        try:
            comp_idx = self.read_u32(known_obj_addr + 0x18)
        except OSError:
            return None
        pool_candidates = list(dict.fromkeys(
            getattr(self, "_fname_pool_candidates", [])
            + [getattr(self, "rva_fname_pool", RVA_FNAMEPOOL), RVA_FNAMEPOOL]
        ))
        for fn_rva in pool_candidates:
            for cand_off in (0x10, 0x08, 0x18, 0x20, 0x00):
                try:
                    decoded = self._decode_fname_with_blocks_offset(comp_idx, cand_off, fname_rva=fn_rva)
                except OSError:
                    continue
                if decoded and (decoded == expected_name if exact else (decoded == expected_name or expected_name in decoded)):
                    self.rva_fname_pool = fn_rva
                    self.fname_blocks_offset = cand_off
                    self._fname_block_cache.clear()
                    self._fname_str_cache.clear()
                    self._fname_str_cache[comp_idx] = decoded
                    return cand_off
        self.fname_blocks_offset = None
        return None

    def read_fname(self, comp_idx: int, number: int = 0) -> str:
        """Decode an FName ComparisonIndex (and optional instance Number) using calibrated FNamePool."""
        if self.fname_blocks_offset is None or comp_idx == 0:
            return ""
        base_str = self._fname_str_cache.get(comp_idx)
        if base_str is None:
            block_idx = comp_idx >> 16
            entry_offset = (comp_idx & 0xFFFF) * 2
            if block_idx >= 8192:
                return ""
            pool_rva = getattr(self, "rva_fname_pool", RVA_FNAMEPOOL)
            try:
                block_ptr = self._fname_block_cache.get(block_idx)
                if block_ptr is None:
                    block_ptr = self.read_u64(
                        self.base + pool_rva + self.fname_blocks_offset + block_idx * 8
                    )
                    if is_valid_user_address(block_ptr):
                        self._fname_block_cache[block_idx] = block_ptr
                if not is_valid_user_address(block_ptr):
                    return ""
                entry_addr = block_ptr + entry_offset
                header = self.read_u16(entry_addr)
                is_wide = bool(header & 1)
                length = header >> 6
                if length <= 0 or length > 256:
                    return ""
                if is_wide:
                    base_str = self.read_bytes(entry_addr + 2, length * 2).decode("utf-16le", errors="replace")
                else:
                    base_str = self.read_bytes(entry_addr + 2, length).decode("utf-8", errors="replace")
                self._fname_str_cache[comp_idx] = base_str
            except OSError:
                return ""
        if number > 0:
            return f"{base_str}_{number - 1}"
        return base_str

    def get_object_name(self, obj_addr: int) -> str:
        """Return the FName of a UObject at obj_addr, or '' if FNamePool is unavailable."""
        if not obj_addr or self.fname_blocks_offset is None:
            return ""
        try:
            comp_idx, number = struct.unpack("<II", self.read_bytes(obj_addr + 0x18, 8))
            return self.read_fname(comp_idx, number)
        except OSError:
            return ""

    def calibrate_drinker_status_offsets(self, sc_status: int) -> dict[str, int]:
        """Resolve exact FProperty offsets inside UBCS_DrinkerStatusComponent via UE5 ChildProperties."""
        resolved = dict(DEFAULT_DRINKER_STATUS_OFFSETS)
        if not sc_status or self.fname_blocks_offset is None:
            self.drinker_offsets = resolved
            return resolved

        target_names = set(resolved.keys())
        for child_props_off in (0x50, 0x48, 0x58, 0x40, 0x60):
            try:
                cur = self.read_u64(sc_status + child_props_off)
            except OSError:
                continue
            if not is_valid_user_address(cur):
                continue

            found_here: dict[str, int] = {}
            visited: set[int] = set()
            for _ in range(128):
                if not is_valid_user_address(cur) or cur in visited:
                    break
                visited.add(cur)
                try:
                    name_idx = self.read_u32(cur + 0x20)
                    prop_name = self.read_fname(name_idx, 0)
                    if prop_name in target_names:
                        prop_off = self.read_i32(cur + 0x44)
                        if 0x20 <= prop_off < 0x1000:
                            found_here[prop_name] = prop_off
                    cur = self.read_u64(cur + 0x18)
                except OSError:
                    break

            if len(found_here) >= 3:
                resolved.update(found_here)
                self.drinker_offsets = resolved
                return resolved

        self.drinker_offsets = resolved
        return resolved

    def discover_uclasses(self, target_names: set[str]) -> dict[str, int]:
        """Resolve UClass pointers by FName directly from GUObjectArray without static class RVAs."""
        if not target_names:
            return {}
        objects_ptr, num_elements = self.get_guobject_array_info()
        if not objects_ptr or num_elements <= 0 or num_elements > 2_000_000:
            return {}

        chunk_size = 65536
        num_chunks = (num_elements + chunk_size - 1) // chunk_size
        chunk_ptrs = struct.unpack(f"<{num_chunks}Q", self.read_bytes(objects_ptr, num_chunks * 8))
        item_stride = 24
        dead_flags = RF_BEGIN_DESTROYED | RF_FINISH_DESTROYED

        # Read headers once across chunks: find UClass::StaticClass() (ClassPrivate == obj) and collect class candidates
        uclass_ptr = 0
        raw_uobjects: list[tuple[int, int, int, int]] = []  # (obj, cls_ptr, comp_idx, number)
        for ci, cptr in enumerate(chunk_ptrs):
            if not cptr:
                continue
            count_in_chunk = min(chunk_size, num_elements - ci * chunk_size)
            raw_chunk = self.read_bytes(cptr, count_in_chunk * item_stride)
            for idx in range(count_in_chunk):
                obj = struct.unpack_from("<Q", raw_chunk, idx * item_stride + 8)[0]
                if not is_valid_user_address(obj, 32):
                    continue
                try:
                    hdr = self.read_bytes(obj, 32)
                except (OSError, OverflowError):
                    continue
                flags, _, cls_ptr, comp_idx, number = struct.unpack_from("<IiQII", hdr, 8)
                if flags & dead_flags:
                    continue
                if not uclass_ptr and cls_ptr == obj:
                    if self.calibrate_fname_pool(obj, "Class", exact=True) is not None:
                        uclass_ptr = obj
                if not uclass_ptr or cls_ptr == uclass_ptr:
                    raw_uobjects.append((obj, cls_ptr, comp_idx, number))

        # Fallback if UClass metaclass had unexpected ClassPrivate: probe early classes
        if not uclass_ptr:
            seen_cls: set[int] = set()
            for _, cls_ptr, _, _ in raw_uobjects[:512]:
                if not is_valid_user_address(cls_ptr) or cls_ptr in seen_cls:
                    continue
                seen_cls.add(cls_ptr)
                if self.calibrate_fname_pool(cls_ptr, "Class", exact=True) is not None:
                    uclass_ptr = cls_ptr
                    break

        if not uclass_ptr or self.fname_blocks_offset is None:
            return {}

        found: dict[str, int] = {}
        for obj, cls_ptr, comp_idx, number in raw_uobjects:
            if cls_ptr != uclass_ptr:
                continue
            name = self.read_fname(comp_idx, number)
            if name in target_names and name not in found:
                found[name] = obj
                if len(found) == len(target_names):
                    break

        cache = getattr(self, "uclass_cache", None)
        if cache is None:
            cache = {}
            self.uclass_cache = cache
        cache.update(found)
        return found

    def resolve_required_classes(
        self,
        required_names: tuple[str, ...],
        optional_names: tuple[str, ...] = (),
    ) -> dict[str, int]:
        """Resolve required UE5 UClass pointers via static fast-path if valid, else GUObjectArray scan."""
        all_names = tuple(dict.fromkeys(required_names + optional_names))
        cache = getattr(self, "uclass_cache", {})
        if all(cache.get(n) for n in required_names):
            return {n: cache[n] for n in all_names if cache.get(n)}

        # Fast path only when GUObjectArray matched the known build RVA
        if getattr(self, "rva_guobject_array", RVA_GUOBJECTARRAY_OBJECTS) == RVA_GUOBJECTARRAY_OBJECTS:
            probe_name = required_names[0]
            if probe_name in RVA_STATIC_CLASS:
                try:
                    probe_ptr = self.read_u64(self.base + RVA_STATIC_CLASS[probe_name])
                    if probe_ptr and self.calibrate_fname_pool(probe_ptr, probe_name) is not None:
                        resolved: dict[str, int] = {}
                        for n in all_names:
                            if n in RVA_STATIC_CLASS:
                                ptr = self.read_u64(self.base + RVA_STATIC_CLASS[n])
                                if ptr:
                                    resolved[n] = ptr
                        if all(resolved.get(n) for n in required_names):
                            if not hasattr(self, "uclass_cache"):
                                self.uclass_cache = {}
                            self.uclass_cache.update(resolved)
                            return resolved
                except OSError:
                    pass

        return self.discover_uclasses(set(all_names))

    def iter_live_uobjects(
        self,
        target_classes: set[int],
        include_subclasses: bool = True,
        exclude_flags: int = NON_LIVE_OBJECT_FLAGS,
    ) -> list[tuple[int, int, int, int]]:
        """Walk GUObjectArray chunks in bulk and return (obj_addr, flags, class_ptr, outer_ptr) for target classes."""
        target_classes = {c for c in target_classes if c != 0}
        if not target_classes:
            return []
        objects_ptr, num_elements = self.get_guobject_array_info()
        if not objects_ptr or num_elements <= 0 or num_elements > 2_000_000:
            return []

        chunk_size = 65536
        num_chunks = (num_elements + chunk_size - 1) // chunk_size
        chunk_ptrs = struct.unpack(f"<{num_chunks}Q", self.read_bytes(objects_ptr, num_chunks * 8))

        found: list[tuple[int, int, int, int]] = []
        cls_match_cache: dict[int, bool] = {}
        item_stride = 24  # verified from `lea rdx, [rax+rax*2]; lea rax, [rcx+rdx*8]`
        for ci, cptr in enumerate(chunk_ptrs):
            if not cptr:
                continue
            count_in_chunk = min(chunk_size, num_elements - ci * chunk_size)
            raw_chunk = self.read_bytes(cptr, count_in_chunk * item_stride)
            for idx in range(count_in_chunk):
                # In UE 5.8, FUObjectItem (24 bytes) stores Flags at +0x00..+0x07 and UObject* at +0x08
                obj = struct.unpack_from("<Q", raw_chunk, idx * item_stride + 8)[0]
                if not is_valid_user_address(obj, 40):
                    continue
                # Quick header read: vtable(8) + flags(4) + idx(4) + class(8) + fname(8) + outer(8) = 40 bytes
                try:
                    hdr = self.read_bytes(obj, 40)
                except (OSError, OverflowError):
                    continue
                flags, _, cls_ptr, _, outer_ptr = struct.unpack_from("<IiQQQ", hdr, 8)
                if flags & exclude_flags:
                    continue
                matched = cls_match_cache.get(cls_ptr)
                if matched is None:
                    if cls_ptr in target_classes:
                        matched = True
                    elif include_subclasses:
                        matched = any(self.is_subclass_of(cls_ptr, tc) for tc in target_classes)
                    else:
                        matched = False
                    cls_match_cache[cls_ptr] = matched
                if matched:
                    found.append((obj, flags, cls_ptr, outer_ptr))
        return found

    def read_drinker_status(self, obj_addr: int, outer_addr: int) -> DrinkerStatusSnapshot:
        """Read AlcoholCurrent, AlcoholMax, AlcoholCurrentPercent, bBusted from UBCS_DrinkerStatusComponent."""
        offsets = getattr(self, "drinker_offsets", DEFAULT_DRINKER_STATUS_OFFSETS)
        off_busted = offsets["bBusted"]
        off_sealed = offsets["bFamDefeatSealedOnCheer"]
        off_cur = offsets["AlcoholCurrent"]
        off_max = offsets["AlcoholMax"]
        off_pct = offsets["AlcoholCurrentPercent"]
        read_size = max(off_busted + 1, off_sealed + 1, off_cur + 4, off_max + 4, off_pct + 4)

        outer_cls = self.read_u64(outer_addr + 0x10) if outer_addr else 0
        blob = self.read_bytes(obj_addr, read_size)
        cls_ptr = struct.unpack_from("<Q", blob, 0x10)[0]
        sealed = bool(blob[off_sealed])
        alc_cur = struct.unpack_from("<i", blob, off_cur)[0]
        alc_max = struct.unpack_from("<i", blob, off_max)[0]
        alc_pct = struct.unpack_from("<f", blob, off_pct)[0]
        busted = bool(blob[off_busted])

        obj_name = ""
        cls_name = ""
        outer_name = ""
        outer_cls_name = ""
        if getattr(self, "fname_blocks_offset", None) is not None:
            comp_idx, number = struct.unpack_from("<II", blob, 0x18)
            obj_name = self.read_fname(comp_idx, number)
            cls_name = self.get_object_name(cls_ptr)
            outer_name = self.get_object_name(outer_addr)
            outer_cls_name = self.get_object_name(outer_cls)

        return DrinkerStatusSnapshot(
            obj_addr=obj_addr,
            outer_addr=outer_addr,
            outer_class=outer_cls,
            alcohol_current=alc_cur,
            alcohol_max=alc_max,
            alcohol_percent=alc_pct,
            busted=busted,
            sealed_on_cheer=sealed,
            obj_name=obj_name,
            class_name=cls_name,
            outer_name=outer_name,
            outer_class_name=outer_cls_name,
        )
