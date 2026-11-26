"""Hermetic tests: no network, no keys. Run with: python3 -m unittest discover -s tests"""
import json
import os
import tempfile
import unittest

from canonbench.brief import all_briefs, facts_for, load_brief
from canonbench.harness import apply_fixes, write_book
from canonbench.judge import judge_book
from canonbench.metrics import book_metrics, cross_chapter_reuse, mtld
from canonbench.providers import MockProvider
from canonbench.textutil import find_quote, locate, parse_json_object


class Briefs(unittest.TestCase):
    def test_all_briefs_valid(self):
        bs = all_briefs()
        self.assertGreaterEqual(len(bs), 6)
        for b in bs:
            self.assertEqual(len(b["chapters"]), 12, b["id"])
            self.assertGreaterEqual(len(b["facts"]), 10, b["id"])

    def test_fact_ranges(self):
        b = load_brief("novel-salt-house")
        ids3 = {f["id"] for f in facts_for(b, 3)}
        ids10 = {f["id"] for f in facts_for(b, 10)}
        self.assertNotIn("F04", ids3)      # Yann is alive until the storm
        self.assertIn("F04", ids10)
        self.assertIn("F09", ids3)         # Anne does not know about the debts...
        self.assertNotIn("F09", ids10)     # ...until chapter 9


class Text(unittest.TestCase):
    def test_find_quote(self):
        t = "Odile hid her right hand — the burned one — in her apron.\nShe said nothing."
        self.assertTrue(find_quote("odile hid her right hand - the burned one", t))
        self.assertTrue(find_quote("“Odile hid her right hand”", t))
        self.assertTrue(find_quote("Odile hid her right hand … in her apron", t))
        self.assertFalse(find_quote("Odile hid her left hand", t))
        self.assertFalse(find_quote("short", t))

    def test_locate_and_fix(self):
        t = "He drove home.  Yann came in from the harbour, shaking the rain off his coat. Then night."
        self.assertIsNotNone(locate("Yann came in from the harbour, shaking the rain", t))
        new, n = apply_fixes(t, [{"quote": "Yann came in from the harbour, shaking the rain off his coat.",
                                  "fix": "Odile came in from the harbour, shaking the rain off her coat."}])
        self.assertEqual(n, 1)
        self.assertIn("Odile came in", new)

    def test_parse_json(self):
        self.assertEqual(parse_json_object('<think>x</think>```json\n{"a": [1,2,],}\n```'), {"a": [1, 2]})
        self.assertEqual(parse_json_object('Sure! {"a": "}"} trailing'), {"a": "}"})
        self.assertIsNone(parse_json_object("no json here"))


class Pipeline(unittest.TestCase):
    def test_write_and_judge_both_modes(self):
        b = load_brief("memoir-baker")
        with tempfile.TemporaryDirectory() as d:
            for mode in ("longctx", "ledger"):
                p = MockProvider(words_per_chapter=240)
                path = os.path.join(d, f"{mode}.json")
                book = write_book(p, b, mode, path, words=300, log=lambda *_: None, n_chapters=4)
                self.assertTrue(book["done"])
                self.assertEqual(len(book["chapters"]), 4)
                if mode == "ledger":
                    self.assertTrue(book["ledger"])
                    self.assertEqual(len(book["summaries"]), 4)
                # resume is a no-op on a finished book
                again = write_book(p, b, mode, path, words=300, log=lambda *_: None, n_chapters=4)
                self.assertEqual(json.dumps(again["chapters"]), json.dumps(book["chapters"]))
                jp = os.path.join(d, f"{mode}.judge.json")
                j = judge_book(MockProvider(), b, book, jp, log=lambda *_: None)
                self.assertTrue(j["done"])
                counted = [c for ch in j["chapters"] for c in ch["contradictions"] if c["counted"]]
                rejected = [c for ch in j["chapters"] for c in ch["contradictions"] if not c["in_text"]]
                self.assertEqual(len(counted), 1)         # the chapter-3 red clock
                self.assertEqual(len(rejected), 4)        # invented quotes never count
                m = book_metrics(book)
                self.assertEqual(m["chapters"], 4)
                self.assertGreater(m["reuse8"], 0.5)      # the mock repeats itself


class Metrics(unittest.TestCase):
    def test_reuse_and_mtld(self):
        self.assertEqual(cross_chapter_reuse(["a b c d e f g h i", "z y x w v u t s r"]), 0.0)
        self.assertGreater(mtld(" ".join(f"w{i}" for i in range(200))), mtld(" ".join(["the cat"] * 100)))


if __name__ == "__main__":
    unittest.main()
