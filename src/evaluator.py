"""Civ6 Strategist (vic666idle) — G01/G02 Early-Game Rule-Based Evaluator (G03).

Standard-library-only implementation of the G01 (early domination choices &
source-based decay) and G02 (Pantheon, Tribal Village, Barbarian Outpost)
evaluation tables. Strictly enforces public-observation-only inputs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SPEED_MULTIPLIERS: Dict[str, float] = {
    "quick": 0.67,
    "online": 0.50,
}

DIFFICULTY_MULTIPLIERS: Dict[str, Dict[str, float]] = {
    "emperor": {"military": 1.05, "domestic": 1.00, "wonder": 0.95},
    "immortal": {"military": 1.15, "domestic": 1.00, "wonder": 0.85},
    "deity": {"military": 1.25, "domestic": 1.00, "wonder": 0.80},
}

DEFAULT_BOOST_RATIO: float = 0.40

NO_DECAY_SOURCES = frozenset({"self", "public_notice"})
SOURCE_PRIORITY = {"self": 4, "public_notice": 4, "direct_vision": 3,
                   "fog_tooltip": 2, "fog_complete": 2, "stale_memory": 1}
VALID_SOURCES = frozenset(SOURCE_PRIORITY)
FOG_TOOLTIP_INITIAL_CONFIDENCE = 0.85
FOG_TOOLTIP_MAX_ABS_DELTA = 8.50

# Keys that must never enter observation or evaluation payloads.
FORBIDDEN_PRIVATE_KEYS = frozenset(
    {
        "map_seed",
        "rng_state",
        "ai_production_queue",
        "hidden_wonder_turns_left",
        "hidden_wonder_progress",
        "unrevealed_tiles",
        "fog_unit_positions",
        "unmet_civ_identities",
        "tribal_village_hidden_reward",
    }
)

PANTHEON_GOAL_WEIGHTS: Dict[str, Dict[str, float]] = {
    "domination": {
        "production": 1.00,
        "great_prophet": 0.20,
        "great_scientist": 0.80,
        "great_writer": 0.30,
    },
    "science": {
        "production": 0.80,
        "great_prophet": 0.10,
        "great_scientist": 1.80,
        "great_writer": 0.50,
    },
}

PANTHEON_PREP_COSTS: Dict[str, float] = {
    "fertility_rites": 0.00,
    "god_of_the_forge": 0.00,
    "lady_of_the_reeds_and_marshes": 2.00,
    "divine_spark": 4.00,
    "god_of_the_sea": 12.00,
}

PANTHEON_LABELS_KO: Dict[str, str] = {
    "fertility_rites": "다산 제의",
    "god_of_the_forge": "대장간의 신",
    "lady_of_the_reeds_and_marshes": "갈대와 습지의 여인",
    "divine_spark": "신성의 반짝임",
    "god_of_the_sea": "바다의 신",
}


def validate_no_forbidden_keys(payload: Any, path: str = "root") -> None:
    """Recursively reject forbidden hidden-state keys anywhere in input data."""
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            if str(key) in FORBIDDEN_PRIVATE_KEYS:
                raise ValueError(
                    f"Forbidden non-public field detected at '{path}.{key}': {key}"
                )
            validate_no_forbidden_keys(value, f"{path}.{key}")
    elif isinstance(payload, (list, tuple)):
        for idx, item in enumerate(payload):
            validate_no_forbidden_keys(item, f"{path}[{idx}]")


def decay_factor(
    source_type: str,
    current_turn: int,
    last_seen_turn: int,
    *,
    decay_per_turn: float = 0.10,
    floor: float = 0.20,
) -> float:
    """Compute observation confidence r(dt) according to G01/G02 rules.

    - self / public_notice: confirmed persistent state, no decay (1.00)
    - direct_vision: currently visible in this turn, dt = 0 (1.00)
    - fog_tooltip: linear decay max(0.20, 0.85 - 0.10 * dt)
    - stale_memory: linear decay max(0.20, 1.00 - 0.10 * dt)
    """
    if source_type not in VALID_SOURCES:
        raise ValueError(f"Unsupported source_type: {source_type}")
    if source_type in NO_DECAY_SOURCES or source_type == "direct_vision":
        return 1.00
    dt = max(0, current_turn - last_seen_turn)
    initial = FOG_TOOLTIP_INITIAL_CONFIDENCE if source_type == "fog_tooltip" else 1.00
    return max(floor, round(initial - decay_per_turn * dt, 2))


@dataclass(frozen=True)
class ObservationFact:
    """Single public observation fact with deduplication key (entity_id, fact_key)."""

    entity_id: str
    fact_key: str
    source_type: str
    first_seen_turn: int
    last_seen_turn: int
    status: str = "active"
    modifiers: Mapping[str, float] = field(default_factory=dict)
    invalidates: Tuple[str, ...] = field(default_factory=tuple)
    slot_key: Optional[tuple] = None
    construction_status: Optional[str] = None
    science_bonus: float = 0.
    science_turn: Optional[int] = None
    science_source: Optional[str] = None
    direct_complete_turn: Optional[int] = None
    completed_seen_turn: Optional[int] = None
    completed_turn: Optional[int] = None


def deduplicate_facts(facts: Sequence[ObservationFact]) -> List[ObservationFact]:
    """Deduplicate repeated observations by (entity_id, fact_key).

    Preserves earliest first_seen_turn and keeps the latest last_seen_turn/status
    so repeated sightings never double-count modifiers.
    """
    def rank(item):
        return (item.source_type in NO_DECAY_SOURCES, item.last_seen_turn,
                SOURCE_PRIORITY[item.source_type])

    merged: Dict[tuple, ObservationFact] = {}
    for fact in facts:
        if fact.source_type not in VALID_SOURCES:
            raise ValueError(f"Unsupported source_type: {fact.source_type}")
        key = fact.slot_key or (fact.entity_id, fact.fact_key)
        if key not in merged:
            merged[key] = fact
        else:
            prev = merged[key]
            best = max((fact, prev), key=rank)
            merged[key] = (best if prev.entity_id != fact.entity_id else
                           replace(best, first_seen_turn=min(prev.first_seen_turn, fact.first_seen_turn)))
    return list(merged.values())


@dataclass(frozen=True)
class ChoiceCandidate:
    """Early-game candidate for G01 evaluation."""

    choice_id: str
    label: str
    category: str  # "military" | "domestic" | "wonder"
    cost_std: float
    yield_eff: float
    v_base: float
    boosted: bool = False
    accumulated: float = 0.0
    feasible: bool = True
    is_policy_swap: bool = False


@dataclass(frozen=True)
class EvaluatedChoice:
    """Ranked output item with reproducible breakdown and Korean reasons."""

    choice_id: str
    label: str
    score: float
    t_eff: int
    v_base: float
    delta_v_obs: float
    m_diff: float
    feasible: bool
    reasons: Tuple[str, ...]


def compute_effective_turns(
    cost_std: float,
    speed: str,
    yield_eff: float,
    *,
    boosted: bool = False,
    accumulated: float = 0.0,
    is_policy_swap: bool = False,
) -> int:
    """Compute T_eff = max(1, ceil((Cost_std * S_speed * (1 - B) - P_acc) / Yield_eff))."""
    if is_policy_swap:
        return 1
    if speed not in SPEED_MULTIPLIERS:
        raise ValueError(f"Unsupported game speed: {speed}")
    if yield_eff <= 0:
        raise ValueError("yield_eff must be positive for non-policy candidates")
    s_speed = SPEED_MULTIPLIERS[speed]
    b_boost = DEFAULT_BOOST_RATIO if boosted else 0.0
    remaining = max(0.0, cost_std * s_speed * (1.0 - b_boost) - accumulated)
    return max(1, math.ceil(remaining / yield_eff))


FOG_SOURCES = ("fog_tooltip", "fog_complete")


def confidences(fact, turn):
    """Return independent confidence for the construction state and displayed yield."""
    def decay(start, last, rate, floor):
        return max(floor, round(start - rate * max(0, turn - last), 2))

    source = fact.source_type
    initial = .85 if source in FOG_SOURCES else 1.
    if source in NO_DECAY_SOURCES:
        base = 1.
    elif fact.construction_status == "complete" or source == "fog_complete":
        base = decay(initial, fact.last_seen_turn, .03, .40 if source in FOG_SOURCES else .50)
        if fact.direct_complete_turn is not None:
            base = max(base, decay(1., fact.direct_complete_turn, .03, .50))
    elif fact.construction_status == "pillaged":
        base = decay(initial, fact.last_seen_turn, .15, .20)
    else:
        base = decay_factor(source, turn, fact.last_seen_turn)
    science = 0.
    if fact.science_turn is not None and fact.science_turn <= turn:
        science = decay(.85 if fact.science_source in FOG_SOURCES else 1.,
                        fact.science_turn, .10, .20)
    return base, science


def weighted_modifier(fact: ObservationFact, choice_id: str, current_turn: int) -> float:
    """Return the observation delta before production time and difficulty."""
    if fact.last_seen_turn > current_turn or fact.status != "active":
        return 0.
    base, science = confidences(fact, current_turn)
    weight = fact.modifiers.get(choice_id, 0.)
    bonus = fact.science_bonus if choice_id == "writing" and fact.construction_status == "complete" else 0.
    value = (weight - bonus) * base + bonus * science
    if fact.source_type in FOG_SOURCES:
        limit = FOG_TOOLTIP_MAX_ABS_DELTA
        value = max(-limit, min(limit, value))
    return round(value, 2) if fact.slot_key else value


PER_CIV_CANDIDATE_CAP = 12.0


def district_adjustments(facts, turn):
    """Cap the net district bonus per owner and choice after decay and deduplication."""
    totals = {}
    for fact in deduplicate_facts([f for f in facts if f.last_seen_turn <= turn]):
        if not fact.fact_key.startswith("district:"):
            continue
        owner = fact.entity_id.split(":", 1)[0]
        for key in fact.modifiers:
            pair = owner, key
            totals[pair] = totals.get(pair, 0.) + weighted_modifier(fact, key, turn)
    cap = PER_CIV_CANDIDATE_CAP
    return {pair: max(-cap, min(cap, value)) for pair, value in totals.items()}


def evaluate_early_choices(
    *,
    current_turn: int,
    speed: str,
    difficulty: str,
    candidates: Sequence[ChoiceCandidate],
    observations: Sequence[ObservationFact] = (),
    allow_fog_tooltip: bool = True,
) -> List[EvaluatedChoice]:
    """Evaluate and rank G01 early-game choices using deduplicated observations."""
    if difficulty not in DIFFICULTY_MULTIPLIERS:
        raise ValueError(f"Unsupported difficulty: {difficulty}")
    if speed not in SPEED_MULTIPLIERS:
        raise ValueError(f"Unsupported speed: {speed}")

    deduped = deduplicate_facts([
        f for f in observations if f.last_seen_turn <= current_turn
        and (allow_fog_tooltip or f.source_type not in FOG_SOURCES)
    ])
    district_totals = district_adjustments(deduped, current_turn)
    results: List[EvaluatedChoice] = []

    for cand in candidates:
        if cand.category not in DIFFICULTY_MULTIPLIERS[difficulty]:
            raise ValueError(f"Unsupported candidate category: {cand.category}")

        m_diff = DIFFICULTY_MULTIPLIERS[difficulty][cand.category]
        t_eff = compute_effective_turns(
            cand.cost_std,
            speed,
            cand.yield_eff,
            boosted=cand.boosted,
            accumulated=cand.accumulated,
            is_policy_swap=cand.is_policy_swap,
        )

        feasible = cand.feasible
        delta_v = 0.0
        reasons: List[str] = [
            f"예상 소요 턴 T_eff={t_eff}, 난이도 보정 M_diff={m_diff:.2f}"
        ]

        for fact in deduped:
            if (cand.choice_id in fact.invalidates and
                    (fact.source_type not in FOG_SOURCES or fact.direct_complete_turn is not None)):
                feasible = False
                reasons.append(
                    f"공개 근거({fact.fact_key})로 실행 불가 처리(A_feas=0)"
                )
            if fact.fact_key.startswith("district:"):
                continue
            if cand.choice_id in fact.modifiers and fact.status == "active":
                r, _ = confidences(fact, current_turn)
                w_k = fact.modifiers[cand.choice_id]
                contrib = weighted_modifier(fact, cand.choice_id, current_turn)
                delta_v += contrib
                reasons.append(
                    f"{fact.fact_key}({fact.source_type}, r={r:.2f}): 기본 {w_k:+.2f}, 반영 {contrib:+.2f}"
                )

        for (owner, key), value in district_totals.items():
            if key == cand.choice_id:
                delta_v += value
                reasons.append(f"문명 {owner} 지구 합산 {value:+.2f} (상한 ±12)")

        if not feasible:
            score = 0.00
        else:
            raw = ((cand.v_base + delta_v) / t_eff) * m_diff
            score = round(raw, 2)

        results.append(
            EvaluatedChoice(
                choice_id=cand.choice_id,
                label=cand.label,
                score=score,
                t_eff=t_eff,
                v_base=cand.v_base,
                delta_v_obs=round(delta_v, 2),
                m_diff=m_diff,
                feasible=feasible,
                reasons=tuple(reasons),
            )
        )

    results.sort(key=lambda item: (-int(item.feasible), -item.score, item.choice_id))
    return results


@dataclass(frozen=True)
class PantheonResult:
    """Ranked Pantheon evaluation output for G02."""

    pantheon_id: str
    label: str
    score: float
    horizon: int
    ruleset_profile: str
    prep_cost: float
    breakdown: Mapping[str, float]
    reasons: Tuple[str, ...]


def _active_turns_in_horizon(start_turn: int, horizon: int) -> int:
    if start_turn > horizon:
        return 0
    return max(0, horizon - max(1, start_turn) + 1)


def evaluate_pantheons(
    *,
    available_pantheons: Sequence[str],
    horizon: int,
    cities: int = 1,
    speed: str = "online",
    goal: str = "domination",
    ruleset_profile: str = "vanilla",
    marsh_tiles: Sequence[Mapping[str, Any]] = (),
    fishing_boats: Sequence[Mapping[str, Any]] = (),
    districts: Sequence[Mapping[str, Any]] = (),
    planned_ancient_classical_mil_prod: float = 0.0,
    custom_weights: Optional[Mapping[str, float]] = None,
) -> List[PantheonResult]:
    """Evaluate G02 Pantheon candidates on remaining available options only.

    Strictly filters all tiles/boats/districts by owner == 'self' so rival cities
    (e.g. Scotland's Stirling) are never counted toward player yields.
    """
    validate_no_forbidden_keys(
        {
            "marsh_tiles": list(marsh_tiles),
            "fishing_boats": list(fishing_boats),
            "districts": list(districts),
        }
    )

    if horizon not in (10, 30):
        raise ValueError("horizon must be 10 or 30")
    if ruleset_profile not in ("vanilla", "dutoon_2026"):
        raise ValueError(f"Unsupported ruleset_profile: {ruleset_profile}")

    weights = dict(custom_weights or PANTHEON_GOAL_WEIGHTS[goal])
    forge_rate = 0.50 if ruleset_profile == "dutoon_2026" else 0.25

    results: List[PantheonResult] = []
    for pid in available_pantheons:
        if pid not in PANTHEON_PREP_COSTS:
            raise ValueError(f"Unsupported pantheon_id: {pid}")
        prep = PANTHEON_PREP_COSTS[pid]
        reasons: List[str] = []
        breakdown: Dict[str, float] = {}

        if pid == "fertility_rites":
            if speed not in SPEED_MULTIPLIERS or type(cities) is not int or cities < 0:
                raise ValueError("invalid fertility inputs")
            builder = 50 * SPEED_MULTIPLIERS[speed]
            growth = cities * horizon * 0.35
            breakdown.update(builder=builder, growth=round(growth, 2))
            score = round((builder + growth) * weights["production"], 2)
            reasons.append(f"건설자 {builder:.2f} + 성장 환산 {growth:.2f} ({cities}도시, {horizon}턴 가정)")
        elif pid == "god_of_the_forge":
            delta_prod = planned_ancient_classical_mil_prod * forge_rate
            breakdown["production"] = round(delta_prod, 2)
            score = round(delta_prod * weights["production"] - prep, 2)
            reasons.append(
                f"고대·고전 군사 생산계획 {planned_ancient_classical_mil_prod:.0f} * "
                f"{int(forge_rate * 100)}%({ruleset_profile}) = +{delta_prod:.2f} 생산력"
            )

        elif pid == "lady_of_the_reeds_and_marshes":
            owned = [t for t in marsh_tiles if t.get("owner") == "self"]
            excluded = len(marsh_tiles) - len(owned)
            active_turns = sum(
                _active_turns_in_horizon(int(t["workable_start_turn"]), horizon)
                for t in owned
            )
            delta_prod = active_turns * 2.0
            breakdown["production"] = round(delta_prod, 2)
            score = round(delta_prod * weights["production"] - prep, 2)
            reasons.append(
                f"내 소유 습지/오아시스/범람원 {len(owned)}타일, 누적 {active_turns}턴 * +2 = +{delta_prod:.2f} 생산력"
            )
            if excluded > 0:
                reasons.append(f"상대 소유 타일 {excluded}건 제외(owner!=self)")

        elif pid == "god_of_the_sea":
            owned = [b for b in fishing_boats if b.get("owner") == "self"]
            excluded = len(fishing_boats) - len(owned)
            active_turns = sum(
                _active_turns_in_horizon(int(b["workable_start_turn"]), horizon)
                for b in owned
            )
            delta_prod = active_turns * 1.0
            breakdown["production"] = round(delta_prod, 2)
            score = round(delta_prod * weights["production"] - prep, 2)
            reasons.append(
                f"내 소유 어선 {len(owned)}곳, 누적 {active_turns}턴 * +1 = +{delta_prod:.2f} 생산력"
            )
            if excluded > 0:
                reasons.append(f"상대 소유 어선 {excluded}건 제외(owner!=self)")

        elif pid == "divine_spark":
            owned = [d for d in districts if d.get("owner") == "self"]
            excluded = len(districts) - len(owned)
            gp_prophet = 0.0
            gp_scientist = 0.0
            gp_writer = 0.0
            for d in owned:
                dtype = d.get("district_type")
                active = _active_turns_in_horizon(int(d["active_start_turn"]), horizon)
                if dtype == "holy_site":
                    gp_prophet += active
                elif dtype == "campus" and d.get("has_library"):
                    gp_scientist += active
                elif dtype == "theater_square" and d.get("has_amphitheater"):
                    gp_writer += active
            breakdown["great_prophet"] = round(gp_prophet, 2)
            breakdown["great_scientist"] = round(gp_scientist, 2)
            breakdown["great_writer"] = round(gp_writer, 2)
            score = round(
                gp_prophet * weights["great_prophet"]
                + gp_scientist * weights["great_scientist"]
                + gp_writer * weights["great_writer"]
                - prep,
                2,
            )
            reasons.append(
                f"위인 분리 합산: 선지자 +{gp_prophet:.0f}, 과학자(도서관) +{gp_scientist:.0f}, "
                f"작가(원형극장) +{gp_writer:.0f}"
            )
            if excluded > 0:
                reasons.append(f"상대 소유 특수지구 {excluded}건 제외(owner!=self)")

        results.append(
            PantheonResult(
                pantheon_id=pid,
                label=PANTHEON_LABELS_KO[pid],
                score=score,
                horizon=horizon,
                ruleset_profile=ruleset_profile,
                prep_cost=prep,
                breakdown=breakdown,
                reasons=tuple(reasons),
            )
        )

    results.sort(key=lambda item: (-item.score, item.pantheon_id))
    return results


@dataclass(frozen=True)
class TribalVillageObservation:
    """Public observation of a Tribal Village (reward strictly unknown)."""

    village_id: str
    t_detour: float
    c_opp: float
    risk_contest: float
    source_type: str
    first_seen_turn: int
    last_seen_turn: int
    exists: bool = True
    visited: bool = False


@dataclass(frozen=True)
class ActionScore:
    """Generic ranked action score for Tribal Village and Barbarian Outpost."""

    action_id: str
    label: str
    score: float
    feasible: bool
    reasons: Tuple[str, ...]
    pending: bool = False


def evaluate_tribal_villages(
    *,
    current_turn: int,
    villages: Sequence[TribalVillageObservation],
    baseline_recon_score: float = 6.00,
    e_reward: float = 14.00,
) -> List[ActionScore]:
    """Evaluate Tribal Village detour options vs direct unexplored recon (G02).

    - Reward is strictly unknown (uses fixed experimental expectation e_reward).
    - Deduplicates by village_id (latest last_seen_turn wins).
    - Excludes immediately (score=0.00, feasible=False) if visited or no longer exists.
    """
    deduped: Dict[str, TribalVillageObservation] = {}
    for v in villages:
        if v.village_id not in deduped or v.last_seen_turn >= deduped[v.village_id].last_seen_turn:
            deduped[v.village_id] = v

    actions: List[ActionScore] = [
        ActionScore(
            action_id="direct_recon",
            label="미탐험 방향 직진 정찰",
            score=round(baseline_recon_score, 2),
            feasible=True,
            reasons=(f"기준선 점수 {baseline_recon_score:.2f} (가정)",),
        )
    ]

    for v in deduped.values():
        if v.visited or not v.exists:
            actions.append(
                ActionScore(
                    action_id=v.village_id,
                    label=f"부족 마을 방문({v.village_id})",
                    score=0.00,
                    feasible=False,
                    reasons=("방문 완료 또는 타일 소멸 확인으로 즉시 제외(A_feas=0)",),
                )
            )
            continue

        r = decay_factor(v.source_type, current_turn, v.last_seen_turn)
        denom = v.t_detour + v.c_opp
        if denom <= 0:
            raise ValueError("t_detour + c_opp must be positive")
        score = round(((e_reward * r) - v.risk_contest) / denom, 2)
        actions.append(
            ActionScore(
                action_id=v.village_id,
                label=f"부족 마을 방문({v.village_id})",
                score=score,
                feasible=True,
                reasons=(
                    f"보상 미상 기댓값 {e_reward:.2f}*r({r:.2f}) - 경쟁위험 {v.risk_contest:.2f}",
                    f"우회 {v.t_detour:.1f}턴 + 기회비용 {v.c_opp:.1f}턴 = {denom:.1f}",
                ),
            )
        )

    actions.sort(key=lambda item: (-int(item.feasible), -item.score, item.action_id))
    return actions


@dataclass(frozen=True)
class BarbarianOutpostObservation:
    """Public observation of an actually spotted Barbarian Outpost."""

    outpost_id: str
    dist_city: Optional[int]
    dist_civilian: Optional[int]
    scout_alerted: bool
    combat_units_seen: Optional[int]
    t_resp: int
    source_type: str
    first_seen_turn: int
    last_seen_turn: int
    military_tradition_boosted: bool = False
    exists: bool = True
    cleared: bool = False
    last_source: str = "direct_vision"


def evaluate_barbarian_outposts(
    *,
    current_turn: int,
    difficulty: str,
    outposts: Sequence[BarbarianOutpostObservation],
    calibration: str = "G02",
    barbarian_units_seen_without_outpost: int = 0,
    baseline_recon_score: float = 6.00,
    baseline_settler_score: float = 5.50,
) -> List[ActionScore]:
    """Rank outpost responses using the G02 baseline or G07/G09/G10 threat calibration.

    Strictly prohibits inferring an outpost from barbarian unit sightings alone.
    """
    if difficulty not in DIFFICULTY_MULTIPLIERS:
        raise ValueError(f"Unsupported difficulty: {difficulty}")
    m_diff = DIFFICULTY_MULTIPLIERS[difficulty]["military"]

    deduped: Dict[str, BarbarianOutpostObservation] = {}
    priority = {"direct_vision": 3, "fog_camp": 2, "stale_memory": 1}

    def order(o):
        return o.last_seen_turn, priority.get(o.source_type, 0)

    for o in outposts:
        if o.last_seen_turn > current_turn:
            continue
        previous = deduped.get(o.outpost_id)
        if previous is None or order(o) >= order(previous):
            deduped[o.outpost_id] = o

    actions: List[ActionScore] = [
        ActionScore(
            action_id="direct_recon",
            label="미탐험 방향 직진 정찰",
            score=round(baseline_recon_score, 2),
            feasible=True,
            reasons=(f"기준선 점수 {baseline_recon_score:.2f} (가정)",),
        ),
        ActionScore(
            action_id="settler_expand",
            label="개척자 단독 확장",
            score=round(baseline_settler_score, 2),
            feasible=True,
            reasons=(f"기준선 점수 {baseline_settler_score:.2f} (가정)",),
        ),
    ]

    if not deduped:
        note = (
            f"야만인 유닛 {barbarian_units_seen_without_outpost}기 관측되었으나 "
            "주둔지 미발견 — 위치 추정 가산 금지(A_feas=0)"
            if barbarian_units_seen_without_outpost > 0
            else "관측된 야만인 주둔지 없음(A_feas=0)"
        )
        actions.append(
            ActionScore(
                action_id="outpost_none",
                label="야만인 주둔지 대응",
                score=0.00,
                feasible=False,
                reasons=(note,),
            )
        )
    else:
        for o in deduped.values():
            fog = o.source_type == "fog_camp" or (
                o.source_type == "stale_memory" and o.last_source == "fog_camp")
            if o.source_type == "direct_vision" and (o.cleared or not o.exists):
                actions.append(
                    ActionScore(
                        action_id=o.outpost_id,
                        label=f"야만인 주둔지 대응({o.outpost_id})",
                        score=0.00,
                        feasible=False,
                        reasons=("주둔지 제거·소멸 확인으로 즉시 제외(A_feas=0)",),
                    )
                )
                continue

            v_clear = 8.0 if o.military_tradition_boosted else 14.0
            if o.dist_city is None:
                w_city = 0.0
            elif calibration in ("G09", "G10"):
                # Experimental fit to G09 examples. Interpolate distance 5, clamp endpoints.
                w_city = (12.67, 8., 6.5, 5., 3.5, 2.)[max(3, min(8, math.ceil(o.dist_city))) - 3]
            elif o.dist_city <= 5:
                w_city = 10.0
            elif o.dist_city <= 8:
                w_city = 5.0
            else:
                w_city = 2.0

            if o.dist_civilian is None:
                w_civ = 0.0
            elif o.dist_civilian <= 4:
                w_civ = 12.0
            elif o.dist_civilian <= 6:
                w_civ = 6.0
            else:
                w_civ = 0.0

            w_act = (10.0 if o.scout_alerted else 0.0) + (
                6.0 if (o.combat_units_seen or 0) >= 2 else 0.0
            )
            r = max(.20, (.85 if fog else 1.) - .10 * (current_turn - o.last_seen_turn))
            t_resp = max(1, o.t_resp)
            # Scout's point format has no unit count. Preserve the G09 distance
            # calibration on these records without inventing a garrison.
            if calibration == "G10" and o.dist_city is not None and o.combat_units_seen is not None:
                d = o.dist_city
                city = max(0., 12. - 1.5 * d)
                civilian = 0. if o.dist_civilian is None else max(0., 10. - 2. * o.dist_civilian)
                activity = (4. if o.scout_alerted else 0.) + 2. * min(4, max(0, o.combat_units_seen))
                value = city + min(12., civilian + activity)
                t_resp = min(t_resp, max(2, math.ceil(d)))
                detail = f"위협 {value:.2f}"
            elif calibration in ("G07", "G09", "G10") or fog:
                # G07 compares threat alone. Bound the combined extra pressure at eight.
                value = w_city + min(8., w_civ + w_act)
                detail = f"위협 {value:.2f}" if o.dist_city is not None else "도시 거리 미확인"
            else:
                value = v_clear + w_city + w_civ + w_act
                detail = f"가치 합 {value:.2f}"
            score = round(value * r * m_diff / t_resp, 2)
            if fog:
                score = min(8.50, score)
            if o.dist_city is None:
                score = 0.

            source = {"direct_vision": "직접 시야", "fog_camp": "안개 툴팁",
                      "stale_memory": "이전 관측"}.get(o.source_type, o.source_type)
            actions.append(
                ActionScore(
                    action_id=o.outpost_id,
                    label=f"야만인 주둔지 대응({o.outpost_id})",
                    score=score,
                    feasible=True,
                    pending=o.dist_city is None,
                    reasons=(
                        f"{source} · {detail} · 신뢰도 {r:.2f}",
                        f"대응 {t_resp}턴, 난이도 보정 M_diff={m_diff:.2f}",
                    ),
                )
            )

    actions.sort(key=lambda item: (-int(item.feasible), -item.score, item.action_id))
    return actions