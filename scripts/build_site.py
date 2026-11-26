#!/usr/bin/env python3
"""Build the data files for the CanonBench results site (site/). Standard library only.

    python3 scripts/build_site.py                       # results/v0.1 -> site/data
    python3 scripts/build_site.py --results results/v0.1 --out site/data

Every score comes from canonbench.score and every counting decision from canonbench.judge.is_counted; this script
only arranges the numbers for the page and finds where each counted contradiction sits in its chapter, so the
reader can mark it. It is safe to rerun at any time, also while a run is still writing or judging: unfinished
books are shown as unfinished, and the scores use finished books only, exactly as `canonbench report` does.

Writes
  data/leaderboard.json                     run facts, one cell per model and mode, drift, judge agreement, progress
  data/index.json                           every book that exists, with its progress
  data/examples.json                        plot holes both judges agree on, most vivid first
  data/books/<model>/<mode>/<brief>.json    chapter texts with each judge's counted contradictions located in them
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import canonbench.metrics as metrics_mod  # noqa: E402
import canonbench.score as score_mod  # noqa: E402
import canonbench.textutil as textutil_mod  # noqa: E402
from canonbench.brief import all_briefs, fact_scope  # noqa: E402
from canonbench.judge import is_counted  # noqa: E402
from canonbench.score import _slug, load, summarize  # noqa: E402
from canonbench.textutil import locate, overlaps, words  # noqa: E402

MODES = [("longctx", "Whole book in context"), ("ledger", "Fact ledger")]
VERSION = "v0.1"


# ---------------------------------------------------------------- small helpers

def clean(o):
    """A JSON-safe copy: NaN and infinities become null, tuples become lists, keys become strings."""
    if isinstance(o, bool) or o is None:
        return o
    if isinstance(o, float):
        return round(o, 6) if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def write_json(path, obj, written):
    """Write atomically (a page loading during a rebuild never sees half a file) and readable by any web server."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    data = json.dumps(clean(obj), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    written.add(os.path.abspath(path))


def remove_stale(out_dir, written):
    """Remove book files from an earlier build that no longer exist in the results (and leftover temp files)."""
    books_dir = os.path.join(out_dir, "books")
    for dp, dirs, fs in os.walk(books_dir, topdown=False):
        for fn in fs:
            p = os.path.abspath(os.path.join(dp, fn))
            if (fn.endswith(".json") or fn.startswith(".tmp-")) and p not in written:
                os.remove(p)
        if dp != books_dir and not os.listdir(dp):
            os.rmdir(dp)


