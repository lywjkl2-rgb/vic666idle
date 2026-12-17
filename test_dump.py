import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from launcher import dump_turns, watch


class DumpTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "turns.db"
        self.out = self.root / "turns_dump.txt"

    def test_interrupt_exports_all_segments_and_replaces_previous(self):
        self.out.write_text("old", encoding="utf-8")
        log = self.root / "Lua.log"
        log.write_bytes(Path(__file__).with_name("sample_journal.txt").read_bytes() * 2)
        with patch("time.sleep", side_effect=KeyboardInterrupt):
            watch(log, self.db)
        sql = self.out.read_text(encoding="utf-8")
        self.assertIn("로마", sql)
        with closing(sqlite3.connect(":memory:")) as copy:
            copy.executescript(sql)
            self.assertEqual(copy.execute("SELECT count(distinct segment) FROM turns").fetchone(), (2,))
            with closing(sqlite3.connect(self.db)) as source:
                self.assertEqual(list(source.iterdump()), list(copy.iterdump()))

    def test_no_db_no_empty_file(self):
        with self.assertRaises(sqlite3.OperationalError):
            dump_turns(self.db)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.out.exists())

    def test_locked_target_preserves_previous(self):
        self.out.write_bytes(b"old")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE t(x)")
        with patch("launcher.os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                dump_turns(self.db)
        self.assertEqual(self.out.read_bytes(), b"old")
        self.assertEqual(set(self.root.iterdir()), {self.db, self.out})

    def test_reject_git(self):
        (self.root / ".git").mkdir()
        with self.assertRaises(ValueError):
            dump_turns(self.db)
        self.assertFalse(self.out.exists())
