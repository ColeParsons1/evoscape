# evoscape

Artificial-life ecosystem: creature genomes, predation, food regrowth, and evolution
analytics. Pure Python 3.9 standard library, no dependencies.

## The hard system

The core engine is the **selection experiment harness**: not "creatures move
around", but *measurable evolution* — trait distributions over generations
with statistics, exact energy accounting, and scenarios that act as
controlled experiments. The hard problem is demonstrating selection
pressure quantitatively: seeded experiments where the trait mean shifts
measurably, and the shift is attributable to **selection, not drift**.

**How it is scored** — run the suite:

```
python3 -m unittest discover -s tests -v
```

- Physical correctness first: the energy ledger must balance on *every*
  tick (creature energy = initial + inflow − outflow, checked to ~1e-9,
  with and without predation), food removed must equal food eaten,
  regrowth must never exceed per-cell capacity. Without this, any trait
  trend is an accounting artifact. All 54 tests pass (~47 s) as of the
  last run.
- The seeded selection test: mean speed must rise by more than 0.1 in
  the sparse scenario (seed 1, 1500 ticks).
- Selection-vs-drift evidence, measured: the same experiment replicated
  across five independent seeds (sparse, 1500 ticks) moves speed
  **+19.7% / +23.0% / +69.8% / +40.1% / +46.8%** and size
  **−41.7% / −36.7% / −51.0% / −36.1% / −47.7%** — same direction in 5/5
  seeds in both traits. Drift randomises direction across seeds;
  selection replicates. The two scenarios push the same starting gene pool
  in *opposite* directions (meadow: size +143.5%, metabolism −42.8%;
  sparse: speed up, size down), which is the fingerprint of
  environment-driven selection. The `experiment` command now makes this formal:
  each seed also runs a neutral control (traits have no effect on the
  body), and speed (+39.9% vs a 30.5% drift envelope), metabolism and
  size clear the envelope in 5/5 seeds while sense does not.

**What is measured today** (in `Stats` and rendered in `report.html`):
population/food/births/deaths/kills time series, mean *and* standard
deviation of every trait per sample, per-generation trait means at birth,
deaths by cause, generations reached, and the ledger residual. Scale: a
1500-tick meadow run with ~100–140 creatures simulates in 6–8 s and
reaches 17 generations (sparse: 4–5 s, 16 generations); runs are fully
deterministic per seed. The bar not yet met: a fitness-landscape
measurement (trait value vs. reproductive success surface) and a
speciation/adaptive-radiation metric — both are roadmap items below.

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
  at capacity, and optional seasons (growth rate `r * (1 + A sin(2 pi t / P))`). The
  `seasonal` scenario (P = 400, A = 0.9) cycles the population between about 150 and 230
  over 1600 ticks on seed 1 while speed rises 17.2% and size falls 47.6%.
* `evoscape/creatures.py`: `Genome` (immutable, seeded mutation with clamped ranges),
  `Physiology` (all cost and capacity constants in one place), `Creature`.
* `evoscape/sim.py`: the tick loop: regrow, sense (nearest/best food cell within the
  sense radius, or prey via a spatial hash), move on the torus, graze, hunt, die
  (starvation, eaten, old age), reproduce with mutation. An energy `Ledger` records food
  eaten, predation gain, metabolic, movement and birth costs, and prey/death losses;
  creature energy always equals `initial + inflow - outflow` (checked to ~1e-9).
  Scenarios: `meadow`, `sparse`, `rich`, `seasonal`. `Simulation(neutral=True)` (or
  `make_scenario(..., neutral=True)`) is the drift control: genomes are inherited and
  mutated as usual but every body is the founder's, so traits cannot affect fitness. On
  sparse seed 1 over 1500 ticks the real run moves speed +19.7% and size -41.7%; the
  neutral run moves them -2.7% and -0.3%.
