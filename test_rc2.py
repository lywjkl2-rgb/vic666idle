"""Synthetic integration tests for C07.5 and G10."""
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

import experiments
from c03_adapter import evaluate_c03_snapshot
from evaluator import ChoiceCandidate
from journal import describe


def camp(distance, units=1, turn=8, **kw):
    record = dict(coord=[3, 2], dist_city=distance, combat_units_seen=units, last_seen_turn=8, **kw)
    report = evaluate_c03_snapshot(dict(g10=True, turn=turn, outposts=[record]))
    return next(a for a in report.outpost_actions if a.action_id == "camp_3_2")


class RC2Tests(unittest.TestCase):
    def test_distance_and_response(self):
        self.assertEqual([camp(d).score for d in range(9)],
                         [7.35, 6.56, 5.78, 3.32, 2.10, 1.71, 1.31, .92, .53])
        self.assertTrue(camp(None).pending)
        self.assertFalse(camp(0, 0).pending)
        self.assertEqual(camp(0, 0).score, 6.30)
        self.assertEqual(camp(3, turn=9).score, 2.99)
        self.assertEqual(camp(7, t_resp=5).score, .74)

    def test_observation_boundaries(self):
        self.assertEqual(camp(1, None).score, 3.33)
        self.assertEqual(camp(1, 0).score, 5.51)
        self.assertEqual(camp(1, 2).score, 7.61)
        self.assertEqual(camp(0, 10, dist_civilian=1, scout_alerted=True).score, 12.6)
        self.assertEqual(camp(0, 10, dist_civilian=1, source_type="fog_camp").score, 8.5)
        self.assertTrue(camp(3, source_type="fog_camp", cleared=True).feasible)
        self.assertFalse(camp(3, cleared=True).feasible)
        self.assertEqual(camp(3, source_type="fog_camp").score, 2.83)

    def test_contacts(self):
        sample = dict(v=2, turn=15, visible=3, revealed=4, sites=[], hint=None, points=[],
                      contacts=[[62,"minor","자유 도시"],[4,"minor","바티칸 시국"]],
                      lands=[[7,"스코틀랜드","",1,1,False]])
        with closing(sqlite3.connect(":memory:")) as db:
            run = experiments.Session(db)
            with patch("collector.c03_adapter.evaluate_c03_snapshot", wraps=evaluate_c03_snapshot) as evaluate:
                run.feed(b"VIC666S|" + json.dumps(sample).encode())
                self.assertEqual(evaluate.call_args.args[0]["met_minors"], [4])
            self.assertEqual(run.contacts, {"4"})
            self.assertFalse(any(f.fact_key == "official_contact" for f in run.last_evaluation.observations))
        report = evaluate_c03_snapshot(dict(turn=15, contacts=[dict(civ_id=62, owner_kind="free_city", official_met=True)]))
        self.assertFalse(report.observations)

    def test_spearman_reversion(self):
        c = ChoiceCandidate("spearman", "창병", "military", 65, 9, 24)
        for gov, policy, score in [(False,False,6.3),(True,True,9.66),(True,False,7.25),(False,False,6.3)]:
            r = evaluate_c03_snapshot(dict(turn=25, oligarchy_active=gov, agoge_active=policy), candidates=[c])
            self.assertEqual(r.early_choices[0].score, score)

    def test_government_source_and_diagnostics(self):
        for src, text in (("turn_end","턴 종료 비교"), ("turn_start","턴 시작 비교"), ("event","정부 이벤트")):
            self.assertIn(text, describe(dict(kind="government_changed", src=src)))
        with closing(sqlite3.connect(":memory:")) as db:
            run = experiments.replay_log(db, b"VIC666 Journal error snapshot units: private\n", True)
            self.assertEqual(run.counts["snapshot_errors"], 1)

    def test_summary_does_not_expose_event_payload(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "Lua.log"
            log.write_bytes(b"VIC666 Journal build C07.5\n"
                            b'VIC666J|{"v":1,"turn":11,"kind":"government_changed","src":"turn_end"}\n'
                            b'VIC666J|{"v":1,"turn":11,"kind":"governor_assigned","city":"private","established":true}\n'
                            b'VIC666 Journal error snapshot units: private\n')
            p = experiments.import_log(root, log)
            report = (p / "REPORT.md").read_text(encoding="utf8")
            self.assertNotIn("private", report)
            self.assertIn("턴 종료 1", report)
            self.assertIn("부임 완료 상태 1건", report)
            self.assertIn("상태 읽기 오류 1건", report)

    def test_zero_science_is_observed(self):
        for science, expected in ((None, 4.5), (0, 5.0)):
            site = dict(coord=(1, 2), district="CAMPUS", owner=2, status="complete", work_science=science)
            r = evaluate_c03_snapshot(dict(turn=10, sites=[site]),
                                      candidates=[ChoiceCandidate("writing", "문자", "domestic", 50, 6, 15)])
            self.assertEqual(r.early_choices[0].delta_v_obs, expected)
