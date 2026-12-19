"""Evolution analytics: trait means over time and per generation."""

import math

from .creatures import TRAITS

__all__ = ["Stats", "mean_sd", "selection_differential", "bimodality"]

BIMODAL_THRESHOLD = 5.0 / 9.0   # Sarle's coefficient of a uniform distribution


def mean_sd(values):
    n = len(values)
    if not n:
        return (float("nan"), float("nan"))
    m = sum(values) / n
    var = sum((v - m) ** 2 for v in values) / n
    return (m, math.sqrt(var))


def selection_differential(values, fitness):
    """Standardised selection differential: cov(z, w) / (mean(w) * sd(z)).

    ``values`` are trait values, ``fitness`` the matching offspring counts.
    It is the shift in trait mean, in trait standard deviations, that
    selection makes within one generation (Lande & Arnold).  ``nan`` when it
    is undefined (fewer than two lives, no offspring, or no trait variance).
    """
    n = len(values)
    if n < 2 or n != len(fitness):
        return float("nan")
    mz, sz = mean_sd(values)
    mw = sum(fitness) / float(n)
    if mw <= 0 or sz <= 0:
        return float("nan")
    cov = sum((z - mz) * (w - mw) for z, w in zip(values, fitness)) / n
    return cov / (mw * sz)


def bimodality(values):
    """Sarle's bimodality coefficient ``(g^2 + 1) / (k + 3 (n-1)^2 / ((n-2)(n-3)))``.

    ``g`` is the sample skewness and ``k`` the sample excess kurtosis (both
    bias-corrected).  A normal distribution scores 1/3; values above 5/9 (a
    uniform distribution) suggest two or more modes, the first hint of a
    population splitting into morphs.  ``nan`` for fewer than 4 values or no
    variance.
    """
    n = len(values)
    if n < 4:
        return float("nan")
    m = sum(values) / float(n)
    m2 = sum((v - m) ** 2 for v in values) / n
    if m2 <= 0:
        return float("nan")
    m3 = sum((v - m) ** 3 for v in values) / n
    m4 = sum((v - m) ** 4 for v in values) / n
    g = m3 / m2 ** 1.5 * math.sqrt(n * (n - 1)) / (n - 2)
    k = ((n + 1) * (m4 / m2 ** 2 - 3) + 6) * (n - 1) / float((n - 2) * (n - 3))
    return (g * g + 1) / (k + 3.0 * (n - 1) ** 2 / ((n - 2) * (n - 3)))


class Stats(object):
    """Simulation observer collecting time series and generation tables.

    * ``series`` -- one row every ``sample_every`` ticks with population,
      standing food, births/deaths/kills so far and mean/sd of every trait.
    * ``generations`` -- for every generation number, the count of creatures
      born into it and the mean of each trait at birth.
    * ``lives`` -- one record per finished life: traits, offspring count,
      age at death and cause, the raw material for fitness measurements.
    """

    def __init__(self, sample_every=10):
        self.sample_every = int(sample_every)
        self.series = []
        self._gen = {}
        self.deaths_by_cause = {}
        self.lives = []
        self._offspring = {}

    def attach(self, sim):
        sim.observers.append(self)
        for c in sim.creatures:          # founders are generation 0
            self.on_birth(c)
        self._sample(sim)
        return self

    def on_birth(self, c):
        if c.parent is not None:
            self._offspring[c.parent] = self._offspring.get(c.parent, 0) + 1
        row = self._gen.get(c.generation)
        if row is None:
            row = self._gen[c.generation] = [0, [0.0] * len(TRAITS)]
        row[0] += 1
        for i, v in enumerate(c.genome.as_tuple()):
            row[1][i] += v

    def on_death(self, c, cause):
        self.deaths_by_cause[cause] = self.deaths_by_cause.get(cause, 0) + 1
        self.lives.append({"traits": c.genome.as_tuple(),
                           "offspring": self._offspring.pop(c.id, 0),
                           "age": c.age, "cause": cause, "generation": c.generation,
                           "born": c.born})

    def fitness_landscape(self, trait, groups=5):
        """Mean offspring per life for equal-sized trait groups (quantiles).

        Lives are sorted by ``trait`` and split into ``groups`` groups of
        (nearly) equal size.  Returns ``[(trait_lo, trait_hi, lives,
        mean_offspring), ...]`` from the lowest group to the highest; a rising
        profile means larger trait values left more offspring.
        """
        i = TRAITS.index(trait)
        ranked = sorted(self.lives, key=lambda r: r["traits"][i])
        n = len(ranked)
        out = []
        for g in range(groups):
            part = ranked[g * n // groups:(g + 1) * n // groups]
            if not part:
                continue
            out.append((part[0]["traits"][i], part[-1]["traits"][i], len(part),
                        sum(r["offspring"] for r in part) / float(len(part))))
        return out

    def selection_differentials(self, since_tick=0):
        """Per-trait standardised selection differential over finished lives.

        Lives of creatures born before ``since_tick`` are skipped, so the
        founders' artificial start can be excluded.
        """
        lives = [r for r in self.lives if r["born"] >= since_tick]
        w = [r["offspring"] for r in lives]
        return dict((name, selection_differential([r["traits"][i] for r in lives], w))
                    for i, name in enumerate(TRAITS))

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
            row[name + "_bc"] = bimodality(list(col))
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

    def series_columns(self):
        cols = ["tick", "population", "food", "births", "deaths", "kills"]
        for name in TRAITS:
            cols += [name, name + "_sd"]
        return cols

    def write_csv(self, path):
        """Write the sampled time series (one row per sample) as CSV."""
        import csv
        cols = self.series_columns()
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for row in self.series:
                w.writerow(["" if row[c] != row[c] else
                            (round(row[c], 6) if isinstance(row[c], float) else row[c])
                            for c in cols])
        return len(self.series)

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
        bc = [(t, last[t + "_bc"]) for t in TRAITS if last[t + "_bc"] == last[t + "_bc"]]
        if bc:
            lines.append("bimodality at the end (>%.3f hints at morphs): %s" % (
                BIMODAL_THRESHOLD, "  ".join("%s %.2f%s" % (t, v, "*" if v > BIMODAL_THRESHOLD else "")
                                             for t, v in bc)))
        sel = self.selection_differentials()
        if self.lives:
            lines.append("selection differential over %d finished lives (SD units): %s" % (
                len(self.lives), "  ".join("%s %+.2f" % (t, sel[t]) for t in TRAITS)))
        return lines
