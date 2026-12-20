"""Isolate each rehearsal, but preserve committed data between phases."""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4


class SQLite:
    name = "sqlite"
    version = sqlite3.sqlite_version
    error = sqlite3.Error

    @staticmethod
    @contextmanager
    def sandbox():
        with TemporaryDirectory(prefix="revertdrill-") as directory:
            @contextmanager
            def connect():
                with closing(sqlite3.connect(Path(directory) / "orders.db")) as db, db:
                    yield db
            yield connect

    @staticmethod
    def script(db, statement):
        db.executescript(statement)

    @staticmethod
    def write(db, statement, order):
        db.execute(statement, order)

    @staticmethod
    def missing_total(exc):
        return isinstance(exc, sqlite3.OperationalError) and "no such column: total_paise" in str(exc)


class Postgres:
    name = "postgres"

    def __init__(self):
        import psycopg
        self.driver = psycopg
        self.error = psycopg.Error
        with psycopg.connect(connect_timeout=5) as db:
            self.version = db.execute("SHOW server_version").fetchone()[0]

    @contextmanager
    def sandbox(self):
        # Only generated identifiers enter SQL. Never fall back to public.
        schema = "drill_" + uuid4().hex
        with self.driver.connect(autocommit=True, connect_timeout=5) as admin:
            admin.execute(f"CREATE SCHEMA {schema}")
            try:
                def connect():
                    return self.driver.connect(options=f"-c search_path={schema}", connect_timeout=5)
                yield connect
            finally:
                admin.execute(f"DROP SCHEMA {schema} CASCADE")

    @staticmethod
    def script(db, statement):
        db.execute(statement)

    @staticmethod
    def write(db, statement, order):
        # The release INSERT templates use SQLite's two positional markers.
        db.execute(statement.replace("?", "%s"), order)

    def missing_total(self, exc):
        return isinstance(exc, self.driver.errors.UndefinedColumn) and "total_paise" in str(exc)
