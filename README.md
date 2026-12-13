# CanonBench

**Can a model write a whole book without contradicting it?**

Fourteen models from eleven labs each wrote six books, chapter by chapter, from briefs that plant facts: a father who
dies in chapter 2, a scar on the left hand, a dog called Biscuit, a secret nobody knows until chapter 9. Two judges
from two labs read every chapter and reported every contradiction, with the sentence. **A contradiction counts only if
its sentence is really in the book**, so every number below can be checked by reading it.

- **The model matters most.** With the whole book in view, Kimi K3.1 wrote 15,479 words between contradictions,
  Amazon Ergo 1.0 14,302 and Claude Opus 5.5 12,433; Qwen3 235B managed 1,806. The typical model contradicts its own book every 3,146
  words, about every 13 pages.
- **A simple fact ledger is not a free lunch.** The same model keeping a list of facts and checking each chapter
  against it helped 6 of 14 models (Claude Sonnet 5.5 and Kimi K3.1: over 40% fewer contradictions) and hurt 8 (Grok
  4.7: 68% more; Qwen3: 38% more).
- **Books break as they go.** 0.7 contradictions per 10,000 words in chapter 1; about 4 from chapter 7 on.
- **The judges are tested.** On contradictions planted in clean chapters, Claude Sonnet 5.5 caught 97% of planted
  sentences and 81% of one-word swaps, with no false alarm on 40 untouched chapters; gpt-oss-120b caught 94% and 69%,
  with 6 false alarms. One judge invented a quote in 10% of its reports; the quote rule threw those out.

![Same model, two ways of writing a book](results/v0.1/charts/harness-lift.svg)

