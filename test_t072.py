"""G07 synthetic calibration and T07.2 integration checks."""
import json
import sqlite3
import unittest

from collector import Collector
from c03_adapter import evaluate_c03_snapshot
from evaluator import (ChoiceCandidate, ObservationFact, compute_effective_turns,
                       evaluate_early_choices, evaluate_pantheons)
from journal import describe


def camp(report):
    return next(a for a in report.outpost_actions if a.action_id.startswith("camp_"))


class Calibration(unittest.TestCase):
    def test_camp_priority_decay_and_cap(self):
        near = dict(coord=(2, 3), dist_city=4, dist_civilian=3, combat_units_seen=2,
                    scout_alerted=True, t_resp=2, source_type="fog_camp", last_seen_turn=17)
        direct = dict(coord=(2, 3), dist_city=6, last_seen_turn=17)

        def score(turn, *items):
            return camp(evaluate_c03_snapshot(dict(turn=turn, outposts=items))).score

        self.assertEqual(score(17, near), 8.03)
        self.assertEqual(score(17, dict(near, t_resp=1)), 8.50)
        self.assertEqual(score(17, near, direct), 1.05)
        self.assertEqual(score(17, direct, near), 1.05)
        self.assertEqual(score(18, near), 7.09)
        self.assertEqual(score(30, near), 1.89)
        self.assertEqual(score(17, near, dict(direct, last_seen_turn=18)), 8.03)
        self.assertEqual(score(17, dict(near, cleared=True, exists=False)), 8.03)

    def test_live_camp_memory_and_direct_gone(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        c = Collector(db)

        def sample(turn, points):
            data = dict(turn=turn, v=2, visible=5, revealed=20, contacts=[], sites=[],
                        lands=[], hint=None, points=points)
            c.feed(b"VIC666S|" + json.dumps(data).encode())

        def event(turn, action, detail):
            data = dict(turn=turn, point=[action, "camp", 2, 3, detail])
            c.feed(b"VIC666C03|" + json.dumps(data).encode())

        sample(17, [])
        event(17, "seen", "fog_tooltip")
        self.assertIn("점수 보류", c.last_evaluation.site_diagnostics[-1])
        self.assertFalse(c.evaluate_latest(allow_fog_tooltip=False).site_diagnostics)
        sample(18, [])
        self.assertIn("0.75", camp(c.last_evaluation).reasons[0])
        sample(19, [[2, 3, "camp", 6]])
        self.assertEqual(camp(c.last_evaluation).score, 1.05)
        event(19, "gone", "fog_tooltip")
        self.assertTrue(camp(c.last_evaluation).feasible)
        event(19, "gone", "in_sight")
        self.assertFalse(camp(c.last_evaluation).feasible)
        sample(20, [])
        self.assertFalse(camp(c.last_evaluation).feasible)
        sample(21, [[2, 3, "camp", 6]])
        self.assertTrue(camp(c.last_evaluation).feasible)
        c.reset()
        sample(21, [])
        self.assertFalse(c.last_evaluation.site_diagnostics)

    def test_holy_site_and_cap(self):
        candidate = ChoiceCandidate("archer", "궁수", "military", 60, 5, 22)
        facts = [ObservationFact(f"{owner}:{i},1", "district:HOLY_SITE", "direct_vision",
                                 17, 17, modifiers={"archer": 3.}) for owner in (1, 2) for i in range(6)]
        result, = evaluate_early_choices(current_turn=17, speed="online", difficulty="emperor",
                                         candidates=[candidate], observations=facts)
        self.assertEqual(result.delta_v_obs, 24)
        from site_tracker import SiteObservationTracker
        tracker = SiteObservationTracker()
        tracker.sample(23, [[7, 3, 4, "district", "성지", False]])
        self.assertEqual(tracker.evaluate(23)[0][0].modifiers, {"archer": 3., "settler": 1.})
        tracker.sample(24, [[7, 3, 4, "district", "성지", True]])
        self.assertEqual(tracker.evaluate(24)[0][0].modifiers, {"archer": 1.5, "settler": 1.5})

    def test_fertility(self):
        for cities, horizon, speed, score in [(1, 10, "online", 28.5), (2, 30, "online", 46),
                                               (1, 10, "quick", 37)]:
            result, = evaluate_pantheons(available_pantheons=["fertility_rites"], cities=cities,
                                         speed=speed, horizon=horizon)
            self.assertEqual(result.score, score)
        report = evaluate_c03_snapshot(dict(turn=16, events=[dict(pantheon=[[18, "다산 제의"]])]))
        self.assertEqual(report.pantheon_results[0].pantheon_id, "fertility_rites")

    def test_pressure_needs_two_public_battles_not_kill_duplicates(self):
        battle = dict(turn=17, id=1, direct_vision=True)
        battles = [battle, battle, dict(battle, id=2, turn=20), dict(battle, id=3, direct_vision=False)]
        data = dict(turn=19, barbarian_battles=battles)
        self.assertFalse(evaluate_c03_snapshot(data).observations)
        battles.append(dict(battle, id=4, turn=18))
        report = evaluate_c03_snapshot(data)
        self.assertEqual(report.observations[0].modifiers, {"discipline": 4., "slinger": 2.5})
        self.assertFalse(any(a.action_id.startswith("camp_") for a in report.outpost_actions))

    def test_journal_and_boost_times(self):
        self.assertIn("턴 종료 비교", describe(dict(kind="policy_changed", src="turn_end")))
        self.assertIn("선행 영감", describe(dict(kind="civic_completed", boosted=True)))
        for cost, rate, expected in [(110, 4, [14, 9]), (80, 4.5, [9, 6])]:
            self.assertEqual([compute_effective_turns(cost, "online", rate, boosted=b)
                              for b in (False, True)], expected)
