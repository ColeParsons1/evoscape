import unittest

from evoscape import Genome, Physiology, Simulation, Stats, make_scenario
from evoscape.creatures import Creature


class EnergyAccountingTests(unittest.TestCase):
    def assertBalanced(self, sim):
        self.assertAlmostEqual(sim.total_energy(), sim.expected_energy(), delta=1e-6)

    def test_ledger_balances_every_tick_with_predation(self):
        sim = make_scenario("meadow", seed=3)
        for _ in range(150):
            sim.step()
            self.assertBalanced(sim)
            self.assertTrue(all(c.energy >= 0 for c in sim.creatures))
        self.assertGreater(sim.ledger.food_eaten, 0)
        self.assertGreater(sim.births, 0)

    def test_ledger_balances_through_seasons(self):
        sim = make_scenario("seasonal", seed=2)
        sim.run(250)
        self.assertBalanced(sim)
        self.assertEqual(sim.food.time, 250)

    def test_ledger_balances_without_predation(self):
        sim = make_scenario("rich", seed=2)
        sim.run(200)
        self.assertBalanced(sim)
        self.assertEqual(sim.kills, 0)
        self.assertEqual(sim.ledger.predation_gain, 0.0)

    def test_food_removed_equals_food_eaten(self):
        sim = Simulation(20, 20, population=30, seed=5, predation=False,
                         food={"growth_rate": 0.0, "spore": 0.0, "initial_fill": 1.0})
        before = sim.food.total()
        sim.run(40)
        eaten = sim.ledger.food_eaten / sim.phys.food_energy
        self.assertAlmostEqual(before - sim.food.total(), eaten, places=6)

    def test_starving_creature_dies_with_zero_energy(self):
        sim = Simulation(10, 10, population=0, seed=1, predation=False,
                         food={"capacity": 0.0, "spore": 0.0})
        sim._spawn(Genome(), 5.0, 5.0, 0.2, 0, None)
        sim.initial_energy = sim.total_energy()
        sim.run(50)
        self.assertEqual(sim.population(), 0)
        self.assertEqual(sim.deaths, 1)
        self.assertAlmostEqual(sim.expected_energy(), 0.0, places=9)

    def test_reproduction_splits_energy_and_charges_birth_cost(self):
        phys = Physiology()
        sim = Simulation(10, 10, population=0, seed=1, predation=False, physiology=phys,
                         food={"capacity": 0.0, "spore": 0.0})
        parent = sim._spawn(Genome(), 5.0, 5.0, phys.max_energy(Genome()), 0, None)
        sim.initial_energy = sim.total_energy()
        sim.step()
        self.assertEqual(sim.population(), 2)
        child = [c for c in sim.creatures if c is not parent][0]
        self.assertEqual(child.parent, parent.id)
        self.assertEqual(child.generation, 1)
        self.assertAlmostEqual(child.energy, parent.energy)
        self.assertGreater(sim.ledger.birth_cost, 0)
        self.assertAlmostEqual(sim.total_energy(), sim.expected_energy(), places=9)

    def test_predator_eats_smaller_creature(self):
        sim = Simulation(10, 10, population=0, seed=1, physiology=Physiology(),
                         food={"capacity": 0.0, "spore": 0.0})
        big = sim._spawn(Genome(speed=0.5, size=2.0), 5.0, 5.0, 3.0, 0, None)
        small = sim._spawn(Genome(speed=0.1, size=1.0), 5.3, 5.0, 2.0, 0, None)
        sim.initial_energy = sim.total_energy()
        sim.step()
        self.assertEqual(sim.kills, 1)
        self.assertFalse(small.alive)
        self.assertIn(big, sim.creatures)
        self.assertGreater(sim.ledger.predation_gain, 0)
        self.assertAlmostEqual(sim.total_energy(), sim.expected_energy(), places=9)


class ForagingTests(unittest.TestCase):
    def test_best_food_cell_wins_regardless_of_food_energy(self):
        for food_energy in (1.0, 2.0, 0.5):
            phys = Physiology(food_energy=food_energy)
            sim = Simulation(12, 12, population=0, seed=1, predation=False, physiology=phys,
                             food={"capacity": 1.0, "initial_fill": 0.0, "spore": 0.0})
            c = sim._spawn(Genome(sense=4.0), 5.5, 5.5, 1.0, 0, None)
            sim.food.food[sim.food.index(6, 5)] = 0.3    # near, small: score 0.3 / 2
            sim.food.food[sim.food.index(8, 5)] = 1.0    # far, rich:   score 1.0 / 4
            target, score = sim._find_food(c)
            self.assertEqual(target, (8.5, 5.5), food_energy)
            self.assertAlmostEqual(score, 0.25 * food_energy)


