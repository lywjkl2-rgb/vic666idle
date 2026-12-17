"""Portable, synthetic cases only."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import experiments as e
from launcher import watch
from test_t07 import fixture


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "Lua.log"
        self.log.write_bytes(b"private unrelated text\n" + fixture() * 2)

    def test_log_and_db_isolation(self):
        db = self.root / "turns.db"
        with patch("time.sleep", side_effect=KeyboardInterrupt):
            watch(self.log, db)
            watch(self.log, db)
        before = db.read_bytes()
        p, q = e.archives(self.root)
        self.assertTrue((self.root / "turns_dump.txt").is_file())
        self.assertNotIn(b"private unrelated", (q / "events.log").read_bytes())
        r = e.analyze(q)
        self.assertEqual(r["groups"], 2)
        self.assertTrue(r["same"] and r["same_journal"])
        self.assertEqual(len(r["checks"]), 8)
        self.assertFalse(e.failed(r))
        self.assertEqual(e.states(r)["camp"], e.ABSENT)
        self.assertFalse(e.compare(e.analyze(p), r))
        with closing(e.readonly(q / "snapshot.db")) as copy:
            self.assertEqual(copy.execute("SELECT count(*) FROM turns").fetchone()[0], 4)
            with self.assertRaises(sqlite3.OperationalError):
                copy.execute("DELETE FROM turns")
        self.assertEqual(db.read_bytes(), before)
        text = (q / "REPORT.md").read_text(encoding="utf8")
        for secret in ["서울", "로마", str(self.root), *e.read(q / "metadata.json")["groups"]]:
            self.assertNotIn(secret, text)

    def test_review_and_difference(self):
        p = e.import_log(self.root, self.log)
        self.assertFalse((p / "baseline.json").exists())
        with patch("builtins.input", side_effect=["", "y"]):
            e.review(self.root)
        before = (p / "baseline.json").read_bytes()
        with patch("scout.report", return_value="changed"), patch("builtins.input", side_effect=["","y"]):
            e.review(self.root)
            self.assertIn(e.CHANGED, (p / "REPORT.md").read_text(encoding="utf8"))
        self.assertEqual((p / "baseline.json").read_bytes(), before)
        self.assertNotIn(e.CHANGED, e.report(p, e.analyze(p)))
        with (p / "events.log").open("ab") as f:
            f.write(b"changed")
        with self.assertRaises(ValueError):
            e.analyze(p)

    def test_conflict_missing_duplicate(self):
        self.log.write_bytes(fixture(False) + b'VIC666|{"v":1,"turn":18,"kind":"turn_start","cities":1}\n')
        p = e.import_log(self.root, self.log)
        r = e.analyze(p)
        self.assertEqual(r["counts"]["duplicates"], 1)
        self.assertTrue(e.failed(r))
        self.assertEqual(e.states(r)["hut_reward"], e.FAIL)
        self.assertFalse((self.root / "turns.db").exists())

    def test_rotation_and_history(self):
        with closing(sqlite3.connect(":memory:")) as db:
            run = e.replay_log(db, fixture(), True)
            run.reset()
            for t in (4, 5):
                run.feed(b"VIC666S|" + json.dumps(dict(turn=t, v=1, visible=t,
                         revealed=t, contacts=[], sites=[])).encode())
            self.assertIn("근거 있음", e.history(db)[0])
            self.assertIn(e.ABSENT, e.history(db)[1])
            p = e.archive(self.root, db, run, True)
            self.assertTrue(e.analyze(p)["same"])
            self.assertEqual(e.analyze(p)["groups"], 2)

    def test_git_guard(self):
        (self.root / ".git").mkdir()
        with self.assertRaises(ValueError):
            e.import_log(self.root, self.log)

    def test_explicit_db_segment(self):
        self.log.write_bytes(fixture())
        watch(self.log, self.root / "turns.db", limit=1)
        key = next(self.root.glob("journal_*.txt")).stem[8:16]
        p = e.import_log(self.root, self.log, key)
        self.assertTrue(e.read(p / "metadata.json")["original"])
        self.assertTrue(e.analyze(p)["same"])
        with self.assertRaises(ValueError):
            e.import_log(self.root, self.log, key[:2])
        self.log.write_bytes(fixture()*2)
        with self.assertRaises(ValueError):
            e.import_log(self.root, self.log, key)

    def test_pre_t072_point_difference_is_review_only_for_import(self):
        self.log.write_bytes(fixture())
        watch(self.log, self.root / "turns.db", limit=1)
        key = next(self.root.glob("journal_*.txt")).stem[8:16]
        with closing(sqlite3.connect(self.root / "turns.db")) as db, db:
            db.execute("DELETE FROM observation_events WHERE kind='point'")
        p = e.import_log(self.root, self.log, key)
        r = e.analyze(p)
        self.assertEqual(r["extra_points"], 1)
        self.assertFalse(e.failed(r))
        self.assertTrue(e.failed(dict(r, extra_points=0)))
