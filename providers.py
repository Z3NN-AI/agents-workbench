"""Other model providers: Anthropic (Claude), OpenAI (ChatGPT), DeepSeek, Google Gemini, Apple's
own models through `fm serve` (Apple Foundation Models, free, no key), and the programs that run
models on a computer of yours: Ollama, LM Studio and LiteRT.

The UI always speaks the OpenAI chat-completions format (the same as oMLX). OpenAI, DeepSeek
and Gemini accept it directly, so their requests are forwarded as they are. Claude is called
through the official Anthropic SDK and its stream is translated back into OpenAI-style chunks.
Ollama is called through its own API: its OpenAI-style one does not let us ask for a context size and
silently drops whatever does not fit in the default one (4096 tokens on most Macs).

Model ids in the UI look like "@openai/gpt-5.1" so they never clash with oMLX ids.
"""
import base64
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO

import httpx

PROVIDERS = {
    "anthropic": {"name": "Claude (Anthropic)", "keys_url": "https://platform.claude.com/settings/keys"},
    "openai": {"name": "ChatGPT (OpenAI)", "base": "https://api.openai.com/v1",
               "keys_url": "https://platform.openai.com/api-keys"},
    "deepseek": {"name": "DeepSeek", "base": "https://api.deepseek.com",
                 "keys_url": "https://platform.deepseek.com/api_keys"},
    "gemini": {"name": "Gemini (Google)", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
               "keys_url": "https://aistudio.google.com/apikey"},
    # `fm serve` (macOS 26+): system = the model inside the Mac, pcc = Apple's Private Cloud Compute.
    "apple": {"name": "Apple (fm serve)", "base": "http://127.0.0.1:1976/v1", "keys_url": "", "local": True},
    # Programs that run models on this Mac or another one: only an address, no key.
    "ollama": {"name": "Ollama", "base": "http://localhost:11434", "keys_url": "", "local": True},
    "lmstudio": {"name": "LM Studio", "base": "http://localhost:1234", "keys_url": "", "local": True},
    "litert": {"name": "LiteRT (Gemma 4 E2B)", "base": "http://127.0.0.1:9379", "keys_url": "", "local": True},
}
SERVERS = ("ollama", "lmstudio", "litert")
LITERT_MODEL = "gemma4-e2b"
LITERT_BIG = "gemma4-e2b-32k"   # the same model with room for 32K instead of 4K: used in its place when it is installed
OLLAMA_CTX = 16384   # room for the app's tools and a conversation, and it still fits in a 16 GB Mac
APPLE_LABELS = {"system": "Apple · on this Mac (system)", "pcc": "Apple · Private Cloud Compute (pcc)"}
# Claude models that get the server-side refusal fallback (another model continues if one declines).
FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
OPENAI_STD = {"model", "messages", "stream", "stream_options", "tools", "reasoning_effort"}

_models = {}          # provider -> (timestamp, [model dicts]) cache
_lock = threading.Lock()


class ProviderError(Exception):
    pass


# ---------- model lists ----------
def list_models(provider, key, refresh=False):
    if PROVIDERS[provider].get("installed"):   # LiteRT on this Mac: always listed, the app starts it when it is needed
        return [_litert_entry(LITERT_MODEL, PROVIDERS[provider]["installed"])]
    if provider in SERVERS:   # never cached: models come and go, and the context depends on how they are loaded
        try:
            return _server_models(provider, PROVIDERS[provider]["base"])
        except httpx.TransportError:
            return []   # the program is closed: simply no models
    with _lock:
        hit = _models.get(provider)
        if hit and not refresh and time.time() - hit[0] < 600:
            return hit[1]
    models = _anthropic_models(key) if provider == "anthropic" else _openai_like_models(provider, key)
    with _lock:
        _models[provider] = (time.time(), models)
    return models


def forget(provider=None):
    with _lock:
        _models.clear() if provider is None else _models.pop(provider, None)


