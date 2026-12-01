"""Structured answers from any model: JSON that fits a schema, whatever the model's server supports.

Every builder tool (Grow, Write sentences, Topics, the Workshop's audit, design drafts and sound laws, propose,
curate) needs JSON back. Servers differ: OpenAI and recent Ollama take a JSON Schema ("json_schema"), most
OpenAI-compatible servers a plain JSON mode ("json_object"), LM Studio only a schema, and some refuse both
(Ollama's MLX engine: 501 "structured output is unavailable"). So ask() does this:

1. Ask in the best mode this server and model have not refused: json_schema, then json_object, then plain
   text with the schema written into the prompt. A refusal is remembered for the rest of the session.
2. Pull the JSON out of the reply (code fences, thinking, words around it, trailing commas).
3. Check it against the schema. If it is not JSON, or does not fit, tell the model exactly what was wrong and
   ask once more. If it still does not fit, raise ModelError with the reason, so the page can say why.

Schemas are a small JSON Schema subset: type, properties, required, items, enum, minItems. Keep them loose:
each tool still checks the meaning of what comes back (a sentence must render and read back, for example).
"""
import json
import re
import time

MODES = ("json_schema", "json_object", "plain")
_REFUSED = {}            # (provider, url, model) -> set of modes the server refused
REFUSAL = re.compile(r"response_format|structured|json_schema|json_object|json mode|format|grammar|not supported|"
                     r"unsupported|unavailable|not implemented", re.I)

# ---------- the answers the builder tools ask for ----------
def _list_of(key, item):
    return {"type": "object", "required": [key], "properties": {key: {"type": "array", "items": item}}}


SCHEMAS = {
    "entries": _list_of("entries", {"type": "object", "required": ["key", "gloss"],
                                    "properties": {"key": {"type": "string"}, "gloss": {"type": "string"}}}),
    "sentences": _list_of("sentences", {"type": "object", "required": ["en", "frame"],
                                        "properties": {"en": {"type": "string"}, "frame": {"type": "object"}}}),
    "topics": _list_of("topics", {"type": "string"}),
    "words": _list_of("words", {"type": "object", "required": ["form"], "properties": {"form": {"type": "string"}}}),
    "options": _list_of("options", {"type": "object", "required": ["label"], "properties": {"label": {"type": "string"}}}),
    "proposals": _list_of("proposals", {"type": "object", "required": ["key", "parts"],
                                        "properties": {"key": {"type": "string"}, "parts": {"type": "string"}}}),
    "drop": _list_of("drop", {"type": "object", "required": ["key"], "properties": {"key": {"type": "string"}}}),
}


# ---------- checking ----------
_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is(value, t):
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES.get(t, object))


def problems(value, schema, path="answer", limit=8):
    """What is wrong with value for schema, as short readable lines (empty: it fits)."""
    out = []

    def walk(v, s, p):
        if len(out) >= limit or not s:
            return
        t = s.get("type")
        if t and not any(_is(v, x) for x in (t if isinstance(t, list) else [t])):
            out.append(f"{p} should be {t if isinstance(t, str) else ' or '.join(t)}, not {type(v).__name__}")
            return
        if "enum" in s and v not in s["enum"]:
            out.append(f"{p} should be one of {', '.join(map(str, s['enum']))}")
        if isinstance(v, dict):
            for k in s.get("required", []):
                if k not in v:
                    out.append(f"{p} is missing \"{k}\"")
            for k, sub in s.get("properties", {}).items():
                if k in v:
                    walk(v[k], sub, f"{p}.{k}")
        if isinstance(v, list):
            if len(v) < s.get("minItems", 0):
                out.append(f"{p} needs at least {s['minItems']} items")
            for i, x in enumerate(v[:50]):
                walk(x, s.get("items"), f"{p}[{i}]")

    walk(value, schema, path)
    return out


