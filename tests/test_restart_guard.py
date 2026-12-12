import tempfile
import unittest
from pathlib import Path

from procwatch import watch


class GiveUpGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "app.pid"
        self.launched = []

    def launch(self, command):
        self.launched.append(list(command))

    def test_stops_after_limit(self):
        sleeps = []
        state = watch(
            self.path,
            ["run/app"],
            interval=0.5,
            max_restarts=1,
            launch=self.launch,
            alive=lambda pid: False,
            sleep=sleeps.append,
        )
        self.assertEqual(state.restarts, 1)
        self.assertEqual(self.launched, [["run/app"]])
        self.assertEqual(state.events[-1]["kind"], "gave_up")
        self.assertEqual(state.events[-1]["detail"], 1)

    def test_sessions_do_not_share_state(self):
        first = watch(self.path, ["run/app"], once=True, launch=self.launch, alive=lambda pid: False)
        second = watch(self.path, ["run/app"], once=True, launch=self.launch, alive=lambda pid: False)
        self.assertIsNot(first, second)
        self.assertEqual(first.restarts, 1)
        self.assertEqual(second.restarts, 1)