* `evoscape/experiment.py`: selection-vs-drift harness. `replicate` runs a scenario over
  several seeds, `drift_verdicts` compares each trait's mean shift with the neutral
  control's drift envelope (|neutral mean| + 2 neutral SD) and calls it `selection` only
  when it lies outside the envelope and every replicate moved the same way.
* `evoscape/stats.py`: `Stats` observer: a record of every finished life (traits,
  offspring, age, cause) and per-trait standardised selection differentials; sampled time series (population, food, births,
  deaths, kills, mean and SD of every trait) and a per-generation table of mean traits at
  birth; deaths by cause.
* `evoscape/viewer.py`: `FrameRecorder` (6 bytes per creature per frame, base64; food as
  one hex digit per cell) and `build_report` (canvas replay with play/pause/step/scrub/
  speed and colour-by selector, run summary, energy ledger, 8 SVG charts including a fitness landscape).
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
seasonal Patchy food whose regrowth swings with 400-tick seasons; no predators.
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
simulated 1500 ticks in 7.5s
tick 1500: population 106, food 167.0, births 1003, deaths 1037, kills 817
  speed      1.018 -> 1.386  (+36.2%)
  sense      1.990 -> 2.342  (+17.7%)
  metabolism 1.015 -> 0.581  (-42.8%)
  size       1.012 -> 2.465  (+143.5%)
generations reached: 17
bimodality at the end (>0.556 hints at morphs): speed 0.36  sense 0.29  metabolism 0.58*  size 0.34
selection differential over 1037 finished lives (SD units): speed +0.12  sense +0.05  metabolism -0.17  size +0.22
energy ledger check: actual - expected = 2.27e-09
wrote report.html (540.3 KB)
```

```
$ python3 -m evoscape run --scenario sparse --seed 1 --ticks 1500 --out report-sparse.html
scenario sparse, seed 1: 120 creatures on a 64x48 world, no predation
  tick   300  pop  145  speed 1.105  sense 1.983  metabolism 0.993  size 0.943
  tick   600  pop   76  speed 1.219  sense 2.174  metabolism 0.860  size 0.869
  tick   900  pop   67  speed 1.196  sense 2.463  metabolism 0.795  size 0.774
  tick  1200  pop   76  speed 1.192  sense 2.424  metabolism 0.754  size 0.660
  tick  1500  pop   79  speed 1.230  sense 2.283  metabolism 0.712  size 0.592
simulated 1500 ticks in 4.9s
tick 1500: population 79, food 53.8, births 485, deaths 526, kills 0
  speed      1.028 -> 1.230  (+19.7%)
  sense      1.985 -> 2.283  (+15.0%)
  metabolism 1.019 -> 0.712  (-30.1%)
  size       1.016 -> 0.592  (-41.7%)
generations reached: 16
bimodality at the end (>0.556 hints at morphs): speed 0.46  sense 0.49  metabolism 0.50  size 0.48
selection differential over 526 finished lives (SD units): speed +0.14  sense +0.12  metabolism -0.23  size -0.29
energy ledger check: actual - expected = -5.05e-10
wrote report-sparse.html (511.2 KB)
```

### Selection vs drift experiment

```
$ python3 -m evoscape experiment --scenario sparse --seeds 5 --ticks 1500
experiment: sparse, seeds 1,2,3,4,5, 1500 ticks, observed vs neutral control (44.0s)
  observed seed 1   speed  +19.7%  sense  +15.0%  metabolism  -30.1%  size  -41.7%
  observed seed 2   speed  +23.0%  sense   +5.1%  metabolism  -42.1%  size  -36.7%
  observed seed 3   speed  +69.8%  sense  +19.9%  metabolism  -27.2%  size  -51.0%
  observed seed 4   speed  +40.1%  sense   +8.7%  metabolism  -32.9%  size  -36.1%
  observed seed 5   speed  +46.8%  sense  -20.8%  metabolism  -37.4%  size  -47.7%
  neutral  seed 1   speed   -2.7%  sense   -0.4%  metabolism   -3.9%  size   -0.3%
  neutral  seed 2   speed   +0.9%  sense   +8.8%  metabolism   -7.1%  size  +19.2%
  neutral  seed 3   speed  +26.5%  sense  -16.9%  metabolism   -0.2%  size  +14.8%
  neutral  seed 4   speed   +8.9%  sense   +9.6%  metabolism   +8.3%  size   -8.4%
  neutral  seed 5   speed   +0.2%  sense   -0.9%  metabolism   -7.4%  size  +24.0%
  trait       observed   neutral  envelope  agree       p  verdict
  speed         +39.9%     +6.8%     30.5%   5/5    0.024  selection
  sense          +5.6%     +0.0%     21.4%   4/5    0.500  drift
  metabolism    -33.9%     -2.1%     15.0%   5/5    0.008  selection
  size          -42.6%     +9.9%     37.2%   5/5    0.008  selection
