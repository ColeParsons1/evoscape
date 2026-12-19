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


class PermutationTests(unittest.TestCase):
    def test_exact_test_on_separated_groups(self):
        # 3 vs 3 fully separated: only the observed split and its mirror are as extreme
        self.assertAlmostEqual(experiment.permutation_p([10, 11, 12], [0, 1, 2]), 2 / 20.0)

    def test_identical_groups_give_p_one(self):
        self.assertEqual(experiment.permutation_p([1, 2, 3], [1, 2, 3]), 1.0)

    def test_sampled_test_is_seeded_and_close_to_exact(self):
        a, b = [5, 6, 7, 8, 9, 6, 7], [1, 2, 3, 4, 5, 2, 3]
        exact = experiment.permutation_p(a, b)
        approx = experiment.permutation_p(a, b, limit=2000, seed=3)
        self.assertEqual(approx, experiment.permutation_p(a, b, limit=2000, seed=3))
        self.assertAlmostEqual(approx, exact, delta=0.01)

    def test_verdicts_carry_p_values(self):
        v = experiment.drift_verdicts(fake([(20, 0, 0, 0), (25, 0, 0, 0)]),
                                      fake([(0, 0, 0, 0), (1, 0, 0, 0)]))
        self.assertAlmostEqual(v["speed"]["p_value"], 2 / 6.0)


class ShiftTests(unittest.TestCase):
    def test_trait_shift_matches_a_manual_run(self):
        from evoscape import make_scenario
        shift = experiment.trait_shift("rich", 2, 60)
        sim = make_scenario("rich", seed=2)
        a = sim.trait_means()
        b = sim.run(60).trait_means()
        self.assertAlmostEqual(shift["size"], 100 * (b["size"] - a["size"]) / a["size"])


class ReplicatedSelectionTest(unittest.TestCase):
    """The headline scored experiment: sparse food selects for fast, small,
    thrifty bodies in every seed, beyond what the neutral control drifts."""

    def test_sparse_selection_beats_drift_in_all_seeds(self):
        res = experiment.run_experiment("sparse", [1, 2, 3], 800)
        v = res["verdicts"]
        for trait, sign in (("speed", 1), ("metabolism", -1), ("size", -1)):
            self.assertEqual(v[trait]["verdict"], "selection", (trait, v[trait]))
            self.assertEqual(v[trait]["same_direction"], 3)
            self.assertGreater(sign * v[trait]["observed_mean"], 10.0)
            self.assertLess(abs(v[trait]["neutral_mean"]), 10.0)


class CliTests(unittest.TestCase):
    def test_seed_specs(self):
        from evoscape.cli import _seeds
        self.assertEqual(_seeds("3"), [1, 2, 3])
        self.assertEqual(_seeds("4-6"), [4, 5, 6])
        self.assertEqual(_seeds("2,9"), [2, 9])

    def test_experiment_command_prints_verdicts(self):
        import contextlib, io, json
        from evoscape.cli import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["experiment", "--scenario", "rich", "--seeds", "2", "--ticks", "30"])
        self.assertEqual(rc, 0)
        text = out.getvalue()
        self.assertIn("observed vs neutral control", text)
        self.assertEqual(text.count("neutral  seed"), 2)
        self.assertEqual(sum(1 for line in text.splitlines()
                             if line.rstrip().endswith(("selection", "drift"))), 4)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["experiment", "--scenario", "rich", "--seeds", "1", "--ticks", "10", "--json"])
        doc = json.loads(out.getvalue())
        self.assertEqual(sorted(doc["verdicts"]), ["metabolism", "sense", "size", "speed"])


if __name__ == "__main__":
    unittest.main()
