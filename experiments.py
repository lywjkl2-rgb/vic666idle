"""Local L2 archives. No network access, raw IDs or free text in shared reports."""
import hashlib
import json
import os
import platform
import re
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import scout
from collector import LOADED
from journal import CHECKS, LABELS, Evidence, Journal, LiveCollector
from journal_extract import inside_git

VERSION = "T07.4-RC2"
OK, FAIL, REVIEW, ABSENT, CHANGED = "✅ 통과", "❌ 실패", "⚠️ 확인 필요", "⬜ 미관측", "🔄 의도된 변경"
TASKS = {
    "envoy_changed": "C · 사절 수가 바뀌면 일지와 도시국가 화면 비교",
    "government_changed": "C · 정부를 바꾸면 정책 슬롯과 일지 비교",
    "governor_assigned": "C · 총독 배치 시 도시와 부임 상태 비교",
    "tile_acquired": "C · 타일을 얻으면 자연 확장과 구매 구분",
    "promotion_ready": "C · 진급 버튼이 보이면 유닛 번호와 시점 비교",
    "camp": "G · 주둔지가 보이면 감시창의 순위 확인",
    "work": "C · 공사 툴팁을 보면 관측 여부 비교",
    "wonder": "G · 불가사의 공사를 보면 추천 근거 확인",
}
TABLES = dict(turns="turn,cities", conflicts="turn,cities", scout="turn,sample",
              hut_state="turn,x,y,action", observation_events="turn,kind,payload")
MARKERS = (LOADED, b"VIC666|", b"VIC666J|", b"VIC666C03|", b"VIC666S|",
           b"VIC666 Journal ", b"VIC666 Scout ")


def private(path):
    if inside_git(path.resolve()):
        raise ValueError("개인 기록은 Git 폴더 밖에만 보관합니다.")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def write(path, value):
    private(path.parent)
    if not isinstance(value, (str, bytes)):
        value = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(value if isinstance(value, bytes) else value.encode("utf8"))
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def readonly(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("BEGIN")
    return db


class Session(LiveCollector):
    """Capture exactly the monitor's input, including reloads and log rotation."""
    def __init__(self, db, folder=None, *, allow_fog_tooltip=True):
        self.events = bytearray()
        self.groups = {}
        self.counts = Counter()
        self.scores = {}
        self.in_feed = False
        super().__init__(db, folder, allow_fog_tooltip=allow_fog_tooltip)

    def reset(self):
        if self.events and not self.in_feed:
            self.events.extend(LOADED + b"\n")
        super().reset()

    def flush_journal(self):
        if self.folder is not None:
            super().flush_journal()

    def feed(self, line):
        start = min((i for token in MARKERS if (i := line.find(token)) >= 0), default=-1)
        if start < 0:
            return
        line = line[start:].rstrip(b"\r\n")
        self.events.extend(line + b"\n")
        self.in_feed = True
        try:
            status = super().feed(line)
        finally:
            self.in_feed = False
        if line.startswith((b"VIC666|", b"VIC666S|", b"VIC666C03|", b"VIC666J|")):
            self.groups.setdefault(self.segment, Journal())
            self.groups[self.journal_segment] = self.journal
        if status in ("정찰 중복", "중복", "동일 턴 공사 관측 중복"):
            self.counts["duplicates"] += 1
        if status in ("정찰 거부", "거부", "C03 형식 오류", "정찰 역순 보류", "역순 기록 보류"):
            self.counts["errors"] += 1
        if line.startswith(b"VIC666 Journal error snapshot "):
            self.counts["snapshot_errors"] += 1
        if line.startswith((b"VIC666 Journal error", b"VIC666 Journal missing event",
                            b"VIC666 Scout scan failed", b"VIC666 Scout tile error")):
            self.counts["diagnostics"] += 1
        r = self.last_evaluation
        if r and self.segment in self.groups:
            self.scores[f"{list(self.groups).index(self.segment)+1}/{r.turn}"] = list(r.site_diagnostics)
        return status


def replay_log(db, raw, fog):
    session = Session(db, allow_fog_tooltip=fog)
    for line in raw.split(b"\n"):
        if line:
            session.feed(line)
    return session


def snapshot(source, session, target):
    # Copy only this run's rows, never the other games in turns.db.
    with closing(sqlite3.connect(target)) as db, db:
        for table in TABLES:
            db.execute(source.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                                      (table,)).fetchone()[0])
            cursor = source.execute(f"SELECT * FROM {table} WHERE segment=?", ("",))
            placeholders = ",".join("?" for _ in cursor.description)
            for key in session.groups:
                db.executemany(f"INSERT INTO {table} VALUES ({placeholders})",
                               source.execute(f"SELECT * FROM {table} WHERE segment=?", (key,)))
        db.execute("CREATE TABLE replay_journal(segment TEXT, records TEXT, rejected INTEGER)")
        for key, j in session.groups.items():
            db.execute("INSERT INTO replay_journal VALUES(?,?,?)",
                       (key, json.dumps(j.turns, ensure_ascii=False), j.rejected))


