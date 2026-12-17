"""C03/C04-to-Evaluator Adapter (G04/G05) for vic666idle.

Converts C03/C04 live observation snapshots (including VIC666C03 events:
`tip`, `point`, `work`, `pantheon`, `pantheon_chosen`) into evaluator.py
inputs so ChatGPT (T04/T05) can plug live DB/log records directly into the
G01/G02 scoring engine without rewriting evaluation logic.
"""

from __future__ import annotations

import math
import g08
from site_tracker import SiteObservationTracker, canonical, FOG, LABELS
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from evaluator import (
    ActionScore,
    BarbarianOutpostObservation,
    ChoiceCandidate,
    EvaluatedChoice,
    ObservationFact,
    deduplicate_facts,
    district_adjustments,
    PantheonResult,
    TribalVillageObservation,
    evaluate_barbarian_outposts,
    evaluate_early_choices,
    evaluate_pantheons,
    evaluate_tribal_villages,
    validate_no_forbidden_keys,
)

# Maps C04 Lua belief names (Korean/English) to evaluator.py pantheon IDs.
PANTHEON_NAME_TO_ID: Dict[str, str] = {
    "다산 제의": "fertility_rites",
    "Fertility Rites": "fertility_rites",
    "BELIEF_FERTILITY_RITES": "fertility_rites",
    "fertility_rites": "fertility_rites",
    "대장간의 신": "god_of_the_forge",
    "God of the Forge": "god_of_the_forge",
    "god_of_the_forge": "god_of_the_forge",
    "갈대와 습지의 여인": "lady_of_the_reeds_and_marshes",
    "Lady of the Reeds and Marshes": "lady_of_the_reeds_and_marshes",
    "lady_of_the_reeds_and_marshes": "lady_of_the_reeds_and_marshes",
    "신성의 반짝임": "divine_spark",
    "Divine Spark": "divine_spark",
    "divine_spark": "divine_spark",
    "바다의 신": "god_of_the_sea",
    "God of the Sea": "god_of_the_sea",
    "god_of_the_sea": "god_of_the_sea",
}

@dataclass(frozen=True)
class C03ReplayReport:
    """Structured recommendation output for a single C03/C04 observation snapshot."""

    turn: int
    visible_tiles: int
    explored_tiles: int
    early_choices: Tuple[EvaluatedChoice, ...]
    village_actions: Tuple[ActionScore, ...]
    outpost_actions: Tuple[ActionScore, ...]
    pantheon_results: Tuple[PantheonResult, ...]
    uncertainties: Tuple[str, ...]
    chosen_pantheon: Optional[Tuple[int, str]] = None
    pantheon_why: Optional[str] = None
    tip_diagnostics: Tuple[str, ...] = ()
    observations: Tuple[ObservationFact, ...] = ()
    site_diagnostics: Tuple[str, ...] = ()


