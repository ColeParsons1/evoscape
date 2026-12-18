"""Evolution analytics: trait means over time and per generation."""

import math

from .creatures import TRAITS

__all__ = ["Stats", "mean_sd"]


def mean_sd(values):
    n = len(values)
    if not n:
        return (float("nan"), float("nan"))
    m = sum(values) / n
    var = sum((v - m) ** 2 for v in values) / n
    return (m, math.sqrt(var))


class Stats(object):
    """Simulation observer collecting time series and generation tables.

    * ``series`` -- one row every ``sample_every`` ticks with population,
      standing food, births/deaths/kills so far and mean/sd of every trait.
    * ``generations`` -- for every generation number, the count of creatures
      born into it and the mean of each trait at birth.
    """

    def __init__(self, sample_every=10):
        self.sample_every = int(sample_every)
        self.series = []
        self._gen = {}
        self.deaths_by_cause = {}

    def attach(self, sim):
        sim.observers.append(self)
        for c in sim.creatures:          # founders are generation 0
            self.on_birth(c)
        self._sample(sim)
        return self

    def on_birth(self, c):
        row = self._gen.get(c.generation)
        if row is None:
            row = self._gen[c.generation] = [0, [0.0] * len(TRAITS)]
        row[0] += 1
        for i, v in enumerate(c.genome.as_tuple()):
            row[1][i] += v

    def on_death(self, c, cause):
        self.deaths_by_cause[cause] = self.deaths_by_cause.get(cause, 0) + 1

    def on_tick(self, sim):
        if sim.tick_count % self.sample_every == 0:
            self._sample(sim)

    def _sample(self, sim):
        row = {"tick": sim.tick_count, "population": len(sim.creatures),
               "food": sim.food.total(), "births": sim.births, "deaths": sim.deaths,
               "kills": sim.kills}
        cols = list(zip(*[c.genome.as_tuple() for c in sim.creatures])) if sim.creatures else [()] * 4
        for name, col in zip(TRAITS, cols):
            m, sd = mean_sd(list(col))
            row[name] = m
            row[name + "_sd"] = sd
        self.series.append(row)

    @property
    def generations(self):
        """List of ``{"generation", "count", <trait means>}`` sorted by generation."""
        out = []
        for g in sorted(self._gen):
            n, sums = self._gen[g]
            row = {"generation": g, "count": n}
            for name, s in zip(TRAITS, sums):
                row[name] = s / n
            out.append(row)
        return out

    def trait_series(self, name):
        return [(r["tick"], r[name]) for r in self.series if r[name] == r[name]]

    def summary_lines(self):
        first, last = self.series[0], self.series[-1]
        lines = ["tick %d: population %d, food %.1f, births %d, deaths %d, kills %d" % (
            last["tick"], last["population"], last["food"], last["births"],
            last["deaths"], last["kills"])]
        for name in TRAITS:
            a, b = first[name], last[name]
            if b == b:
                lines.append("  %-10s %.3f -> %.3f  (%+.1f%%)" % (name, a, b, 100.0 * (b - a) / a))
            else:
                lines.append("  %-10s %.3f -> extinct" % (name, a))
        gens = self.generations
        lines.append("generations reached: %d" % gens[-1]["generation"])
        return lines
