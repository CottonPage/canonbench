# Add a model

```bash
git clone <this repo> && cd canonbench          # Python 3.10+, no dependencies
export OPENAI_API_KEY=...                        # or any OpenAI-compatible key

# 1. write the six books both ways (about 220,000 words; check your provider's price first)
python -m canonbench write --provider openai --model gpt-6.2-sol --out results/mine \
  --price-in 2.5 --price-out 10

# 2. judge them with two judges from two different labs
python -m canonbench judge --provider anthropic --model claude-sonnet-5-5 --name "Claude Sonnet 5.5" --no-temperature --out results/mine
python -m canonbench judge --provider openai --base-url https://api.deepseek.com/v1 --model deepseek-chat \
  --api-key-env DEEPSEEK_API_KEY --name "DeepSeek V3.2" --out results/mine

# 3. scores, tables and charts
python -m canonbench report --out results/mine
```

Any OpenAI-compatible endpoint works with `--base-url`: OpenRouter, Together, Fireworks, a local vLLM, Ollama or
LM Studio server. `--provider bedrock` uses boto3 and your AWS credentials. Every step saves after each chapter, so a
stopped run resumes where it left off.

To be comparable with the published table, keep the defaults (1,500 words a chapter, the model's default sampling)
and the same two judges. Then open a pull request that adds your `results/<name>/` folder: books, judgments and
`run.json`. We rerun the report and add the model to the table with a note saying who ran it.

To use your own model class, subclass `canonbench.providers.Provider` and implement `complete(system, user,
max_tokens, temperature)`, returning a `Completion`.