def extract(text, want=dict):
    """The first JSON value of the wanted kind in a model's reply, or raise ValueError."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S)
    for chunk in fenced + [text]:
        for candidate in (chunk, re.sub(r",\s*([}\]])", r"\1", chunk)):     # also without trailing commas
            try:
                v = json.loads(candidate.strip())
                if isinstance(v, want):
                    return v
            except ValueError:
                pass
            dec = json.JSONDecoder()
            for m in re.finditer(r"[\[{]", candidate):
                try:
                    v, _ = dec.raw_decode(candidate[m.start():])
                except ValueError:
                    continue
                if isinstance(v, want):
                    return v
    raise ValueError("no JSON " + ("object" if want is dict else "array") + " in the answer")


# ---------- asking ----------
def _key(model):
    return (model.provider, getattr(model, "url", ""), model.model)


def _modes(model, schema):
    if model.provider == "anthropic":           # Claude follows a schema in the prompt; it has no JSON mode here
        return ["plain"]
    refused = _REFUSED.get(_key(model), set())
    return [m for m in MODES if m not in refused and (m != "json_schema" or schema)]


def _format(mode, schema):
    if mode == "json_schema":
        return {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": False}}
    if mode == "json_object":
        return {"type": "json_object"}
    return None


def _instruction(schema):
    if schema:
        return ("\n\nReply with only one JSON object that fits this JSON Schema, and nothing else (no prose, no code "
                "fences):\n" + json.dumps(schema, ensure_ascii=False))
    return "\n\nReply with only one JSON object, and nothing else (no prose, no code fences)."


def _refusal(e):
    status = getattr(e, "status", None)
    return status in (400, 415, 422, 500, 501) and bool(REFUSAL.search(str(e)))


def _call(model, convo, mode, schema, temperature, log):
    """One request. In plain mode with someone watching, stream it and say how much has arrived, so a slow local
    model visibly works (a reasoning model's thinking is hidden, so the count starts when it starts answering)."""
    if log and mode == "plain":
        parts, last, start = [], time.time(), time.time()
        for piece in model.stream(convo, temperature=temperature):
            parts.append(piece)
            if time.time() - last >= 3:
                log(f"the model is writing: {sum(map(len, parts)):,} characters so far ({time.time() - start:.0f} s)")
                last = time.time()
        return "".join(parts)
    return model.chat(convo, temperature=temperature, response_format=_format(mode, schema))


def ask(model, messages, schema=None, temperature=0.2, retries=1, log=None):
    """A dict from the model that fits schema (any JSON object when schema is None). Raises ModelError.
    log(line), if given, hears each step: asking, the answer arriving, checking, asking again."""
    from .models import ModelError
    say = log or (lambda line: None)
    if isinstance(schema, str):
        schema = SCHEMAS[schema]
    want = list if schema and schema.get("type") == "array" else dict
    msgs = [dict(m) for m in messages]
    last = next((i for i in range(len(msgs) - 1, -1, -1) if msgs[i]["role"] == "user"), None)
    if last is not None:
        msgs[last]["content"] += _instruction(schema)   # in every mode: it also helps the modes that enforce JSON
    tried = []
    for mode in _modes(model, schema):
        tried.append(mode)
        convo = list(msgs)
        try:
            for attempt in range(retries + 1):
                how = {"json_schema": "with a JSON schema", "json_object": "in JSON mode", "plain": "in plain text"}[mode]
                say(f"asking {model.model} ({model.provider}) {how}" + (" again" if attempt else ""))
                t0 = time.time()
                text = _call(model, convo, mode, schema, temperature, log)
                say(f"answer received: {len(text):,} characters in {time.time() - t0:.0f} s; checking it")
                try:
                    value = extract(text, want)
                    wrong = problems(value, schema) if schema else []
                except ValueError as e:
                    value, wrong = None, [str(e)]
                if not wrong:
                    return value
                say("the answer did not fit: " + "; ".join(wrong[:3]))
                if attempt == retries:
                    raise ModelError(f"{model.provider} ({model.model}) did not give the JSON asked for: {'; '.join(wrong[:4])}")
                convo = convo + [{"role": "assistant", "content": text[:4000]},
                                 {"role": "user", "content": "That answer could not be used: " + "; ".join(wrong)
                                  + ". Answer again, with only the corrected JSON." + _instruction(schema)}]
        except ModelError as e:
            if mode != "plain" and _refusal(e):
                _REFUSED.setdefault(_key(model), set()).add(mode)      # remember, and try the next mode
                say(f"{model.model} cannot answer {how} ({str(e)[:120]}); trying another way")
                continue
            raise
    raise ModelError(f"{model.provider} ({model.model}) refused every way of answering in JSON ({', '.join(tried)})")
