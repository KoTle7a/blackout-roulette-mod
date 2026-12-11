"""Pure-Python Windows x64 ReadProcessMemory reader for UE 5.8 (/Script/Bacchus)."""

import ctypes
import ctypes.wintypes as wt
import struct
from dataclasses import dataclass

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

try:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
except Exception:
    kernel32 = None

try:
    ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
except Exception:
    ntdll = None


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


def find_pids_by_name(exe_name: str) -> list[int]:
    """Return PIDs matching exe_name (case-insensitive)."""
    if kernel32 is None:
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


def get_module_base(pid: int, module_name: str) -> int | None:
    """Return base address of module_name inside pid."""
    if kernel32 is None:
        return None
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE_VALUE:
        return None
    try:
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(MODULEENTRY32W)
        if kernel32.Module32FirstW(snap, ctypes.byref(me)):
            target = module_name.lower()
            while True:
                if me.szModule.lower() == target:
                    return ctypes.cast(me.modBaseAddr, ctypes.c_void_p).value if me.modBaseAddr else None
                if not kernel32.Module32NextW(snap, ctypes.byref(me)):
                    break
    finally:
        kernel32.CloseHandle(snap)
    return None


def terminate_pids(pids: list[int]) -> None:
    """Terminate processes cleanly via TerminateProcess."""
    if kernel32 is None:
        return
    for pid in pids:
        h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if h:
            try:
                kernel32.TerminateProcess(h, 0)
            finally:
                kernel32.CloseHandle(h)


def suspend_pids(pids: list[int]) -> list[int]:
    """Freeze all threads of each target process via ntdll.NtSuspendProcess (0% CPU)."""
    if kernel32 is None or ntdll is None:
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
    """Thaw previously suspended processes via ntdll.NtResumeProcess."""
    if kernel32 is None or ntdll is None:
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
        if kernel32 is None:
            raise OSError("kernel32 is only available on Windows")
        self.pid = pid
        self.base = module_base
        self.handle = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
        if not self.handle:
            raise OSError(f"OpenProcess failed for pid={pid}: err={ctypes.get_last_error()}")
        self.superstruct_offset: int = DEFAULT_USTRUCT_SUPERSTRUCT_OFFSET
        self.fname_blocks_offset: int | None = None
        self.drinker_offsets: dict[str, int] = dict(DEFAULT_DRINKER_STATUS_OFFSETS)
        self._fname_block_cache: dict[int, int] = {}
        self._fname_str_cache: dict[int, str] = {}
        self._subclass_cache: dict[tuple[int, int], bool] = {}

    def close(self) -> None:
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None

    def read_bytes(self, addr: int, size: int) -> bytes:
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
        return self.read_u64(self.base + RVA_STATIC_CLASS[name])

    def get_guobject_array_info(self) -> tuple[int, int]:
        """Return (Objects** ptr, NumElements)."""
        objects_ptr = self.read_u64(self.base + RVA_GUOBJECTARRAY_OBJECTS)
        num_elements = self.read_i32(self.base + RVA_GUOBJECTARRAY_OBJECTS + 0x08)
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
            if not cur or cur < 0x10000 or cur in visited:
                break
            visited.add(cur)
            try:
                cur = self.read_u64(cur + self.superstruct_offset)
            except OSError:
                break

        self._subclass_cache[key] = matched
        return matched

    def _decode_fname_with_blocks_offset(self, comp_idx: int, blocks_offset: int) -> str | None:
        block_idx = comp_idx >> 16
        entry_offset = (comp_idx & 0xFFFF) * 2
        if block_idx >= 8192:
            return None
        block_ptr = self.read_u64(self.base + RVA_FNAMEPOOL + blocks_offset + block_idx * 8)
        if not block_ptr or block_ptr < 0x10000:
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

    def calibrate_fname_pool(self, known_obj_addr: int, expected_name: str) -> int | None:
        """Verify FNamePool Blocks[] offset against a known UClass/UObject name."""
        if not known_obj_addr:
            return None
        try:
            comp_idx = self.read_u32(known_obj_addr + 0x18)
        except OSError:
            return None
        for cand_off in (0x10, 0x08, 0x18, 0x20, 0x00):
            try:
                decoded = self._decode_fname_with_blocks_offset(comp_idx, cand_off)
            except OSError:
                continue
            if decoded and (decoded == expected_name or expected_name in decoded):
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
            try:
                block_ptr = self._fname_block_cache.get(block_idx)
                if block_ptr is None:
                    block_ptr = self.read_u64(
                        self.base + RVA_FNAMEPOOL + self.fname_blocks_offset + block_idx * 8
                    )
                    if block_ptr and block_ptr >= 0x10000:
                        self._fname_block_cache[block_idx] = block_ptr
                if not block_ptr or block_ptr < 0x10000:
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
            if not cur or cur < 0x10000:
                continue

            found_here: dict[str, int] = {}
            visited: set[int] = set()
            for _ in range(128):
                if not cur or cur < 0x10000 or cur in visited:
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
                if not obj or obj < 0x10000:
                    continue
                # Quick header read: vtable(8) + flags(4) + idx(4) + class(8) + fname(8) + outer(8) = 40 bytes
                try:
                    hdr = self.read_bytes(obj, 40)
                except OSError:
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
