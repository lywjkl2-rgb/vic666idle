"""G08/G09 integration. Only public facts available by the decision turn are eligible."""
from dataclasses import replace


def hex_distance(a, b, map_width=None):
    """Odd-row offset distance. Pass width only for a horizontally wrapping map."""
    if map_width is not None and (type(map_width) is not int or map_width <= 0):
        raise ValueError("invalid wrapping width")
    x, y = a
    u, v = b
    dq, dr = (x - y // 2) - (u - v // 2), y - v
    shifts = (0,) if map_width is None else (-map_width, 0, map_width)
    return min(max(abs(dq + dx), abs(dr), abs(dq + dx + dr)) for dx in shifts)


def settler_cost_std(number):
    if type(number) is not int or number < 1:
        raise ValueError("settler number must start at 1")
    return 80 + 30 * (number - 1)


def adjust_candidate(candidate, snapshot):
    """Match explicit candidate IDs or localized labels. Completion takes priority."""
    if snapshot.get("agoge_active") and candidate.choice_id in (
            "warrior", "spearman", "swordsman", "archer", "slinger"):
        candidate = replace(candidate, yield_eff=candidate.yield_eff * 1.5)
    if candidate.choice_id == "settler":
        number = snapshot.get("settler_number")
        if number is not None:
            return replace(candidate, cost_std=settler_cost_std(number))
        return candidate
    names = {candidate.choice_id, candidate.label}
    if names.intersection(snapshot.get("completed", ())):
        return replace(candidate, feasible=False)
    if names.intersection(snapshot.get("boosted", ())):
        return replace(candidate, boosted=True)
    return candidate


def apply_friendship_adjustment(fact, friends):
    owner = fact.entity_id.split(":", 1)[0]
    if owner not in friends or owner == "self":
        return fact

    def adj(key, value):
        if value > 0 and key in ("archer", "slinger"):
            return 0.
        if value > 0 and key in ("settler", "writing"):
            return value * 1.15
        return value

    return replace(fact, modifiers={k: adj(k, v) for k, v in fact.modifiers.items()},
                   science_bonus=adj("writing", fact.science_bonus))


def pressure(battles, turn):
    recent = [b for b in battles if b.get("direct_vision") is True
              and b.get("is_barbarian_confirmed", True) is True
              and b.get("id") is not None and turn - 2 <= b["turn"] <= turn]
    if any(b.get("mounted_barb_confirmed") is True for b in recent):
        return {"discipline": 5., "slinger": 3.5, "archer": 4.}
    if len({b["id"] for b in recent}) >= 2:
        return {"discipline": 4., "slinger": 2.5}
    return {}


class PublicContext:
    """Optional live display context. Does not write to the DB or change journal checks."""
    def __init__(self):
        self.friends = {}
        self.cities = set()
        self.battles = []
        self.completed = set()
        self.boosted = set()
        self.last_turn = -1
        self.trained = 0
        self.from_start = False
        self.policies = {}
        self.flags = {}
        self.disaster_until = -1

    def observe(self, event):
        turn, kind = event["turn"], event["kind"]
        if turn < self.last_turn:
            return None
        self.last_turn = turn
        name = event.get("name")
        if kind == "journal_start":
            self.from_start = turn <= 1
        elif kind == "city_founded":
            x, y = event.get("x"), event.get("y")
            if all(type(n) is int and n >= 0 for n in (x, y)):
                self.cities.add((x, y))
                return f"{turn}턴 도시 위치 확인 · 주둔지 거리 재계산"
        elif kind == "policy_changed" and type(event.get("slot")) is int:
            before = self.flags.get("agoge_active", False)
            self.policies[event["slot"]] = name
            active = any(v in ("아고게", "Agoge") for v in self.policies.values())
            self.flags["agoge_active"] = active
            if before != active:
                return f"{turn}턴 아고게 " + ("적용" if active else "해제")
        elif kind == "government_changed":
            self.flags["oligarchy_active"] = (event.get("type") == "GOVERNMENT_OLIGARCHY"
                                               or name in ("과두제", "Oligarchy"))
            return f"{turn}턴 정부 변경 · {name or '이름 미확인'}"
        elif (kind == "envoy_changed" and event.get("other_name") in
              ("모헨조다로", "Mohenjo-Daro", "Mohenjo-daro") and type(event.get("suzerain")) is bool):
            self.flags["suzerain_mohenjo"] = event["suzerain"]
            return f"{turn}턴 모헨조다로 종주국 상태 갱신"
        elif kind == "notification":
            notice, text = str(event.get("ntype")), str(event.get("text"))
            if notice == "NOTIFICATION_DISCOVER_RESOURCE" and (
                    "철 자원" in text or "Iron" in text.split()):
                self.flags["iron_discovered"] = True
                return f"{turn}턴 철 발견 · 철제 기술 가치 +5"
            if notice == "NOTIFICATION_FIRE_ENDS" or notice.startswith("NOTIFICATION_VOLCANO_ERUPTS"):
                self.disaster_until = turn + int(event.get("my_turn") is False)
                return f"{turn}턴 재해 알림 · 산출 변화량 미확인"
        elif kind == "diplo_state" and type(event.get("other_id")) is int:
            owner = str(event["other_id"])
            if event.get("state_type") == "DIPLO_STATE_DECLARED_FRIEND" and not event.get("war"):
                self.friends[owner] = turn
                return f"{turn}턴 문명 {owner} 친선 선포 · 공격 가산 제외, 내정·확장 양수 보정 ×1.15"
            if self.friends.pop(owner, None) is not None:
                return f"{turn}턴 문명 {owner} 친선 보정 해제"
        elif kind == "combat" and event.get("src") == "combat":
            # A generic warrior or horseman label is insufficient to identify a barbarian.
            side = event.get("side")
            if side not in ("attacker", "defender"):
                return None
            enemy = event.get("defender" if side == "attacker" else "attacker")
            mounted = enemy in ("야만인 기마병", "야만인 궁기병", "Barbarian Horseman",
                                "Barbarian Horse Archer")
            if event.get("is_barbarian") is False:
                return None
            if mounted or event.get("is_barbarian") is True:
                self.battles.append(dict(id=len(self.battles), turn=turn, direct_vision=True,
                                         is_barbarian_confirmed=True, mounted_barb_confirmed=mounted))
                return f"{turn}턴 야만인 교전 확인"
        elif kind == "prod_completed" and event.get("cat") == "unit" and name in ("개척자", "Settler"):
            self.trained += 1
            if self.from_start:
                return f"{turn}턴 다음 개척자 표준 비용 추정 {settler_cost_std(self.trained + 1)}"
        elif isinstance(name, str) and kind in ("research_completed", "civic_completed"):
            self.completed.add(name)
            self.boosted.discard(name)
            return f"{turn}턴 {name} 완료 · 후보 제외"
        elif isinstance(name, str) and kind in ("tech_boost", "civic_boost") and name not in self.completed:
            self.boosted.add(name)
            return f"{turn}턴 {name} 가속 확인 · 완료 여부 별도"
        return None

    def snapshot(self, turn, city_count):
        if turn < self.last_turn:
            return {}
        data = dict(g10=True, known_cities=list(self.cities), **self.flags,
                    disaster_yields_unknown=turn <= self.disaster_until,
                    declared_friends=list(self.friends), barbarian_battles=self.battles,
                    completed=sorted(self.completed), boosted=sorted(self.boosted))
        if self.from_start:
            data["settler_number"] = self.trained + 1
        # A mid-game load may omit the capital even when a new founding happens
        # to match the previous turn-start count. Do not use that partial list.
        if self.from_start and len(self.cities) == city_count:
            data["self_cities"] = list(self.cities)
        return data
