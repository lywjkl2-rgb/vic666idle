"""G06.1 public observations. Each tracker belongs to exactly one game segment."""
from dataclasses import dataclass
from typing import Optional

from evaluator import ObservationFact, weighted_modifier, confidences

FOG = ("fog_tooltip", "fog_complete")
DIRECT = ("site", "site_complete")
NAMES = {"Holy Site": "HOLY_SITE", "DISTRICT_HOLY_SITE": "HOLY_SITE", "캠퍼스": "CAMPUS", "주둔지": "ENCAMPMENT", "피라미드": "PYRAMIDS",
         "성지": "HOLY_SITE", "극장가": "THEATER_SQUARE"}
WEIGHTS = {
    ("HOLY_SITE", "under_construction"): {"archer": 3., "settler": 1.},
    ("HOLY_SITE", "complete"): {"archer": 1.5, "settler": 1.5},
    ("CAMPUS", "under_construction"): {"archer": 4., "writing": 3.},
    ("CAMPUS", "complete"): {"archer": 2., "settler": 1.5, "writing": 4.5},
    ("CAMPUS", "pillaged"): {"archer": 1., "writing": 1.},
    ("ENCAMPMENT", "under_construction"): {"archer": -6., "settler": 8.},
    ("ENCAMPMENT", "complete"): {"archer": -9., "settler": 9.},
    ("ENCAMPMENT", "pillaged"): {"archer": -2., "settler": 3.},
    ("WONDER", "under_construction"): {"archer": 6.},
    ("WONDER", "complete"): {"archer": 3.},
}
LABELS = {"archer": "궁수", "settler": "개척자", "writing": "문자", "pyramids": "피라미드"}
UNSET = object()


def canonical(name):
    return NAMES.get(name, name.upper())


def science_weight(value, state):
    if value is None or state == "pillaged":
        return 0.
    value = max(0., float(value))
    return min(5.5, .5 + value) if state == "complete" else min(4.5, value)


@dataclass
class Record:
    coord: tuple
    kind: str
    name: str
    owner: str
    state: str
    origin: str
    first_seen_turn: int
    last_seen_turn: int
    last_direct_turn: Optional[int] = None
    last_direct_uc_turn: Optional[int] = None
    completed_turn: Optional[int] = None
    completed_seen_turn: Optional[int] = None
    science: Optional[float] = None
    science_turn: Optional[int] = None
    science_source: Optional[str] = None
    duplicate_count: int = 0

    @property
    def observed_turn(self):
        return self.last_seen_turn

    @property
    def slot_key(self):
        return (*self.coord, self.kind, canonical(self.name))

    def as_fact(self, turn, visible):
        x, y, kind, name = self.slot_key
        source = self.origin
        if source == "direct_vision" and (not visible or self.last_seen_turn < turn):
            source = "stale_memory"
        target = "WONDER" if kind == "wonder" else name
        mods = WEIGHTS.get((target, self.state), {}).copy()
        bonus = 0.
        invalidates = ()
        if target == "CAMPUS":
            bonus = science_weight(self.science, self.state)
            mods["writing"] += bonus
        if kind == "wonder":
            candidate = name.lower()
            if x is None:
                mods.pop("archer", None)
            if self.state == "complete" and (self.last_direct_turn is not None or source == "public_notice"):
                invalidates = (candidate,)
            elif self.state != "pillaged":
                mods[candidate] = -66.
        return ObservationFact(
            f"{self.owner}:{x},{y}", f"{kind}:{name}", source,
            self.first_seen_turn, self.last_seen_turn, modifiers=mods, invalidates=invalidates,
            slot_key=self.slot_key, construction_status=self.state, science_bonus=bonus,
            science_turn=self.science_turn, science_source=self.science_source,
            direct_complete_turn=self.last_direct_turn if self.state == "complete" else None,
            completed_seen_turn=self.completed_seen_turn, completed_turn=self.completed_turn)


