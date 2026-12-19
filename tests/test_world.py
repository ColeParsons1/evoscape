import random
import unittest

from evoscape.creatures import Genome, Physiology, TRAIT_RANGES
from evoscape.world import FoodGrid


class FoodGridTests(unittest.TestCase):
    def test_regrowth_never_exceeds_capacity(self):
        g = FoodGrid(20, 15, capacity=1.0, growth_rate=0.5, spore=0.05, initial_fill=0.9)
        for _ in range(200):
            g.regrow()
            self.assertTrue(all(f <= k + 1e-12 for f, k in zip(g.food, g.capacity)))
        self.assertAlmostEqual(g.total(), sum(g.capacity), places=9)

    def test_patchy_capacity_caps_each_cell(self):
        g = FoodGrid(30, 20, capacity=2.0, growth_rate=0.3, patchiness=1.0, seed=4)
        self.assertLess(min(g.capacity), max(g.capacity))
        for _ in range(300):
            g.regrow()
        for f, k in zip(g.food, g.capacity):
            self.assertLessEqual(f, k + 1e-12)
            self.assertLessEqual(k, 2.0 + 1e-12)

    def test_logistic_growth_shape(self):
        g = FoodGrid(1, 1, capacity=1.0, growth_rate=0.2, spore=0.0, initial_fill=0.1)
        prev, deltas = g.food[0], []
        for _ in range(60):
            g.regrow()
            deltas.append(g.food[0] - prev)
            prev = g.food[0]
        self.assertTrue(all(d >= 0 for d in deltas))
        peak = deltas.index(max(deltas))
        self.assertTrue(0 < peak < 59)           # growth accelerates then slows
        self.assertGreater(g.food[0], 0.99)

    def test_spore_lets_bare_cells_recover(self):
        g = FoodGrid(2, 2, capacity=1.0, growth_rate=0.1, spore=0.01, initial_fill=0.0)
        for _ in range(100):
            g.regrow()
        self.assertGreater(min(g.food), 0.1)

    def test_rejects_out_of_range_parameters(self):
        for kw in ({"initial_fill": 1.5}, {"initial_fill": -0.1}, {"growth_rate": -0.1},
                   {"spore": -1}, {"capacity": -2}, {"patchiness": 1.2}):
            with self.assertRaises(ValueError, msg=kw):
                FoodGrid(4, 4, **kw)

    def test_seasonal_growth_rate_cycles(self):
        g = FoodGrid(2, 2, growth_rate=0.1, season_period=8, season_amplitude=0.5)
        rates = []
        for _ in range(9):
            rates.append(round(g.current_growth_rate(), 9))
            g.regrow()
        self.assertEqual(rates[0], 0.1)
        self.assertEqual(rates[2], 0.15)       # summer peak at a quarter period
        self.assertEqual(rates[6], 0.05)       # winter trough
        self.assertEqual(rates[8], rates[0])
        flat = FoodGrid(2, 2, growth_rate=0.1)
        flat.regrow()
        self.assertEqual(flat.current_growth_rate(), 0.1)

    def test_winter_slows_regrowth(self):
        def regrown(start):
            g = FoodGrid(1, 1, growth_rate=0.2, spore=0.0, initial_fill=0.2,
                         season_period=100, season_amplitude=1.0)
            g.time = start
            for _ in range(10):
                g.regrow()
            return g.food[0]
        self.assertGreater(regrown(20), regrown(70) + 0.05)   # summer vs winter

    def test_take_is_bounded(self):
        g = FoodGrid(3, 3, capacity=1.0, initial_fill=0.4)
        i = g.index(4, -1)  # wraps
        self.assertEqual(i, g.index(1, 2))
        self.assertAlmostEqual(g.take(i, 1.0), 0.4)
        self.assertEqual(g.take(i, 1.0), 0.0)


class GenomeTests(unittest.TestCase):
    def test_mutation_is_seeded_and_clamped(self):
        a = Genome(4.0, 8.0, 3.0, 3.0).mutate(random.Random(1), sigma=1.0)
        b = Genome(4.0, 8.0, 3.0, 3.0).mutate(random.Random(1), sigma=1.0)
        self.assertEqual(a, b)
        for name, v in a.as_dict().items():
            lo, hi = TRAIT_RANGES[name]
            self.assertTrue(lo <= v <= hi)

    def test_costs_scale_with_traits(self):
        p = Physiology()
        small, big = Genome(size=0.5), Genome(size=2.0)
        self.assertLess(p.basal_cost(small), p.basal_cost(big))
        self.assertLess(p.move_cost(small, 1.0), p.move_cost(big, 1.0))
        self.assertAlmostEqual(p.move_cost(small, 2.0), 4 * p.move_cost(small, 1.0))
        self.assertLess(p.sensing_cost(Genome(sense=1)), p.sensing_cost(Genome(sense=4)))
        self.assertLess(p.basal_cost(Genome(metabolism=0.5)), p.basal_cost(Genome(metabolism=2)))
        self.assertGreater(p.max_energy(big), p.max_energy(small))


if __name__ == "__main__":
    unittest.main()
