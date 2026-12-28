"""Automated verification tests for Blackout Roulette components."""

import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
TOOLS_DIR = ROOT_DIR / "tools"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(TOOLS_DIR))

import extract_fam_sprites as efs
import launcher
import save_manager as sm
import ue5_memory as um
import ue5_listener as ul
import screen_watch as sw


class _MockReader:
    """In-memory mock UE5ProcessReader for testing subclass traversal, FNamePool, and blackout logic."""

    def __init__(
        self,
        mem_u64: dict[int, int] | None = None,
        mem_u32: dict[int, int] | None = None,
        blobs: dict[int, bytes] | None = None,
        base: int = 0x140000000,
        superstruct_offset: int = 0x40,
    ) -> None:
        self.mem_u64 = mem_u64 or {}
        self.mem_u32 = mem_u32 or {}
        self.blobs = blobs or {}
        self.base = base
        self.superstruct_offset = superstruct_offset
        self.fname_blocks_offset: int | None = None
        self._fname_block_cache: dict[int, int] = {}
        self._fname_str_cache: dict[int, str] = {}
        self._subclass_cache: dict[tuple[int, int], bool] = {}

    def read_u64(self, addr: int) -> int:
        if addr in self.mem_u64:
            return self.mem_u64[addr]
        return struct.unpack("<Q", self.read_bytes(addr, 8))[0]

    def read_u32(self, addr: int) -> int:
        if addr in self.mem_u32:
            return self.mem_u32[addr]
        return struct.unpack("<I", self.read_bytes(addr, 4))[0]

    def read_i32(self, addr: int) -> int:
        return struct.unpack("<i", self.read_bytes(addr, 4))[0]

    def read_u16(self, addr: int) -> int:
        return struct.unpack("<H", self.read_bytes(addr, 2))[0]

    def read_bytes(self, addr: int, size: int) -> bytes:
        if addr in self.blobs and len(self.blobs[addr]) >= size:
            return self.blobs[addr][:size]
        for start, data in self.blobs.items():
            if start <= addr and addr + size <= start + len(data):
                off = addr - start
                return data[off : off + size]
        raise OSError(f"Unmapped read at {addr:#x} size={size}")

    # Bind real UE5ProcessReader methods onto mock
    detect_superstruct_offset = um.UE5ProcessReader.detect_superstruct_offset
    is_subclass_of = um.UE5ProcessReader.is_subclass_of
    _decode_fname_with_blocks_offset = um.UE5ProcessReader._decode_fname_with_blocks_offset
    calibrate_fname_pool = um.UE5ProcessReader.calibrate_fname_pool
    read_fname = um.UE5ProcessReader.read_fname
    get_object_name = um.UE5ProcessReader.get_object_name
    calibrate_drinker_status_offsets = um.UE5ProcessReader.calibrate_drinker_status_offsets
    get_guobject_array_info = um.UE5ProcessReader.get_guobject_array_info
    iter_live_uobjects = um.UE5ProcessReader.iter_live_uobjects
    read_drinker_status = um.UE5ProcessReader.read_drinker_status

    def close(self) -> None:
        pass


