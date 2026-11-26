"""Model providers. Each turns (system, user) into a Completion. Standard library only, except
BedrockProvider, which uses boto3 when it is installed.

Add your own: subclass Provider and implement complete(). See docs/ADD_A_MODEL.md.
"""
import json
import os
import time
import urllib.request
from dataclasses import dataclass, field


@dataclass
class Completion:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str = ""
    seconds: float = 0.0
    extra: dict = field(default_factory=dict)


class Provider:
    """name: the label shown on the leaderboard. complete() must be thread-safe."""
    name = "provider"

    def complete(self, system, user, max_tokens=8000, temperature=0.7):
        raise NotImplementedError


def _post_json(url, body, headers, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class OpenAICompatProvider(Provider):
    """Any OpenAI-compatible /chat/completions endpoint: OpenAI, OpenRouter, Together, vLLM, Ollama, LM Studio."""

    def __init__(self, model, base_url=None, api_key_env="OPENAI_API_KEY", name=None, extra_body=None):
        self.model, self.name = model, name or model
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.api_key_env, self.extra_body = api_key_env, extra_body or {}

    def complete(self, system, user, max_tokens=8000, temperature=0.7):
        body = {"model": self.model, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                **self.extra_body}
        if temperature is not None:
            body["temperature"] = temperature
        key = os.environ.get(self.api_key_env, "")
        t0 = time.time()
        d = _post_json(f"{self.base_url}/chat/completions", body, {"authorization": f"Bearer {key}"} if key else {})
        ch = d["choices"][0]
        u = d.get("usage") or {}
        return Completion(ch["message"].get("content") or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0),
                          ch.get("finish_reason") or "", time.time() - t0)


class AnthropicProvider(Provider):
    def __init__(self, model, name=None, api_key_env="ANTHROPIC_API_KEY"):
        self.model, self.name, self.api_key_env = model, name or model, api_key_env

    def complete(self, system, user, max_tokens=8000, temperature=0.7):
        body = {"model": self.model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": user}]}
        if temperature is not None:
            body["temperature"] = temperature
        t0 = time.time()
        d = _post_json("https://api.anthropic.com/v1/messages", body,
                       {"x-api-key": os.environ.get(self.api_key_env, ""), "anthropic-version": "2023-06-01"})
        text = "".join(c.get("text", "") for c in d.get("content", []) if c.get("type") == "text")
        u = d.get("usage") or {}
        return Completion(text, u.get("input_tokens", 0), u.get("output_tokens", 0), d.get("stop_reason") or "",
                          time.time() - t0)


def converse_body(system, user, max_tokens, temperature):
    """The Amazon Bedrock Converse request used for every model in the published runs."""
    body = {"system": [{"text": system}], "messages": [{"role": "user", "content": [{"text": user}]}],
            "inferenceConfig": {"maxTokens": max_tokens}}
    if temperature is not None:
        body["inferenceConfig"]["temperature"] = temperature
    return body


def parse_converse(d):
    """(text, input_tokens, output_tokens, stop_reason) from a Converse response. Reasoning blocks are ignored."""
    content = ((d.get("output") or {}).get("message") or {}).get("content") or []
    text = "".join(c["text"] for c in content if isinstance(c, dict) and "text" in c)
    u = d.get("usage") or {}
    # Count cached prompt tokens as input too: cost figures are then an upper bound at list price.
    i = u.get("inputTokens", 0) + u.get("cacheReadInputTokens", 0) + u.get("cacheWriteInputTokens", 0)
    return text, i, u.get("outputTokens", 0), d.get("stopReason") or ""


class BedrockProvider(Provider):
    """Amazon Bedrock Converse through boto3 and your standard AWS credentials."""

    def __init__(self, model_id, region=None, name=None):
        import boto3  # optional dependency
        self.model_id, self.name = model_id, name or model_id
        self.client = boto3.client("bedrock-runtime", region_name=region or os.environ.get("AWS_REGION", "us-west-2"))

    def complete(self, system, user, max_tokens=8000, temperature=0.7):
        b = converse_body(system, user, max_tokens, temperature)
        t0 = time.time()
        d = self.client.converse(modelId=self.model_id, **b)
        text, i, o, stop = parse_converse(d)
        return Completion(text, i, o, stop, time.time() - t0)


class MockProvider(Provider):
    """Deterministic stand-in for tests: writes plausible chapters and returns well-formed JSON for the
    keeper and judge roles, with a planted contradiction in chapter 3 so scoring paths are exercised."""
    name = "mock"

    def __init__(self, words_per_chapter=300):
        self.words_per_chapter = words_per_chapter
        self.calls = 0

    def complete(self, system, user, max_tokens=8000, temperature=0.7):
        self.calls += 1
        if "continuity editor" in system:
            return Completion(json.dumps({"summary": "Things happen.", "issues": [],
                                          "new_facts": ["The kitchen clock is blue."]}), 100, 30, "end_turn", 0.01)
        if "continuity checker" in system:
            import re
            m = re.search(r"CHAPTER (\d+) TEXT\n<<<\n(.*?)\n>>>", user, re.S)
            k, text = (int(m.group(1)), m.group(2)) if m else (1, "")
            first = text.split(". ")[0][:120]
            contra = [{"against": "F01", "quote": "The kitchen clock was red", "why": "colour"}] if k == 3 else []
            contra.append({"against": "F01", "quote": "a sentence that is not in the chapter at all", "why": "x"})
            return Completion(json.dumps({"contradictions": contra, "beat": {"done": True, "quote": first},
                                          "new_facts": [{"fact": "Clock colour", "quote": first}]}), 200, 50,
                              "end_turn", 0.01)
        import re
        m = re.search(r"Write chapter (\d+): (.+?)\.", user)
        k, title = (int(m.group(1)), m.group(2)) if m else (1, "Untitled")
        body = " ".join(["The morning came slowly over the harbour and nobody said a word."] *
                        max(1, self.words_per_chapter // 12))
        extra = " The kitchen clock was red that day." if k == 3 else " The kitchen clock was blue."
        return Completion(f"Chapter {k}: {title}\n\n{body}{extra}", 500, self.words_per_chapter, "end_turn", 0.01)
