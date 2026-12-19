"""Command-line interface: ``python3 -m evoscape run --scenario meadow ...``."""

import argparse
import sys
import time

from . import experiment as _experiment
from .creatures import TRAITS
from .sim import SCENARIOS, make_scenario
from .stats import Stats
from .viewer import FrameRecorder, write_report


def _positive(text):
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a whole number, got %r" % text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1, got %d" % n)
    return n


def _seeds(text):
    """``5`` (seeds 1..5), ``3-7`` or ``1,4,9``."""
    try:
        if "," in text:
            seeds = [int(t) for t in text.split(",") if t.strip()]
        elif "-" in text.strip("-"):
            a, b = text.split("-", 1)
            seeds = list(range(int(a), int(b) + 1))
        else:
            seeds = list(range(1, int(text) + 1))
    except ValueError:
        raise argparse.ArgumentTypeError("seeds look like 5, 3-7 or 1,4,9; got %r" % text)
    if not seeds:
        raise argparse.ArgumentTypeError("no seeds in %r" % text)
    return seeds


def cmd_experiment(args):
    t0 = time.time()
    res = _experiment.run_experiment(args.scenario, args.seeds, args.ticks, args.k)
    if args.json:
        import json
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0
    print("experiment: %s, seeds %s, %d ticks, observed vs neutral control (%.1fs)" % (
        args.scenario, ",".join(str(s) for s in args.seeds), args.ticks, time.time() - t0))
    for label, rows in (("observed", res["observed"]), ("neutral", res["neutral"])):
        for seed, shift in rows:
            if shift is None:
                print("  %-8s seed %-3d extinct" % (label, seed))
            else:
                print("  %-8s seed %-3d " % (label, seed) +
                      "  ".join("%s %+6.1f%%" % (t, shift[t]) for t in TRAITS))
    print("  %-10s %9s %9s %9s %6s %7s  verdict" % (
        "trait", "observed", "neutral", "envelope", "agree", "p"))
    for t in TRAITS:
        v = res["verdicts"][t]
        print("  %-10s %+8.1f%% %+8.1f%% %8.1f%% %3d/%-2d %7.3f  %s" % (
            t, v["observed_mean"], v["neutral_mean"], v["envelope"], v["same_direction"],
            v["replicates"], v["p_value"], v["verdict"]))
    return 0


def cmd_scenarios(args):
    for name in sorted(SCENARIOS):
        print("%-8s %s" % (name, SCENARIOS[name]["description"]))
    return 0


def _size(text):
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("size looks like 64x48, got %r" % text)
    if w < 4 or h < 4 or w * h > 250000:
        raise argparse.ArgumentTypeError("size must be at least 4x4 and at most 250k cells")
    return w, h


def _overrides(args):
    """Scenario keyword overrides from the optional run flags."""
    kw = {}
    if args.size:
        kw["width"], kw["height"] = args.size
    if args.population is not None:
        kw["population"] = args.population
    if args.predation is not None:
        kw["predation"] = args.predation
    if args.neutral:
        kw["neutral"] = True
    if args.max_population is not None:
        kw["max_population"] = args.max_population
    return kw


def cmd_run(args):
    sim = make_scenario(args.scenario, seed=args.seed, **_overrides(args))
    stats = Stats(sample_every=args.sample).attach(sim)
    rec = FrameRecorder(every=args.frame_every).attach(sim) if args.out else None
    print("scenario %s, seed %d: %d creatures on a %dx%d world%s%s" % (
        args.scenario, args.seed, sim.population(), sim.width, sim.height,
        "" if sim.predation else ", no predation",
        " (neutral control: genomes have no effect)" if sim.neutral else ""))
    t0 = time.time()
    chunk = max(1, args.ticks // 5)
    done = 0
    while done < args.ticks and sim.creatures:
        n = min(chunk, args.ticks - done)
        sim.run(n)
        done += n
        m = sim.trait_means()
        if m:
            print("  tick %5d  pop %4d  speed %.3f  sense %.3f  metabolism %.3f  size %.3f" % (
                sim.tick_count, sim.population(), m["speed"], m["sense"], m["metabolism"], m["size"]))
        else:
            print("  tick %5d  population extinct" % sim.tick_count)
    print("simulated %d ticks in %.1fs" % (sim.tick_count, time.time() - t0))
    for line in stats.summary_lines():
        print(line)
    if sim.blocked_births:
        print("births blocked by the population cap (%d): %d" % (
            sim.max_population, sim.blocked_births))
    err = sim.total_energy() - sim.expected_energy()
    print("energy ledger check: actual - expected = %.2e" % err)
    if args.csv:
        n = stats.write_csv(args.csv)
        print("wrote %s (%d samples)" % (args.csv, n))
    if rec is not None:
        size = write_report(args.out, sim, stats, rec, title="evoscape: %s ecosystem" % args.scenario,
                            scenario=args.scenario)
        print("wrote %s (%.1f KB)" % (args.out, size / 1024.0))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="evoscape", description="Artificial-life ecosystem simulator.")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("scenarios", help="list built-in scenarios").set_defaults(func=cmd_scenarios)
    r = sub.add_parser("run", help="run a scenario")
    r.add_argument("--scenario", default="meadow", choices=sorted(SCENARIOS))
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--ticks", type=_positive, default=1500)
    r.add_argument("--sample", type=_positive, default=10, help="stats sampling interval (ticks)")
    r.add_argument("--frame-every", type=_positive, default=5, help="replay frame interval (ticks)")
    r.add_argument("--out", help="write report.html here")
    r.add_argument("--csv", help="write the sampled time series as CSV")
    r.add_argument("--size", type=_size, help="world size WxH (default: the scenario's)")
    r.add_argument("--population", type=_positive, help="founding population")
    r.add_argument("--max-population", type=_positive,
                   help="cap on living creatures (default 1500); births beyond it are counted")
    pred = r.add_mutually_exclusive_group()
    pred.add_argument("--predation", dest="predation", action="store_true", default=None,
                      help="turn predation on")
    pred.add_argument("--no-predation", dest="predation", action="store_false",
                      help="turn predation off")
    r.add_argument("--neutral", action="store_true",
                   help="drift control: genomes are inherited but have no effect")
    r.set_defaults(func=cmd_run)

    e = sub.add_parser("experiment", help="replicate a scenario with a neutral drift control")
    e.add_argument("--scenario", default="sparse", choices=sorted(SCENARIOS))
    e.add_argument("--seeds", type=_seeds, default=_seeds("3"),
                   help="5 (seeds 1-5), 3-7, or 1,4,9 (default 3)")
    e.add_argument("--ticks", type=_positive, default=800)
    e.add_argument("--k", type=float, default=2.0, help="envelope width in neutral SDs")
    e.add_argument("--json", action="store_true", help="print results as JSON")
    e.set_defaults(func=cmd_experiment)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    try:
        return args.func(args)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
