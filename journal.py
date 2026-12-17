"""T07: private journal, read-only comparisons with T06.1 observations."""
import json
import os
import sqlite3
import uuid
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import journal_extract as c07
from collector import Collector, unique_object
from g08 import PublicContext

LABELS = dict(city_founded="도시 건설", district_added="지구 배치", prod_changed="생산 변경",
              prod_completed="생산 완료", hut_reward="부족 마을 보상", wonder_found="자연경관 발견",
              diplo_meet="첫 조우", diplo_state="외교 변화", pantheon_founded="종교관 창시",
              research_changed="연구 변경", civic_changed="사회제도 변경", policy_changed="정책 변경",
              unit_promoted="유닛 진급", governor_promoted="총독 진급", combat="전투",
              journal_start="일지 시작", improvement_added="시설 건설", tech_boost="기술 유레카",
              civic_boost="사회제도 영감", research_completed="연구 완료", civic_completed="사회제도 완료",
              notification="알림", random_event="무작위 사건", promotion_ready="진급 가능",
              government_changed="정부 채택", envoy_changed="사절 변화", governor_assigned="총독 배치",
              tile_acquired="타일 획득")
FIELDS = dict(city="도시", name="이름", x="X", y="Y", unit="유닛", reward="보상",
              other_id="상대 번호", other_name="상대", state="관계", belief_id="종교관 ID",
              belief_index="종교관 번호", slot="슬롯", promo="진급", gov="총독",
              attacker="공격", defender="방어", result="결과", reward_type="보상 종류",
              unit_id="유닛 번호", ntype="알림 종류", text="내용", severity="강도",
              envoys="사절", delta="변화", gold_change="골드 변화")
RESULTS = dict(both_survived="양측 생존", defender_killed="방어자 전사",
               attacker_killed="공격자 전사", my_unit_lost="내 유닛 전사", enemy_unit_killed="적 유닛 처치")
CHECKS = ("city_founded", "hut_reward", "diplo_meet", "pantheon_founded")
STATES = ("일치", "불일치", "미확인")


def number(value):
    return type(value) is int and 0 <= value < 2**63


def parse(payload):
    data = json.loads(payload, object_pairs_hook=unique_object)
    if (not isinstance(data, dict) or not number(data.get("v")) or data["v"] != 1
            or not number(data.get("turn")) or data.get("kind") not in LABELS
            or type(data.get("my_turn")) not in (bool, type(None))):
        raise ValueError("invalid journal event")
    for key in (*FIELDS, "event_type"):
        value = data.get(key)
        if value is not None and type(value) not in (str, int):
            raise ValueError("invalid field")
        if isinstance(value, str):
            value.encode("utf-8")
    return data


def describe(event):
    phase = {True: "내 턴", False: "턴 사이", None: "시점 미상"}[event.get("my_turn")]
    title = "도시 획득" if event["kind"] == "city_founded" and event.get("acquired") else LABELS[event["kind"]]
    parts = [phase, title]
    if event["kind"] == "random_event" and not event.get("name") and isinstance(event.get("event_type"), str):
        parts.append("사건 유형 " + " ".join(event["event_type"].splitlines()))
    if event["kind"] == "promotion_ready":
        parts.append({"turn_start": "턴 시작 확인", "turn_end": "턴 종료 확인"}.get(
            str(event.get("src")), "진급 선택 전"))
    if event["kind"] == "envoy_changed" and event.get("suzerain") is True:
        parts.append("종주국")
    if event["kind"] == "governor_assigned" and event.get("established") is False:
        parts.append("부임 중")
    if event["kind"] == "envoy_changed" and event.get("suzerain") is False:
        parts.append("종주국 아님")
    if event["kind"] == "governor_assigned" and event.get("established") is True:
        parts.append("부임 완료")
    if event["kind"] == "tile_acquired":
        parts.append("획득 원인 미확인")
    if event["kind"] == "government_changed" and "src" in event:
        parts.append({"event": "정부 이벤트", "turn_start": "턴 시작 비교",
                      "turn_end": "턴 종료 비교"}.get(str(event["src"]), "변경 시점 미상"))
    if event["kind"] == "policy_changed":
        sources = {"event": "정책 이벤트", "government": "정부 변경",
                   "turn_end": "턴 종료 비교", "turn_start": "턴 시작 비교"}
        parts.append(sources.get(str(event.get("src")), "변경 시점 미상"))
    if event["kind"] in ("research_completed", "civic_completed") and event.get("boosted") is True:
        parts.append("선행 유레카 확인" if event["kind"] == "research_completed" else "선행 영감 확인")
    for key, label in FIELDS.items():
        if key in event:
            value = event[key]
            if key == "result":
                value = RESULTS.get(value, value)
            text = "미상" if value is None else " ".join(str(value).splitlines())
            parts.append(f"{label} {text}")
    return " · ".join(parts)


