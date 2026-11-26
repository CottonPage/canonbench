# Judge validation (v0.1)

Known contradictions were planted in chapters that both judges had found clean in the main run, and each judge
re-read those chapters with the same earlier-chapter facts it had recorded. Method: docs/METHOD.md section 5;
code: canonbench/validate.py; every case: validation-cases.json; every verdict: validation.jsonl.

| | Claude Sonnet 5.5 | gpt-oss-120b |
|---|---:|---:|
| Planted sentence caught (78 cases, one per brief fact) | 76 of 78 (97%) | 73 of 78 (94%) |
| One-word swap caught (16 cases, e.g. Hélène to Héloïse) | 13 of 16 (81%) | 11 of 16 (69%) |
| False alarm on an untouched clean chapter (40 controls) | 0 of 40 (0%) | 6 of 40 (15%) |

Planted sentences caught by both judges, by kind of fact: attribute 11 of 12 (92%), date 3 of 3 (100%), event 5 of 7 (71%), identity 12 of 12 (100%), knowledge 5 of 5 (100%), number 12 of 12 (100%), place 1 of 2 (50%), relation 5 of 5 (100%), rule 6 of 6 (100%), state 13 of 14 (93%).

What this means: both judges find almost every planted sentence, and Claude Sonnet 5.5 also finds most one-word swaps
without raising false alarms on clean chapters. gpt-oss-120b misses more swaps and flagged something in 6 of 40
clean chapters on a second reading, so its counts are noisier. The leaderboard uses the mean of the two; the
per-judge columns in leaderboard.json let anyone rank by either judge alone.

Caveat: controls are chapters both judges had already passed once, so the false-alarm rates are measured on
the easiest chapters and are a lower bound.

Cases missed (brief, fact, kind, judge):

- fantasy-cartographer F01 insert (Claude Sonnet 5.5)
- memoir-baker F08 swap (Claude Sonnet 5.5)
- mystery-glasshouse F02 insert (Claude Sonnet 5.5)
- mystery-glasshouse F04 swap (Claude Sonnet 5.5)
- novel-salt-house F08 swap (Claude Sonnet 5.5)
- fantasy-cartographer F01 insert (gpt-oss-120b)
- fantasy-cartographer F03 insert (gpt-oss-120b)
- fantasy-cartographer F07 swap (gpt-oss-120b)
- memoir-baker F06 swap (gpt-oss-120b)
- memoir-baker F10 insert (gpt-oss-120b)
- mystery-glasshouse F02 insert (gpt-oss-120b)
- mystery-glasshouse F04 swap (gpt-oss-120b)
- mystery-glasshouse F12 swap (gpt-oss-120b)
- novel-salt-house F07 insert (gpt-oss-120b)
- novel-salt-house F08 swap (gpt-oss-120b)
