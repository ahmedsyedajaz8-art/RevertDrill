from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from databases import Postgres
from drill import main


@unittest.skipUnless(os.environ.get("REVERTDRILL_TEST_POSTGRES") == "1",
                     "Set REVERTDRILL_TEST_POSTGRES=1 with a disposable PostgreSQL database")
class PostgresTests(unittest.TestCase):
    def run_cli(self, *args):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            code = main([*args, "--engine", "postgres", "--out", folder])
            report = json.loads((Path(folder) / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(report["engine"], "postgres")
            self.assertIn("PostgreSQL", (Path(folder) / "index.html").read_text(encoding="utf-8"))
            return code, report["runs"]

    def test_demo(self):
        code, runs = self.run_cli("demo")
        self.assertEqual(code, 0)
        self.assertEqual([r["status"] for r in runs], ["PASS", "BLOCK"])
        self.assertEqual(runs[1]["cause"], "missing_total")

    def test_release_exit_codes(self):
        code, runs = self.run_cli("check", "--candidate", "v2")
        self.assertEqual(code, 0)
        self.assertEqual([c["status"] for c in runs[0]["checks"]], ["PASS"] * 6)
        code, runs = self.run_cli("check", "--candidate", "rename")
        self.assertEqual(code, 1)
        self.assertEqual(runs[0]["failed_at"], "old_read")

    def test_schema_is_removed_after_exception(self):
        engine = Postgres()
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with engine.sandbox() as connect:
                with connect() as db:
                    schema = db.execute("SELECT current_schema()").fetchone()[0]
                    self.assertTrue(schema.startswith("drill_"))
                raise RuntimeError("interrupted")
        with engine.driver.connect() as db:
            self.assertIsNone(db.execute("SELECT to_regnamespace(%s)", (schema,)).fetchone()[0])
