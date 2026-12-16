"""Replay tests for C03 live verification snapshots (Turns 15-17, PR #8 / 618350f).

Verifies that c03_adapter.py + evaluator.py faithfully reproduce the Turn 15-17
live test cases: Scotland (Stirling) pre/post-contact, Tribal Villages (14,35) &
(13,38), Turn 16 gone/hut vs vision-loss distinction, Turn 17 Stirling Campus
(15,25) construction site without mixing into player yields, and unspotted camp.
"""

from __future__ import annotations

import unittest

from c03_adapter import evaluate_c03_snapshot
from evaluator import ChoiceCandidate


class TestG04C03LiveReplay(unittest.TestCase):
    """Replay Turn 15-17 live snapshots from docs/submissions/C03.md."""

    def test_turn15_pre_contact_and_two_tribal_villages(self) -> None:
        snapshot_t15 = {
            "turn": 15,
            "visible_tiles": 77,
            "explored_tiles": 206,
            "contacts": [
                {"civ_id": "scotland", "official_met": False, "first_seen_turn": 15}
            ],
            "villages": [
                {"coord": [14, 35], "distance": 1, "source_type": "direct_vision", "first_seen_turn": 15, "last_seen_turn": 15},
                {"coord": [13, 38], "distance": 2, "source_type": "direct_vision", "first_seen_turn": 15, "last_seen_turn": 15},
            ],
            "sites": [],
            "outposts": [],
            "pantheon": None,
        }
        report = evaluate_c03_snapshot(snapshot_t15, speed="online", difficulty="emperor")
        # Closer village (14,35) at distance 1 beats direct_recon (6.00) and (13,38) at distance 2
        self.assertEqual(
            [a.action_id for a in report.village_actions],
            ["hut_14_35", "direct_recon", "hut_13_38"],
        )
        self.assertEqual(report.village_actions[0].score, 9.00)
        self.assertEqual(report.village_actions[2].score, 4.17)
        # Pre-contact territory produces uncertainty note without applying official-contact boost
        self.assertTrue(any("공식 조우 전" in u for u in report.uncertainties))
        # Outpost still unspotted -> A_feas=0
        outpost_item = next(a for a in report.outpost_actions if a.action_id == "outpost_none")
        self.assertFalse(outpost_item.feasible)

    def test_turn16_gone_hut_vs_vision_loss_distinction(self) -> None:
        # Case A: Confirmed gone/hut event while tile is visible -> excluded immediately (0.00)
        snap_gone = {
            "turn": 16,
            "visible_tiles": 84,
            "explored_tiles": 248,
            "villages": [
                {"coord": [14, 35], "distance": 1, "source_type": "direct_vision", "first_seen_turn": 15, "last_seen_turn": 16}
            ],
            "events": [{"kind": "gone/hut", "coord": [14, 35], "turn": 16}],
            "outposts": [],
            "pantheon": None,
        }
        rep_gone = evaluate_c03_snapshot(snap_gone)
        hut_gone = next(a for a in rep_gone.village_actions if a.action_id == "hut_14_35")
        self.assertFalse(hut_gone.feasible)
        self.assertEqual(hut_gone.score, 0.00)

        # Case B: Vision lost (no gone/hut event) -> stays stale_memory with decay & uncertainty
        snap_fog = {
            "turn": 18,
            "visible_tiles": 84,
            "explored_tiles": 248,
            "villages": [
                {"coord": [14, 35], "distance": 1, "source_type": "stale_memory", "first_seen_turn": 15, "last_seen_turn": 15, "risk_contest": 3.0}
            ],
            "events": [],
            "outposts": [],
            "pantheon": None,
        }
        rep_fog = evaluate_c03_snapshot(snap_fog)
        hut_fog = next(a for a in rep_fog.village_actions if a.action_id == "hut_14_35")
        self.assertTrue(hut_fog.feasible)
        self.assertEqual(hut_fog.score, 4.53)
        self.assertTrue(any("gone/hut 미확정" in u for u in rep_fog.uncertainties))

    def test_turn17_stirling_campus_site_and_player_exclusion(self) -> None:
        candidates = [
            ChoiceCandidate("archer", "궁수", "military", 60, 10.0, 22),
            ChoiceCandidate("writing", "문자", "domestic", 50, 5.0, 24, boosted=True),
            ChoiceCandidate("settler", "개척자", "domestic", 80, 10.0, 36),
        ]
        # Turn 17: Cumae founded (own city), Stirling Campus (15,25) spotted under construction,
        # work_science=None (tooltip science 1 unconfirmed in monitor).
        snap_t17 = {
            "turn": 17,
            "visible_tiles": 89,
            "explored_tiles": 252,
            "contacts": [
                {"civ_id": "scotland", "official_met": True, "first_seen_turn": 16, "last_seen_turn": 17}
            ],
            "sites": [
                {
                    "owner": "scotland",
                    "district": "CAMPUS",
                    "coord": [15, 25],
                    "status": "under_construction",
                    "source_type": "direct_vision",
                    "first_seen_turn": 17,
                    "last_seen_turn": 17,
                    "work_science": None,
                },
                # Player's own city Cumae must NOT be treated as a rival site
                {
                    "owner": "self",
                    "district": "CITY_CENTER",
                    "coord": [12, 30],
                    "status": "completed",
                },
            ],
            "villages": [],
            "outposts": [],
            "pantheon": {
                "available": ["divine_spark", "god_of_the_forge"],
                "horizon": 30,
                "planned_mil_prod": 240,
                "districts": [
                    # Stirling's campus must NOT be counted in player's Divine Spark
                    {"owner": "scotland", "district_type": "campus", "has_library": True, "active_start_turn": 1},
                ],
            },
        }
        report = evaluate_c03_snapshot(
            snap_t17,
            speed="online",
            difficulty="emperor",
            goal="domination",
            candidates=candidates,
        )
        # Archer gets +4 from rival campus construction: (22+4)/3 * 1.05 = 9.10
        archer = next(c for c in report.early_choices if c.choice_id == "archer")
        self.assertEqual(archer.score, 9.10)
        # Missing tooltip science 1 is surfaced as an explicit uncertainty note
        self.assertTrue(any("완공 여부 확인" in u for u in report.uncertainties))
        # Stirling's campus excluded from player's Divine Spark -> score = 0 - 4.00 = -4.00
        ds = next(p for p in report.pantheon_results if p.pantheon_id == "divine_spark")
        self.assertEqual(ds.score, -4.00)

    def test_forbidden_private_field_in_c03_snapshot_rejected(self) -> None:
        bad_snap = {
            "turn": 17,
            "map_seed": 42,
            "sites": [],
            "villages": [],
            "outposts": [],
        }
        with self.assertRaises(ValueError):
            evaluate_c03_snapshot(bad_snap)


if __name__ == "__main__":
    unittest.main()