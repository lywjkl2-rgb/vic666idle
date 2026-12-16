"""T03: observations are complete samples, never estimates of hidden state."""
import json
import unicodedata

PREFIX = b"VIC666S|"


def number(n):
    return type(n) is int and 0 <= n <= 10**7


def label(s):
    return (type(s) is str and 0 < len(s.encode()) <= 180
            and all(not unicodedata.category(c).startswith("C") for c in s))


def validate(d):
    fields={"v","turn","visible","revealed","contacts","sites"}
    if isinstance(d,dict) and d.get("v")==2:
        fields.update(("lands","points","hint"))
    if (type(d) is not dict or set(d) != fields
            or not all(number(d[k]) for k in ("v","turn","visible","revealed"))
            or d["v"] not in (1,2) or d["visible"] > d["revealed"]
            or type(d["contacts"]) is not list or type(d["sites"]) is not list
            or len(d["sites"]) > d["visible"]):
        raise ValueError("shape")
    known, tiles = set(), set()
    for item in d["contacts"]:
        if type(item) is not list:
            raise ValueError("contact")
        pid, kind, name = item
        if not number(pid) or pid in known or kind not in ("major","minor") or not label(name):
            raise ValueError("contact")
        known.add(pid)
    if d["v"]==2:
        for k in ("lands","points"):
            if type(d[k]) is not list or len(d[k])>d["visible"]:
                raise ValueError(k)
        hint=d["hint"]
        if hint is not None and (type(hint) is not list or len(hint)!=3 or not all(map(label,hint))):
            raise ValueError("hint")
        positions=set()
        for row in d["lands"]:
            if type(row) is not list:
                raise ValueError("land")
            pid,civ,city,x,y,center=row
            if (not all(map(number,(pid,x,y))) or not label(civ) or (city!="" and not label(city))
                    or type(center) is not bool or (x,y) in positions):
                raise ValueError("land")
            positions.add((x,y))
            known.add(pid)
        positions.clear()
        for row in d["points"]:
            if type(row) is not list:
                raise ValueError("point")
            x,y,k,dist=row
            if (not all(map(number,(x,y))) or (x,y) in positions or k not in ("camp","hut")
                    or type(dist) is not int or not -1<=dist<=10**7):
                raise ValueError("point")
            positions.add((x,y))
        d["lands"].sort()
        d["points"].sort()
    for item in d["sites"]:
        if type(item) is not list:
            raise ValueError("site")
        pid, x, y, kind, name, done = item
        if (not all(map(number,(pid,x,y))) or pid not in known or (x,y) in tiles
                or kind not in ("district","wonder") or not label(name) or type(done) is not bool):
            raise ValueError("site")
        tiles.add((x,y))
    for k in ("contacts","sites"):
        d[k].sort()
    return d


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS scout(
      seq INTEGER PRIMARY KEY, segment TEXT NOT NULL, turn INTEGER NOT NULL, sample TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS scout_idx ON scout(segment,seq)")
    # C04 sends transitions before the snapshot, which may itself be unchanged.
    db.execute("""CREATE TABLE IF NOT EXISTS hut_state(
        segment TEXT, turn INTEGER, x INTEGER, y INTEGER, action TEXT NOT NULL,
        PRIMARY KEY(segment, turn, x, y))""")


def hut_event(db, segment, turn, point):
    if not isinstance(point, list) or len(point) not in (4, 5):
        raise ValueError("point")
    action, kind, x, y = point[:4]
    if kind != "hut":
        return ""
    messages = {"out": "시야 이탈 · 추천 일시 숨김", "gone": "소멸 확인 · 추천 종료",
                "seen": "발견", "back": "시야 복귀"}
    if not (number(x) and number(y) and isinstance(action, str) and action in messages):
        raise ValueError("hut")
    with db:
        db.execute("INSERT OR REPLACE INTO hut_state VALUES (?,?,?,?,?)",
                   (segment, turn, x, y, action))
    return f" · 부족 마을 ({x}, {y}) {messages[action]}"


def save(db, segment, payload, unique):
    if len(payload) > 65536:
        raise ValueError("size")
    d = validate(json.loads(payload.decode(), object_pairs_hook=unique))
    data = json.dumps(d, ensure_ascii=False, sort_keys=True)
    prev = db.execute("SELECT turn,sample FROM scout WHERE segment=? ORDER BY seq DESC LIMIT 1",
                      (segment,)).fetchone()
    if prev and prev[0] > d["turn"]:
        return "정찰 역순 보류"
    if prev and prev[1] == data:
        return "정찰 중복"
    with db:
        db.execute("INSERT INTO scout(segment,turn,sample) VALUES (?,?,?)",(segment,d["turn"],data))
    return report(db, segment, d["turn"])


def weight(kind,distance):
    """Trial ordering only. Distance is hex distance, not travel turns."""
    if distance < 0:
        return 0
    base = {"camp":9, "hut":7}[kind]
    return max(1,base-distance)


def report(db, segment, turn):
    seen, contacts, current = {}, {}, set()
    latest = None
    names,lands,tips={}, {}, {}
    free=set()
    for (raw,) in db.execute("SELECT sample FROM scout WHERE segment=? AND turn<=? ORDER BY seq",
                            (segment,turn)):
        latest = json.loads(raw)
        t = latest["turn"]
        current = set()
        for pid, kind, name in latest["contacts"]:
            if name in ("자유 도시","Free Cities"):
                free.add(pid)
                continue
            names[pid]=name
            contacts.setdefault(pid,(t,kind,name))
        for pid,civ,city,x,y,center in latest.get("lands",[]):
            names[pid]=civ
            key=pid,city
            if center or key not in lands or not lands[key][2]:
                lands[key]=(x,y,center,t)
        if latest.get("hint"):
            tips[tuple(latest["hint"])]=t
        for pid,x,y,kind,name,done in latest["sites"]:
            key = (x,y)
            current.add(key)
            seen[key] = (pid,kind,name,done,t)
    if latest is None:
        return "정찰 기록 없음"
    if latest["turn"] < turn:
        current.clear()
    lines = [f'정찰 {latest["turn"]}턴 · 시야 {latest["visible"]}칸 · 누적 탐험 {latest["revealed"]}칸']
    for pid,(first,k,n) in sorted(contacts.items()):
        lines.append(f'  {"문명" if k=="major" else "도시국가"} {n} · 이 구간 첫 확인 {first}턴')
    advice = []
    for (pid,city),(x,y,center,t) in sorted(lands.items()):
        if pid in free:
            continue
        status="공식 조우 전" if pid not in contacts else "조우 확인"
        what="도심" if center else "영토"
        title = names[pid] if not city or names[pid] == city else f"{names[pid]} {city}"
        lines.append(f"  {title} · {what} ({x}, {y}) 관측 {t}턴 · {status}")
        if pid not in contacts:
            advice.append((2,f"{names[pid]} 영토 식별 · 공식 접촉 여부 확인"))
    for (civ,city,work),t in sorted(tips.items()):
        lines.append(f"  툴팁 {t}턴 · {civ} {city} · {work} 건설 중 표시 · 현재 상태 별도 확인")
        if t==turn and not any(names.get(seen[pos][0])==civ and seen[pos][2]==work for pos in current):
            advice.append((1,f"{city} {work} 툴팁 확인 · 직접 시야에서 재확인"))
    # Only explicit transitions change memory. Distance always comes from a current sample.
    huts = {(x,y): action for x,y,action in db.execute(
        "SELECT x,y,action FROM hut_state WHERE segment=? AND turn<=? ORDER BY turn",
        (segment, turn))}
    for (x,y),action in huts.items():
        if action == "out":
            lines.append(f"  부족 마을 ({x}, {y}) · 시야 밖 · 추천 일시 숨김")
    if latest["turn"]==turn:
        for x,y,kind,d in latest.get("points",[]):
            if kind=="hut" and huts.get((x,y)) in ("out", "gone"):
                continue
            if kind=="hut" and d==0:
                lines.append(f"  부족 마을 ({x}, {y}) · 내 유닛 도착 · 보상 미확인")
                continue
            score=weight(kind,d)
            name,ref,action = (("부족 마을","내 유닛","방문 경로 검토") if kind=="hut"
                               else ("야만인 주둔지","내 도시","인근 도시 안전 확인"))
            distance=f"가장 가까운 {ref}에서 {d}칸" if d>=0 else "거리 미상"
            lines.append(f"  {name} ({x}, {y}) · {distance} · 시험 가중치 {score}")
            if d < 0:
                continue
            advice.append((2-score/3,f"{name} ({x}, {y}) · {action}"))
    for pid,(first,k,n) in contacts.items():
        if k=="major" and first==turn:
            advice.append((-2,f"{n} 이 구간 첫 확인 · 외교 화면 확인"))
    for pos,(pid,k,n,done,t) in sorted(seen.items()):
        if pid in free:
            continue
        place = f"{names[pid]} {n} {pos}"
        state = "완공" if done else "공사 중"
        if pos not in current:
            lines.append(f"  {place} · {t}턴에 {state} 확인 · 현재 미상")
            if not done and not any(civ==names[pid] and work==n and when==turn
                                    for (civ,_,work),when in tips.items()):
                advice.append((2,f"{place} 재정찰 · {t}턴 이후 공사 상태 미확인"))
        else:
            lines.append(f"  {place} · {state} 확인")
            if k == "wonder" and not done:
                advice.append((0,f"{place} 공사 확인 · 같은 불가사의를 계획 중이면 대체 생산 후보 검토"))
            elif k == "district" and not done:
                advice.append((1,f"{place} 공사 확인 · 다음 관측에서 완공 여부 확인"))
    if not advice:
        if any(k=="minor" for _,k,_ in contacts.values()):
            advice.append((3,"접촉한 도시국가의 퀘스트 확인"))
        elif contacts:
            advice.append((3,"접촉한 문명의 외교 화면 확인"))
        else:
            advice.append((4,"확인한 상대가 없어 주변 미탐험 지역 정찰"))
    return "\n".join(lines + ["  추천 · " + msg for _,msg in sorted(set(advice))[:3]])
