"""The food landscape: a toroidal grid of plant biomass with logistic regrowth."""

import math
import random

__all__ = ["FoodGrid"]


class FoodGrid(object):
    """Plant food on a ``width x height`` torus.

    Each cell holds biomass in ``[0, capacity[cell]]``.  Every tick the biomass
    grows logistically, ``f += r * f * (1 - f / K)``, plus a tiny ``spore``
    term so grazed-out cells can recover.  ``fertility`` (0..1 per cell) scales
    the local carrying capacity, giving lush patches and barren stretches.

    Seasons: with ``season_period`` P > 0 the growth rate on tick t is
    ``r * (1 + A * sin(2 pi t / P))`` with ``A = season_amplitude`` (0..1),
    so food regrows fast in summer and barely at all in a deep winter.
    """

    def __init__(self, width, height, capacity=1.0, growth_rate=0.05, spore=0.002,
                 initial_fill=0.5, patchiness=0.0, seed=0, season_period=0,
                 season_amplitude=0.0):
        if width <= 0 or height <= 0:
            raise ValueError("world dimensions must be positive")
        if capacity < 0:
            raise ValueError("capacity must be >= 0, got %r" % capacity)
        if growth_rate < 0 or spore < 0:
            raise ValueError("growth_rate and spore must be >= 0")
        if not 0.0 <= initial_fill <= 1.0:
            raise ValueError("initial_fill must be between 0 and 1, got %r" % initial_fill)
        if not 0.0 <= patchiness <= 1.0:
            raise ValueError("patchiness must be between 0 and 1, got %r" % patchiness)
        if season_period < 0 or not 0.0 <= season_amplitude <= 1.0:
            raise ValueError("season_period must be >= 0 and season_amplitude in 0..1")
        self.season_period = int(season_period)
        self.season_amplitude = float(season_amplitude)
        self.time = 0
        self.width = int(width)
        self.height = int(height)
        self.growth_rate = float(growth_rate)
        self.spore = float(spore)
        n = self.width * self.height
        rng = random.Random(seed)
        if patchiness > 0:
            fert = self._patch_field(rng, patchiness)
        else:
            fert = [1.0] * n
        self.capacity = [capacity * f for f in fert]
        self.food = [k * initial_fill for k in self.capacity]

    def _patch_field(self, rng, patchiness):
        """Smooth random fertility map built from a few Gaussian bumps."""
        w, h = self.width, self.height
        bumps = [(rng.uniform(0, w), rng.uniform(0, h), rng.uniform(4, 10))
                 for _ in range(max(3, (w * h) // 600))]
        field = []
        for y in range(h):
            for x in range(w):
                v = 0.0
                for bx, by, r in bumps:
                    dx = min(abs(x - bx), w - abs(x - bx))
                    dy = min(abs(y - by), h - abs(y - by))
                    v += math.exp(-(dx * dx + dy * dy) / (2 * r * r))
                field.append(v)
        top = max(field) or 1.0
        return [(1 - patchiness) + patchiness * min(1.0, 1.6 * v / top) for v in field]

    # -- access -------------------------------------------------------------
    def index(self, x, y):
        return (int(y) % self.height) * self.width + (int(x) % self.width)

    def get(self, x, y):
        return self.food[self.index(x, y)]

    def total(self):
        return sum(self.food)

    def take(self, idx, amount):
        """Remove up to ``amount`` biomass from cell ``idx``; return what was taken."""
        avail = self.food[idx]
        got = amount if amount < avail else avail
        self.food[idx] = avail - got
        return got

    # -- dynamics -----------------------------------------------------------
    def current_growth_rate(self):
        """Growth rate for the coming regrowth step (seasonal if configured)."""
        if not self.season_period or not self.season_amplitude:
            return self.growth_rate
        phase = 2.0 * math.pi * self.time / self.season_period
        return self.growth_rate * (1.0 + self.season_amplitude * math.sin(phase))

    def regrow(self):
        r, s = self.current_growth_rate(), self.spore
        self.time += 1
        # one comprehension instead of an indexed loop; full cells (f == k)
        # would come out at exactly k anyway, so they skip the arithmetic
        self.food = [
            f if k <= 0.0 else k if f == k else
            (k if (g := f + (r * f * (1.0 - f / k) + s * k)) > k else g)
            for f, k in zip(self.food, self.capacity)
        ]
