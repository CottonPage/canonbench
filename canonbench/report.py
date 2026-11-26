"""Leaderboard tables (Markdown + JSON) and charts (self-contained SVG, light and dark) from saved results."""
import json
import math
import os
from html import escape

from .score import summarize

MODE_LABEL = {"longctx": "Whole book in context", "ledger": "Fact ledger (open harness)"}
MODE_SHORT = {"longctx": "Whole book in context", "ledger": "Fact ledger"}

CSS = """
.bg{fill:#fcfcfb}.t1{fill:#0b0b0b}.t2{fill:#52514e}.grid{stroke:#e6e5e1}.ax{stroke:#b9b8b2}
.s1{fill:#2a78d6;stroke:#2a78d6}.s2{fill:#eb6834;stroke:#eb6834}.conn{stroke:#c9c8c2}.ring{stroke:#fcfcfb}
@media (prefers-color-scheme: dark){.bg{fill:#1a1a19}.t1{fill:#f0efec}.t2{fill:#c3c2b7}.grid{stroke:#2c2c29}
.ax{stroke:#56554f}.s1{fill:#3987e5;stroke:#3987e5}.s2{fill:#d95926;stroke:#d95926}.conn{stroke:#4a4944}.ring{stroke:#1a1a19}}
text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
"""
SERIES = {"longctx": "s1", "ledger": "s2"}


def _nice_max(v):
    if v <= 0 or math.isnan(v):
        return 1.0
    exp = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * exp >= v:
            return m * exp
    return 10 * exp


def _ticks(vmax, n=5):
    step = vmax / n
    return [round(i * step, 6) for i in range(n + 1)]


def _fmt(v, digits=1):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    return f"{v:,.{digits}f}"


def _svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{escape(title)}"><title>{escape(title)}</title><style>{CSS}</style>'
            f'<rect class="bg" width="{w}" height="{h}" rx="12"/>{body}</svg>')


def _legend(x, y, items):
    out, cx = [], x
    for cls, label in items:
        out.append(f'<circle class="{cls}" cx="{cx + 5}" cy="{y - 4}" r="5"/>'
                   f'<text class="t2" x="{cx + 15}" y="{y}" font-size="13">{escape(label)}</text>')
        cx += 30 + 7.2 * len(label)
    return "".join(out)


def svg_dumbbell(cells, title, subtitle):
    models = sorted({m for (m, _md) in cells})
    rows = []
    for m in models:
        a, b = cells.get((m, "longctx")), cells.get((m, "ledger"))
        if a and b:
            rows.append((m, a["rate"], b["rate"]))
    rows.sort(key=lambda r: (r[2], r[1]))
    w, left, right, top, rh = 820, 170, 40, 96, 30
    h = top + rh * len(rows) + 50
    vmax = _nice_max(max([max(r[1], r[2]) for r in rows] + [1]))
    x = lambda v: left + (w - left - right) * v / vmax  # noqa: E731
    body = [f'<text class="t1" x="24" y="34" font-size="18" font-weight="600">{escape(title)}</text>',
            f'<text class="t2" x="24" y="56" font-size="13">{escape(subtitle)}</text>',
            _legend(left, 82, [("s1", MODE_SHORT["longctx"]), ("s2", MODE_SHORT["ledger"])])]
    for t in _ticks(vmax):
        body.append(f'<line class="grid" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top - 6}" y2="{top + rh * len(rows)}" stroke-width="1"/>'
                    f'<text class="t2" x="{x(t):.1f}" y="{top + rh * len(rows) + 18}" font-size="12" text-anchor="middle">{_fmt(t, 0 if vmax >= 10 else 1)}</text>')
    body.append(f'<text class="t2" x="{left + (w - left - right) / 2}" y="{h - 10}" font-size="12" text-anchor="middle">'
                f'Contradictions per 10,000 words (lower is better)</text>')
    for i, (m, a, b) in enumerate(rows):
        y = top + rh * i + rh / 2
        body.append(f'<text class="t1" x="{left - 12}" y="{y + 4}" font-size="13" text-anchor="end">{escape(m)}</text>'
                    f'<line class="conn" x1="{x(a):.1f}" x2="{x(b):.1f}" y1="{y}" y2="{y}" stroke-width="2"/>'
                    f'<circle class="s1 ring" cx="{x(a):.1f}" cy="{y}" r="6" stroke-width="2"><title>{escape(m)}, whole book in context: {_fmt(a)}</title></circle>'
                    f'<circle class="s2 ring" cx="{x(b):.1f}" cy="{y}" r="6" stroke-width="2"><title>{escape(m)}, fact ledger: {_fmt(b)}</title></circle>')
    return _svg(w, h, "".join(body), title)