def frozen(db):
    groups = {}
    for key, records, rejected in db.execute("SELECT * FROM replay_journal ORDER BY rowid"):
        j = groups[key] = Journal()
        for events in json.loads(records).values():
            for event in events:
                j.add(json.dumps(event).encode())
        j.rejected += rejected
    return groups


def measure(db, groups):
    counts, checks, recs, journals, rows = Counter(), {}, {}, {}, []
    turns, legacy_rows = [], []
    for n, (key, j) in enumerate(groups.items(), 1):
        for table, cols in TABLES.items():
            order = "seq" if table in ("scout", "observation_events") else cols
            records = list(db.execute(f"SELECT {cols} FROM {table} WHERE segment=? ORDER BY {order}", (key,)))
            rows.append(records)
            legacy_rows.append([row for row in records if row[1] != "point"]
                               if table == "observation_events" else records)
            counts[table] += len(records)
            if table == "turns":
                turns.extend(t for t, _ in records)
            if table == "observation_events":
                counts["work"] += sum(k == "work" for _, k, _ in records)
            if table != "scout":
                continue
            contacts, points, wonders = set(), set(), set()
            for t, raw in records:
                data = json.loads(raw)
                contacts.update((pid, k) for pid, k, name in data["contacts"]
                                if name not in ("자유 도시", "Free Cities"))
                points.update(tuple(p[:3]) for p in data.get("points", ()))
                wonders.update(tuple(s[:5]) for s in data["sites"] if "wonder" in s and not s[-1])
            counts.update(k for _, k in contacts)
            counts.update(p[2] for p in points)
            counts["wonder"] += len(wonders)
            for t in sorted({t for t, _ in records}):
                recs[f"{n}/{t}"] = scout.report(db, key, t)
        counts["errors"] += j.rejected
        evidence = Evidence(db, key, j.kinds)
        for t, events in sorted(j.turns.items()):
            cities = sum(e["kind"] == "city_founded" for e in events)
            for i, e in enumerate(events):
                k = e["kind"]
                if k == "government_changed" and e.get("src") in ("event", "turn_start", "turn_end"):
                    counts["government_" + e["src"]] += 1
                if k == "governor_assigned" and e.get("established") is True:
                    counts["established"] += 1
                counts[k] += 1
                counts["journal"] += 1
                if k in CHECKS:
                    ok, _ = evidence.compare(e, cities)
                    checks[f"{n}/{t}/{k}/{i}"] = REVIEW if ok is None else OK if ok else FAIL
        journals[str(n)] = j.render(db, key).partition("\n")[2]
    return dict(counts=dict(counts), checks=checks, recommendations=recs, journals=journals,
                rows=digest(json.dumps(rows).encode()), legacy=digest(json.dumps(legacy_rows).encode()),
                groups=len(groups),
                span=f"{min(turns)}~{max(turns)}" if turns else "미상")


