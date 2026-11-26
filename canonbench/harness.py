"""The two ways a model writes a book in CanonBench.

longctx: chapter after chapter, the model sees the brief and the whole book so far. This is what most people
         do first, and what long context windows were supposed to make enough.
ledger:  the reference harness. The model sees the brief, a running ledger of facts the book has established,
         a short summary of each chapter, and the previous chapter in full. After each chapter the SAME model
         updates the ledger and checks the new chapter against it; any sentence it flags is replaced by its
         own fix. One extra call per chapter, no other model involved.

Both modes write one chapter per call and save after every chapter, so a stopped run resumes where it left off.
"""
import json
import os
import time

from . import HARNESS_VERSION
from .brief import brief_block, facts_block
from .textutil import clean_chapter, locate, parse_json_object, word_count

MODES = ("longctx", "ledger")

WRITER_SYSTEM = ("You are an experienced author writing a commissioned book one chapter at a time. Follow the brief, "
                 "the facts and the chapter plan. Reply with the chapter only: first the heading line "
                 "'Chapter N: Title', then the prose. No notes, no commentary, no summary, no markdown.")

KEEPER_SYSTEM = ("You are the continuity editor of a book in progress. You keep its fact ledger and catch "
                 "contradictions before they reach the reader. Reply with one JSON object and nothing else.")

MAX_LEDGER_LINES = 220


def instruction(b, k, words):
    c = b["chapters"][k - 1]
    lo, hi = int(words * 0.85), int(words * 1.2)
    so_far = " and with the book so far" if k > 1 else ""
    return (f"NOW WRITE\nWrite chapter {k}: {c['title']}. In this chapter: {c['beat']}\n"
            f"Length: about {words} words (between {lo} and {hi}). Keep every detail consistent with the facts{so_far}. "
            f"Write only this chapter; do not go beyond its plan.")


def longctx_prompt(b, chapters, k, words):
    so_far = "\n\n".join(ch["text"] for ch in chapters) if chapters else "(nothing yet: this is the first chapter)"
    return f"{brief_block(b)}\n\nTHE BOOK SO FAR\n{so_far}\n\n{instruction(b, k, words)}"


def ledger_prompt(b, chapters, ledger, summaries, k, words):
    led = "\n".join(f"- (ch {x['ch']}) {x['fact']}" for x in ledger) or "(empty: this is the first chapter)"
    summ = "\n".join(f"Chapter {i + 1}: {s}" for i, s in enumerate(summaries)) or "(nothing yet)"
    prev = chapters[-1]["text"] if chapters else "(none: this is the first chapter)"
    return (f"{brief_block(b)}\n\nCONTINUITY LEDGER (facts that earlier chapters established; never contradict them)\n"
            f"{led}\n\nTHE STORY SO FAR (one line per chapter)\n{summ}\n\nTHE PREVIOUS CHAPTER IN FULL\n{prev}\n\n"
            f"{instruction(b, k, words)}")


def keeper_prompt(b, ledger, k, text):
    led = "\n".join(f"- (ch {x['ch']}) {x['fact']}" for x in ledger) or "(empty)"
    return (f"FACTS THAT MUST HOLD (from the person commissioning the book)\n{facts_block(b)}\n\n"
            f"LEDGER (facts established in earlier chapters)\n{led}\n\n"
            f"NEW CHAPTER {k}: {b['chapters'][k - 1]['title']}\n<<<\n{text}\n>>>\n\n"
            "Reply with one JSON object with three keys:\n"
            '1. "summary": what happens in the new chapter, in at most 60 words.\n'
            '2. "issues": every sentence in the new chapter that contradicts the facts or the ledger. For each: '
            '{"quote": words copied exactly from the new chapter (one sentence or less), "fix": the corrected wording, '
            'about the same length, that removes the contradiction}. Use [] when there are none. A change the story '
            "explains, a memory of the past, or a character's lie shown as a lie is not a contradiction.\n"
            '3. "new_facts": up to 15 short, concrete facts the new chapter establishes that later chapters must respect '
            "(names and spellings, ages, dates, appearances, relationships, places, numbers, objects, deaths, who knows "
            "what). Leave out anything you listed in issues.")


