"""Unit tests for G05 (C04 VIC666C03 event integration into c03_adapter.py).

Verifies:
- `point` `out` maintains memory with stale_memory decay (not vanished).
- `point` `back` restores direct_vision confidence (r=1.00).
- `point` `gone` (`in_sight` and `on_return`) immediately excludes village/camp.
- `work` science yield clears tooltip uncertainty and updates Writing score.
- `pantheon` open -> `pantheon: null, why: chosen` -> `pantheon_chosen` transition.
"""

from __future__ import annotations

import unittest

from c03_adapter import evaluate_c03_snapshot
from evaluator import ChoiceCandidate


class TestG05C04Events(unittest.TestCase):
    """Test all C04 VIC666C03 event formats defined in docs/submissions/C04.md."""

    def test_point_out_back_and_gone_in_sight_vs_on_return(self) -> None:
        # 1) Turn 17: village (14,35) goes `out` of sight (spotted at T15) -> stale_memory decay, not gone
        snap_out = {
            "turn": 17,
            "villages": [
                {
                    "coord": [14, 35],
                    "distance": 1,
                    "source_type": "direct_vision",
                    "first_seen_turn": 15,
                    "last_seen_turn": 15,
                    "risk_contest": 3.0,
                }
            ],
            "c03_events": [
                {"turn": 17, "point": ["out", "hut", 14, 35]},
            ],
        }
        rep_out = evaluate_c03_snapshot(snap_out)
        hut_out = next(a for a in rep_out.village_actions if a.action_id == "hut_14_35")
        self.assertTrue(hut_out.feasible)
        # dt = 17 - 15 = 2 -> r = 0.80 -> (14*0.80 - 3.0) / 1.5 = 5.47
        self.assertEqual(hut_out.score, 5.47)
        self.assertTrue(any("gone/hut 미확정" in u for u in rep_out.uncertainties))

        # 2) Turn 18: scout returns and `back` confirms village still there -> r=1.00 restored
        snap_back = {
            "turn": 18,
            "villages": [
                {
                    "coord": [14, 35],
                    "distance": 1,
                    "source_type": "stale_memory",
                    "first_seen_turn": 15,
                    "last_seen_turn": 15,
                    "risk_contest": 0.5,
                }
            ],
            "c03_events": [
                {"turn": 18, "point": ["back", "hut", 14, 35]},
            ],
        }
        rep_back = evaluate_c03_snapshot(snap_back)
        hut_back = next(a for a in rep_back.village_actions if a.action_id == "hut_14_35")
        self.assertTrue(hut_back.feasible)
        self.assertEqual(hut_back.score, 9.00)

        # 3) Turn 19: `gone` (`on_return` or `in_sight`) -> immediately excluded (0.00)
        for detail in ("on_return", "in_sight"):
            snap_gone = {
                "turn": 19,
                "villages": [
                    {
                        "coord": [14, 35],
                        "distance": 1,
                        "source_type": "direct_vision",
                        "first_seen_turn": 15,
                        "last_seen_turn": 18,
                    }
                ],
                "c03_events": [
                    {"turn": 19, "point": ["gone", "hut", 14, 35, detail]},
                ],
            }
            rep_gone = evaluate_c03_snapshot(snap_gone)
            hut_gone = next(a for a in rep_gone.village_actions if a.action_id == "hut_14_35")
            self.assertFalse(hut_gone.feasible)
            self.assertEqual(hut_gone.score, 0.00)

    def test_work_science_clears_uncertainty_and_updates_score(self) -> None:
        candidates = [
            ChoiceCandidate("writing", "문자", "domestic", 50, 5.0, 24, boosted=True),
            ChoiceCandidate("archer", "궁수", "military", 60, 10.0, 22),
        ]
        snap_with_work = {
            "turn": 17,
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
                }
            ],
            "c03_events": [
                {"turn": 17, "tip": [15, 25, "matched"]},
                {"turn": 17, "work": ["캠퍼스", 1, "site"], "coord": [15, 25]},
            ],
        }
        report = evaluate_c03_snapshot(
            snap_with_work, speed="online", difficulty="emperor", candidates=candidates
        )
        # Writing gets base 24 + campus(3.0 + work_science 1.0 = 4.0) = 28 / 3 = 9.33
        writing = next(c for c in report.early_choices if c.choice_id == "writing")
        self.assertEqual(writing.score, 9.33)
        # Tooltip science 1 collected -> uncertainty warning for missing science is GONE
        self.assertFalse(any("툴팁 과학/진행률 미수집" in u for u in report.uncertainties))
        self.assertIn("tip(15,25): matched", report.tip_diagnostics)

    def test_pantheon_open_then_chosen_null_transition(self) -> None:
        # 1) Chooser open with C04 [[idx, name], ...]
        snap_open = {
            "turn": 16,
            "pantheon": {
                "horizon": 30,
                "planned_mil_prod": 240,
                "districts": [
                    {"owner": "self", "district_type": "campus", "has_library": True, "active_start_turn": 11},
                    {"owner": "scotland", "district_type": "campus", "has_library": True, "active_start_turn": 1},
                ],
            },
            "c03_events": [
                {"turn": 16, "pantheon": [[1, "신성의 반짝임"], [2, "대장간의 신"]]},
            ],
        }
        rep_open = evaluate_c03_snapshot(snap_open, goal="science")
        self.assertEqual(len(rep_open.pantheon_results), 2)
        self.assertEqual(rep_open.pantheon_results[0].pantheon_id, "god_of_the_forge")
        self.assertIsNone(rep_open.pantheon_why)

        # 2) Pantheon chosen -> pantheon: null, why: chosen + pantheon_chosen
        snap_chosen = {
            "turn": 16,
            "c03_events": [
                {"turn": 16, "pantheon": None, "why": "chosen"},
                {"turn": 16, "pantheon_chosen": [1, "신성의 반짝임"]},
            ],
        }
        rep_chosen = evaluate_c03_snapshot(snap_chosen, goal="science")
        self.assertEqual(rep_chosen.pantheon_results, ())
        self.assertEqual(rep_chosen.pantheon_why, "chosen")
        self.assertEqual(rep_chosen.chosen_pantheon, (1, "신성의 반짝임"))
        self.assertTrue(any("why=chosen" in u for u in rep_chosen.uncertainties))


if __name__ == "__main__":
    unittest.main()