def analyze(folder):
    meta = read(folder / "metadata.json")
    raw = (folder / "events.log").read_bytes()
    if digest(raw) != meta["log_sha256"] or digest((folder / "snapshot.db").read_bytes()) != meta["db_sha256"]:
        raise ValueError("원본 보관 자료의 체크섬이 달라졌습니다.")
    with closing(readonly(folder / "snapshot.db")) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("보관 DB 무결성 오류")
        reference = measure(db, frozen(db))
    with closing(sqlite3.connect(":memory:")) as db:
        run = replay_log(db, raw, meta["fog"])
        result = measure(db, run.groups)
    result.update(version=VERSION, source=meta["log_sha256"], scores=run.scores,
                  db_recommendations=reference["recommendations"], db_journals=reference["journals"],
                  same=result["rows"] == reference["rows"], same_journal=result["journals"] == reference["journals"])
    # T07.2 began storing point rows. Never excuse missing rows from a live capture.
    result["extra_points"] = 0
    if meta.get("original") and not result["same"] and result["legacy"] == reference["rows"]:
        result["extra_points"] = result["counts"]["observation_events"] - reference["counts"]["observation_events"]
    for key, count in run.counts.items():
        result["counts"][key] = result["counts"].get(key, 0) + count
    return result


def compare(old, new):
    if old["source"] != new["source"]:
        raise ValueError("동일한 입력의 기준선만 비교할 수 있습니다.")
    changes = {}
    for field in ("checks", "counts", "scores", "recommendations", "journals", "db_recommendations", "db_journals"):
        a, b = old[field], new[field]
        for key in sorted(set(a) | set(b)):
            if a.get(key) != b.get(key):
                changes[field + "/" + key] = [a.get(key), b.get(key)]
    for field in ("same", "same_journal", "rows", "groups", "span"):
        if old[field] != new[field]:
            changes[field] = [old[field], new[field]]
    return changes


def states(r):
    counts = Counter(r["counts"])
    status = {}
    for kind in CHECKS:
        results = [v for k, v in r["checks"].items() if k.split("/")[2] == kind]
        status[kind] = next((s for s in (FAIL, REVIEW, OK) if s in results), ABSENT)
    for k in TASKS:
        status[k] = REVIEW if counts[k] else ABSENT
    return status


def failed(r):
    return ((not r["same"] and not r["extra_points"]) or FAIL in r["checks"].values() or
            any(r["counts"].get(k) for k in ("errors", "conflicts")))