def _entry(provider, name, label=None, vision=True, levels=(), context=None, max_out=None):
    return {"id": f"@{provider}/{name}", "name": name, "label": label or name, "provider": provider, "cloud": True,
            "loaded": True, "model_type": "vlm" if vision else "llm", "reasoning_levels": list(levels),
            "model_context_length": context, "max_output": max_out}


def _litert_entry(name, model=None):
    """name: the one the UI keeps; model: the one that answers (the 32K one takes the place of the other)."""
    return {**_entry("litert", name, vision=False, context=32768 if "32k" in (model or name) else 4096), "server": True}


def _anthropic_models(key):
    import anthropic
    client = anthropic.Anthropic(api_key=key)
    out = []
    for m in client.models.list():
        caps = m.capabilities or {}
        if hasattr(caps, "model_dump"):  # typed object in recent SDKs, plain dict in older ones
            caps = caps.model_dump()

        def sup(*path):
            node = caps
            for p in path:
                node = node.get(p) if isinstance(node, dict) else None
            return bool(isinstance(node, dict) and node.get("supported"))
        if sup("thinking", "types", "adaptive"):
            levels = [lv for lv in ("low", "medium", "high", "xhigh", "max") if sup("effort", lv)]
        elif sup("thinking", "types", "enabled"):
            levels = ["off", "on"]
        else:
            levels = []
        out.append(_entry("anthropic", m.id, m.display_name, sup("image_input"), levels,
                          m.max_input_tokens, m.max_tokens))
    return out


def _server_models(provider, base):
    """Chat models of an Ollama, LM Studio or LiteRT server."""
    def get(path, key="models"):
        r = httpx.get(base + path, timeout=4)
        if r.status_code != 200:
            raise ProviderError(_err_text(r.text, r.status_code))
        d = r.json()
        if key not in d:   # another program answers there
            raise ProviderError(f"{PROVIDERS[provider]['name']} is not at this address")
        return d[key] or []
    out = []
    if provider == "ollama":
        loaded = {m["name"]: m.get("context_length") or 0 for m in get("/api/ps")}
        for m in get("/api/tags"):
            name, caps = m["name"], m.get("capabilities")
            context = (m.get("details") or {}).get("context_length")
            if caps is None:   # older versions only tell it model by model
                d = httpx.post(f"{base}/api/show", json={"model": name}, timeout=10).json()
                caps = d.get("capabilities") or ["completion"]
                context = next((v for k, v in (d.get("model_info") or {}).items() if k.endswith(".context_length")), None)
            if "completion" not in caps:
                continue
            if not m.get("remote_host"):   # (Ollama's cloud models have their whole context)
                context = min(context or OLLAMA_CTX, max(OLLAMA_CTX, loaded.get(name, 0)))
            levels = [] if "thinking" not in caps else ["low", "medium", "high"] if "gpt-oss" in name else ["off", "on"]
            out.append({**_entry(provider, name, vision="vision" in caps, levels=levels, context=context),
                        "server": True, "tools": "tools" in caps})
    elif provider == "litert":
        try:
            names = [m["id"] for m in get("/v1/models", "data")]
        except httpx.ReadTimeout:   # busy, not closed: it answers nothing else while it loads the model or writes
            names = [LITERT_MODEL]
        out = [_litert_entry(n) for n in names]
    else:
        for m in get("/api/v1/models"):
            if m.get("type") != "llm":
                continue
            caps, inst = m.get("capabilities") or {}, m.get("loaded_instances") or []
            levels = (caps.get("reasoning") or {}).get("allowed_options") or []
            out.append({**_entry(provider, m["key"], m.get("display_name"), bool(caps.get("vision")),
                                 levels if len(levels) > 1 else [],
                                 inst[0]["config"].get("context_length") if inst else None), "server": True})
    return sorted(out, key=lambda x: x["label"].lower())


