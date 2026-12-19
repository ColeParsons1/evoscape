"""The simulation loop: sense, move, eat, hunt, reproduce with mutation, die."""

import math
import random

from .creatures import Creature, Genome, Physiology
from .world import FoodGrid

__all__ = ["Simulation", "Ledger", "SCENARIOS", "make_scenario"]

_MAX_SENSE = 8
_OFFSETS = sorted(
    ((math.hypot(dx, dy), dx, dy)
     for dx in range(-_MAX_SENSE, _MAX_SENSE + 1)
     for dy in range(-_MAX_SENSE, _MAX_SENSE + 1)
     if math.hypot(dx, dy) <= _MAX_SENSE),
)
_BUCKET = 8  # spatial-hash bucket edge, in cells


class Ledger(object):
    """Running totals of every energy flow into and out of the creatures."""

    FIELDS = ("food_eaten", "predation_gain", "metabolic", "movement",
              "birth_cost", "prey_loss", "death_loss")

    def __init__(self):
        for f in self.FIELDS:
            setattr(self, f, 0.0)

    def inflow(self):
        return self.food_eaten + self.predation_gain

    def outflow(self):
        return (self.metabolic + self.movement + self.birth_cost
                + self.prey_loss + self.death_loss)

    def as_dict(self):
        return dict((f, getattr(self, f)) for f in self.FIELDS)


