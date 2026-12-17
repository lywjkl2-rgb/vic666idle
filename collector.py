"""T01: read the C01 v1 stream, never write raw game logs."""
import argparse
import json
import math
import os
import sqlite3
import sys
import time
import uuid
import scout
from contextlib import closing
from pathlib import Path

# Gemini's modules use top-level imports from src.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import c03_adapter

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
    def __init__(self, db, *, allow_fog_tooltip=True):
        self.allow_fog_tooltip = allow_fog_tooltip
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
        self.last_evaluation = None
        self.event_turn = -1
        self.c03_events = []
        self.fog_work = {}
        self.pending_fog = []
        self.direct_sites = {}
        self.contacts = set()
        self.sample_turn = -1

    def advance_events(self, turn):
        if turn > self.event_turn:
            self.event_turn = turn
            self.c03_events.clear()
            self.pending_fog.clear()

    def remember_fog(self, turn, work):
        owner, x, y, name, science, _ = work
        if owner not in self.contacts or not self.allow_fog_tooltip:
            return False
        coord = x, y
        direct = self.direct_sites.get(coord)
        if direct and direct["last_seen_turn"] >= turn:
            return False
        previous = self.fog_work.get(coord, {}).get("work", direct)
        first = turn
        if previous and previous["owner"] == owner and previous["district"] == name:
            first = previous["first_seen_turn"]
        self.fog_work[coord] = dict(turn=turn, work={
            "owner": owner, "coord": [x, y], "district": name, "science": science,
            "source_type": "fog_tooltip", "status": "fog_tooltip",
            "observed_turn": turn, "first_seen_turn": first})
        return True

    def update_sites(self, sample):
        turn = self.sample_turn = sample["turn"]
        self.contacts = {pid for pid, _, _ in sample["contacts"]}
        if turn == self.event_turn:
            for work in self.pending_fog:
                self.remember_fog(turn, work)
            self.pending_fog.clear()
        for pid, x, y, kind, name, done in sample["sites"]:
            coord = x, y
            previous = self.fog_work.pop(coord, {}).get("work", self.direct_sites.get(coord))
            first = turn
            if previous and previous["owner"] == pid and previous["district"] == name:
                first = previous["first_seen_turn"]
            self.direct_sites[coord] = dict(owner=pid, coord=coord, district=name, kind=kind,
                status="completed" if done else "under_construction",
                first_seen_turn=first, last_seen_turn=turn)

    def snapshot_events(self, sample):
        visible = {(site[1], site[2]) for site in sample["sites"]}
        events = [ev for coord, ev in self.fog_work.items()
                  if coord not in visible and ev["turn"] <= sample["turn"]
                  and ev["work"]["owner"] in self.contacts]
        if sample["turn"] != self.event_turn:
            return events
        for event in self.c03_events:
            work = event.get("work")
            if isinstance(work, list) and len(work) == 6:
                # Only verified, visible construction receives direct science.
                owner, x, y, name, science, status = work
                matched = status == "site" and [owner, x, y, "district", name, False] in sample["sites"]
                event = dict(event, work={"owner": owner, "coord": [x, y], "district": name,
                                          "status": status, "science": science if matched else None})
            events.append(event)
        return events

    def evaluate_latest(self, *, new_sample=False, **options):
        """Evaluate only the current segment's last saved scout sample."""
        row = self.db.execute(
            "SELECT sample FROM scout WHERE segment=? ORDER BY seq DESC LIMIT 1",
            (self.segment,),
        ).fetchone()
        if row is None:
            return None
        d = json.loads(row[0])
        self.advance_events(d["turn"])
        if new_sample:
            self.update_sites(d)
        options.setdefault("allow_fog_tooltip", self.allow_fog_tooltip)
        visible = {(site[1], site[2]) for site in d["sites"]}
        sites = [dict(site, source_type="direct_vision" if pos in visible else "stale_memory")
                 for pos, site in self.direct_sites.items()]
        met = {pid for pid, kind, _ in d["contacts"] if kind == "major"}
        minors = {pid for pid, kind, _ in d["contacts"] if kind == "minor"}
        owners = {land[0] for land in d.get("lands", ())} - minors
        points = d.get("points", ())
        return c03_adapter.evaluate_c03_snapshot({
            "c03_events": self.snapshot_events(d),
            "turn": d["turn"], "visible_tiles": d["visible"], "explored_tiles": d["revealed"],
            "contacts": [{"civ_id": str(pid), "official_met": pid in met}
                         for pid in sorted(met | owners)],
            "sites": sites,
            "met_minors": sorted(minors),
            "villages": [{"coord": (x, y), "distance": dist}
                         for x, y, kind, dist in points if kind == "hut" and dist > 0],
            "outposts": [{"coord": (x, y), "dist_city": dist}
                         for x, y, kind, dist in points if kind == "camp" and dist >= 0],
        }, **options)

    def feed(self, line):
        if scout.PREFIX in line:
            try:
                result = scout.save(self.db, self.segment, line.partition(scout.PREFIX)[2], unique_object)
            except (ValueError, RecursionError):
                return "정찰 거부"
            if result not in ("정찰 중복", "정찰 역순 보류"):
                self.last_evaluation = self.evaluate_latest(new_sample=True)
            return result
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
                if "work" in event:
                    work = event["work"]
                    if (not isinstance(work, list) or len(work) != 6
                            or not all(map(scout.number, work[:3]))
                            or not scout.label(work[3])
                            or work[5] not in ("site", "tooltip-only", "conflict", "fog_tooltip")
                            or (work[4] is not None and (type(work[4]) not in (int, float)
                                                       or not math.isfinite(work[4])))):
                        return "C03 형식 오류"
                if "pantheon_chosen" in event:
                    chosen = event["pantheon_chosen"]
                    if not isinstance(chosen, list) or len(chosen) != 2 or not scout.number(chosen[0]):
                        return "C03 형식 오류"
                message = "C03 · " + json.dumps(event, ensure_ascii=False)
                tip = event.get("tip")
                if isinstance(tip, list) and len(tip) >= 3:
                    message += {
                        "plot_mismatch": " · 현재 칸과 공사 문구 불일치",
                        "not_foreign": " · 상대 공사 아님",
                        "fog_matched": " · 안개 공사 툴팁 확인",
                        "fog_stale": " · 이전 칸 문구 제외",
                        "fog_owner_unknown": " · 소유자 미확인으로 제외",
                    }.get(str(tip[2]), "")
                if "point" in event:
                    message += scout.hut_event(self.db, self.segment, event["turn"], event["point"])
                if event.keys() & {"tip", "point", "work", "pantheon", "pantheon_chosen"}:
                    self.advance_events(event["turn"])
                    if event["turn"] == self.event_turn:
                        work = event.get("work")
                        if work and work[5] == "fog_tooltip":
                            if self.sample_turn != self.event_turn:
                                self.pending_fog.append(work)
                                return message + " · 접촉 확인 대기"
                            if not self.remember_fog(self.event_turn, work):
                                return "안개 관측 제외 · 접촉 미확인, 직접 관측 우선 또는 설정 해제"
                            self.last_evaluation = self.evaluate_latest()
                            return message
                        self.c03_events.append(event)
                        # UI-only changes need not produce another VIC666S line.
                        if self.last_evaluation and self.last_evaluation.turn == self.event_turn:
                            try:
                                self.last_evaluation = self.evaluate_latest()
                            except (ValueError, TypeError, OverflowError):
                                self.c03_events.pop()
                                return "C03 형식 오류"
                return message
            except (ValueError, OverflowError, RecursionError):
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

    def start_at_end(self, path):
        """Checkpoint the previous game log without sending it to the collector."""
        with path.open("rb") as stream:
            stat = os.fstat(stream.fileno())
            self.identity = stat.st_dev, stat.st_ino
            self.offset = stat.st_size
            stream.seek(max(0, self.offset - 128))
            self.tail = stream.read(min(128, self.offset))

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
