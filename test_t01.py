import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from collector import Collector, Reader, LOADED, PREFIX
from evaluation import evaluate


def line(turn=12, cities=2):
    return (b'[01] VIC666Collector: VIC666|{"v":1,"kind":"turn_start",'
            b'"turn":%d,"cities":%d}\r\n' % (turn, cities))


class Logs(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.c = Collector(self.db)

    def rows(self, table="turns"):
        return self.db.execute("SELECT turn,cities FROM " + table).fetchall()

    def test_prefix_and_zero(self):
        self.assertIsNone(self.c.feed(b"other context"))
        self.c.feed(line(0, 0))
        self.c.feed(line().split(b": ", 1)[1])
        self.assertEqual(self.rows(), [(0, 0), (12, 2)])

    def test_invalid(self):
        for value in (b'true', b'1.0', b'null', b'-1', b'9223372036854775808', b'"2"'):
            self.assertEqual(self.c.feed(line().replace(b':2}', b':' + value + b'}')), "거부")
        for bad in (PREFIX + b'\xff', PREFIX + b'[]', line()[:-4],
                    line().replace(b'"v":1', b'"v":true'),
                    line().replace(b'"v":1', b'"v":2'),
                    line().replace(b'turn_start', b'other'),
                    line().replace(b',"cities":2', b''),
                    line().replace(b'}', b',"turn":1}'),
                    line().replace(b'}', b',"map_seed":123}')):
            self.assertEqual(self.c.feed(bad), "거부")
        self.assertFalse(self.rows())

    def test_duplicate_conflict(self):
        self.c.feed(line())
        self.c.feed(line(13))
        self.assertEqual(self.c.feed(line()), "중복")
        for _ in range(2):
            self.assertEqual(self.c.feed(line(12, 4)), "충돌")
        self.assertEqual(self.rows(), [(12, 2), (13, 2)])
        self.assertEqual(self.rows("conflicts"), [(12, 4)])
        self.assertEqual(self.c.feed(line(5)), "역순 기록 보류")

    def test_reload(self):
        self.c.feed(line())
        first = self.c.segment
        self.c.feed(b"context: " + LOADED + b"\n")
        self.assertNotEqual(first, self.c.segment)
        self.assertEqual(self.c.feed(line()), "저장")
        self.assertEqual(len(self.rows()), 2)

    def test_poll(self):
        reader = Reader(self.c)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.txt"
            path.write_bytes(line() + line(13)[:-2])
            self.assertEqual(list(reader.poll(path)), ["저장"])
            with path.open("ab") as file:
                file.write(b"\n")
            self.assertEqual(list(reader.poll(path)), ["저장"])
            self.assertEqual(list(reader.poll(path)), [])
            first = self.c.segment
            path.write_bytes(line())
            self.assertEqual(list(reader.poll(path)), ["저장"])
            self.assertNotEqual(first, self.c.segment)


class Scores(unittest.TestCase):
    def test_g01(self):
        # Each row gives a cost, speed, effective rate, base, multiplier,
        # boost, fresh observed effects and score from the submitted table.
        rows = [
            (35,'.50',6,18,'1.05','0',[], '6.30'),
            (35,'.50',6,18,'1.05','0',[8,6], '11.20'),
            (30,'.50',6,21,'1','0',[], '7.00'),
            (30,'.50',6,21,'1','0',[-4], '5.67'),
            (50,'.50',3,24,'1','0',[], '2.67'),
            (50,'.50',3,24,'1','.4',[2], '5.20'),
            (60,'.67',7.5,22,'1.15','0',[], '4.22'),
            (60,'.67',8.5,22,'1.15','0',[2], '5.52'),
            (60,'.67',8.5,22,'1.15','0',[2,-6], '4.14'),
            (80,'.67',7.5,36,'1','0',[], '4.50'),
            (80,'.67',7.5,36,'1','0',[], '4.50'),
            (80,'.67',7.5,36,'1','0',[8], '5.50'),
            (30,'.67',7.5,12,'1','0',[], '4.00'),
            (30,'.67',8.5,12,'1','0',[3], '5.00'),
            (30,'.67',8.5,12,'1','0',[3], '5.00'),
            (60,'.50',10,22,'1.25','0',[], '9.17'),
            (60,'.50',10,22,'1.25','0',[6], '11.67'),
            (80,'.50',10,36,'1','0',[], '9.00'),
            (80,'.50',10,36,'1','0',[], '9.00'),
            (220,'.50',10,132,'.80','0',[], '9.60'),
            (220,'.50',10,132,'.80','0',[-66], '4.80'),
        ]
        for i, (cost, speed, rate, base, m, boost, weights, score) in enumerate(rows):
            with self.subTest(row=i):
                facts = [(n, "fact", 0, w) for n, w in enumerate(weights)]
                result = evaluate(i, cost, speed, rate, base, m, boost=boost, observations=facts)
                self.assertEqual(result["score"], Decimal(score))
                self.assertEqual(list(result["reasons"].values()), weights)

    def test_memory(self):
        def wonder(turn, seen, **extra):
            return evaluate("wonder", 220, ".5", 10, 132, ".80", turn=turn,
                            observations=[("tile", "site", t, -66) for t in seen], **extra)
        self.assertEqual(wonder(45, [42])["score"], Decimal("6.24"))
        self.assertEqual(wonder(46, [42,46,46]), wonder(46, [46]))
        self.assertIsNone(wonder(46, [42], available=False))
        with self.assertRaises(ValueError):
            wonder(42, [46])
        with self.assertRaises(TypeError):
            wonder(42, [42], map_seed=1)

    def test_stale_contact(self):
        result = evaluate("scout", 30, ".67", 8.5, 12, turn=16,
                          observations=[("city", "contact", 14, 3)])
        self.assertEqual(result["score"], Decimal("4.80"))