class Evidence:
    def __init__(self, db, segment, kinds):
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

        def rows(table, columns):
            if table in tables:
                yield from db.execute(f"SELECT {columns} FROM {table} WHERE segment=?", (segment,))

        self.cities = dict(rows("turns", "turn,cities"))
        for turn, in rows("conflicts", "turn"):
            self.cities.pop(turn, None)
        self.huts = {(t, x, y): action for t, x, y, action in rows("hut_state", "turn,x,y,action")}
        self.contacts = defaultdict(set)
        if "diplo_meet" in kinds:
            for turn, sample in rows("scout", "turn,sample"):
                self.contacts[turn].update(item[0] for item in json.loads(sample)["contacts"])
        self.beliefs = defaultdict(set)
        if "pantheon_founded" in kinds and "observation_events" in tables:
            for turn, payload in db.execute(
                "SELECT turn,payload FROM observation_events WHERE segment=? AND kind='pantheon_chosen'",
                (segment,),
            ):
                self.beliefs[turn].add(json.loads(payload)["pantheon_chosen"][0])

    def compare(self, event, count):
        t, kind = event["turn"], event["kind"]
        if kind == "city_founded":
            if t not in self.cities or t+1 not in self.cities:
                return None, "당일 또는 다음 턴 도시 수 없음·충돌"
            delta = self.cities[t+1] - self.cities[t]
            return delta == count, f"건설·획득 {count}건 / 다음 턴 순증 {delta}"
        if kind == "hut_reward":
            x, y = event.get("x"), event.get("y")
            if not (number(x) and number(y)):
                return None, "좌표 없음"
            action = self.huts.get((t, x, y))
            # C07.4: a hut entered between turns is seen gone by the scout on the next turn.
            if action != "gone" and event.get("my_turn") is False and self.huts.get((t + 1, x, y)) == "gone":
                return True, "마을 상태 다음 턴 gone"
            if action is None:
                return None, "같은 턴·좌표의 관측 없음"
            return action == "gone", f"마을 상태 {action}"
        if kind == "diplo_meet":
            pid = event.get("other_id")
            if not number(pid) or t not in self.contacts:
                return None, "상대 번호 또는 당일 정찰 없음"
            first = min((turn for turn, ids in self.contacts.items() if pid in ids), default=None)
            return first == t, f"최초 접촉 {first}턴" if first is not None else "접촉 목록에 없음"
        index = event.get("belief_index")
        if not number(index):
            index = event.get("belief_id")
        if not number(index) or t not in self.beliefs:
            return None, "종교관 번호 또는 당일 선택 기록 없음"
        return self.beliefs[t] == {index}, f"선택 번호 {sorted(self.beliefs[t])}"


class Journal:
    def __init__(self):
        self.turns = defaultdict(list)
        self.rejected = 0
        self.kinds = set()

    def add(self, payload):
        try:
            event = parse(payload)
        except (ValueError, TypeError, RecursionError):
            self.rejected += 1
        else:
            self.turns[event["turn"]].append(event)
            self.kinds.add(event["kind"])
            return event

    def render(self, db, segment):
        evidence = Evidence(db, segment, self.kinds)
        counts = {key: Counter() for key in CHECKS}
        lines = []
        for turn, events in sorted(self.turns.items()):
            lines.append(f"\n[{turn}턴]")
            cities = sum(e["kind"] == "city_founded" for e in events)
            for event in events:
                kind = event["kind"]
                lines.append("• " + describe(event))
                if kind in counts:
                    ok, reason = evidence.compare(event, cities)
                    state = STATES[2 if ok is None else 0 if ok else 1]
                    counts[kind][state] += 1
                    lines.append(f"  → {state} ({reason})")
        total = sum(counts.values(), Counter())
        header = [f"플레이 일지 · {segment}", " / ".join(f"{s} {total[s]}건" for s in STATES)
                  + f" / 형식 거부 {self.rejected}건"]
        for key, tally in counts.items():
            header.append(LABELS[key] + " · " + " / ".join(f"{s} {tally[s]}" for s in STATES))
        return "\n".join(header + lines) + "\n"

    def save(self, db, segment, folder):
        folder = folder.resolve()
        if c07.inside_git(folder) or not segment.isalnum():
            raise ValueError("일지는 Git 밖의 개인 폴더에만 저장할 수 있습니다.")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = folder / f"journal_{segment}.txt"
        report = self.render(db, segment)
        temp = tempfile.NamedTemporaryFile(dir=folder, encoding="utf-8", mode="w", delete=False)
        try:
            with temp:
                temp.write(report)
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
        print(target, report.splitlines()[1], flush=True)


