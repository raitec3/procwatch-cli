import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from procwatch import build_parser, main


class ParserTest(unittest.TestCase):
    def test_defaults(self):
        parser = build_parser()
        args = parser.parse_args(["run", "app.pid", "--restart", "run/app"])
        self.assertEqual(args.interval, 2.0)
        self.assertEqual(args.max_restarts, 0)
        self.assertFalse(args.once)
        self.assertFalse(args.json)

    def test_restart_captures_trailing_tokens(self):
        parser = build_parser()
        args = parser.parse_args(
            ["run", "app.pid", "--restart", "python", "app.py", "--port", "80"]
        )
        self.assertEqual(args.restart, ["python", "app.py", "--port", "80"])


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "app.pid"

    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_live_process_does_not_restart(self):
        self.path.write_text(f"{os.getpid()}\n", encoding="utf-8")
        code, out = self.run_main(
            ["run", str(self.path), "--once", "--json", "--restart", "run/app"]
        )
        self.assertEqual(code, 0)
        events = json.loads(out)
        self.assertEqual(events[0]["kind"], "alive")
        self.assertEqual(events[0]["detail"], os.getpid())

    def test_zero_interval_exits_with_usage(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["run", str(self.path), "--interval", "0", "--restart", "run/app"])
        self.assertEqual(ctx.exception.code, 2)

    def test_negative_max_restarts_exits_with_usage(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["run", str(self.path), "--max-restarts", "-2", "--restart", "run/app"])
        self.assertEqual(ctx.exception.code, 2)
