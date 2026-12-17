"""C03/C04-to-Evaluator Adapter (G04/G05) for vic666idle.

Converts C03/C04 live observation snapshots (including VIC666C03 events:
`tip`, `point`, `work`, `pantheon`, `pantheon_chosen`) into evaluator.py
inputs so ChatGPT (T04/T05) can plug live DB/log records directly into the
G01/G02 scoring engine without rewriting evaluation logic.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from evaluator import (
    ActionScore,
    BarbarianOutpostObservation,
    ChoiceCandidate,
    EvaluatedChoice,
    ObservationFact,
    decay_factor,
    deduplicate_facts,
    weighted_modifier,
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

DISTRICT_KO_TO_KEY: Dict[str, str] = {
    "캠퍼스": "CAMPUS",
    "CAMPUS": "CAMPUS",
    "주둔지": "ENCAMPMENT",
    "ENCAMPMENT": "ENCAMPMENT",
    "성지": "HOLY_SITE",
    "HOLY_SITE": "HOLY_SITE",
    "극장가": "THEATER_SQUARE",
    "THEATER_SQUARE": "THEATER_SQUARE",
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


def _iter_c03_events(snapshot: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """Collect both `c03_events` and `events` lists in chronological order."""
    merged: List[Mapping[str, Any]] = []
    for key in ("events", "c03_events"):
        items = snapshot.get(key)
        if isinstance(items, Sequence) and not isinstance(items, (str, bytes)):
            merged.extend(items)
    return merged


def district_key_for(name):
    return DISTRICT_KO_TO_KEY.get(name, name.upper())


def _extract_work_updates(snapshot, allow_fog_tooltip=True):
    """Separate current site yields from time-stamped C06 observations."""
    turn = snapshot["turn"]
    met = {str(c["civ_id"]) for c in snapshot.get("contacts", ()) if c.get("official_met")}
    met.update(map(str, snapshot.get("met_minors", ())))
    fog = {}
    coord_science: Dict[Tuple[int, int], float] = {}
    district_science: Dict[str, float] = {}
    tip_diagnostics: List[str] = []

    for ev in _iter_c03_events(snapshot):
        if "tip" in ev and isinstance(ev["tip"], (list, tuple)) and len(ev["tip"]) >= 3:
            tip = ev["tip"]
            detail = f" ({tip[3]})" if len(tip) >= 4 and tip[3] else ""
            tip_diagnostics.append(f"tip({tip[0]},{tip[1]}): {tip[2]}{detail}")

        if "work" not in ev or ev["work"] is None:
            continue
        work_val = ev["work"]
        if isinstance(work_val, (list, tuple)) and len(work_val) == 6:
            owner, x, y, name, science, status = work_val
            work_val = dict(owner=owner, coord=[x, y], district=name, science=science,
                            status=status)
        if isinstance(work_val, Mapping):
            status = work_val.get("source_type", work_val.get("status"))
            observed = ev.get("turn", work_val.get("observed_turn", turn))
            if type(observed) is not int or not 0 <= observed <= turn:
                continue
            if status == "fog_tooltip":
                owner = work_val.get("owner")
                coord = work_val.get("coord")
                name = work_val.get("district")
                science = work_val.get("science")
                if (not allow_fog_tooltip or str(owner) not in met or str(owner) == "self"
                        or owner is None or isinstance(owner, bool)
                        or not isinstance(coord, (tuple, list)) or len(coord) != 2
                        or not all(type(n) is int and n >= 0 for n in coord)
                        or not isinstance(name, str) or not name
                        or (science is not None and (type(science) not in (float, int)
                                                    or not math.isfinite(science)))):
                    continue
                pos = tuple(coord)
                old = fog.get(pos)
                if old and old["last_seen_turn"] > observed:
                    continue
                first = work_val.get("first_seen_turn", observed)
                if old and old["owner"] == owner and old["district"] == name:
                    first = min(first, old["first_seen_turn"])
                fog[pos] = dict(owner=owner, coord=pos, district=name,
                                source_type="fog_tooltip", work_science=science,
                                first_seen_turn=first, last_seen_turn=observed)
                continue
            if observed != turn or status not in (None, "site"):
                continue
            if status == "site" and "owner" in work_val and not any(
                str(site.get("owner")) == str(work_val["owner"])
                and tuple(site["coord"]) == tuple(work_val["coord"])
                and district_key_for(site["district"]) == district_key_for(work_val["district"])
                and site.get("status", "under_construction") == "under_construction"
                and site.get("source_type", "direct_vision") == "direct_vision"
                for site in snapshot.get("sites", ())
            ):
                continue
        sci: Optional[float] = None
        district_key = ""
        coord: Optional[Tuple[int, int]] = None

        if isinstance(work_val, (list, tuple)) and len(work_val) >= 2:
            if (ev.get("turn", turn) != turn or work_val[1] is None
                    or (len(work_val) >= 3 and work_val[2] != "site")):
                continue
            raw_dist = str(work_val[0])
            district_key = district_key_for(raw_dist)
            sci = float(work_val[1])
            if "coord" in ev and isinstance(ev["coord"], (list, tuple)) and len(ev["coord"]) == 2:
                coord = (int(ev["coord"][0]), int(ev["coord"][1]))
        elif isinstance(work_val, Mapping):
            raw_dist = str(work_val.get("district", ""))
            district_key = district_key_for(raw_dist)
            if work_val.get("science") is not None:
                sci = float(work_val["science"])
            raw_coord = work_val.get("coord") or ev.get("coord")
            if isinstance(raw_coord, (list, tuple)) and len(raw_coord) == 2:
                coord = (int(raw_coord[0]), int(raw_coord[1]))

        if sci is not None:
            if coord is not None:
                coord_science[coord] = sci
            elif district_key:
                district_science[district_key] = sci

    return coord_science, district_science, tip_diagnostics, fog


def adapt_c03_sites_to_facts(
    snapshot: Mapping[str, Any], *, allow_fog_tooltip=True,
) -> Tuple[List[ObservationFact], List[str], List[str]]:
    """Convert C03/C04 foreign sites, diplomacy, and `work` events into G01 ObservationFacts."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    facts: List[ObservationFact] = []
    uncertainties: List[str] = []

    coord_science, district_science, tip_diagnostics, fog = _extract_work_updates(snapshot, allow_fog_tooltip)

    for contact in snapshot.get("contacts", ()):
        civ_id = str(contact["civ_id"])
        if contact.get("official_met"):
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

    sites = []
    for site in snapshot.get("sites", ()):
        pos = tuple(site["coord"])
        if site.get("last_seen_turn", turn) > turn:
            continue
        if pos in fog:
            tip = fog[pos]
            last = site.get("last_seen_turn", turn)
            if site.get("source_type") == "stale_memory" and last < tip["last_seen_turn"]:
                continue
            fog.pop(pos)
            if (str(site.get("owner")) == str(tip["owner"])
                    and district_key_for(site["district"]) == district_key_for(tip["district"])):
                site = dict(site, first_seen_turn=min(site.get("first_seen_turn", last),
                                                       tip["first_seen_turn"]))
        sites.append(site)
    for site in sites + list(fog.values()):
        owner = str(site.get("owner", "unknown"))
        if owner == "self":
            continue
        district = district_key_for(site["district"])
        status = str(site.get("status", "under_construction"))
        coord = (int(site["coord"][0]), int(site["coord"][1]))
        src = str(site.get("source_type", "direct_vision"))
        first_t = int(site.get("first_seen_turn", turn))
        last_t = int(site.get("last_seen_turn", turn))

        work_science = site.get("work_science")
        if work_science is None and src == "direct_vision":
            if coord in coord_science:
                work_science = coord_science[coord]
            elif district in district_science:
                work_science = district_science[district]

        modifiers: Dict[str, float] = {}
        wonder = site.get("kind") == "wonder" or district in ("피라미드", "PYRAMIDS")
        if wonder and status == "under_construction":
            modifiers = {"archer": 6.0}
            if district in ("피라미드", "PYRAMIDS"):
                district = "PYRAMIDS"
                modifiers["pyramids"] = -66.0
        elif district == "CAMPUS":
            sci_bonus = float(work_science) if work_science is not None else 0.0
            modifiers = {"archer": 4.0, "writing": 3.0 + sci_bonus}
        elif district == "ENCAMPMENT":
            modifiers = {"archer": -6.0, "settler": 8.0}

        facts.append(
            ObservationFact(
                entity_id=f"{owner}:{coord[0]},{coord[1]}",
                fact_key=f"{'wonder' if wonder else 'district'}:{district}:{status}",
                source_type=src,
                first_seen_turn=first_t,
                last_seen_turn=last_t,
                modifiers=modifiers,
            )
        )
        if src == "fog_tooltip":
            labels = {"archer": "궁수", "writing": "문자", "settler": "개척자", "pyramids": "피라미드"}
            bonuses = ", ".join(f"{labels.get(key, key)} {weighted_modifier(facts[-1], key, turn):+.2f}"
                                for key in modifiers)
            science = work_science if work_science is not None else "미확인"
            r = decay_factor(src, turn, last_t)
            tip_diagnostics.append(
                f"안개 툴팁 {last_t}턴 · {coord} {site['district']} 과학 {science} · "
                f"신뢰도 {r:.2f} · {bonuses or '보정 규칙 없음'}")
        if work_science is None:
            uncertainties.append(
                f"{owner} {district} {coord} 공사 확인(툴팁 과학/진행률 미수집 - 다음 관측에서 완공 여부 확인 필요)"
            )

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


