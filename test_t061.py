import json
import sqlite3
import unittest

from collector import Collector
import scout


class StorageAndReplay(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE turns(segment TEXT, turn INTEGER, cities INTEGER,"
                        "PRIMARY KEY(segment,turn))")
        self.db.execute("INSERT INTO turns VALUES('old',12,1)")
        self.c = Collector(self.db)

    def event(self, turn=19, **data):
        return self.c.feed(b"VIC666C03|" + json.dumps(dict(turn=turn, **data)).encode())

    def sample(self, turn, done=None):
        data = dict(v=2, turn=turn, visible=5, revealed=20, contacts=[[7, "major", "스코틀랜드"]],
                    sites=[] if done is None else [[7, 15, 25, "district", "캠퍼스", done]],
                    lands=[], hint=None, points=[])
        self.c.feed(scout.PREFIX + json.dumps(data).encode())

    def test_storage_and_segment(self):
        self.sample(19)
        for _ in range(10):
            self.event(work=[7, 15, 25, "캠퍼스", 0, "fog_complete"])
        self.event(tip=[15, 25, "fog_matched", ""])
        self.event(pantheon=[[5, "신성의 반짝임"]])
        self.event(pantheon=None, why="chosen")
        self.event(pantheon_chosen=[5, "신성의 반짝임"])
        rows = self.db.execute("SELECT kind,payload FROM observation_events ORDER BY seq").fetchall()
        self.assertEqual([r[0] for r in rows], ["work","tip","pantheon","pantheon","pantheon_chosen"])
        self.assertEqual(json.loads(rows[0][1])["work"][4], 0)
        self.assertEqual(json.loads(rows[3][1])["why"], "chosen")
        self.c = Collector(self.db)
        self.assertEqual(self.db.execute("SELECT * FROM turns").fetchall(), [("old",12,1)])
        self.sample(19)
        self.assertFalse(self.c.last_evaluation.site_diagnostics)
        self.event(work=[7, 15, 25, "캠퍼스", 0, "fog_complete"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM observation_events").fetchone()[0], 6)

    def test_direct_work_precedes_sample_and_unknown_science(self):
        self.event(18, work=[7,15,25,"캠퍼스",3,"site"])
        self.sample(18, False)
        self.sample(19, True)
        self.assertIn("과학 미확인", self.c.last_evaluation.site_diagnostics[0])
        self.event(work=[7,15,25,"캠퍼스",1,"site_complete"])
        self.assertIn("문자 +6.00", self.c.last_evaluation.site_diagnostics[0])
        self.sample(19)
        self.event(work=[7,15,25,"캠퍼스",5,"fog_complete"])
        self.assertIn("문자 +6.00", self.c.last_evaluation.site_diagnostics[0])

    def test_conflicts_no_science(self):
        self.sample(19, False)
        for status in ("site_complete", "conflict", "tooltip-only"):
            self.event(work=[7,15,25,"캠퍼스",3,status])
        self.assertIn("과학 미확인", self.c.last_evaluation.site_diagnostics[0])
        self.assertIn("완공 상태 불일치", self.event(tip=[15,25,"plot_mismatch","complete"]))
        self.assertIn("이름 중복", self.event(tip=[15,25,"parse_fail","multi"]))

    def test_fog_does_not_leak(self):
        self.sample(19)
        self.event(work=[8,15,25,"캠퍼스",1,"fog_complete"])
        self.assertFalse(self.c.last_evaluation.site_diagnostics)
        self.event(work=[7,15,25,"캠퍼스",1,"fog_complete"])
        self.assertIn("문자 +5.10", self.c.last_evaluation.site_diagnostics[0])
        self.assertFalse(self.c.evaluate_latest(allow_fog_tooltip=False).site_diagnostics)
        self.sample(24)
        self.assertIn("사실 신뢰도 0.70 / 과학 0.35", self.c.last_evaluation.site_diagnostics[0])

    def test_site_complete_work_before_changed_sample(self):
        self.sample(19, False)
        self.event(work=[7,15,25,"캠퍼스",1,"site_complete"])
        self.sample(19, True)
        self.assertIn("문자 +6.00", self.c.last_evaluation.site_diagnostics[0])
        self.event(work=[7,15,25,"캠퍼스",0,"site_complete"])
        self.assertIn("문자 +5.00", self.c.last_evaluation.site_diagnostics[0])
        self.event(work=[7,15,25,"캠퍼스",None,"site_complete"])
        self.assertIn("문자 +4.50", self.c.last_evaluation.site_diagnostics[0])

    def test_own_tip_retires_old_rival(self):
        self.sample(19, True)
        self.sample(20)
        self.event(20, tip=[15,25,"not_foreign","own"])
        self.assertFalse(self.c.last_evaluation.site_diagnostics)
        self.assertEqual(len(self.c.tracker.archived), 1)