class SiteObservationTracker:
    def __init__(self, own_id=0):
        self.own_id = str(own_id)
        self.records = {}
        self.archived = []
        self.conflicts = []
        self.visible = set()
        self.seen_work = set()

    def observe(self, turn, owner, coord, name, kind, state, source, science=UNSET):
        owner, coord = str(owner), tuple(coord)
        key = (*coord, kind, canonical(name))
        # Unknown fog labels carry no kind-specific score. Resolve only on direct evidence.
        anonymous = (*coord, "unknown", key[3])
        if kind != "unknown" and anonymous in self.records:
            prior = self.records.pop(anonymous)
            prior.kind = kind
            self.records[key] = prior
        rec = self.records.get(key)
        if rec and turn < rec.last_seen_turn:
            if owner == rec.owner:
                rec.first_seen_turn = min(turn, rec.first_seen_turn)
            return False
        if rec and (rec.origin == "public_notice" or
                    (source in FOG and rec.last_direct_turn == turn)):
            return False
        if rec and owner != rec.owner:
            self.archived.append(self.records.pop(key))
            rec = None
        if owner in ("self", self.own_id):
            return False
        if rec and rec.completed_seen_turn is not None and state == "under_construction":
            self.conflicts.append((turn, key, "완공 후 건설 중 역행 무시"))
            return False
        if not rec:
            rec = self.records[key] = Record(coord, kind, name, owner, state, source, turn, turn)
        if rec.state != state or (rec.origin in FOG and source == "direct_vision"):
            # Never carry an estimated adjacency yield into a completed district.
            rec.science = rec.science_turn = rec.science_source = None
            if rec.state != state:
                rec.last_direct_turn = None
        if state == "complete":
            if rec.completed_seen_turn is None:
                rec.completed_seen_turn = turn
            if source == "public_notice" or (source == "direct_vision" and rec.last_direct_uc_turn == turn - 1):
                rec.completed_turn = turn
        if source == "direct_vision":
            rec.last_direct_turn = turn
            if state == "under_construction":
                rec.last_direct_uc_turn = turn
        rec.state, rec.origin, rec.last_seen_turn = state, source, turn
        if science is not UNSET:
            rec.science = science
            rec.science_turn = turn if science is not None else None
            rec.science_source = source if science is not None else None
        return True

    def retire_own_tile(self, turn, coord):
        for key, rec in list(self.records.items()):
            if rec.coord == coord and rec.last_seen_turn <= turn:
                self.archived.append(self.records.pop(key))

    def note_older(self, turn, work):
        owner, x, y, name, _, _ = work
        for rec in self.records.values():
            if (rec.coord == (x, y) and rec.owner == str(owner)
                    and canonical(rec.name) == canonical(name) and turn < rec.last_seen_turn):
                rec.first_seen_turn = min(turn, rec.first_seen_turn)

    def ingest_c06_work(self, turn, work, contacts, sites, allow_fog=True):
        owner, x, y, name, science, status = work
        if status in FOG:
            if not allow_fog or str(owner) not in contacts:
                return False
            target = canonical(name)
            kind = "district" if target in NAMES.values() else "unknown"
            if target == "PYRAMIDS":
                kind = "wonder"
            for key in self.records:
                if key[:2] == (x, y) and key[3] == canonical(name):
                    kind = key[2]
                    break
            source = status
        elif status in DIRECT:
            match = next((s for s in sites if str(s[0]) == str(owner) and tuple(s[1:3]) == (x, y)
                          and canonical(s[4]) == canonical(name)
                          and s[5] == (status == "site_complete")), None)
            if not match:
                return False
            kind, source = match[3], "direct_vision"
        else:
            return False
        identity = (turn, *work)
        if identity in self.seen_work:
            rec = self.records.get((x, y, kind, canonical(name)))
            if rec:
                rec.duplicate_count += 1
            return False
        self.seen_work.add(identity)
        state = "complete" if status.endswith("_complete") else "under_construction"
        return self.observe(turn, owner, (x, y), name, kind, state, source, science)

    def sample(self, turn, sites):
        self.visible = {(s[1], s[2]) for s in sites}
        for owner, x, y, kind, name, done in sites:
            for key, old in list(self.records.items()):
                if old.coord == (x, y) and key[3] != canonical(name) and old.last_seen_turn <= turn:
                    self.archived.append(self.records.pop(key))
            self.observe(turn, owner, (x, y), name, kind,
                         "complete" if done else "under_construction", "direct_vision")

    def public_wonder(self, turn, name):
        existing = next((r for r in self.records.values()
                         if r.kind == "wonder" and canonical(r.name) == canonical(name)), None)
        self.observe(turn, existing.owner if existing else "public",
                     existing.coord if existing else (None, None), name,
                     "wonder", "complete", "public_notice")

    def evaluate(self, turn, allow_fog=True):
        facts, warnings, fog_lines, other_lines = [], [], [], []
        for rec in self.records.values():
            if rec.last_seen_turn > turn or (rec.origin in FOG and not allow_fog):
                continue
            fact = rec.as_fact(turn, rec.coord in self.visible)
            facts.append(fact)
            rf, ry = confidences(fact, turn)
            state = {"complete": "완공", "under_construction": "건설 중", "pillaged": "약탈"}[rec.state]
            source = {"direct_vision": "직접 시야", "stale_memory": "과거 관측",
                      "public_notice": "공개 알림"}.get(fact.source_type, "안개 툴팁")
            if rec.science is None and canonical(rec.name) == "CAMPUS":
                reason = "표시 산출량 확인 필요" if rec.state == "complete" else "완공 여부 확인 필요"
                warnings.append(f"{rec.coord} 과학 미확인 · {reason}")
            bonuses = [f"{LABELS.get(k, k)} {weighted_modifier(fact, k, turn):+.2f}" for k in fact.modifiers]
            bonuses.extend(f"{LABELS.get(k, k)} 제외" for k in fact.invalidates)
            science = rec.science if rec.science is not None else "미확인"
            label = "예상" if rec.state == "under_construction" else "표시"
            line = (f"{source} {rec.last_seen_turn}턴 · {rec.coord} {rec.name} {state} · "
                    f"{label} 과학 {science} · 사실 신뢰도 {rf:.2f} / 과학 {ry:.2f} · "
                    + (", ".join(bonuses) or "보정 규칙 없음"))
            (fog_lines if rec.origin in FOG else other_lines).append(line)
        warnings.extend(f"{t}턴 {key[:2]} {reason}" for t, key, reason in self.conflicts)
        return facts, warnings, fog_lines, other_lines
