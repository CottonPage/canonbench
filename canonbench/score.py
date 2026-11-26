"""Turn books + judgments into numbers. Everything here is deterministic given the saved files."""
import json
import os
import random
import statistics

from .judge import is_counted
from .metrics import book_metrics


def _slug(s):
    return "".join(ch if ch.isalnum() or ch in "-." else "-" for ch in s.lower()).strip("-")


def load(root):
    """Books, judgments and run metadata under a results directory (results/v0.1)."""
    books, judg = [], {}
    for dp, _d, fs in os.walk(os.path.join(root, "books")):
        for fn in fs:
            if fn.endswith(".json"):
                with open(os.path.join(dp, fn), encoding="utf-8") as f:
                    books.append(json.load(f))
    for dp, _d, fs in os.walk(os.path.join(root, "judgments")):
        for fn in fs:
            if fn.endswith(".json"):
                with open(os.path.join(dp, fn), encoding="utf-8") as f:
                    j = json.load(f)
                judg[(j["judge"], j["model"], j["mode"], j["brief"])] = j
    run = {}
    if os.path.exists(os.path.join(root, "run.json")):
        with open(os.path.join(root, "run.json"), encoding="utf-8") as f:
            run = json.load(f)
    return books, judg, run


def _counted(ch, kind=None):
    return sum(1 for c in ch["contradictions"] if is_counted(c) and (kind is None or c["kind"] == kind))


def book_rows(books, judg, run):
    judges = run.get("judges") or sorted({k[0] for k in judg})
    models = run.get("models", {})
    rows = []
    for b in books:
        js = [judg.get((jn, b["model"], b["mode"], b["brief"])) for jn in judges]
        complete = b.get("done") and all(j and j.get("done") for j in js)
        m = book_metrics(b)
        price = models.get(b["model"], {})
        cost = m["in_tokens"] / 1e6 * price.get("price_in_per_mtok", 0) + m["out_tokens"] / 1e6 * price.get("price_out_per_mtok", 0)
        chapters = []
        for i, ch in enumerate(b["chapters"]):
            per = {}
            for jn, j in zip(judges, js):
                if j and i < len(j["chapters"]):
                    jc = j["chapters"][i]
                    per[jn] = {"all": _counted(jc), "planted": _counted(jc, "planted"), "self": _counted(jc, "self"),
                               "reported": len(jc["contradictions"]),
                               "quoted_ok": sum(1 for c in jc["contradictions"] if c["in_text"]),
                               "beat": bool(jc["beat"]["done"] and jc["beat"].get("quote") and jc["beat"]["verified"]),
                               "parsed": jc["parsed"]}
            mean = lambda key: statistics.mean(p[key] for p in per.values()) if per else 0.0  # noqa: E731
            chapters.append({"n": ch["n"], "words": ch["words"], "judges": per, "contra": mean("all"),
                             "planted": mean("planted"), "self": mean("self"),
                             "beat": statistics.mean(1.0 if p["beat"] else 0.0 for p in per.values()) if per else 0.0})
        rows.append({"model": b["model"], "mode": b["mode"], "brief": b["brief"], "complete": bool(complete),
                     "words": m["words"], "chapters": chapters, "metrics": m, "cost_usd": cost,
                     "contra": sum(c["contra"] for c in chapters), "planted": sum(c["planted"] for c in chapters),
                     "self": sum(c["self"] for c in chapters)})
    return rows


def _rate(chs):
    w = sum(c["words"] for c in chs)
    return 10000 * sum(c["contra"] for c in chs) / w if w else float("nan")


