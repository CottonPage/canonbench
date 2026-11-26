"""Deterministic measures of a book: no model involved, so anyone gets the same numbers."""
import re
import statistics

from .textutil import normalize, words

# Phrases that readers increasingly flag as machine prose. Counted per 10,000 words; a signal, not a verdict.
SLOP = ["a testament to", "tapestry", "couldn't help but", "could not help but", "barely above a whisper",
        "the weight of", "let out a breath", "a breath he didn't know", "a breath she didn't know", "a mix of",
        "something shifted", "in that moment", "the air was thick", "palpable", "unspoken", "delve", "navigate the",
        "a dance of", "symphony of", "a sense of", "it's not just", "it was not just", "more than just",
        "sent shivers", "shiver down", "eyes sparkling", "heart pounding", "the silence stretched", "hung in the air",
        "a reminder that", "whispered promises", "the scent of", "etched", "intricate", "resilience", "unwavering",
        "steadfast", "bustling", "nestled", "vibrant", "beacon of", "echoed through", "every fiber", "ministrations",
        "a flicker of", "for what felt like", "time seemed to", "little did", "the realization hit",
        "mind racing", "jaw clenched", "throat tightened", "a pang of", "electric"]


def _ngrams(toks, n):
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def cross_chapter_reuse(texts, n=8):
    """Mean share of each chapter's n-grams (chapter 2 on) that already appeared in an earlier chapter."""
    seen, shares = set(), []
    for i, t in enumerate(texts):
        toks = [w.lower() for w in words(t)]
        grams = _ngrams(toks, n)
        if i > 0 and grams:
            shares.append(len(grams & seen) / len(grams))
        seen |= grams
    return statistics.mean(shares) if shares else 0.0


_SLOP_RE = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in sorted(SLOP, key=len, reverse=True)) + r")\b")


def slop_per_10k(text):
    t, n = normalize(text), max(1, len(words(text)))
    return 10000 * len(_SLOP_RE.findall(t)) / n


def dashes_per_1k(text):
    n = max(1, len(words(text)))
    return 1000 * (text.count("—") + len(re.findall(r"\s–\s", text))) / n


def _mtld_pass(toks, threshold=0.72):
    factors, types, count = 0.0, set(), 0
    for w in toks:
        count += 1
        types.add(w)
        if len(types) / count <= threshold:
            factors += 1
            types, count = set(), 0
    if count:
        ttr = len(types) / count
        factors += (1 - ttr) / (1 - threshold) if ttr < 1 else 0
    return len(toks) / factors if factors else float(len(toks))


def mtld(text):
    """Measure of textual lexical diversity (higher = more varied vocabulary)."""
    toks = [w.lower() for w in words(text)]
    if len(toks) < 50:
        return 0.0
    return (_mtld_pass(toks) + _mtld_pass(toks[::-1])) / 2


def slope(ys):
    """Least-squares slope of ys against 1..n, divided by their mean (relative change per chapter)."""
    n = len(ys)
    if n < 3 or not statistics.mean(ys):
        return 0.0
    xs = range(1, n + 1)
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return (num / den) / my


def book_metrics(book):
    chs = book.get("chapters", [])
    texts = [c.get("text", "") for c in chs]
    target = book.get("words_target", 1500)
    ws = [len(words(t)) for t in texts]
    total = sum(ws)
    ratios = [w / target for w in ws] if ws else [0]
    heading = [bool(re.match(r"\s*chapter\s+\w+", t, re.I)) for t in texts]
    stops = [c.get("calls", [{}])[0].get("stop", "") for c in chs if c.get("calls")]
    m = [mtld(t) for t in texts]
    calls = [x for c in chs for x in c.get("calls", [])]
    return {
        "chapters": len(chs), "words": total, "words_per_chapter": ws,
        "length_ratio_median": statistics.median(ratios), "within_band": sum(0.85 <= r <= 1.2 for r in ratios) / len(ratios),
        "reuse8": cross_chapter_reuse(texts), "slop_per_10k": slop_per_10k("\n".join(texts)),
        "dashes_per_1k": dashes_per_1k("\n".join(texts)), "mtld": m, "mtld_slope": slope(m),
        "heading_share": sum(heading) / len(heading) if heading else 0, "truncated": sum(s in ("max_tokens", "length") for s in stops),
        "in_tokens": sum(x.get("in", 0) for x in calls), "out_tokens": sum(x.get("out", 0) for x in calls),
        "seconds": sum(x.get("sec", 0) for x in calls),
        "fixes_applied": sum(c.get("fixes_applied", 0) for c in chs),
    }
