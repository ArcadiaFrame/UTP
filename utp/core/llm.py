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


# ---------- check: a model's answer against the dictionary ----------
# the lines where a model writes the language: the tutor's TARGET, a translation's Sentence or Translation
LANG_LINE = re.compile(r"^[\s>*_-]*(?:TARGET|Sentence|Translation|Line)[\s*_]*:[\s*_]*(.+)$", re.M | re.I)
PAIR = re.compile(r"([^\s()|:*,;\"]+)\s*\(([^()]{1,60})\)")       # word (meaning), or meaning (word)


def _norm(w):
    return w.lower().replace("’", "'").replace("‘", "'").strip("'-.,;:!?\"*_")


def _affixes(pack, rows, std):
    """Endings and prefixes a correct word may carry: from the grammar card (-un, -pil, -wizh, ki'-) and the
    dictionary's suffix and prefix entries."""
    card = grammar_card(pack).lower()
    suf = set(re.findall(r"(?<![a-z'])-([a-z']{1,6})\b", card))
    pre = set(re.findall(r"(?<![a-z'])([a-z']{1,4})-(?=[\s,;)])", card))
    for r in rows:
        f = _norm(r.get(std, ""))
        if f and r.get("pos") == "suffix":
            suf.add(f)
        elif f and r.get("pos") == "prefix":
            pre.add(f)
    return suf, pre


def _is_word(w, forms, suf, pre, depth=2):
    """The dictionary form under w: w itself, or w less up to two endings (with or without a hyphen) and a prefix.
    None when it is not a word of the language."""
    if w in forms:
        return w
    for p in pre:
        if w.startswith(p) and len(w) > len(p) + 1:
            base = _is_word(w[len(p):].lstrip("-"), forms, suf, set(), depth)
            if base:
                return base
    if depth:
        for s in suf:
            if w.endswith(s) and len(w) > len(s) + 1:
                base = _is_word(w[: -len(s)].rstrip("-"), forms, suf, set(), depth - 1)
                if base:
                    return base
    return None


def _means(claim, glosses):
    """Does the meaning a model claims fit any of the word's dictionary meanings?"""
    want = set().union(*[_lemmas(w) for w in re.findall(r"[a-z']+", claim.lower()) if w not in STOP] or [set()])
    if not want:
        return True
    for g in glosses:
        have = set().union(*[_lemmas(w) for w in re.findall(r"[a-z']+", g.lower())] or [set()])
        if want & have:
            return True
    return False


