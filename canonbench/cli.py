"""Command line: python -m canonbench <command>.

  briefs                         list the briefs
  write    --provider P --model M [--mode ledger|longctx|both] [--briefs a,b] [--out results/mine]
  judge    --provider P --model M --out results/mine      (run it twice with two judges from different labs)
  report   --out results/mine                             leaderboard.md, leaderboard.json, charts/*.svg
  validate --provider P --model M --out results/mine      plant known contradictions, measure what a judge catches

Providers: openai (any OpenAI-compatible endpoint: --base-url), anthropic, bedrock (boto3), mock.
"""
import argparse
import concurrent.futures as cf
import json
import os
import sys

from .brief import all_briefs
from .harness import MODES, write_book
from .judge import judge_book


def _slug(s):
    return "".join(ch if ch.isalnum() or ch in "-." else "-" for ch in s.lower()).strip("-")


def make_provider(a):
    from . import providers as P
    name = a.name or a.model or a.provider
    if a.provider == "openai":
        p = P.OpenAICompatProvider(a.model, base_url=a.base_url, api_key_env=a.api_key_env or "OPENAI_API_KEY", name=name)
    elif a.provider == "anthropic":
        p = P.AnthropicProvider(a.model, name=name, api_key_env=a.api_key_env or "ANTHROPIC_API_KEY")
    elif a.provider == "bedrock":
        p = P.BedrockProvider(a.model, region=a.region, name=name)
    elif a.provider == "mock":
        p = P.MockProvider()
    else:
        sys.exit(f"unknown provider {a.provider}")
    p.name = name
    p.max_tokens = a.max_tokens
    p.temperature = None if a.temperature is None else a.temperature
    p.low_temperature = None if a.no_temperature else 0.0
    if a.no_temperature:
        p.temperature = None
    return p


def _update_run(out, a, role):
    path = os.path.join(out, "run.json")
    run = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"models": {}, "judges": []}
    label = a.name or a.model or a.provider
    if role == "writer":
        run["models"].setdefault(label, {}).update({"provider": a.provider, "model_id": a.model,
                                                   "price_in_per_mtok": a.price_in, "price_out_per_mtok": a.price_out})
    elif label not in run["judges"]:
        run["judges"].append(label)
    os.makedirs(out, exist_ok=True)
    json.dump(run, open(path, "w", encoding="utf-8"), indent=1)


def cmd_write(a):
    p = make_provider(a)
    modes = list(MODES) if a.mode == "both" else [a.mode]
    briefs = [b for b in all_briefs() if a.briefs in (None, "all") or b["id"] in a.briefs.split(",")]
    _update_run(a.out, a, "writer")
    jobs = [(b, m) for b in briefs for m in modes]

    def one(job):
        b, m = job
        path = os.path.join(a.out, "books", _slug(p.name), m, f"{b['id']}.json")
        write_book(p, b, m, path, words=a.words, log=print)
        return path
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for path in ex.map(one, jobs):
            print("done", path)


def cmd_judge(a):
    p = make_provider(a)
    briefs = {b["id"]: b for b in all_briefs()}
    _update_run(a.out, a, "judge")
    books = []
    for dp, _d, fs in os.walk(os.path.join(a.out, "books")):
        books += [os.path.join(dp, f) for f in fs if f.endswith(".json")]

    def one(path):
        book = json.load(open(path, encoding="utf-8"))
        if not book.get("done"):
            return f"skip unfinished {path}"
        jp = os.path.join(a.out, "judgments", _slug(p.name), _slug(book["model"]), book["mode"], f"{book['brief']}.json")
        judge_book(p, briefs[book["brief"]], book, jp, log=print, max_tokens=a.max_tokens)
        return f"judged {path}"
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for msg in ex.map(one, sorted(books)):
            print(msg)


def cmd_report(a):
    from .report import build
    s = build(a.out)
    print(open(os.path.join(a.out, "leaderboard.md"), encoding="utf-8").read())
    if s["incomplete"]:
        print(f"\n{len(s['incomplete'])} books are not finished or not judged by every judge yet.")


def cmd_validate(a):
    from . import validate as V
    from .score import load
    books, judg, run = load(a.out)
    briefs = {b["id"]: b for b in all_briefs()}
    judges = run.get("judges") or sorted({k[0] for k in judg})
    p = make_provider(a)
    if p.name not in judges:
        sys.exit(f"{p.name} has not judged these books; judges here: {judges}")
    cases_path = os.path.join(a.out, "validation-cases.json")
    if os.path.exists(cases_path):
        cases = json.load(open(cases_path, encoding="utf-8"))
    else:
        cases = V.make_cases(books, judg, briefs, judges)
        json.dump(cases, open(cases_path, "w", encoding="utf-8"), ensure_ascii=False)
    out = os.path.join(a.out, "validation.jsonl")
    V.run(cases, {p.name: p}, judg, briefs, out, workers=a.workers)
    print(json.dumps(V.summarize(out), indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="canonbench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["briefs", "write", "judge", "report", "validate"])
    ap.add_argument("--provider", default="openai", choices=["openai", "anthropic", "bedrock", "mock"])
    ap.add_argument("--model", help="model id as the provider names it")
    ap.add_argument("--name", help="label on the leaderboard (default: the model id)")
    ap.add_argument("--base-url", help="OpenAI-compatible endpoint, e.g. https://openrouter.ai/api/v1")
    ap.add_argument("--api-key-env", help="environment variable that holds the key")
    ap.add_argument("--region", help="AWS region for --provider bedrock")
    ap.add_argument("--mode", default="both", choices=["both", *MODES])
    ap.add_argument("--briefs", help="comma-separated brief ids (default: all)")
    ap.add_argument("--out", default="results/mine")
    ap.add_argument("--words", type=int, default=1500, help="words asked per chapter (published runs: 1500)")
    ap.add_argument("--max-tokens", type=int, default=8000)
    ap.add_argument("--temperature", type=float, default=None, help="default: the model's own default")
    ap.add_argument("--no-temperature", action="store_true", help="for models that reject a temperature setting")
    ap.add_argument("--price-in", type=float, default=0.0, help="$ per million input tokens, for the cost column")
    ap.add_argument("--price-out", type=float, default=0.0, help="$ per million output tokens")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    if a.command == "briefs":
        for b in all_briefs():
            print(f"{b['id']:24s} {b['kind']:26s} {len(b['chapters'])} chapters, {len(b['facts'])} planted facts  {b['title']}")
        return
    if a.command != "report" and not a.model and a.provider != "mock":
        ap.error("--model is required")
    {"write": cmd_write, "judge": cmd_judge, "report": cmd_report, "validate": cmd_validate}[a.command](a)
