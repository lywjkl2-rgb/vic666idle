"""C07.4 boundary checks and synthetic G09 examples."""
import sqlite3
import unittest

from journal import Evidence, describe
from g08 import PublicContext
from c03_adapter import evaluate_c03_snapshot
from evaluator import ChoiceCandidate


class Integration74(unittest.TestCase):
    def test_hut_next_turn_only_between_turns(self):
        with sqlite3.connect(":memory:") as db:
            evidence = Evidence(db, "sample", ())
        db.close()
        evidence.huts = {(14, 1, 2): "seen", (15, 1, 2): "gone"}
        e = dict(turn=14, kind="hut_reward", x=1, y=2)
        for phase in (True, None, False):
            self.assertIs(evidence.compare(dict(e, my_turn=phase), 1)[0], phase is False)
        self.assertIsNone(evidence.compare(dict(e, my_turn=False, y=3), 1)[0])
        self.assertIsNone(evidence.compare(dict(e, my_turn=False, turn=13), 1)[0])

    def test_live_flags(self):
        c = PublicContext()
        def add(kind, **fields):
            c.observe(dict(kind=kind, turn=25, **fields))
        add("notification", ntype="NOTIFICATION_DISCOVER_RESOURCE", text="말 자원을 발견했습니다!")
        self.assertFalse(c.snapshot(25, 1).get("iron_discovered"))
        add("notification", ntype="NOTIFICATION_DISCOVER_RESOURCE", text="철 자원을 발견했습니다!")
        add("government_changed", type="GOVERNMENT_OLIGARCHY")
        add("policy_changed", slot=1, name="아고게")
        add("envoy_changed", other_name="모헨조다로", suzerain=True)
        flags = ["oligarchy_active", "agoge_active", "suzerain_mohenjo"]
        self.assertTrue(all(c.snapshot(25, 1)[k] for k in flags + ["iron_discovered"]))
        add("government_changed", name="고전 공화제")
        add("policy_changed", slot=1)
        add("envoy_changed", other_name="모헨조다로", suzerain=False)
        self.assertFalse(any(c.snapshot(25, 1)[k] for k in flags))
        self.assertEqual(c.snapshot(24, 1), {})
        self.assertIn("획득 원인 미확인", describe(dict(kind="tile_acquired", gold_change=-50)))

    def test_g09_choices(self):
        choices = [ChoiceCandidate(k, k, category, cost, rate, base)
                   for k, category, cost, rate, base in [
                       ("spearman", "military", 65, 9, 24), ("archer", "military", 60, 9, 22),
                       ("settler", "domestic", 80, 9, 36), ("iron_working", "domestic", 120, 6, 32)]]
        data = dict(turn=25, settler_number=3, oligarchy_active=True, agoge_active=True,
                    suzerain_mohenjo=True, iron_discovered=True)
        r = evaluate_c03_snapshot(data, candidates=choices)
        self.assertEqual({a.choice_id: (a.t_eff, a.score) for a in r.early_choices},
                         dict(spearman=(3, 9.66), archer=(3, 7.7), settler=(8, 5.), iron_working=(10, 3.7)))
        other = evaluate_c03_snapshot(dict(data, disaster_fertilized_tiles_unverified=7), candidates=choices)
        self.assertEqual(r.early_choices, other.early_choices)
        self.assertTrue(any("산출" in s for s in other.uncertainties))

    def test_camps(self):
        cities = [dict(coord=coord, founded_turn=t) for coord, t in
                  [((18, 38), 1), ((16, 33), 18), ((23, 38), 22)]]
        events = [dict(turn=t, point=[action, "camp", x, y, detail]) for t, action, x, y, detail in [
            (17, "seen", 14, 31, ""), (18, "out", 14, 31, ""), (19, "seen", 16, 44, "fog_tooltip"),
            (21, "back", 14, 31, ""), (23, "seen", 25, 35, "fog_tooltip"),
            (25, "gone", 14, 31, "in_sight"), (25, "back", 25, 35, ""), (25, "back", 16, 44, "")]]
        for t, expected in [(17, [.92]), (18, [2.99]), (23, [2.66, 1.78, .59]), (25, [2.10, 1.31, 0.])]:
            r = evaluate_c03_snapshot(dict(turn=t, g09=True, self_cities=cities, events=events))
            self.assertEqual([a.score for a in r.outpost_actions if a.action_id.startswith("camp_")], expected)