def svg_drift(drift, title, subtitle):
    w, h, left, right, top, bottom = 820, 380, 64, 150, 96, 52
    series = {md: d for md, d in drift.items() if d}
    if not series:
        return _svg(w, 120, '<text class="t2" x="24" y="60" font-size="14">No data yet</text>', title)
    n = max(max(d) for d in series.values())
    vmax = _nice_max(max(v for d in series.values() for v in d.values() if not math.isnan(v)) or 1)
    x = lambda k: left + (w - left - right) * (k - 1) / max(1, n - 1)  # noqa: E731
    y = lambda v: top + (h - top - bottom) * (1 - v / vmax)  # noqa: E731
    body = [f'<text class="t1" x="24" y="34" font-size="18" font-weight="600">{escape(title)}</text>',
            f'<text class="t2" x="24" y="56" font-size="13">{escape(subtitle)}</text>',
            _legend(left, 82, [("s1", MODE_SHORT["longctx"]), ("s2", MODE_SHORT["ledger"])])]
    for t in _ticks(vmax, 4):
        body.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke-width="1"/>'
                    f'<text class="t2" x="{left - 10}" y="{y(t) + 4:.1f}" font-size="12" text-anchor="end">{_fmt(t, 0 if vmax >= 10 else 1)}</text>')
    for k in range(1, n + 1):
        body.append(f'<text class="t2" x="{x(k):.1f}" y="{h - bottom + 20}" font-size="12" text-anchor="middle">{k}</text>')
    body.append(f'<text class="t2" x="{left + (w - left - right) / 2}" y="{h - 12}" font-size="12" text-anchor="middle">Chapter</text>')
    for md, d in series.items():
        cls = SERIES[md]
        pts = [(x(k), y(v)) for k, v in sorted(d.items()) if not math.isnan(v)]
        body.append(f'<polyline class="{cls}" fill="none" stroke-width="2" points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}"/>')
        for (a, b), (k, v) in zip(pts, sorted(d.items())):
            body.append(f'<circle class="{cls} ring" cx="{a:.1f}" cy="{b:.1f}" r="5" stroke-width="2"><title>Chapter {k}, {MODE_SHORT[md]}: {_fmt(v)}</title></circle>')
        lx, ly = pts[-1]
        body.append(f'<text class="t1" x="{lx + 12:.1f}" y="{ly + 4:.1f}" font-size="13">{escape(MODE_SHORT[md])}</text>')
    return _svg(w, h, "".join(body), title)


def svg_cost(cells, title, subtitle):
    w, h, left, right, top, bottom = 820, 460, 64, 30, 96, 52
    pts = [(c["cost_per_book"], c["rate"], c["model"], c["mode"]) for c in cells.values() if c["cost_per_book"] > 0]
    if not pts:
        return _svg(w, 120, '<text class="t2" x="24" y="60" font-size="14">No data yet</text>', title)
    lo = 10 ** math.floor(math.log10(min(p[0] for p in pts)))
    hi = 10 ** math.ceil(math.log10(max(p[0] for p in pts)))
    vmax = _nice_max(max(p[1] for p in pts))
    x = lambda c: left + (w - left - right) * (math.log10(c) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))  # noqa: E731
    y = lambda v: top + (h - top - bottom) * (1 - v / vmax)  # noqa: E731
    body = [f'<text class="t1" x="24" y="34" font-size="18" font-weight="600">{escape(title)}</text>',
            f'<text class="t2" x="24" y="56" font-size="13">{escape(subtitle)}</text>',
            _legend(left, 82, [("s1", MODE_SHORT["longctx"]), ("s2", MODE_SHORT["ledger"])])]
    for t in _ticks(vmax, 4):
        body.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke-width="1"/>'
                    f'<text class="t2" x="{left - 10}" y="{y(t) + 4:.1f}" font-size="12" text-anchor="end">{_fmt(t, 0 if vmax >= 10 else 1)}</text>')
    e = math.log10(lo)
    while 10 ** e <= hi * 1.0001:
        v = 10 ** e
        body.append(f'<line class="grid" x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{top}" y2="{h - bottom}" stroke-width="1"/>'
                    f'<text class="t2" x="{x(v):.1f}" y="{h - bottom + 20}" font-size="12" text-anchor="middle">${v:g}</text>')
        e += 1
    body.append(f'<text class="t2" x="{left + (w - left - right) / 2}" y="{h - 12}" font-size="12" text-anchor="middle">'
                f'Cost to write one book (US$, log scale)</text>')
    # label the cheapest-for-its-quality points (lower-left frontier) and skip labels that would collide
    frontier, best = set(), float("inf")
    for c, r, m, md in sorted(pts):
        if r < best:
            frontier.add((m, md))
            best = r
    placed = []
    for c, r, m, md in sorted(pts, key=lambda p: p[1]):
        px, py = x(c), y(r)
        body.append(f'<circle class="{SERIES[md]} ring" cx="{px:.1f}" cy="{py:.1f}" r="6" stroke-width="2">'
                    f'<title>{escape(m)}, {MODE_SHORT[md]}: {_fmt(r)} per 10k words, ${c:.2f} a book</title></circle>')
        if (m, md) in frontier and all(abs(px - a) > 90 or abs(py - b) > 16 for a, b in placed):
            body.append(f'<text class="t1" x="{px + 10:.1f}" y="{py - 8:.1f}" font-size="12">{escape(m)}</text>')
            placed.append((px, py))
    return _svg(w, h, "".join(body), title)


