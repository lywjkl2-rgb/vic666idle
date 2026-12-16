import json
import sqlite3
import unittest
import scout
from collector import Collector,LOADED

class Scouting(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.c = Collector(self.db)
        self.d = dict(v=1,turn=4,visible=10,revealed=20,
                      contacts=[[1,"major","로마"],[3,"minor","서울"]],
                      sites=[[1,2,3,"wonder","피라미드",False],[3,4,5,"district","캠퍼스",False]])

    def feed(self,**values):
        return self.c.feed(scout.PREFIX+json.dumps(self.d | values).encode())

    def test_repeat_and_loss(self):
        a=self.feed()
        self.assertIn("대체 생산",a)
        self.assertEqual(self.feed(),"정찰 중복")
        b=self.feed(turn=5,sites=[])
        self.assertIn("4턴에 공사 중 확인 · 현재 미상",b)
        self.assertNotIn("대체 생산",b)
        self.assertEqual(a,scout.report(self.db,self.c.segment,4))
        self.assertEqual(self.feed(turn=6).count("대체 생산"),1)

    def test_reload(self):
        self.feed()
        self.c.feed(LOADED)
        self.assertNotIn("피라미드",self.feed(contacts=[],sites=[]))

    def test_completed(self):
        self.feed()
        self.assertNotIn("대체 생산",self.feed(turn=5,sites=[[1,2,3,"wonder","피라미드",True]]))

    def test_invalid(self):
        for kwargs in [dict(turn=True),dict(visible=30),dict(secret=1),dict(contacts=[]),
                       dict(sites=self.d["sites"]*2),dict(contacts=[[1,"minor","\x1b"]])]:
            self.assertEqual(self.feed(**kwargs),"정찰 거부")
        self.assertEqual(self.db.execute("select count(*) from scout").fetchone()[0],0)

    def test_order(self):
        self.feed(turn=5)
        self.assertEqual(self.feed(),"정찰 역순 보류")
        self.assertEqual(scout.report(self.db,self.c.segment,4),"정찰 기록 없음")

    def test_weights(self):
        for k in ("camp","hut"):
            self.assertGreater(scout.weight(k,1),scout.weight(k,6))
            self.assertEqual(scout.weight(k,-1),0)
        self.assertGreater(scout.weight("camp",2),scout.weight("hut",2))

    def test_land_before_diplomacy(self):
        v=dict(v=2,lands=[[2,"스코틀랜드","스털링",5,6,False]],points=[],hint=None,
               sites=[[2,5,6,"district","캠퍼스",False]],contacts=[[9,"minor","서울"]])
        a=self.feed(**v)
        self.assertIn("공식 조우 전",a)
        self.assertNotIn("외교 화면",a)
        v["contacts"].append([2,"major","스코틀랜드"])
        b=self.feed(**v)
        self.assertIn("외교 화면",b.split("추천 · ")[1])
        self.assertNotIn("공식 조우 전",b)

    def test_points_and_visibility(self):
        v=dict(v=2,contacts=[],lands=[],points=[[1,3,"camp",2],[3,4,"hut",5]],hint=None,sites=[])
        a=self.feed(**v)
        self.assertIn("야만인 주둔지",a.split("추천 · ")[1])
        self.assertEqual(self.feed(**v),"정찰 중복")
        v["points"]=[]
        self.assertNotIn("부족 마을",self.feed(**v))

    def test_reject_bad_v2(self):
        v=dict(v=2,lands=[],points=[],hint=None)
        for val in (dict(hint=["abc"]),dict(points=[[1,1,"hut",True]]),
                    dict(points=[[1,1,"camp",1]]*2),dict(lands=[[2,"a","b",1,1,0]])):
            self.assertEqual(self.feed(**(v|val)),"정찰 거부")

    def test_old_free_city(self):
        self.assertNotIn("자유 도시",self.feed(contacts=[[62,"minor","자유 도시"]],sites=[]))

    def test_vatican_and_arrival(self):
        msg=self.feed(v=2,contacts=[[3,"minor","바티칸 시국"]],sites=[],hint=None,
                      lands=[[3,"바티칸 시국","바티칸 시국",2,4,False]],
                      points=[[1,1,"hut",0],[3,3,"hut",-1]])
        self.assertNotIn("바티칸 시국 바티칸 시국",msg)
        self.assertIn("도착",msg)
        self.assertNotIn("방문 경로",msg)

    def test_diagnostics(self):
        self.assertIn("T03.3",self.c.feed(b"VIC666 Scout ready T03.3"))
        self.assertIn("경로",self.c.feed(b"VIC666 Scout tip missing"))
        self.assertIn("식별 성공",self.c.feed(b"VIC666 Scout tip matched"))
        self.assertEqual(self.db.execute("select count(*) from scout").fetchone()[0],0)