class JournalCollector(Collector):
    """Intercept journal records before any evaluation or DB ingestion."""
    def __init__(self, db, folder, **options):
        self.folder = folder
        super().__init__(db, **options)

    def reset(self):
        if hasattr(self, "journal"):
            self.flush_journal()
        super().reset()
        self.journal_segment = self.segment
        self.journal = Journal()
        self.dirty = False

    def on_public_event(self, event):
        return None

    def feed(self, line):
        if line.rstrip().endswith(c07.MARKER.encode()):
            if self.journal.turns or self.journal.rejected:
                # No matching C01 reload. Isolate the journal without resetting evaluation.
                self.flush_journal()
                self.journal_segment = uuid.uuid4().hex
                self.journal = Journal()
            return None
        prefix = c07.PREFIX.encode()
        if prefix in line:
            # C07.1: lines written by C07 v1 carry escaped UTF-8 bytes; restore them.
            event = self.journal.add(c07.repair(line.partition(prefix)[2].rstrip(b"\r\n")))
            self.dirty = True
            return self.on_public_event(event) if event else None
        if b"VIC666 Journal build " in line:
            return "일지 빌드 " + line.partition(b"VIC666 Journal build ")[2].decode("utf-8", "replace").strip()
        if b"VIC666 Journal missing event " in line:
            event = line.partition(b"VIC666 Journal missing event ")[2].decode("utf-8", "replace").strip()
            return "일지 이벤트 미지원 · " + event
        status = super().feed(line)
        kinds = self.journal.kinds
        if status and (
            ("city_founded" in kinds and status in ("저장", "충돌"))
            or ("diplo_meet" in kinds and b"VIC666S|" in line)
            or ("hut_reward" in kinds and b"VIC666C03|" in line and b'"point"' in line)
            or ("pantheon_founded" in kinds and b"VIC666C03|" in line and b'"pantheon_chosen"' in line)
        ):
            self.dirty = True
        return status

    def flush_journal(self):
        if self.dirty:
            try:
                self.journal.save(self.db, self.journal_segment, self.folder)
            except OSError as error:
                print("일지 저장 실패 · 파일 잠금과 디스크 공간 확인 후 10번으로 재생성", error)
            self.dirty = False


class LiveCollector(JournalCollector):
    """G09 screen only. Journal comparison still reads the original Scout and C01 data."""
    def reset(self):
        super().reset()
        self.context = PublicContext()

    def evaluate_latest(self, **options):
        return super().evaluate_latest(public_context=self.context, **options)

    def on_public_event(self, event):
        if self.journal_segment != self.segment:
            self.context = PublicContext()
            return None
        message = self.context.observe(event)
        if message and self.sample_turn == event["turn"]:
            self.last_evaluation = self.evaluate_latest()
        return message


def replay(log, folder):
    """The log carries no DB UUID. Never infer a game from its turn number."""
    groups = []
    # C07.1: read_lines restores C07 v1 journal lines before decoding.
    for line in c07.read_lines(log):
        if line.rstrip().endswith(c07.MARKER):
            groups.append(Journal())
        elif c07.PREFIX in line:
            if not groups:
                groups.append(Journal())
            groups[-1].add(line.partition(c07.PREFIX)[2])
    if not groups:
        print("C07 기록 없음 · 모드 활성화와 로그 경로를 확인하세요.")
        return
    with closing(sqlite3.connect((folder / "turns.db").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        rows = db.execute("SELECT segment,min(turn),max(turn) FROM turns GROUP BY segment ORDER BY max(rowid) DESC").fetchall()
        for segment, first, last in rows[:10]:
            print(segment[:8], f"{first}~{last}턴")
        for n, group in enumerate(groups, 1):
            if not group.turns:
                print(n, "유효한 일지 없음 · 거부", group.rejected)
                continue
            print(f"로그 구간 {n} · {min(group.turns)}~{max(group.turns)}턴")
            key = input("감시창 구간 ID 앞 8자리 (Enter 건너뛰기) > ").strip()
            matches = [s for s, _, _ in rows if s.startswith(key)]
            if len(key) < 8 or len(matches) != 1:
                print("구간 미지정 또는 모호함 · 건너뜀")
                continue
            segment = matches[0]
            if (folder / f"journal_{segment}.txt").exists():
                if input("기존 일지를 이 로그로 교체할까요? (y/N) > ").lower() != "y":
                    continue
            group.save(db, segment, folder)
