import unittest
from dataclasses import replace

from c03_adapter import adapt_c03_sites_to_facts
from evaluator import (ChoiceCandidate, ObservationFact, decay_factor, deduplicate_facts,
                       evaluate_early_choices)


class FogScoring(unittest.TestCase):
    def facts(self, direct=False, met=True, enabled=True, name="캠퍼스"):
        snapshot = dict(turn=18, contacts=[dict(civ_id="7", official_met=met)],
                        events=[dict(turn=16, work=[7, 15, 25, name, 1, "fog_tooltip"])])
        if direct:
            snapshot["sites"] = [dict(owner="7", coord=[15, 25], district="CAMPUS")]
            snapshot["events"].append(dict(turn=18, work=[7, 15, 25, name, 1, "site"]))
        facts, _, _ = adapt_c03_sites_to_facts(snapshot, allow_fog_tooltip=enabled)
        # G06 compares construction alone, keeping diplomacy constant.
        return [f for f in facts if f.fact_key != "official_contact"]

    def scores(self, facts, difficulty="emperor", enabled=True):
        prod, science, cost = (9.5, 3.5, 110) if difficulty == "emperor" else (8.5, 4, 80)
        choices = [ChoiceCandidate("archer", "궁수", "military", 60, prod, 22),
                   ChoiceCandidate("settler", "개척자", "domestic", cost, prod, 36),
                   ChoiceCandidate("writing", "문자", "domestic", 50, science, 24, boosted=True)]
        results = evaluate_early_choices(current_turn=18, speed="online", difficulty=difficulty,
                                         candidates=choices, observations=facts,
                                         allow_fog_tooltip=enabled)
        return {c.choice_id: c for c in results}

    def test_examples(self):
        for difficulty, expected in [
            ("emperor", [(5.78, 6, 4.80), (6.46, 6, 5.32), (6.83, 6, 5.60)]),
            ("immortal", [(6.32, 7.20, 6), (7.07, 7.20, 6.65), (7.47, 7.20, 7)])]:
            for facts, scores in zip([[], self.facts(), self.facts(True)], expected):
                result = self.scores(facts, difficulty)
                self.assertEqual(tuple(result[k].score for k in ("archer", "settler", "writing")), scores)
        promoted, = self.facts(True)
        self.assertEqual((promoted.first_seen_turn, promoted.last_seen_turn), (16, 18))

    def test_priority(self):
        direct, = self.facts(True)
        fog = replace(self.facts()[0], last_seen_turn=18)
        for ordered in ([direct, fog], [fog, direct]):
            self.assertEqual(deduplicate_facts(ordered), [direct])

    def test_policy(self):
        self.assertEqual([decay_factor("fog_tooltip", 16 + dt, 16) for dt in (0, 1, 2, 7, 20)],
                         [.85, .75, .65, .20, .20])
        self.assertFalse(self.facts(met=False))
        self.assertFalse(self.facts(enabled=False))
        self.assertEqual(self.scores(self.facts(), enabled=False), self.scores([]))
        fact = ObservationFact("7:15,25", "district:CAMPUS:under_construction",
                               "fog_tooltip", 18, 18, modifiers={"archer": 100, "writing": -100},
                               invalidates=("archer",))
        result = self.scores([fact])
        self.assertTrue(result["archer"].feasible)
        self.assertEqual(result["archer"].delta_v_obs, 8.5)
        self.assertEqual(result["writing"].delta_v_obs, -8.5)
        self.assertEqual(self.scores([replace(fact, last_seen_turn=19)]), self.scores([]))

    def test_wonder(self):
        from evaluator import weighted_modifier
        fact, = self.facts(name="피라미드")
        # G06.1 extends the fog cap to wonders. Direct competition retains -66.
        self.assertEqual(weighted_modifier(fact, "pyramids", 18), -8.5)
        direct = replace(fact, source_type="direct_vision", last_seen_turn=18)
        self.assertEqual(weighted_modifier(direct, "pyramids", 18), -66)
