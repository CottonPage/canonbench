"""Text helpers shared by the harness, the judge and the metrics. Standard library only."""
import json
import re
import unicodedata

_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
_QUOTES = str.maketrans({"’": "'", "‘": "'", "‛": "'", "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
                         "—": "-", "–": "-", "‒": "-", "―": "-", " ": " ", " ": " ", " ": " "})


def words(text):
    """Word tokens: letters and digits, with inner apostrophes kept ("don't", "Le Guen's")."""
    return _WORD.findall(text or "")


def word_count(text):
    return len(words(text))


def normalize(s):
    """Lowercase, unify quotes and dashes, drop accents' composition differences, collapse spaces."""
    s = unicodedata.normalize("NFC", s or "").translate(_QUOTES).lower()
    s = s.replace("...", "…")
    return re.sub(r"\s+", " ", s).strip()


def _core(s):
    """normalize() without surrounding punctuation and quote marks."""
    return normalize(s).strip(" \"'.,;:!?()[]-")


def find_quote(quote, text):
    """True when `quote` really occurs in `text` (case, quote marks, dashes and spacing ignored).
    An ellipsis in the quote splits it into parts that must appear in order."""
    q, t = _core(quote), normalize(text)
    if len(q) < 8:
        return False
    if q in t:
        return True
    parts = [p.strip(" \"'.,;:!?-") for p in q.split("…") if p.strip(" \"'.,;:!?-")]
    if len(parts) > 1:
        pos = 0
        for p in parts:
            if len(p) < 4:
                continue
            i = t.find(p, pos)
            if i < 0:
                return False
            pos = i + len(p)
        return True
    # tolerate a dropped or changed punctuation mark inside the quote: compare word sequences
    qw, tw = " ".join(words(q)), " ".join(words(t))
    return len(qw) >= 8 and qw in tw


def locate(quote, text):
    """(start, end) of `quote` in the raw `text`, matching words with flexible spacing and punctuation, or None."""
    toks = words(quote)
    if not toks:
        return None
    pat = r"[\W_]*".join(re.escape(w) for w in toks)
    m = re.search(pat, text, flags=re.IGNORECASE | re.UNICODE)
    if not m:
        # retry with typographic apostrophes unified
        t2 = text.replace("’", "'")
        pat2 = r"[\W_]*".join(re.escape(w.replace("’", "'")) for w in toks)
        m = re.search(pat2, t2, flags=re.IGNORECASE | re.UNICODE)
    return (m.start(), m.end()) if m else None


def overlaps(a, b, min_share=0.5):
    """True when two passages share at least `min_share` of the shorter one's words, in order-free terms."""
    wa, wb = [w.lower() for w in words(a)], [w.lower() for w in words(b)]
    if not wa or not wb:
        return False
    short, long_ = (wa, set(wb)) if len(wa) <= len(wb) else (wb, set(wa))
    return sum(1 for w in short if w in long_) / len(short) >= min_share


def parse_json_object(raw):
    """The first JSON object in a model reply (code fences, prose and trailing commas tolerated), or None."""
    if not raw:
        return None
    s = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s.strip(), flags=re.M)
    start = s.find("{")
    while start >= 0:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(s)):
            ch = s[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    cand = s[start:i + 1]
                    for attempt in (cand, re.sub(r",\s*([}\]])", r"\1", cand)):
                        try:
                            obj = json.loads(attempt)
                            if isinstance(obj, dict):
                                return obj
                        except ValueError:
                            pass
                    break
        start = s.find("{", start + 1)
    return None


def clean_chapter(raw):
    """Strip reasoning tags, code fences and stray markdown emphasis that some models wrap around prose."""
    s = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S)
    s = re.sub(r"^\s*<think>.*", "", s, flags=re.S) if "</think>" not in s and s.lstrip().startswith("<think>") else s
    s = re.sub(r"^```[a-z]*\s*|\s*```\s*$", "", s.strip())
    s = re.sub(r"^\s*#{1,6}\s*", "", s, flags=re.M)          # markdown heading marks
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)                   # bold
    return s.strip()