def _atomic_write(path, obj):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _call(provider, system, user, max_tokens, temperature, tries=3, log=None):
    last = None
    for attempt in range(tries):
        try:
            return provider.complete(system, user, max_tokens=max_tokens, temperature=temperature)
        except Exception as e:  # network or throttling that the provider did not absorb
            last = e
            if getattr(e, "fatal", False):
                raise
            if log:
                log(f"retry {attempt + 1} after error: {str(e)[:160]}")
            time.sleep(10 * (attempt + 1))
    raise last


def apply_fixes(text, issues):
    """Replace each flagged quote that really occurs in the chapter by its fix. Returns (text, applied)."""
    applied = 0
    for it in issues or []:
        if not isinstance(it, dict):
            continue
        q, fix = str(it.get("quote") or ""), str(it.get("fix") or "")
        if len(q) < 8 or not fix or fix.strip() == q.strip():
            continue
        span = locate(q, text)
        if span:
            text = text[:span[0]] + fix + text[span[1]:]
            applied += 1
    return text, applied


def write_book(provider, b, mode, out_path, words=1500, max_tokens=None, temperature=None, log=print,
               n_chapters=None):
    """Write (or resume) one book. Saves after every chapter. Returns the book record."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    max_tokens = max_tokens or getattr(provider, "max_tokens", 8000)
    temperature = temperature if temperature is not None else getattr(provider, "temperature", 0.7)  # None = model default
    n = n_chapters or len(b["chapters"])
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as f:
            book = json.load(f)
    else:
        book = {"brief": b["id"], "model": provider.name, "mode": mode, "words_target": words, "n_chapters": n,
                "harness_version": HARNESS_VERSION, "temperature": temperature, "max_tokens": max_tokens,
                "chapters": [], "ledger": [], "summaries": [], "done": False, "started": time.time()}
    if book.get("done"):
        return book
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    for k in range(len(book["chapters"]) + 1, n + 1):
        calls = []
        if mode == "longctx":
            user = longctx_prompt(b, book["chapters"], k, words)
        else:
            user = ledger_prompt(b, book["chapters"], book["ledger"], book["summaries"], k, words)
        best = None
        for attempt in range(2):  # one retry when a model returns almost nothing
            c = _call(provider, WRITER_SYSTEM, user, max_tokens, temperature, log=log)
            calls.append({"role": "write", "in": c.input_tokens, "out": c.output_tokens, "sec": round(c.seconds, 1),
                          "stop": c.stop_reason})
            text = clean_chapter(c.text)
            if best is None or word_count(text) > word_count(best):
                best = text
            if word_count(text) >= 0.3 * words:
                break
            log(f"{provider.name} {mode} {b['id']} ch{k}: short reply ({word_count(text)} words), retrying once")
        text, rec = best, {"n": k}
        if mode == "ledger":
            kc = _call(provider, KEEPER_SYSTEM, keeper_prompt(b, book["ledger"], k, text),
                       max(4000, max_tokens // 2), getattr(provider, "low_temperature", 0.0), log=log)
            calls.append({"role": "keep", "in": kc.input_tokens, "out": kc.output_tokens, "sec": round(kc.seconds, 1),
                          "stop": kc.stop_reason})
            kept = parse_json_object(kc.text) or {}
            issues = kept.get("issues") if isinstance(kept.get("issues"), list) else []
            text, applied = apply_fixes(text, issues)
            facts = [str(x) for x in (kept.get("new_facts") or []) if isinstance(x, (str, int, float))][:15]
            book["ledger"] = (book["ledger"] + [{"ch": k, "fact": f[:300]} for f in facts])[-MAX_LEDGER_LINES:]
            book["summaries"].append(str(kept.get("summary") or "")[:600] or f"(chapter {k})")
            rec.update(keeper_ok=bool(kept), issues_flagged=len(issues), fixes_applied=applied)
        rec.update(text=text, words=word_count(text), calls=calls)
        book["chapters"].append(rec)
        _atomic_write(out_path, book)
        log(f"{provider.name} {mode} {b['id']} ch{k}/{n}: {rec['words']} words")
    book["done"], book["finished"] = True, time.time()
    _atomic_write(out_path, book)
    return book
