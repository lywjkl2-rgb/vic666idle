"""Windows C01 + T01 launcher. No system installation or admin access."""
import ctypes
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

MOD = "VIC666Collector"
FILES = ("VIC666Collector.modinfo", "UI/VIC666Collector.xml", "UI/VIC666Collector.lua")
SOURCE = ROOT / "mod" / MOD


def documents():
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) != 0:
        raise OSError("Windows 문서 폴더를 확인할 수 없습니다.")
    return Path(buf.value)


def install(game):
    mods = game / "Mods"
    if not game.is_dir():
        raise FileNotFoundError("문명 VI 폴더를 찾지 못했습니다. 게임을 먼저 실행해 주세요.")
    mods.mkdir(exist_ok=True)
    target = mods / MOD
    if target.exists():
        if all((target / p).is_file() and (target / p).read_bytes() == (SOURCE / p).read_bytes()
               for p in FILES):
            return "기존 모드 일치"
        raise FileExistsError("기존 모드 파일이 다릅니다. 덮어쓰지 않았습니다.")
    with tempfile.TemporaryDirectory(dir=mods) as stage:
        folder = Path(stage) / MOD
        (folder / "UI").mkdir(parents=True)
        for p in FILES:
            (folder / p).write_bytes((SOURCE / p).read_bytes())
        folder.rename(target)
    return "설치 완료"


def check():
    for p in FILES[:2]:
        ET.parse(SOURCE / p)
    assert "VIC666|" in (SOURCE / FILES[2]).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as temp:
        game = Path(temp)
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
    print("자가 점검 통과 · 모드 파일, 설치 보호, 예시 3턴 저장")


def watch(path, database, limit=None):
    import time
    database.parent.mkdir(parents=True, exist_ok=True)
    print("감시 중 · Ctrl+C 종료", path, "\nDB", database, flush=True)
    with closing(sqlite3.connect(database)) as db:
        reader = Reader(Collector(db))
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
            except FileNotFoundError:
                pass
            if limit is not None:
                limit -= 1
                if limit <= 0:
                    return
            time.sleep(0.5)


def main():
    check()
    game = documents() / "My Games" / "Sid Meier's Civilization VI"
    log = game / "Logs" / "Lua.log"
    print("게임 폴더", game, "\n로그 파일", "발견" if log.is_file() else "대기")
    if "--check" in sys.argv:
        return
    print("1  모드 설치 후 기록 시작 (게임을 종료한 상태에서 선택)")
    print("2  기존 모드로 기록 시작")
    print("3  다른 Lua.log 경로로 기록 시작")
    print("0  종료")
    choice = input("번호 선택 > ").strip()
    if choice == "1":
        print(install(game), game / "Mods" / MOD)
        print("문명 VI → 추가 콘텐츠 → 모드에서 VIC666 Collector (C01)을 켜고 싱글플레이를 시작하세요.")
    elif choice == "3":
        log = Path(input("Lua.log 전체 경로 > ").strip().strip('"'))
        if log.name.lower() != "lua.log" or not log.is_file():
            raise FileNotFoundError("선택한 Lua.log를 찾지 못했습니다.")
    elif choice != "2":
        return
    watch(log, Path.home() / ".vic666" / "turns.db")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("기록 종료")
    except (OSError, sqlite3.Error, ET.ParseError) as error:
        print("실행 오류", error)
        sys.exit(1)