class Simulation(object):
    """A seeded, deterministic ecosystem run.

    Everything random goes through ``self.rng`` so a given seed and
    configuration always reproduce the same history.

    ``neutral=True`` is the drift control: genomes are still inherited and
    mutated exactly as usual, but every creature's body (its phenotype,
    ``c.pheno``) is the founder genome, so traits cannot affect survival or
    reproduction and any change in their means is drift.
    """

    def __init__(self, width=64, height=48, population=120, seed=1, physiology=None,
                 food=None, founder=None, founder_spread=0.12, predation=True,
                 max_population=1500, neutral=False):
        if population < 0:
            raise ValueError("population must be >= 0, got %r" % population)
        if max_population < 1:
            raise ValueError("max_population must be >= 1, got %r" % max_population)
        if population > max_population:
            raise ValueError("population %d exceeds max_population %d" % (population, max_population))
        self.rng = random.Random(seed)
        self.seed = seed
        self.width = width
        self.height = height
        self.phys = physiology or Physiology()
        food = dict(food or {})
        food.setdefault("seed", seed)
        self.food = FoodGrid(width, height, **food)
        self.predation = predation
        self.max_population = max_population
        self.ledger = Ledger()
        self.tick_count = 0
        self.next_id = 0
        self.creatures = []
        self.births = 0
        self.deaths = 0
        self.kills = 0
        self.blocked_births = 0
        self.observers = []
        self._block_keys = {}
        founder = founder or Genome()
        self.founder = founder
        self.neutral = bool(neutral)
        for _ in range(population):
            g = founder.mutate(self.rng, founder_spread)
            self._spawn(g, self.rng.uniform(0, width), self.rng.uniform(0, height),
                        0.5 * self.phys.max_energy(g), 0, None)
        self.initial_energy = self.total_energy()

    # -- bookkeeping ----------------------------------------------------------
    def _spawn(self, genome, x, y, energy, generation, parent):
        c = Creature(self.next_id, genome, x % self.width, y % self.height, energy,
                     generation, parent, self.rng.uniform(0, 2 * math.pi), self.tick_count)
        if self.neutral:
            c.pheno = self.founder
        self.next_id += 1
        self.creatures.append(c)
        for obs in self.observers:
            if hasattr(obs, "on_birth"):
                obs.on_birth(c)
        return c

    def total_energy(self):
        return sum(c.energy for c in self.creatures if c.alive)

    def expected_energy(self):
        """Creature energy implied by the ledger (should equal total_energy)."""
        return self.initial_energy + self.ledger.inflow() - self.ledger.outflow()

    def population(self):
        return len(self.creatures)

    def trait_means(self):
        n = len(self.creatures)
        if not n:
            return None
        sums = [0.0, 0.0, 0.0, 0.0]
        for c in self.creatures:
            t = c.genome.as_tuple()
            for i in range(4):
                sums[i] += t[i]
        return dict(zip(("speed", "sense", "metabolism", "size"), [s / n for s in sums]))

    # -- per-creature behaviour ---------------------------------------------
    def _spend(self, c, amount, field):
        paid = amount if amount < c.energy else c.energy
        c.energy -= paid
        setattr(self.ledger, field, getattr(self.ledger, field) + paid)
        return paid >= amount

    def _find_food(self, c):
        food, w, h = self.food.food, self.width, self.height
        cx, cy = int(c.x), int(c.y)
        sense = c.pheno.sense
        threshold = 0.25 * self.phys.bite_size(c.pheno)
        best, best_score = None, 0.0
        for d, dx, dy in _OFFSETS:
            if d > sense:
                break
            f = food[((cy + dy) % h) * w + (cx + dx) % w]
            if f > threshold:
                score = f / (1.0 + d)
                if score > best_score:
                    best_score, best = score, (cx + dx + 0.5, cy + dy + 0.5)
        # compare like with like while searching, then convert to energy so the
        # score can be weighed against prey (which is scored in energy too)
        return best, best_score * self.phys.food_energy

    def _neighbours(self, c, buckets):
        """Creatures in the 3x3 block of buckets around ``c`` (as one list)."""
        key = (int(c.x) // _BUCKET, int(c.y) // _BUCKET)
        keys = self._block_keys.get(key)
        if keys is None:
            bx, by = key
            nbx = (self.width + _BUCKET - 1) // _BUCKET
            nby = (self.height + _BUCKET - 1) // _BUCKET
            keys = []
            for ix in (bx - 1, bx, bx + 1):
                for iy in (by - 1, by, by + 1):
                    k = (ix % nbx, iy % nby)
                    if k not in keys:
                        keys.append(k)
            self._block_keys[key] = keys
        out = []
        get = buckets.get
        for k in keys:
            b = get(k)
            if b:
                out.extend(b)
        return out

    def _delta(self, ax, ay, bx, by):
        """Shortest toroidal displacement from a to b."""
        dx = (bx - ax + self.width / 2.0) % self.width - self.width / 2.0
        dy = (by - ay + self.height / 2.0) % self.height - self.height / 2.0
        return dx, dy

    def _find_prey(self, c, buckets):
        best, best_score = None, 0.0
        sense = c.pheno.sense
        size = c.pheno.size
        ratio = self.phys.predation_ratio
        eff = self.phys.predation_efficiency
        cx, cy, w, h = c.x, c.y, self.width, self.height
        hw, hh = w / 2.0, h / 2.0
        for o in self._neighbours(c, buckets):
            # same test as Physiology.can_eat, inlined: this is the hot loop
            if size < ratio * o.pheno.size or o is c or not o.alive:
                continue
            dx = (o.x - cx + hw) % w - hw
            dy = (o.y - cy + hh) % h - hh
            d = math.hypot(dx, dy)
            if d <= sense:
                score = o.energy * eff / (1.0 + d)
                if score > best_score:
                    best_score, best = score, o
        return best, best_score

    def _move(self, c, target):
        g = c.pheno
        if target is None:
            c.heading += self.rng.gauss(0.0, 0.5)
            dist = g.speed
            dx, dy = math.cos(c.heading) * dist, math.sin(c.heading) * dist
        else:
            dx, dy = self._delta(c.x, c.y, target[0], target[1])
            d = math.hypot(dx, dy)
            if d > g.speed:
                dx, dy = dx / d * g.speed, dy / d * g.speed
                dist = g.speed
            else:
                dist = d
            if dist > 0:
                c.heading = math.atan2(dy, dx)
        if dist <= 0:
            return
        cost = self.phys.move_cost(g, dist)
        if cost > c.energy:  # cannot afford the full stride: go as far as possible
            dist_ok = math.sqrt(c.energy / (self.phys.move * g.size)) if c.energy > 0 else 0.0
            scale = dist_ok / dist
            dx, dy, dist = dx * scale, dy * scale, dist_ok
            cost = self.phys.move_cost(g, dist)
        self._spend(c, cost, "movement")
        c.x = (c.x + dx) % self.width
        c.y = (c.y + dy) % self.height

    def _graze(self, c):
        cap = self.phys.max_energy(c.pheno)
        room = (cap - c.energy) / self.phys.food_energy
        if room <= 0:
            return
        want = min(self.phys.bite_size(c.pheno), room)
        got = self.food.take(self.food.index(c.x, c.y), want)
        c.energy += got * self.phys.food_energy
        self.ledger.food_eaten += got * self.phys.food_energy

    def _hunt(self, c, buckets):
        size = c.pheno.size
        ratio = self.phys.predation_ratio
        cx, cy, w, h = c.x, c.y, self.width, self.height
        hw, hh = w / 2.0, h / 2.0
        for o in self._neighbours(c, buckets):
            if size < ratio * o.pheno.size or o is c or not o.alive:
                continue
            dx = (o.x - cx + hw) % w - hw
            dy = (o.y - cy + hh) % h - hh
            if dx * dx + dy * dy <= 0.75 * 0.75:
                cap = self.phys.max_energy(c.pheno)
                gain = min(o.energy * self.phys.predation_efficiency, max(0.0, cap - c.energy))
                self.ledger.prey_loss += o.energy
                self.ledger.predation_gain += gain
                c.energy += gain
                o.energy = 0.0
                o.alive = False
                c.kills += 1
                self.kills += 1
                self._died(o, "eaten")
                return

    def _died(self, c, cause):
        self.deaths += 1
        for obs in self.observers:
            if hasattr(obs, "on_death"):
                obs.on_death(c, cause)

    def _reproduce(self, c):
        phys = self.phys
        if c.energy < phys.birth_fraction * phys.max_energy(c.pheno):
            return
        if len(self.creatures) + len(self._newborn) >= self.max_population:
            self.blocked_births += 1     # ready to breed but the world is full
            return
        child_genome = c.genome.mutate(self.rng)
        # in a neutral run every body is the founder's, child included
        cost = phys.birth_cost * (self.founder.size if self.neutral else child_genome.size)
        share = (c.energy - cost) / 2.0
        self.ledger.birth_cost += cost
        c.energy = share
        self._newborn.append((child_genome, c.x + self.rng.uniform(-0.5, 0.5),
                              c.y + self.rng.uniform(-0.5, 0.5), share,
                              c.generation + 1, c.id))
        self.births += 1

    # -- main loop -------------------------------------------------------------
    def step(self):
        self.tick_count += 1
        self.food.regrow()
        phys = self.phys
        buckets = {}
        if self.predation:
            for c in self.creatures:
                key = (int(c.x) // _BUCKET, int(c.y) // _BUCKET)
                buckets.setdefault(key, []).append(c)
        order = list(self.creatures)
        self.rng.shuffle(order)
        self._newborn = []
        for c in order:
            if not c.alive:
                continue
            c.age += 1
            self._spend(c, phys.basal_cost(c.pheno), "metabolic")
            self._spend(c, phys.sensing_cost(c.pheno), "metabolic")
            target, score = self._find_food(c)
            if self.predation:
                prey, pscore = self._find_prey(c, buckets)
                if prey is not None and pscore > score:
                    target = (prey.x, prey.y)
            self._move(c, target)
            self._graze(c)
            if self.predation:
                self._hunt(c, buckets)
            if c.energy <= 1e-9 or c.age > phys.max_age:
                self.ledger.death_loss += c.energy
                c.energy = 0.0
                c.alive = False
                self._died(c, "starved" if c.age <= phys.max_age else "old age")
                continue
            self._reproduce(c)
        self.creatures = [c for c in self.creatures if c.alive]
        for args in self._newborn:
            self._spawn(*args)
        self._newborn = []
        for obs in self.observers:
            if hasattr(obs, "on_tick"):
                obs.on_tick(self)

    def run(self, ticks, stop_when_extinct=True):
        for _ in range(ticks):
            if stop_when_extinct and not self.creatures:
                break
            self.step()
        return self


SCENARIOS = {
    "meadow": {
        "description": "Rich, patchy meadow with predation enabled.",
        "kwargs": {"width": 72, "height": 48, "population": 140,
                   "food": {"growth_rate": 0.04, "capacity": 1.0, "patchiness": 0.6}},
    },
    "sparse": {
        "description": "A few isolated food patches in a barren world: rewards fast foragers.",
        "kwargs": {"width": 64, "height": 48, "population": 120, "predation": False,
                   "food": {"growth_rate": 0.03, "capacity": 1.0, "spore": 0.001,
                            "initial_fill": 0.6, "patchiness": 1.0}},
    },
    "seasonal": {
        "description": "Patchy food whose regrowth swings with 400-tick seasons; no predators.",
        "kwargs": {"width": 64, "height": 48, "population": 120, "predation": False,
                   "food": {"growth_rate": 0.04, "capacity": 1.0, "patchiness": 0.6,
                            "season_period": 400, "season_amplitude": 0.9}},
    },
    "rich": {
        "description": "Abundant, fast-regrowing food without predators.",
        "kwargs": {"width": 64, "height": 48, "population": 120, "predation": False,
                   "food": {"growth_rate": 0.08, "capacity": 1.5}},
    },
}


def make_scenario(name, seed=1, **overrides):
    if name not in SCENARIOS:
        raise KeyError("unknown scenario %r (choose from %s)" % (name, ", ".join(sorted(SCENARIOS))))
    kwargs = dict(SCENARIOS[name]["kwargs"])
    kwargs.update(overrides)
    return Simulation(seed=seed, **kwargs)
