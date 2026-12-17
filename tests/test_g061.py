"""Synthetic G06.1 transitions, separate from the player's C06 recordings."""
import unittest

from evaluator import (ChoiceCandidate, confidences, evaluate_early_choices,
                       weighted_modifier)
from site_tracker import SiteObservationTracker


class TrackerCases(unittest.TestCase):
    def setUp(self):
        self.t = SiteObservationTracker()

    def work(self, turn, status, value=1, owner=7, name="캠퍼스"):
        kind = "wonder" if name == "피라미드" else "district"
        sites = [[owner, 15, 25, kind, name, status == "site_complete"]]
        if status.startswith("site"):
            self.t.visible.add((15, 25))
        return self.t.ingest_c06_work(turn, [owner, 15, 25, name, value, status],
                                      {"7", "8"}, sites)

    def fact(self, turn):
        fact, = self.t.evaluate(turn)[0]
        return fact

    def test_a_direct_then_lost(self):
        self.work(16, "fog_tooltip")
        self.work(17, "site")
        self.work(18, "site")
        self.work(19, "site_complete")
        self.t.sample(19, [])
        self.assertFalse(self.work(19, "fog_complete", 5))
        f = self.fact(24)
        self.assertEqual((f.completed_seen_turn, f.completed_turn), (19, 19))
        self.assertEqual(f.science_source, "direct_vision")
        self.assertEqual(confidences(f, 24), (.85, .50))
        self.assertEqual([weighted_modifier(f, k, 24) for k in ("archer", "writing", "settler")],
                         [1.70, 4.57, 1.27])

    def test_b_unknown_completion_turn(self):
        self.work(16, "fog_tooltip")
        self.work(19, "fog_complete")
        self.assertEqual(weighted_modifier(self.fact(19), "writing", 19), 5.1)
        self.work(24, "site_complete")
        fact = self.fact(24)
        self.assertEqual((fact.completed_seen_turn, fact.completed_turn), (19, None))
        self.assertEqual(weighted_modifier(fact, "writing", 24), 6.)

    def test_c_duplicates(self):
        for _ in range(10):
            self.work(19, "fog_complete")
        rec, = self.t.records.values()
        self.assertEqual(rec.duplicate_count, 9)
        self.assertEqual(weighted_modifier(self.fact(19), "writing", 19), 5.10)

    def test_d_science(self):
        for status, expected in [("fog_complete", [3.82, 4.25, 5.1, 6.8, 8.5, 8.5]),
                                 ("site_complete", [4.5, 5., 6., 8., 10., 10.])]:
            for science, value in zip((None, 0, 1, 3, 5, 8), expected):
                self.work(19, status, science)
                self.assertEqual(weighted_modifier(self.fact(19), "writing", 19), value)

    def test_order_conflict(self):
        self.work(19, "site_complete")
        self.work(16, "fog_tooltip")
        self.work(20, "fog_tooltip")
        f = self.fact(20)
        self.assertEqual((f.first_seen_turn, f.last_seen_turn, f.construction_status),
                         (16, 19, "complete"))
        self.assertEqual(len(self.t.conflicts), 1)

    def test_ownership(self):
        self.work(19, "site_complete")
        self.work(22, "site_complete", owner=0)
        self.assertEqual((len(self.t.records), len(self.t.archived)), (0, 1))
        self.work(23, "fog_complete", owner=8)
        self.assertEqual(self.fact(23).first_seen_turn, 23)

    def test_wonder_notice(self):
        def score(turn):
            c = ChoiceCandidate("pyramids", "피라미드", "wonder", 220, 8, 132)
            return evaluate_early_choices(current_turn=turn, difficulty="emperor", speed="online",
                                          observations=[self.fact(turn)], candidates=[c])[0]
        self.work(19, "fog_complete", None, name="피라미드")
        self.assertTrue(score(19).feasible)
        self.assertEqual(score(19).delta_v_obs, -8.5)
        self.t.public_wonder(20, "피라미드")
        self.assertFalse(score(20).feasible)
        self.assertEqual(score(20).score, 0)

    def test_direct_wonder_and_later_fog(self):
        self.work(19, "site_complete", None, name="피라미드")
        self.work(20, "fog_complete", None, name="피라미드")
        self.assertEqual(self.fact(20).invalidates, ("pyramids",))
        self.assertEqual(confidences(self.fact(20), 20), (.97, 0))

    def test_encampment_and_pillage(self):
        self.work(19, "site_complete", None, name="주둔지")
        self.assertEqual(self.fact(19).modifiers, {"archer": -9, "settler": 9})
        self.t.observe(20, 7, (15, 25), "주둔지", "district", "pillaged", "direct_vision")
        self.assertEqual(confidences(self.fact(22), 22), (.7, 0))
        self.assertEqual(weighted_modifier(self.fact(22), "archer", 22), -1.4)
