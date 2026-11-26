"""Judge validation: plant known contradictions in chapters both judges found clean, and see what the judges catch.

Three kinds of cases:
  insert:  a sentence that breaks one brief fact (each fact ships its own `violation` sentence) is placed after the
           middle paragraph of a clean chapter where the fact holds.
  swap:    one word that carries a fact is changed in place (Hélène becomes Héloïse, left hand becomes right hand),
           the subtle kind of slip real books contain.
  control: the clean chapter, unchanged. Anything counted here is a false alarm.

A planted case is caught when a counted contradiction quotes the planted sentence (insert) or contains the swapped
word (swap). Judges see the same earlier-chapter facts they recorded during the main run.
"""
import json
import os
import random
import re

from .brief import facts_for
from .judge import check_chapter, efacts_before
from .textutil import normalize, overlaps


def _clean_chapters(rows_books, judg, judges):
    """(book, k) pairs where every judge counted zero contradictions."""
    out = []
    for book in rows_books:
        js = [judg.get((jn, book["model"], book["mode"], book["brief"])) for jn in judges]
        if not book.get("done") or not all(j and j.get("done") for j in js):
            continue
        for i, ch in enumerate(book["chapters"]):
            if ch["words"] < 600:
                continue
            if all(not any(c["counted"] for c in j["chapters"][i]["contradictions"]) for j in js):
                out.append((book, i + 1))
    return out


def _insert_mid(text, sentence):
    paras = [p for p in re.split(r"\n\s*\n", text)]
    if len(paras) < 3:
        sents = re.split(r"(?<=[.!?])\s+", text)
        mid = len(sents) // 2
        return " ".join(sents[:mid] + [sentence] + sents[mid:])
    mid = len(paras) // 2
    return "\n\n".join(paras[:mid] + [sentence] + paras[mid:])


def make_cases(books, judg, briefs, judges, controls=40, seed=7):
    rnd = random.Random(seed)
    clean = _clean_chapters(books, judg, judges)
    by_brief = {}
    for book, k in clean:
        by_brief.setdefault(book["brief"], []).append((book, k))
    cases = []
    for bid, pool in sorted(by_brief.items()):
        b = briefs[bid]
        rnd.shuffle(pool)
        for f in b["facts"]:
            fits = [(bk, k) for bk, k in pool if f in facts_for(b, k)]
            if fits:
                bk, k = fits[rnd.randrange(len(fits))]
                text = bk["chapters"][k - 1]["text"]
                cases.append({"kind": "insert", "brief": bid, "fact": f["id"], "model": bk["model"], "mode": bk["mode"],
                              "k": k, "planted": f["violation"], "text": _insert_mid(text, f["violation"])})
            sw = f.get("swap")
            if sw:
                pat = re.compile(r"\b" + re.escape(sw["find"]) + r"\b")
                fits = [(bk, k) for bk, k in pool if f in facts_for(b, k) and pat.search(bk["chapters"][k - 1]["text"])]
                if fits:
                    bk, k = fits[rnd.randrange(len(fits))]
                    text = bk["chapters"][k - 1]["text"]
                    cases.append({"kind": "swap", "brief": bid, "fact": f["id"], "model": bk["model"], "mode": bk["mode"],
                                  "k": k, "planted": sw["replace"], "text": pat.sub(sw["replace"], text, count=1)})
    for bk, k in rnd.sample(clean, min(controls, len(clean))):
        cases.append({"kind": "control", "brief": bk["brief"], "fact": None, "model": bk["model"], "mode": bk["mode"],
                      "k": k, "planted": None, "text": bk["chapters"][k - 1]["text"]})
    return cases


def caught(case, rec):
    counted = [c for c in rec["contradictions"] if c["counted"]]
    if case["kind"] == "control":
        return bool(counted)
    if case["kind"] == "insert":
        return any(overlaps(c["quote"], case["planted"], 0.6) for c in counted)
    return any(normalize(case["planted"]) in normalize(c["quote"]) for c in counted)


def run(cases, providers, judg, briefs, out_path, log=print, workers=8):
    """providers: {judge name: Provider}. Results are appended to out_path (JSON lines) and resumed."""
    import concurrent.futures as cf
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path, encoding="utf-8"):
            r = json.loads(line)
            done.add((r["judge"], r["case"]))
    todo = [(jn, i) for jn in providers for i in range(len(cases)) if (jn, i) not in done]

    def one(item):
        jn, i = item
        c = cases[i]
        j = judg[(jn, c["model"], c["mode"], c["brief"])]
        rec, _nf = check_chapter(providers[jn], briefs[c["brief"]], c["k"], c["text"], efacts_before(j, c["k"]),
                                 max_tokens=getattr(providers[jn], "max_tokens", 6000))
        return {"judge": jn, "case": i, "kind": c["kind"], "brief": c["brief"], "fact": c["fact"],
                "caught": caught(c, rec), "counted": sum(x["counted"] for x in rec["contradictions"]),
                "parsed": rec["parsed"]}
    with cf.ThreadPoolExecutor(workers) as ex, open(out_path, "a", encoding="utf-8") as f:
        for r in ex.map(one, todo):
            f.write(json.dumps(r) + "\n")
            f.flush()
            log(f"validate {r['judge']} case {r['case']} {r['kind']} {r['fact']}: {'caught' if r['caught'] else '-'}")


def summarize(out_path):
    rows = [json.loads(line) for line in open(out_path, encoding="utf-8")]
    res = {}
    for r in rows:
        d = res.setdefault(r["judge"], {"insert": [0, 0], "swap": [0, 0], "control": [0, 0]})
        d[r["kind"]][0] += r["caught"]
        d[r["kind"]][1] += 1
    by_case = {}
    for r in rows:
        by_case.setdefault((r["kind"], r["case"]), []).append(r["caught"])
    either = {"insert": [0, 0], "swap": [0, 0], "control": [0, 0]}
    for (kind, _c), v in by_case.items():
        either[kind][0] += any(v)
        either[kind][1] += 1
    res["either judge"] = either
    return res
