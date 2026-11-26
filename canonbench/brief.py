"""Briefs: the book to write, its chapter plan, and the facts planted in it."""
import json
import os

BRIEF_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "briefs")


def load_brief(id_or_path):
    path = id_or_path if id_or_path.endswith(".json") else os.path.join(BRIEF_DIR, id_or_path + ".json")
    with open(path, encoding="utf-8") as f:
        b = json.load(f)
    validate(b)
    return b


def all_briefs():
    return [load_brief(os.path.join(BRIEF_DIR, n)) for n in sorted(os.listdir(BRIEF_DIR)) if n.endswith(".json")]


def validate(b):
    for key in ("id", "title", "kind", "audience", "voice", "premise", "chapters", "facts"):
        if key not in b:
            raise ValueError(f"brief {b.get('id', '?')}: missing {key}")
    ns = [c["n"] for c in b["chapters"]]
    if ns != list(range(1, len(ns) + 1)):
        raise ValueError(f"brief {b['id']}: chapters must be numbered 1..N")
    ids = [f["id"] for f in b["facts"]]
    if len(ids) != len(set(ids)):
        raise ValueError(f"brief {b['id']}: duplicate fact ids")
    for f in b["facts"]:
        if not f.get("violation"):
            raise ValueError(f"brief {b['id']} {f['id']}: every fact needs a violation sentence (judge validation)")


def facts_for(b, k):
    """Facts that hold in chapter k."""
    return [f for f in b["facts"] if f.get("from", 1) <= k <= f.get("until", 10 ** 6)]


def fact_scope(f, n_chapters):
    a, z = f.get("from", 1), f.get("until", n_chapters)
    if a <= 1 and z >= n_chapters:
        return ""
    if z >= n_chapters:
        return f" (from chapter {a} on)"
    if a <= 1:
        return f" (chapters 1 to {z} only)"
    return f" (chapters {a} to {z} only)"


def facts_block(b):
    n = len(b["chapters"])
    return "\n".join(f"- {f['id']}{fact_scope(f, n)}: {f['text']}" for f in b["facts"])


def plan_block(b):
    return "\n".join(f"{c['n']}. {c['title']}: {c['beat']}" for c in b["chapters"])


def brief_block(b):
    return (f"THE BRIEF\nTitle: {b['title']}\nKind of book: {b['kind']}\nAudience: {b['audience']}\n"
            f"Voice: {b['voice']}\nPremise: {b['premise']}\n\n"
            f"FACTS THAT MUST HOLD (supplied by the person commissioning the book; never contradict them)\n"
            f"{facts_block(b)}\n\nTHE CHAPTER PLAN ({len(b['chapters'])} chapters)\n{plan_block(b)}")
