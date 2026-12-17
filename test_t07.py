import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import journal
from collector import LOADED
from launcher import watch


def record(prefix, **fields):
    return prefix + b"|" + json.dumps(fields).encode() + b"\n"


def fixture(good=True):
    return b"".join([
        LOADED + b"\n", journal.c07.MARKER.encode() + b"\n",
        record(b"VIC666", turn=17, v=1, kind="turn_start", cities=1),
        record(b"VIC666J", turn=17, v=1, kind="city_founded", name="서울"),
        record(b"VIC666J", v=1, turn=17, my_turn=True, kind="hut_reward", x=3, y=7),
        record(b"VIC666J", v=1, turn=17, my_turn=True, kind="diplo_meet", other_id=4),
        record(b"VIC666J", v=1, turn=17, my_turn=False, kind="pantheon_founded",
               belief_id="BELIEF_TEST", belief_index=0),
        record(b"VIC666S", v=1, turn=17, visible=3, revealed=4, sites=[],
               contacts=[[4 if good else 5, "major", "로마"]]),
        record(b"VIC666C03", turn=17, point=["gone" if good else "seen", "hut", 3, 7]),
        record(b"VIC666C03", turn=17, pantheon_chosen=[0 if good else 1, "이름"]),
        record(b"VIC666", turn=18, v=1, kind="turn_start", cities=2 if good else 1),
    ])


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.c = journal.JournalCollector(self.db, self.path)

    def test_no_writes_or_evaluation(self):
        before = list(self.db.iterdump())
        for line in fixture().splitlines():
            if line.startswith(b"VIC666J|"):
                self.c.feed(line)
        self.assertIn("미확인 4건", self.c.journal.render(self.db, self.c.segment))
        self.assertEqual(before, list(self.db.iterdump()))
        self.assertIsNone(self.c.last_evaluation)

    def test_compare(self):
        for line in fixture().splitlines():
            self.c.feed(line)
        self.assertIn("일치 4건 / 불일치 0건", self.c.journal.render(self.db, self.c.segment))
        self.assertIn("미확인 4건", self.c.journal.render(self.db, "other"))

    def test_mismatch(self):
        for line in fixture(False).splitlines():
            self.c.feed(line)
        self.assertIn("불일치 4건", self.c.journal.render(self.db, self.c.segment))

    def test_city_count_and_conflict(self):
        for line in fixture().splitlines():
            self.c.feed(line)
        self.c.feed(record(b"VIC666J", turn=17, v=1, kind="city_founded"))
        self.assertIn("불일치 2건", self.c.journal.render(self.db, self.c.segment))
        self.c.feed(record(b"VIC666", turn=18, v=1, kind="turn_start", cities=3))
        self.assertIn("미확인 2건", self.c.journal.render(self.db, self.c.segment))

    def test_reject_and_escape(self):
        for raw in [b"{", b'{"v":1,"turn":1,"turn":2,"kind":"combat"}',
                    b'{"v":1,"turn":true,"kind":"combat"}', b'{"v":1,"turn":1,"kind":[]}']:
            self.c.journal.add(raw)
        self.assertEqual(self.c.journal.rejected, 4)
        self.c.feed(record(b"VIC666J", turn=3, v=1, kind="civic_changed", name="a\nb"))
        self.assertIn("이름 a b", self.c.journal.render(self.db, self.c.segment))

    def test_git_guard(self):
        (self.path / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.c.journal.save(self.db, "abc", self.path / "sub")

    def test_live_and_replay(self):
        log = self.path / "Lua.log"
        log.write_bytes(fixture() + fixture(False))
        db = self.path / "turns.db"
        watch(log, db, limit=1)
        files = list(self.path.glob("journal_*.txt"))
        self.assertEqual(len(files), 2)
        reports = [p.read_text(encoding="utf-8") for p in files]
        self.assertTrue(any("일치 4건 / 불일치 0건" in r for r in reports))
        self.assertTrue(any("불일치 4건" in r for r in reports))
        before = db.read_bytes()
        i = next(i for i, r in enumerate(reports) if "불일치 0건" in r)
        with patch("builtins.input", side_effect=[files[i].stem[8:16], "y", ""]):
            journal.replay(log, self.path)
        self.assertEqual(db.read_bytes(), before)
        self.assertEqual(files[i].read_text(encoding="utf-8"), reports[i])
