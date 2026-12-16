import json
import sqlite3
import unittest

import scout
from collector import Collector


class HutTransitions(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.c = Collector(self.db)

    def event(self, action, turn=14, detail=""):
        data = dict(turn=turn, point=[action, "hut", 14, 35, detail])
        return self.c.feed(b"VIC666C03|" + json.dumps(data).encode())

    def sample(self, turn=14, visible=True):
        data = dict(v=2, turn=turn, visible=10, revealed=20, contacts=[], sites=[],
                    lands=[], hint=None, points=[[14, 35, "hut", 1]] if visible else [])
        return self.c.feed(scout.PREFIX + json.dumps(data).encode())

    def test_out_back_gone_same_turn(self):
        self.event("seen", detail="new")
        self.assertIn("방문 경로", self.sample())
        self.assertIn("일시 숨김", self.event("out"))
        hidden = self.sample(visible=False)
        self.assertIn("일시 숨김", hidden)
        self.assertNotIn("방문 경로", hidden)
        self.event("back")
        self.assertIn("방문 경로", self.sample())
        self.assertIn("추천 종료", self.event("gone", detail="in_sight"))
        self.assertNotIn("부족 마을", scout.report(self.db, self.c.segment, 14))
        self.assertNotIn("부족 마을", self.sample(visible=False))

    def test_gone_on_return_and_segment_isolation(self):
        self.sample()
        self.event("out")
        self.sample(visible=False)
        self.assertIn("일시 숨김", self.sample(15, False))
        self.assertIn("추천 종료", self.event("gone", 15, "on_return"))
        self.assertNotIn("부족 마을", scout.report(self.db, self.c.segment, 15))
        self.assertIn("일시 숨김", scout.report(self.db, self.c.segment, 14))
        self.c.reset()
        self.assertIn("방문 경로", self.sample())