def report(folder, r):
    root, rid = folder.parents[1], folder.name
    meta = read(folder / "metadata.json")
    c = Counter(r["counts"])
    tally = Counter(r["checks"].values())
    mode = ("감시 중 수집" if meta["live"] else "기존 로그와 지정한 실기 DB 구간" if meta.get("original")
            else "기존 로그 재구성 · 독립 실기 DB 대조 없음")
    row_state = OK if r["same"] else FAIL
    if r["extra_points"]:
        row_state = f'{REVIEW} · T07.2부터 저장하는 point만 {r["extra_points"]}건 추가'
    lines = [f"# VIC666 공통 실험 보고서 · {rid}", "",
             f"{mode} · 일지 빌드 {meta['build']} · 분석 {VERSION}",
             f"구간 {r['groups']}개 · {r['span']}턴 · 정찰 {c['scout']}건 · 일지 {c['journal']}건",
             f"충돌 {c['conflicts']} · 중복 제거 {c['duplicates']} · 형식 거부·보류 {c['errors']} · 모드 진단 {c['diagnostics']}",
             f"로그와 보관 DB 행 비교 {row_state} · 일지 비교 {OK if r['same_journal'] else REVIEW}",
             f"독립 항목 대조 · 통과 {tally[OK]} · 실패 {tally[FAIL]} · 확인 필요 {tally[REVIEW]}", "",
             "| 항목 | 건수 | 판정 |", "|---|---:|---|"]
    names = dict(LABELS, camp="주둔지", hut="마을 관측", work="공사 툴팁", wonder="불가사의 공사",
                 minor="도시국가", major="주요 문명")
    status = states(r)
    for k in (*CHECKS, *TASKS, "major", "minor", "hut"):
        lines.append(f"| {names[k]} | {c[k]} | {status.get(k, REVIEW if c[k] else ABSENT)} |")
    if c["government_changed"]:
        lines += ["", f"정부 변경 출처 · 이벤트 {c['government_event']} · 턴 시작 {c['government_turn_start']} · "
                      f"턴 종료 {c['government_turn_end']} · 출처 없음 " +
                  str(c["government_changed"] - sum(c["government_" + src] for src in ("event","turn_start","turn_end")))]
    if c["governor_assigned"]:
        lines += ["", f"총독 배치 기록 중 부임 완료 상태 {c['established']}건"]
    if meta["build"] in ("C07", "C07.1", "C07.2", "C07.3"):
        lines += ["", "사절·정부·총독 배치·타일 획득은 C07.4부터 전용 기록을 지원합니다. "
                       "이전 빌드의 미관측으로 게임 안에서 발생했는지는 알 수 없습니다."]
    if meta["build"] == "C07.3":
        lines += ["", "C07.3도 진급 가능 기록을 지원합니다. 경험치 비교는 C07.4에서 추가됐습니다."]
    for key, state in r["checks"].items():
        if state != OK:
            group, turn, kind, _ = key.split("/")
            lines.append(f"\n- {group}구간 {turn}턴 · {names[kind]} · {state}")
    lines += ["", "건수는 일지 이벤트 또는 구간별 관측 수입니다. 화면 대조가 필요한 항목은 자동 승인하지 않습니다.",
              "", "## 승인 기준과 비교", ""]
    if c["diagnostics"]:
        lines.insert(lines.index("## 승인 기준과 비교"),
                     f"⚠️ 확인 필요 · 모드 진단 {c['diagnostics']}건 중 로드 시 상태 읽기 오류 {c['snapshot_errors']}건\n")
    baseline = folder / "baseline.json"
    if baseline.exists():
        old = read(baseline)
        delta = compare(old, r)
        fingerprint = digest(json.dumps(delta, sort_keys=True).encode())
        accepted = folder / "intended.json"
        intentional = (accepted.exists() and read(accepted) == dict(version=VERSION, delta=fingerprint))
        fixed = sum(a != OK and b == OK for k, (a,b) in delta.items() if k.startswith("checks/"))
        broken = sum(a != FAIL and b == FAIL for k, (a,b) in delta.items() if k.startswith("checks/"))
        kept = sum(v == OK and old["checks"].get(k) == OK for k,v in r["checks"].items())
        lines.append(f"{old['version']} → {VERSION} · 유지 {kept} · 통과 전환 {fixed} · 신규 실패 {broken}")
        for field, label in (("scores","점수·근거"), ("recommendations","정찰 추천"), ("db_recommendations","DB 추천"),
                             ("journals","일지"), ("db_journals","DB 일지")):
            number = sum(k.startswith(field + "/") for k in delta)
            state = OK if not number else CHANGED if intentional and field in ("scores","recommendations","db_recommendations") else REVIEW
            lines.append(f"- {label} 변경 {number}건 · {state}")
        lines.append(f"- 전체 차이 {len(delta)}건 · 상세 내용은 개인 비교 파일에서 확인")
        write(root / "comparisons" / f"{rid}_{VERSION}.json", delta)
    else:
        lines.append("⚠️ 확인 필요 · 승인한 기준 없음. 8번에서 결과 검토 후 등록할 수 있습니다.")
    lines += ["", "## 담당별 확인", "", "- Claude · 모드 진단과 누락, 중복을 모의 시험으로 확인",
              "- Gemini · 점수·추천 변경을 합성 사례로 검산",
              "- Codex · 불일치를 재생하고 실기 요청을 한 번에 취합", "",
              "## 다음 실기 후보", "", "자유 플레이 중 발생할 때만 확인합니다. 같은 세이브 반복은 필요 없습니다."]
    lines += [f"- {status[k]} · {task}" for k, task in TASKS.items()]
    text = "\n".join(lines) + "\n"
    write(folder / "result.json", r)
    write(folder / "REPORT.md", text)
    write(root / "reports" / f"REPORT_{rid}.md", text)
    return text


