"""Creature genomes, mutation and energy-cost model."""

import math

__all__ = ["Genome", "Creature", "Physiology", "TRAITS", "TRAIT_RANGES"]

TRAITS = ("speed", "sense", "metabolism", "size")

# hard limits applied after mutation
TRAIT_RANGES = {
    "speed": (0.1, 4.0),       # cells moved per tick (maximum)
    "sense": (0.5, 8.0),       # radius (cells) within which food/prey is noticed
    "metabolism": (0.3, 3.0),  # digestion rate multiplier; also raises idle burn
    "size": (0.4, 3.0),        # body size: bite, capacity, predation, cost scale
}


class Genome(object):
    """Four heritable traits.  Immutable; mutation returns a new genome."""

    __slots__ = TRAITS

    def __init__(self, speed=1.0, sense=2.0, metabolism=1.0, size=1.0):
        self.speed = float(speed)
        self.sense = float(sense)
        self.metabolism = float(metabolism)
        self.size = float(size)

    def as_tuple(self):
        return (self.speed, self.sense, self.metabolism, self.size)

    def as_dict(self):
        return dict(zip(TRAITS, self.as_tuple()))

    def mutate(self, rng, sigma=0.06):
        """Each trait is multiplied by ``exp(N(0, sigma))`` and clamped."""
        vals = []
        for name, v in zip(TRAITS, self.as_tuple()):
            lo, hi = TRAIT_RANGES[name]
            v *= math.exp(rng.gauss(0.0, sigma))
            vals.append(min(hi, max(lo, v)))
        return Genome(*vals)

    def __eq__(self, other):
        return isinstance(other, Genome) and self.as_tuple() == other.as_tuple()

    def __ne__(self, other):
        return not self.__eq__(other)

    def __repr__(self):
        return "Genome(speed=%.3f, sense=%.3f, metabolism=%.3f, size=%.3f)" % self.as_tuple()


class Physiology(object):
    """Tunable constants that turn traits into energy costs and capacities.

    Costs scale with body size, so bigger and faster bodies are more
    expensive to run:

    * basal burn  = ``basal * size**0.75 * metabolism``   (Kleiber-like)
    * movement    = ``move * size * distance**2``         (kinetic-energy-like)
    * sensing     = ``sense_cost * sense``
    * bite        = ``bite * size * metabolism`` biomass per tick
    * capacity    = ``capacity * size`` energy
    """

    def __init__(self, basal=0.03, move=0.008, sense_cost=0.006, bite=0.35,
                 food_energy=1.0, capacity=6.0, birth_fraction=0.8, birth_cost=0.3,
                 predation_ratio=1.35, predation_efficiency=0.6, max_age=400):
        self.basal = basal
        self.move = move
        self.sense_cost = sense_cost
        self.bite = bite
        self.food_energy = food_energy
        self.capacity = capacity
        self.birth_fraction = birth_fraction      # reproduce when energy >= this * capacity
        self.birth_cost = birth_cost              # energy lost per birth, scaled by child size
        self.predation_ratio = predation_ratio    # predator size must be >= ratio * prey size
        self.predation_efficiency = predation_efficiency
        self.max_age = max_age

    def basal_cost(self, g):
        return self.basal * (g.size ** 0.75) * g.metabolism

    def move_cost(self, g, distance):
        return self.move * g.size * distance * distance

    def sensing_cost(self, g):
        return self.sense_cost * g.sense

    def idle_cost(self, g):
        return self.basal_cost(g) + self.sensing_cost(g)

    def bite_size(self, g):
        return self.bite * g.size * g.metabolism

    def max_energy(self, g):
        return self.capacity * g.size

    def can_eat(self, predator, prey):
        return predator.pheno.size >= self.predation_ratio * prey.pheno.size


class Creature(object):
    __slots__ = ("id", "parent", "generation", "genome", "pheno", "x", "y", "heading",
                 "energy", "age", "alive", "kills", "born")

    def __init__(self, cid, genome, x, y, energy, generation=0, parent=None, heading=0.0, born=0):
        self.id = cid
        self.parent = parent
        self.generation = generation
        self.genome = genome
        self.pheno = genome      # the body that pays costs; differs only in neutral runs
        self.x = x
        self.y = y
        self.heading = heading
        self.energy = energy
        self.age = 0
        self.alive = True
        self.kills = 0
        self.born = born

    def __repr__(self):
        return "Creature(#%d gen %d E=%.2f %r)" % (self.id, self.generation, self.energy, self.genome)
