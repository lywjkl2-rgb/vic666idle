"""C03-to-Evaluator Adapter (G04) for vic666idle.

Converts C03 live observation snapshots (Turns 15-17 schema: sites, foreign
territory, city-states, tribal villages, pantheon status, seen/gone events)
into evaluator.py inputs so ChatGPT (T04) can plug live DB records directly
into the G01/G02 scoring engine without rewriting evaluation logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from evaluator import (
    ActionScore,
    BarbarianOutpostObservation,
    ChoiceCandidate,
    EvaluatedChoice,
    ObservationFact,
    PantheonResult,
    TribalVillageObservation,
    evaluate_barbarian_outposts,
    evaluate_early_choices,
    evaluate_pantheons,
    evaluate_tribal_villages,
    validate_no_forbidden_keys,
)


@dataclass(frozen=True)
class C03ReplayReport:
    """Structured recommendation output for a single C03 observation snapshot."""

    turn: int
    visible_tiles: int
    explored_tiles: int
    early_choices: Tuple[EvaluatedChoice, ...]
    village_actions: Tuple[ActionScore, ...]
    outpost_actions: Tuple[ActionScore, ...]
    pantheon_results: Tuple[PantheonResult, ...]
    uncertainties: Tuple[str, ...]


def adapt_c03_sites_to_facts(
    snapshot: Mapping[str, Any],
) -> Tuple[List[ObservationFact], List[str]]:
    """Convert C03 foreign sites & diplomacy fields into G01 ObservationFacts."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    facts: List[ObservationFact] = []
    uncertainties: List[str] = []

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
                f"{civ_id} 영토 관측됨(공식 조우 전 — 외교·유레카 보정 미적용)"
            )

    for site in snapshot.get("sites", ()):
        owner = str(site.get("owner", "unknown"))
        if owner == "self":
            # Own districts are never counted as rival construction sites.
            continue
        district = str(site["district"]).upper()
        status = str(site.get("status", "under_construction"))
        coord = tuple(site["coord"])
        src = str(site.get("source_type", "direct_vision"))
        first_t = int(site.get("first_seen_turn", turn))
        last_t = int(site.get("last_seen_turn", turn))

        modifiers: Dict[str, float] = {}
        if district == "CAMPUS":
            # Rival campus construction raises science-pressure & early military timing.
            modifiers = {"archer": 4.0, "writing": 3.0}
        elif district == "ENCAMPMENT":
            modifiers = {"archer": -6.0, "settler": 8.0}

        facts.append(
            ObservationFact(
                entity_id=f"{owner}:{coord[0]},{coord[1]}",
                fact_key=f"district:{district}:{status}",
                source_type=src,
                first_seen_turn=first_t,
                last_seen_turn=last_t,
                modifiers=modifiers,
            )
        )
        if site.get("work_science") is None:
            uncertainties.append(
                f"{owner} {district} {coord} 공사 확인(툴팁 과학/진행률 미수집 — 다음 관측에서 완공 여부 확인 필요)"
            )

    return facts, uncertainties


def adapt_c03_villages(
    snapshot: Mapping[str, Any],
) -> Tuple[List[TribalVillageObservation], List[str]]:
    """Convert C03 visible/stale/gone tribal village records into G02 inputs.

    Strictly distinguishes confirmed `gone/hut` (visited or vanished while in
    current vision -> exists=False) from vision loss (`stale_memory` -> decay).
    """
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    observations: List[TribalVillageObservation] = []
    uncertainties: List[str] = []

    gone_coords = {
        tuple(ev["coord"])
        for ev in snapshot.get("events", ())
        if ev.get("kind") == "gone/hut"
    }

    for v in snapshot.get("villages", ()):
        coord = tuple(v["coord"])
        vid = f"hut_{coord[0]}_{coord[1]}"
        dist = float(v["distance"])
        src = str(v.get("source_type", "direct_vision"))
        first_t = int(v.get("first_seen_turn", turn))
        last_t = int(v.get("last_seen_turn", turn))
        visited = bool(v.get("visited", False))
        exists = bool(v.get("exists", True)) and (coord not in gone_coords)

        if not visited and exists and src == "stale_memory":
            uncertainties.append(
                f"부족 마을 {coord} 시야 이탈(gone/hut 미확정 — 방문/소멸 여부 미상)"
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

    return observations, uncertainties


def adapt_c03_outposts(
    snapshot: Mapping[str, Any],
) -> Tuple[List[BarbarianOutpostObservation], int]:
    """Convert C03 seen/camp & gone/camp records into G02 outpost inputs."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])
    outposts: List[BarbarianOutpostObservation] = []

    for o in snapshot.get("outposts", ()):
        coord = tuple(o["coord"])
        outposts.append(
            BarbarianOutpostObservation(
                outpost_id=f"camp_{coord[0]}_{coord[1]}",
                dist_city=int(o["dist_city"]),
                dist_civilian=o.get("dist_civilian"),
                scout_alerted=bool(o.get("scout_alerted", False)),
                combat_units_seen=int(o.get("combat_units_seen", 1)),
                t_resp=int(o.get("t_resp", 5)),
                source_type=str(o.get("source_type", "direct_vision")),
                first_seen_turn=int(o.get("first_seen_turn", turn)),
                last_seen_turn=int(o.get("last_seen_turn", turn)),
                exists=bool(o.get("exists", True)),
                cleared=bool(o.get("cleared", False)),
            )
        )

    loose_units = int(snapshot.get("barbarian_units_seen_without_outpost", 0))
    return outposts, loose_units


def evaluate_c03_snapshot(
    snapshot: Mapping[str, Any],
    *,
    speed: str = "online",
    difficulty: str = "emperor",
    goal: str = "domination",
    ruleset_profile: str = "vanilla",
    candidates: Sequence[ChoiceCandidate] = (),
) -> C03ReplayReport:
    """Run full G01 + G02 evaluation on a single C03 observation snapshot."""
    validate_no_forbidden_keys(snapshot)
    turn = int(snapshot["turn"])

    facts, site_uncertainties = adapt_c03_sites_to_facts(snapshot)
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

    pantheon_info = snapshot.get("pantheon")
    pantheon_results: Tuple[PantheonResult, ...] = ()
    if pantheon_info is None:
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

    return C03ReplayReport(
        turn=turn,
        visible_tiles=int(snapshot.get("visible_tiles", 0)),
        explored_tiles=int(snapshot.get("explored_tiles", 0)),
        early_choices=early,
        village_actions=village_actions,
        outpost_actions=outpost_actions,
        pantheon_results=pantheon_results,
        uncertainties=tuple(uncertainties),
    )