def leaderboard_md(s):
    cs, run = s["cells"], s["run"]
    n_models = len({m for m, _ in cs})
    lines = []
    for md in ("longctx", "ledger"):
        rows = sorted([c for c in cs.values() if c["mode"] == md], key=lambda c: c["rate"])
        lines += [f"### {MODE_LABEL[md]}", "",
                  "| # | Model | Words between contradictions | Contradictions per 10k words (95% CI) | Brief facts broken /10k | Self-contradictions /10k | Plan beats hit | Length vs asked | Cost per book |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
        for i, c in enumerate(rows, 1):
            mw = f"{c['mwbc']:,.0f}" if c["mwbc"] else f"> {c['words']:,}"
            lines.append(f"| {i} | {c['model']} | {mw} | {_fmt(c['rate'])} ({_fmt(c['ci'][0])} to {_fmt(c['ci'][1])}) | "
                         f"{_fmt(c['planted_rate'])} | {_fmt(c['self_rate'])} | {c['beat'] * 100:.0f}% | "
                         f"{c['length_ratio'] * 100:.0f}% | ${c['cost_per_book']:.2f} |")
        lines.append("")
    lines += ["### What the fact ledger changes, model by model", "",
              "| Model | Whole book in context | Fact ledger | Change | Extra cost per book |", "|---|---:|---:|---:|---:|"]
    lift = []
    for m in sorted({m for m, _ in cs}):
        a, b = cs.get((m, "longctx")), cs.get((m, "ledger"))
        if a and b:
            ch = (b["rate"] - a["rate"]) / a["rate"] * 100 if a["rate"] else float("nan")
            lift.append((ch, m, a, b))
    for ch, m, a, b in sorted(lift):
        lines.append(f"| {m} | {_fmt(a['rate'])} | {_fmt(b['rate'])} | {ch:+.0f}% | ${b['cost_per_book'] - a['cost_per_book']:+.2f} |")
    lines.append("")
    ag = s["agreement"]
    if "book_spearman" in ag:
        j = ag["judges"]
        lines += ["### The two judges", "",
                  f"Judges: {j[0]} and {j[1]}. Rank correlation of contradiction rates across books: "
                  f"{_fmt(ag['book_spearman'], 2)}; across model-and-mode cells: {_fmt(ag['cell_spearman'], 2)}.", ""]
        for jn in j:
            a = ag[jn]
            share = a["quote_found"] / a["reported"] * 100 if a["reported"] else 0
            lines.append(f"- {jn}: reported {a['reported']:,} contradictions; the quote was found in the chapter for "
                         f"{share:.0f}%; {a['counted']:,} counted.")
        lines.append("")
    lines.insert(0, f"{n_models} models, {sum(c['books'] for c in cs.values())} books, "
                    f"{sum(c['words'] for c in cs.values()):,} words. Mean of two judges. Run of {run.get('date', '?')} "
                    f"on {run.get('provider', '?')}.\n")
    return "\n".join(lines)


def build(root, out_dir=None):
    out_dir = out_dir or root
    s = summarize(root)
    os.makedirs(os.path.join(out_dir, "charts"), exist_ok=True)
    n_models = len({m for m, _ in s["cells"]})
    nb = sum(c["books"] for c in s["cells"].values())
    sub = f"{n_models} models, {nb} books of 12 chapters, mean of two judges"
    with open(os.path.join(out_dir, "charts", "harness-lift.svg"), "w", encoding="utf-8") as f:
        f.write(svg_dumbbell(s["cells"], "Same model, two ways of writing a book", sub))
    with open(os.path.join(out_dir, "charts", "drift.svg"), "w", encoding="utf-8") as f:
        f.write(svg_drift(s["drift"], "Where books break: contradictions by chapter", sub + ", all models pooled"))
    with open(os.path.join(out_dir, "charts", "cost.svg"), "w", encoding="utf-8") as f:
        f.write(svg_cost(s["cells"], "Cost of a book against its contradictions", sub))
    with open(os.path.join(out_dir, "leaderboard.md"), "w", encoding="utf-8") as f:
        f.write(leaderboard_md(s))
    slim = {"run": s["run"], "cells": list(s["cells"].values()), "drift": s["drift"], "agreement": s["agreement"],
            "incomplete": s["incomplete"]}
    def clean(o):
        if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
            return None
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o
    with open(os.path.join(out_dir, "leaderboard.json"), "w", encoding="utf-8") as f:
        json.dump(clean(slim), f, indent=1, allow_nan=False, default=lambda o: None)
    return s
