"""T01: read the C01 v1 stream, never write raw game logs."""
import argparse
import json
import os
import sqlite3
import time
import uuid
import scout
from contextlib import closing
from pathlib import Path

PREFIX = b"VIC666|"
LOADED = b"vic666 collector loaded (C01 v0.1)"


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def parse(payload):
    data = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_object)
    if type(data) is not dict or set(data) != {"v", "kind", "turn", "cities"}:
        raise ValueError("schema")
    if data["kind"] != "turn_start" or data["v"] != 1:
        raise ValueError("version or kind")
    for key in ("v", "turn", "cities"):
        if type(data[key]) is not int or not 0 <= data[key] < 2**63:
            raise ValueError("integer")
    return data["turn"], data["cities"]


class Collector:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS turns(
                segment TEXT, turn INTEGER, cities INTEGER,
                PRIMARY KEY(segment, turn));
            CREATE TABLE IF NOT EXISTS conflicts(
                segment TEXT, turn INTEGER, cities INTEGER,
                PRIMARY KEY(segment, turn, cities));
        """)
        scout.setup(db)
        self.reset()

    def reset(self):
        self.segment = uuid.uuid4().hex
        self.latest = -1

    def feed(self, line):
        if scout.PREFIX in line:
            try:
                return scout.save(self.db, self.segment, line.partition(scout.PREFIX)[2], unique_object)
            except (ValueError, RecursionError):
                return "정찰 거부"
        if b"VIC666 Scout scan failed" in line:
            return "정찰 스캔 오류 · Lua.log에서 VIC666 Scout scan failed 확인"
        if b"VIC666 Scout missing public name" in line:
            return "접촉 확인 · 이름을 읽지 못한 대상이 있습니다"
        if b"VIC666 Scout tile error" in line:
            return "정찰 타일 일부 조회 실패 · Lua.log 확인"
        if b"VIC666 Scout ready C03" in line:
            return "C03 정찰 모드 로드"
        if b"VIC666C03|" in line:
            try:
                event = json.loads(line.partition(b"VIC666C03|")[2], object_pairs_hook=unique_object)
                if not isinstance(event, dict) or not scout.number(event.get("turn")):
                    return "C03 형식 오류"
                return "C03 · " + json.dumps(event, ensure_ascii=False)
            except (ValueError, RecursionError):
                return "C03 형식 오류"
        if b"VIC666 Scout ready T03.3" in line:
            return "T03.3 정찰 모드 로드"
        if b"VIC666 Scout tip " in line:
            code = line.partition(b"VIC666 Scout tip ")[2].strip()
            return "툴팁 진단 · " + {
                b"missing": "컨트롤 경로 미확인",
                b"error": "UI 읽기 실패",
                b"text": "화면 문구 읽기 성공",
                b"format": "건설 문구의 소유자 또는 항목 식별 실패",
                b"matched": "공사 문구 식별 성공",
            }.get(code, code.decode("utf8","replace"))
        if b"VIC666 Scout ready T03.2" in line:
            return "T03.2 정찰 모드 로드"
        if b"VIC666 Scout ready T03.1" in line:
            return "T03.1 정찰 모드 로드"
        if PREFIX not in line:
            if line.rstrip().endswith(LOADED):
                self.reset()
                return "구간 시작"
            return None
        try:
            turn, cities = parse(line.partition(PREFIX)[2])
        except (ValueError, RecursionError):
            return "거부"
        if turn < self.latest:
            old = self.db.execute("SELECT cities FROM turns WHERE segment=? AND turn=?",
                                  (self.segment, turn)).fetchone()
            if old is None:
                return "역순 기록 보류"
        self.latest = max(turn, self.latest)
        self.current = turn
        row = (self.segment, turn, cities)
        with self.db:
            if self.db.execute("INSERT OR IGNORE INTO turns VALUES(?,?,?)", row).rowcount:
                return "저장"
            existing = self.db.execute(
                "SELECT cities FROM turns WHERE segment=? AND turn=?", row[:2]
            ).fetchone()[0]
            if existing == cities:
                return "중복"
            self.db.execute("INSERT OR IGNORE INTO conflicts VALUES(?,?,?)", row)
            return "충돌"


class Reader:
    """Retain a short checkpoint to detect truncation and rewrite between polls."""
    def __init__(self, collector):
        self.collector = collector
        self.offset = 0
        self.tail = b""
        self.identity = None

    def poll(self, path, live=True):
        with path.open("rb") as stream:
            stat = os.fstat(stream.fileno())
            identity = stat.st_dev, stat.st_ino
            stream.seek(self.offset - len(self.tail))
            if identity != self.identity or stream.read(len(self.tail)) != self.tail:
                if self.identity is not None:
                    self.collector.reset()
                self.identity = identity
                self.offset = 0
            stream.seek(self.offset)
            while line := stream.readline():
                if live and not line.endswith(b"\n"):
                    break
                self.offset = stream.tell()
                status = self.collector.feed(line)
                if status:
                    yield status
            stream.seek(max(0, self.offset - 128))
            self.tail = stream.read(min(128, self.offset))


def main():
    parser = argparse.ArgumentParser(description="C01 턴 시작 기록 수집")
    parser.add_argument("log", type=Path)
    parser.add_argument("--db", type=Path, default=Path.home() / ".vic666" / "turns.db")
    parser.add_argument("--follow", action="store_true", help="기존 줄부터 읽고 새 줄 감시")
    args = parser.parse_args()
    if args.log.resolve() == args.db.resolve():
        parser.error("게임 로그와 DB 경로를 구분하세요.")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        collector = Collector(db)
        reader = Reader(collector)
        print("저장 위치", args.db, flush=True)
        while True:
            try:
                for status in reader.poll(args.log, args.follow):
                    print(collector.segment[:8], status, flush=True)
                    if status in ("저장", "충돌"):
                        count = db.execute(
                            "SELECT cities FROM turns WHERE segment=? AND turn=?",
                            (collector.segment, collector.current)
                        ).fetchone()[0]
                        print(f"  {collector.current}턴 · 기록된 도시 {count}개", flush=True)
            except FileNotFoundError:
                if not args.follow:
                    parser.error("로그 파일이 없습니다.")
            if not args.follow:
                break
            time.sleep(0.5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