def test_server(provider, base):
    try:
        return {"ok": True, "models": len(_server_models(provider, base))}
    except httpx.TransportError:
        return {"ok": False, "error": "unreachable"}
    except Exception as e:  # shown to the user in the connection dialog
        return {"ok": False, "error": _short(e)}


_SKIP = re.compile(r"audio|realtime|tts|transcri|image|embed|search|moderation|instruct|codex|davinci|babbage"
                   r"|imagen|veo|aqa|live|learnlm|gemma|computer|deep-research")


def _auth(provider, key):
    return {} if PROVIDERS[provider].get("local") else {"Authorization": f"Bearer {key}"}


def _openai_like_models(provider, key):
    base = PROVIDERS[provider]["base"]
    try:
        r = httpx.get(f"{base}/models", headers=_auth(provider, key), timeout=4 if provider == "apple" else 15)
    except httpx.HTTPError as e:
        if provider == "apple":
            return []  # fm serve is not running: simply no Apple models
        raise ProviderError(str(e))
    if r.status_code != 200:
        raise ProviderError(_err_text(r.text, r.status_code))
    out = []
    for m in r.json().get("data", []):
        name = m["id"].removeprefix("models/")
        if provider == "openai":
            if not re.match(r"(gpt-|o\d|chatgpt-)", name) or _SKIP.search(name):
                continue
            vision = bool(re.search(r"gpt-4o|gpt-4\.1|gpt-5|^o\d|chatgpt-4o", name))
            levels = ["low", "medium", "high"] if re.match(r"(o\d|gpt-5)", name) and "chat" not in name else []
        elif provider == "apple":
            out.append(_entry(provider, name, APPLE_LABELS.get(name), vision=True))
            continue
        elif provider == "gemini":
            if "gemini" not in name or _SKIP.search(name):
                continue
            vision, levels = True, (["low", "medium", "high"] if re.search(r"gemini-(2\.5|[3-9])", name) else [])
        else:  # deepseek: text only; thinking depends on the model (deepseek-reasoner)
            vision, levels = False, []
        out.append(_entry(provider, name, vision=vision, levels=levels))
    return sorted(out, key=lambda x: x["name"])


def test_key(provider, key):
    try:
        forget(provider)
        return {"ok": True, "models": len(list_models(provider, key, refresh=True))}
    except Exception as e:  # shown to the user in the connection dialog
        return {"ok": False, "error": _short(e)}


def _short(e):
    s = getattr(e, "message", None) or str(e)
    return s[:300]


def _err_text(text, status):
    try:
        d = json.loads(text)
        if isinstance(d, list):
            d = d[0]
        m = (d.get("error") or {}).get("message") if isinstance(d.get("error"), dict) else d.get("error")
        return m or text[:300]
    except (ValueError, AttributeError):
        return text[:300] or f"HTTP {status}"


# ---------- attachments ----------
def _data_url(url):
    m = re.match(r"data:([^;,]+)?(;base64)?,(.*)$", url, re.S)
    if not m:
        return None, None
    data = base64.b64decode(m.group(3)) if m.group(2) else m.group(3).encode()
    return m.group(1) or "application/octet-stream", data


def _office_text(data, ext):
    """Plain text from .docx / .pptx (they are zip files with XML inside)."""
    z = zipfile.ZipFile(BytesIO(data))
    if ext == "docx":
        names = ["word/document.xml"]
    else:
        names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                       key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
    parts = []
    for i, n in enumerate(names, 1):
        root = ET.fromstring(z.read(n))
        paras = []
        for p in root.iter():
            if p.tag.endswith("}p"):
                text = "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                if text.strip():
                    paras.append(text)
        parts.append((f"--- Slide {i} ---\n" if ext == "pptx" else "") + "\n".join(paras))
    return "\n\n".join(parts)


