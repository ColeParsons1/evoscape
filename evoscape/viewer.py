"""report.html: canvas replay of a run plus SVG trait charts.

Replay data is packed compactly: every recorded frame stores each creature
as six bytes (x, y, speed, size, sense, metabolism quantised to 0..255) in
base64, and
the food grid is stored as one hex digit (16 levels) per cell every few
frames.
"""

import base64
import json

from .creatures import TRAIT_RANGES, TRAITS

__all__ = ["FrameRecorder", "line_chart_svg", "build_report", "write_report"]


def _q(v, lo, hi):
    t = (v - lo) / float(hi - lo)
    return 0 if t <= 0 else 255 if t >= 1 else int(round(t * 255))


class FrameRecorder(object):
    """Observer that snapshots creatures every ``every`` ticks."""

    def __init__(self, every=5, food_every=4):
        self.every = int(every)
        self.food_every = int(food_every)   # in recorded frames
        self.frames = []
        self.food = []
        self.ticks = []
        self.width = self.height = 0
        self.food_max = 1.0

    def attach(self, sim):
        self.width, self.height = sim.width, sim.height
        self.food_max = max(sim.food.capacity) or 1.0
        sim.observers.append(self)
        self._snap(sim)
        return self

    def on_tick(self, sim):
        if sim.tick_count % self.every == 0:
            self._snap(sim)

    def _snap(self, sim):
        w, h = sim.width, sim.height
        buf = bytearray()
        sp, sz, se = TRAIT_RANGES["speed"], TRAIT_RANGES["size"], TRAIT_RANGES["sense"]
        me = TRAIT_RANGES["metabolism"]
        for c in sim.creatures:
            g = c.genome
            buf.append(min(255, int(c.x / w * 256)))
            buf.append(min(255, int(c.y / h * 256)))
            buf.append(_q(g.speed, *sp))
            buf.append(_q(g.size, *sz))
            buf.append(_q(g.sense, *se))
            buf.append(_q(g.metabolism, *me))
        self.frames.append(base64.b64encode(bytes(buf)).decode("ascii"))
        self.ticks.append(sim.tick_count)
        if (len(self.frames) - 1) % self.food_every == 0:
            fm = self.food_max
            self.food.append("".join("%x" % min(15, int(f / fm * 15.999)) for f in sim.food.food))


# -- SVG charts ------------------------------------------------------------------

def _nice_ticks(lo, hi, n=4):
    if hi <= lo:
        hi = lo + 1.0
    raw = (hi - lo) / n
    mag = 10 ** int(("%e" % raw).split("e")[1])
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    start = int(lo / step) * step
    ticks = []
    v = start
    while v <= hi + 1e-9:
        if v >= lo - 1e-9:
            ticks.append(round(v, 10))
        v += step
    return ticks


def _fmt(v):
    if abs(v) >= 1000:
        return "%dk" % round(v / 1000.0) if abs(v) >= 10000 else "%.1fk" % (v / 1000.0)
    if v == int(v):
        return "%d" % v
    return ("%.2f" % v).rstrip("0").rstrip(".")


