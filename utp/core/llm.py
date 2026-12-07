"""UTP and language models: optional, local-first, never trusted unchecked.

The UTP builds whole languages with no language model at all. A model helps in
three places, and in each one the UTP checks every answer before it is used:

  context()   the dictionary entries and grammar card a model needs for a request,
              so it looks words up instead of inventing them (paste into any chat,
              or send with ask())
  propose()   suggest how later meanings could be built from older ones (as the Vulcan
              build did by hand with Latin and Japanese cross-checks); every proposal
              must name only existing, older meanings or it is rejected
  curate()    flag template-made meanings that make no sense (one who: rain); nothing
              is removed until you approve the list

Model connection: utp/core/models.py (Anthropic, OpenAI-compatible servers, Ollama).
"""
import csv
import json
import pathlib
import re

from .models import Model, ModelError  # noqa: F401

INSTRUCTIONS = pathlib.Path(__file__).resolve().parent.parent / "LLM-INSTRUCTIONS.md"
LLM = Model          # the name the older tools use


def section(name):
    """One section of LLM-INSTRUCTIONS.md, by its heading."""
    text = INSTRUCTIONS.read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def grammar_card(pack):
    lines = [f"# {pack.meta.get('language', pack.name)}: grammar card", ""]
    for branch, prof in pack.typology.items():
        lines.append(f"## {branch}")
        for k, v in prof.items():
            if k != "source":
                lines.append(f"- {k.replace('_', ' ')}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}")
        lines.append("")
    return "\n".join(lines)


STOP = set("a an the of to in on at by for with from and or but is are was were be been am do does did i you he "
           "she it we they me him her us them my your his its our their this that these those how what who say "
           "said tell please can could would will shall should not no yes so as if".split())
IRREGULAR = {"came": "come", "went": "go", "saw": "see", "seen": "see", "said": "say", "gave": "give", "given": "give",
             "took": "take", "ate": "eat", "ran": "run", "knew": "know", "told": "tell", "thought": "think",
             "found": "find", "made": "make", "brought": "bring", "taught": "teach", "spoke": "speak", "wrote": "write",
             "children": "child", "men": "man", "women": "woman", "feet": "foot", "teeth": "tooth", "felt": "feel",
             "tonight": "night", "today": "day", "mice": "mouse", "people": "person", "better": "good", "best": "good"}
# everyday words first; then the other registers, the coarse and the euphemistic last (a learner asks for the plain word)
REGISTER_RANK = {"": 0, "everyday": 0, "colloquial": 1, "formal": 1, "technical": 1, "clinical": 1, "intimate": 2,
                 "honorific": 2, "upward": 2, "downward": 2, "humble": 2, "ceremonial": 2, "sacred": 2, "archaic": 3,
                 "slang": 3, "euphemism": 3, "vulgar": 4}
# words of the request itself ("translate: …", "teach me how to say …"), not of what is asked for; looked up only
# when nothing else is asked (a question about the word for "translate")
META = set("translate translation teach show explain word words mean means meaning sentence phrase "
           "language vulcan andorian".split())
_ENGLISH = {}


def _english(rows):
    """Every word the meanings use: a request's English words are then not mistaken for words of the language that
    happen to be spelled the same (Vulcan star 'voice', i 'of the')."""
    key = (id(rows), len(rows))
    if key not in _ENGLISH:
        _ENGLISH.clear()
        _ENGLISH[key] = set(re.findall(r"[a-z]+", " ".join(r["gloss"].lower() for r in rows))) | STOP | set(IRREGULAR)
    return _ENGLISH[key]


