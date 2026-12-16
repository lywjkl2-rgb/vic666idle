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

    def test_c04_events_and_ui_without_new_sample(self):
        def emit(**fields):
            line = b"VIC666C03|" + json.dumps(dict(turn=14, **fields)).encode()
            self.assertNotIn("오류", self.c.feed(line))

        emit(tip=[15, 25, "matched", ""])
        emit(work=[7, 15, 25, "캠퍼스", 1, "site"])
        self.event("seen", detail="new")
        sample = dict(v=2, turn=14, visible=89, revealed=252, lands=[], hint=None,
                      contacts=[[7, "major", "스코틀랜드"]], points=[[14, 35, "hut", 1]],
                      sites=[[7, 15, 25, "district", "캠퍼스", False]])
        self.c.feed(scout.PREFIX + json.dumps(sample).encode())
        from evaluator import ChoiceCandidate
        writing = ChoiceCandidate("writing", "문자", "domestic", 50, 5.0, 24, boosted=True)
        report = self.c.evaluate_latest(candidates=[writing])
        # Base 24 + official contact 2 + campus 3 + science 1, over 3 turns.
        self.assertEqual(report.early_choices[0].score, 10.0)
        self.assertIn("tip(15,25): matched", report.tip_diagnostics)
        self.event("gone", detail="in_sight")
        hut = next(a for a in self.c.last_evaluation.village_actions if a.action_id == "hut_14_35")
        self.assertFalse(hut.feasible)
        self.assertEqual(hut.score, 0)
        emit(pantheon=[[1, "신성의 반짝임"]])
        self.assertEqual(len(self.c.last_evaluation.pantheon_results), 1)
        emit(pantheon=None, why="chosen")
        emit(pantheon_chosen=[1, "신성의 반짝임"])
        self.assertEqual(self.c.last_evaluation.chosen_pantheon, (1, "신성의 반짝임"))
        self.assertEqual(self.c.last_evaluation.pantheon_results, ())
        self.sample(15)
        self.assertEqual(self.c.last_evaluation.tip_diagnostics, ())
        self.assertIsNone(self.c.last_evaluation.chosen_pantheon)