def line_chart_svg(series, title, width=420, height=180, xlabel="tick", y_from_zero=False):
    """Render ``[(name, colour, [(x, y), ...]), ...]`` as an SVG line chart."""
    pad_l, pad_r, pad_t, pad_b = 46, 12, 26, 34
    pts = [p for _, _, data in series for p in data]
    if not pts:
        return "<svg xmlns='http://www.w3.org/2000/svg' width='%d' height='%d'></svg>" % (width, height)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = min(xs), max(xs) or 1
    y0, y1 = (0.0 if y_from_zero else min(ys)), max(ys)
    if y1 - y0 < 1e-9:
        y1 = y0 + 1.0
    span = y1 - y0
    if not y_from_zero:
        y0 -= 0.05 * span
    y1 += 0.05 * span
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    def X(v):
        return pad_l + (v - x0) / float((x1 - x0) or 1) * pw

    def Y(v):
        return pad_t + ph - (v - y0) / float(y1 - y0) * ph

    out = ["<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' class='chart'>" % (width, height),
           "<text x='%d' y='16' class='ct'>%s</text>" % (pad_l, title)]
    for t in _nice_ticks(y0, y1):
        y = Y(t)
        out.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' class='grid'/>" % (pad_l, width - pad_r, y, y))
        out.append("<text x='%d' y='%.1f' class='ax' text-anchor='end'>%s</text>" % (pad_l - 5, y + 3.5, _fmt(t)))
    for t in _nice_ticks(x0, x1, 5):
        x = X(t)
        out.append("<text x='%.1f' y='%d' class='ax' text-anchor='middle'>%s</text>" % (x, pad_t + ph + 13, _fmt(t)))
    out.append("<line x1='%d' x2='%d' y1='%d' y2='%d' class='axis'/>" % (pad_l, width - pad_r, pad_t + ph, pad_t + ph))
    lx = pad_l + 8
    for name, colour, data in series:
        if not data:
            continue
        d = " ".join("%s%.1f,%.1f" % ("M" if i == 0 else "L", X(x), Y(y)) for i, (x, y) in enumerate(data))
        out.append("<path d='%s' fill='none' stroke='%s' stroke-width='1.8'/>" % (d, colour))
        if len(series) > 1:
            out.append("<rect x='%d' y='%d' width='10' height='3' fill='%s'/>" % (lx, pad_t + 2, colour))
            out.append("<text x='%d' y='%d' class='lg'>%s</text>" % (lx + 14, pad_t + 7, name))
            lx += 14 + 7 * len(name) + 12
    out.append("<text x='%d' y='%d' class='ax' text-anchor='end'>%s</text>" % (width - pad_r, height - 3, xlabel))
    out.append("</svg>")
    return "".join(out)


TRAIT_COLOURS = {"speed": "#ff7b72", "sense": "#79c0ff", "metabolism": "#d2a8ff", "size": "#e3b341"}


def build_report(sim, stats, recorder, title="evoscape report", scenario=""):
    gens = stats.generations
    charts = []
    charts.append(line_chart_svg(
        [("population", "#7ee787", [(r["tick"], r["population"]) for r in stats.series])],
        "Population", y_from_zero=True))
    charts.append(line_chart_svg(
        [("food", "#56d364", [(r["tick"], r["food"]) for r in stats.series])],
        "Standing food biomass", y_from_zero=True))
    for name in TRAITS:
        charts.append(line_chart_svg(
            [(name, TRAIT_COLOURS[name], stats.trait_series(name))],
            "Mean %s over time" % name))
    land = [(name, TRAIT_COLOURS[name],
             [(k + 1, row[3]) for k, row in enumerate(stats.fitness_landscape(name))])
            for name in TRAITS]
    charts.append(line_chart_svg(land, "Offspring per life by trait quintile (fitness landscape)",
                                 xlabel="quintile: 1 = lowest trait values, 5 = highest",
                                 y_from_zero=True))
    gen_rows = [g for g in gens if g["count"] >= 3]
    charts.append(line_chart_svg(
        [(name, TRAIT_COLOURS[name], [(g["generation"], g[name]) for g in gen_rows]) for name in TRAITS],
        "Mean traits at birth, per generation", width=860, height=220, xlabel="generation"))
    led = sim.ledger.as_dict()
    first, last = stats.series[0], stats.series[-1]
    trait_rows = []
    for name in TRAITS:
        b = last[name]
        trait_rows.append([name, round(first[name], 3), None if b != b else round(b, 3)])
    payload = {
        "w": recorder.width, "h": recorder.height, "ticks": recorder.ticks,
        "frames": recorder.frames, "food": recorder.food, "foodEvery": recorder.food_every,
        "ranges": dict((k, list(v)) for k, v in TRAIT_RANGES.items()),
    }
    meta = {
        "scenario": scenario, "seed": sim.seed, "ticks": sim.tick_count,
        "births": sim.births, "deaths": sim.deaths, "kills": sim.kills,
        "generations": gens[-1]["generation"] if gens else 0,
        "ledger": dict((k, round(v, 3)) for k, v in led.items()),
        "energyError": sim.total_energy() - sim.expected_energy(),
        "deathCauses": stats.deaths_by_cause, "traits": trait_rows,
        "lives": len(stats.lives),
        "selection": dict((k, None if v != v else round(v, 3))
                          for k, v in stats.selection_differentials().items()),
        "bimodality": dict((t, None if last.get(t + "_bc") != last.get(t + "_bc")
                            else round(last.get(t + "_bc"), 3)) for t in TRAITS),
    }
    data = json.dumps(payload, separators=(",", ":"))
    html = (_HTML.replace("__TITLE__", title)
            .replace("__CHARTS__", "\n".join("<div class='cbox'>%s</div>" % c for c in charts))
            .replace("__META__", json.dumps(meta, separators=(",", ":")))
            .replace("__DATA__", data))
    return html