def _file_part(part, provider):
    """oMLX converts documents on the server; for cloud providers we do it here."""
    f = part.get("file") or {}
    name = f.get("filename", "file")
    ext = name.rsplit(".", 1)[-1].lower()
    _, data = _data_url(f.get("file_data", ""))
    if data is None:
        return {"type": "text", "text": f"[{name}: could not read the attachment]"}
    try:
        if ext == "pdf" and provider == "anthropic":
            return {"type": "x_pdf", "data": base64.b64encode(data).decode(), "name": name}
        if ext == "pdf":
            import pymupdf
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                text = "\n\n".join(p.get_text() for p in doc)
        elif ext in ("docx", "pptx"):
            text = _office_text(data, ext)
        else:
            text = data.decode("utf-8", errors="replace")
    except Exception as e:
        return {"type": "text", "text": f"[{name}: could not read the attachment ({e})]"}
    return {"type": "text", "text": f"File `{name}`:\n```\n{text}\n```"}


def _prepare(messages, provider, vision):
    out = []
    for m in messages:
        m = dict(m)
        if isinstance(m.get("content"), list):
            parts = []
            for p in m["content"]:
                if p.get("type") == "file":
                    parts.append(_file_part(p, provider))
                elif p.get("type") == "image_url" and not vision:
                    parts.append({"type": "text", "text": "[image omitted: this model cannot see images]"})
                else:
                    parts.append(p)
            if provider != "anthropic" and all(p.get("type") == "text" for p in parts):
                parts = "\n\n".join(p["text"] for p in parts)  # plain string: accepted by every provider
            m["content"] = parts
        out.append(m)
    return out


# ---------- chat ----------
def _sse(obj):
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode()


def chat(provider, key, body, write):
    """Stream a chat completion; `write(bytes)` sends OpenAI-style SSE to the UI."""
    model = body["model"]
    info = next((m for m in list_models(provider, key) if m["name"] == model), {})
    messages = _prepare(body.get("messages", []), provider, info.get("model_type") == "vlm")
    if provider == "anthropic":
        return _anthropic_chat(key, model, info, {**body, "messages": messages}, write)
    if provider == "ollama":
        return _ollama_chat(info, {**body, "messages": messages}, write)
    req = {k: v for k, v in body.items() if k in OPENAI_STD}
    req["messages"] = [{k: v for k, v in m.items() if not k.startswith("x_")} for m in messages]
    if provider in ("deepseek", "apple"):
        req.pop("reasoning_effort", None)
    base = PROVIDERS[provider]["base"]
    if provider == "lmstudio":
        base += "/v1"
        effort = req.pop("reasoning_effort", None)
        if effort and effort != "on":   # "on" is what it does when nothing is said
            req["reasoning_effort"] = "none" if effort == "off" else effort
    if provider == "litert":
        base += "/v1"
        req["model"] = PROVIDERS[provider].get("installed") or model
    with httpx.Client(timeout=httpx.Timeout(30.0, read=900.0)) as c:
        with c.stream("POST", f"{base}/chat/completions", json=req, headers=_auth(provider, key)) as r:
            if r.status_code != 200:
                text = r.read().decode(errors="replace")
                if provider == "litert" and "ContextLimitReached" in text:
                    raise ProviderError("ContextLimitReached")   # the UI says what to do
                raise ProviderError(_err_text(text, r.status_code))
            for chunk in r.iter_raw():
                write(chunk)


def to_ollama(messages):
    """OpenAI-format history -> Ollama's: pictures apart, arguments as objects, tool results by name."""
    out, names = [], {}
    for m in messages:
        content = m.get("content") or ""
        o = {"role": m["role"], "content": content}
        if isinstance(content, list):
            o["content"] = "\n\n".join(p["text"] for p in content if p.get("type") == "text")
            pics = [_data_url(p["image_url"]["url"])[1] for p in content if p.get("type") == "image_url"]
            o["images"] = [base64.b64encode(d).decode() for d in pics if d]
        if m.get("tool_calls"):
            o["tool_calls"] = []
            for tc in m["tool_calls"]:
                names[tc["id"]] = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except ValueError:
                    args = {}
                o["tool_calls"].append({"function": {"name": tc["function"]["name"], "arguments": args}})
        if m["role"] == "tool":
            o["tool_name"] = names.get(m.get("tool_call_id"), "")
        out.append(o)
    return out