```

Every seed is run twice: once normally and once as the neutral control, where genomes
mutate and are inherited but have no effect on the body. A trait gets the `selection`
verdict only if its mean shift lies outside the drift envelope (|neutral mean| + `--k`
neutral SDs, default 2) and all replicates moved the same way. `--seeds` accepts `5`,
`3-7` or `1,4,9`; `--json` prints every number. The `p` column is a permutation test of
the observed against the neutral shifts (exact when there are at most 20,000 relabellings):
with 5 + 5 seeds the smallest possible two-sided p is 2/252 = 0.008, which metabolism and
size reach.

The bimodality line is Sarle's coefficient for each trait at the end of the run (normal
1/3, uniform 5/9); values above 5/9 are starred as a first hint that the population is
splitting into morphs, as metabolism just does in the meadow.

The selection differential line is measured directly from finished lives: for each trait,
cov(trait, offspring) / (mean offspring x trait SD), i.e. how far one generation of
selection moves the mean in standard deviations. Its signs match the observed shifts
(meadow: size +0.22; sparse: size -0.29, speed +0.14).

Options: `--seed N`, `--ticks N`, `--sample N` (stats interval), `--frame-every N`
(replay interval), `--out FILE` (omit for a text-only run). Scenario settings can be
overridden: `--size WxH`, `--population N`, `--predation` / `--no-predation`, and
`--neutral` for a single drift-control run, and `--max-population N` (default 1500). When
creatures are ready to breed but the cap is reached the birth is skipped and counted, e.g.
`run --scenario rich --ticks 300 --max-population 200` ends with `births blocked by the
population cap (200): 57647`, a sign the run measures the cap rather than the ecology. `--csv series.csv` saves the sampled time
series (tick, population, food, births, deaths, kills, and mean and SD of every trait):

```
$ python3 -m evoscape run --scenario seasonal --ticks 400 --sample 100 --csv series.csv
...
wrote series.csv (5 samples)
$ head -3 series.csv
tick,population,food,births,deaths,kills,speed,speed_sd,sense,sense_sd,metabolism,metabolism_sd,size,size_sd
0,120,972.203309,0,0,0,1.027745,0.134391,1.98507,0.227389,1.018514,0.108513,1.015574,0.131376
100,355,55.065297,291,56,0,1.051329,0.141563,1.991184,0.24328,1.024159,0.119889,0.996965,0.138832
```

 Turning predation off in the meadow is a
one-flag controlled experiment: the size arms race reverses (+143.5% with predators,
-44.8% without):

```
$ python3 -m evoscape run --scenario meadow --seed 1 --ticks 1500 --no-predation
scenario meadow, seed 1: 140 creatures on a 72x48 world, no predation
  tick   300  pop  210  speed 1.069  sense 2.046  metabolism 0.951  size 0.898
  tick   600  pop  199  speed 1.100  sense 2.101  metabolism 0.861  size 0.754
  tick   900  pop  165  speed 1.101  sense 2.109  metabolism 0.748  size 0.672
  tick  1200  pop  201  speed 1.090  sense 1.992  metabolism 0.630  size 0.611
  tick  1500  pop  224  speed 1.066  sense 1.874  metabolism 0.554  size 0.559