def archives(root):
    return sorted((p for p in (root / "replays").glob("R*")
                   if re.fullmatch(r"R[0-9]{3,}", p.name) and p.is_dir() and not p.is_symlink()),
                  key=lambda p: int(p.name[1:]))


def archive(root, source, session, live, original=False):
    if not session.groups:
        print("새 VIC666 데이터 없음 · 보관 생략")
        return
    parent = private(root / "replays")
    number = max([0] + [int(p.name[1:]) for p in archives(root)]) + 1
    folder = parent / f"R{number:03d}"
    folder.mkdir(mode=0o700)
    raw = bytes(session.events)
    write(folder / "events.log", raw)
    snapshot(source, session, folder / "snapshot.db")
    builds = sorted(set(x.decode() for x in re.findall(rb"(?m)^VIC666 Journal build (C[0-9.]{1,15})$", raw)))
    write(folder / "metadata.json", dict(version=VERSION, build=", ".join(builds) or "미상",
          live=live, original=original, fog=session.allow_fog_tooltip, platform=platform.system(),
          created=datetime.now(timezone.utc).isoformat(), groups=list(session.groups),
          turns=list(source.execute("SELECT min(turn),max(turn) FROM turns WHERE segment=?", (key,)).fetchone()
                     for key in session.groups), log_sha256=digest(raw),
          db_sha256=digest((folder / "snapshot.db").read_bytes())))
    r = analyze(folder)
    report(folder, r)
    print(folder.name, "대조", dict(Counter(r["checks"].values())), "· 공유용 보고서",
          root / "reports" / f"REPORT_{folder.name}.md")
    return folder


def import_log(root, path, segment=""):
    with closing(sqlite3.connect(":memory:")) as db:
        session = Session(db, allow_fog_tooltip=os.getenv("VIC666_ALLOW_FOG_TOOLTIP", "1") != "0")
        with path.open("rb") as f:
            for line in f:
                session.feed(line)
        if segment:
            if len(session.groups) != 1 or not re.fullmatch(r"[a-f0-9]{8,32}", segment):
                raise ValueError("원본 연결은 단일 구간 로그와 구간 ID 앞 8자리 이상이 필요합니다.")
            with closing(readonly(root / "turns.db")) as source:
                keys = [k for k, in source.execute("SELECT DISTINCT segment FROM turns") if k.startswith(segment)]
                if len(keys) != 1:
                    raise ValueError("원본 DB에서 구간을 하나로 특정하지 못했습니다.")
                session.groups = {keys[0]: next(iter(session.groups.values()))}
                return archive(root, source, session, False, original=True)
        return archive(root, db, session, False)


def offline(root):
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromNames(
        ["test_t07", "test_t072", "test_t073", "test_t074", "test_rc2", "test_experiments"])
    print("L1 · 배포판 Python 합성 시험 (Lua 모의 시험은 개발 환경에서 별도 실행)")
    from contextlib import redirect_stdout
    import io
    # Keep synthetic fixture messages and paths out of the user's real test results.
    with redirect_stdout(io.StringIO()):
        ok = unittest.TextTestRunner().run(suite).wasSuccessful()
    cases = archives(root)
    if not cases:
        print("L2 미실행 · 보관 기록 없음")
    for p in cases:
        try:
            r = analyze(p)
            report(p, r)
            state = FAIL if failed(r) else REVIEW if r["counts"].get("diagnostics") or not r["same"] or not r["same_journal"] or REVIEW in r["checks"].values() or not r["checks"] else OK
            if (p / "baseline.json").exists() and compare(read(p / "baseline.json"), r):
                print(p.name, "기준과 차이 있음 · 8번에서 확인")
                if state == OK:
                    state = REVIEW
            print(p.name, "L2 행·일지 대조", state)
            ok &= not failed(r)
        except (OSError, ValueError, sqlite3.Error, KeyError, TypeError) as exc:
            print(p.name, "재생 중단", exc)
            ok = False
    return ok