def _ollama_chat(info, body, write):
    req = {"model": body["model"], "messages": to_ollama(body["messages"]), "stream": True,
           "options": {"num_ctx": info.get("model_context_length") or OLLAMA_CTX}}
    if body.get("tools") and info.get("tools"):   # it refuses the request if the model cannot use tools
        req["tools"] = body["tools"]
    effort = body.get("reasoning_effort")
    if effort:
        req["think"] = {"off": False, "on": True}.get(effort, effort)
    calls = 0
    with httpx.Client(timeout=httpx.Timeout(30.0, read=900.0)) as c:
        with c.stream("POST", f"{PROVIDERS['ollama']['base']}/api/chat", json=req) as r:
            if r.status_code != 200:
                raise ProviderError(_err_text(r.read().decode(errors="replace"), r.status_code))
            for line in r.iter_lines():
                if not line.strip():
                    continue
                d = json.loads(line)
                if d.get("error"):
                    raise ProviderError(d["error"])
                msg, delta = d.get("message") or {}, {}
                if msg.get("thinking"):
                    delta["reasoning_content"] = msg["thinking"]
                if msg.get("content"):
                    delta["content"] = msg["content"]
                if msg.get("tool_calls"):
                    delta["tool_calls"] = []
                    for tc in msg["tool_calls"]:
                        f = tc["function"]
                        delta["tool_calls"].append({"index": calls, "id": f"call_{time.time_ns()}_{calls}", "type": "function",
                            "function": {"name": f["name"], "arguments": json.dumps(f.get("arguments") or {}, ensure_ascii=False)}})
                        calls += 1
                ev = {"choices": [{"index": 0, "delta": delta, "finish_reason": d.get("done_reason")}]}
                if d.get("done"):
                    ev["usage"] = {"prompt_tokens": d.get("prompt_eval_count") or 0, "completion_tokens": d.get("eval_count") or 0}
                write(_sse(ev))
    write(b"data: [DONE]\n\n")


def to_anthropic(messages):
    """OpenAI-format history -> (system text, Anthropic messages)."""
    system, out = [], []
    for m in messages:
        role, content = m.get("role"), m.get("content")
        if role == "system":
            system.append(content if isinstance(content, str) else
                          "\n".join(p.get("text", "") for p in content or []))
            continue
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id"), "content": content or ""}
            if str(content or "").startswith("Error"):
                block["is_error"] = True
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                    and all(b.get("type") == "tool_result" for b in out[-1]["content"]):
                out[-1]["content"].append(block)  # parallel tool results go in one user message
            else:
                out.append({"role": "user", "content": [block]})
            continue
        if role == "assistant":
            if m.get("x_anthropic"):  # the exact blocks Claude returned: replay them unchanged
                out.append({"role": "assistant", "content": m["x_anthropic"]})
                continue
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) and content.strip() else []
            for tc in m.get("tool_calls") or []:
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except ValueError:
                    args = {}
                blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["function"]["name"], "input": args})
            if blocks:
                out.append({"role": "assistant", "content": blocks})
            continue
        # user
        if isinstance(content, str):
            out.append({"role": "user", "content": content})
            continue
        blocks = []
        for p in content or []:
            t = p.get("type")
            if t == "text":
                blocks.append({"type": "text", "text": p["text"]})
            elif t == "x_pdf":
                blocks.append({"type": "document", "title": p["name"],
                               "source": {"type": "base64", "media_type": "application/pdf", "data": p["data"]}})
            elif t == "image_url":
                url = p["image_url"]["url"]
                mime, data = _data_url(url)
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": mime,
                                                           "data": base64.b64encode(data).decode()}}
                              if data is not None else {"type": "image", "source": {"type": "url", "url": url}})
        # documents and images go before the text, as the Messages API recommends
        blocks.sort(key=lambda b: b["type"] == "text")
        out.append({"role": "user", "content": blocks})
    return "\n\n".join(s for s in system if s), out


