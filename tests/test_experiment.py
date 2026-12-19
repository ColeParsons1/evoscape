import unittest

from evoscape import experiment


def fake(values):
    return [(i, dict(zip(("speed", "sense", "metabolism", "size"), v)))
            for i, v in enumerate(values)]


class VerdictTests(unittest.TestCase):
    def test_consistent_large_shift_is_selection(self):
        obs = fake([(20, 1, -30, 5), (25, -2, -28, -4), (30, 2, -35, 6)])
        neu = fake([(1, 0, -2, 1), (-2, 1, 1, -1), (0, -1, 0, 0)])
        v = experiment.drift_verdicts(obs, neu)
        self.assertEqual(v["speed"]["verdict"], "selection")
        self.assertEqual(v["metabolism"]["verdict"], "selection")
        self.assertEqual(v["sense"]["verdict"], "drift")     # small and mixed sign
        self.assertEqual(v["size"]["verdict"], "drift")      # mixed sign
        self.assertEqual(v["speed"]["same_direction"], 3)
        self.assertAlmostEqual(v["speed"]["observed_mean"], 25.0)

    def test_shift_inside_wide_drift_envelope_is_drift(self):
        obs = fake([(10, 0, 0, 0), (12, 0, 0, 0)])
        neu = fake([(15, 0, 0, 0), (-15, 0, 0, 0), (5, 0, 0, 0)])
        self.assertEqual(experiment.drift_verdicts(obs, neu)["speed"]["verdict"], "drift")

    def test_extinct_replicates_are_skipped_but_some_must_survive(self):
        obs = fake([(20, 0, 0, 0)]) + [(9, None)]
        neu = fake([(0, 0, 0, 0), (1, 0, 0, 0)])
        self.assertEqual(experiment.drift_verdicts(obs, neu)["speed"]["replicates"], 1)
        with self.assertRaises(ValueError):
            experiment.drift_verdicts([(1, None)], neu)


class ShiftTests(unittest.TestCase):
    def test_trait_shift_matches_a_manual_run(self):
        from evoscape import make_scenario
        shift = experiment.trait_shift("rich", 2, 60)
        sim = make_scenario("rich", seed=2)
        a = sim.trait_means()
        b = sim.run(60).trait_means()
        self.assertAlmostEqual(shift["size"], 100 * (b["size"] - a["size"]) / a["size"])


if __name__ == "__main__":
    unittest.main()
