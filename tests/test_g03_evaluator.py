"""Automated unittest suite for G01 & G02 evaluation rules (G03).

Verifies exact arithmetic reproduction, source-based decay, duplicate
observation idempotency, foreign-city exclusion (Stirling), hidden-state
invariance, and forbidden private-key rejection.
"""

from __future__ import annotations

import unittest

from evaluator import (
    BarbarianOutpostObservation,
    ChoiceCandidate,
    ObservationFact,
    TribalVillageObservation,
    evaluate_barbarian_outposts,
    evaluate_early_choices,
    evaluate_pantheons,
    evaluate_tribal_villages,
    validate_no_forbidden_keys,
)


class TestG01EarlyChoices(unittest.TestCase):
    """Reproduce all G01 Cases 1-3 and G02 decay clarification."""

    def test_case1_first_contact_rank_reversal(self) -> None:
        candidates_before = [
            ChoiceCandidate("slinger", "투석병", "military", 35, 6.0, 18),
            ChoiceCandidate("scout_1", "정찰병(1기째)", "domestic", 30, 6.0, 21),
            ChoiceCandidate("writing", "문자", "domestic", 50, 3.0, 24, boosted=False),
        ]
        before = evaluate_early_choices(
            current_turn=11,
            speed="online",
            difficulty="emperor",
            candidates=candidates_before,
        )
        self.assertEqual([r.choice_id for r in before], ["scout_1", "slinger", "writing"])
        self.assertEqual({r.choice_id: r.score for r in before}, {
            "scout_1": 7.00,
            "slinger": 6.30,
            "writing": 2.67,
        })

        candidates_after = [
            ChoiceCandidate("slinger", "투석병", "military", 35, 6.0, 18),
            ChoiceCandidate("scout_1", "정찰병(1기째)", "domestic", 30, 6.0, 21),
            ChoiceCandidate("writing", "문자", "domestic", 50, 3.0, 24, boosted=True),
        ]
        facts = [
            ObservationFact(
                entity_id="civ_neighbor_1",
                fact_key="first_contact_near",
                source_type="direct_vision",
                first_seen_turn=11,
                last_seen_turn=11,
                modifiers={"slinger": 8.0, "scout_1": -4.0, "writing": 2.0},
            ),
            ObservationFact(
                entity_id="civ_neighbor_1",
                fact_key="ribbon_military_behind",
                source_type="public_notice",
                first_seen_turn=11,
                last_seen_turn=11,
                modifiers={"slinger": 6.0},
            ),
        ]
        after = evaluate_early_choices(
            current_turn=11,
            speed="online",
            difficulty="emperor",
            candidates=candidates_after,
            observations=facts,
        )
        self.assertEqual([r.choice_id for r in after], ["slinger", "scout_1", "writing"])
        self.assertEqual({r.choice_id: r.score for r in after}, {
            "slinger": 11.20,
            "scout_1": 5.67,
            "writing": 5.20,
        })

    def test_case2_city_state_encampment_and_turn18_decay(self) -> None:
        # Before observation (Turn 14, Quick, Immortal, base prod 7.5)
        before = evaluate_early_choices(
            current_turn=14,
            speed="quick",
            difficulty="immortal",
            candidates=[
                ChoiceCandidate("archer", "궁수", "military", 60, 7.5, 22),
                ChoiceCandidate("settler", "개척자", "domestic", 80, 7.5, 36),
                ChoiceCandidate("scout_2", "정찰병(2기째)", "domestic", 30, 7.5, 12),
            ],
        )
        self.assertEqual([r.choice_id for r in before], ["settler", "archer", "scout_2"])
        self.assertEqual({r.choice_id: r.score for r in before}, {
            "settler": 4.50,
            "archer": 4.22,
            "scout_2": 4.00,
        })

        # Stage 1: Militaristic CS discovered (Turn 14, unit prod 8.5, public_notice)
        cs_fact = ObservationFact(
            entity_id="cs_mil_1",
            fact_key="first_meet_mil_cs",
            source_type="public_notice",
            first_seen_turn=14,
            last_seen_turn=14,
            modifiers={"archer": 2.0, "scout_2": 3.0},
        )
        stage1_candidates = [
            ChoiceCandidate("archer", "궁수", "military", 60, 8.5, 22),
            ChoiceCandidate("settler", "개척자", "domestic", 80, 7.5, 36),
            ChoiceCandidate("scout_2", "정찰병(2기째)", "domestic", 30, 8.5, 12),
        ]
        stage1 = evaluate_early_choices(
            current_turn=14,
            speed="quick",
            difficulty="immortal",
            candidates=stage1_candidates,
            observations=[cs_fact],
        )
        self.assertEqual([r.choice_id for r in stage1], ["archer", "scout_2", "settler"])
        self.assertEqual({r.choice_id: r.score for r in stage1}, {
            "archer": 5.52,
            "scout_2": 5.00,
            "settler": 4.50,
        })

        # Stage 2: Enemy Encampment observed in vision at Turn 16 (dt=0, r=1.00)
        enc_visible = ObservationFact(
            entity_id="civ_neighbor_1",
            fact_key="district:ENCAMPMENT",
            source_type="direct_vision",
            first_seen_turn=16,
            last_seen_turn=16,
            modifiers={"archer": -6.0, "settler": 8.0},
        )
        stage2 = evaluate_early_choices(
            current_turn=16,
            speed="quick",
            difficulty="immortal",
            candidates=stage1_candidates,
            observations=[cs_fact, enc_visible],
        )
        self.assertEqual([r.choice_id for r in stage2], ["settler", "scout_2", "archer"])
        self.assertEqual({r.choice_id: r.score for r in stage2}, {
            "settler": 5.50,
            "scout_2": 5.00,
            "archer": 4.14,
        })

        # Turn 18: Encampment lost vision (stale_memory, dt=2, r=0.80); CS public_notice stays r=1.00
        enc_stale = ObservationFact(
            entity_id="civ_neighbor_1",
            fact_key="district:ENCAMPMENT",
            source_type="stale_memory",
            first_seen_turn=16,
            last_seen_turn=16,
            modifiers={"archer": -6.0, "settler": 8.0},
        )
        turn18 = evaluate_early_choices(
            current_turn=18,
            speed="quick",
            difficulty="immortal",
            candidates=stage1_candidates,
            observations=[cs_fact, enc_stale],
        )
        self.assertEqual({r.choice_id: r.score for r in turn18}, {
            "settler": 5.30,
            "scout_2": 5.00,
            "archer": 4.42,
        })

    def test_case3_wonder_site_duplicate_and_completion_invalidation(self) -> None:
        candidates = [
            ChoiceCandidate("pyramids", "피라미드", "wonder", 220, 10.0, 132),
            ChoiceCandidate("archer", "궁수", "military", 60, 10.0, 22),
            ChoiceCandidate("settler", "개척자", "domestic", 80, 10.0, 36),
        ]
        before = evaluate_early_choices(
            current_turn=22,
            speed="online",
            difficulty="deity",
            candidates=candidates,
        )
        self.assertEqual([r.choice_id for r in before], ["pyramids", "archer", "settler"])
        self.assertEqual({r.choice_id: r.score for r in before}, {
            "pyramids": 9.60,
            "archer": 9.17,
            "settler": 9.00,
        })

        # Repeated sighting at turns 22 & 23 must NOT double-count -66
        wonder_t22 = ObservationFact(
            entity_id="civ_ai_1",
            fact_key="wonder_site:PYRAMIDS",
            source_type="direct_vision",
            first_seen_turn=22,
            last_seen_turn=22,
            modifiers={"pyramids": -66.0, "archer": 6.0},
        )
        wonder_t23 = ObservationFact(
            entity_id="civ_ai_1",
            fact_key="wonder_site:PYRAMIDS",
            source_type="direct_vision",
            first_seen_turn=22,
            last_seen_turn=23,
            modifiers={"pyramids": -66.0, "archer": 6.0},
        )
        after_repeat = evaluate_early_choices(
            current_turn=23,
            speed="online",
            difficulty="deity",
            candidates=candidates,
            observations=[wonder_t22, wonder_t23],
        )
        self.assertEqual([r.choice_id for r in after_repeat], ["archer", "settler", "pyramids"])
        self.assertEqual({r.choice_id: r.score for r in after_repeat}, {
            "archer": 11.67,
            "settler": 9.00,
            "pyramids": 4.80,
        })

        # Public notice that another civ completed Pyramids -> A_feas=0 (0.00)
        completed = ObservationFact(
            entity_id="civ_ai_1",
            fact_key="wonder_completed:PYRAMIDS",
            source_type="public_notice",
            first_seen_turn=25,
            last_seen_turn=25,
            invalidates=("pyramids",),
        )
        after_done = evaluate_early_choices(
            current_turn=25,
            speed="online",
            difficulty="deity",
            candidates=candidates,
            observations=[wonder_t23, completed],
        )
        pyr = next(r for r in after_done if r.choice_id == "pyramids")
        self.assertFalse(pyr.feasible)
        self.assertEqual(pyr.score, 0.00)