class PredationBoundaryTests(unittest.TestCase):
    def test_exact_size_ratio_can_eat_and_just_below_cannot(self):
        for big_size, expect in ((1.35, 1), (1.3499, 0)):
            sim = Simulation(10, 10, population=0, seed=1,
                             food={"capacity": 0.0, "spore": 0.0})
            big = sim._spawn(Genome(speed=0.5, size=big_size), 5.0, 5.0, 3.0, 0, None)
            sim._spawn(Genome(speed=0.1, size=1.0), 5.3, 5.0, 2.0, 0, None)
            self.assertEqual(sim.phys.can_eat(big, sim.creatures[1]), bool(expect))
            sim.step()
            self.assertEqual(sim.kills, expect, big_size)


class NeutralControlTests(unittest.TestCase):
    def test_bodies_are_the_founder_but_genomes_still_mutate(self):
        sim = make_scenario("rich", seed=3, neutral=True)
        sim.run(120)
        self.assertGreater(sim.births, 0)
        self.assertTrue(all(c.pheno is sim.founder for c in sim.creatures))
        self.assertGreater(len(set(c.genome.as_tuple() for c in sim.creatures)), 10)
        self.assertAlmostEqual(sim.total_energy(), sim.expected_energy(), delta=1e-6)

    def test_genome_has_no_effect_on_a_neutral_body(self):
        def stride(neutral):
            sim = Simulation(20, 20, population=0, seed=1, predation=False, neutral=neutral,
                             food={"capacity": 0.0, "spore": 0.0})
            c = sim._spawn(Genome(speed=3.0, sense=6.0, size=2.5), 10.0, 10.0, 3.0, 0, None)
            sim.initial_energy = sim.total_energy()
            sim.step()
            return 3.0 - c.energy
        spent_neutral, spent_real = stride(True), stride(False)
        founder = Genome()
        phys = Physiology()
        expected = phys.idle_cost(founder) + phys.move_cost(founder, founder.speed)
        self.assertAlmostEqual(spent_neutral, expected)
        self.assertGreater(spent_real, 2 * spent_neutral)

    def test_neutral_flag_off_is_the_default_history(self):
        a = make_scenario("meadow", seed=5).run(60)
        b = make_scenario("meadow", seed=5, neutral=False).run(60)
        self.assertEqual([(c.x, c.energy) for c in a.creatures],
                         [(c.x, c.energy) for c in b.creatures])


class FitnessTests(unittest.TestCase):
    def test_selection_differential_formula(self):
        from evoscape.stats import selection_differential
        # offspring rise with the trait: positive; z sd = 1, cov = 1, mean w = 2
        self.assertAlmostEqual(selection_differential([1.0, 3.0], [1, 3]), 0.5)
        self.assertAlmostEqual(selection_differential([1.0, 3.0], [3, 1]), -0.5)
        nan = selection_differential([2.0, 2.0], [0, 4])
        self.assertTrue(nan != nan)
        nan = selection_differential([1.0, 2.0], [0, 0])
        self.assertTrue(nan != nan)

    def test_fitness_landscape_groups(self):
        stats = Stats()
        for z, w in [(0.5, 0), (0.6, 1), (1.0, 1), (1.4, 2), (2.0, 3), (2.2, 3)]:
            stats.lives.append({"traits": (z, 1, 1, 1), "offspring": w})
        land = stats.fitness_landscape("speed", groups=3)
        self.assertEqual([r[2] for r in land], [2, 2, 2])
        self.assertEqual([r[3] for r in land], [0.5, 1.5, 3.0])
        self.assertEqual((land[0][0], land[-1][1]), (0.5, 2.2))
        self.assertEqual(Stats().fitness_landscape("size"), [])

    def test_offspring_are_credited_to_parents(self):
        sim = make_scenario("rich", seed=6)
        stats = Stats(sample_every=50).attach(sim)
        sim.run(200)
        credited = sum(r["offspring"] for r in stats.lives) + sum(stats._offspring.values())
        self.assertEqual(credited, sim.births)
        self.assertEqual(len(stats.lives), sim.deaths)
        sel = stats.selection_differentials()
        self.assertEqual(sorted(sel), ["metabolism", "sense", "size", "speed"])
        self.assertTrue(all(v == v for v in sel.values()))
        late = stats.selection_differentials(since_tick=100)
        self.assertNotEqual(late, sel)


