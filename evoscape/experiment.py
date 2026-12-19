"""Selection-vs-drift experiments: replicate a scenario across seeds, with a
neutral control run for every seed, and decide which trait shifts exceed drift."""

import math

from .creatures import TRAITS
from .sim import make_scenario

__all__ = ["trait_shift", "replicate", "drift_verdicts", "run_experiment"]


def trait_shift(scenario, seed, ticks, neutral=False):
    """Percent change of every trait mean over ``ticks`` (None if extinct)."""
    sim = make_scenario(scenario, seed=seed, neutral=neutral)
    start = sim.trait_means()
    sim.run(ticks)
    end = sim.trait_means()
    if end is None:
        return None
    return dict((t, 100.0 * (end[t] - start[t]) / start[t]) for t in TRAITS)


def replicate(scenario, seeds, ticks, neutral=False):
    """``[(seed, shifts_or_None), ...]`` for each seed."""
    return [(s, trait_shift(scenario, s, ticks, neutral)) for s in seeds]


def _mean_sd(values):
    n = len(values)
    m = sum(values) / float(n)
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0
    return m, sd


def drift_verdicts(observed, neutral, k=2.0):
    """Compare observed shifts with the neutral (drift-only) envelope.

    For each trait the drift envelope is ``|neutral mean| + k * neutral sd``
    over the neutral seeds.  A trait is called ``selection`` when the mean
    observed shift lies outside the envelope *and* every observed seed moved
    the same way; otherwise ``drift``.  Extinct replicates are skipped.
    Returns ``{trait: {...}}`` with the numbers behind each verdict.
    """
    obs = [s for _, s in observed if s]
    neu = [s for _, s in neutral if s]
    if not obs or not neu:
        raise ValueError("need at least one surviving observed and neutral replicate")
    out = {}
    for t in TRAITS:
        ov = [s[t] for s in obs]
        nv = [s[t] for s in neu]
        om, osd = _mean_sd(ov)
        nm, nsd = _mean_sd(nv)
        envelope = abs(nm) + k * nsd
        same_sign = sum(1 for v in ov if (v > 0) == (om > 0))
        selected = abs(om) > envelope and same_sign == len(ov)
        out[t] = {"observed_mean": om, "observed_sd": osd, "neutral_mean": nm,
                  "neutral_sd": nsd, "envelope": envelope, "same_direction": same_sign,
                  "replicates": len(ov), "verdict": "selection" if selected else "drift"}
    return out


def run_experiment(scenario, seeds, ticks, k=2.0):
    """Observed and neutral replicates plus verdicts, as one dict."""
    observed = replicate(scenario, seeds, ticks)
    neutral = replicate(scenario, seeds, ticks, neutral=True)
    return {"scenario": scenario, "seeds": list(seeds), "ticks": ticks, "k": k,
            "observed": observed, "neutral": neutral,
            "verdicts": drift_verdicts(observed, neutral, k)}
