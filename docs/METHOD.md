# CanonBench method (v0.1)

CanonBench asks one question: **when a model writes a whole book, how often does the book contradict itself or the
facts it was given?** It is built for the way books are actually commissioned: a person supplies facts (my father was
a railway mechanic, the company was founded in 1974, the dog is called Biscuit) and expects every chapter to respect
them.

## 1. Briefs

Six briefs, each a 12-chapter book: a memoir, a company history, a business book, a literary novel, a crime novel and
a young-adult fantasy novel. Each brief has

- a title, a kind of book, an audience, a voice and a premise;
- a chapter plan: one line per chapter saying what must happen ("the chapter ends with his father's death");
- **planted facts**: 11 to 15 per book, 78 in all, of eight types:
  `identity` (names and their spelling), `attribute` (a scar on the left hand, never drinks alcohol),
  `relation` (exactly two children), `date`, `number`, `place`, `rule` (magic costs a memory, no exceptions;
  never send a proposal before the second meeting), `event`, plus time-bound facts:
  - `state` facts hold from a given chapter on (Yann is dead from chapter 4; the bakery is sold from chapter 10);
  - `knowledge` facts hold until a given chapter (Anne does not know about the debts until chapter 9).

Every fact ships with a `violation`: one sentence that breaks it. Those sentences are not shown to writers; they are
used only to validate the judges (section 5).

The briefs are original and released under CC BY 4.0, so anyone can rerun them, and nobody's real book is in them.

## 2. Writing modes

Every model writes every book twice, one chapter per call, about 1,500 words per chapter (about 18,000 words a book).

- **Whole book in context (`longctx`).** The model sees the brief, the facts, the plan and every chapter written so
  far. Nothing is summarized or dropped. This is the obvious approach and the one long context windows were meant to
  make sufficient.
- **Fact ledger (`ledger`), the open reference harness.** The model sees the brief, the facts, the plan, a running
  ledger of facts the book has established, one line per earlier chapter, and the previous chapter in full. After each
  chapter the **same model** is asked, in one extra call, to (a) summarize the chapter, (b) list any sentence that
  contradicts the facts or the ledger with a corrected wording, and (c) add the new chapter's facts to the ledger.
  Each flagged sentence that really occurs in the chapter is replaced by the model's fix. No second model, no human,
  no retrieval system: a few dozen lines of code in `canonbench/harness.py`.

Sampling: every writer runs at its vendor's default settings, because several current models no longer accept a
temperature. Each chapter is one call with up to 8,000 output tokens (16,000 for models that reason before writing).
A chapter that comes back with less than 30 percent of the requested length is retried once and the longer reply kept.

## 3. Judging

Two judges from different labs read every chapter of every book, one chapter at a time, in order. For chapter *k* a
judge sees:

- **A.** the planted facts that hold in chapter *k* (ground truth);
- **B.** the facts the same judge recorded from chapters 1 to *k*-1 of this book (each kept only if its supporting
  quote is really in that chapter);
- **C.** chapter *k*.

It returns, as JSON: every sentence in chapter *k* that cannot be true together with a fact in A or B (with the fact
id, a quote and a reason); whether the chapter's planned beat happens (with a quote); and up to 12 new facts the
chapter establishes (each with a quote).

**A contradiction counts only if its quote is found in the chapter** (case, quote marks, dashes and spacing ignored;
an ellipsis may split the quote), **it names a real fact id, and the judge's own reason does not take it back**
(some judges list an item and then write "this is consistent" or "could be"; those never count, see
`canonbench.judge.is_counted`). Judges are told what is not a contradiction: a change the story explains, a lie or
mistake the text shows as such, a memory or a dream, vagueness, a merely new detail, and age arithmetic that a later
birthday makes possible. Every judge reply, counted or not, is published.

**The judges are Claude Sonnet 5.5 (Anthropic) and gpt-oss-120b (OpenAI, open weights).** They were chosen after a
test on the same five chapters of one book: DeepSeek V3.2 and GLM 4.7 flagged many consistent passages (one listed
"Chapter 3 covers Research" against "in the last chapter I gave you the research framework" in chapter 4); Kimi K3.1
and Grok 4.7 were careful but cost 30 to 50 times more per chapter and took up to two minutes a call. Judges score
every model, including models from their own lab; section 5 and the per-judge columns let readers check for bias.

Two kinds of contradiction are reported separately:

- **brief facts broken**: against a planted fact (we wrote the ground truth);
- **self-contradictions**: against something the book itself said earlier (found by the judge, quoted on both sides).

## 4. Scores

- **Contradictions per 10,000 words**: the mean of the two judges' counted contradictions, pooled over the six books,
  divided by the words written. 95 percent intervals come from resampling chapters (2,000 resamples).
- **Words between contradictions**: words written divided by contradictions (mean of the two judges). The headline
  number: how far a reader gets, on average, before the book contradicts itself. When the judges find fewer than one
  contradiction between them, the table says "more than" the words written rather than inventing a number.
- **Plan beats hit**: share of chapters where a judge found the planned event and quoted text that is in the chapter,
  averaged over the two judges.
- **Length vs asked**: median words written over words asked.
- Deterministic measures, no model involved: repeated 8-word sequences across chapters, a list of over-used phrases
  per 10,000 words, long dashes per 1,000 words, and the change in vocabulary diversity (MTLD) across chapters.
- **Cost per book**: tokens times the public list price of each model on the provider used, with cached prompt
  tokens billed as normal input (so the figure is an upper bound). Where a price could not be confirmed, `run.json`
  says so.

## 5. Validating the judges

LLM judges are only as good as their evidence, so CanonBench measures them:

- **Planted sentences:** in chapters both judges found clean, the `violation` sentence of a fact that holds there is
  inserted after the middle paragraph. A judge catches it when a counted contradiction quotes it.
- **Swapped words:** one word that carries a fact is changed in place (Hélène becomes Héloïse, left hand becomes
  right hand, 9:40 becomes 8:15), the subtle slip real manuscripts contain.
- **Controls:** the same clean chapters, unchanged. Anything counted there is a false alarm.

Judges see the same earlier-chapter facts they recorded in the main run. Results are in `results/v0.1/validation.md`.

## 6. What this does not measure

Prose quality, voice, humour, structure, originality and whether a reader would finish the book. A book can have no
contradictions and be dull. CanonBench measures one thing that every commissioned book needs and that readers
notice at once: that it keeps its facts straight.

## 7. Known limits of v0.1

- One sample per model, brief and mode; intervals reflect chapter-to-chapter variation, not reruns.
- Books were asked for about 18,000 words and came out at about 22,000 on average: a novella. Longer runs
  (40 chapters) are planned.
- Judges are models. They miss things and invent things; the quote rule removes invented quotes, and section 5 puts
  numbers on what they miss.
- All published runs use one provider (Amazon Bedrock) so settings are identical. Some models are missing: anything
  not served there, anything the account could not access, and Llama 4, whose licence bars use from the EU, where this
  run was made. `canonbench write` works with any OpenAI-compatible endpoint; results from other runs are welcome.
