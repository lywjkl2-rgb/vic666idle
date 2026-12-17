"""C07 mock check: run mock_journal.lua under Lua 5.1 and validate the journal.

Usage: python check_c07_mock.py   (LUA=lua5.1 by default)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import journal
import journal_extract

ROOT = Path(__file__).resolve().parent
MOD = ROOT / "mod" / "VIC666Journal" / "UI" / "VIC666Journal.lua"

# step -> kinds written in that step, in order
EXPECTED = {
    1: [], 2: ["journal_start"], 3: [], 4: ["city_founded"], 5: ["district_added"],
    6: ["prod_changed", "prod_changed"], 7: ["prod_completed", "prod_changed"],
    8: ["hut_reward"], 9: ["wonder_found"], 10: ["diplo_meet"],
    11: ["diplo_state", "diplo_state"],
    12: ["pantheon_founded", "research_changed", "civic_changed"],
    13: ["policy_changed", "policy_changed"], 14: ["unit_promoted"], 15: ["governor_promoted"],
    16: ["combat", "combat"], 17: ["city_founded"], 18: ["governor_promoted"], 19: [],
    20: ["city_founded"], 21: ["district_added", "district_added"],
    22: ["hut_reward", "hut_reward", "hut_reward"],
    23: ["improvement_added", "improvement_added", "tech_boost", "civic_boost",
         "research_completed", "civic_completed", "policy_changed", "policy_changed",
         "prod_completed", "prod_completed"],
    24: ["notification", "notification", "notification", "random_event", "promotion_ready"],
    25: ["government_changed", "envoy_changed", "envoy_changed", "governor_assigned", "tile_acquired",
         "promotion_ready", "notification"],
    26: ["governor_assigned", "government_changed"],
}
SPEC_KINDS = {"city_founded", "district_added", "prod_changed", "prod_completed", "hut_reward",
              "wonder_found", "diplo_meet", "diplo_state", "pantheon_founded", "research_changed",
              "civic_changed", "policy_changed", "unit_promoted", "governor_promoted", "combat"}


def run(*extra):
    lua = os.environ.get("LUA", "lua5.1")
    out = subprocess.run([lua, str(ROOT / "mock_journal.lua"), os.environ.get("VIC666_JOURNAL_MOD", str(MOD)),
                          *extra], cwd=ROOT, capture_output=True, check=True)
    # C07.1: every line must be strict UTF-8 (the T07 live path decodes strictly).
    return out.stdout.decode("utf-8").splitlines()


def collect(lines):
    steps, step, errors, violations = {}, 0, [], None
    for line in lines:
        if line.startswith("MOCK step "):
            step = int(line.split()[-1])
            steps[step] = []
        elif line.startswith("MOCK violations "):
            violations = int(line.split()[-1])
        elif line.startswith("VIC666 Journal error "):
            errors.append((step, line))
        elif "VIC666J|" in line:
            steps[step].append(journal_extract.parse(line.partition("VIC666J|")[2]))
    return steps, errors, violations


def main():
    lines = run()
    steps, step, errors, violations = {}, 0, [], None
    for line in lines:
        if line.startswith("MOCK step "):
            step = int(line.split()[-1])
            steps[step] = []
        elif line.startswith("MOCK violations "):
            violations = int(line.split()[-1])
        elif line.startswith("VIC666 Journal error "):
            errors.append((step, line))
        elif "VIC666J|" in line:
            data = journal_extract.parse(line.partition("VIC666J|")[2])
            steps[step].append(data)
    checks = []

    def check(name, ok):
        if callable(ok):   # C07.5 checks: a missing line is a FAIL, not a crash
            try:
                ok = bool(ok())
            except (KeyError, IndexError, TypeError):
                ok = False
        checks.append((name, ok))

    for s, kinds in EXPECTED.items():
        got = [d["kind"] for d in steps.get(s, [])]
        check(f"step {s} kinds {kinds}", got == kinds)
    seen = {d["kind"] for ds in steps.values() for d in ds}
    check("15 spec kinds all written", SPEC_KINDS <= seen)
    check("no other-player access (violations 0)", violations == 0)
    check("one error line, step 18 only", [s for s, _ in errors] == [18])
    c = steps[4][0]
    check("city_founded fields", (c["name"], c["x"], c["y"], c["acquired"]) == ("아레티움", 17, 34, False))
    check("prod wonder category", steps[6][1]["cat"] == "wonder" and steps[6][1]["name"] == "피라미드")
    h = steps[8][0]
    check("hut position from own unit", (h["x"], h["y"], h["reward"]) == (12, 11, "금 획득"))
    check("diplo state change", [d["state"] for d in steps[11]] == ["중립", "규탄함"])
    check("pantheon belief id", steps[12][0]["belief_id"] == "BELIEF_GOD_OF_THE_FORGE")
    check("policy slot diff", [(d["slot"], d["name"]) for d in steps[13]] == [(1, "규율"), (0, None)])
    check("only new promotion", steps[14][0]["promo"] == "거북")
    cb = steps[16]
    check("combat result", (cb[0]["side"], cb[0]["result"], cb[1]["result"]) ==
          ("attacker", "defender_killed", "enemy_unit_killed"))
    check("JSON escaping round trip", steps[17][0]["name"] == 'Q"uo\\te\n도시')
    check("C07.1 Korean bytes 0x80-0x9F/0xAD not escaped",
          steps[20][0]["name"] == "투석병사 난마돌 청동 기술 정부 청사 중립적 신성의 반짝임")
    check("C07.1 killed unit type from the combat event", cb[1]["defender"] == "정찰병")
    d = steps[5][0]
    check("district pct (7-argument form)", d["pct"] == 0)
    check("C07.1 district pct from 9th argument, hash rejected",
          [x["pct"] for x in steps[21]] == [0, None])
    check("hut reward type kept", steps[8][0]["reward_type"] == "GOODYHUT_SMALL_GOLD")
    check("C07.1 reward markup removed and sub type without text",
          [(x["reward"], x["reward_type"]) for x in steps[22]] ==
          [("유닛의 체력이 회복되었습니다.", "GOODYHUT_HEAL"), (None, "GOODYHUT_NO_TEXT"), (None, None)])
    s23 = steps[23]
    check("C07.2 own improvements once, other owner and pillaged skipped",
          [(x["name"], x["type"], x["x"], x["y"]) for x in s23[:2]] ==
          [("농장", "IMPROVEMENT_FARM", 5, 5), ("광산", "IMPROVEMENT_MINE", 6, 6)])
    check("C07.2 boosts once per item, completion knows the boost",
          [(x["kind"], x["name"], x.get("boosted")) for x in s23[2:6]] ==
          [("tech_boost", "청동 기술", None), ("civic_boost", "정치 철학", None),
           ("research_completed", "청동 기술", True), ("civic_completed", "장인정신", False)])
    check("C07.2 policy swap without its event found at turn end",
          sorted((x["slot"], x["name"], x["src"]) for x in s23[6:8]) ==
          [(0, "규율", "turn_end"), (1, "아고게", "turn_end")])
    check("C07.2 duplicate completion in one turn written once",
          [x["turn"] for x in s23[8:]] == [24, 25])
    s24 = steps[24]
    check("C07.3 notifications once, prompts skipped, markup removed, revealed location only",
          [(x["ntype"], x["text"], x["x"]) for x in s24[:2]] ==
          [("NOTIFICATION_RANDOM_EVENT_FLOOD", "포스강 범람", 3),
           ("NOTIFICATION_UNIT_PROMOTION_AVAILABLE", "진급 가능", None)])
    check("C07.3 long notification text cut on a character boundary",
          s24[2]["text"].endswith("...") and len(s24[2]["text"].encode()) <= 203)
    check("C07.3 random event on revealed plot only",
          (s24[3]["name"], s24[3]["severity"], s24[3]["x"]) == ("포스강 범람", 2, 3))
    check("C07.3 promotion ready once per unit",
          (s24[4]["unit_id"], s24[4]["unit"], s24[4]["src"]) == (200, "전사", "turn_end"))
    s25 = steps[25]
    check("C07.4 transient empty slot not written (step 25 has no policy line)",
          all(x["kind"] != "policy_changed" for x in s25))
    check("C07.4 government once", s25[0]["name"] == "과두제")
    check("C07.4 envoys and suzerain",
          [(x["other_name"], x["envoys"], x["delta"], x["suzerain"]) for x in s25[1:3]] ==
          [("모헨조다로", 1, 1, False), ("모헨조다로", 3, 2, True)])
    check("C07.4 governor assigned once",
          (s25[3]["gov"], s25[3]["city"], s25[3]["established"]) == ("마그누스", "아레티움", False))
    check("C07.4 tile with treasury change, other player skipped", s25[4]["gold_change"] == -40)
    check("C07.4 promotion ready from experience points", s25[5]["unit_id"] == 201)
    t = s25[6]["text"]
    check("C07.4 long Korean text cut on a character boundary, text kept",
          t.endswith("...") and "모헨조다로" in t and len(t.encode()) <= 203)
    bad = []
    for line in lines:
        if "VIC666J|" in line:
            try:
                journal.parse(line.partition("VIC666J|")[2])
            except ValueError:
                bad.append(line)
    check("C07.2 every mock line accepted by journal.py", bad == [])

    s26 = steps.get(26, [])
    check("C07.5 governor established in the same city written once",
          lambda: (s26[0]["city"], s26[0]["established"], s26[0]["src"]) == ("아레티움", True, "turn_start"))
    check("C07.5 government change found at turn end, the late event adds nothing",
          lambda: (s26[1]["name"], s26[1]["src"]) == ("족장제", "turn_end"))
    check("C07.5 government from the event keeps src", lambda: steps[25][0].get("src") == "event")

    # C07.5 load scenario: one snapshot part fails, state from before the load exists
    load_lines = run("load_error")
    ls, lerr, lviol = collect(load_lines)
    check("C07.5 failed snapshot part reported by name",
          lambda: [(s, e.split(":")[0]) for s, e in lerr] == [(1, "VIC666 Journal error snapshot units")])
    check("C07.5 nothing from before the load written as a change", ls.get(2) == [])
    check("C07.5 a real change after the load still written",
          lambda: [(d["kind"], d["envoys"], d["delta"]) for d in ls.get(3, [])] == [("envoy_changed", 3, 1)])
    check("C07.5 load scenario has no other-player access", lviol == 0)

    # extractor: split by load marker, refuse a path inside Git
    log = ["noise\n", "[1] VIC666Journal: VIC666 Journal loaded (C07 v1)\n"]
    log += [f"[2] VIC666Journal: VIC666J|{json.dumps(d, ensure_ascii=False)}\n" for d in steps[4] + steps[5]]
    log += ["VIC666J|{bad\n", "VIC666 Journal loaded (C07 v1)\n"]
    log += [f"VIC666J|{json.dumps(steps[8][0], ensure_ascii=False)}\n"]
    segs, rejected = journal_extract.split(log)
    check("extract segments", [len(s) for s in segs] == [2, 1] and rejected == 1)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "Lua.log"
        p.write_text("".join(log), encoding="utf-8")
        rc = journal_extract.main(["--log", str(p), "--out", str(Path(tmp) / "out")])
        files = sorted((Path(tmp) / "out").glob("journal_*_*.txt"))
        check("extract writes per-load files", rc == 0 and len(files) == 2)
        check("extract refuses git work tree", journal_extract.main(["--log", str(p), "--out", str(ROOT)]) == 2)

    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    failed = sum(not ok for _, ok in checks)
    print(f"{len(checks) - failed}/{len(checks)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
