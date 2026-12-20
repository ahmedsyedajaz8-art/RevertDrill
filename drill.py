"""Rehearse an application rollback on SQLite or PostgreSQL."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from databases import Postgres, SQLite
from report import render

ROOT = Path(__file__).resolve().parent
V1 = ROOT / "releases" / "v1"
CASES = {
    "v2": "Add currency",
    "rename": "Rename the total",
}
ORDERS = [("O-101", 24900), ("O-102", 79900), ("O-103", 12500)]
STEPS = [
    ("baseline", "Create an order with v1", "Write O-101 and check its total."),
    ("migrate", "Apply the migration", "Keep the same database for every later step."),
    ("upgrade", "Run v2", "Read O-101, create O-102 and verify both orders."),
    ("old_read", "Switch back to v1", "Read both orders with the original query."),
    ("old_write", "Write again with v1", "Create O-103 and verify all three totals."),
    ("resume", "Return to v2", "Read all three orders and verify their currency."),
]


class DataMismatch(Exception):
    """A query worked but returned different data."""


def sql(release, name):
    return (release / (name + ".sql")).read_text(encoding="utf-8")


def verify(db, release, count):
    expected = ORDERS[:count]
    if release != V1:
        expected = [(*order, "INR") for order in expected]
    actual = db.execute(sql(release, "read")).fetchall()
    if actual != expected:
        raise DataMismatch(f"Expected {expected!r}, got {actual!r}")


def perform(db, step, candidate, engine):
    if step == "baseline":
        engine.script(db, sql(V1, "schema"))
        engine.write(db, sql(V1, "write"), ORDERS[0])
        verify(db, V1, 1)
    elif step == "migrate":
        engine.script(db, sql(candidate, "migrate"))
    elif step == "upgrade":
        verify(db, candidate, 1)
        engine.write(db, sql(candidate, "write"), ORDERS[1])
        verify(db, candidate, 2)
    elif step == "old_read":
        verify(db, V1, 2)
    elif step == "old_write":
        engine.write(db, sql(V1, "write"), ORDERS[2])
        verify(db, V1, 3)
    elif step == "resume":
        verify(db, candidate, 3)
    else:
        raise ValueError(f"Unknown step {step}")


def rehearse(candidate, label, engine=SQLite):
    checks = [dict(id=key, title=title, detail=detail, status="SKIP")
              for key, title, detail in STEPS]
    result = dict(name=label, status="PASS", checks=checks, failed_at=None, error=None)
    with engine.sandbox() as connect:
        for check in checks:
            try:
                # Each phase sees only committed rows. Close handles before Windows cleanup.
                with connect() as db:
                    perform(db, check["id"], candidate, engine)
            except (engine.error, DataMismatch, OSError, UnicodeError) as exc:
                if engine.missing_total(exc):
                    result["cause"] = "missing_total"
                check["status"] = "FAIL"
                result.update(status="BLOCK", failed_at=check["id"],
                              error=f"{type(exc).__name__}: {exc}")
                break
            check["status"] = "PASS"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["demo", "check"], nargs="?", default="demo")
    parser.add_argument("--candidate", choices=CASES, help="Candidate for check mode (default v2)")
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--engine", choices=["sqlite", "postgres"], default="sqlite")
    args = parser.parse_args(argv)
    if args.mode == "demo" and args.candidate:
        parser.error("--candidate requires check mode")
    engine = SQLite
    if args.engine == "postgres":
        try:
            import psycopg
        except ImportError:
            parser.error("Install requirements-postgres.txt to use PostgreSQL")
        try:
            engine = Postgres()
        except psycopg.Error as exc:
            parser.error(f"PostgreSQL connection failed: {exc}")
    selected = list(CASES) if args.mode == "demo" else [args.candidate or "v2"]
    runs = []
    for key in selected:
        run = rehearse(ROOT / "releases" / key, CASES[key], engine)
        run["candidate"] = key
        runs.append(run)
        print(f"[{run['status']}] {key} | {run['name']}")
        for check in run["checks"]:
            print(f"  {check['status']:4}  {check['title']}")
            if check["status"] == "FAIL":
                print(f"        {run['error']}")
    if args.mode == "demo":
        ok = (runs[0]["status"] == "PASS" and runs[1]["failed_at"] == "old_read"
              and runs[1].get("cause") == "missing_total")
        message = "Demo matched expectations" if ok else "Unexpected demo result"
    else:
        ok = runs[0]["status"] == "PASS"
        message = "Release check passed" if ok else "Release check blocked"
    report = dict(mode=args.mode, created=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                  engine=engine.name, version=engine.version, summary=message, runs=runs)
    if engine.name == "sqlite":
        report["sqlite"] = engine.version  # Retain the original JSON field.
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.out / "index.html").write_text(render(report), encoding="utf-8")
    print(f"{message}. Open {args.out / 'index.html'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
