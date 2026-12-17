"""C07: copy VIC666J| journal lines from Lua.log into private per-load files.

Reads only VIC666J| lines and the journal's load marker. Writes
journal_<log mtime>_<nn>.txt (one file per game load) to ~/.vic666 by default,
which on Windows is C:\\Users\\<user>\\.vic666. Refuses to write inside a Git
work tree so journals do not end up in the public repository.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

PREFIX = "VIC666J|"
MARKER = "VIC666 Journal loaded (C07 v1)"
HEAD = ("v", "turn", "my_turn", "kind")


def default_log():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "Firaxis Games" / "Sid Meier's Civilization VI" / "Logs" / "Lua.log"
    return Path("Lua.log")


def parse(payload):
    data = json.loads(payload)
    if type(data) is not dict or tuple(data)[:4] != HEAD:
        raise ValueError("schema")
    if data["v"] != 1 or type(data["turn"]) is not int or type(data["kind"]) is not str:
        raise ValueError("value")
    return data


def split(lines):
    """Return (segments, rejected). A segment starts at each load marker."""
    segments, rejected, current = [], 0, None
    for raw in lines:
        line = raw.rstrip("\r\n")
        if line.endswith(MARKER):
            current = []
            segments.append(current)
            continue
        if PREFIX not in line:
            continue
        payload = line.partition(PREFIX)[2]
        try:
            parse(payload)
        except (ValueError, KeyError):
            rejected += 1
            continue
        if current is None:          # lines before any marker: own segment
            current = []
            segments.append(current)
        current.append(PREFIX + payload)
    return segments, rejected


def inside_git(path):
    for p in [path, *path.parents]:
        if (p / ".git").exists():
            return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", type=Path, default=default_log())
    ap.add_argument("--out", type=Path, default=Path.home() / ".vic666")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if inside_git(out):
        print(f"거부: {out} 는 Git 작업 폴더 안입니다. 저장소 밖 경로를 지정하세요.")
        return 2
    with args.log.open(encoding="utf-8", errors="replace") as f:
        segments, rejected = split(f)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(args.log.stat().st_mtime))
    out.mkdir(parents=True, exist_ok=True)
    for n, seg in enumerate(segments, 1):
        target = out / f"journal_{stamp}_{n:02d}.txt"
        target.write_text("".join(s + "\n" for s in seg), encoding="utf-8")
        print(f"{target.name}: {len(seg)}건")
    print(f"구간 {len(segments)}개, 거부 {rejected}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
