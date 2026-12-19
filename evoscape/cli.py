"""Command-line interface: ``python3 -m evoscape run --scenario meadow ...``."""

import argparse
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
    print("  %-10s %9s %9s %9s %6s  verdict" % ("trait", "observed", "neutral", "envelope", "agree"))
    for t in TRAITS:
        v = res["verdicts"][t]
        print("  %-10s %+8.1f%% %+8.1f%% %8.1f%% %3d/%-2d  %s" % (
            t, v["observed_mean"], v["neutral_mean"], v["envelope"], v["same_direction"],
            v["replicates"], v["verdict"]))
    return 0


def cmd_scenarios(args):
    for name in sorted(SCENARIOS):
        print("%-8s %s" % (name, SCENARIOS[name]["description"]))
    return 0


def cmd_run(args):
    sim = make_scenario(args.scenario, seed=args.seed)
    stats = Stats(sample_every=args.sample).attach(sim)
    rec = FrameRecorder(every=args.frame_every).attach(sim) if args.out else None
    print("scenario %s, seed %d: %d creatures on a %dx%d world" % (
        args.scenario, args.seed, sim.population(), sim.width, sim.height))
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
    err = sim.total_energy() - sim.expected_energy()
    print("energy ledger check: actual - expected = %.2e" % err)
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
    return args.func(args)