def _lemmas(w):
    out = {w, IRREGULAR.get(w, w)}
    for end, add in (("ies", "y"), ("es", ""), ("s", ""), ("ied", "y"), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e")):
        if w.endswith(end) and len(w) - len(end) >= 3:
            out.add(w[: -len(end)] + add)
    return out


def lookup(rows, text, std, limit=40, weak=None):
    """Dictionary rows a request needs: by form (words of the language in the text) and by meaning (English words).
    A word spelled like both (star) is read as English unless most of the text is in the language. Exact meanings
    come first, base words before compounds, everyday words before other registers. weak: keep at most this many
    loose matches (one shared word, or a compound that starts with a word in the text): a small model is misled by
    them."""
    tokens = [t for t in (w.lower().strip("'-") for w in re.findall(r"[A-Za-z'\-]+", text)) if t]
    english, known = _english(rows), {r.get(std, "").lower() for r in rows if r.get(std)}
    native = {t for t in tokens if t in known and t not in english}
    both = {t for t in tokens if t in known and t in english}
    ask = META if len([t for t in tokens if t not in STOP and t not in META]) else set()   # "translate: water" wants water
    words = [t for t in tokens if t not in STOP and t not in ask]
    forms = native | (both if words and 2 * len(native) >= len(words) else set())
    content = set().union(*[_lemmas(w) for w in words if w not in native]) if words else set()
    scored = []
    for r in rows:
        form = r.get(std, "").lower()
        head = re.split(r"[,;(:]", r["gloss"].lower())[0].strip()
        head_words = set(re.findall(r"[a-z']+", head)) - STOP
        score = 0
        if form and form in forms:
            score = 4
        elif head in content:
            score = 3
        elif head_words and head_words <= content:
            score = 2
        elif (head_words & content and len(head_words) <= 2) or (form and form.split("-")[0] in forms):
            score = 1
        if score:
            scored.append((-score, r.get("kind") == "compound", REGISTER_RANK.get(r.get("register", ""), 2),
                           len(r["gloss"]), r["key"], r))
    scored.sort(key=lambda x: x[:5])
    out = [x[5] for x in scored]
    if weak is not None:
        loose = [i for i, x in enumerate(scored) if x[0] == -1][weak:]
        drop = set(loose)
        out = [r for i, r in enumerate(out) if i not in drop]
    return out[:limit]


def context(pack, text, rows=None, limit=40, compact=False):
    """The grammar card and the dictionary entries that match text. compact: word, meaning and part of speech only,
    for a small model (a shorter prompt is read much sooner on a CPU)."""
    std = pack.meta["derivation"]["standard"]
    rows = rows or pack.rows()
    hits = [r for r in lookup(rows, text, std, limit * 2, weak=4 if compact else None) if r.get(std)][:limit]
    if compact:
        table = "\n".join(f"| {r[std]} | {r['gloss']} | {r['pos']} |" for r in hits if r[std])
        return (grammar_card(pack) + "\n## Dictionary entries for this request\n\n| Word | Meaning | Part of speech |\n"
                "|---|---|---|\n" + table + "\n")
    table = "\n".join(f"| {r[std]} | {r['gloss']} | {r['pos']} | {r.get('era', '')} | {r.get('parts', '')} |"
                      for r in hits if r[std])
    return (grammar_card(pack) + "\n## Dictionary entries for this request\n\n| Word | Meaning | Part of speech | Era | Built from |\n"
            "|---|---|---|---|---|\n" + table + "\n")


# ---------- propose: derivations for later meanings ----------
def propose(pack, rows, llm, limit=40, batch=20, out=None):
    """Ask the model how tier-3 root meanings could be built from older meanings; keep only valid answers."""
    std = pack.meta["derivation"]["standard"]
    era_rank = {e["id"]: e["rank"] for e in pack.meta.get("eras", [])}
    rank = {r["key"]: era_rank.get(r.get("era"), 0) for r in rows}
    roots = [r for r in rows if r.get("kind") == "root" and r.get("status") == "generated" and rank[r["key"]] >= 2
             and r.get("field") != "grammar"][:limit]
    older = [r for r in rows if r.get("kind") == "root" and rank[r["key"]] <= 1]
    vocab = ", ".join(f"{r['key']}={r['gloss']}" for r in older[:1500])
    accepted, rejected = [], []
    for i in range(0, len(roots), batch):
        chunk = roots[i:i + batch]
        ask = "\n".join(f"- {r['key']}: {r['gloss']} ({r['pos']})" for r in chunk)
        msg = [{"role": "system", "content": section("Builder: proposing derivations")},
               {"role": "user", "content": f"Older meanings (key=gloss): {vocab}\n\nMeanings to build:\n{ask}\n\n"
                                           "Answer in JSON: {\"proposals\": [{\"key\": ..., \"parts\": \"{a}-{b}\", \"basis\": ...}]}"}]
        try:
            answer = llm.chat_json(msg, schema="proposals").get("proposals", [])
        except Exception as e:                      # a model that will not answer in JSON: skip the batch
            rejected.append({"key": "(batch)", "parts": "", "basis": "", "why": f"no JSON: {e}"})
            continue
        asked = {r["key"]: r for r in chunk}
        for p in answer:
            k, parts = p.get("key", ""), p.get("parts", "")
            names = re.findall(r"\{([^}]+)\}", parts)
            why = ("not asked" if k not in asked else "no parts" if not names else
                   "unknown meaning: " + ", ".join(n for n in names if n not in rank) if any(n not in rank for n in names) else
                   "names itself" if k in names else
                   "part is not older" if any(rank[n] > rank[k] for n in names) else
                   "bad joiners" if re.sub(r"\{[^}]+\}", "", parts).strip(" +-") else "")
            (rejected if why else accepted).append({"key": k, "gloss": asked.get(k, {}).get("gloss", ""),
                                                    "parts": parts, "basis": p.get("basis", ""), "why": why})
    if out:
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["key", "gloss", "parts", "basis", "why", "approve"])
            w.writeheader()
            w.writerows([dict(a, approve="") for a in accepted] + [dict(r, approve="no") for r in rejected])
    return accepted, rejected


# ---------- curate: template meanings that make no sense ----------
def curate(pack, rows, llm, limit=200, batch=50, out=None):
    made = [r for r in rows if str(r.get("source", "")).startswith("template")][:limit]
    flags = []
    for i in range(0, len(made), batch):
        chunk = made[i:i + batch]
        ask = "\n".join(f"- {r['key']}: {r['gloss']}" for r in chunk)
        msg = [{"role": "system", "content": section("Builder: curating template meanings")},
               {"role": "user", "content": f"{ask}\n\nAnswer in JSON: {{\"drop\": [{{\"key\": ..., \"why\": ...}}]}}"}]
        try:
            answer = llm.chat_json(msg, schema="drop").get("drop", [])
        except Exception:
            continue
        keys = {r["key"] for r in chunk}
        flags += [d for d in answer if d.get("key") in keys]
    if out:
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["key", "why", "approve"])
            w.writeheader()
            w.writerows([{"key": d["key"], "why": d.get("why", ""), "approve": ""} for d in flags])
    return flags
