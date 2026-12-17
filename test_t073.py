"""Synthetic C07.3 and G08 integration. Run from the checkout root."""
import json
import sqlite3
import unittest
from pathlib import Path

from journal import LiveCollector, describe, parse
from c03_adapter import evaluate_c03_snapshot
from evaluator import ChoiceCandidate, ObservationFact
from g08 import PublicContext, apply_friendship_adjustment, hex_distance, settler_cost_std


def candidate(name, cost=80, rate=8):
    return ChoiceCandidate(name, name, "domestic", cost, rate, 36)


class G08Tests(unittest.TestCase):
    def test_friendship_is_owner_specific_and_preserves_defense(self):
        f = ObservationFact("7:1,2", "district:CAMPUS", "direct_vision", 21, 21,
                            modifiers=dict(archer=4., writing=4., settler=1.5, slinger=-1.))
        self.assertEqual(apply_friendship_adjustment(f, {"9"}), f)
        adjusted = apply_friendship_adjustment(f, {"7"})
        self.assertEqual(adjusted.modifiers["slinger"], -1.)
        self.assertEqual(adjusted.modifiers["archer"], 0)
        self.assertEqual(adjusted.modifiers["writing"], 4.60)
        self.assertAlmostEqual(adjusted.modifiers["settler"], 1.725)
        self.assertEqual(f.modifiers["archer"], 4.)
        report = evaluate_c03_snapshot(dict(turn=21, contacts=[
            dict(civ_id=7, official_met=True, declared_friendship=True)],
            barbarian_battles=[dict(id=1, turn=21, direct_vision=True,
                                    mounted_barb_confirmed=True, is_barbarian_confirmed=True)]),
            candidates=[candidate("slinger")])
        self.assertEqual(report.early_choices[0].delta_v_obs, 3.5)

    def test_distances_and_camp_promotion(self):
        self.assertEqual(hex_distance((16,44), (18,38)), 6)
        self.assertEqual(hex_distance((0,1), (1,2)), 1)
        self.assertEqual(hex_distance((0,1), (19,1), 20), 1)
        data = dict(self_cities=[(18,38)], events=[
            dict(turn=16, point=["seen","camp",16,44,"fog_tooltip"]),
            dict(turn=19, point=["back","camp",16,44,""])])
        for turn, score in [(16,.89),(18,.68),(19,1.05)]:
            report = evaluate_c03_snapshot(dict(data, turn=turn))
            camps = [a for a in report.outpost_actions if a.action_id.startswith("camp_")]
            self.assertEqual([a.score for a in camps], [score])

    def test_costs_and_progress(self):
        self.assertEqual([settler_cost_std(i) for i in (1,2,3)], [80,110,140])
        for n, turns in [(1,5),(2,7),(3,9)]:
            report = evaluate_c03_snapshot(dict(turn=5, settler_number=n), candidates=[candidate("settler")])
            self.assertEqual(report.early_choices[0].t_eff, turns)
        data = dict(turn=23, boosted=["관개","청동 기술"], completed=["청동 기술"])
        r = evaluate_c03_snapshot(data, candidates=[candidate("관개",50,4), candidate("청동 기술")])
        irrigation, bronze = r.early_choices
        self.assertEqual(irrigation.t_eff, 4)
        self.assertTrue(irrigation.feasible)
        self.assertFalse(bronze.feasible)
        self.assertEqual(bronze.score, 0.)

    def test_partial_city_list_and_expiry(self):
        c = PublicContext()
        c.observe(dict(turn=14, kind="journal_start"))
        c.observe(dict(turn=17, kind="city_founded", x=17, y=34))
        self.assertNotIn("self_cities", c.snapshot(17, 1))
        c.observe(dict(turn=20, kind="diplo_state", other_id=7, state_type="DIPLO_STATE_FRIENDLY"))
        self.assertFalse(c.friends)
        c.observe(dict(turn=21, kind="diplo_state", other_id=7, state_type="DIPLO_STATE_DECLARED_FRIEND"))
        self.assertEqual(c.snapshot(20,1), {})
        c.observe(dict(turn=22, kind="diplo_state", other_id=7, state_type="DIPLO_STATE_NEUTRAL"))
        self.assertFalse(c.friends)

    def test_live_context_segment_and_battle_filter(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        c = LiveCollector(db, Path("."))
        def send(turn, kind, **kw):
            c.feed(b"VIC666J|" + json.dumps(dict(v=1,turn=turn,kind=kind,**kw)).encode())
        send(1, "journal_start")
        send(1, "city_founded", x=2, y=7)
        send(3, "prod_completed", cat="unit", name="개척자")
        self.assertEqual(c.context.snapshot(3,1)["self_cities"], [(2,7)])
        self.assertEqual(c.context.snapshot(3,1)["settler_number"], 2)
        for src, defender in [("combat","전사"), ("killed","야만인 기마병"), ("combat","야만인 기마병")]:
            send(4, "combat", src=src, side="attacker", defender=defender)
        self.assertEqual(len(c.context.battles), 1)
        for t, active in [(4,True),(6,True),(7,False)]:
            report=evaluate_c03_snapshot(dict(turn=t, **c.context.snapshot(t,1)))
            self.assertEqual(bool(report.observations), active)
        c.dirty = False
        c.reset()
        self.assertFalse(c.context.battles)
        self.assertFalse(c.context.cities)

    def test_c073_labels(self):
        for kind, data, phrase in [
            ("notification",dict(text="폭풍"),"폭풍"),
            ("random_event",dict(event_type="FLOOD",severity=2),"강도 2"),
            ("promotion_ready",dict(unit_id=3,src="turn_end"),"턴 종료 확인")]:
            event=parse(json.dumps(dict(kind=kind,turn=4,v=1,**data)))
            self.assertIn(phrase,describe(event))
