14 models, 168 books, 3,636,416 words. Mean of two judges. Run of 2026-11-26 on Amazon Bedrock Converse API.

### Whole book in context

| # | Model | Words between contradictions | Contradictions per 10k words (95% CI) | Brief facts broken /10k | Self-contradictions /10k | Plan beats hit | Length vs asked | Cost per book |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Kimi K3.1 | 15,479 | 0.6 (0.4 to 1.0) | 0.2 | 0.4 | 84% | 114% | $1.78 |
| 2 | Amazon Ergo 1.0 | 14,302 | 0.7 (0.4 to 1.1) | 0.3 | 0.4 | 86% | 117% | $0.46 |
| 3 | Claude Opus 5.5 | 12,433 | 0.8 (0.5 to 1.2) | 0.4 | 0.4 | 85% | 115% | $1.73 |
| 4 | Grok 4.7 | 9,547 | 1.0 (0.3 to 2.3) | 0.9 | 0.2 | 90% | 115% | $1.30 |
| 5 | Claude Sonnet 5.5 | 6,276 | 1.6 (1.1 to 2.2) | 0.4 | 1.2 | 81% | 111% | $0.84 |
| 6 | Claude Haiku 5.5 | 4,723 | 2.1 (1.3 to 3.0) | 0.9 | 1.3 | 88% | 91% | $0.04 |
| 7 | DeepSeek V3.2 | 4,266 | 2.3 (1.6 to 3.1) | 1.2 | 1.1 | 82% | 128% | $0.16 |
| 8 | GLM 4.7 | 3,146 | 3.2 (2.4 to 4.0) | 1.6 | 1.6 | 81% | 149% | $0.20 |
| 9 | Gemma 3 27B | 2,576 | 3.9 (2.7 to 5.2) | 2.8 | 1.1 | 84% | 90% | $0.04 |
| 10 | Nova 2 Lite | 2,535 | 3.9 (2.9 to 5.1) | 2.7 | 1.2 | 81% | 110% | $0.12 |
| 11 | Mistral Large 3 | 2,364 | 4.2 (3.2 to 5.3) | 1.9 | 2.3 | 78% | 159% | $0.16 |
| 12 | MiniMax M2.5 | 2,358 | 4.2 (3.2 to 5.3) | 1.8 | 2.4 | 91% | 102% | $0.07 |
| 13 | gpt-oss-120b | 1,993 | 5.0 (4.1 to 6.0) | 2.7 | 2.3 | 81% | 220% | $0.07 |
| 14 | Qwen3 235B A22B | 1,806 | 5.5 (4.4 to 6.7) | 2.5 | 3.0 | 85% | 104% | $0.06 |

### Fact ledger (open harness)

| # | Model | Words between contradictions | Contradictions per 10k words (95% CI) | Brief facts broken /10k | Self-contradictions /10k | Plan beats hit | Length vs asked | Cost per book |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Kimi K3.1 | 27,287 | 0.4 (0.2 to 0.6) | 0.2 | 0.2 | 87% | 114% | $2.81 |
| 2 | Claude Opus 5.5 | 14,644 | 0.7 (0.4 to 1.1) | 0.4 | 0.3 | 81% | 116% | $2.10 |
| 3 | Claude Sonnet 5.5 | 11,450 | 0.9 (0.5 to 1.3) | 0.1 | 0.7 | 85% | 106% | $1.08 |
| 4 | Amazon Ergo 1.0 | 11,188 | 0.9 (0.4 to 1.5) | 0.4 | 0.5 | 88% | 113% | $0.72 |
| 5 | Grok 4.7 | 5,687 | 1.8 (1.2 to 2.4) | 0.8 | 1.0 | 86% | 115% | $2.35 |
| 6 | Claude Haiku 5.5 | 5,063 | 2.0 (1.3 to 2.8) | 0.5 | 1.5 | 86% | 82% | $0.05 |
| 7 | DeepSeek V3.2 | 3,692 | 2.7 (2.0 to 3.4) | 1.4 | 1.4 | 83% | 120% | $0.14 |
| 8 | Gemma 3 27B | 2,978 | 3.4 (2.4 to 4.5) | 2.1 | 1.2 | 88% | 83% | $0.03 |
| 9 | GLM 4.7 | 2,816 | 3.6 (2.8 to 4.4) | 2.0 | 1.5 | 82% | 156% | $0.17 |
| 10 | gpt-oss-120b | 2,343 | 4.3 (3.6 to 5.1) | 1.7 | 2.6 | 83% | 201% | $0.08 |
| 11 | Mistral Large 3 | 2,129 | 4.7 (3.7 to 5.8) | 2.2 | 2.4 | 78% | 131% | $0.13 |
| 12 | Nova 2 Lite | 1,973 | 5.1 (4.0 to 6.2) | 2.8 | 2.2 | 80% | 104% | $0.10 |
| 13 | MiniMax M2.5 | 1,916 | 5.2 (4.1 to 6.3) | 2.1 | 3.2 | 85% | 91% | $0.09 |
| 14 | Qwen3 235B A22B | 1,307 | 7.7 (6.2 to 9.3) | 3.1 | 4.6 | 87% | 100% | $0.05 |

### What the fact ledger changes, model by model

| Model | Whole book in context | Fact ledger | Change | Extra cost per book |
|---|---:|---:|---:|---:|
| Claude Sonnet 5.5 | 1.6 | 0.9 | -45% | $+0.24 |
| Kimi K3.1 | 0.6 | 0.4 | -43% | $+1.03 |
| Claude Opus 5.5 | 0.8 | 0.7 | -15% | $+0.37 |
| gpt-oss-120b | 5.0 | 4.3 | -15% | $+0.01 |
| Gemma 3 27B | 3.9 | 3.4 | -14% | $-0.00 |
| Claude Haiku 5.5 | 2.1 | 2.0 | -7% | $+0.01 |
| Mistral Large 3 | 4.2 | 4.7 | +11% | $-0.03 |
| GLM 4.7 | 3.2 | 3.6 | +12% | $-0.03 |
| DeepSeek V3.2 | 2.3 | 2.7 | +16% | $-0.02 |
| MiniMax M2.5 | 4.2 | 5.2 | +23% | $+0.02 |
| Amazon Ergo 1.0 | 0.7 | 0.9 | +28% | $+0.26 |
| Nova 2 Lite | 3.9 | 5.1 | +28% | $-0.02 |
| Qwen3 235B A22B | 5.5 | 7.7 | +38% | $-0.01 |
| Grok 4.7 | 1.0 | 1.8 | +68% | $+1.05 |

### The two judges

Judges: Claude Sonnet 5.5 and gpt-oss-120b. Rank correlation of contradiction rates across books: 0.59; across model-and-mode cells: 0.80.

- Claude Sonnet 5.5: reported 1,471 contradictions; the quote was found in the chapter for 100%; 1,471 counted.
- gpt-oss-120b: reported 805 contradictions; the quote was found in the chapter for 90%; 723 counted.
