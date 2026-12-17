import hashlib
import json
import sqlite3
import unittest
from pathlib import Path

import scout
from collector import Collector


class FogTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.c = Collector(db)

    def sample(self, turn, sites=()):
        data = dict(v=2, turn=turn, visible=10, revealed=20, contacts=[[7, "major", "스코틀랜드"]],
                    lands=[], hint=None, points=[], sites=sites)
        self.assertNotIn("거부", self.c.feed(scout.PREFIX + json.dumps(data).encode()))
        return self.c.last_evaluation.tip_diagnostics

    def observe(self, turn, science=1):
        data = dict(turn=turn, work=[7, 15, 25, "캠퍼스", science, "fog_tooltip"])
        return self.c.feed(b"VIC666C03|" + json.dumps(data).encode())

    def test_memory(self):
        self.sample(15)
        self.observe(15)
        self.observe(15)
        diagnostics = self.sample(16)
        self.assertEqual(len(diagnostics), 1)
        self.assertIn("15턴", diagnostics[0])
        self.assertIn("과학 1", diagnostics[0])
        self.observe(14, 9)
        self.assertIn("0.75", diagnostics[0])
        later, = self.sample(17)
        self.assertIn("15턴", later)
        self.assertIn("과학 1", later)
        self.assertIn("0.65", later)
        self.assertIn("궁수 +2.60", later)
        self.c.reset()
        self.assertFalse(self.sample(18))

    def test_direct_replaces_fog(self):
        self.observe(15)
        self.assertTrue(self.sample(15))
        self.assertFalse(self.sample(16, [[7, 15, 25, "district", "캠퍼스", False]]))
        self.assertFalse(self.sample(17))

    def test_bad_science(self):
        self.assertIn("오류", self.observe(15, float("nan")))
        self.assertFalse(self.sample(16))

    def test_c061_original(self):
        # C07.2 branch ships C06.3 (C06.2 + fog point name lookup); C06.2 is LEGACY["C06.2"].
        lua = Path(__file__).parent / "mod/VIC666Scout/UI/VIC666Scout.lua"
        self.assertEqual(hashlib.sha256(lua.read_bytes()).hexdigest(),
                         "593cadd4ff55bb68e8be00b14d82d6d791ed7772fddcadb5b1bc24e6ca7543ac")

    def test_event_before_sample_unknown_and_future(self):
        self.observe(16)
        self.assertFalse(self.sample(15))
        self.assertTrue(self.sample(16))
        unknown = dict(turn=16, work=[8, 1, 1, "캠퍼스", 5, "fog_tooltip"])
        self.assertIn("제외", self.c.feed(b"VIC666C03|" + json.dumps(unknown).encode()))
        self.assertNotIn((1, 1), self.c.fog_work)
        self.assertFalse(self.c.evaluate_latest(allow_fog_tooltip=False).tip_diagnostics)

    def test_promotion_and_refresh(self):
        def campus():
            fact, = [f for f in self.c.last_evaluation.observations if f.entity_id == "7:15,25"]
            return fact

        self.sample(16)
        self.observe(16)
        self.assertEqual(campus().modifiers["writing"], 4)
        self.assertEqual(campus().source_type, "fog_tooltip")
        saved, = self.c.db.execute("SELECT sample FROM scout").fetchone()
        self.assertEqual(json.loads(saved)["sites"], [])
        self.assertIsNone(json.loads(saved)["hint"])
        self.sample(18, [[7, 15, 25, "district", "캠퍼스", False]])
        self.observe(18, 7)
        self.assertEqual(campus().source_type, "direct_vision")
        self.assertEqual(campus().first_seen_turn, 16)
        self.assertEqual(campus().modifiers["writing"], 3)
        self.sample(19)
        self.assertEqual(campus().source_type, "stale_memory")
        self.observe(19, 2)
        self.assertEqual(campus().source_type, "fog_tooltip")
        self.assertEqual(campus().last_seen_turn, 19)
        self.assertEqual(campus().modifiers["writing"], 5)

    def test_fog_tip_messages(self):
        for code, meaning in [("plot_mismatch", "불일치"), ("not_foreign", "상대 공사 아님"),
                              ("fog_matched", "확인"), ("fog_owner_unknown", "미확인"),
                              ("fog_stale", "이전 칸")]:
            event = dict(turn=16, tip=[1, 1, code, ""])
            self.assertIn(meaning, self.c.feed(b"VIC666C03|" + json.dumps(event).encode()))
        self.assertFalse(self.c.fog_work)

    def test_watch_checkpoint(self):
        import tempfile
        from collector import Reader
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "Lua.log"
            log.write_bytes(b'VIC666C03|{"turn":4,"version":"C04"}\n')
            reader = Reader(self.c)
            reader.start_at_end(log)
            self.assertEqual(list(reader.poll(log)), [])
            with log.open("ab") as stream:
                stream.write(b'VIC666C03|{"turn":5,"version":"C06"}\n')
            current, = reader.poll(log)
            self.assertIn("C06", current)
            before = self.c.segment
            log.write_bytes(b'VIC666C03|{"turn":1,"version":"C06"}\n')
            self.assertEqual(len(list(reader.poll(log))), 1)
            self.assertNotEqual(before, self.c.segment)

    def test_watcher_skips_old_log_and_reports_weights(self):
        import contextlib
        import io
        import tempfile
        from unittest.mock import patch
        from launcher import watch

        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "Lua.log"
            log.write_bytes(b'VIC666C03|{"turn":4,"version":"C04"}\n')
            sample = dict(v=2, turn=16, visible=10, revealed=20, contacts=[[7, "major", "스코틀랜드"]],
                          sites=[], hint=None, lands=[], points=[])
            work = dict(turn=16, work=[7, 15, 25, "캠퍼스", 1, "fog_tooltip"])

            def append_events(_):
                with log.open("ab") as stream:
                    stream.write(scout.PREFIX + json.dumps(sample).encode() + b"\n")
                    stream.write(b"VIC666C03|" + json.dumps(work).encode() + b"\n")
                    sample["turn"] = 18
                    stream.write(scout.PREFIX + json.dumps(sample).encode() + b"\n")

            output = io.StringIO()
            with patch("time.sleep", append_events), contextlib.redirect_stdout(output):
                watch(log, Path(temp) / "turns.db", limit=2, skip_existing=True)
            self.assertNotIn("C04", output.getvalue())
            self.assertIn("궁수 +3.40", output.getvalue())
            self.assertIn("문자 +2.60", output.getvalue())
