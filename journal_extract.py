"""C07: copy VIC666J| journal lines from Lua.log into private per-load files.

Reads only VIC666J| lines and the journal's load marker. Writes
journal_<log mtime>_<nn>.txt (one file per game load) to ~/.vic666 by default,
which on Windows is C:\\Users\\<user>\\.vic666. Refuses to write inside a Git
work tree so journals do not end up in the public repository.
"""
import argparse
import json
import os
import re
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


# C07 v1 (C07.1 live finding): the game's Lua escaped bytes 0x80-0x9F and 0xAD inside
# Korean UTF-8 as \u00XX, so those journal lines are not UTF-8. The original bytes are
# recoverable: each escape stands for exactly one byte of the original text.
_ESCAPED = re.compile(rb"\\u00(8[0-9a-f]|9[0-9a-f]|ad)")


def repair(payload):
    """Restore a C07 v1 journal payload (bytes). Unchanged if it is already UTF-8
    or if the restored bytes would not be UTF-8 either."""
    try:
        payload.decode("utf-8")
        return payload
    except UnicodeDecodeError:
        pass
    fixed = _ESCAPED.sub(lambda m: bytes([int(m.group(1), 16)]), payload)
    try:
        fixed.decode("utf-8")
    except UnicodeDecodeError:
        return payload
    return fixed


def read_lines(path):
    """Lua.log lines as text; journal lines repaired first, other bytes replaced."""
    prefix = PREFIX.encode()
    with open(path, "rb") as f:
        for raw in f:
            if prefix in raw:
                head, _, payload = raw.partition(prefix)
                raw = head + prefix + repair(payload.rstrip(b"\r\n")) + b"\n"
            yield raw.decode("utf-8", errors="replace")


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
    segments, rejected = split(read_lines(args.log))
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
