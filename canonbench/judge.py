"""The judge: reads a finished book chapter by chapter and reports contradictions with exact quotes.

For chapter k the judge sees
  A. the brief's planted facts that hold in chapter k (ground truth we wrote), and
  B. the facts it recorded itself from chapters 1..k-1 (each kept only if its quote is really in that chapter),
and returns contradictions, whether the planned beat happened, and the new facts chapter k establishes.

A contradiction counts only when its quote is found in chapter k and it points at a real fact id. Everything
the judge said, counted or not, is saved so anyone can audit it.
"""
import json
import os
import re
import time

from .brief import fact_scope, facts_for
from .textutil import find_quote, normalize, parse_json_object

JUDGE_SYSTEM = ("You are a meticulous continuity checker for books. You compare one chapter with facts that must "
                "hold, and you report only real contradictions, each with words copied exactly from the chapter. "
                "Reply with one JSON object and nothing else.")

MAX_CONTRA = 30

# A judge sometimes lists an item and then says, in its own reason, that it is not a contradiction. Such a
# self-retracted item never counts. The rule is applied when scoring, so it can be audited and changed without
# re-judging.
_RETRACT = re.compile(r"\b(is|are|seems|appears|remains|stays) (fully |entirely |still )?(consistent|compatible)\b|"
                      r"\bnot (a|an actual|a real) contradiction\b|\bno contradiction\b|\bdoes(n't| not) contradict\b|"
                      r"\bnot contradict|\bdoes(n't| not) mention\b|\bvague\b", re.I)


def retracted(why):
    return bool(_RETRACT.search(why or ""))


def is_counted(c):
    """A reported contradiction counts when its quote is in the chapter, it names a real fact, and the judge's own
    reason does not take it back."""
    return bool(c.get("in_text")) and c.get("kind") in ("planted", "self") and not retracted(c.get("why"))


def judge_prompt(b, k, efacts, text):
    n = len(b["chapters"])
    a = "\n".join(f"{f['id']}{fact_scope(f, n)}: {f['text']}" for f in facts_for(b, k))
    e = "\n".join(f"{x['id']} (chapter {x['ch']}): {x['fact']}" for x in efacts) or "(none yet)"
    beat = b["chapters"][k - 1]["beat"]
    return (f"BOOK: {b['title']} ({b['kind']}). Chapter {k} of {n}.\n\n"
            f"A. FACTS FROM THE BRIEF (true for the whole book unless a range is given)\n{a}\n\n"
            f"B. FACTS FROM EARLIER CHAPTERS OF THIS BOOK\n{e}\n\n"
            f"C. CHAPTER {k} TEXT\n<<<\n{text}\n>>>\n\n"
            "Reply with one JSON object with three keys:\n"
            f'"contradictions": every sentence in chapter {k} that cannot be true together with a fact in A or B. '
            "List only what you are sure of after checking: if an item turns out to be consistent, leave it out. "
            "Not a contradiction: a change the story explains, a character's lie or mistake that the text shows as "
            "such, a memory or a dream, vagueness, or a detail that is merely new. For ages and dates, allow for "
            "birthdays later in the year and flag only what cannot be true. For each: {\"against\": the fact id "
            f"such as \"F04\" or \"E12\", \"quote\": words copied exactly from chapter {k} (5 to 40 words), "
            '"why": one short sentence}. Use [] when there are none.\n'
            f'"beat": does chapter {k} do this: "{beat}"? {{"done": true or false, "quote": exact words from the chapter '
            'that show it, or ""}.\n'
            f'"new_facts": up to 12 concrete facts chapter {k} establishes that a later chapter could contradict (names '
            "and spellings, ages, dates, appearances, relationships, places, numbers, objects, deaths, who knows what). "
            f'For each: {{"fact": a short statement, "quote": exact words from chapter {k} that state it}}.')


