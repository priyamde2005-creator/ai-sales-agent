"""OpenAI-compatible chat client with a model fallback chain and a circuit breaker."""
import json, re, time
import httpx
from .config import env

_down_until = {}
forced_failure = False   # flipped from the dashboard to demo an outage

def providers():
    out = []
    if env("GROQ_API_KEY"):
        for m in env("GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b").split(","):
            out.append(("https://api.groq.com/openai/v1", env("GROQ_API_KEY"), m.strip()))
    if env("BACKUP_API_KEY") and env("BACKUP_BASE_URL"):
        out.append((env("BACKUP_BASE_URL"), env("BACKUP_API_KEY"), env("BACKUP_MODEL")))
    return out

# USD per million tokens (input, output), Groq list prices checked 14 Dec 2026
PRICES = {"openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36), "qwen/qwen3.8-27b": (0.80, 4.00)}

def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    return json.loads(m.group(0)) if m else None

def chat_json(messages, timeout=12):
    """Return (data|None, meta). Never raises: the caller has a rule-based fallback."""
    errors = []
    for base, key, model in ([] if forced_failure else providers()):
        if _down_until.get(model, 0) > time.time():
            continue
        start = time.time()
        try:
            r = httpx.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=timeout,
                           json={"model": model, "messages": messages, "temperature": 0.3, "max_tokens": 1200,
                                 **({"reasoning_effort": "low"} if "gpt-oss" in model else {})})
            r.raise_for_status()
            body = r.json()
            data = parse_json(body["choices"][0]["message"]["content"])
            if not data or not data.get("reply"):
                raise ValueError("no usable JSON in model output")
            u = body.get("usage", {})
            pin, pout = PRICES.get(model, (0, 0))
            tin, tout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
            return data, {"model": model, "latency_ms": int((time.time() - start) * 1000), "tokens_in": tin,
                          "tokens_out": tout, "cost_usd": (tin * pin + tout * pout) / 1e6, "errors": errors}
        except Exception as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            errors.append(f"{model}: {status or type(e).__name__}")
            if status == 429:
                _down_until[model] = time.time() + 60
    if forced_failure:
        errors.append("simulated outage")
    return None, {"model": "rule-fallback", "latency_ms": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0, "errors": errors}