def bootstrap_ci(chs, n=2000, seed=7):
    """95% interval for contradictions per 10k words, resampling chapters."""
    if len(chs) < 3:
        return (float("nan"), float("nan"))
    rnd = random.Random(seed)
    vals = sorted(_rate([chs[rnd.randrange(len(chs))] for _ in chs]) for _ in range(n))
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def cells(rows):
    """Pooled statistics per (model, mode) over complete books."""
    out = {}
    for r in rows:
        if not r["complete"]:
            continue
        out.setdefault((r["model"], r["mode"]), []).append(r)
    res = {}
    for key, rs in out.items():
        chs = [c for r in rs for c in r["chapters"]]
        words = sum(c["words"] for c in chs)
        contra = sum(c["contra"] for c in chs)
        judges = sorted({jn for c in chs for jn in c["judges"]})
        by_judge = {jn: 10000 * sum(c["judges"][jn]["all"] for c in chs if jn in c["judges"]) / words for jn in judges} if words else {}
        lo, hi = bootstrap_ci(chs)
        res[key] = {
            "model": key[0], "mode": key[1], "books": len(rs), "words": words, "contradictions": contra,
            "rate": _rate(chs), "ci": [lo, hi], "rate_by_judge": by_judge,
            "planted_rate": 10000 * sum(c["planted"] for c in chs) / words if words else 0,
            "self_rate": 10000 * sum(c["self"] for c in chs) / words if words else 0,
            # words between contradictions: only defined once at least one contradiction (mean of judges) is seen;
            # below that the honest statement is "more than the words written"
            "mwbc": (words / contra) if contra >= 1 else None,
            "beat": statistics.mean(c["beat"] for c in chs) if chs else 0,
            "length_ratio": statistics.median(r["metrics"]["length_ratio_median"] for r in rs),
            "reuse8": statistics.mean(r["metrics"]["reuse8"] for r in rs),
            "slop_per_10k": 10000 * sum(r["metrics"]["slop_per_10k"] * r["words"] / 10000 for r in rs) / words if words else 0,
            "dashes_per_1k": 1000 * sum(r["metrics"]["dashes_per_1k"] * r["words"] / 1000 for r in rs) / words if words else 0,
            "mtld_slope": statistics.mean(r["metrics"]["mtld_slope"] for r in rs),
            "truncated": sum(r["metrics"]["truncated"] for r in rs),
            "cost_per_book": statistics.mean(r["cost_usd"] for r in rs),
            "minutes_per_book": statistics.mean(r["metrics"]["seconds"] for r in rs) / 60,
            "fixes_per_book": statistics.mean(r["metrics"]["fixes_applied"] for r in rs),
            "per_brief": {r["brief"]: 10000 * r["contra"] / r["words"] if r["words"] else None for r in rs},
        }
    return res


def drift(rows, mode):
    """Contradictions per 10k words by chapter position, pooled over every complete book in a mode."""
    by = {}
    for r in rows:
        if r["complete"] and r["mode"] == mode:
            for c in r["chapters"]:
                by.setdefault(c["n"], []).append(c)
    return {n: _rate(chs) for n, chs in sorted(by.items())}


def _spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    if len(xs) < 3:
        return float("nan")
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def judge_agreement(rows, judges):
    """How much the two judges agree: per-book rank correlation, chapter-level agreement, quote honesty."""
    comp = [r for r in rows if r["complete"]]
    out = {"judges": judges}
    if len(judges) >= 2:
        a, b = judges[0], judges[1]
        xa = [sum(c["judges"][a]["all"] for c in r["chapters"]) / max(1, r["words"]) for r in comp]
        xb = [sum(c["judges"][b]["all"] for c in r["chapters"]) / max(1, r["words"]) for r in comp]
        out["book_spearman"] = _spearman(xa, xb)
        cells_a = {}
        for r in comp:
            for c in r["chapters"]:
                cells_a.setdefault((r["model"], r["mode"]), [0, 0, 0])
                cells_a[(r["model"], r["mode"])][0] += c["judges"][a]["all"]
                cells_a[(r["model"], r["mode"])][1] += c["judges"][b]["all"]
                cells_a[(r["model"], r["mode"])][2] += c["words"]
        ka = [v[0] / v[2] for v in cells_a.values() if v[2]]
        kb = [v[1] / v[2] for v in cells_a.values() if v[2]]
        out["cell_spearman"] = _spearman(ka, kb)
        both = one = none = 0
        for r in comp:
            for c in r["chapters"]:
                fa, fb = c["judges"][a]["all"] > 0, c["judges"][b]["all"] > 0
                both += fa and fb
                one += fa != fb
                none += not fa and not fb
        out["chapters"] = {"both_flag": both, "one_flags": one, "neither": none}
    for jn in judges:
        rep = sum(c["judges"][jn]["reported"] for r in comp for c in r["chapters"] if jn in c["judges"])
        ok = sum(c["judges"][jn]["quoted_ok"] for r in comp for c in r["chapters"] if jn in c["judges"])
        cnt = sum(c["judges"][jn]["all"] for r in comp for c in r["chapters"] if jn in c["judges"])
        out[jn] = {"reported": rep, "quote_found": ok, "counted": cnt}
    return out


def summarize(root):
    books, judg, run = load(root)
    rows = book_rows(books, judg, run)
    cs = cells(rows)
    judges = run.get("judges") or sorted({k[0] for k in judg})
    return {"run": run, "rows": rows, "cells": cs, "drift": {m: drift(rows, m) for m in ("longctx", "ledger")},
            "agreement": judge_agreement(rows, judges),
            "incomplete": [(r["model"], r["mode"], r["brief"]) for r in rows if not r["complete"]]}