class BlackoutRouletteTests(unittest.TestCase):
    def test_config_and_assets_valid(self) -> None:
        cfg_file = ROOT_DIR / "config.json"
        if not cfg_file.is_file():
            cfg_file = ROOT_DIR / "config.example.json"
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        g1 = cfg["games"]["drunken_goddess_reflux"]
        br = cfg["games"]["buckshot_roulette"]
        self.assertEqual(g1["process_name"], "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe")
        self.assertTrue(g1["wait_for_black_screen"])
        self.assertEqual(g1["min_post_bust_delay_ms"], 400)
        self.assertEqual(g1["black_confirm_ms"], 150)
        self.assertEqual(g1["black_luma_threshold"], 18)
        self.assertEqual(g1["black_max_luma_threshold"], 35)
        self.assertEqual(g1["blackout_screen_timeout_ms"], 4500)
        self.assertIn("--fullscreen", br["launch_args"])
        # Locally generated audio & game binaries are only present after first launch on a gaming PC
        transition_wav = ROOT_DIR / "assets" / "transition.wav"
        if transition_wav.exists():
            self.assertGreater(transition_wav.stat().st_size, 44)

    def test_superstruct_autodetect_and_subclass_chain(self) -> None:
        sc_drinker = 0x10000
        sc_player = 0x20000
        sc_bartender = 0x30000
        bp_player = 0x40000
        bp_bartender = 0x50000

        # Simulate a shifted UE 5.8 SuperStruct offset (0x48 instead of 0x40)
        shifted_off = 0x48
        mock = _MockReader(
            mem_u64={
                bp_player + shifted_off: sc_player,
                sc_player + shifted_off: sc_drinker,
                sc_drinker + shifted_off: 0,
                bp_bartender + shifted_off: sc_bartender,
                sc_bartender + shifted_off: sc_drinker,
            },
            superstruct_offset=0x40,
        )
        detected = mock.detect_superstruct_offset(sc_player, sc_drinker, sc_bartender)
        self.assertEqual(detected, shifted_off)

        cache: dict[tuple[int, int], bool] = {}
        self.assertTrue(ul.is_subclass_of(mock, bp_player, sc_player, cache))
        self.assertFalse(ul.is_subclass_of(mock, bp_player, sc_bartender, cache))
        self.assertTrue(ul.is_subclass_of(mock, bp_bartender, sc_bartender, cache))
        self.assertFalse(ul.is_subclass_of(mock, bp_bartender, sc_player, cache))

    def test_invalid_read_addresses_do_not_overflow(self) -> None:
        reader = object.__new__(um.UE5ProcessReader)
        reader._linux_fd = 1
        with (
            mock.patch.object(um, "kernel32", None),
            mock.patch.object(os, "pread", create=True, side_effect=AssertionError("pread must not be called")),
        ):
            for bad_addr in (-8, 0, um.MIN_USER_ADDRESS - 1, 0x7FFFFFFFFFFFFFF8, 0xFFFFFFFFFFFFFFFF):
                with self.assertRaises(OSError):
                    reader.read_bytes(bad_addr, 8)

            # A read crossing the canonical user-space boundary or with negative size must be rejected.
            with self.assertRaises(OSError):
                reader.read_bytes(um.MAX_USER_ADDRESS - 3, 8)
            with self.assertRaises(OSError):
                reader.read_bytes(um.MIN_USER_ADDRESS, -1)

        with (
            mock.patch.object(um, "kernel32", None),
            mock.patch.object(
                os,
                "pread",
                create=True,
                side_effect=OverflowError("Python int too large to convert to C long"),
            ),
        ):
            with self.assertRaises(OSError):
                reader.read_bytes(0x40000, 8)

        class _GarbageReader:
            superstruct_offset = 0x40
            _subclass_cache: dict[tuple[int, int], bool] = {}

            def read_bytes(self, addr: int, size: int) -> bytes:
                raise OverflowError("Python int too large to convert to C long")

            def read_u64(self, addr: int) -> int:
                return struct.unpack("<Q", self.read_bytes(addr, 8))[0]

        cache: dict[tuple[int, int], bool] = {}
        self.assertFalse(ul.is_subclass_of(_GarbageReader(), 0x40000, 0x30000, cache))
        self.assertFalse(um.UE5ProcessReader.is_subclass_of(_GarbageReader(), 0x40000, 0x30000))
        self.assertFalse(um.UE5ProcessReader.is_subclass_of(_GarbageReader(), 0x7FFFFFFFFFFFFFFF, 0x30000))

    def test_fname_pool_calibration_and_decoding(self) -> None:
        base = 0x140000000
        block0 = 0x700000
        name_bytes = b"BCS_DrinkerStatusComponent"
        entry_off = 0x40  # comp_idx = 0x20 (stride 2 -> 0x40)
        hdr = (len(name_bytes) << 6) | 0  # ANSI
        block_buf = bytearray(0x200)
        struct.pack_into("<H", block_buf, entry_off, hdr)
        block_buf[entry_off + 2 : entry_off + 2 + len(name_bytes)] = name_bytes

        sc_status = 0x800000
        mock = _MockReader(
            base=base,
            mem_u64={base + um.RVA_FNAMEPOOL + 0x10: block0},
            mem_u32={sc_status + 0x18: 0x20},
            blobs={block0: bytes(block_buf)},
        )
        off = mock.calibrate_fname_pool(sc_status, "BCS_DrinkerStatusComponent")
        self.assertEqual(off, 0x10)
        self.assertEqual(mock.read_fname(0x20, 0), "BCS_DrinkerStatusComponent")
        self.assertEqual(mock.read_fname(0x20, 2), "BCS_DrinkerStatusComponent_1")

    def test_drinker_status_struct_offsets(self) -> None:
        comp_addr = 0xA0000
        outer_addr = 0xB0000
        outer_cls = 0x20000

        buf = bytearray(0x140)
        buf[um.OFF_DRINKER_BUSTED] = 1
        buf[um.OFF_ALCOHOL_SEALED_ON_CHEER] = 0
        struct.pack_into("<i", buf, um.OFF_ALCOHOL_CURRENT, 120)
        struct.pack_into("<i", buf, um.OFF_ALCOHOL_PREVIOUS, 999)
        struct.pack_into("<i", buf, um.OFF_ALCOHOL_MAX, 100)
        struct.pack_into("<f", buf, um.OFF_ALCOHOL_PERCENT, 1.2)

        mock = _MockReader(mem_u64={outer_addr + 0x10: outer_cls}, blobs={comp_addr: bytes(buf)})
        snap = mock.read_drinker_status(comp_addr, outer_addr)
        self.assertEqual(snap.alcohol_current, 120)
        self.assertEqual(snap.alcohol_max, 100)
        self.assertAlmostEqual(snap.alcohol_percent, 1.2, places=5)
        self.assertTrue(snap.busted)
        self.assertFalse(snap.sealed_on_cheer)

    def test_calibrate_drinker_status_offsets_from_ffields(self) -> None:
        base = 0x140000000
        block0 = 0x700000
        block_buf = bytearray(0x400)
        names = [
            "BCS_DrinkerStatusComponent",
            "bBusted",
            "bFamDefeatSealedOnCheer",
            "AlcoholCurrent",
            "AlcoholMax",
            "AlcoholCurrentPercent",
        ]
        comp_indices: dict[str, int] = {}
        cursor = 0x20
        for name in names:
            raw = name.encode("ascii")
            hdr = len(raw) << 6
            struct.pack_into("<H", block_buf, cursor, hdr)
            block_buf[cursor + 2 : cursor + 2 + len(raw)] = raw
            comp_indices[name] = cursor // 2
            cursor = (cursor + 2 + len(raw) + 3) & ~1

        sc_status = 0x800000
        # Build 5 chained FProperty nodes at +0x50 (simulated shifted offsets)
        shifted = {
            "bBusted": 0x140,
            "bFamDefeatSealedOnCheer": 0x141,
            "AlcoholCurrent": 0x144,
            "AlcoholMax": 0x14C,
            "AlcoholCurrentPercent": 0x150,
        }
        blobs: dict[int, bytes] = {block0: bytes(block_buf)}
        node_addrs = [0x900000 + i * 0x100 for i in range(5)]
        for i, prop_name in enumerate(names[1:]):
            nb = bytearray(0x60)
            nxt = node_addrs[i + 1] if i + 1 < 5 else 0
            struct.pack_into("<Q", nb, 0x18, nxt)
            struct.pack_into("<I", nb, 0x20, comp_indices[prop_name])
            struct.pack_into("<i", nb, 0x44, shifted[prop_name])
            blobs[node_addrs[i]] = bytes(nb)

        mock = _MockReader(
            base=base,
            mem_u64={
                base + um.RVA_FNAMEPOOL + 0x10: block0,
                sc_status + 0x50: node_addrs[0],
            },
            mem_u32={sc_status + 0x18: comp_indices["BCS_DrinkerStatusComponent"]},
            blobs=blobs,
        )
        mock.calibrate_fname_pool(sc_status, "BCS_DrinkerStatusComponent")
        offs = mock.calibrate_drinker_status_offsets(sc_status)
        self.assertEqual(offs, shifted)

    def test_blackout_trigger_rules(self) -> None:
        tracker = ul.ComponentTracker()

        def make_snap(cur: int, mx: int, pct: float, busted: bool) -> um.DrinkerStatusSnapshot:
            return um.DrinkerStatusSnapshot(
                obj_addr=0xA0000,
                outer_addr=0xB0000,
                outer_class=0x20000,
                alcohol_current=cur,
                alcohol_max=mx,
                alcohol_percent=pct,
                busted=busted,
                sealed_on_cheer=False,
            )

        # Title screen / lobby (alcohol_max == 0) must never trigger
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(0, 0, 0.0, True), tracker, 1.0))
        self.assertFalse(tracker.armed)

        # Normal healthy battle play arms tracker and does not trigger
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(0, 14, 0.0, False), tracker, 2.0))
        self.assertTrue(tracker.armed)
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(10, 14, 10 / 14, False), tracker, 3.0))

        # AlcoholCurrent >= AlcoholMax triggers even if bBusted stays False!
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(14, 14, 1.0, False), tracker, 4.00, bust_confirm_s=0.20))
        reason = ul.evaluate_blackout_trigger(make_snap(14, 14, 1.0, False), tracker, 4.25, bust_confirm_s=0.20)
        self.assertIsNotNone(reason)
        self.assertIn("AlcoholCurrent", reason)

        # Explicit bBusted=True also triggers after healthy state
        tracker2 = ul.ComponentTracker()
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(5, 14, 5 / 14, False), tracker2, 10.0))
        self.assertIsNone(ul.evaluate_blackout_trigger(make_snap(5, 14, 5 / 14, True), tracker2, 10.50, bust_confirm_s=0.20))
        reason2 = ul.evaluate_blackout_trigger(make_snap(5, 14, 5 / 14, True), tracker2, 10.65, bust_confirm_s=0.20)
        self.assertIsNotNone(reason2)
        self.assertIn("bBusted", reason2)

    def test_black_screen_luma_and_two_phase_wait(self) -> None:
        # BGRA: pixel 0 black, pixel 1 pure white -> avg ~ 127.5, max = 255
        avg, mx = sw.compute_luma_stats_bgra(bytes([0, 0, 0, 255, 255, 255, 255, 255]))
        self.assertAlmostEqual(avg, 127.5, places=1)
        self.assertAlmostEqual(mx, 255.0, places=1)

        # 46 black pixels + 2 bright pixels (e.g. centered UI/subtitle on black screen): avg ~ 10.6, p90 = 0.0, max = 255
        grid_buf = bytes([0, 0, 0, 255]) * 46 + bytes([255, 255, 255, 255]) * 2
        g_avg, g_p90, g_max = sw.compute_luma_metrics_bgra(grid_buf)
        self.assertLessEqual(g_avg, 18.0)
        self.assertLessEqual(g_p90, 35.0)
        self.assertAlmostEqual(g_max, 255.0, places=1)

        # 3-tuple live GDI probe with bright UI dot (max=255) still confirms black screen cleanly at 150ms
        t_ui = [0.0]
        res_ui = sw.wait_for_black_screen(
            min_post_bust_delay_ms=400,
            black_confirm_ms=150,
            black_luma_threshold=18.0,
            max_luma_threshold=35.0,
            timeout_ms=4500,
            poll_interval_ms=50,
            probe_fn=lambda: (g_avg, g_p90, g_max),
            is_alive_fn=lambda: True,
            clock_fn=lambda: t_ui[0],
            sleep_fn=lambda dt: t_ui.__setitem__(0, t_ui[0] + dt),
            log=lambda _: None,
        )
        self.assertEqual(res_ui, "black_screen")
        self.assertLess(t_ui[0], 0.70)

        # Early scene-change proceed triggers after min_delay_s even before screen darkness
        t_early = [0.0]
        early_ok = ul.wait_for_black_screen_guarded(
            sample_luma=lambda: (80.0, 90.0, 120.0),
            should_cancel=lambda: None,
            should_proceed_early=lambda: "battle component torn down" if t_early[0] >= 0.45 else None,
            min_delay_s=0.40,
            confirm_s=0.15,
            timeout_s=4.5,
            poll_s=0.05,
            clock_fn=lambda: t_early[0],
            sleep_fn=lambda dt: t_early.__setitem__(0, t_early[0] + dt),
            log=lambda _: None,
        )
        self.assertTrue(early_ok)
        self.assertLess(t_early[0], 0.60)

        # Fake clock stepping 50ms per sleep call
        now_box = [0.0]
        probe_calls: list[float] = []
        # After 1500ms: 100ms dark flash -> bright -> high max_luma -> 8 consecutive dark samples (350ms continuous)
        seq = iter([
            (5.0, 10.0),    # dark 0ms
            (6.0, 12.0),    # dark 50ms (100ms flicker -> must reset on bright!)
            (40.0, 90.0),   # bright animation frame
            (10.0, 45.0),   # avg<=14 but max_luma>30 -> must NOT count
            (12.0, 28.0),   # dark continuous start (t0)
            (11.0, 25.0),   # +50ms
            (10.0, 24.0),   # +100ms
            (10.0, 22.0),   # +150ms
            (9.0, 20.0),    # +200ms
            (8.0, 18.0),    # +250ms
            (8.0, 18.0),    # +300ms
            (7.0, 15.0),    # +350ms -> triggers!
        ])

        def fake_clock() -> float:
            return now_box[0]

        def fake_sleep(dt: float) -> None:
            now_box[0] += dt

        def fake_probe() -> tuple[float, float] | None:
            probe_calls.append(now_box[0])
            return next(seq)

        res = sw.wait_for_black_screen(
            min_post_bust_delay_ms=1500,
            black_confirm_ms=350,
            black_luma_threshold=14.0,
            max_luma_threshold=30.0,
            timeout_ms=12000,
            poll_interval_ms=50,
            probe_fn=fake_probe,
            is_alive_fn=lambda: True,
            clock_fn=fake_clock,
            sleep_fn=fake_sleep,
            log=lambda _: None,
        )
        self.assertEqual(res, "black_screen")
        self.assertTrue(all(t >= 1.5 - 1e-9 for t in probe_calls))
        self.assertEqual(len(probe_calls), 12)

        # Timeout safety fallback if screen never goes black
        t2 = [0.0]
        res_to = sw.wait_for_black_screen(
            min_post_bust_delay_ms=1500,
            black_confirm_ms=350,
            timeout_ms=2000,
            poll_interval_ms=100,
            probe_fn=lambda: (80.0, 200.0),
            is_alive_fn=lambda: True,
            clock_fn=lambda: t2[0],
            sleep_fn=lambda dt: t2.__setitem__(0, t2[0] + dt),
            log=lambda _: None,
        )
        self.assertEqual(res_to, "timeout")

    def _run_listener_scenario(
        self,
        frames: list[tuple[tuple[int, int, float, bool], tuple[int, int, float, bool], tuple[float, float]]],
        on_armed=None,
        monitor_only: bool = False,
        suppressed_comp_addrs: set[int] | None = None,
    ):
        """Drive wait_for_player_blackout with scripted (player_state, bartender_state, luma) frames."""
        sc_status = 0x50000
        sc_drinker = 0x10000
        sc_player = 0x20000
        sc_bartender = 0x30000
        player_comp = 0xA0000
        player_outer = 0xB0000
        bartender_comp = 0xC0000
        bartender_outer = 0xD0000
        base = 0x140000000

        state = {"i": 0, "t": 100.0}

        class ScenarioReader(_MockReader):
            def get_static_class(self, name: str) -> int:
                return {
                    "BCS_DrinkerStatusComponent": sc_status,
                    "BCS_Drinker_Player": sc_player,
                    "BCS_Drinker_Bartender": sc_bartender,
                    "BCS_Drinker": sc_drinker,
                    "BCS_DeathCallWidget": 0,
                }.get(name, 0)

            def get_guobject_array_info(self) -> tuple[int, int]:
                return (0x600000, 6000)

            def read_u32(self, addr: int) -> int:
                if addr in (player_comp + 0x08, bartender_comp + 0x08):
                    return 0x2C0008
                return super().read_u32(addr)

            def read_u64(self, addr: int) -> int:
                if addr in (player_comp + 0x10, bartender_comp + 0x10):
                    return sc_status
                if addr == player_outer + 0x10:
                    return sc_player
                if addr == bartender_outer + 0x10:
                    return sc_bartender
                return super().read_u64(addr)

            def read_drinker_status(self, obj_addr: int, outer_addr: int) -> um.DrinkerStatusSnapshot:
                idx = min(state["i"], len(frames) - 1)
                p_st, b_st, _ = frames[idx]
                if obj_addr == player_comp:
                    cur, mx, pct, busted = p_st
                    out_cls = sc_player
                else:
                    cur, mx, pct, busted = b_st
                    out_cls = sc_bartender
                return um.DrinkerStatusSnapshot(
                    obj_addr=obj_addr,
                    outer_addr=outer_addr,
                    outer_class=out_cls,
                    alcohol_current=cur,
                    alcohol_max=mx,
                    alcohol_percent=pct,
                    busted=busted,
                    sealed_on_cheer=False,
                )

        reader = ScenarioReader(
            mem_u64={
                sc_player + 0x40: sc_drinker,
                sc_bartender + 0x40: sc_drinker,
                sc_drinker + 0x40: 0,
            },
            base=base,
        )

        def fake_pids(_name: str) -> list[int]:
            return [1234] if state["i"] < len(frames) else []

        def fake_sleep(dt: float) -> None:
            state["t"] += dt
            state["i"] += 1

        def fake_luma() -> tuple[float, float]:
            idx = min(state["i"], len(frames) - 1)
            return frames[idx][2]

        logs: list[str] = []
        with (
            mock.patch.object(ul, "find_pids_by_name", side_effect=fake_pids),
            mock.patch.object(ul, "get_module_base", return_value=base),
            mock.patch.object(ul, "UE5ProcessReader", return_value=reader),
            mock.patch.object(
                ul,
                "find_all_status_components",
                return_value=[
                    ("bartender", bartender_comp, bartender_outer, 0x2C0008),
                    ("player", player_comp, player_outer, 0x2C0008),
                ],
            ),
            mock.patch.object(ul.time, "monotonic", side_effect=lambda: state["t"]),
            mock.patch.object(ul.time, "sleep", side_effect=fake_sleep),
        ):
            res = ul.wait_for_player_blackout(
                process_name="Fake.exe",
                poll_interval_s=0.05,
                rescan_interval_s=1.0,
                bust_confirm_s=0.10,
                wait_for_black_screen=True,
                min_post_bust_delay_s=0.15,
                black_confirm_s=0.15,
                black_luma_threshold=14.0,
                black_max_luma_threshold=30.0,
                blackout_screen_timeout_s=5.0,
                sample_luma=fake_luma,
                on_armed=on_armed,
                suppressed_comp_addrs=suppressed_comp_addrs,
                monitor_only=monitor_only,
                log=logs.append,
            )
        return res, logs

    def test_victory_never_triggers(self) -> None:
        # Player stays at 6/10 (busted=False), bartender hits 15/15 (busted=True) even as screen goes black
        frames = [((6, 10, 0.6, False), (5, 15, 5 / 15, False), (80.0, 200.0))] * 4
        frames += [((6, 10, 0.6, False), (15, 15, 1.0, True), (5.0, 10.0))] * 10
        res, _ = self._run_listener_scenario(frames)
        self.assertIsNone(res)

    def test_simultaneous_draw_cancels_and_suppresses(self) -> None:
        # Unit check on evaluate_blackout_trigger draw_suppressed lifecycle
        tracker = ul.ComponentTracker()
        player_healthy = um.DrinkerStatusSnapshot(0x1, 0x2, 0x3, 4, 10, 0.4, False, False)
        self.assertIsNone(ul.evaluate_blackout_trigger(player_healthy, tracker, 1.0))
        self.assertTrue(tracker.armed)

        tracker.draw_suppressed = True
        player_busted = um.DrinkerStatusSnapshot(0x1, 0x2, 0x3, 10, 10, 1.0, True, False)
        self.assertIsNone(ul.evaluate_blackout_trigger(player_busted, tracker, 2.0, bust_confirm_s=0.10))
        self.assertIsNone(ul.evaluate_blackout_trigger(player_busted, tracker, 3.0, bust_confirm_s=0.10))

        # Returning to healthy state in next round clears draw_suppressed
        self.assertIsNone(ul.evaluate_blackout_trigger(player_healthy, tracker, 4.0))
        self.assertFalse(tracker.draw_suppressed)

        # End-to-end wait_for_player_blackout scenario: simultaneous draw + dark flicker must NOT trigger
        frames = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 3
        frames += [((10, 10, 1.0, True), (15, 15, 1.0, True), (5.0, 10.0))] * 10
        res, logs = self._run_listener_scenario(frames)
        self.assertIsNone(res)
        self.assertTrue(any("Draw detected" in line for line in logs))

    def test_delayed_draw_cancels_black_screen_wait(self) -> None:
        # Standalone wait_for_black_screen_guarded test: 100ms flicker + delayed draw on tick 3 cancels cleanly
        now_box = [0.0]
        tick = [0]
        lumas = [(5.0, 10.0), (5.0, 10.0), (5.0, 10.0), (5.0, 10.0), (5.0, 10.0)]

        def fake_luma() -> tuple[float, float]:
            return lumas[min(tick[0], len(lumas) - 1)]

        def should_cancel() -> str | None:
            if tick[0] >= 3:
                return "draw detected (bartender also busted)"
            return None

        def fake_sleep(dt: float) -> None:
            now_box[0] += dt
            tick[0] += 1

        logs: list[str] = []
        proceed = ul.wait_for_black_screen_guarded(
            sample_luma=fake_luma,
            should_cancel=should_cancel,
            min_delay_s=0.10,
            confirm_s=0.35,
            timeout_s=5.0,
            poll_s=0.05,
            clock_fn=lambda: now_box[0],
            sleep_fn=fake_sleep,
            log=logs.append,
        )
        self.assertFalse(proceed)
        self.assertTrue(any("Transition cancelled" in line for line in logs))

        # End-to-end scenario: player busts first -> bartender busts during wait -> cancelled, no trigger!
        frames_draw = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 2
        frames_draw += [((10, 10, 1.0, True), (10, 15, 0.66, False), (5.0, 10.0))] * 4
        frames_draw += [((10, 10, 1.0, True), (15, 15, 1.0, True), (5.0, 10.0))] * 12
        res_draw, logs_draw = self._run_listener_scenario(frames_draw)
        self.assertIsNone(res_draw)
        self.assertTrue(any("Transition cancelled" in line for line in logs_draw))

        # End-to-end scenario: solo player defeat + stable black screen triggers properly
        frames_loss = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 2
        frames_loss += [((10, 10, 1.0, True), (6, 15, 0.4, False), (80.0, 200.0))] * 5
        frames_loss += [((10, 10, 1.0, True), (6, 15, 0.4, False), (6.0, 15.0))] * 8
        res_loss, logs_loss = self._run_listener_scenario(frames_loss)
        self.assertIsNotNone(res_loss)
        self.assertTrue(any("Confirmed black screen" in line for line in logs_loss))

    def test_save_manager_backup_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local_dir = root / "Saved" / "SaveGames"
            usna_dir = root / "USNA" / "apps" / "4150720"
            backup_dir = root / "backup"
            local_dir.mkdir(parents=True)
            (local_dir / "Slot1.sav").write_bytes(b"PRE_BUST_SAVE")
            targets = [("local", local_dir), ("usna", usna_dir)]

            counts = sm.backup_saves(backup_dir, targets)
            self.assertEqual(counts["local"], 1)
            self.assertEqual(counts["usna"], 0)
            self.assertTrue(sm.has_backup(backup_dir, targets))

            # Simulate Game 1 overwriting SaveGames and creating USNA file after bust
            (local_dir / "Slot1.sav").write_bytes(b"DEFEAT_SAVE")
            (local_dir / "DefeatExtra.sav").write_bytes(b"EXTRA")
            usna_dir.mkdir(parents=True)
            (usna_dir / "state.bin").write_bytes(b"POST_BUST")

            sm.restore_saves(backup_dir, targets)
            self.assertEqual((local_dir / "Slot1.sav").read_bytes(), b"PRE_BUST_SAVE")
            self.assertFalse((local_dir / "DefeatExtra.sav").exists())
            self.assertFalse(usna_dir.exists())

            # Test GVAS IntProperty patcher (has_guid=0)
            prop = b"BadEndCount\x00" + struct.pack("<I", 12) + b"IntProperty\x00" + struct.pack("<iiB", 4, 0, 0) + struct.pack("<i", 3)
            patched, hits = sm.patch_gvas_int_property(prop, "BadEndCount", 0)
            self.assertEqual(hits, 1)
            self.assertEqual(struct.unpack_from("<i", patched, len(patched) - 4)[0], 0)

    def test_on_armed_callback_fires_once_before_bust(self) -> None:
        armed_calls: list[int] = []
        frames = [
            ((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0)),
            ((3, 10, 0.3, False), (0, 15, 0.0, False), (90.0, 200.0)),
            ((10, 10, 1.0, True), (4, 15, 0.27, False), (5.0, 10.0)),
        ] * 2
        frames_loss = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 2
        frames_loss += [((3, 10, 0.3, False), (4, 15, 0.27, False), (90.0, 200.0))] * 2
        frames_loss += [((10, 10, 1.0, True), (4, 15, 0.27, False), (6.0, 12.0))] * 12
        res, _ = self._run_listener_scenario(frames_loss, on_armed=lambda: armed_calls.append(1), monitor_only=False)
        self.assertIsNotNone(res)
        self.assertEqual(len(armed_calls), 1)

        # In monitor-only mode, backup hook must NOT fire
        mon_calls: list[int] = []
        self._run_listener_scenario(frames[:3], on_armed=lambda: mon_calls.append(1), monitor_only=True)
        self.assertEqual(mon_calls, [])

    def test_fam_9_states_and_17_buckshot_locales(self) -> None:
        states = ("idle", "greet", "aim", "drink", "smug", "hurt", "nervous", "cuffed", "defeat")
        for st in states:
            self.assertIn(st, efs.CLIP_PRESETS)
            sprite = ROOT_DIR / "assets" / "fam_dealer" / f"fam_{st}.png"
            if sprite.exists():
                self.assertGreater(sprite.stat().st_size, 0, f"Empty fam_{st}.png")

        from buckshot_patch.patch_rules import DEALER_FAM_BLOCK, PATCH_RULES
        dealer_gd = DEALER_FAM_BLOCK
        dialogue_gd = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/DialogueManager.gd"])
        self.assertIn("0.0102", dealer_gd)
        self.assertIn("0.52", dealer_gd)
        self.assertIn("_apply_fam_white_gloves", dealer_gd)
        self.assertIn("_play_fam_voice", dealer_gd)
        self.assertIn("blackout_fam_bags", dealer_gd)
        self.assertIn("_pick_fam_line", dealer_gd)
        self.assertIn("_replace_dealer_name_everywhere", dealer_gd)
        self.assertIn("_create_fam_atmosphere_material", dealer_gd)
        self.assertIn("blackout_fam_mat", dealer_gd)
        self.assertIn("blackout_fam_light", dealer_gd)
        self.assertIn("fract(UV * vec2(4.0, 4.0))", dealer_gd)
        self.assertIn('set_shader_parameter("tex_albedo"', dealer_gd)
        self.assertIn("BLACKOUT_FAM_ATMOSPHERE", dealer_gd)
        self.assertIn("sat_boost", dealer_gd)
        self.assertIn("depth_dim", dealer_gd)
        self.assertIn("MODELVIEW_NORMAL_MATRIX", dealer_gd)
        self.assertIn('"ФАММ"', dealer_gd)
        self.assertIn('"FAMM"', dealer_gd)
        self.assertIn("randf_range(1.65, 1.95)", dialogue_gd)
        self.assertIn("randf_range(1.30, 1.50)", dialogue_gd)
        self.assertIn("BLACKOUT_FAM_DIR", dialogue_gd)
        for st in states:
            self.assertIn(f'"{st}"', dealer_gd)

        locales = (
            "EN", "EE", "RU", "ES LATAM", "ES", "FR", "IT", "JA",
            "KO", "PL", "PT", "DE", "TR", "UA", "ZHS", "ZHT", "BR",
        )
        for loc in locales:
            self.assertIn(f'"{loc}": {{', dealer_gd, f"Missing locale block {loc}")

    def test_round_loop_scripts_and_launcher_env(self) -> None:
        from buckshot_patch.patch_rules import PATCH_RULES
        shotgun_gd = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/ShotgunShooting.gd"])
        round_gd = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/RoundManager.gd"])
        self.assertIn('"nervous"', shotgun_gd)
        self.assertIn('"cuffed"', shotgun_gd)
        self.assertIn('_play_fam_reaction("smug"', shotgun_gd)
        self.assertIn("BLACKOUT_RESULT_FILE", round_gd)
        self.assertIn('_blackout_report_result_and_exit("win")', round_gd)
        self.assertIn('_blackout_report_result_and_exit("lose")', round_gd)
        self.assertIn("create_timer(8.0", round_gd)

        cfg = launcher.load_config(ROOT_DIR / "config.json")
        self.assertTrue(cfg["games"]["drunken_goddess_reflux"].get("suspend_on_crossover"))
        self.assertTrue(callable(um.suspend_pids))
        self.assertTrue(callable(um.resume_pids))
        if os.name == "nt":
            sleeper = launcher.subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
            try:
                self.assertEqual(um.suspend_pids([sleeper.pid]), [sleeper.pid])
                self.assertEqual(um.resume_pids([sleeper.pid]), [sleeper.pid])
            finally:
                um.terminate_pids([sleeper.pid])
                sleeper.wait(timeout=3)

        captured: dict = {}
        with mock.patch.object(launcher.subprocess, "Popen") as popen_mock:
            popen_mock.return_value = mock.Mock(pid=12345)
            launcher.launch_buckshot_process(cfg, ROOT_DIR / "mods" / "buckshot_blackout.pck", result_file=None)
            captured["env_no_res"] = popen_mock.call_args.kwargs["env"]
            res_tmp = ROOT_DIR / "mods" / "_test_res_tmp.txt"
            launcher.launch_buckshot_process(cfg, ROOT_DIR / "mods" / "buckshot_blackout.pck", result_file=res_tmp)
            captured["env_with_res"] = popen_mock.call_args.kwargs["env"]
            if res_tmp.exists():
                res_tmp.unlink()

        self.assertNotIn("BLACKOUT_RESULT_FILE", captured["env_no_res"])
        self.assertEqual(captured["env_no_res"]["BLACKOUT_FAM_WHITE_GLOVES"], "1")
        self.assertEqual(captured["env_no_res"]["BLACKOUT_FAM_ATMOSPHERE"], "1")
        self.assertEqual(captured["env_no_res"]["BLACKOUT_SINGLE_ROUND"], "0")
        self.assertFalse(cfg["games"]["buckshot_roulette"]["single_round_roulette"])
        self.assertTrue(callable(launcher._auto_continue_game1_worker))
        self.assertIn("BLACKOUT_FAM_VOICE_DIR", captured["env_no_res"])
        self.assertTrue(captured["env_with_res"]["BLACKOUT_RESULT_FILE"].endswith("_test_res_tmp.txt"))

        # Verify wait_for_buckshot_result reads result before Buckshot process closes
        with tempfile.TemporaryDirectory() as tmp:
            res_path = Path(tmp) / "blackout_result.txt"
            res_path.write_text("lose", encoding="utf-8")
            fake_proc = mock.Mock()
            fake_proc.poll.return_value = None  # still running!
            outcome = launcher.wait_for_buckshot_result(fake_proc, res_path, poll_s=0.01)
            self.assertEqual(outcome, "lose")
            self.assertFalse(res_path.exists())

    def test_resumed_defeat_component_suppressed_until_healthy(self) -> None:
        # Simulates returning on 'lose' directly to Game 1's still-busted defeat screen (player_comp=0xA0000):
        # Must NOT immediately re-trigger mid-bust until player recovers / enters healthy round first.
        resumed_still_busted = [((10, 10, 1.0, True), (4, 15, 0.27, False), (5.0, 10.0))] * 15
        res_skip, _ = self._run_listener_scenario(resumed_still_busted, suppressed_comp_addrs={0xA0000})
        self.assertIsNone(res_skip)

        # Once a healthy round starts on that same component (0/10), suppression clears and next bust triggers cleanly!
        next_round = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 2
        next_round += [((10, 10, 1.0, True), (4, 15, 0.27, False), (6.0, 12.0))] * 12
        armed_calls: list[int] = []
        res_ok, _ = self._run_listener_scenario(
            next_round,
            on_armed=lambda: armed_calls.append(1),
            suppressed_comp_addrs={0xA0000},
        )
        self.assertIsNotNone(res_ok)
        self.assertEqual(armed_calls, [1])

    def test_public_path_resolver_handles_auto_and_foreign_paths(self) -> None:
        import path_resolver as pr

        foreign_cfg = {
            "games": {
                "drunken_goddess_reflux": {
                    "launcher_exe": r"Z:\NonExistentUser\PUKEY_GODDESS_SHOT_TRICK.exe",
                    "shipping_exe": "auto",
                    "local_appdata_saved": r"Z:\ForeignUser\AppData\Local\PUKEY_GODDESS_SHOT_TRICK\Saved",
                    "usna_appdata": "auto",
                },
                "buckshot_roulette": {
                    "exe_path": "auto",
                    "user_data_dir": "auto",
                },
            },
            "tools": {"ffmpeg_exe": "auto"},
        }
        resolved = pr.resolve_runtime_paths(foreign_cfg, ROOT_DIR)
        g1 = resolved["games"]["drunken_goddess_reflux"]
        br = resolved["games"]["buckshot_roulette"]
        self.assertEqual(Path(g1["local_appdata_saved"]).parts[-2:], ("PUKEY_GODDESS_SHOT_TRICK", "Saved"))
        self.assertFalse(g1["local_appdata_saved"].startswith("Z:"))
        self.assertEqual(Path(g1["usna_appdata"]).name, "USNA")
        self.assertEqual(Path(br["user_data_dir"]).name, "Buckshot Roulette")

    def test_pe64_signature_scanner_finds_shifted_ue5_rvas(self) -> None:
        # Build synthetic PE64 with .text at VA 0x1000 (raw 0x200) and .data at VA 0x2000..0x3000 (raw 0x600)
        e_lfanew = 0x80
        opt_size = 0xF0
        sec_off = e_lfanew + 24 + opt_size
        text_va, text_raw, text_sz = 0x1000, 0x200, 0x400
        data_va, data_vsz, data_raw, data_sz = 0x2000, 0x1000, 0x600, 0x200

        pe = bytearray(0x800)
        pe[:2] = b"MZ"
        struct.pack_into("<I", pe, 0x3C, e_lfanew)
        pe[e_lfanew : e_lfanew + 4] = b"PE\x00\x00"
        struct.pack_into("<H", pe, e_lfanew + 6, 2)
        struct.pack_into("<H", pe, e_lfanew + 20, opt_size)
        struct.pack_into("<8sIIII", pe, sec_off, b".text", text_sz, text_va, text_sz, text_raw)
        struct.pack_into("<8sIIII", pe, sec_off + 40, b".data", data_vsz, data_va, data_sz, data_raw)

        target_guobj = 0x2200
        target_fname = 0x2500

        # Emit GUObjectArray::IndexToObject site at text offset 0x20
        cur = text_raw + 0x20
        disp_num = target_guobj + 8 - (text_va + (cur - text_raw) + 6)
        pe[cur : cur + 2] = b"\x3b\x05"
        struct.pack_into("<i", pe, cur + 2, disp_num)
        cur += 6
        pe[cur : cur + 12] = b"\x7d\x1e\x8b\xc8\x0f\xb7\xc0\x48\xc1\xe9\x10\x48"
        cur += 12
        pe[cur : cur + 3] = b"\x8d\x14\x40"
        cur += 3
        disp_obj = target_guobj - (text_va + (cur - text_raw) + 7)
        pe[cur : cur + 3] = b"\x48\x8b\x05"
        struct.pack_into("<i", pe, cur + 3, disp_obj)

        # Emit FNamePool::Get() singleton pattern at text offset 0x100
        fcur = text_raw + 0x100
        pe[fcur : fcur + 2] = b"\x74\x09"
        fcur += 2
        d_p1 = target_fname - (text_va + (fcur - text_raw) + 7)
        pe[fcur : fcur + 3] = b"\x48\x8d\x05"
        struct.pack_into("<i", pe, fcur + 3, d_p1)
        fcur += 7
        pe[fcur : fcur + 2] = b"\xeb\x13"
        fcur += 2
        d_p2 = target_fname - (text_va + (fcur - text_raw) + 7)
        pe[fcur : fcur + 3] = b"\x48\x8d\x0d"
        struct.pack_into("<i", pe, fcur + 3, d_p2)
        fcur += 7
        pe[fcur : fcur + 5] = b"\xe8\x00\x00\x00\x00"

        gu_cands, fn_cands = um.discover_ue5_rvas_from_pe_bytes(bytes(pe))
        self.assertEqual(gu_cands, [target_guobj])
        self.assertEqual(fn_cands, [target_fname])

    def test_dynamic_uclass_discovery_with_shifted_rvas(self) -> None:
        base = 0x140000000
        shifted_guobj = 0x2200
        shifted_fname = 0x2500
        block0 = 0x700000
        objects_ptr = 0x600000
        chunk0_ptr = 0x610000

        names = [
            "BlueprintGeneratedClass",
            "Class",
            "BCS_DrinkerStatusComponent",
            "BCS_Drinker_Player",
            "BCS_Drinker_Bartender",
            "BCS_Drinker",
            "BCS_DeathCallWidget",
        ]
        block_buf = bytearray(0x400)
        comp_indices: dict[str, int] = {}
        cursor = 0x20
        for name in names:
            raw = name.encode("ascii")
            struct.pack_into("<H", block_buf, cursor, len(raw) << 6)
            block_buf[cursor + 2 : cursor + 2 + len(raw)] = raw
            comp_indices[name] = cursor // 2
            cursor = (cursor + 2 + len(raw) + 3) & ~1

        # Build UObjects in chunk0 (24 bytes per FUObjectItem)
        uclass_addr = 0x800100
        bp_cls_decoy = 0x800200
        class_addrs = {
            "BCS_DrinkerStatusComponent": 0x800300,
            "BCS_Drinker_Player": 0x800400,
            "BCS_Drinker_Bartender": 0x800500,
            "BCS_Drinker": 0x800600,
            "BCS_DeathCallWidget": 0x800700,
        }
        all_objs: list[tuple[int, int, str]] = [
            (bp_cls_decoy, bp_cls_decoy, "BlueprintGeneratedClass"),
            (uclass_addr, uclass_addr, "Class"),
        ] + [(addr, uclass_addr, cname) for cname, addr in class_addrs.items()]

        chunk_buf = bytearray(len(all_objs) * 24)
        blobs: dict[int, bytes] = {block0: bytes(block_buf)}
        for idx, (addr, cls_ptr, cname) in enumerate(all_objs):
            struct.pack_into("<Q", chunk_buf, idx * 24 + 8, addr)
            hdr = bytearray(32)
            struct.pack_into("<IiQII", hdr, 8, 0x1, idx, cls_ptr, comp_indices[cname], 0)
            blobs[addr] = bytes(hdr)
        blobs[chunk0_ptr] = bytes(chunk_buf)

        blobs[base + shifted_guobj + 8] = struct.pack("<i", len(all_objs))
        blobs[objects_ptr] = struct.pack("<Q", chunk0_ptr)

        class DynamicMock(_MockReader):
            discover_uclasses = um.UE5ProcessReader.discover_uclasses
            resolve_required_classes = um.UE5ProcessReader.resolve_required_classes

        mock = DynamicMock(
            base=base,
            mem_u64={
                base + shifted_guobj: objects_ptr,
                base + shifted_fname + 0x10: block0,
            },
            blobs=blobs,
        )
        mock.rva_guobject_array = shifted_guobj
        mock.rva_fname_pool = um.RVA_FNAMEPOOL  # deliberately wrong until calibrated dynamically
        mock._fname_pool_candidates = [shifted_fname, um.RVA_FNAMEPOOL]
        mock.uclass_cache = {}

        resolved = mock.resolve_required_classes(
            ("BCS_DrinkerStatusComponent", "BCS_Drinker_Player", "BCS_Drinker_Bartender", "BCS_Drinker"),
            ("BCS_DeathCallWidget",),
        )
        self.assertEqual(resolved, class_addrs)
        self.assertEqual(mock.rva_fname_pool, shifted_fname)
        self.assertEqual(mock.fname_blocks_offset, 0x10)

    def test_access_denied_fails_fast_without_60s_wait(self) -> None:
        now_box = [100.0]

        def fake_sleep(dt: float) -> None:
            now_box[0] += dt

        with (
            mock.patch.object(ul, "find_pids_by_name", return_value=[4242]),
            mock.patch.object(ul, "get_module_base", return_value=None),
            mock.patch.object(ul, "get_module_base_with_error", return_value=(None, 5)),
            mock.patch.object(ul.time, "monotonic", side_effect=lambda: now_box[0]),
            mock.patch.object(ul.time, "sleep", side_effect=fake_sleep),
        ):
            with self.assertRaises(PermissionError) as ctx:
                ul.wait_for_player_blackout("FakeGame.exe", startup_timeout_s=60.0, log=lambda _: None)

        self.assertIn("Access denied", str(ctx.exception))
        if sys.platform.startswith("win"):
            self.assertIn("WinError 5", str(ctx.exception))
            self.assertIn("Administrator", str(ctx.exception))
        else:
            self.assertIn("ptrace", str(ctx.exception))
        self.assertLess(now_box[0] - 100.0, 5.0)

    def test_path_resolver_discovers_pukey_goddess_shot_variant(self) -> None:
        import path_resolver as pr

        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp) / "BlackoutRoulette"
            fake_root.mkdir()
            g1_dir = Path(tmp) / "PUKEY GODDESS SHOT"
            boot_exe = g1_dir / "PUKEY_GODDESS_SHOT_TRICK.exe"
            ship_exe = g1_dir / "PUKEY_GODDESS_SHOT_TRICK" / "Binaries" / "Win64" / "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
            ship_exe.parent.mkdir(parents=True)
            boot_exe.write_bytes(b"MZ")
            ship_exe.write_bytes(b"MZ")

            with mock.patch.object(pr, "get_steam_library_dirs", return_value=[]):
                found_boot, found_ship = pr.find_drunken_goddess_paths(fake_root)
            self.assertEqual(found_boot, boot_exe)
            self.assertEqual(found_ship, ship_exe)

    def test_linux_maps_module_base_parser(self) -> None:
        maps = (
            "7f00-7f01 r--p 00000000 08:01 42 /games/Other.exe\n"
            "100200000-100201000 rw-p 00000000 08:01 43 "
            "/games/PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe\n"
            "140000000-140001000 r--p 00000000 08:01 43 "
            "/games/PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe\n"
            "140001000-140002000 r-xp 00001000 08:01 43 "
            "/games/PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe\n"
        )
        self.assertEqual(
            um.parse_linux_maps_module_base(maps, "pukey_goddess_shot_trick-win64-shipping.exe"),
            0x140000000,
        )
        self.assertIsNone(um.parse_linux_maps_module_base(maps, "missing.dll"))

    def test_linux_maps_ignores_nonzero_offset_mappings(self) -> None:
        maps = (
            "100200000-100201000 rw-p 00001000 08:01 43 /games/Game.exe\n"
            "100300000-100301000 rw-p 00002000 08:01 43 /games/Game.exe\n"
        )
        self.assertIsNone(um.parse_linux_maps_module_base(maps, "Game.exe"))

    def test_linux_maps_rejects_header_only_relay_mapping(self) -> None:
        maps = (
            "100200000-100201000 r--p 00000000 08:01 43 /games/Game.exe\n"
            "100201000-100300000 rw-p 00000000 00:00 0\n"
        )
        self.assertIsNone(um.parse_linux_maps_module_base(maps, "Game.exe"))
        maps_with_text = maps.replace(
            "100201000-100300000 rw-p 00000000 00:00 0",
            "100201000-100300000 r-xp 00000000 00:00 0",
        )
        self.assertEqual(um.parse_linux_maps_module_base(maps_with_text, "Game.exe"), 0x100200000)

    def test_linux_maps_path_for_image_base(self) -> None:
        maps = (
            "10000000-10001000 rw-p 00000000 08:01 43 /games/Other.exe\n"
            "140000000-140001000 r--p 00000000 08:01 43 /games/Game.exe\n"
            "140001000-140002000 r-xp 00001000 08:01 43 /games/Game.exe\n"
        )
        self.assertEqual(um.parse_linux_maps_path_for_base(maps, 0x140000000), Path("/games/Game.exe"))
        self.assertEqual(um.parse_linux_maps_path_for_base(maps, 0x10000000), Path("/games/Other.exe"))
        self.assertIsNone(um.parse_linux_maps_path_for_base(maps, 0x20000000))

    def test_linux_comm_truncation_matching(self) -> None:
        self.assertTrue(um._linux_comm_matches("pukey_goddess_s", "pukey_goddess_shot_trick-win64-shipping.exe"))
        self.assertTrue(um._linux_comm_matches("buckshot roulet", "buckshot roulette.x86_64"))
        self.assertFalse(um._linux_comm_matches("steam.exe", "buckshot roulette.x86_64"))
        self.assertFalse(um._linux_comm_matches("python3", "buckshot roulette.x86_64"))

    def test_newest_pids_first_uses_process_start_time(self) -> None:
        starts = {11: 100, 22: 300, 33: 200}
        with (
            mock.patch.object(um, "IS_LINUX", True),
            mock.patch.object(um, "linux_pid_start_time", side_effect=lambda pid: starts.get(pid, -1)),
        ):
            self.assertEqual(um.newest_pids_first([11, 22, 33]), [22, 33, 11])

    def test_wine_path_conversion(self) -> None:
        from platform_compat import IS_WINDOWS, game_visible_path, to_wine_path

        self.assertEqual(game_visible_path("/tmp/blackout.pck", native=True), "/tmp/blackout.pck")
        if IS_WINDOWS:
            self.assertEqual(game_visible_path("mods/blackout.pck", native=False), "mods/blackout.pck")
            self.skipTest("POSIX-specific Wine Z: path mapping")
        wine_path = to_wine_path("/home/user/game mods/blackout.pck")
        self.assertEqual(wine_path, "Z:\\home\\user\\game mods\\blackout.pck")

    def test_linux_window_title_lookup_uses_xdotool(self) -> None:
        import platform_compat as pc

        with (
            mock.patch.object(pc, "IS_LINUX", True),
            mock.patch.object(pc, "_xdotool_available", return_value=True),
            mock.patch.object(pc, "_wmctrl_available", return_value=False),
            mock.patch.object(pc, "_run_quiet", return_value="52428802\n") as run,
        ):
            self.assertEqual(pc.find_visible_window_by_title("Buckshot"), 52428802)
        run.assert_called_once_with(["xdotool", "search", "--name", "Buckshot"])

    def test_find_target_window_falls_back_to_title_lookup(self) -> None:
        import overlay as ov

        with (
            mock.patch.object(ov, "find_visible_window_for_pid", return_value=None),
            mock.patch.object(ov, "find_visible_window_by_title", return_value=424242) as by_title,
        ):
            self.assertEqual(ov.find_target_window([11, 22], "Buckshot"), 424242)
            self.assertIsNone(ov.find_target_window([], ""))
        by_title.assert_called_once_with("Buckshot", ignore_minimized=False)

    def test_find_target_window_prefers_pid_match(self) -> None:
        import overlay as ov

        with (
            mock.patch.object(ov, "find_visible_window_for_pid", return_value=777),
            mock.patch.object(ov, "find_visible_window_by_title", return_value=424242) as by_title,
        ):
            self.assertEqual(ov.find_target_window([11], "Buckshot"), 777)
        by_title.assert_not_called()

    def test_config_normalizes_windows_relative_paths_on_posix(self) -> None:
        import path_resolver as pr

        if pr.IS_WINDOWS:
            self.skipTest("POSIX-specific path normalization")
        cfg = json.loads((ROOT_DIR / "config.example.json").read_text(encoding="utf-8"))
        cfg["games"]["buckshot_roulette"]["patched_pck_path"] = "mods\\buckshot_blackout.pck"
        cfg["transition"]["audio_file"] = "assets\\transition.wav"
        with (
            mock.patch.object(pr, "get_steam_library_dirs", return_value=[]),
            mock.patch.object(pr, "find_drunken_goddess_paths", return_value=(None, None)),
            mock.patch.object(pr, "find_buckshot_exe", return_value=None),
            mock.patch.object(pr, "find_proton_path", return_value=None),
            mock.patch.object(pr, "find_ffmpeg_exe", return_value=None),
        ):
            resolved = pr.resolve_runtime_paths(cfg, ROOT_DIR)
        self.assertEqual(resolved["games"]["buckshot_roulette"]["patched_pck_path"], "mods/buckshot_blackout.pck")
        self.assertEqual(resolved["transition"]["audio_file"], "assets/transition.wav")

    def test_find_buckshot_exe_prefers_platform_build(self) -> None:
        import path_resolver as pr

        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp)
            base = lib / "steamapps" / "common" / "Buckshot Roulette"
            (base / "Buckshot Roulette_windows").mkdir(parents=True)
            (base / "Buckshot Roulette_linux").mkdir(parents=True)
            win_exe = base / "Buckshot Roulette_windows" / "Buckshot Roulette.exe"
            linux_exe = base / "Buckshot Roulette_linux" / "Buckshot Roulette.x86_64"
            win_exe.write_bytes(b"MZ")
            linux_exe.write_bytes(b"\x7fELF")
            with mock.patch.object(pr, "get_steam_library_dirs", return_value=[lib]):
                found = pr.find_buckshot_exe()
            expected = win_exe if pr.IS_WINDOWS else linux_exe
            self.assertEqual(found, expected)

    def test_game_command_sets_steam_appid_and_relaunch_grace_reattaches(self) -> None:
        with (
            mock.patch.object(launcher, "IS_LINUX", False),
            mock.patch.object(launcher, "IS_WINDOWS", True),
            mock.patch.dict(launcher.os.environ, {}, clear=True),
        ):
            cmd, env = launcher._game_command({}, Path("Game.exe"), ["-culture=ru"], 4150720)
        self.assertEqual(cmd, ["Game.exe", "-culture=ru"])
        self.assertEqual(env["SteamAppId"], "4150720")
        self.assertEqual(env["SteamGameId"], "4150720")

        # Simulate SteamAPI_RestartAppIfNecessary closing initial PID (100) for 2s then spawning PID (200)
        now_box = [0.0]
        pid_seq = iter([[100], [100], [], [], [], [200], [200]])

        class FakeReader:
            def __init__(self, pid: int, _base: int) -> None:
                self.pid = pid
                self.rva_guobject_array = um.RVA_GUOBJECTARRAY_OBJECTS
                self.rva_fname_pool = um.RVA_FNAMEPOOL
                self.discovery_mode = "signature"
                self.fname_blocks_offset = 0x10

            def resolve_runtime_rvas(self) -> tuple[int, int]:
                return self.rva_guobject_array, self.rva_fname_pool

            def get_guobject_array_info(self) -> tuple[int, int]:
                return (0x600000, 6000)

            def resolve_required_classes(self, *_args) -> dict[str, int]:
                return {
                    "BCS_DrinkerStatusComponent": 0x10,
                    "BCS_Drinker_Player": 0x20,
                    "BCS_Drinker_Bartender": 0x30,
                    "BCS_Drinker": 0x40,
                }

            def detect_superstruct_offset(self, *_args) -> int:
                return 0x40

            def calibrate_drinker_status_offsets(self, *_args) -> dict[str, int]:
                return dict(um.DEFAULT_DRINKER_STATUS_OFFSETS)

            def close(self) -> None:
                pass

        attached_pids: list[int] = []

        def make_reader(pid: int, base: int) -> FakeReader:
            attached_pids.append(pid)
            return FakeReader(pid, base)

        def fake_sleep(dt: float) -> None:
            now_box[0] += dt

        with (
            mock.patch.object(ul, "find_pids_by_name", side_effect=lambda _: next(pid_seq, [])),
            mock.patch.object(ul, "get_module_base", return_value=0x140000000),
            mock.patch.object(ul, "UE5ProcessReader", side_effect=make_reader),
            mock.patch.object(ul, "find_all_status_components", return_value=[]),
            mock.patch.object(ul.time, "monotonic", side_effect=lambda: now_box[0]),
            mock.patch.object(ul.time, "sleep", side_effect=fake_sleep),
        ):
            res = ul.wait_for_player_blackout("Fake.exe", startup_timeout_s=5.0, log=lambda _: None)

        self.assertIsNone(res)
        self.assertEqual(attached_pids, [100, 200])


    def test_launch_args_from_config_are_respected(self) -> None:
        cfg = json.loads((ROOT_DIR / "config.example.json").read_text(encoding="utf-8"))
        cfg["games"]["buckshot_roulette"]["exe_path"] = "Buckshot Roulette.exe"
        cfg["games"]["buckshot_roulette"]["launch_args"] = ["--windowed", "--main-pack", "old.pck"]
        cfg["games"]["buckshot_roulette"]["fam_brightness"] = 1.15
        cfg["games"]["buckshot_roulette"]["fam_saturation"] = 1.75
        with (
            mock.patch.object(launcher, "IS_LINUX", False),
            mock.patch.object(launcher, "IS_WINDOWS", True),
            mock.patch.object(launcher.subprocess, "Popen") as popen_mock,
        ):
            popen_mock.return_value = mock.Mock(pid=999)
            pck = ROOT_DIR / "mods" / "buckshot_blackout.pck"
            launcher.launch_buckshot_process(cfg, pck, result_file=None)
            cmd = popen_mock.call_args.args[0]
            env = popen_mock.call_args.kwargs["env"]
        self.assertIn("--windowed", cmd)
        self.assertNotIn("--fullscreen", cmd)
        self.assertIn(str(pck), cmd)
        self.assertIn("--blackout-crossover", cmd)
        self.assertEqual(env["BLACKOUT_FAM_BRIGHTNESS"], "1.15")
        self.assertEqual(env["BLACKOUT_FAM_SATURATION"], "1.75")

    def test_save_manager_preserves_destination_on_copy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "backup_local"
            dst = root / "live_local"
            src.mkdir()
            dst.mkdir()
            (src / "Slot1.sav").write_bytes(b"NEW")
            (dst / "Slot1.sav").write_bytes(b"ORIGINAL")

            with mock.patch.object(sm.shutil, "copy2", side_effect=PermissionError("locked")):
                with self.assertRaises(PermissionError):
                    sm._sync_tree(src, dst)
            # Original saves must remain intact after failed copy
            self.assertEqual((dst / "Slot1.sav").read_bytes(), b"ORIGINAL")

    def test_patch_rules_wav_bitdepth_and_single_round_guard(self) -> None:
        from buckshot_patch.patch_rules import DEALER_FAM_BLOCK, ROUND_SINGLE_WIN_BLOCK

        self.assertIn("bits_per_sample != 8 and bits_per_sample != 16", DEALER_FAM_BLOCK)
        self.assertIn('OS.get_environment("BLACKOUT_SINGLE_ROUND") == "1"', ROUND_SINGLE_WIN_BLOCK)

    def test_fam_dialogue_context_integrity_and_hooks(self) -> None:
        import ast
        import re
        from buckshot_patch.patch_rules import DEALER_FAM_BLOCK, PATCH_RULES

        m = re.search(
            r"var blackout_fam_lines : Dictionary = (\{.*?\n\})\n\nfunc _ready",
            DEALER_FAM_BLOCK,
            re.S,
        )
        self.assertIsNotNone(m)
        fam_lines = ast.literal_eval(m.group(1))
        fb_m = re.search(r"var fallback_map : Dictionary = (\{.*?\n\t\})", DEALER_FAM_BLOCK, re.S)
        self.assertIsNotNone(fb_m)
        fb_map = ast.literal_eval(fb_m.group(1))

        # EN & RU must have full contextual event pools with crisp lines and zero duplicates
        expected_events = {
            "greet", "aim", "shoot_player", "shoot_player_sawed", "shoot_self",
            "hurt", "dealer_self_live", "dealer_meds_bad", "dealer_meds_good",
            "smug", "player_hit", "player_self_live", "player_meds_bad",
            "player_low_hp", "player_defeat", "dealer_dodge", "player_blank_dealer",
            "player_blank_self", "dealer_miss", "player_grab", "nervous",
            "cuffed", "cuff_break", "cuff_player", "steal_item",
            "drink", "use_cigs", "use_meds", "use_glass", "use_saw",
            "use_phone", "use_inverter", "wire_cut", "final_show_repeat",
            "no_space", "defeat",
        }
        for loc in ("EN", "RU"):
            self.assertEqual(set(fam_lines[loc].keys()), expected_events)
            for ev, arr in fam_lines[loc].items():
                self.assertTrue(len(arr) >= 1, f"Empty {loc}.{ev}")
                self.assertEqual(len(arr), len(set(arr)), f"Duplicate in {loc}.{ev}")

        # All 17 locales must be valid, crisp (<= 64 chars), and never map cigs/meds/saw to drink
        for loc, evs in fam_lines.items():
            for ev, arr in evs.items():
                for line in arr:
                    self.assertTrue(line.strip(), f"Blank line in {loc}.{ev}")
                    self.assertLessEqual(len(line), 64, f"Too long line in {loc}.{ev}: {line}")
                    self.assertNotIn('"', line)
                    self.assertNotIn("\n", line)
            for key in expected_events:
                if key not in evs:
                    self.assertIn(key, fb_map, f"Unmapped fallback key {loc}.{key}")
                    mapped = fb_map[key]
                    if mapped != "":
                        self.assertIn(mapped, evs, f"Fallback target missing: {loc}.{key}->{mapped}")
                        if key in ("use_cigs", "use_meds", "use_saw", "use_glass", "use_phone", "use_inverter"):
                            self.assertNotEqual(mapped, "drink", f"{key} must not fall back to beer lines")

        # Verify key bug fixes in patch rules
        dealer_rules = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/DealerIntelligence.gd"])
        dialogue_rules = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/DialogueManager.gd"])
        self.assertIn('"use_cigs"', dealer_rules)
        self.assertIn('"use_meds"', dealer_rules)
        self.assertIn('"use_saw"', dealer_rules)
        self.assertIn('"use_inverter"', dealer_rules)
        self.assertIn('"cuff_player"', dealer_rules)
        self.assertIn('"cuff_break"', dealer_rules)
        self.assertIn('"steal_item"', dealer_rules)
        self.assertIn('"shoot_player_sawed"', dealer_rules)
        self.assertNotIn('dealerWantsToUse == "beer" or dealerWantsToUse == "cigarettes"', dealer_rules)
        self.assertNotIn('if blackout_fam_sprite != null:\n\t\t_hide_original_dealer_meshes()\n\t\t_play_fam_reaction("hurt"', dealer_rules)
        self.assertIn("res://scripts/ItemInteraction.gd", PATCH_RULES)
        self.assertIn("res://scripts/MedicineManager.gd", PATCH_RULES)
        self.assertIn("res://scripts/HealthCounter.gd", PATCH_RULES)
        self.assertIn("res://scripts/DefibCutter.gd", PATCH_RULES)
        self.assertIn("res://scripts/ItemManager.gd", PATCH_RULES)
        # DialogueManager must size backdrop from measured font metrics without resetting scale
        self.assertNotIn("if(dialogueUI_backdrop.scale != origscale_backdrop): dialogueUI_backdrop.scale = origscale_backdrop", dialogue_rules)
        self.assertNotIn("else: dialogueUI_backdrop.scale = origscale_backdrop", dialogue_rules)
        self.assertIn("font.get_string_size", dialogue_rules)
        self.assertIn("dialogueUI_backdrop.scale = Vector2.ONE", dialogue_rules)
        self.assertIn("blackout_orig_backdrop_size", dialogue_rules)
        self.assertIn("dialogueUI_backdrop.size = Vector2.ZERO", dialogue_rules)
        self.assertIn("use_glass", dialogue_rules)
        self.assertNotIn("♡", DEALER_FAM_BLOCK)
        self.assertIn('blackout_prev_hp_opp <= 0 and blackout_fam_last_line_event == "defeat"', DEALER_FAM_BLOCK)
        round_rules = "\n".join(p for _, _, p in PATCH_RULES["res://scripts/RoundManager.gd"])
        self.assertIn('dealerAI.blackout_fam_last_line_event != "defeat"', round_rules)

        # Confirm end-to-end rule application if Buckshot Roulette.exe is installed locally
        cfg = launcher.load_config(ROOT_DIR / "config.json")
        br_exe = Path(cfg["games"]["buckshot_roulette"]["exe_path"])
        if br_exe.is_file():
            sys.path.insert(0, str(ROOT_DIR / "tools"))
            from pck_patcher import parse_embedded_pck
            from buckshot_patch.patch_rules import apply_script_patches
            _, _, _, _, entries = parse_embedded_pck(br_exe)
            emap = {e["path"]: e for e in entries}
            with br_exe.open("rb") as f:
                for res_path in PATCH_RULES:
                    e = emap[res_path]
                    f.seek(e["abs_offset"])
                    orig = f.read(e["size"]).decode("utf-8")
                    patched = apply_script_patches(res_path, orig)
                    self.assertNotEqual(patched, orig, f"Patch made no change to {res_path}")

    def test_crossover_resumes_game1_on_launch_error(self) -> None:
        cfg = launcher.load_config(ROOT_DIR / "config.json")
        resumed: list[tuple[list[int], list[int]]] = []

        def fake_overlay(**kwargs):
            kwargs["on_blackout_reached"]()

        with (
            mock.patch.object(launcher, "_find_game1_monitor_rect", return_value=None),
            mock.patch.object(launcher, "suspend_game1", return_value=([111], [222])),
            mock.patch.object(launcher, "launch_buckshot_process", side_effect=OSError("boom")),
            mock.patch.object(launcher, "run_transition_overlay", side_effect=fake_overlay),
            mock.patch.object(launcher, "resume_game1", side_effect=lambda s, b: resumed.append((s, b))),
        ):
            with self.assertRaises(OSError):
                launcher.run_crossover_transition(
                    cfg,
                    ROOT_DIR / "mods" / "buckshot_blackout.pck",
                    ROOT_DIR / "assets" / "transition.wav",
                    handle_game1=True,
                )
        self.assertEqual(resumed, [([111], [222])])

    def test_return_transition_prefers_newest_game1_pid(self) -> None:
        cfg = launcher.load_config(ROOT_DIR / "config.json")
        captured_getter = {}

        def fake_overlay(**kwargs):
            captured_getter["fn"] = kwargs["target_pid_getter"]

        with (
            mock.patch.object(launcher, "_find_buckshot_monitor_rect", return_value=None),
            mock.patch.object(launcher, "_find_game1_monitor_rect", return_value=None),
            mock.patch.object(launcher, "run_transition_overlay", side_effect=fake_overlay),
            mock.patch.object(launcher, "find_pids_by_name", return_value=[100, 200]),
            mock.patch.object(launcher, "newest_pids_first", return_value=[200, 100]),
        ):
            launcher.run_return_to_game1_transition(cfg, lambda: None)
            self.assertEqual(captured_getter["fn"](), 200)

    def test_overlay_controller_creates_per_screen_fullscreen_windows(self) -> None:
        from PyQt6.QtCore import QRect
        import overlay as ov

        class _FakeSignal:
            def __init__(self) -> None:
                self.slots: list = []

            def connect(self, fn) -> None:
                self.slots.append(fn)

            def disconnect(self, fn) -> None:
                if fn in self.slots:
                    self.slots.remove(fn)

        class _FakeScreen:
            def __init__(self, rect: QRect, dpr: float = 1.0) -> None:
                self._rect = rect
                self._dpr = dpr
                self.geometryChanged = _FakeSignal()
                self.physicalDotsPerInchChanged = _FakeSignal()

            def geometry(self) -> QRect:
                return self._rect

            def devicePixelRatio(self) -> float:
                return self._dpr

        class _FakeApp:
            def __init__(self) -> None:
                self.screenAdded = _FakeSignal()
                self.screenRemoved = _FakeSignal()

        created: list = []

        class _FakeOverlayWin:
            def __init__(self, bg_hex: str = "#000000", screen=None) -> None:
                self.bg_hex = bg_hex
                self.target_screen = screen
                self.bound_geometry = QRect(screen.geometry()) if screen is not None else QRect()
                self.opacity = 0.0
                self.fullscreen_calls = 0
                self.raise_calls = 0
                self.closed = False
                created.append(self)

            def bind_to_screen(self, screen=None) -> None:
                self.target_screen = screen
                if screen is not None:
                    self.bound_geometry = QRect(screen.geometry())

            def setWindowOpacity(self, val: float) -> None:
                self.opacity = val

            def show_fullscreen_topmost(self) -> None:
                self.fullscreen_calls += 1

            def raise_topmost(self) -> None:
                self.raise_calls += 1

            def hide(self) -> None:
                pass

            def close(self) -> None:
                self.closed = True

            def deleteLater(self) -> None:
                pass

        scr0 = _FakeScreen(QRect(0, 0, 1707, 1067), dpr=1.5)
        scr1 = _FakeScreen(QRect(294, 1600, 1920, 1080), dpr=1.0)
        app = _FakeApp()
        screens_box = [[scr0, scr1]]

        with (
            mock.patch.object(ov, "BlackoutOverlayWindow", _FakeOverlayWin),
            mock.patch.object(ov.QGuiApplication, "screens", side_effect=lambda: screens_box[0]),
            mock.patch.object(ov.QGuiApplication, "primaryScreen", return_value=scr0),
        ):
            # Default / single-game monitor leaves secondary monitor untouched
            single = ov._BlackoutOverlayController(app=app, bg_hex="#000000", target_screens=[scr0])
            single.show_all()
            self.assertEqual(len(single.windows), 1)
            self.assertIs(single.windows[0].target_screen, scr0)
            single.close_all()

            created.clear()
            # Both monitors targeted (e.g. Game 1 on scr1 and Buckshot on scr0)
            ctrl = ov._BlackoutOverlayController(app=app, bg_hex="#000000", target_screens=[scr0, scr1])
            ctrl.show_all()
            self.assertEqual(len(ctrl.windows), 2)
            self.assertEqual([w.bound_geometry for w in ctrl.windows], [QRect(0, 0, 1707, 1067), QRect(294, 1600, 1920, 1080)])
            self.assertTrue(all(w.fullscreen_calls == 1 for w in ctrl.windows))

            ctrl.set_opacity(0.75)
            self.assertEqual([w.opacity for w in ctrl.windows], [0.75, 0.75])

            # Resolution change on primary screen triggers re-bind and fullscreen update
            scr0._rect = QRect(0, 0, 2560, 1600)
            ctrl.sync_screens(force_show=False)
            self.assertEqual(ctrl.windows[0].bound_geometry, QRect(0, 0, 2560, 1600))
            self.assertEqual(ctrl.windows[0].fullscreen_calls, 2)
            self.assertEqual(ctrl.windows[1].fullscreen_calls, 1)

            # Monitor unplug closes stale window cleanly
            screens_box[0] = [scr0]
            ctrl.sync_screens(force_show=False)
            self.assertEqual(len(ctrl.windows), 1)
            self.assertTrue(created[1].closed)
            ctrl.close_all()

            # Mixed-DPI target screen resolution tests
            screens_box[0] = [_FakeScreen(QRect(0, 0, 1707, 1067), dpr=1.5), scr1]
            scr_a = screens_box[0][0]
            with mock.patch.object(ov.QGuiApplication, "primaryScreen", return_value=scr_a):
                resolved_primary = ov.resolve_target_screens(
                    target_monitor_rects=[(0, 0, 2560, 1600)],
                    include_primary_screen=True,
                )
                self.assertEqual(resolved_primary, [scr_a])

                resolved_secondary = ov.resolve_target_screens(
                    target_monitor_rects=[(294, 1600, 2214, 2680)],
                    target_screen_indices=[1],
                    include_primary_screen=False,
                )
                self.assertEqual(resolved_secondary, [scr1])

                resolved_split = ov.resolve_target_screens(
                    target_monitor_rects=[(294, 1600, 2214, 2680)],
                    include_primary_screen=True,
                )
                self.assertEqual(resolved_split, [scr1, scr_a])

        self.assertEqual(launcher._extract_godot_screen_index(["--fullscreen", "--screen", "1"]), 1)
        self.assertEqual(launcher._extract_godot_screen_index(["--screen=2"]), 2)
        self.assertIsNone(launcher._extract_godot_screen_index(["--fullscreen"]))

    def test_platform_compat_raise_topmost_fullscreen_snaps_mismatched_rect(self) -> None:
        import platform_compat as pc

        if not pc.IS_WINDOWS or pc.wt is None or pc._MONITORINFO is None:
            self.skipTest("Windows-specific HWND monitor clamping")

        swp_calls: list[tuple] = []

        class _FakeUser32:
            def MonitorFromWindow(self, hwnd, flags):
                return 0x1001

            def GetMonitorInfoW(self, hmon, mi_ptr):
                mi = mi_ptr._obj
                mi.rcMonitor = pc.wt.RECT(0, 0, 2560, 1600)
                return 1

            def GetWindowRect(self, hwnd, rect_ptr):
                r = rect_ptr._obj
                r.left, r.top, r.right, r.bottom = rect_box[0]
                return 1

            def SetWindowPos(self, hwnd, after, x, y, cx, cy, flags):
                swp_calls.append((hwnd, x, y, cx, cy, flags))
                return 1

        rect_box = [(0, 0, 2214, 2680)]
        with mock.patch.object(pc, "user32", _FakeUser32()):
            pc.raise_topmost_fullscreen_window(12345)
            self.assertEqual(swp_calls[-1], (12345, 0, 0, 2560, 1600, pc._SWP_NOACTIVATE))

            rect_box[0] = (0, 0, 2560, 1600)
            pc.raise_topmost_fullscreen_window(12345)
            self.assertEqual(
                swp_calls[-1],
                (12345, 0, 0, 0, 0, pc._SWP_NOMOVE | pc._SWP_NOSIZE | pc._SWP_NOACTIVATE),
            )

    def test_post_bust_state_reset_proceeds_instead_of_cancelling(self) -> None:
        # Player busts while screen stays bright (> luma threshold), then after min_post_bust_delay_s
        # Game 1 resets AlcoholCurrent/bBusted for the next scene; must proceed immediately instead of cancelling.
        frames = [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 2
        frames += [((10, 10, 1.0, True), (4, 15, 0.27, False), (80.0, 180.0))] * 7
        frames += [((0, 10, 0.0, False), (0, 15, 0.0, False), (90.0, 200.0))] * 6
        res, logs = self._run_listener_scenario(frames)
        self.assertIsNotNone(res)
        self.assertTrue(any("post-bust state reset" in line for line in logs))
        self.assertFalse(any("Transition cancelled" in line for line in logs))

    def test_preexisting_defeated_bartender_does_not_block_next_fight(self) -> None:
        # An old defeated bartender (15/15 busted=True) lingering in UE5 memory before the player arms
        # must be treated as stale and NOT block the player's next solo bust as a draw.
        frames = [((0, 10, 0.0, False), (15, 15, 1.0, True), (90.0, 200.0))] * 3
        frames += [((10, 10, 1.0, True), (15, 15, 1.0, True), (6.0, 12.0))] * 12
        res, logs = self._run_listener_scenario(frames)
        self.assertIsNotNone(res)
        self.assertFalse(any("Draw detected" in line for line in logs))

    def test_probe_center_screen_luma_uses_window_region(self) -> None:
        if sw.IS_LINUX or sw.user32 is None or sw.gdi32 is None:
            self.skipTest("Windows GDI StretchBlt region check")

        stretch_args: list[tuple[int, int, int, int]] = []

        class _FakeUser32:
            def GetSystemMetrics(self, idx):
                return 2560 if idx == sw.SM_CXSCREEN else 1600

            def GetDC(self, _hwnd):
                return 100

            def ReleaseDC(self, _hwnd, _dc):
                return 1

        class _FakeGdi32:
            def CreateCompatibleDC(self, _dc):
                return 200

            def CreateCompatibleBitmap(self, _dc, _w, _h):
                return 300

            def SelectObject(self, _dc, _obj):
                return 400

            def SetStretchBltMode(self, _dc, _mode):
                return 1

            def SetBrushOrgEx(self, _dc, _x, _y, _pt):
                return 1

            def StretchBlt(self, _hdc_d, _dx, _dy, _dw, _dh, _hdc_s, sx, sy, sw_arg, sh_arg, _rop):
                stretch_args.append((sx, sy, sw_arg, sh_arg))
                return 1

            def GetDIBits(self, _dc, _bmp, _start, lines, _buf, _bmi, _usage):
                return lines

            def DeleteObject(self, _obj):
                return 1

            def DeleteDC(self, _dc):
                return 1

        with (
            mock.patch.object(sw, "_DPI_AWARE_DONE", True),
            mock.patch.object(sw, "user32", _FakeUser32()),
            mock.patch.object(sw, "gdi32", _FakeGdi32()),
        ):
            res = sw.probe_center_screen_luma(region=(294, 1600, 2214, 2680))
        self.assertIsNotNone(res)
        # Central 80% of 1920x1080 starting at (294, 1600)
        self.assertEqual(stretch_args[-1], (294 + 192, 1600 + 108, 1536, 864))

    def test_missing_probe_proceeds_promptly_on_windows_and_linux(self) -> None:
        # When screen capture fails/returns None (e.g. exclusive fullscreen / Wayland / desktop lock),
        # wait_for_player_blackout must proceed cleanly after min_post_bust_delay_s + 0.2s instead of 4.5s stall.
        frames = [((0, 10, 0.0, False), (0, 15, 0.0, False), None)] * 2
        frames += [((10, 10, 1.0, True), (4, 15, 0.27, False), None)] * 12
        res, logs = self._run_listener_scenario(frames)
        self.assertIsNotNone(res)
        self.assertTrue(any("Screen capture is unavailable" in line for line in logs))
        self.assertFalse(any("timed out" in line for line in logs))

    def test_root_launcher_error_and_subreaper(self) -> None:
        import ctypes
        import platform_compat as pc

        with mock.patch.object(pc, "IS_LINUX", False):
            self.assertIsNone(pc.root_launcher_error())
            self.assertFalse(pc.enable_child_subreaper())

        with (
            mock.patch.object(pc, "IS_LINUX", True),
            mock.patch.object(os, "geteuid", create=True, return_value=1000),
        ):
            self.assertIsNone(pc.root_launcher_error())

        with (
            mock.patch.object(pc, "IS_LINUX", True),
            mock.patch.object(os, "geteuid", create=True, return_value=0),
            mock.patch.dict(os.environ, {"SUDO_USER": "alice", "USER": "root"}, clear=False),
        ):
            msg = pc.root_launcher_error()
            self.assertIsNotNone(msg)
            self.assertIn("alice", msg)
            self.assertIn("chown -R alice:", msg)

        with (
            mock.patch.object(pc, "IS_LINUX", True),
            mock.patch.object(os, "geteuid", create=True, return_value=0),
            mock.patch.dict(os.environ, {"SUDO_USER": "", "USER": "root"}, clear=False),
        ):
            msg = pc.root_launcher_error()
            self.assertIsNotNone(msg)
            self.assertNotIn("root:root", msg)
            self.assertIn("your desktop user", msg)

        calls: list[tuple[int, int, int, int, int]] = []

        class _FakePrctl:
            def __call__(self, option: int, a2: int, a3: int, a4: int, a5: int) -> int:
                calls.append((option, a2, a3, a4, a5))
                return 0

        class _FakeLibc:
            def __init__(self) -> None:
                self.prctl = _FakePrctl()

        with (
            mock.patch.object(pc, "IS_LINUX", True),
            mock.patch.object(ctypes, "CDLL", return_value=_FakeLibc()),
        ):
            self.assertTrue(pc.enable_child_subreaper())
        self.assertEqual(calls, [(pc.PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)])

    def test_linux_pid_alive_treats_zombie_as_dead(self) -> None:
        with (
            mock.patch.object(os, "kill", return_value=None),
            mock.patch.object(Path, "read_text", return_value="123 (wine64-preloade) Z 1 1 1 0 -1 4194304"),
        ):
            self.assertFalse(um._linux_pid_alive(123))

        with (
            mock.patch.object(os, "kill", return_value=None),
            mock.patch.object(Path, "read_text", return_value="123 (wine64-preloade) S 1 1 1 0 -1 4194304"),
        ):
            self.assertTrue(um._linux_pid_alive(123))


if __name__ == "__main__":
    unittest.main(verbosity=2)
