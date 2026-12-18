# evoscape

Artificial-life ecosystem: creature genomes, predation, food regrowth, and evolution
analytics. Pure Python 3.9 standard library, no dependencies.

## Overview

evoscape drops a population of simple creatures onto a toroidal world of regrowing plant
food and lets natural selection run. Every creature carries a four-gene genome:

| Gene | Effect | Cost |
| --- | --- | --- |
| `speed` | maximum distance moved per tick | movement energy `move * size * distance^2` |
| `sense` | radius within which food and prey are noticed | `sense_cost * sense` per tick |
| `metabolism` | how much food it can digest per tick | raises basal burn `basal * size^0.75 * metabolism` |
| `size` | bite size, energy capacity, and who it can eat | scales basal, movement and capacity |

Creatures that bank enough energy split in two; the child's genes are mutated
(log-normal, clamped). Larger creatures (at least 1.35x the size of another) can eat it.
Nothing is scripted beyond those rules: which traits win depends on the environment, and
the analytics show it happening.

Each run can write a self-contained `report.html` with a canvas replay of the world (food
as green shading, creatures coloured by a chosen trait and sized by body size) plus SVG
charts of population, food, every trait mean over time, and mean traits per generation.

Two reports are committed so the repository is viewable immediately:

* [`report.html`](report.html): the `meadow` scenario (patchy rich food, predation on).
  Predation drives an arms race: mean size climbs from 1.0 to about 2.5 while metabolism
  falls.
* [`report-sparse.html`](report-sparse.html): the `sparse` scenario (a few isolated food
  patches, no predators). Fast foragers that reach fresh patches first win: mean speed
  rises about 20% while bodies shrink to stay cheap.

## Features implemented

* `evoscape/world.py`: `FoodGrid` with logistic regrowth `f += r f (1 - f/K)`, a spore term
  for recovery, per-cell carrying capacity from an optional patchy fertility map, hard cap
  at capacity.
* `evoscape/creatures.py`: `Genome` (immutable, seeded mutation with clamped ranges),
  `Physiology` (all cost and capacity constants in one place), `Creature`.
* `evoscape/sim.py`: the tick loop: regrow, sense (nearest/best food cell within the
  sense radius, or prey via a spatial hash), move on the torus, graze, hunt, die
  (starvation, eaten, old age), reproduce with mutation. An energy `Ledger` records food
  eaten, predation gain, metabolic, movement and birth costs, and prey/death losses;
  creature energy always equals `initial + inflow - outflow` (checked to ~1e-9).
  Scenarios: `meadow`, `sparse`, `rich`.
* `evoscape/stats.py`: `Stats` observer: sampled time series (population, food, births,
  deaths, kills, mean and SD of every trait) and a per-generation table of mean traits at
  birth; deaths by cause.
* `evoscape/viewer.py`: `FrameRecorder` (5 bytes per creature per frame, base64; food as
  one hex digit per cell) and `build_report` (canvas replay with play/pause/step/scrub/
  speed and colour-by selector, run summary, energy ledger, 7 SVG charts).
* `evoscape/cli.py`: `scenarios` and `run` commands.

## Requirements

* Python 3.9+ (tested with 3.9.6), standard library only.
* A modern browser for the report.

## Usage

All commands run from the repository root.

```
$ python3 -m evoscape scenarios
meadow   Rich, patchy meadow with predation enabled.
rich     Abundant, fast-regrowing food without predators.
sparse   A few isolated food patches in a barren world: rewards fast foragers.
```

