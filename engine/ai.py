"""Finds a working AI model from the key in Streamlit Secrets. The app also runs without a key."""
import json
import os
import urllib.request

PROVIDERS = [("OpenAI", "OPENAI_API_KEY", "https://api.openai.com/v1", ["gpt-5.4-nano", "gpt-4.1-mini", "gpt-4o-mini"]),
             ("Together", "TOGETHER_API_KEY", "https://api.together.xyz/v1", ["openai/gpt-oss-120b", "meta-llama/Llama-3.3-70B-Instruct-Turbo"])]
PREFER = ["gpt-5.4-nano", "gpt-4.1-mini", "gpt-5-mini", "gpt-4o-mini", "gpt-oss-120b", "glm-5", "qwen3.8-flash", "llama-3.3-70b", "deepseek-v4", "mini", "nano"]
SKIP = ["embed", "whisper", "tts", "dall-e", "image", "audio", "realtime", "moderation", "transcribe", "search", "guard", "rerank", "codex", "deep-research"]
PING = [{"type": "function", "function": {"name": "ready", "description": "Say you are ready.", "parameters": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}}}]


def _key(name, secrets):
    try:
        if name in secrets:
            return str(secrets[name]).strip().strip("\"'")
    except Exception:
        pass
    return os.environ.get(name)


def _models(key, base, fallback):
    try:
        req = urllib.request.Request(base + "/models", headers={"Authorization": f"Bearer {key}", "User-Agent": "tripready"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.loads(r.read().decode())
        items = body.get("data", []) if isinstance(body, dict) else body
        ids = [i["id"] for i in items if i.get("type") in (None, "chat", "language")]
        ids = [i for i in ids if not any(k in i.lower() for k in SKIP)]
        # The plain name first, dated copies after it
        ranked = [i for p in PREFER for i in sorted((x for x in ids if p in x.lower()), key=len)]
        return list(dict.fromkeys(ranked))[:4] or fallback
    except Exception:
        return fallback


def find_model(secrets):
    """Returns ({provider, model, client} or None, notes). Tests that the model can use tools."""
    notes = []
    try:
        from openai import OpenAI
    except ImportError:
        return None, ["The openai package is missing."]
    for prov, env, base, fallback in PROVIDERS:
        key = _key(env, secrets)
        if not key:
            continue
        client = OpenAI(api_key=key, base_url=base, timeout=40, max_retries=1)
        chosen = _key(env.replace("API_KEY", "MODEL"), secrets)      # optional, e.g. OPENAI_MODEL
        for m in ([chosen] if chosen else []) + _models(key, base, fallback):
            try:
                r = client.chat.completions.create(model=m, tools=PING, messages=[{"role": "user", "content": "Call the ready tool with ok=true."}])
                if r.choices[0].message.tool_calls:
                    return {"provider": prov, "model": m, "client": client}, notes
                notes.append(f"{m} did not use the tool.")
            except Exception as e:
                notes.append(f"{prov} {m}: {type(e).__name__}")
    return None, notes or ["No AI key is set."]