def check_reply(pack, reply, rows=None, asked=None):
    """Read the language in a model's answer and compare it with the dictionary. Returns {words, issues}: each issue
    {word, kind, text}. kind: unknown (not a word; the nearest one suggested), english (left in English), compound
    (a compound the dictionary does not have, made of real words), meaning (a real word given the wrong meaning),
    missing (asked: the text to translate; a word of it that nothing in the answer means)."""
    import difflib
    std = pack.meta["derivation"]["standard"]
    rows = rows or pack.rows()
    by = {}
    for r in rows:
        if r.get(std):
            by.setdefault(_norm(r[std]), []).append(r)
    forms = set(by)
    phrases = sorted((f for f in forms if " " in f), key=len, reverse=True)
    suf, pre = _affixes(pack, rows, std)
    english = _english(rows)
    head = lambda f: re.split(r"[,;(]", by[f][0]["gloss"])[0].strip()
    issues, seen, checked, used = [], set(), 0, []

    def add(word, kind, text):
        if (word, kind) not in seen:
            seen.add((word, kind))
            issues.append({"word": word, "kind": kind, "text": text})

    def by_meaning(meaning):
        hits = [r for r in lookup(rows, meaning, std, 5) if r.get(std)]
        return f"*{hits[0][std]}* ({head(_norm(hits[0][std]))})" if hits else ""

    for line in LANG_LINE.findall(reply):
        line = re.split(r"\s\|\s|\s{3,}|\(", line)[0].lower().replace("’", "'")
        for ph in phrases:
            if ph in line:
                line = line.replace(ph, " ")
                checked += 1
                used.append(ph)
        left_english = []
        for tok in re.findall(r"[a-z'\-]+", line):
            w = _norm(tok)
            if not w:
                continue
            checked += 1
            base = _is_word(w, forms, suf, pre)
            if base:
                used.append(base)
                continue
            parts = [p for p in w.split("-") if p]
            if len(parts) > 1 and all(_is_word(p, forms, suf, pre) for p in parts):
                used.extend(_is_word(p, forms, suf, pre) for p in parts)
                add(w, "compound", f"*{w}* is not in the dictionary: a made-up compound of "
                    + ", ".join(f"*{p}* ({head(p) if p in by else 'an inflected word'})" for p in parts))
            elif w in english or w in STOP:
                left_english.append(w)
            else:
                near = difflib.get_close_matches(w, forms, n=1, cutoff=0.75)
                add(w, "unknown", f"*{w}* is not in the dictionary" + (f"; perhaps *{near[0]}* ({head(near[0])})" if near else ""))
        if left_english:
            add(" ".join(left_english), "english", "left in English: " + ", ".join(left_english))
    for a, b in PAIR.findall(reply):
        a, b = _norm(a), b.strip()
        if a in by and not _norm(b) in by:
            word, claim = a, b
        elif _norm(b) in by and a not in by and a in english:
            word, claim = _norm(b), a
        else:
            continue
        if not _means(claim, [r["gloss"] for r in by[word]]):
            better = by_meaning(claim)
            add(word, "meaning", f"*{word}* means {head(word)}, not {claim}" + (f"; for {claim}: {better}" if better else ""))
    if asked and used:                                  # a translation: is every word of the request said?
        said = set().union(*[_lemmas(x) for f in used for r in by.get(f, [])
                             for x in re.findall(r"[a-z']+", r["gloss"].lower())] or [set()])
        text = re.split(r"(?i)\btranslate\b\s*:?", asked)[-1]
        want = [w for w in re.findall(r"[a-z']+", text.lower())
                if w not in STOP and w not in META and w not in forms and len(w) >= 3]
        wanted = set().union(*[_lemmas(w) for w in want] or [set()])
        for w in want:
            if not (_lemmas(w) & said):
                better = by_meaning(w)
                if better and any(better in i["text"] for i in issues):
                    continue                            # already suggested for a misspelt word
                add(w, "missing", f"nothing in the answer means {w}" + (f"; the dictionary has {better}" if better else ""))
        for f in dict.fromkeys(used):                   # a word that adds a meaning nobody asked for ("water pot")
            senses = [[x for x in re.findall(r"[a-z']+", s) if x not in STOP]
                      for r in by.get(f, []) for s in re.split(r"[,;()/]", r["gloss"].lower())]
            senses = [s for s in senses if s]
            if not senses or any(all(_lemmas(x) & wanted for x in s) for s in senses):
                continue
            near = max(senses, key=lambda s: sum(bool(_lemmas(x) & wanted) for x in s))
            extra = [x for x in near if not (_lemmas(x) & wanted)]
            if len(extra) < len(near):
                add(f, "extra", f"*{f}* means {head(f)}: the request has no {' '.join(extra)}")
    return {"words": checked, "issues": issues}


REQUEST = re.compile(r"(?i)\b(?:translate|say|write)\b[^:\n]{0,40}:\s*(.+)")


def request_text(asked, translator=False):
    """What a person asked to have put in the language ("How do I say: ...", "Translate: ..."), for the check's
    coverage; in the translator every request is one. None when the message asks for no translation."""
    if not asked:
        return None
    m = REQUEST.search(asked)
    return m.group(1) if m else (asked if translator else None)


def check_note(result, markdown=True):
    """The check as a few lines to put under the answer ("" when the answer wrote nothing in the language)."""
    if not result["words"] and not result["issues"]:
        return ""
    if not result["issues"]:
        text = f"Dictionary check: {'the word is' if result['words'] == 1 else 'all ' + str(result['words']) + ' words are'} in the dictionary."
        return f"\n\n---\n✓ {text}" if markdown else text
    head = f"Dictionary check: {len(result['issues'])} {'problem' if len(result['issues']) == 1 else 'problems'}"
    lines = [i["text"] for i in result["issues"]]
    if markdown:
        return "\n\n---\n**" + head + "**\n" + "".join(f"\n- {t}" for t in lines)
    return head + "\n" + "\n".join("  - " + t.replace("*", "") for t in lines)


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