def _iter_c03_events(snapshot: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """Collect both `c03_events` and `events` lists in chronological order."""
    merged: List[Mapping[str, Any]] = []
    for key in ("events", "c03_events"):
        items = snapshot.get(key)
        if isinstance(items, Sequence) and not isinstance(items, (str, bytes)):
            merged.extend(items)
    turn = snapshot["turn"]
    return sorted((ev for ev in merged if ev.get("turn", turn) <= turn),
                  key=lambda ev: ev.get("turn", turn))


def _snapshot_tracker(snapshot, allow_fog):
    """Replay standalone G04–G06.1 snapshots using the same resolver as the live collector."""
    tracker = SiteObservationTracker(own_id=snapshot.get("own_id"))
    turn = snapshot["turn"]
    met = {str(c["civ_id"]) for c in snapshot.get("contacts", ()) if c.get("official_met")}
    met.update(map(str, snapshot.get("met_minors", ())))
    sites, pending = [], []
    for site in snapshot.get("sites", ()):
        last = site.get("last_seen_turn", turn)
        if last > turn:
            continue
        name, owner, pos = site["district"], site["owner"], tuple(site["coord"])
        state = site.get("status", "under_construction")
        if state == "completed":
            state = "complete"
        source = site.get("source_type", "direct_vision")
        kind = site.get("kind", "wonder" if canonical(name) == "PYRAMIDS" else "district")
        if source in FOG and (not allow_fog or str(owner) not in met):
            continue
        if source == "direct_vision" and last == turn:
            sites.append([owner, *pos, kind, name, state == "complete"])
            tracker.visible.add(pos)
        if tracker.observe(last, owner, pos, name, kind, state, source, site.get("work_science")):
            rec = tracker.records[(*pos, kind, canonical(name))]
            rec.first_seen_turn = min(rec.first_seen_turn, site.get("first_seen_turn", last))
    for ev in _iter_c03_events(snapshot):
        work = ev.get("work")
        if not work:
            continue
        observed = ev.get("turn", turn)
        if isinstance(work, Mapping):
            observed = ev.get("turn", work.get("observed_turn", turn))
            name = work.get("district")
            pos = work.get("coord", ev.get("coord"))
            status = work.get("status", work.get("source_type", "site"))
            if "owner" in work and pos:
                work = [work["owner"], *pos, name, work.get("science"), status]
            elif status == "site":
                work = [name, work.get("science"), status]
            else:
                continue
        else:
            pos = ev.get("coord")
        if not isinstance(work, (list, tuple)) or type(observed) is not int or not 0 <= observed <= turn:
            continue
        if len(work) in (2, 3) and (len(work) == 2 or work[2] == "site"):
            matched = [s for s in sites if not s[5] and canonical(s[4]) == canonical(work[0])
                       and (pos is None or tuple(s[1:3]) == tuple(pos))]
            if len(matched) != 1:
                continue
            work = [*matched[0][:3], work[0], work[1], "site"]
        if len(work) != 6 or (work[5] not in FOG and observed != turn):
            continue
        if work[4] is not None and (type(work[4]) not in (int, float) or not math.isfinite(work[4])):
            continue
        pending.append((observed, work))
    for observed, work in sorted(pending, key=lambda row: row[0]):
        tracker.ingest_c06_work(observed, work, met, sites, allow_fog)
    for notice in snapshot.get("wonder_notices", ()):
        if 0 <= notice["turn"] <= turn:
            tracker.public_wonder(notice["turn"], notice["name"])
    return tracker


def adapt_c03_sites_to_facts(
    snapshot: Mapping[str, Any], *, allow_fog_tooltip=True, tracker=None, site_lines=None,
) -> Tuple[List[ObservationFact], List[str], List[str]]:
    """Convert C03/C04 foreign sites, diplomacy, and `work` events into G01 ObservationFacts."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    facts: List[ObservationFact] = []
    uncertainties: List[str] = []

    tip_diagnostics = []
    for event in _iter_c03_events(snapshot):
        tip = event.get("tip")
        if isinstance(tip, (tuple, list)) and len(tip) >= 3:
            detail = f" ({tip[3]})" if len(tip) >= 4 and tip[3] else ""
            tip_diagnostics.append(f"tip({tip[0]},{tip[1]}): {tip[2]}{detail}")

    modifiers = g08.pressure(snapshot.get("barbarian_battles", ()), turn)
    if modifiers:
        facts.append(ObservationFact("self", "barbarian_pressure", "direct_vision", turn, turn,
                                    modifiers=modifiers))
        if site_lines is not None:
            site_lines.append("야만인 방어 보정 · 규율 +{discipline:.2f} · 투석병사 +{slinger:.2f}"
                              .format(**modifiers) + f" · 궁수 +{modifiers.get('archer', 0.):.2f}")

    friends = set(map(str, snapshot.get("declared_friends", ())))
    for contact in snapshot.get("contacts", ()):
        civ_id = str(contact["civ_id"])
        if contact.get("owner_kind") == "free_city":
            continue
        if contact.get("official_met"):
            if contact.get("declared_friendship") is True:
                friends.add(civ_id)
            facts.append(
                ObservationFact(
                    entity_id=civ_id,
                    fact_key="official_contact",
                    source_type="public_notice",
                    first_seen_turn=int(contact.get("first_seen_turn", turn)),
                    last_seen_turn=int(contact.get("last_seen_turn", turn)),
                    modifiers={"slinger": 8.0, "scout_1": -4.0, "writing": 2.0},
                )
            )
        else:
            uncertainties.append(
                f"{civ_id} 영토 관측됨(공식 조우 전 - 외교·유레카 보정 미적용)"
            )

    tracker = tracker or _snapshot_tracker(snapshot, allow_fog_tooltip)
    observations, warnings, fog, other = tracker.evaluate(turn, allow_fog_tooltip)
    facts.extend(observations)
    if friends:
        facts = [g08.apply_friendship_adjustment(f, friends) for f in facts]
    uncertainties.extend(warnings)
    tip_diagnostics.extend(fog)
    if site_lines is not None:
        site_lines.extend(("친선 적용 전 · " if friends else "") + line for line in fog + other)
        for (owner, choice), delta in district_adjustments(facts, turn).items():
            if owner in friends:
                site_lines.append(f"친선 적용 후 문명 {owner} · {LABELS.get(choice, choice)} {delta:+.2f}")
    return deduplicate_facts(facts), uncertainties, tip_diagnostics


def _parse_c04_point_events(
    snapshot: Mapping[str, Any],
) -> Dict[Tuple[str, Tuple[int, int]], Tuple[str, int, str]]:
    """Extract latest C04 `point` state per (kind, coord): (action, turn, detail)."""
    turn_default = int(snapshot["turn"])
    latest: Dict[Tuple[str, Tuple[int, int]], Tuple[str, int, str]] = {}

    for ev in _iter_c03_events(snapshot):
        if "point" in ev and isinstance(ev["point"], (list, tuple)) and len(ev["point"]) >= 4:
            pt = ev["point"]
            action = str(pt[0])  # seen | out | back | gone
            kind = str(pt[1])    # hut | camp
            coord = (int(pt[2]), int(pt[3]))
            detail = str(pt[4]) if len(pt) >= 5 and pt[4] is not None else ""
            ev_turn = int(ev.get("turn", turn_default))
            latest[(kind, coord)] = (action, ev_turn, detail)
        elif ev.get("kind") == "gone/hut" and "coord" in ev:
            coord = (int(ev["coord"][0]), int(ev["coord"][1]))
            ev_turn = int(ev.get("turn", turn_default))
            latest[("hut", coord)] = ("gone", ev_turn, "legacy")

    return latest


def adapt_c03_villages(
    snapshot: Mapping[str, Any],
) -> Tuple[List[TribalVillageObservation], List[str]]:
    """Convert C03/C04 tribal village records & `point` events into G02 inputs.

    - `point` `out`: keeps memory as `stale_memory` (confidence decay, not gone).
    - `point` `back` / `seen`: `direct_vision` at event turn.
    - `point` `gone` (`in_sight` or `on_return`): `exists=False` (excluded immediately).
    """
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    point_states = _parse_c04_point_events(snapshot)
    observations: List[TribalVillageObservation] = []
    uncertainties: List[str] = []
    seen_coords: set[Tuple[int, int]] = set()

    for v in snapshot.get("villages", ()):
        coord = (int(v["coord"][0]), int(v["coord"][1]))
        seen_coords.add(coord)
        vid = f"hut_{coord[0]}_{coord[1]}"
        dist = float(v["distance"])
        src = str(v.get("source_type", "direct_vision"))
        first_t = int(v.get("first_seen_turn", turn))
        last_t = int(v.get("last_seen_turn", turn))
        visited = bool(v.get("visited", False))
        exists = bool(v.get("exists", True))

        pt_state = point_states.get(("hut", coord))
        if pt_state is not None:
            action, ev_turn, detail = pt_state
            if action == "gone":
                exists = False
                last_t = ev_turn
            elif action == "out":
                src = "stale_memory"
            elif action in ("seen", "back"):
                src = "direct_vision"
                last_t = max(last_t, ev_turn)

        if not visited and exists and src == "stale_memory":
            uncertainties.append(
                f"부족 마을 {coord} 시야 이탈(gone/hut 미확정 - 방문/소멸 여부 미상)"
            )

        observations.append(
            TribalVillageObservation(
                village_id=vid,
                t_detour=max(1.0, dist),
                c_opp=round(0.5 * max(1.0, dist), 2),
                risk_contest=float(v.get("risk_contest", 0.5 if dist <= 1 else 1.5)),
                source_type=src,
                first_seen_turn=first_t,
                last_seen_turn=last_t,
                exists=exists,
                visited=visited,
            )
        )

    # Also materialize any hut `point` events that aren't in snapshot["villages"] yet.
    for (kind, coord), (action, ev_turn, _detail) in point_states.items():
        if kind != "hut" or coord in seen_coords:
            continue
        vid = f"hut_{coord[0]}_{coord[1]}"
        exists = action != "gone"
        src = "stale_memory" if action == "out" else "direct_vision"
        if exists and src == "stale_memory":
            uncertainties.append(
                f"부족 마을 {coord} 시야 이탈(gone/hut 미확정 - 방문/소멸 여부 미상)"
            )
        observations.append(
            TribalVillageObservation(
                village_id=vid,
                t_detour=1.0,
                c_opp=0.5,
                risk_contest=0.5,
                source_type=src,
                first_seen_turn=ev_turn,
                last_seen_turn=ev_turn,
                exists=exists,
                visited=False,
            )
        )

    return observations, uncertainties


def remember_camp(memory, turn, point, distance=None):
    """Keep the last positive observation, including its source, per coordinate."""
    action, kind, x, y = point[:4]
    if kind != "camp":
        return
    fog = point[4:5] == ["fog_tooltip"]
    old = memory.get((x, y), {})
    last = old.get("last_seen_turn", -1)
    if turn < last or action == "out":
        return
    if fog and (action == "gone" or (turn == last and old.get("source_type") == "direct_vision")):
        return
    if action not in ("seen", "back", "gone"):
        return
    memory[x, y] = dict(old, coord=(x, y), first_seen_turn=old.get("first_seen_turn", turn),
                        last_seen_turn=turn, source_type="fog_camp" if fog else "direct_vision",
                        dist_city=distance if distance is not None else old.get("dist_city"),
                        cleared=action == "gone", exists=action != "gone")


def adapt_c03_outposts(snapshot, *, allow_fog_tooltip=True):
    """Merge direct samples with known camp observations, never inferred unit positions."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    memory = {}
    priority = {"direct_vision": 3, "fog_camp": 2, "stale_memory": 1}
    for item in snapshot.get("outposts", ()):
        coord = tuple(item["coord"])
        src = item.get("source_type", "direct_vision")
        seen = item.get("last_seen_turn", turn)
        if seen > turn or (not allow_fog_tooltip and src == "fog_camp"):
            continue
        prev = memory.get(coord)
        if prev and (seen, priority.get(src, 0)) < (prev["last_seen_turn"], priority.get(prev["source_type"], 0)):
            continue
        memory[coord] = dict(item, last_seen_turn=seen, source_type=src)
    for ev in _iter_c03_events(snapshot):
        point = ev.get("point")
        if isinstance(point, (list, tuple)) and len(point) >= 4 and point[1] == "camp":
            if not allow_fog_tooltip and list(point[4:5]) == ["fog_tooltip"]:
                continue
            remember_camp(memory, ev.get("turn", turn), list(point))

    result = []
    for (x, y), item in memory.items():
        source = item["source_type"]
        last = item["last_seen_turn"]
        cleared = item.get("cleared", False) or not item.get("exists", True)
        stale = last < turn and not cleared
        distance = item.get("dist_city")
        # Partial coordinates can shorten an observed distance, never fill a missing one.
        complete = snapshot.get("self_cities", ())
        coords = complete or snapshot.get("known_cities", ())
        distances = [distance] if distance is not None and distance >= 0 else []
        if complete or distances:
            for city in coords:
                if isinstance(city, dict):
                    if city["founded_turn"] > turn:
                        continue
                    city = city["coord"]
                distances.append(g08.hex_distance((x, y), city, snapshot.get("map_width")))
        distance = min(distances, default=None)
        result.append(BarbarianOutpostObservation(
            outpost_id=f"camp_{x}_{y}", dist_city=distance,
            dist_civilian=item.get("dist_civilian"), scout_alerted=item.get("scout_alerted", False),
            combat_units_seen=item.get("combat_units_seen"),
            t_resp=item.get("t_resp", 4 if snapshot.get("g10") or snapshot.get("g09") else 5),
            source_type="stale_memory" if stale else source,
            last_source=item.get("last_source", source), last_seen_turn=last,
            first_seen_turn=item.get("first_seen_turn", last), cleared=cleared, exists=not cleared))
    return result, int(snapshot.get("barbarian_units_seen_without_outpost", 0))


def _parse_c04_pantheon_events(
    snapshot: Mapping[str, Any],
) -> Tuple[Optional[List[str]], Optional[str], Optional[Tuple[int, str]]]:
    """Parse C04 `pantheon`, `why`, and `pantheon_chosen` events."""
    available_from_events: Optional[List[str]] = None
    why_reason: Optional[str] = None
    chosen: Optional[Tuple[int, str]] = None

    for ev in _iter_c03_events(snapshot):
        if "pantheon" in ev:
            p_val = ev["pantheon"]
            if p_val is None:
                available_from_events = []
                why_reason = str(ev.get("why", "unknown"))
            elif isinstance(p_val, (list, tuple)):
                mapped: List[str] = []
                for entry in p_val:
                    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        name = str(entry[1])
                        pid = PANTHEON_NAME_TO_ID.get(name)
                        if pid is not None and pid not in mapped:
                            mapped.append(pid)
                    elif isinstance(entry, str):
                        pid = PANTHEON_NAME_TO_ID.get(entry)
                        if pid is not None and pid not in mapped:
                            mapped.append(pid)
                available_from_events = mapped
                why_reason = None

        if "pantheon_chosen" in ev and isinstance(ev["pantheon_chosen"], (list, tuple)):
            pc = ev["pantheon_chosen"]
            if len(pc) >= 2:
                chosen = (int(pc[0]), str(pc[1]))

    return available_from_events, why_reason, chosen


def evaluate_c03_snapshot(
    snapshot: Mapping[str, Any],
    *,
    allow_fog_tooltip: bool = True,
    tracker=None,
    speed: str = "online",
    difficulty: str = "emperor",
    goal: str = "domination",
    ruleset_profile: str = "vanilla",
    candidates: Sequence[ChoiceCandidate] = (),
) -> C03ReplayReport:
    """Run full G01 + G02 evaluation on a single C03/C04 observation snapshot."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])

    site_lines = []
    facts, site_uncertainties, tip_diagnostics = adapt_c03_sites_to_facts(
        snapshot, allow_fog_tooltip=allow_fog_tooltip, tracker=tracker, site_lines=site_lines)
    villages, village_uncertainties = adapt_c03_villages(snapshot)
    outposts, loose_units = adapt_c03_outposts(snapshot, allow_fog_tooltip=allow_fog_tooltip)
    uncertainties = list(site_uncertainties) + list(village_uncertainties)

    if snapshot.get("disaster_yields_unknown") or snapshot.get("disaster_fertilized_tiles_unverified"):
        note = "재해 후 산출 변화량 미확인 · 실제 산출 확인 전 점수 유지"
        uncertainties.append(note)
        site_lines.append(note)
    bonuses = {}
    if snapshot.get("oligarchy_active"):
        site_lines.append("과두제 · 전사·창병·검사 기본 가치 +15% (시험)")
        bonuses.update({c.choice_id: round(c.v_base * .15, 2) for c in candidates
                        if c.choice_id in ("warrior", "spearman", "swordsman")})
    if snapshot.get("agoge_active"):
        site_lines.append("아고게 · 전사·창병·검사·투석병사·궁수 생산력 ×1.5")
    if snapshot.get("suzerain_mohenjo") and (snapshot.get("settler_number") or 0) >= 3:
        bonuses["settler"] = 4.
        site_lines.append("모헨조다로 종주국 · 세 번째 이후 개척자 가치 +4 (시험)")
    if snapshot.get("iron_discovered"):
        bonuses["iron_working"] = 5.
        site_lines.append("철 발견 · 철제 기술 가치 +5 (시험)")
    if bonuses:
        facts.append(ObservationFact("self", "G09", "direct_vision", turn, turn, modifiers=bonuses))

    early = (
        tuple(
            evaluate_early_choices(
                current_turn=turn,
                speed=speed,
                difficulty=difficulty,
                candidates=[g08.adjust_candidate(c, snapshot) for c in candidates],
                observations=facts,
            )
        )
        if candidates
        else ()
    )

    village_actions = tuple(
        evaluate_tribal_villages(current_turn=turn, villages=villages)
    )
    outpost_actions = tuple(
        evaluate_barbarian_outposts(
            current_turn=turn,
            difficulty=difficulty,
            outposts=outposts, calibration="G10" if snapshot.get("g10") else "G09" if snapshot.get("g09") else "G07",
            barbarian_units_seen_without_outpost=loose_units,
        )
    )

    ev_available, ev_why, chosen_pantheon = _parse_c04_pantheon_events(snapshot)
    pantheon_info = snapshot.get("pantheon")
    pantheon_results: Tuple[PantheonResult, ...] = ()

    if ev_available is not None:
        if len(ev_available) > 0:
            ctx = pantheon_info if isinstance(pantheon_info, Mapping) else {}
            pantheon_results = tuple(
                evaluate_pantheons(
                    available_pantheons=ev_available, speed=speed, cities=ctx.get("cities", 1),
                    horizon=int(ctx.get("horizon", 30)),
                    goal=goal,
                    ruleset_profile=ruleset_profile,
                    marsh_tiles=ctx.get("marsh_tiles", ()),
                    fishing_boats=ctx.get("fishing_boats", ()),
                    districts=ctx.get("districts", ()),
                    planned_ancient_classical_mil_prod=float(
                        ctx.get("planned_mil_prod", 0.0)
                    ),
                )
            )
        else:
            uncertainties.append(
                f"종교관 후보 목록 해제(pantheon=null, why={ev_why or 'unknown'})"
            )
    elif pantheon_info is None:
        uncertainties.append("종교관 선택 화면 비활성 또는 선택 완료 후 해제(pantheon=null)")
    else:
        available = list(pantheon_info.get("available", ()))
        if available:
            pantheon_results = tuple(
                evaluate_pantheons(
                    available_pantheons=available, speed=speed, cities=pantheon_info.get("cities", 1),
                    horizon=int(pantheon_info.get("horizon", 30)),
                    goal=goal,
                    ruleset_profile=ruleset_profile,
                    marsh_tiles=pantheon_info.get("marsh_tiles", ()),
                    fishing_boats=pantheon_info.get("fishing_boats", ()),
                    districts=pantheon_info.get("districts", ()),
                    planned_ancient_classical_mil_prod=float(
                        pantheon_info.get("planned_mil_prod", 0.0)
                    ),
                )
            )

    if chosen_pantheon is not None:
        uncertainties.append(f"종교관 선택 확정: {chosen_pantheon[1]}")

    for (owner, choice), delta in district_adjustments(facts, turn).items():
        if sum(f.entity_id.startswith(owner + ":") and f.fact_key.startswith("district:")
               for f in facts) > 1:
            label = LABELS.get(choice, choice)
            site_lines.append(f"문명 {owner} 지구 합산 · {label} {delta:+.2f}")
    for action in outpost_actions:
        if action.action_id.startswith("camp_"):
            score = "점수 보류" if action.pending else f"대응 점수 {action.score:.2f}"
            site_lines.append(f"{action.label} · {action.reasons[0]} · {score}")
    for result in pantheon_results:
        if result.pantheon_id == "fertility_rites":
            site_lines.append(f"다산 제의 추정 {result.score:.2f} · {speed} · {result.reasons[0]}")
    return C03ReplayReport(
        turn=turn,
        visible_tiles=int(snapshot.get("visible_tiles", 0)),
        explored_tiles=int(snapshot.get("explored_tiles", 0)),
        early_choices=early,
        village_actions=village_actions,
        outpost_actions=outpost_actions,
        pantheon_results=pantheon_results,
        uncertainties=tuple(uncertainties),
        chosen_pantheon=chosen_pantheon,
        pantheon_why=ev_why,
        tip_diagnostics=tuple(tip_diagnostics),
        observations=tuple(facts),
        site_diagnostics=tuple(site_lines),
    )