class ParameterTests(unittest.TestCase):
    def test_rejects_bad_population_settings(self):
        for kw in ({"population": -1}, {"max_population": 0},
                   {"population": 50, "max_population": 10}):
            with self.assertRaises(ValueError, msg=kw):
                Simulation(10, 10, **kw)


class PopulationCapTests(unittest.TestCase):
    def test_cap_holds_and_blocked_births_are_counted(self):
        sim = make_scenario("rich", seed=1, max_population=130)
        for _ in range(80):
            sim.step()
            self.assertLessEqual(sim.population(), 130)
        self.assertGreater(sim.blocked_births, 0)
        self.assertAlmostEqual(sim.total_energy(), sim.expected_energy(), delta=1e-6)

    def test_cli_reports_blocked_births(self):
        import contextlib, io
        from evoscape.cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(["run", "--scenario", "rich", "--ticks", "40", "--max-population", "125"])
        self.assertIn("births blocked by the population cap (125):", buf.getvalue())

    def test_no_blocked_births_below_cap(self):
        self.assertEqual(make_scenario("sparse", seed=1).run(50).blocked_births, 0)


class BimodalityTests(unittest.TestCase):
    def test_reference_shapes(self):
        import random
        from evoscape.stats import bimodality, BIMODAL_THRESHOLD
        rng = random.Random(1)
        normal = [rng.gauss(0, 1) for _ in range(4000)]
        self.assertAlmostEqual(bimodality(normal), 1 / 3.0, delta=0.03)
        uniform = [rng.random() for _ in range(4000)]
        self.assertAlmostEqual(bimodality(uniform), BIMODAL_THRESHOLD, delta=0.03)
        morphs = [rng.gauss(0.6, 0.05) for _ in range(500)] + [rng.gauss(2.0, 0.1) for _ in range(500)]
        self.assertGreater(bimodality(morphs), 0.8)

    def test_undefined_cases(self):
        from evoscape.stats import bimodality
        for vals in ([], [1, 2, 3], [2, 2, 2, 2, 2]):
            b = bimodality(vals)
            self.assertTrue(b != b, vals)

    def test_samples_carry_bimodality(self):
        sim = make_scenario("rich", seed=1)
        stats = Stats(sample_every=10).attach(sim)
        sim.run(10)
        self.assertTrue(0 < stats.series[-1]["size_bc"] < 1)


class DeterminismTests(unittest.TestCase):
    def test_same_seed_same_history(self):
        a = make_scenario("meadow", seed=11).run(120)
        b = make_scenario("meadow", seed=11).run(120)
        sig = lambda s: [(c.id, round(c.x, 9), round(c.y, 9), round(c.energy, 9)) for c in s.creatures]
        self.assertEqual(sig(a), sig(b))
        c = make_scenario("meadow", seed=12).run(120)
        self.assertNotEqual(sig(a), sig(c))


class SelectionTests(unittest.TestCase):
    def test_mean_speed_rises_when_food_is_sparse(self):
        sim = make_scenario("sparse", seed=1)
        stats = Stats(sample_every=50).attach(sim)
        sim.run(1500)
        start = stats.series[0]["speed"]
        end = stats.series[-1]["speed"]
        self.assertGreater(sim.population(), 20)
        self.assertGreater(end, start + 0.1, "speed %.3f -> %.3f" % (start, end))
        gens = stats.generations
        self.assertGreater(gens[-1]["generation"], 5)
        late = [g for g in gens if g["count"] >= 10][-1]
        self.assertGreater(late["speed"], gens[0]["speed"])


class StatsTests(unittest.TestCase):
    def test_generation_counts_match_births(self):
        sim = make_scenario("rich", seed=4)
        stats = Stats(sample_every=10).attach(sim)
        sim.run(100)
        total = sum(g["count"] for g in stats.generations)
        self.assertEqual(total, 120 + sim.births)
        self.assertEqual(len(stats.series), 11)
        self.assertEqual(sum(stats.deaths_by_cause.values()), sim.deaths)


if __name__ == "__main__":
    unittest.main()