def write_report(path, sim, stats, recorder, title="evoscape report", scenario=""):
    html = build_report(sim, stats, recorder, title, scenario)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return len(html.encode("utf-8"))


_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root { --bg:#0d1117; --panel:#161b22; --line:#30363d; --text:#e6edf3; --muted:#8b949e; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:14px/1.45 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
header { padding:14px 22px; border-bottom:1px solid var(--line); }
header h1 { margin:0; font-size:19px; }
header p { margin:4px 0 0; color:var(--muted); }
.wrap { padding:18px 22px; display:grid; grid-template-columns:minmax(0, 1fr) 360px; gap:18px; }
@media (max-width: 1000px) { .wrap { grid-template-columns:1fr; } }
.panel { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 14px; }
canvas { display:block; width:100%; height:auto; background:#000; border-radius:4px; }
.controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:10px; }
button, select { background:#21262d; color:var(--text); border:1px solid var(--line); border-radius:6px; padding:6px 11px; font:inherit; cursor:pointer; }
button.primary { background:#238636; border-color:#2ea043; }
#scrub { flex:1; min-width:140px; }
h2 { font-size:13px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 8px; }
table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
td, th { padding:3px 4px; border-bottom:1px solid #21262d; text-align:right; }
td:first-child, th:first-child { text-align:left; }
th { color:var(--muted); font-weight:normal; }
.charts { padding:0 22px 22px; display:grid; grid-template-columns:repeat(auto-fill, minmax(420px, 1fr)); gap:14px; }
.cbox { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:6px; }
.cbox:last-child { grid-column:1 / -1; }
svg.chart { width:100%; height:auto; display:block; }
svg .ct { fill:var(--text); font-size:13px; font-weight:600; }
svg .ax { fill:var(--muted); font-size:10px; }
svg .lg { fill:var(--text); font-size:11px; }
svg .grid { stroke:#21262d; }
svg .axis { stroke:#484f58; }
.legend { display:flex; align-items:center; gap:8px; color:var(--muted); font-size:12px; margin-top:8px; }
.ramp { flex:1; height:10px; border-radius:3px; }
.muted { color:var(--muted); }
</style>
</head>
<body>
<header>
  <h1>__TITLE__</h1>
  <p id="subtitle"></p>
</header>
<div class="wrap">
  <div class="panel">
    <canvas id="world"></canvas>
    <div class="controls">
      <button id="play" class="primary">&#9654; Play</button>
      <button id="back">&#9664;</button>
      <button id="fwd">&#9654;</button>
      <input id="scrub" type="range" min="0" value="0">
      <label>speed <input id="speed" type="range" min="1" max="60" value="20"></label>
      <span class="muted">keys: space, &larr;/&rarr; (shift = 10), Home/End</span>
      <label>colour by <select id="colour"><option value="2">speed</option><option value="4">sense</option><option value="3">size</option><option value="5">metabolism</option></select></label>
    </div>
    <div class="legend"><span id="lo"></span><div class="ramp" id="ramp"></div><span id="hi"></span>
      <span style="margin-left:14px">dot size = body size &middot; green = food biomass</span></div>
  </div>
  <div>
    <div class="panel" style="margin-bottom:14px">
      <h2>Frame</h2>
      <table>
        <tr><td>Tick</td><td id="tick"></td></tr>
        <tr><td>Creatures</td><td id="pop"></td></tr>
        <tr><td>Mean speed / sense / size</td><td id="means"></td></tr>
      </table>
    </div>
    <div class="panel" style="margin-bottom:14px">
      <h2>Run summary</h2>
      <table id="summary"></table>
    </div>
    <div class="panel">
      <h2>Energy ledger (creature energy flows)</h2>
      <table id="ledger"></table>
      <p class="muted" id="err" style="margin:6px 0 0"></p>
    </div>
  </div>
</div>
<div class="charts">
__CHARTS__
</div>
<script>
const META = __META__;
const DATA = __DATA__;
(function () {
  const $ = (id) => document.getElementById(id);
  const cv = $("world"), ctx = cv.getContext("2d");
  const CELL = Math.max(4, Math.floor(900 / DATA.w));
  cv.width = DATA.w * CELL; cv.height = DATA.h * CELL;
  const frames = DATA.frames.map(s => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; });
  const foodCanvas = document.createElement("canvas"); foodCanvas.width = DATA.w; foodCanvas.height = DATA.h;
  const fctx = foodCanvas.getContext("2d"), fimg = fctx.createImageData(DATA.w, DATA.h);
  let idx = 0, playing = false, timer = null, lastFood = -1;

  function ramp(t) { // blue -> teal -> yellow -> red
    const stops = [[56,139,253],[63,185,160],[227,179,65],[248,81,73]];
    const x = Math.min(0.999, Math.max(0, t)) * (stops.length - 1), i = Math.floor(x), f = x - i;
    const a = stops[i], b = stops[i + 1];
    return "rgb(" + Math.round(a[0] + (b[0]-a[0])*f) + "," + Math.round(a[1] + (b[1]-a[1])*f) + "," + Math.round(a[2] + (b[2]-a[2])*f) + ")";
  }
  $("ramp").style.background = "linear-gradient(90deg," + [0, .33, .66, 1].map(ramp).join(",") + ")";
  const B = 6;  // bytes per creature: x, y, speed, size, sense, metabolism
  const NAMES = {2: "speed", 3: "size", 4: "sense", 5: "metabolism"};
  const QLO = {}, QHI = {};  // observed range of each quantised channel over the run
  [2, 3, 4, 5].forEach(c => { let lo = 255, hi = 0; frames.forEach(f => { for (let i = c; i < f.length; i += B) { if (f[i] < lo) lo = f[i]; if (f[i] > hi) hi = f[i]; } }); QLO[c] = lo; QHI[c] = Math.max(hi, lo + 1); });
  function legend() {
    const c = +$("colour").value, k = NAMES[c];
    $("lo").textContent = k + " " + deq(QLO[c], k).toFixed(2); $("hi").textContent = deq(QHI[c], k).toFixed(2);
  }
  function deq(q, k) { const r = DATA.ranges[k]; return r[0] + q / 255 * (r[1] - r[0]); }

  function drawFood(fi) {
    if (fi === lastFood) return;
    lastFood = fi;
    const s = DATA.food[fi], d = fimg.data;
    for (let i = 0, j = 0; i < s.length; i++, j += 4) {
      const v = parseInt(s[i], 16) / 15;
      d[j] = 8 + 20 * v; d[j+1] = 14 + 120 * v; d[j+2] = 12 + 30 * v; d[j+3] = 255;
    }
    fctx.putImageData(fimg, 0, 0);
  }
  function draw() {
    const fr = frames[idx], ch = +$("colour").value;
    drawFood(Math.min(DATA.food.length - 1, Math.floor(idx / DATA.foodEvery)));
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(foodCanvas, 0, 0, cv.width, cv.height);
    let ms = 0, mse = 0, msz = 0; const n = fr.length / B;
    for (let i = 0; i < fr.length; i += B) {
      const x = fr[i] / 256 * cv.width, y = fr[i+1] / 256 * cv.height;
      const size = deq(fr[i+3], "size");
      ms += deq(fr[i+2], "speed"); msz += size; mse += deq(fr[i+4], "sense");
      ctx.beginPath(); ctx.arc(x, y, Math.max(1.5, size * CELL * 0.45), 0, 6.2832);
      ctx.fillStyle = ramp((fr[i+ch] - QLO[ch]) / (QHI[ch] - QLO[ch])); ctx.fill();
      ctx.lineWidth = 1; ctx.strokeStyle = "rgba(0,0,0,.6)"; ctx.stroke();
    }
    $("tick").textContent = DATA.ticks[idx];
    $("pop").textContent = n;
    $("means").textContent = n ? (ms/n).toFixed(2) + " / " + (mse/n).toFixed(2) + " / " + (msz/n).toFixed(2) : "extinct";
    $("scrub").value = idx;
  }
  function step() { if (idx < frames.length - 1) { idx++; draw(); } else stop(); }
  function play() { if (idx >= frames.length - 1) idx = 0; playing = true; $("play").innerHTML = "&#10074;&#10074; Pause"; timer = setInterval(step, 1000 / +$("speed").value); }
  function stop() { playing = false; clearInterval(timer); $("play").innerHTML = "&#9654; Play"; }
  $("play").onclick = () => playing ? stop() : play();
  $("back").onclick = () => { stop(); idx = Math.max(0, idx - 1); draw(); };
  $("fwd").onclick = () => { stop(); idx = Math.min(frames.length - 1, idx + 1); draw(); };
  $("scrub").max = frames.length - 1;
  $("scrub").oninput = (e) => { stop(); idx = +e.target.value; draw(); };
  $("speed").oninput = () => { if (playing) { stop(); play(); } };
  $("colour").onchange = () => { legend(); draw(); };
  function jump(to) { stop(); idx = Math.min(frames.length - 1, Math.max(0, to)); draw(); }
  document.addEventListener("keydown", (e) => {
    const tag = e.target.tagName;
    if (tag === "SELECT") return;
    if (e.code === "Space") { e.preventDefault(); playing ? stop() : play(); return; }
    if (tag === "INPUT") return;  // a focused slider handles its own arrow keys
    if (e.code === "ArrowRight") jump(idx + (e.shiftKey ? 10 : 1));
    else if (e.code === "ArrowLeft") jump(idx - (e.shiftKey ? 10 : 1));
    else if (e.code === "Home") jump(0);
    else if (e.code === "End") jump(frames.length - 1);
  });

  $("subtitle").textContent = "scenario " + META.scenario + " \u00b7 seed " + META.seed + " \u00b7 " + META.ticks + " ticks \u00b7 " + frames.length + " recorded frames";
  const rows = [["Births", META.births], ["Deaths", META.deaths], ["Kills (predation)", META.kills], ["Generations reached", META.generations]];
  Object.keys(META.deathCauses).forEach(k => rows.push(["  died: " + k, META.deathCauses[k]]));
  let html = rows.map(r => "<tr><td>" + r[0] + "</td><td>" + r[1] + "</td></tr>").join("");
  html += "<tr><th>trait</th><th>start &rarr; end</th></tr>" + META.traits.map(t => "<tr><td>" + t[0] + "</td><td>" + t[1] + " &rarr; " + (t[2] === null ? "extinct" : t[2]) + "</td></tr>").join("");
  const fmt = (v, sign) => v === null || v === undefined ? "n/a" : (sign && v > 0 ? "+" : "") + v.toFixed(2);
  html += "<tr><th>trait</th><th title='cov(trait, offspring) / (mean offspring &times; SD) over " + META.lives + " finished lives'>selection (SD) &middot; bimodality</th></tr>" +
    Object.keys(META.selection).map(t => "<tr><td>" + t + "</td><td>" + fmt(META.selection[t], true) + " &middot; " +
      fmt(META.bimodality[t]) + (META.bimodality[t] > 5 / 9 ? " *" : "") + "</td></tr>").join("");
  $("summary").innerHTML = html;
  $("ledger").innerHTML = Object.keys(META.ledger).map(k => "<tr><td>" + k.replace("_", " ") + "</td><td>" + META.ledger[k] + "</td></tr>").join("");
  $("err").textContent = "ledger vs. actual creature energy: " + META.energyError.toExponential(2);
  legend(); draw();
})();
</script>
</body>
</html>
"""
