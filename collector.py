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
from site_tracker import SiteObservationTracker, FOG, DIRECT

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
            CREATE TABLE IF NOT EXISTS observation_events(
                seq INTEGER PRIMARY KEY, segment TEXT NOT NULL, turn INTEGER NOT NULL,
                scout_seq INTEGER, kind TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS unique_work_event ON observation_events(
                segment, turn, payload) WHERE kind='work';
        """)
        scout.setup(db)
        self.reset()

    def reset(self):
        self.segment = uuid.uuid4().hex
        self.latest = -1
        self.last_evaluation = None
        self.event_turn = -1
        self.c03_events = []
        # C06.1 filters the local player in Lua. Player zero may be a rival.
        self.tracker = SiteObservationTracker(own_id=None)
        self.pending_work = []
        self.camps = {}
        self.contacts = set()
        self.current_sites = []
        self.sample_turn = -1
        self.scout_seq = None

    @property
    def fog_work(self):
        return {r.coord: r for r in self.tracker.records.values() if r.origin in FOG}

    def advance_events(self, turn):
        if turn > self.event_turn:
            self.event_turn = turn
            self.c03_events.clear()
            self.pending_work.clear()

    def store_event(self, event, kind):
        # Store only the relevant fields. No raw log lines or unrelated metadata.
        payload = {kind: event[kind]}
        if kind == "pantheon" and "why" in event:
            payload["why"] = event["why"]
        with self.db:
            return self.db.execute(
                "INSERT OR IGNORE INTO observation_events(segment,turn,scout_seq,kind,payload)"
                " VALUES(?,?,?,?,?)",
                (self.segment, event["turn"], self.scout_seq, kind,
                 json.dumps(payload, ensure_ascii=False, allow_nan=False))).rowcount

    def apply_work(self, work):
        return self.tracker.ingest_c06_work(self.event_turn, work, self.contacts,
                                             self.current_sites, self.allow_fog_tooltip)

    def update_sites(self, sample):
        self.sample_turn = sample["turn"]
        self.contacts = {str(pid) for pid, _, name in sample["contacts"]
                         if name not in ("자유 도시", "Free Cities")}
        for x, y, kind, distance in sample.get("points", ()):
            if kind == "camp":
                c03_adapter.remember_camp(self.camps, self.sample_turn, ["seen", kind, x, y],
                                          distance if distance >= 0 else None)
        self.current_sites = sample["sites"]
        self.tracker.sample(self.sample_turn, self.current_sites)
        if self.sample_turn == self.event_turn:
            # C06.1 may emit work before its matching VIC666S line.
            pending = self.pending_work
            self.pending_work = []
            for work in pending:
                if not self.apply_work(work) and work[5] in DIRECT:
                    self.pending_work.append(work)

    def snapshot_events(self, sample):
        events = list(self.c03_events) if self.event_turn == sample["turn"] else []
        for rec in self.tracker.records.values():
            if rec.last_seen_turn > sample["turn"]:
                continue
            if rec.origin not in FOG and rec.coord not in self.tracker.visible:
                continue
            status = rec.origin
            if status == "direct_vision":
                status = "site_complete" if rec.state == "complete" else "site"
            events.append(dict(turn=rec.last_seen_turn, work=dict(
                owner=int(rec.owner), coord=list(rec.coord), district=rec.name,
                science=rec.science, observed_turn=rec.last_seen_turn,
                first_seen_turn=rec.first_seen_turn, status=status, source_type=rec.origin)))
        return events

    def evaluate_latest(self, *, new_sample=False, **options):
        """Evaluate only the current segment's last saved scout sample."""
        row = self.db.execute(
            "SELECT sample,seq FROM scout WHERE segment=? ORDER BY seq DESC LIMIT 1",
            (self.segment,),
        ).fetchone()
        if row is None:
            return None
        d = json.loads(row[0])
        self.advance_events(d["turn"])
        if new_sample:
            self.scout_seq = row[1]
            self.update_sites(d)
        options.setdefault("allow_fog_tooltip", self.allow_fog_tooltip)
        free = {pid for pid, _, name in d["contacts"] if name in ("자유 도시", "Free Cities")}
        met = {pid for pid, kind, _ in d["contacts"] if kind == "major"} - free
        minors = {pid for pid, kind, _ in d["contacts"] if kind == "minor"} - free
        owners = {land[0] for land in d.get("lands", ())} - minors - free
        points = d.get("points", ())
        cities = self.db.execute(
            "SELECT cities FROM turns WHERE segment=? AND turn<=? ORDER BY turn DESC LIMIT 1",
            (self.segment, d["turn"])).fetchone()
        extra = options.pop("public_context", None)
        return c03_adapter.evaluate_c03_snapshot({
            **(extra.snapshot(d["turn"], cities[0] if cities else None) if extra else {}),
            "c03_events": self.snapshot_events(d),
            "turn": d["turn"], "visible_tiles": d["visible"], "explored_tiles": d["revealed"],
            "contacts": [{"civ_id": str(pid), "official_met": pid in met}
                         for pid in sorted(met | owners)],
            "met_minors": sorted(minors),
            "villages": [{"coord": (x, y), "distance": dist}
                         for x, y, kind, dist in points if kind == "hut" and dist > 0],
            "outposts": list(self.camps.values()),
            "pantheon": {"cities": cities[0]} if cities else None,
        }, tracker=self.tracker, **options)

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
                            or work[5] not in (*DIRECT, *FOG, "tooltip-only", "conflict")
                            or (work[4] is not None and (type(work[4]) not in (int, float)
                                                       or not math.isfinite(work[4])))):
                        return "C03 형식 오류"
                if "tip" in event:
                    tip = event["tip"]
                    if (not isinstance(tip, list) or len(tip) not in (3, 4)
                            or not all(map(scout.number, tip[:2]))
                            or not all(isinstance(v, str) for v in tip[2:])):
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
                    if tip[2:] == ["plot_mismatch", "complete"]:
                        message += " · 완공 상태 불일치"
                    if tip[2:] == ["parse_fail", "multi"]:
                        message += " · 지구 또는 불가사의 이름 중복"
                    if tip[2:] == ["parse_fail", "pillaged"]:
                        message += " · 약탈 문구 제외"
                if "point" in event:
                    point = event["point"]
                    if isinstance(point, list) and len(point) in (4, 5) and point[1] == "camp":
                        if point[0] not in ("seen", "back", "out", "gone") or not all(map(scout.number, point[2:4])):
                            return "C03 형식 오류"
                        if event["turn"] >= self.event_turn and (self.allow_fog_tooltip or point[4:] != ["fog_tooltip"]):
                            c03_adapter.remember_camp(self.camps, event["turn"], point)
                    message += scout.hut_event(self.db, self.segment, event["turn"], event["point"])
                if event.keys() & {"tip", "point", "work", "pantheon", "pantheon_chosen"}:
                    kind = next((k for k in ("work", "tip", "pantheon", "pantheon_chosen", "point")
                                 if k in event), None)
                    if kind and not self.store_event(event, kind):
                        return "동일 턴 공사 관측 중복"
                    self.advance_events(event["turn"])
                    if tip and tip[2:] == ["not_foreign", "own"] and event["turn"] == self.event_turn:
                        coord = tuple(tip[:2])
                        self.tracker.retire_own_tile(self.event_turn, coord)
                        self.pending_work = [w for w in self.pending_work if tuple(w[1:3]) != coord]
                    work = event.get("work")
                    if work and work[5] in (*DIRECT, *FOG):
                        if event["turn"] < self.event_turn:
                            self.tracker.note_older(event["turn"], work)
                            return "역순 관측 보류"
                        if self.sample_turn != self.event_turn:
                            self.pending_work.append(work)
                            return message + " · 정찰 표본 대기"
                        if not self.apply_work(work):
                            if work[5] in DIRECT:
                                self.pending_work.append(work)
                            return message + " · 관측 제외 · 직접 시야, 접촉 또는 상태 확인 필요"
                        self.last_evaluation = self.evaluate_latest()
                        return message
                    if event["turn"] == self.event_turn:
                        self.c03_events.append(event)
                        # UI-only changes need not produce another VIC666S line.
                        if self.last_evaluation and self.last_evaluation.turn == self.event_turn:
                            try:
                                self.last_evaluation = self.evaluate_latest()
                            except (ValueError, TypeError, OverflowError):
                                self.c03_events.pop()
                                return "C03 형식 오류"
                return message
            except (ValueError, TypeError, OverflowError, RecursionError):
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