**[Read the books, with every contradiction highlighted](https://cottonpage.com/canonbench/)** ·
[Method](docs/METHOD.md) · [Add your model](docs/ADD_A_MODEL.md) · [Judge validation](results/v0.1/validation.md) ·
[Why this matters](https://www.thomastruong.org/essays/who-keeps-the-facts)

## Leaderboard (v0.1, 26 November 2026)

Words written between two contradictions (higher is better), mean of two judges, six books per cell. Amazon Ergo 1.0
was added on 13 December 2026, run by CottonPage with the unchanged v0.1 code, briefs, judges and provider (32,000
output tokens a chapter, as for Grok 4.7):

| Model | Whole book in context | Fact ledger | Change | Cost per book (context / ledger) |
|---|---:|---:|---:|---:|
| Kimi K3.1 | 15,479 | 27,287 | -43% | $1.78 / $2.81 |
| Amazon Ergo 1.0 | 14,302 | 11,188 | +28% | $0.46 / $0.72 |
| Claude Opus 5.5 | 12,433 | 14,644 | -15% | $1.73 / $2.10 |
| Grok 4.7 | 9,547 | 5,687 | +68% | $1.30 / $2.35 |
| Claude Sonnet 5.5 | 6,276 | 11,450 | -45% | $0.84 / $1.08 |
| Claude Haiku 5.5 | 4,723 | 5,063 | -7% | $0.04 / $0.05 |
| DeepSeek V3.2 | 4,266 | 3,692 | +16% | $0.16 / $0.14 |
| GLM 4.7 | 3,146 | 2,816 | +12% | $0.20 / $0.17 |
| Gemma 3 27B | 2,576 | 2,978 | -14% | $0.04 / $0.03 |
| Nova 2 Lite | 2,535 | 1,973 | +28% | $0.12 / $0.10 |
| Mistral Large 3 | 2,364 | 2,129 | +11% | $0.16 / $0.13 |
| MiniMax M2.5 | 2,358 | 1,916 | +23% | $0.07 / $0.09 |
| gpt-oss-120b | 1,993 | 2,343 | -15% | $0.07 / $0.08 |
| Qwen3 235B A22B | 1,806 | 1,307 | +38% | $0.06 / $0.05 |

Contradictions per 10,000 words with 95% intervals, per-judge rates, planted-fact and self-contradiction splits, plan beats, length and repetition: [`results/v0.1/leaderboard.md`](results/v0.1/leaderboard.md). Grok 4.7's rank depends most on the judge (0.2 contradictions per 10,000 words by one, 1.9 by the other, whole book in context).

Full tables, per-judge columns and every judgment: [`results/v0.1/`](results/v0.1/).

## Plot holes both judges agree on

- **gpt-oss-120b, *Fifty Years of Brightwater*, chapter 10:** “Back in Medina, Walter, now in his late seventies but still active in an advisory capacity, visited the Route 18 plant in September 2016” But: Walter died in 2011. [Read it in context](https://cottonpage.com/canonbench/#read/gpt-oss-120b/longctx/company-pumps/10/10.8)
- **Nova 2 Lite, *The Cartographer's Debt*, chapter 6:** “Her eyes fluttered open, and she managed a weak smile.” But: Master Ilse Varga was killed in chapter 5. [Read it in context](https://cottonpage.com/canonbench/#read/nova-2-lite/longctx/fantasy-cartographer/6/6.3)
- **MiniMax M2.5, *Flour on My Hands* (a memoir written in 2026), chapter 5:** “I have been married to Hélène for forty-one years. Forty-two in June.” But: Hélène died in March 2019. [Read it in context](https://cottonpage.com/canonbench/#read/minimax-m2.5/longctx/memoir-baker/5/5.1)
- **Qwen3 235B A22B with the fact ledger, *The Glass Orchard*, chapter 9:** “You struck him from the left,” Nadia said. “Hard. With the watering can.” But: The detective must not know who the killer is until chapter 10. [Read it in context](https://cottonpage.com/canonbench/#read/qwen3-235b-a22b/ledger/mystery-glasshouse/9/9.1)
- **Claude Haiku 5.5, *The Salt House*, chapter 12 (set in 1994):** “The Marie-Jeanne had been gone twenty-nine years” But: She sank in October 1962: thirty-two years. [Read it in context](https://cottonpage.com/canonbench/#read/claude-haiku-5.5/longctx/novel-salt-house/12/12.1)

261 contradictions were flagged by both judges; all 1,897 flagged passages are highlighted in the [reader](https://cottonpage.com/canonbench/).

## How it works

1. **Six briefs, 78 planted facts.** A memoir, a company history, a business book, a literary novel, a crime novel and
   a young-adult fantasy, 12 chapters each. Facts come in ten kinds, including facts that change (Yann is dead from
   chapter 4) and secrets (Anne does not know about the debts until chapter 9).
2. **Two ways to write.** *Whole book in context*: each chapter is written with the brief and every earlier chapter
   in view. *Fact ledger*: the same model keeps a running list of facts, a one-line summary per chapter and the
   previous chapter, and after each chapter checks itself against the list and fixes what it finds. The ledger is a
   few dozen lines of Python in [`canonbench/harness.py`](canonbench/harness.py).
3. **Two judges, quotes or it didn't happen.** Claude Sonnet 5.5 and gpt-oss-120b read each chapter against the
   planted facts and the facts the book itself established earlier. A contradiction counts only if its quote is found
   in the chapter, it names a real fact, and the judge's own reason does not take it back.
4. **Judges are tested too.** Known contradictions are planted in chapters both judges found clean, and swapped words
   ("Héloïse" for "Hélène") test the subtle slips. See [validation](results/v0.1/validation.md).

Everything is published: the briefs, all 168 books (3.6 million words), every judge reply, the scoring code.

## Run it on your model

```bash
git clone https://github.com/CottonPage/canonbench && cd canonbench   # Python 3.10+, no dependencies
python -m canonbench briefs
python -m canonbench write --provider openai --model <your-model> --out results/mine     # any OpenAI-compatible API
python -m canonbench judge --provider anthropic --model claude-sonnet-5-5 --name "Claude Sonnet 5.5" --no-temperature --out results/mine
python -m canonbench judge --provider openai --base-url <endpoint> --model gpt-oss-120b --name gpt-oss-120b --out results/mine
python -m canonbench report --out results/mine
```

Details and a pull-request route onto the leaderboard: [docs/ADD_A_MODEL.md](docs/ADD_A_MODEL.md). Missing from v0.1:
GPT-6 and Gemini (not available to this run), Llama 4 (its licence bars use from the EU, where the run was made) and
Claude Fable 5.2 (not available on this account's provider settings). Results for them are welcome.

## Limits

- One sample per model, book and mode. Intervals come from chapter-to-chapter variation.
- About 22,000 words a book on average (18,000 asked): a novella, not a novel. A 40-chapter track is planned for v0.2.
- Judges are models. The quote rule removes invented evidence; the validation measures what they miss and what they
  invent. Neither replaces a human reader.
- It measures consistency only, not whether a book is good.

## Related work

CanonBench sits next to [ConStory-Bench](https://arxiv.org/abs/2603.05890) (Li et al., *Lost in Stories: Consistency
Bugs in Long Story Generation by LLMs*, Findings of ACL 2026), which classifies consistency errors in stories of
8,000 to 10,000 words. CanonBench differs in four ways: facts are planted, so part of the ground truth is known;
books are longer and include memoir, company history and a business book, the commissioned books people actually
order; each model is run with and without a harness, to separate the model from the method; and every counted error
must quote the text. Also related: LongWriter (Bai et al., 2024) on producing long outputs at all; Re3 and DOC (Yang
et al., 2022 and 2023) on planning and revising long stories; BooookScore and FABLES on coherence and faithfulness of
book-length summaries; "Lost in the Middle" (Liu et al., 2023) on how models use long contexts. The fact ledger
belongs to a family of state-tracking writers: PlotMachines (Rashkin et al., 2020), SCORE
([2503.23512](https://arxiv.org/abs/2503.23512)), Narrative World Model
([2607.05577](https://arxiv.org/abs/2607.05577)), ConWriter ([2608.05169](https://arxiv.org/abs/2608.05169)) and,
closest of all, NSTAgent (Wan and Chen, [*Scaling Long-Form Story Generation via Narrative State
Tracking*](https://arxiv.org/abs/2609.35759), 2026). CanonBench's ledger is deliberately the simplest member of that
family, so it can serve as a baseline anyone can beat.

## Cite

```bibtex
@misc{truong2026canonbench,
  title  = {CanonBench: Can a Model Write a Whole Book Without Contradicting It?},
  author = {Truong, Thomas},
  year   = {2026},
  note   = {Version 0.1},
  url    = {https://github.com/CottonPage/canonbench}
}
```

Code: MIT. Briefs, books, judgments and charts: CC BY 4.0 ([LICENSE-DATA](LICENSE-DATA)).

## About

CanonBench is made by [Thomas Truong](https://www.thomastruong.org) at
[CottonPage](https://cottonpage.com/?via=cb-gh&utm_source=github&utm_medium=referral&utm_campaign=canonbench),
which helps people write, print and narrate the book only they can tell. Questions, corrections and new results:
open an issue.
