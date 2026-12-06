"""Model wrapper: works with an OpenAI key or an Anthropic key, with retries and JSON extraction.

Set ONE of these environment variables:
  OPENAI_API_KEY      -> uses OpenAI (default model gpt-4.1)
  ANTHROPIC_API_KEY   -> uses Anthropic Claude (default model claude-sonnet-5-5)
Optional: FACTORY_MODEL to choose a different model name.
"""
from __future__ import annotations

import json
import os
import re
import time


def provider() -> str:
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "none"


def model_name() -> str:
    if os.environ.get("FACTORY_MODEL"):
        return os.environ["FACTORY_MODEL"]
    return {"openai": "gpt-4.1", "anthropic": "claude-sonnet-5-5"}.get(provider(), "none")


DEFAULT_MODEL = model_name()


class LLMError(RuntimeError):
    pass


def _call(system: str, prompt: str, max_tokens: int) -> str:
    p = provider()
    if p == "openai":
        from openai import OpenAI
        client = OpenAI()
        resp = client.chat.completions.create(
            model=model_name(),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            max_completion_tokens=min(max_tokens, 32000),
        )
        return resp.choices[0].message.content or ""
    if p == "anthropic":
        import anthropic
        client = anthropic.Anthropic()
        msg = client.messages.create(model=model_name(), max_tokens=max_tokens, system=system,
                                     messages=[{"role": "user", "content": prompt}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    raise LLMError("Set OPENAI_API_KEY or ANTHROPIC_API_KEY before running.")


def ask_json(system: str, prompt: str, max_tokens: int = 16000, retries: int = 3):
    last = None
    for attempt in range(retries):
        try:
            return extract_json(_call(system, prompt, max_tokens))
        except LLMError:
            raise
        except Exception as e:  # network, rate limit, bad JSON
            last = e
            time.sleep(4 * (attempt + 1))
    raise LLMError(f"Model call failed after {retries} tries: {last}")


def extract_json(text: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    raw = m.group(1) if m else text
    starts = [i for i in (raw.find("{"), raw.find("[")) if i != -1]
    if not starts:
        raise ValueError("No JSON in model output")
    start = min(starts)
    end = raw.rfind("}" if raw[start] == "{" else "]")
    return json.loads(raw[start:end + 1])
