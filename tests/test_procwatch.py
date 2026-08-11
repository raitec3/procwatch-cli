import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from procwatch import WatchState, pid_alive, read_pid, watch


class ReadPidTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "app.pid"

    def test_missing_file_returns_none(self):
        self.assertIsNone(read_pid(self.path))

    def test_parses_first_token(self):
        self.path.write_text("4242\n", encoding="utf-8")
        self.assertEqual(read_pid(self.path), 4242)

    def test_extra_columns_are_ignored(self):
        self.path.write_text("77 started by boot\n", encoding="utf-8")
        self.assertEqual(read_pid(self.path), 77)

    def test_garbage_returns_none(self):
        self.path.write_text("not-a-pid\n", encoding="utf-8")
        self.assertIsNone(read_pid(self.path))

    def test_empty_file_returns_none(self):
        self.path.write_text("   \n", encoding="utf-8")
        self.assertIsNone(read_pid(self.path))


class PidAliveTest(unittest.TestCase):
    def test_current_process_is_alive(self):
        self.assertTrue(pid_alive(os.getpid()))

    def test_zero_is_dead(self):
        self.assertFalse(pid_alive(0))

    def test_missing_process_is_dead(self):
        with mock.patch("os.kill", side_effect=ProcessLookupError):
            self.assertFalse(pid_alive(999999))

    def test_permission_error_counts_as_alive(self):
        with mock.patch("os.kill", side_effect=PermissionError):
            self.assertTrue(pid_alive(1))


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "app.pid"
        self.launched = []

    def launch(self, command):
        self.launched.append(list(command))

    def test_restarts_when_pid_file_missing(self):
        state = watch(
            self.path,
            ["run/app"],
            once=True,
            launch=self.launch,
            alive=lambda pid: True,
        )
        self.assertEqual(state.restarts, 1)
        self.assertEqual(self.launched, [["run/app"]])
        self.assertEqual(state.events[0]["kind"], "restart")

    def test_skips_restart_while_process_alive(self):
        self.path.write_text("123\n", encoding="utf-8")
        state = watch(
            self.path,
            ["run/app"],
            once=True,
            launch=self.launch,
            alive=lambda pid: pid == 123,
        )
        self.assertEqual(state.restarts, 0)
        self.assertEqual(self.launched, [])
        self.assertEqual(state.events[0]["kind"], "alive")

    def test_gives_up_after_max_restarts(self):
        sleeps = []
        state = watch(
            self.path,
            ["run/app"],
            interval=1.0,
            max_restarts=2,
            launch=self.launch,
            alive=lambda pid: False,
            sleep=sleeps.append,
        )
        self.assertEqual(state.restarts, 2)
        self.assertEqual(len(self.launched), 2)
        self.assertEqual(state.events[-1]["kind"], "gave_up")
        self.assertEqual(sleeps, [1.0, 1.0])

    def test_rejects_non_positive_interval(self):
        with self.assertRaises(ValueError):
            watch(self.path, ["run/app"], interval=0, once=True, launch=self.launch)

    def test_rejects_negative_max_restarts(self):
        with self.assertRaises(ValueError):
            watch(self.path, ["run/app"], max_restarts=-1, once=True, launch=self.launch)

    def test_reuses_supplied_state(self):
        state = WatchState()
        result = watch(self.path, ["run/app"], once=True, launch=self.launch, state=state)
        self.assertIs(result, state)
        self.assertEqual(state.restarts, 1)
