from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from drill import ROOT, main, rehearse
from report import render


class RevertDrillTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name)
        self.candidate = self.base / "candidate"
        shutil.copytree(ROOT / "releases" / "v2", self.candidate)

    def run_cli(self, *args):
        with redirect_stdout(StringIO()):
            code = main([*args, "--out", str(self.base)])
        report = json.loads((self.base / "results.json").read_text(encoding="utf-8"))
        self.assertIn(report["summary"], (self.base / "index.html").read_text(encoding="utf-8"))
        return code, report

    def test_reversible_candidate(self):
        code, report = self.run_cli("check")
        self.assertEqual(code, 0)
        run = report["runs"][0]
        self.assertEqual([c["status"] for c in run["checks"]], ["PASS"] * 6)

    def test_breaking_rename_stops_ci(self):
        code, report = self.run_cli("check", "--candidate", "rename")
        self.assertEqual(code, 1)
        run = report["runs"][0]
        self.assertEqual(run["failed_at"], "old_read")
        self.assertEqual([c["status"] for c in run["checks"]],
                         ["PASS", "PASS", "PASS", "FAIL", "SKIP", "SKIP"])

    def test_demo_shows_both_verdicts(self):
        code, report = self.run_cli("demo")
        self.assertEqual(code, 0)
        self.assertEqual([r["status"] for r in report["runs"]], ["PASS", "BLOCK"])

    def test_migration_errors_stop_before_upgrade(self):
        (self.candidate / "migrate.sql").write_text("ALTER TABLE missing ADD name TEXT;")
        self.assertEqual(rehearse(self.candidate, "bad SQL")["failed_at"], "migrate")

    def test_damaged_order_detected_even_when_query_succeeds(self):
        with (self.candidate / "migrate.sql").open("a") as f:
            f.write("UPDATE orders SET total_paise = 0;")
        run = rehearse(self.candidate, "corruption")
        self.assertEqual(run["failed_at"], "upgrade")
        self.assertIn("DataMismatch", run["error"])

    def test_legacy_read_works_but_legacy_write_fails(self):
        with (self.candidate / "migrate.sql").open("a") as f:
            f.write("""CREATE TRIGGER reject_third BEFORE INSERT ON orders
                       WHEN NEW.order_id = 'O-103'
                       BEGIN SELECT RAISE(ABORT, 'write denied'); END;""")
        self.assertEqual(rehearse(self.candidate, "write failure")["failed_at"], "old_write")

    def test_bad_default_only_affects_orders_created_after_rollback(self):
        (self.candidate / "migrate.sql").write_text("""
            ALTER TABLE orders ADD COLUMN currency TEXT DEFAULT 'USD';
            UPDATE orders SET currency = 'INR';
        """)
        self.assertEqual(rehearse(self.candidate, "bad currency")["failed_at"], "resume")

    def test_error_text_is_escaped(self):
        _, data = self.run_cli("check", "--candidate", "rename")
        data["runs"][0]["error"] = "<script>alert(1)</script>"
        self.assertNotIn("<script>", render(data))
