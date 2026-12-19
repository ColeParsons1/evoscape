import base64
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
import xml.dom.minidom

from evoscape import Stats, make_scenario
from evoscape.creatures import TRAIT_RANGES
from evoscape.cli import main
from evoscape.viewer import FrameRecorder, build_report, line_chart_svg


class ViewerTests(unittest.TestCase):
    def test_recorder_packs_six_bytes_per_creature(self):
        sim = make_scenario("rich", seed=1)
        rec = FrameRecorder(every=5, food_every=2).attach(sim)
        sim.run(20)
        self.assertEqual(rec.ticks, [0, 5, 10, 15, 20])
        raw = base64.b64decode(rec.frames[-1])
        self.assertEqual(len(raw), 6 * sim.population())
        lo, hi = TRAIT_RANGES["metabolism"]
        for k, c in enumerate(sim.creatures):
            m = lo + raw[6 * k + 5] / 255.0 * (hi - lo)
            self.assertLess(abs(m - c.genome.metabolism), (hi - lo) / 255.0)
        self.assertEqual(len(rec.food), 3)
        self.assertEqual(len(rec.food[0]), sim.width * sim.height)

    def test_report_is_self_contained_with_valid_svg(self):
        sim = make_scenario("meadow", seed=2)
        stats = Stats(10).attach(sim)
        rec = FrameRecorder(5).attach(sim)
        sim.run(60)
        html = build_report(sim, stats, rec, scenario="meadow")
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertNotIn("<script src", html)
        svgs = re.findall(r"<svg.*?</svg>", html, re.S)
        self.assertEqual(len(svgs), 8)
        for s in svgs:
            xml.dom.minidom.parseString(s)
        data = json.loads(re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1))
        self.assertEqual(len(data["frames"]), 13)
        meta = json.loads(re.search(r"const META = (\{.*?\});\n", html, re.S).group(1))
        self.assertEqual(sorted(meta["selection"]), ["metabolism", "sense", "size", "speed"])
        self.assertEqual(meta["lives"], len(stats.lives))
        self.assertAlmostEqual(meta["selection"]["size"],
                               round(stats.selection_differentials()["size"], 3))
        self.assertAlmostEqual(meta["bimodality"]["speed"], round(stats.series[-1]["speed_bc"], 3))

    def test_replay_has_keyboard_stepping(self):
        sim = make_scenario("rich", seed=1)
        stats = Stats(10).attach(sim)
        rec = FrameRecorder(5).attach(sim)
        sim.run(10)
        html = build_report(sim, stats, rec)
        for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
            self.assertIn('e.code === "%s"' % key, html)
        self.assertIn('if (tag === "INPUT") return;', html)

    def test_chart_handles_flat_and_empty_series(self):
        xml.dom.minidom.parseString(line_chart_svg([("a", "#fff", [(0, 1.0), (10, 1.0)])], "flat"))
        xml.dom.minidom.parseString(line_chart_svg([("a", "#fff", [])], "empty"))

    def test_cli_writes_report(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["run", "--scenario", "rich", "--ticks", "40", "--out", out])
            self.assertEqual(rc, 0)
            self.assertIn("energy ledger check", buf.getvalue())
            self.assertGreater(os.path.getsize(out), 5000)


    def test_cli_run_overrides(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["run", "--scenario", "meadow", "--ticks", "20", "--no-predation",
                       "--size", "30x20", "--population", "25", "--neutral"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("25 creatures on a 30x20 world, no predation (neutral control", out)
        self.assertIn("kills 0", out)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = main(["run", "--population", "5000", "--ticks", "1"])
        self.assertEqual(rc, 2)
        self.assertIn("exceeds max_population", err.getvalue())

    def test_cli_writes_series_csv(self):
        import csv
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.csv")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["run", "--scenario", "rich", "--ticks", "50", "--sample", "10",
                           "--csv", path])
            self.assertEqual(rc, 0)
            self.assertIn("wrote %s (6 samples)" % path, buf.getvalue())
            with open(path, newline="") as fh:
                rows = list(csv.DictReader(fh))
        self.assertEqual([int(r["tick"]) for r in rows], [0, 10, 20, 30, 40, 50])
        self.assertEqual(int(rows[0]["population"]), 120)
        self.assertGreater(float(rows[-1]["speed_sd"]), 0)

    def test_cli_rejects_non_positive_intervals(self):
        for argv in (["run", "--sample", "0"], ["run", "--frame-every", "0"],
                     ["run", "--ticks", "-5"], ["run", "--ticks", "ten"],
                     ["run", "--size", "2x2"], ["run", "--size", "big"],
                     ["run", "--predation", "--no-predation"]):
            err = io.StringIO()
            with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
                main(argv)
            self.assertEqual(cm.exception.code, 2, argv)
            self.assertIn("error: argument", err.getvalue(), argv)


if __name__ == "__main__":
    unittest.main()