```
$ python3 -m evoscape run --scenario meadow --seed 1 --ticks 1500 --out report.html
scenario meadow, seed 1: 140 creatures on a 72x48 world
  tick   300  pop  118  speed 1.374  sense 1.780  metabolism 0.927  size 1.900
  tick   600  pop  100  speed 1.813  sense 2.129  metabolism 1.033  size 2.587
  tick   900  pop   96  speed 1.644  sense 2.205  metabolism 0.817  size 2.360
  tick  1200  pop  104  speed 1.528  sense 2.279  metabolism 0.695  size 2.453
  tick  1500  pop  106  speed 1.386  sense 2.342  metabolism 0.581  size 2.465
simulated 1500 ticks in 15.0s
tick 1500: population 106, food 167.0, births 1003, deaths 1037, kills 817
  speed      1.018 -> 1.386  (+36.2%)
  sense      1.990 -> 2.342  (+17.7%)
  metabolism 1.015 -> 0.581  (-42.8%)
  size       1.012 -> 2.465  (+143.5%)
generations reached: 17
energy ledger check: actual - expected = 2.27e-09
wrote report.html (495.8 KB)
```

```
$ python3 -m evoscape run --scenario sparse --seed 1 --ticks 1500 --out report-sparse.html
scenario sparse, seed 1: 120 creatures on a 64x48 world
  tick   300  pop  145  speed 1.105  sense 1.983  metabolism 0.993  size 0.943
  tick   600  pop   76  speed 1.219  sense 2.174  metabolism 0.860  size 0.869
  tick   900  pop   67  speed 1.196  sense 2.463  metabolism 0.795  size 0.774
  tick  1200  pop   76  speed 1.192  sense 2.424  metabolism 0.754  size 0.660
  tick  1500  pop   79  speed 1.230  sense 2.283  metabolism 0.712  size 0.592
simulated 1500 ticks in 5.5s
tick 1500: population 79, food 53.8, births 485, deaths 526, kills 0
  speed      1.028 -> 1.230  (+19.7%)
  sense      1.985 -> 2.283  (+15.0%)
  metabolism 1.019 -> 0.712  (-30.1%)
  size       1.016 -> 0.592  (-41.7%)
generations reached: 16
energy ledger check: actual - expected = -5.05e-10
wrote report-sparse.html (466.9 KB)
```

Options: `--seed N`, `--ticks N`, `--sample N` (stats interval), `--frame-every N`
(replay interval), `--out FILE` (omit for a text-only run). Runs are fully deterministic
for a given seed.

## Viewing in a browser

```
python3 -m http.server 8000
```

then open <http://localhost:8000/report.html> (meadow) or
<http://localhost:8000/report-sparse.html> (sparse). Press Play (or space) to replay the
run, drag the scrubber to jump, and use "colour by" to switch the creature colouring
between speed, sense and size; the colour bar shows the range seen in the run. The charts
below the replay show population, standing food, each trait mean over time, and the mean
traits of each generation at birth. The files are self-contained and also open directly
from disk.

## Library example

```python
from evoscape import Stats, make_scenario

sim = make_scenario("sparse", seed=3)
stats = Stats(sample_every=50).attach(sim)
sim.run(1000)
print(sim.population(), sim.trait_means())
print(sim.total_energy() - sim.expected_energy())   # ~1e-10: the ledger balances
for row in stats.generations[:3]:
    print(row["generation"], row["count"], round(row["speed"], 3))
```

## Tests

```
$ python3 -m unittest discover -s tests -v
...
Ran 20 tests in 26.369s

OK
```

Covered: regrowth never exceeds per-cell capacity, logistic growth shape, spore recovery;
mutation determinism and clamping; costs scale with traits; the energy ledger balances on
every tick (with and without predation), food removed equals food eaten, starvation,
reproduction energy split and birth cost, a predator eating a smaller creature; seeded
determinism; a selection test (mean speed rises by more than 0.1 in the sparse scenario,
seed 1, 1500 ticks); per-generation bookkeeping; report structure, valid SVG and the CLI.

## Roadmap

* Neural or rule-based behaviour genes (flee, flock, ambush) instead of fixed foraging.
* Separate herbivore/carnivore diet genes and digestion efficiencies.
* Seasons and moving fertility patches to test adaptation to change.
* Phylogeny tracking with a lineage tree view in the report.
* Faster engine (numpy-free cell lists, or an optional C extension) for 10k+ creatures.

## License

MIT; see [LICENSE](LICENSE).
