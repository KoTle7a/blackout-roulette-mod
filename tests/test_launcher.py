"""Launcher, backup and package regressions. None of these tests need the games."""

import argparse
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import QApplication

import build_release
import gui_launcher as gui
import launcher
import mod_config
import overlay
import path_resolver as paths
import save_manager as saves
from buckshot_patch.patch_rules import apply_script_patches
from pck_patcher import standalone_pck_complete


class TempFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "config.json"


class SavesTests(TempFolder):
    def setUp(self):
        super().setUp()
        self.backup = self.root / "backup"
        self.targets = [(key, self.root / key) for key in ("local", "usna")]
        for _, folder in self.targets:
            folder.mkdir()
            (folder / "test.sav").write_bytes(b"old")
        saves.backup_saves(self.backup, self.targets)
        for _, folder in self.targets:
            (folder / "test.sav").write_bytes(b"new")

    def assert_live_untouched(self):
        for _, folder in self.targets:
            self.assertEqual((folder / "test.sav").read_bytes(), b"new")

    def test_partial_or_damaged_snapshot_never_removes_live_saves(self):
        file = self.backup / "current" / "usna" / "test.sav"
        file.write_bytes(b"bad")
        for _ in range(2):
            self.assertFalse(saves.has_backup(self.backup, self.targets))
            with self.assertRaises(RuntimeError):
                saves.restore_saves(self.backup, self.targets)
            self.assert_live_untouched()
            file.unlink(missing_ok=True)

    def test_second_target_failure_rolls_back_first(self):
        rename = Path.rename

        def fail_second(src, dest):
            if src.name == "new" and dest == self.root / "usna":
                raise PermissionError("locked")
            return rename(src, dest)

        with mock.patch.object(Path, "rename", fail_second), self.assertRaises(PermissionError):
            saves.restore_saves(self.backup, self.targets)
        self.assert_live_untouched()
        self.assertTrue(saves.has_backup(self.backup, self.targets))

    def test_interrupted_snapshot_keeps_last_generation(self):
        with mock.patch.object(saves.shutil, "copy2", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                saves.backup_saves(self.backup, self.targets)
        saves.restore_saves(self.backup, self.targets)
        for _, folder in self.targets:
            self.assertEqual((folder / "test.sav").read_bytes(), b"old")

    def test_patched_save_paths_are_isolated_and_consistent(self):
        main = apply_script_patches("res://scripts/SaveFileManager.gd", "\n".join(
            f"user://buckshotroulette_{key}.shell" for key in ("main_12", "pills", "playerstats")
        ))
        unlock = apply_script_patches("res://scripts/DonUnlockManager.gd", "user://buckshotroulette_pills.shell")
        self.assertNotIn("user://buckshotroulette_", main)
        self.assertIn(unlock, main)
        self.assertIn("user://blackout_main_12.shell", main)


class LauncherTests(TempFolder):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def window(self):
        with mock.patch.object(gui, "resolve_runtime_paths", side_effect=lambda cfg, *_a, **_kw: cfg):
            window = gui.BlackoutLauncherWindow(self.path)
        self.addCleanup(window.deleteLater)
        return window

    def test_no_games_opens_settings_instead_of_starting(self):
        win = self.window()
        self.assertTrue(win.cfg["language"] == "")
        self.assertEqual(win._missing(), [0, 1])
        self.assertFalse(win.btn_rebuild.isEnabled())
        self.assertFalse(win.btn_test.isEnabled())
        win.btn_play.click()
        self.assertEqual(win.pages.currentIndex(), 1)
        self.assertIsNone(win.proc)
        self.assertFalse(self.path.exists())

    def test_game_picker_rejects_wrong_game_and_accepts_shipping(self):
        win = self.window()
        second = self.root / paths.G2_WINDOWS
        first = self.root / paths.G1_SHIPPING
        first.touch()
        second.touch()
        with (
            mock.patch.object(gui.QFileDialog, "getOpenFileName", side_effect=[
                (str(second), ""), (str(second), ""), (str(first), "")
            ]),
            mock.patch.object(win, "_alert") as alert,
        ):
            win._browse(0)
            alert.assert_called_once()
            self.assertEqual(win._missing(), [0, 1])
            win._browse(1)
            self.assertTrue(win.btn_test.isEnabled())
            win._browse(0)
        self.assertEqual(win._missing(), [])
        self.assertTrue(win.btn_rebuild.isEnabled())
        self.assertTrue(win._save())
        self.assertEqual(mod_config.read_config(self.path)["games"]["drunken_goddess_reflux"]["shipping_exe"], str(first))

    def test_settings_survive_language_switch_without_freezing_auto_paths(self):
        self.path.write_text('{"extra_option":5,"language":"en"}', encoding="utf-8-sig")
        win = self.window()
        win.ed_name.setText("ИГРОКИИ")
        win.mode.button(0).click()
        win.btn_settings.click()
        win.languages.button(0).click()
        win.chk_loop.click()
        win.btn_done.click()
        cfg = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(cfg["language"], "ru")
        self.assertEqual(cfg["extra_option"], 5)
        self.assertFalse(cfg["transition"]["loop_on_return"])
        self.assertEqual(cfg["games"]["buckshot_roulette"]["player_name"], "ИГРОКИ")
        self.assertTrue(cfg["games"]["buckshot_roulette"]["single_round_roulette"])
        self.assertEqual(cfg["games"]["buckshot_roulette"]["exe_path"], "auto")
        self.assertEqual(cfg["tools"]["ffmpeg_exe"], "auto")

    def test_write_failure_does_not_truncate_previous_settings(self):
        self.path.write_bytes(b"{}")
        with mock.patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            mod_config.write_config(self.path, {"language": "ru"})
        self.assertEqual(self.path.read_bytes(), b"{}")
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_failed_to_start_resets_controls_and_shows_details(self):
        win = self.window()
        win.proc = mock.Mock()
        win.proc.errorString.return_value = "missing launcher"
        win.proc.readAllStandardOutput.return_value = b""
        win.rebuilding = False
        win.decoder = gui.codecs.getincrementaldecoder("utf-8")()
        win._refresh()
        self.assertFalse(win.btn_settings.isEnabled())
        with mock.patch.object(win, "_alert") as alert:
            win._process_error(QProcess.ProcessError.FailedToStart)
        self.assertIn("missing launcher", alert.call_args.args[1])
        self.assertTrue(win.btn_settings.isEnabled())
        self.assertIsNone(win.proc)

    def test_stop_requests_cleanup_without_killing_the_worker(self):
        win = self.window()
        win.proc = proc = mock.Mock()
        win._stop()
        win._stop()
        proc.closeWriteChannel.assert_called_once()
        proc.kill.assert_not_called()
        self.assertFalse(win.btn_play.isEnabled())
        win.proc = None

    def test_overlay_propagates_callback_errors_even_with_zero_fade(self):
        with mock.patch.object(overlay, "_BlackoutOverlayController") as controller:
            controller.return_value.fade_to.side_effect = lambda *a, on_finished: on_finished()
            with self.assertRaisesRegex(RuntimeError, "handoff"):
                overlay.run_transition_overlay(None, "#000000", 0, 0, 0, 0,
                                               mock.Mock(side_effect=RuntimeError("handoff")))
            controller.return_value.close_all.assert_called_once()


class WorkerTests(TempFolder):
    def test_partial_suspend_is_undone(self):
        cfg = mod_config.read_config(self.path)
        with (
            mock.patch.object(launcher, "find_pids_by_name", side_effect=[[1], [2]]),
            mock.patch.object(launcher, "minimize_windows_for_pids"),
            mock.patch.object(launcher, "restore_window_for_pids") as restore,
            mock.patch.object(launcher, "suspend_pids", return_value=[2]),
            mock.patch.object(launcher, "resume_pids") as resume,
            self.assertRaises(PermissionError),
        ):
            launcher.suspend_game1(cfg)
        restore.assert_called_once_with([1, 2])
        resume.assert_called_once_with([2])

    def test_stop_in_match_resumes_game_and_only_closes_owned_table(self):
        cfg = mod_config.read_config(self.path)
        proc = mock.Mock(pid=90)
        proc.poll.return_value = None
        args = argparse.Namespace(config=self.path, gui=True, attach=True, test_transition=False,
                                  rebuild_only=False, monitor_only=False, rebuild_pck=False,
                                  rebuild_sprites=False, no_loop=False)
        with (
            mock.patch.object(launcher, "load_config", return_value=cfg),
            mock.patch.object(launcher, "game_binary_valid", return_value=True),
            mock.patch.object(launcher, "find_pids_by_name", return_value=[]),
            mock.patch.object(launcher, "ensure_patched_pck"),
            mock.patch.object(launcher, "ensure_fam_sprites"),
            mock.patch.object(launcher, "ensure_transition_audio"),
            mock.patch.object(launcher, "wait_for_player_blackout"),
            mock.patch.object(launcher, "run_crossover_transition", return_value=(proc, ([1], [2]), None)),
            mock.patch.object(launcher, "wait_for_buckshot_result", side_effect=launcher.LaunchCancelled),
            mock.patch.object(launcher, "resume_game1") as resume,
            mock.patch.object(launcher, "terminate_pids") as terminate,
            self.assertRaises(launcher.LaunchCancelled),
        ):
            launcher._run(args)
        terminate.assert_called_once_with([90])
        resume.assert_called_once_with([1], [2])

    def test_release_refuses_personal_files_and_extracted_data(self):
        for name in build_release.PORTABLE:
            build_release.check_member(name)
            self.assertTrue((ROOT / name).is_file())
        for name in ("config.json", "mods/game.pck", "Game.exe", "data.pak", "intro.mp4",
                     "assets/fam_dealer/idle.png", "assets/transition.wav", "saves_backup/a",
                     "sounds/fam.ogg", "_internal/save.sav", "reference/extracted.gd"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                build_release.check_member(name)

    def test_corrupt_pck_never_treated_as_ready(self):
        file = self.root / "broken.pck"
        file.write_bytes(b"GDPC" + bytes(200))
        self.assertFalse(standalone_pck_complete(file))
        file.write_bytes(b"GDPC")
        self.assertFalse(standalone_pck_complete(file))


if __name__ == "__main__":
    unittest.main()