def review(root):
    cases = {p.name: p for p in archives(root)}
    if not cases:
        print("보관 기록 없음 · 5번으로 기존 로그를 보관할 수 있습니다.")
        return
    print(" ".join(cases))
    p = cases.get(input("비교할 R번호 (Enter 최신) > ").strip().upper() or list(cases)[-1])
    if not p:
        raise ValueError("등록되지 않은 보관 번호")
    r = analyze(p)
    print(report(p, r))
    base = p / "baseline.json"
    if failed(r) or not r["same"] or not r["same_journal"]:
        print("오류 확인 전 기준 등록 보류")
        return
    if base.exists():
        delta = compare(read(base), r)
        if not delta:
            return
        print("상세 비교 파일 (비공개)", root / "comparisons" / f"{p.name}_{VERSION}.json")
        if all(k.split("/")[0] in ("scores","recommendations","db_recommendations") for k in delta):
            if input("상세 비교를 확인하고 이 차이를 의도된 변경으로 승인할까요? (y/N) > ").lower() == "y":
                write(p / "intended.json", dict(version=VERSION, delta=digest(json.dumps(delta, sort_keys=True).encode())))
                report(p, r)
        return
    if input("검토한 현재 분석 결과를 최초 기준으로 승인할까요? (y/N) > ").lower() == "y":
        write(base, r)
        report(p, r)
        print("승인 기준 저장 완료")


def pending(root):
    cases = archives(root)
    if not cases:
        print("이전 기록 없음 · 아래는 자유 플레이 중 확인할 후보입니다.")
    results = []
    for p in cases:
        if (p / "result.json").exists():
            results.append(read(p / "result.json"))
        else:
            print(p.name, "분석 필요 · 6번")
    for k, task in TASKS.items():
        hits = sum(bool(r["counts"].get(k)) for r in results)
        print(REVIEW if hits else ABSENT, task, f"· 관측 {hits}개 기록")
    for p in cases:
        if (p / "result.json").exists():
            r = read(p / "result.json")
            if failed(r) or not r["same"] or REVIEW in r["checks"].values() or not r["same_journal"]:
                print(p.name, "T · 기존 자료에서 대조 오류·미확인 먼저 분석")


HISTORY = ("4~5턴 시야·탐험 변화", "9턴 모헨조다로 접촉", "바티칸 시국 접촉",
           "13턴 부족 마을", "15턴 조우 전 스코틀랜드 영토", "16턴 스코틀랜드 첫 접촉",
           "스털링 캠퍼스 툴팁", "자유 도시의 도시국가 오분류 방지")


def history(db):
    """Inventory retained DB evidence. Never infer missing events from a later turn."""
    found = [set() for _ in HISTORY]
    previous, contacts = {}, {}
    for key, turn, raw in db.execute("SELECT segment,turn,sample FROM scout ORDER BY seq"):
        s = json.loads(raw)
        seen = contacts.setdefault(key, set())
        names = {name for _, _, name in s["contacts"]}
        if turn == 4:
            previous[key] = (s["visible"], s["revealed"])
        hits = (turn == 5 and key in previous and previous[key] != (s["visible"], s["revealed"]),
                turn == 9 and "모헨조다로" in names - seen, "바티칸 시국" in names,
                turn == 13 and any(p[2] == "hut" for p in s.get("points", ())),
                turn == 15 and "스코틀랜드" not in seen | names and
                any(p[1] == "스코틀랜드" for p in s.get("lands", ())),
                turn == 16 and "스코틀랜드" in names - seen,
                (s.get("hint") or [])[1:] == ["스털링", "캠퍼스"],
                any(kind == "minor" and name in ("자유 도시", "Free Cities") for _,kind,name in s["contacts"]))
        seen.update(names)
        for i, hit in enumerate(hits):
            if hit:
                found[i].add(key)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='hut_state'").fetchone():
        found[3].update(row[0] for row in db.execute("SELECT segment FROM hut_state WHERE turn=13"))
    return [f"사례 R{i:03d} · {name} · {'관측 근거 있음' if keys else ABSENT} · {len(keys)}구간"
            for i, (name, keys) in enumerate(zip(HISTORY, found), 1)]
