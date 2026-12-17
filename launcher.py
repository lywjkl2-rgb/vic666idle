"""Windows C01 + T01 launcher. No system installation or admin access."""
import ctypes
import hashlib
import os
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from collector import Collector, Reader
from journal import LiveCollector, replay
from journal_extract import inside_git
import experiments

LEGACY = {'T03': ('a33677cd849bbc5306e3d136f60ed22325c58e9ef3caffdf16f90bebefd0db78', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', '0008425fcf404c531cb64417de86a031ae833a52aa8b95f1c340d4eac2076f24'), 'T03.1': ('a33677cd849bbc5306e3d136f60ed22325c58e9ef3caffdf16f90bebefd0db78', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', '8dd9e5a2140aead6a9ee086a0d50b138ed734b6011ab6154263208c73abfe521')}
LEGACY["T03.2"] = ('0c5929a96b66f2ba7a2b3b57515eb62a3419c71dfc9aaa0e7b580b00caeb12a2', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', '2ecfcf7363763ca9368d95cb91538e66a080cdc8dedf2cdfbb0b2d9394806eac')
LEGACY["T03.3"] = ('596e1a23663298f5a79ab7d091a8d222535e75cc23705e1489373731db0f68c4', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', '31fafc5c63ec874de8e4ef835f6ebe792f236b3279e7e30d0538c123e3ee8b83')
LEGACY["C03"] = ('b72aa8a302058de414d8b2c5859803b5ac868159bba40a8ee7dab2f0b2461d6e', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', '976a692ab412934bdf1cf6865380b5edc9ad1e9d3da2e0d203eb5977bf3f6c91')
LEGACY["C04"] = ('b72aa8a302058de414d8b2c5859803b5ac868159bba40a8ee7dab2f0b2461d6e', '454326c6ca2c39588b1840f9cb561acecd2a58f5147b63aec33338c2c2ec4a2b', 'd0506fbce6abf8df64de534ad7d1147b1256f791d388b02b1c2e0179a5b9b43c')
LEGACY["C05"] = LEGACY["C04"][:2] + ("53f2e21538cd585775cb9d67e126e8e7db7582aeaa160da72959a6312ea90f98",)
LEGACY["C05.1"] = LEGACY["C04"][:2] + ("3651e7c8d231a141e283e59831ec8e9f6920dc876a566f2e48aa2398bf4a3f91",)
LEGACY["C06"] = LEGACY["C04"][:2] + ("96c2feec1ae6ba7f6df78d1baac7d2c201c49603a75d989feb89fc61e5abacd7",)
LEGACY["C06.1"] = LEGACY["C04"][:2] + ("03ba44281f689d0ff160244aaa44261cde7887144a6d2a8c697e7e36b19a1ba8",)
LEGACY["C06.2"] = LEGACY["C04"][:2] + ("0d7b156abde5e1398aa2a2cd997e735c803f4eea3afcf27aea83f8f81d09d2fc",)
# C07.1: the journal mod is updated the same way (C07 v1 wrote non-UTF-8 lines).
JOURNAL_LEGACY = {"C07": ("dfe5d3142382118f816db91e999db8a146b3ac8e3691b3ad78b2666da6399339",
                          "a7b01077791c27313c89a00e25d21ea2b687286e7614af26d9e06cfeaed03bb6",
                          "90065917ea590f47d16ffd0c515f53dba8f4210153ed7fd61434b22312269fb5")}
JOURNAL_LEGACY["C07.1"] = JOURNAL_LEGACY["C07"][:2] + ("127207dff5e7bce149b329dc5e149839c37c627d85bd46b84f7e9cd9820c049d",)
JOURNAL_LEGACY["C07.2"] = JOURNAL_LEGACY["C07"][:2] + ("91fb0f2f84d3d4bcb0acf6d98c40b4d265f5db5afa96fa7d33969ebee1ad8d1c",)
JOURNAL_LEGACY["C07.3"] = JOURNAL_LEGACY["C07"][:2] + ("7be663264412e03adc93b38fbd212cca48b9d63f2f9f48a98100ffc88a1f9257",)
JOURNAL_LEGACY["C07.4"] = JOURNAL_LEGACY["C07"][:2] + ("6a81d182d5bef20678d1fefedd600e5536ce3bf68378fed0d0350273124ff6fb",)
UPGRADES = {"VIC666Scout": (LEGACY, "C06.3"), "VIC666Journal": (JOURNAL_LEGACY, "C07.5")}
MOD = "VIC666Collector"
FILES = ("VIC666Collector.modinfo", "UI/VIC666Collector.xml", "UI/VIC666Collector.lua")
SOURCE = ROOT / "mod" / MOD


def documents():
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) != 0:
        raise OSError("Windows 문서 폴더를 확인할 수 없습니다.")
    return Path(buf.value)


def install(game, mod=MOD):
    source = ROOT / "mod" / mod
    files = tuple(p.replace(MOD, mod) for p in FILES)
    mods = game / "Mods"
    if not game.is_dir():
        raise FileNotFoundError("문명 VI 폴더를 찾지 못했습니다. 게임을 먼저 실행해 주세요.")
    mods.mkdir(exist_ok=True)
    target = mods / mod
    if target.exists():
        if all((target / p).is_file() and (target / p).read_bytes() == (source / p).read_bytes()
               for p in files):
            return "기존 모드 일치"
        legacy, current = UPGRADES.get(mod, ({}, ""))
        if legacy and all((target / p).is_file() for p in files):
            old = {p:(target/p).read_bytes() for p in files}
            digest = tuple(hashlib.sha256(data).hexdigest() for data in old.values())
            version = next((v for v,hashes in legacy.items() if hashes==digest), None)
            if version:
                backup = game / "VIC666-backups" / version
                for p,data in old.items():
                    dst = backup / p
                    dst.parent.mkdir(exist_ok=True,parents=True)
                    if not dst.exists():
                        with dst.open("xb") as f:
                            f.write(data)
                    if dst.read_bytes()!=data:
                        raise FileExistsError("이전 백업과 달라 중단했습니다.")
                with tempfile.TemporaryDirectory(dir=game) as tmp:
                    base=Path(tmp)
                    for p in files:
                        (base/p).parent.mkdir(parents=True,exist_ok=True)
                        (base/p).write_bytes((source/p).read_bytes())
                    changed=[]
                    try:
                        for p in files:
                            if (target/p).read_bytes()!=old[p]:
                                raise FileExistsError("설치 중 파일이 변경됐습니다.")
                            if (base/p).read_bytes()!=old[p]:
                                (base/p).replace(target/p)
                                changed.append(p)
                    except OSError:
                        for p in reversed(changed):
                            (base/p).write_bytes(old[p])
                            (base/p).replace(target/p)
                        raise
                return version+" 백업 완료 · "+current+" 업데이트 완료"
        raise FileExistsError("기존 모드 파일이 다릅니다. 덮어쓰지 않았습니다.")
    with tempfile.TemporaryDirectory(dir=mods) as stage:
        folder = Path(stage) / mod
        (folder / "UI").mkdir(parents=True)
        for p in files:
            (folder / p).write_bytes((source / p).read_bytes())
        folder.rename(target)
    return "설치 완료"


def check():
    for p in FILES[:2]:
        ET.parse(ROOT / "mod" / "VIC666Scout" / p.replace(MOD, "VIC666Scout"))
    for p in FILES[:2]:
        ET.parse(ROOT / "mod" / "VIC666Journal" / p.replace(MOD, "VIC666Journal"))
    for p in FILES[:2]:
        ET.parse(SOURCE / p)
    assert "VIC666|" in (SOURCE / FILES[2]).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as temp:
        game = Path(temp)
        assert install(game, "VIC666Journal") == "설치 완료"
        assert install(game, "VIC666Scout") == "설치 완료"
        assert install(game) == "설치 완료"
        assert install(game) == "기존 모드 일치"
        demo = game / "Mods" / MOD / FILES[2]
        demo.write_bytes(b"modified")
        try:
            install(game)
        except FileExistsError:
            assert demo.read_bytes() == b"modified"
        else:
            raise RuntimeError("덮어쓰기 보호 실패")
        with closing(sqlite3.connect(game / "sample.db")) as db:
            result = list(Reader(Collector(db)).poll(ROOT / "sample.txt", live=False))
            assert result == ["구간 시작", "저장", "저장", "중복", "저장"]
            rows = db.execute("SELECT turn,cities FROM turns ORDER BY turn").fetchall()
            assert rows == [(1, 0), (2, 1), (3, 1)]
        with closing(sqlite3.connect(":memory:")) as db:
            monitor = LiveCollector(db, game)
            list(Reader(monitor).poll(ROOT / "sample_journal.txt", live=False))
            report = monitor.journal.render(db, monitor.segment)
            if "일치 4건 / 불일치 0건 / 미확인 0건 / 형식 거부 0건" not in report:
                raise RuntimeError("T07 합성 일지 대조 실패")
            monitor.feed(b'VIC666J|{"v":1,"turn":18,"kind":"tech_boost","name":"test"}')
            monitor.feed(b'VIC666S|{"v":2,"turn":18,"visible":1,"revealed":1,"contacts":[],'
                         b'"sites":[],"lands":[],"points":[[1,2,"camp",6]],"hint":null}')
            if ("tech_boost" not in monitor.journal.kinds or
                    not any(a.action_id == "camp_1_2" and a.score == 1.31
                            for a in monitor.last_evaluation.outpost_actions)):
                raise RuntimeError("T07.4 유레카·주둔지 검산 실패")
            monitor.feed(b'VIC666J|{"v":1,"turn":18,"kind":"promotion_ready","unit_id":9}')
            monitor.feed(b'VIC666J|{"v":1,"turn":18,"kind":"combat","side":"defender",'
                         b'"src":"combat","attacker":"Barbarian Horseman"}')
            if ("promotion_ready" not in monitor.journal.kinds or not any(
                    fact.fact_key == "barbarian_pressure" and fact.modifiers.get("archer") == 4
                    for fact in monitor.last_evaluation.observations)):
                raise RuntimeError("T07.4 진급 가능·기마 위협 검산 실패")
    print("T07.4-RC2 자가 점검 통과 · 모드 파일, 설치 보호, 예시 3턴 저장, 합성 일지 4건 일치, 유레카·주둔지·진급 가능·기마 위협 확인")


def dump_turns(database):
    """Export a consistent UTF-8 SQL snapshot, leaving the last good file on failure."""
    database = database.resolve()
    target = database.with_name("turns_dump.txt")
    if inside_git(database.parent):
        raise ValueError("개인 DB 덤프는 Git 폴더 밖에서만 저장할 수 있습니다.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                           dir=database.parent, delete=False)
        try:
            with temp:
                for statement in db.iterdump():
                    temp.write(statement + "\n")
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return target


def export_turns(database):
    try:
        target = dump_turns(database)
    except (OSError, sqlite3.Error, ValueError):
        print("덤프 생성 실패 · 기존 파일은 이전 결과일 수 있습니다. 7번으로 재시도하세요.")
        raise
    print("전체 구간 SQL 덤프 저장 완료 · 비공개 보관", target, flush=True)


def watch(path, database, limit=None, *, skip_existing=False):
    experiments.private(database.parent)
    sessions = []
    try:
        _watch(path, database, limit, skip_existing=skip_existing, sessions=sessions)
    except KeyboardInterrupt:
        # The writer is closed before exporting, even when interrupted mid-transaction.
        print("기록 종료 · 저장된 전체 구간을 내보냅니다.", flush=True)
        try:
            export_turns(database)
        finally:
            if sessions:
                with closing(experiments.readonly(database)) as source:
                    experiments.archive(database.parent, source, sessions[0], True)


def _watch(path, database, limit, *, skip_existing, sessions):
    import time
    database.parent.mkdir(parents=True, exist_ok=True)
    print("감시 중 · Ctrl+C 종료 및 turns_dump.txt 생성", path, "\nDB", database, flush=True)
    with closing(sqlite3.connect(database)) as db:
        enabled = os.environ.get("VIC666_ALLOW_FOG_TOOLTIP", "1") != "0"
        reader = Reader(experiments.Session(db, database.parent, allow_fog_tooltip=enabled))
        sessions.append(reader.collector)
        print("T07.4-RC2 · C07.5 · G10 안개 툴팁 보정", "켬" if enabled else "끔", flush=True)
        if skip_existing:
            try:
                reader.start_at_end(path)
                print("이전 로그를 건너뛰고 새 기록부터 감시합니다.", flush=True)
            except FileNotFoundError:
                pass
        previous = None
        while True:
            try:
                for status in reader.poll(path):
                    c = reader.collector
                    if status == "저장":
                        cities = db.execute("SELECT cities FROM turns WHERE segment=? AND turn=?",
                                            (c.segment, c.current)).fetchone()[0]
                        print(f"{c.segment[:8]} · {c.current}턴 · 내 도시 {cities}개", flush=True)
                    else:
                        print(c.segment[:8], status, flush=True)
                    report = c.last_evaluation
                    if report:
                        lines = report.site_diagnostics
                        key = (c.segment, report.turn, lines)
                        if key != previous:
                            for line in lines:
                                print(f"{report.turn}턴 보정 · {line}", flush=True)
                            previous = key
            except FileNotFoundError:
                pass
            reader.collector.flush_journal()
            if limit is not None:
                limit -= 1
                if limit <= 0:
                    return
            time.sleep(0.5)


def choose_log(game, local, profile_local=None):
    modern = local / "Firaxis Games" / game.name / "Logs" / "Lua.log"
    legacy = game / "Logs" / "Lua.log"
    # Keep the modern path on ties, or while waiting for the first game.
    candidates = [modern]
    if profile_local and profile_local != local:
        candidates.append(profile_local / modern.relative_to(local))
    candidates.append(legacy)
    existing = [p for p in candidates if p.is_file()]
    return max(existing, key=lambda p: p.stat().st_mtime_ns, default=modern)


def default_log(game):
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, buf) == 0:
        local = Path(buf.value)
    else:
        local = Path.home() / "AppData" / "Local"
    return choose_log(game, local, Path.home() / "AppData" / "Local")


def main():
    check()
    if "--check" in sys.argv:
        return
    game = documents() / "My Games" / "Sid Meier's Civilization VI"
    log = default_log(game)
    print("자동 선택 로그", log)
    print("게임 폴더", game, "\n로그 파일", "발견" if log.is_file() else "대기")
    root = Path.home() / ".vic666"
    print("""
T07.4-RC2 · 게임 실행 및 수집
1  기본 모드 설치
2  기존 모드로 새 기록 감시
3  다른 Lua.log 선택 후 감시 (기존 내용 포함)
4  세 모드 설치·업데이트 후 새 기록 감시 (게임 종료 후 선택)

테스트 및 분석
5  기존 로그를 개인 보관하고 공통 보고서 생성
6  전체 보관 기록 재생 및 배포판 합성 시험
7  기존 DB 전체 덤프 및 정찰 재분석
8  승인 기준과 버전 비교 또는 최초 기준 등록
9  미검증 항목과 다음 실기 후보
10 기존 일지 재생성 및 원본 DB 대조
0  종료""")
    choice = input("번호 선택 > ").strip()
    if choice in ("5", "10"):
        custom = input("Lua.log 전체 경로 (Enter 자동 선택) > ").strip().strip('"')
        path = Path(custom) if custom else log
        if choice == "5":
            segment = input("단일 구간 DB 대조 시 일지 파일명의 구간 ID 앞 8자리 (Enter 로그만) > ").strip()
            experiments.import_log(root, path, segment)
        else:
            replay(path, root)
        return
    if choice == "6":
        if not experiments.offline(root):
            sys.exit(1)
        return
    if choice == "7":
        export_turns(root / "turns.db")
        with closing(experiments.readonly(root / "turns.db")) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='scout'").fetchone():
                print(*experiments.history(db), sep="\n")
                for key, turn in db.execute("SELECT segment,max(turn) FROM scout GROUP BY segment"):
                    print(key[:8], turn, experiments.scout.report(db, key, turn))
        return
    if choice == "8":
        experiments.review(root)
        return
    if choice == "9":
        experiments.pending(root)
        return
    if choice == "4":
        for mod in (MOD, "VIC666Scout", "VIC666Journal"):
            print(mod, install(game, mod))
        print("추가 콘텐츠에서 Collector, Scout, Journal 세 모드를 켜세요.")
    elif choice == "1":
        print(install(game), game / "Mods" / MOD)
        return
    elif choice == "3":
        log = Path(input("Lua.log 전체 경로 > ").strip().strip('"'))
        if log.name.lower() != "lua.log" or not log.is_file():
            raise FileNotFoundError("선택한 Lua.log를 찾지 못했습니다.")
    elif choice != "2":
        return
    watch(log, root / "turns.db", skip_existing=choice in ("2", "4"))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("기록 종료")
    except (OSError, ValueError, sqlite3.Error, ET.ParseError) as error:
        print("실행 오류", error)
        sys.exit(1)