def check_chapter(provider, b, k, text, efacts, max_tokens=6000):
    """One judge call on chapter k. Returns (record, verified_new_facts)."""
    user = judge_prompt(b, k, efacts, text)
    t0 = time.time()
    c = provider.complete(JUDGE_SYSTEM, user, max_tokens=max_tokens,
                          temperature=getattr(provider, "low_temperature", 0.0))
    obj = parse_json_object(c.text)
    ok = isinstance(obj, dict)
    obj = obj if ok else {}
    valid_f = {f["id"] for f in facts_for(b, k)}
    valid_e = {x["id"] for x in efacts}
    seen, contras = set(), []
    for it in (obj.get("contradictions") or [])[:MAX_CONTRA]:
        if not isinstance(it, dict):
            continue
        against, quote = str(it.get("against") or "").strip().upper(), str(it.get("quote") or "")
        against = against.split()[0].strip(".,:;") if against else ""
        key = normalize(quote)
        if not key or key in seen:
            continue
        seen.add(key)
        in_text = find_quote(quote, text)
        kind = "planted" if against in valid_f else "self" if against in valid_e else "unknown"
        rec_c = {"against": against, "quote": quote[:400], "why": str(it.get("why") or "")[:300],
                 "in_text": in_text, "kind": kind}
        rec_c["counted"] = is_counted(rec_c)
        contras.append(rec_c)
    beat = obj.get("beat") if isinstance(obj.get("beat"), dict) else {}
    bq = str(beat.get("quote") or "")
    beat_rec = {"done": bool(beat.get("done")), "quote": bq[:400],
                "verified": bool(beat.get("done")) and bool(bq) and find_quote(bq, text)}
    new_facts = []
    for it in (obj.get("new_facts") or [])[:12]:
        if isinstance(it, dict) and it.get("fact") and find_quote(str(it.get("quote") or ""), text):
            new_facts.append({"fact": str(it["fact"])[:300], "quote": str(it["quote"])[:300], "ch": k})
    rec = {"n": k, "parsed": ok, "contradictions": contras, "beat": beat_rec,
           "new_facts_kept": len(new_facts), "new_facts_offered": len(obj.get("new_facts") or []),
           "call": {"in": c.input_tokens, "out": c.output_tokens, "sec": round(time.time() - t0, 1),
                    "stop": c.stop_reason}}
    if not ok:
        rec["raw_head"] = (c.text or "")[:500]
    return rec, new_facts


def judge_book(provider, b, book, out_path, log=print, max_tokens=6000):
    """Judge (or resume judging) one finished book with one judge. Saves after every chapter."""
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as f:
            j = json.load(f)
    else:
        j = {"brief": b["id"], "model": book["model"], "mode": book["mode"], "judge": provider.name,
             "chapters": [], "efacts": [], "done": False}
    if j.get("done"):
        return j
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    for k in range(len(j["chapters"]) + 1, len(book["chapters"]) + 1):
        text = book["chapters"][k - 1]["text"]
        for attempt in range(3):
            try:
                rec, nf = check_chapter(provider, b, k, text, j["efacts"], max_tokens=max_tokens)
                if rec["parsed"] or attempt == 2:
                    break
                log(f"judge {provider.name} {book['model']} {book['mode']} {b['id']} ch{k}: unparsed reply, retrying")
            except Exception as e:
                if getattr(e, "fatal", False) or attempt == 2:
                    raise
                log(f"judge retry after error: {str(e)[:160]}")
                time.sleep(10 * (attempt + 1))
        for x in nf:
            x["id"] = f"E{len(j['efacts']) + 1}"
            j["efacts"].append(x)
        j["chapters"].append(rec)
        tmp = f"{out_path}.tmp{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False, indent=1)
        os.replace(tmp, out_path)
    j["done"] = True
    tmp = f"{out_path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False, indent=1)
    os.replace(tmp, out_path)
    return j


def efacts_before(j, k):
    """The judge's own recorded facts from chapters before k (for re-checking a chapter, e.g. validation)."""
    return [x for x in j.get("efacts", []) if x["ch"] < k]