simulated 1500 ticks in 7.6s
tick 1500: population 224, food 55.6, births 1017, deaths 933, kills 0
  speed      1.018 -> 1.066  (+4.7%)
  sense      1.990 -> 1.874  (-5.8%)
  metabolism 1.015 -> 0.554  (-45.4%)
  size       1.012 -> 0.559  (-44.8%)
generations reached: 14
bimodality at the end (>0.556 hints at morphs): speed 0.39  sense 0.37  metabolism 0.49  size 0.43
selection differential over 933 finished lives (SD units): speed +0.02  sense -0.02  metabolism -0.31  size -0.31
energy ledger check: actual - expected = 5.09e-09
```
 Runs are fully deterministic
for a given seed.

## Viewing in a browser

```
python3 -m http.server 8000
```

then open <http://localhost:8000/report.html> (meadow) or
<http://localhost:8000/report-sparse.html> (sparse). Press Play (or space) to replay the
run, drag the scrubber to jump, step with the arrow keys (shift steps 10 frames, Home/End
jump to the ends), and use "colour by" to switch the creature colouring
between speed, sense, size and metabolism; the colour bar shows the range seen in the run. The charts
The run summary panel also lists each trait's selection differential and final bimodality
coefficient (starred above 5/9). The charts
below the replay show population, standing food, each trait mean over time, and the mean
traits of each generation at birth, plus a fitness landscape: finished lives split into
trait quintiles with the mean offspring of each (in the sparse report the smallest-bodied
fifth averaged 1.31 offspring per life, the largest 0.45). The files are self-contained and also open directly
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
Ran 54 tests in 46.936s

OK
```

Covered: regrowth never exceeds per-cell capacity, logistic growth shape, spore recovery;
mutation determinism and clamping; costs scale with traits; the energy ledger balances on
every tick (with and without predation), food removed equals food eaten, starvation,
reproduction energy split and birth cost, a predator eating a smaller creature; seeded
determinism; a selection test (mean speed rises by more than 0.1 in the sparse scenario,
seed 1, 1500 ticks); the replicated selection-vs-drift experiment (sparse, seeds 1-3,
neutral controls); permutation p-values, selection differentials, fitness landscapes and
bimodality against reference cases; seasons, the population cap, parameter validation,
neutral bodies; per-generation bookkeeping; report structure, valid SVG, the CSV export
and the CLI.

## Roadmap

Most milestones attack the hard problem — sharper quantitative proof of
selection, each landing as a new scored experiment in the harness:

* **Selection-vs-drift control**: done (`experiment` command, neutral
      bodies, 2-SD envelope plus permutation p-values); next, more seeds
      per experiment in parallel processes for smaller attainable p
* **Fitness-landscape measurement**: done as quintile profiles and
      selection differentials over the whole run; next, per-generation
      landscapes and multivariate gradients (regression on all traits)
* **Speciation / adaptive-radiation metric**: every sample now carries
      Sarle's bimodality coefficient per trait; next, cluster the trait
      distribution (or a neutral marker gene) to count morphs over time
* **Statistical tests in the suite**: done for sparse (3 seeds, 800
      ticks, speed/metabolism/size must beat the neutral envelope in every
      seed); next, the same for the meadow size arms race
* Seasons are in (`seasonal`); next, moving fertility patches and
      adaptation-to-change experiments scored by the lag between the
      optimum and the mean trait
* Behaviour genes (flee, flock, ambush) and herbivore/carnivore diet
      genes — new traits for the same experiment machinery
* Faster engine (numpy-free cell lists, or an optional C extension) for
      10k+ creatures and longer experiments

## License

MIT; see [LICENSE](LICENSE).