def adapt_c03_outposts(
    snapshot: Mapping[str, Any],
) -> Tuple[List[BarbarianOutpostObservation], int]:
    """Convert C03/C04 `outposts` and `point` (`camp`) events into G02 outpost inputs."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    point_states = _parse_c04_point_events(snapshot)
    outposts: List[BarbarianOutpostObservation] = []
    seen_coords: set[Tuple[int, int]] = set()

    for o in snapshot.get("outposts", ()):
        coord = (int(o["coord"][0]), int(o["coord"][1]))
        seen_coords.add(coord)
        src = str(o.get("source_type", "direct_vision"))
        last_t = int(o.get("last_seen_turn", turn))
        exists = bool(o.get("exists", True))
        cleared = bool(o.get("cleared", False))

        pt_state = point_states.get(("camp", coord))
        if pt_state is not None:
            action, ev_turn, _detail = pt_state
            if action == "gone":
                exists = False
                cleared = True
                last_t = ev_turn
            elif action == "out":
                src = "stale_memory"
            elif action in ("seen", "back"):
                src = "direct_vision"
                last_t = max(last_t, ev_turn)

        outposts.append(
            BarbarianOutpostObservation(
                outpost_id=f"camp_{coord[0]}_{coord[1]}",
                dist_city=int(o["dist_city"]),
                dist_civilian=o.get("dist_civilian"),
                scout_alerted=bool(o.get("scout_alerted", False)),
                combat_units_seen=int(o.get("combat_units_seen", 1)),
                t_resp=int(o.get("t_resp", 5)),
                source_type=src,
                first_seen_turn=int(o.get("first_seen_turn", turn)),
                last_seen_turn=last_t,
                exists=exists,
                cleared=cleared,
            )
        )

    loose_units = int(snapshot.get("barbarian_units_seen_without_outpost", 0))
    return outposts, loose_units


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
    speed: str = "online",
    difficulty: str = "emperor",
    goal: str = "domination",
    ruleset_profile: str = "vanilla",
    candidates: Sequence[ChoiceCandidate] = (),
) -> C03ReplayReport:
    """Run full G01 + G02 evaluation on a single C03/C04 observation snapshot."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])

    facts, site_uncertainties, tip_diagnostics = adapt_c03_sites_to_facts(snapshot, allow_fog_tooltip=allow_fog_tooltip)
    villages, village_uncertainties = adapt_c03_villages(snapshot)
    outposts, loose_units = adapt_c03_outposts(snapshot)
    uncertainties = list(site_uncertainties) + list(village_uncertainties)

    early = (
        tuple(
            evaluate_early_choices(
                current_turn=turn,
                speed=speed,
                difficulty=difficulty,
                candidates=candidates,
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
            outposts=outposts,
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
                    available_pantheons=ev_available,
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
                    available_pantheons=available,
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
    )