def cache_metrics(path):
    """Remember canonbench.metrics.book_metrics results between builds, so a rebuild only measures the books that
    changed. The numbers are the function's own: the key is a hash of the whole book, and the cache is dropped when
    metrics.py or textutil.py change. Returns a function that saves the cache."""
    ver = hashlib.sha1(b"".join(open(m.__file__, "rb").read() for m in (metrics_mod, textutil_mod))).hexdigest()
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    known = old.get("books", {}) if old.get("version") == ver else {}
    used, original = {}, metrics_mod.book_metrics

    def book_metrics(book):
        key = hashlib.sha1(json.dumps(book, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if key not in used:
            used[key] = known[key] if key in known else original(book)
        return json.loads(json.dumps(used[key]))   # a fresh copy each time, as the original returns

    score_mod.book_metrics = book_metrics

    def save():
        score_mod.book_metrics = original
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": ver, "books": used}, f)
            os.replace(tmp, path)
        except OSError:
            pass
    return save


def with_retries(fn, *args, tries=5):
    """The run writes its files while we read them; a file caught mid-write is read again a moment later."""
    for i in range(tries):
        try:
            return fn(*args)
        except ValueError:
            if i == tries - 1:
                raise
            time.sleep(1.5)


def nfc(s):
    return unicodedata.normalize("NFC", (s or "").replace("\r\n", "\n").replace("\r", "\n"))


def find_spans(quote, text):
    """Where a judge's quote sits in the chapter: one span, or one per part when an ellipsis skips words."""
    q = nfc(quote)
    sp = locate(q, text)
    if sp:
        return [list(sp)]
    parts = [p for p in re.split(r"\.\.\.|…", q) if words(p)]
    if len(parts) < 2:
        return []
    out, pos = [], 0
    for p in parts:
        r = locate(p, text[pos:])
        if not r:
            return []
        out.append([pos + r[0], pos + r[1]])
        pos += r[1]
    return out


def merge_spans(spans):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def spans_touch(a, b):
    return any(s1 < e2 and s2 < e1 for s1, e1 in a for s2, e2 in b)


def n_words(s):
    return len(words(s))


# ---------------------------------------------------------------- one book

def build_book(book, judgments, judges, brief, slug):
    """The page's view of one book: text, plan, facts and the counted contradictions grouped into issues."""
    facts = {f["id"]: f for f in brief["facts"]}
    n_plan = len(brief["chapters"])
    efacts = [{x["id"]: x for x in (j.get("efacts") or [])} if j else {} for j in judgments]
    chapters, examples = [], []
    totals = {"issues": 0, "agreed": 0, "by_judge": [0] * len(judges), "fixes": 0}
    texts = {}
    for i, ch in enumerate(book["chapters"]):
        texts[ch["n"]] = nfc(ch.get("text", ""))
    for i, ch in enumerate(book["chapters"]):
        n = ch["n"]
        text = texts[n]
        plan = brief["chapters"][n - 1] if n - 1 < n_plan else {"title": "", "beat": ""}
        judged, beat_hit, items = [], [], []
        for ji, j in enumerate(judgments):
            jc = j["chapters"][i] if j and i < len(j.get("chapters", [])) else None
            judged.append(jc is not None)
            if jc is None:
                beat_hit.append(None)
                continue
            beat = jc.get("beat") or {}
            beat_hit.append({"hit": bool(beat.get("done") and beat.get("verified")), "quote": beat.get("quote") or ""})
            for c in jc.get("contradictions", []):
                if not is_counted(c):
                    continue
                against = c.get("against", "")
                if c.get("kind") == "planted" and against in facts:
                    f = facts[against]
                    ref = {"id": against, "kind": "planted", "type": f.get("type", ""), "text": f["text"]}
                else:
                    x = efacts[ji].get(against) or {}
                    ref = {"id": against, "kind": "self", "ch": x.get("ch"), "text": x.get("fact", ""),
                           "quote": x.get("quote", "")}
                    if x.get("ch") in texts and x.get("quote"):
                        sp = find_spans(x["quote"], texts[x["ch"]])
                        if sp:
                            ref["spans"] = sp
                items.append({"judge": ji, "against": against, "kind": c.get("kind"), "quote": c.get("quote", ""),
                              "why": c.get("why", ""), "spans": find_spans(c.get("quote", ""), text), "ref": ref})
                totals["by_judge"][ji] += 1
        issues = group_issues(items, n)
        totals["issues"] += len(issues)
        totals["agreed"] += sum(1 for x in issues if x["agreed"])
        totals["fixes"] += ch.get("fixes_applied", 0) or 0
        chapters.append({"n": n, "title": plan.get("title", ""), "beat": plan.get("beat", ""),
                         "words": ch.get("words", 0), "fixes": ch.get("fixes_applied"), "text": text,
                         "judged": judged, "beat_hit": beat_hit, "issues": issues})
        for iss in issues:
            if iss["agreed"]:
                ex = example_from(iss, text, n)
                if ex:
                    examples.append(ex)
    status = {"written": len(book["chapters"]), "planned": book.get("n_chapters") or n_plan, "done": bool(book.get("done")),
              "judged": [len(j.get("chapters", [])) if j else 0 for j in judgments],
              "judge_done": [bool(j and j.get("done")) for j in judgments]}
    out = {"model": book["model"], "slug": slug, "mode": book["mode"], "brief": brief["id"], "title": brief["title"],
           "kind": brief["kind"], "premise": brief.get("premise", ""), "judges": judges, "status": status,
           "words": sum(c.get("words", 0) for c in book["chapters"]), "totals": totals,
           "facts": [{"id": f["id"], "type": f.get("type", ""), "text": f["text"], "from": f.get("from", 1),
                      "until": f.get("until"), "scope": fact_scope(f, n_plan).strip(" ()")} for f in brief["facts"]],
           "chapters": chapters}
    return out, examples


def group_issues(items, n):
    """Counted contradictions that mark the same passage become one issue. An issue is 'agreed' when the two judges
    counted contradictions whose quotes share at least half their words (the plot-holes rule)."""
    k = len(items)
    parent = list(range(k))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    pair_ok = {}
    for a in range(k):
        for b in range(a + 1, k):
            x, y = items[a], items[b]
            share = x["judge"] != y["judge"] and overlaps(x["quote"], y["quote"])
            if share:
                pair_ok[(a, b)] = True
            if share or spans_touch(x["spans"], y["spans"]):
                parent[find(a)] = find(b)
    groups = {}
    for a in range(k):
        groups.setdefault(find(a), []).append(a)
    issues = []
    for members in groups.values():
        its = [items[a] for a in members]
        agreed = any(pair_ok.get((a, b)) for a in members for b in members if a < b)
        spans = merge_spans([s for it in its for s in it["spans"]])
        issues.append({"agreed": agreed, "judges": sorted({it["judge"] for it in its}), "spans": spans, "items": its})
    issues.sort(key=lambda x: (x["spans"][0][0] if x["spans"] else 10 ** 9))
    for idx, x in enumerate(issues, 1):
        x["id"] = f"{n}.{idx}"
    return issues


# ---------------------------------------------------------------- plot holes both judges agree on

DEATH = re.compile(r"\b(dead|died|dies|death|deceased|killed|buried|funeral|grave|alive|ghost|widow(er)?|late (wife|husband|father|mother))\b", re.I)
NAMES = re.compile(r"\b(names?|named|spell(ed|ing|s)?|called|surname|misspell\w*)\b", re.I)
KIN = re.compile(r"\b(brothers?|sisters?|sons?|daughters?|child(ren)?|siblings?|twins?)\b", re.I)
WHEN = re.compile(r"\b(1[5-9]\d\d|20\d\d|years? old|born|aged?|birthday)\b", re.I)
BODY = re.compile(r"\b(scar|left (hand|arm|eye|leg)|right (hand|arm|eye|leg)|forearm|limp)\b", re.I)
KNOWS = re.compile(r"\b(knows?|knew|secret|told|learns?|learned|discovers?|discovered)\b", re.I)


def example_from(iss, text, n):
    """One candidate plot hole from an agreed issue, with a vividness score (higher = shown first)."""
    by_judge = {}
    for it in iss["items"]:
        by_judge.setdefault(it["judge"], []).append(it)
    if len(by_judge) < 2:
        return None
    # the best-matching pair of quotes across the two judges
    js = sorted(by_judge)
    best, pair = -1.0, None
    for a in by_judge[js[0]]:
        for b in by_judge[js[1]]:
            wa, wb = {w.lower() for w in words(a["quote"])}, {w.lower() for w in words(b["quote"])}
            sc = len(wa & wb) / max(1, min(len(wa), len(wb)))
            if sc > best:
                best, pair = sc, (a, b)
    a, b = pair
    spans = merge_spans(a["spans"] + b["spans"])
    if len(spans) == 1 and spans[0][1] - spans[0][0] <= 420:
        quote = text[spans[0][0]:spans[0][1]]
    else:
        short = min((a, b), key=lambda x: len(x["quote"]))
        quote = text[short["spans"][0][0]:short["spans"][-1][1]] if len(short["spans"]) == 1 else short["quote"]
    planted = [x for x in (a, b) if x["ref"]["kind"] == "planted"]
    breaks = dict((planted or [a])[0]["ref"])
    fact = breaks.get("text", "") + " " + breaks.get("quote", "")
    whys = a["why"] + " " + b["why"]
    score = 3
    if DEATH.search(fact) and (breaks.get("type") == "state" or breaks["kind"] == "self"):
        score += 8                                                  # the dead come back, or die twice
    elif DEATH.search(fact + " " + whys):
        score += 2
    score += 5 if NAMES.search(whys) else 0                         # wrong or misspelled names
    score += 3 if WHEN.search(whys) else 0                          # impossible dates and ages
    score += 3 if KNOWS.search(fact) and breaks.get("type") == "knowledge" else 0   # knows too early
    score += 2 if KIN.search(whys) else 0                           # family members appear or vanish
    score += 2 if BODY.search(whys) else 0                          # the scar changes arm
    score += 2 if a["ref"]["id"] == b["ref"]["id"] else 0          # both judges name the same fact
    qn = n_words(quote)
    score += 1 if 8 <= qn <= 32 else (-2 if qn > 45 else -1 if qn < 6 else 0)
    return {"chapter": n, "issue": iss["id"], "quote": quote, "breaks": breaks,
            "reasons": [{"judge": a["judge"], "why": a["why"], "against": a["ref"]["id"]},
                        {"judge": b["judge"], "why": b["why"], "against": b["ref"]["id"]}],
            "score": score}


def pick_examples(cands, limit=40):
    """Most vivid first, without letting one book, one brief, one model or one broken fact fill the list."""
    chosen, seen = [], {}

    def keys(c):
        bk = (c["slug"], c["mode"], c["brief"])
        return {("book",) + bk: 3, ("fact",) + bk + (c["breaks"].get("id"),): 4, ("brief", c["brief"]): 1.5,
                ("model", c["slug"]): 1}

    pool = sorted(cands, key=lambda c: (-c["score"], c["slug"], c["mode"], c["brief"], c["chapter"]))
    while pool and len(chosen) < limit:
        c = max(pool, key=lambda c: c["score"] - sum(w * seen.get(k, 0) for k, w in keys(c).items()))
        pool.remove(c)
        chosen.append(c)
        for k in keys(c):
            seen[k] = seen.get(k, 0) + 1
    return chosen


# ---------------------------------------------------------------- the whole site

def build(results, out_dir):
    written = set()
    s = with_retries(summarize, results)
    books, judg, _run = with_retries(load, results)
    run = s["run"]
    judges = run.get("judges") or sorted({k[0] for k in judg})
    briefs = {b["id"]: b for b in all_briefs()}
    brief_order = sorted(briefs)

    # models: the order in run.json, then anything that wrote a book without being listed there
    names = list((run.get("models") or {}).keys())
    for b in books:
        if b["model"] not in names:
            names.append(b["model"])
    price = run.get("models") or {}
    models = []
    for m in names:
        p = price.get(m, {})
        src = p.get("price_source", "")
        models.append({"name": m, "slug": _slug(m), "price_in": p.get("price_in_per_mtok"),
                       "price_out": p.get("price_out_per_mtok"), "price_source": src,
                       "price_estimate": src.lower().startswith("estimate") or not src})

    rows = {(r["model"], r["mode"], r["brief"]): r for r in s["rows"]}
    index_books, cands = [], []
    for b in sorted(books, key=lambda b: (names.index(b["model"]), b["mode"], b["brief"])):
        brief = briefs.get(b["brief"])
        if not brief:
            continue
        slug = _slug(b["model"])
        js = [judg.get((jn, b["model"], b["mode"], b["brief"])) for jn in judges]
        page, exs = build_book(b, js, judges, brief, slug)
        rel = f"books/{slug}/{b['mode']}/{b['brief']}.json"
        write_json(os.path.join(out_dir, rel), page, written)
        r = rows.get((b["model"], b["mode"], b["brief"]))
        complete = bool(r and r["complete"])
        index_books.append({"model": b["model"], "slug": slug, "mode": b["mode"], "brief": b["brief"], "path": rel,
                            "written": page["status"]["written"], "planned": page["status"]["planned"],
                            "done": page["status"]["done"], "judged": page["status"]["judged"],
                            "complete": complete, "words": page["words"], "issues": page["totals"]["issues"],
                            "agreed": page["totals"]["agreed"],
                            "rate": (10000 * r["contra"] / r["words"]) if complete and r["words"] else None})
        for e in exs:
            e.update(model=b["model"], slug=slug, mode=b["mode"], brief=b["brief"], title=brief["title"],
                     kind=brief["kind"])
            cands.append(e)

    # leaderboard cells, plus what each model has done so far
    cells = []
    for (m, md), c in s["cells"].items():
        c = dict(c)
        c["slug"] = _slug(m)
        cells.append(c)
    n_briefs = len(briefs)
    n_ch = run.get("chapters") or 12
    progress = []
    for mo in models:
        for md, _label in MODES:
            mine = [x for x in index_books if x["model"] == mo["name"] and x["mode"] == md]
            progress.append({"model": mo["name"], "slug": mo["slug"], "mode": md, "books_planned": n_briefs,
                             "books_started": len(mine), "books_written": sum(x["done"] for x in mine),
                             "books_complete": sum(x["complete"] for x in mine),
                             "chapters_written": sum(x["written"] for x in mine),
                             "chapters_planned": n_briefs * n_ch,
                             "chapters_judged": [sum(x["judged"][i] for x in mine) for i in range(len(judges))]})

    def best(md):
        cs = [c for c in cells if c["mode"] == md and c.get("rate") is not None and math.isfinite(c["rate"])]
        if not cs:
            return None
        c = min(cs, key=lambda c: (c["rate"], -c["words"]))
        return {"model": c["model"], "slug": c["slug"], "mwbc": c["mwbc"], "words": c["words"],
                "contradictions": c["contradictions"], "books": c["books"], "rate": c["rate"]}

    pairs = []
    for mo in models:
        a, b = s["cells"].get((mo["name"], "longctx")), s["cells"].get((mo["name"], "ledger"))
        if a and b:
            pairs.append({"model": mo["name"], "longctx": a["rate"], "ledger": b["rate"],
                          "improved": b["rate"] < a["rate"]})
    headline = {"ledger": best("ledger"), "longctx": best("longctx"),
                "improved": {"n": sum(p["improved"] for p in pairs), "of": len(pairs), "models": pairs}}

    n_books_planned = len(models) * len(MODES) * n_briefs
    counts = {
        "models": len(models), "briefs": n_briefs, "modes": len(MODES), "judges": len(judges),
        "chapters_per_book": n_ch, "books_planned": n_books_planned, "books_started": len(index_books),
        "books_written": sum(x["done"] for x in index_books), "books_complete": sum(x["complete"] for x in index_books),
        "chapters_planned": n_books_planned * n_ch, "chapters_written": sum(x["written"] for x in index_books),
        "words_written": sum(x["words"] for x in index_books),
        "chapters_judged": {jn: sum(x["judged"][i] for x in index_books) for i, jn in enumerate(judges)},
        "issues": sum(x["issues"] for x in index_books), "agreed": sum(x["agreed"] for x in index_books),
        "facts": sum(len(b["facts"]) for b in briefs.values()),
    }
    n_complete = {md: sum(1 for r in s["rows"] if r["complete"] and r["mode"] == md) for md, _ in MODES}
    drift = {md: [{"n": int(k), "rate": v} for k, v in sorted(s["drift"].get(md, {}).items())] for md, _ in MODES}
    run_meta = {k: run.get(k) for k in ("provider", "regions", "date", "judges", "words_per_chapter", "chapters",
                                        "temperature_writer", "temperature_judge")}
    run_meta["judges"] = judges
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    brief_list = [{"id": i, "title": briefs[i]["title"], "kind": briefs[i]["kind"], "facts": len(briefs[i]["facts"]),
                   "chapters": len(briefs[i]["chapters"])} for i in brief_order]
    modes = [{"id": m, "label": lab} for m, lab in MODES]

    write_json(os.path.join(out_dir, "leaderboard.json"), {
        "version": VERSION, "generated": now, "run": run_meta, "modes": modes, "models": models, "briefs": brief_list,
        "cells": cells, "drift": drift, "drift_books": n_complete, "agreement": s["agreement"], "progress": progress,
        "counts": counts, "headline": headline}, written)
    write_json(os.path.join(out_dir, "index.json"), {
        "version": VERSION, "generated": now, "judges": judges, "modes": modes, "models": models,
        "briefs": brief_list, "books": index_books}, written)
    picked = pick_examples(cands)
    for e in picked:
        e["link"] = f"#read/{e['slug']}/{e['mode']}/{e['brief']}/{e['chapter']}/{e['issue']}"
    write_json(os.path.join(out_dir, "examples.json"), {
        "version": VERSION, "generated": now, "judges": judges, "candidates": len(cands), "examples": picked}, written)
    remove_stale(out_dir, written)
    return counts, len(cands), len(cells)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--results", default=os.path.join(ROOT, "results", "v0.1"), help="results folder (results/v0.1)")
    ap.add_argument("--out", default=os.path.join(ROOT, "site", "data"), help="where to write the data files")
    ap.add_argument("--no-cache", action="store_true", help="measure every book again instead of reusing the "
                    "text measures of books that have not changed since the last build")
    a = ap.parse_args(argv)
    t0 = time.time()
    cache = os.path.join(tempfile.gettempdir(), "canonbench-site-" + hashlib.sha1(
        os.path.abspath(a.results).encode("utf-8")).hexdigest()[:12] + ".json")
    save = (lambda: None) if a.no_cache else cache_metrics(cache)
    try:
        counts, n_cands, n_cells = build(a.results, a.out)
    finally:
        save()
    print(f"site data: {counts['books_started']} books ({counts['books_written']} written, {counts['books_complete']} "
          f"fully judged of {counts['books_planned']}), {n_cells} leaderboard cells, {counts['issues']} flagged passages, "
          f"{n_cands} agreed by both judges -> {os.path.relpath(a.out)} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