def replay_blocks(blocks):
    """Blocks to store for replay. After a mid-output fallback, the thinking / tool_use blocks that
    appear before the last `fallback` block must be left out (the `fallback` block itself stays)."""
    last = max((i for i, b in enumerate(blocks) if b.get("type") == "fallback"), default=-1)
    keep = {"text", "fallback", "server_tool_use", "web_search_tool_result", "web_fetch_tool_result"}
    return [b for i, b in enumerate(blocks) if i > last or b.get("type") in keep]


def _anthropic_chat(key, model, info, body, write):
    import anthropic
    system, messages = to_anthropic(body["messages"])
    params = {"model": model, "max_tokens": min(64000, info.get("max_output") or 64000), "messages": messages,
              "cache_control": {"type": "ephemeral"}}  # automatic prompt caching: cheaper agent loops
    if system:
        params["system"] = system
    if body.get("tools"):
        params["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                            "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
                           for t in body["tools"]]
    levels, effort = info.get("reasoning_levels") or [], body.get("reasoning_effort")
    if levels == ["off", "on"]:  # older models: manual extended thinking
        if effort == "on":
            params["thinking"] = {"type": "enabled", "budget_tokens": min(16000, params["max_tokens"] // 2)}
    elif levels:
        params["thinking"] = {"type": "adaptive", "display": "summarized"}
        if effort in levels:
            params["output_config"] = {"effort": effort}
    client = anthropic.Anthropic(api_key=key)
    if model in FALLBACK_MODELS:
        stream = client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
    else:
        stream = client.messages.stream(**params)
    try:
        with stream as s:
            for ev in s:
                if ev.type == "content_block_delta":
                    if ev.delta.type == "thinking_delta" and ev.delta.thinking:
                        write(_sse({"choices": [{"index": 0, "delta": {"reasoning_content": ev.delta.thinking}}]}))
                    elif ev.delta.type == "text_delta":
                        write(_sse({"choices": [{"index": 0, "delta": {"content": ev.delta.text}}]}))
            final = s.get_final_message()
    except anthropic.APIStatusError as e:
        raise ProviderError(_short(e))
    except anthropic.APIConnectionError as e:
        raise ProviderError(f"Cannot reach the Anthropic API: {e}")

    if final.stop_reason == "refusal":
        cat = getattr(final.stop_details, "category", None) if final.stop_details else None
        write(_sse({"x_refusal": cat or "unknown"}))
    else:
        last_fb = max((i for i, b in enumerate(final.content) if b.type == "fallback"), default=-1)
        tool_uses = [b for i, b in enumerate(final.content) if i > last_fb and b.type == "tool_use"]
        if tool_uses and final.stop_reason == "max_tokens":
            write(_sse({"error": {"message": "The answer was cut off at the token limit before a tool call "
                                             "was complete."}}))
        elif tool_uses:  # sent at the end: a tool call only counts once the message is complete
            write(_sse({"choices": [{"index": 0, "delta": {"tool_calls": [
                {"index": i, "id": b.id, "type": "function",
                 "function": {"name": b.name, "arguments": json.dumps(b.input, ensure_ascii=False)}}
                for i, b in enumerate(tool_uses)]}}]}))
        write(_sse({"x_anthropic": replay_blocks([b.model_dump(mode="json", exclude_none=True)
                                                  for b in final.content])}))
    u = final.usage
    cached = u.cache_read_input_tokens or 0
    write(_sse({"choices": [], "usage": {
        "prompt_tokens": (u.input_tokens or 0) + cached + (u.cache_creation_input_tokens or 0),
        "completion_tokens": u.output_tokens or 0, "prompt_tokens_details": {"cached_tokens": cached}}}))
    write(b"data: [DONE]\n\n")