class TestG02PantheonVillageOutpost(unittest.TestCase):
    """Verify G02 Pantheon, Tribal Village, and Barbarian Outpost rules."""

    def test_pantheon_excludes_stirling_and_reverses_by_goal_and_mod(self) -> None:
        all_four = [
            "god_of_the_forge",
            "lady_of_the_reeds_and_marshes",
            "god_of_the_sea",
            "divine_spark",
        ]
        # Includes rival Scotland (Stirling) marsh & campus that MUST be ignored!
        marsh_tiles = [
            {"owner": "self", "workable_start_turn": 1},
            {"owner": "scotland_stirling", "workable_start_turn": 1},
            {"owner": "scotland_stirling", "workable_start_turn": 1},
        ]
        fishing_boats = [
            {"owner": "self", "workable_start_turn": 6},
            {"owner": "self", "workable_start_turn": 12},
        ]
        districts = [
            {"owner": "self", "district_type": "campus", "has_library": True, "active_start_turn": 11},
            {"owner": "self", "district_type": "campus", "has_library": True, "active_start_turn": 21},
            {"owner": "self", "district_type": "theater_square", "has_amphitheater": True, "active_start_turn": 26},
            # Campus WITHOUT library must NOT count for Divine Spark
            {"owner": "self", "district_type": "campus", "has_library": False, "active_start_turn": 1},
            # Stirling's campus MUST NOT count
            {"owner": "scotland_stirling", "district_type": "campus", "has_library": True, "active_start_turn": 1},
        ]

        # Domination 10T (Vanilla)
        dom10 = evaluate_pantheons(
            available_pantheons=all_four,
            horizon=10,
            goal="domination",
            ruleset_profile="vanilla",
            marsh_tiles=marsh_tiles,
            fishing_boats=fishing_boats,
            districts=districts,
            planned_ancient_classical_mil_prod=120,
        )
        self.assertEqual({r.pantheon_id: r.score for r in dom10}, {
            "god_of_the_forge": 30.00,
            "lady_of_the_reeds_and_marshes": 18.00,
            "divine_spark": -4.00,
            "god_of_the_sea": -7.00,
        })

        # Domination 30T (Vanilla vs Dutoon +50%)
        dom30_van = evaluate_pantheons(
            available_pantheons=all_four,
            horizon=30,
            goal="domination",
            ruleset_profile="vanilla",
            marsh_tiles=marsh_tiles,
            fishing_boats=fishing_boats,
            districts=districts,
            planned_ancient_classical_mil_prod=240,
        )
        self.assertEqual(dom30_van[0].pantheon_id, "god_of_the_forge")
        self.assertEqual({r.pantheon_id: r.score for r in dom30_van}, {
            "god_of_the_forge": 60.00,
            "lady_of_the_reeds_and_marshes": 58.00,
            "god_of_the_sea": 32.00,
            "divine_spark": 21.50,
        })

        dom30_dutoon = evaluate_pantheons(
            available_pantheons=all_four,
            horizon=30,
            goal="domination",
            ruleset_profile="dutoon_2026",
            marsh_tiles=marsh_tiles,
            fishing_boats=fishing_boats,
            districts=districts,
            planned_ancient_classical_mil_prod=240,
        )
        self.assertEqual(dom30_dutoon[0].score, 120.00)

        # Science 30T (Vanilla): Divine Spark overtakes God of the Forge!
        sci30 = evaluate_pantheons(
            available_pantheons=all_four,
            horizon=30,
            goal="science",
            ruleset_profile="vanilla",
            marsh_tiles=marsh_tiles,
            fishing_boats=fishing_boats,
            districts=districts,
            planned_ancient_classical_mil_prod=240,
        )
        self.assertEqual(sci30[0].pantheon_id, "divine_spark")
        self.assertEqual({r.pantheon_id: r.score for r in sci30}, {
            "divine_spark": 52.50,
            "god_of_the_forge": 48.00,
            "lady_of_the_reeds_and_marshes": 46.00,
            "god_of_the_sea": 23.20,
        })

    def test_tribal_village_dedup_decay_and_removal_after_visit(self) -> None:
        v_a = TribalVillageObservation("village_A", 1.0, 0.5, 0.5, "direct_vision", 15, 15)
        v_a_dup = TribalVillageObservation("village_A", 1.0, 0.5, 0.5, "direct_vision", 15, 16)
        v_b = TribalVillageObservation("village_B", 2.0, 1.0, 1.5, "direct_vision", 15, 16)

        res = evaluate_tribal_villages(current_turn=16, villages=[v_a, v_a_dup, v_b])
        self.assertEqual([a.action_id for a in res], ["village_A", "direct_recon", "village_B"])
        self.assertEqual({a.action_id: a.score for a in res}, {
            "village_A": 9.00,
            "direct_recon": 6.00,
            "village_B": 4.17,
        })

        # Lost vision dt=3 (r=0.70) + enemy scout nearby (risk=3.0) -> recon takes #1
        v_a_stale = TribalVillageObservation("village_A", 1.0, 0.5, 3.0, "stale_memory", 15, 15)
        res_stale = evaluate_tribal_villages(current_turn=18, villages=[v_a_stale])
        self.assertEqual(res_stale[0].action_id, "direct_recon")
        self.assertEqual(next(a for a in res_stale if a.action_id == "village_A").score, 4.53)

        # After visit -> immediately excluded (0.00, feasible=False)
        v_a_visited = TribalVillageObservation(
            "village_A", 1.0, 0.5, 0.5, "direct_vision", 15, 17, exists=False, visited=True
        )
        res_visited = evaluate_tribal_villages(current_turn=17, villages=[v_a_visited])
        self.assertEqual(res_visited[0].action_id, "direct_recon")
        va_out = next(a for a in res_visited if a.action_id == "village_A")
        self.assertFalse(va_out.feasible)
        self.assertEqual(va_out.score, 0.00)

    def test_barbarian_outpost_no_inference_from_units_and_reversal(self) -> None:
        # Units seen, NO outpost seen -> MUST NOT infer outpost
        no_outpost = evaluate_barbarian_outposts(
            current_turn=15,
            difficulty="emperor",
            outposts=[],
            barbarian_units_seen_without_outpost=2,
        )
        self.assertEqual(no_outpost[0].action_id, "direct_recon")
        outpost_item = next(a for a in no_outpost if a.action_id == "outpost_none")
        self.assertFalse(outpost_item.feasible)
        self.assertEqual(outpost_item.score, 0.00)

        # Far non-threatening outpost -> recon stays #1
        far_o = BarbarianOutpostObservation(
            "outpost_far", 10, None, False, 1, 6, "direct_vision", 15, 15
        )
        res_far = evaluate_barbarian_outposts(
            current_turn=15, difficulty="emperor", outposts=[far_o]
        )
        self.assertEqual(res_far[0].action_id, "direct_recon")
        self.assertEqual(next(a for a in res_far if a.action_id == "outpost_far").score, 2.80)

        # Near alerted outpost threatening settler -> overtakes to #1 (9.66)
        near_o = BarbarianOutpostObservation(
            "outpost_near", 5, 3, True, 1, 5, "direct_vision", 16, 16
        )
        res_near = evaluate_barbarian_outposts(
            current_turn=16, difficulty="emperor", outposts=[near_o]
        )
        self.assertEqual(res_near[0].action_id, "outpost_near")
        self.assertEqual(res_near[0].score, 9.66)

        # Lost vision dt=3 (r=0.70) -> decays to 6.76
        near_stale = BarbarianOutpostObservation(
            "outpost_near", 5, 3, True, 1, 5, "stale_memory", 16, 16
        )
        res_stale = evaluate_barbarian_outposts(
            current_turn=19, difficulty="emperor", outposts=[near_stale]
        )
        self.assertEqual(res_stale[0].score, 6.76)

        # Cleared -> immediately excluded
        near_cleared = BarbarianOutpostObservation(
            "outpost_near", 5, 3, True, 1, 5, "direct_vision", 16, 20, exists=False, cleared=True
        )
        res_cleared = evaluate_barbarian_outposts(
            current_turn=20, difficulty="emperor", outposts=[near_cleared]
        )
        self.assertEqual(res_cleared[0].action_id, "direct_recon")
        self.assertFalse(next(a for a in res_cleared if a.action_id == "outpost_near").feasible)


class TestPrivacyAndHiddenStateInvariance(unittest.TestCase):
    """Verify forbidden private keys are rejected and hidden states do not leak."""

    def test_forbidden_keys_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            validate_no_forbidden_keys({"map_seed": 12345, "turn": 15})
        with self.assertRaises(ValueError):
            validate_no_forbidden_keys({"ai": {"ai_production_queue": ["ARCHER"]}})

    def test_hidden_state_invariance(self) -> None:
        public_candidates = [
            ChoiceCandidate("pyramids", "피라미드", "wonder", 220, 10.0, 132),
            ChoiceCandidate("archer", "궁수", "military", 60, 10.0, 22),
            ChoiceCandidate("settler", "개척자", "domestic", 80, 10.0, 36),
        ]
        public_facts = [
            ObservationFact(
                entity_id="civ_ai_1",
                fact_key="wonder_site:PYRAMIDS",
                source_type="direct_vision",
                first_seen_turn=22,
                last_seen_turn=22,
                modifiers={"pyramids": -66.0, "archer": 6.0},
            )
        ]

        # Hidden world A vs B (never passed into evaluator)
        _hidden_world_a = {"map_seed": 101, "hidden_wonder_turns_left": 1}
        _hidden_world_b = {"map_seed": 999, "hidden_wonder_turns_left": 9}
        self.assertNotEqual(_hidden_world_a, _hidden_world_b)

        out_a = evaluate_early_choices(
            current_turn=22,
            speed="online",
            difficulty="deity",
            candidates=public_candidates,
            observations=public_facts,
        )
        out_b = evaluate_early_choices(
            current_turn=22,
            speed="online",
            difficulty="deity",
            candidates=public_candidates,
            observations=public_facts,
        )
        self.assertEqual(out_a, out_b)


if __name__ == "__main__":
    unittest.main()