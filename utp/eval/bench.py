"""The conlang bench: how well a model can do the UTP's language work, scored by the UTP's own checks.

Every answer is checked by code, never by eye: the sound laws (tools/sca.py), the root shape (tools/lexicon.py),
the dictionary, the coverage decisions (tools/coverage.py), the grammar's renderer and parser, and the same
validators that check a real word batch or sentence batch. The items come from Vulcan and are the same on
every run (fixed seed), so models can be compared with each other and with the control answers.

  python -m utp.eval.bench prompts out.json               every prompt, for a control run (answer them blind)
  python -m utp.eval.bench score answers.json NAME         score answers written by hand ({"id": "answer"})
  python -m utp.eval.bench run CONNECTION [MODEL] [FAMILIES] [--think|--no-think|--think=low]
                                       ask a Settings connection (its id), optionally another model on the same
                                       server, some families only (a partial run is not saved), thinking on or off
  python -m utp.eval.bench embed CONNECTION EMBED_MODEL   reverse dictionary: does the meaning find the word?
  python -m utp.eval.bench baseline                       the same reverse dictionary by word overlap (no model)
  python -m utp.eval.bench rescore                        add the forgiving score (Vulcan spellings mapped back
                                                          to keys) to every saved result
  python -m utp.eval.bench report                         utp/eval/RESULTS.md from every result

Task families (each scored 0 to 100):
  sound      apply the ordered sound laws to a proto-form: Standard Vulcan and Romulan
  shape      is this string a legal Proto-Vulcan root?
  build      make a word for a meaning from the words offered (no new root): valid joins, and the dictionary's choice
  reuse      a meaning: reuse an existing word, build a new one, or skip it (no such thing on Vulcan)?
  translate  English to Vulcan with a grammar summary and a dictionary excerpt
  read       Vulcan to English with the same help
  batch      the real word-batch prompt: how many proposed words pass the build's checks
  sentences  the real sentence prompt: how many frames render and read back
Standard library only.
"""
import csv
import importlib.util
import json
import math
import pathlib
import random
import re
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
V = REPO / "vulcan-conlang"
OUT = pathlib.Path(__file__).resolve().parent / "results"
SEED = 30
FAMILIES = ["sound", "shape", "build", "reuse", "translate", "read", "batch", "sentences"]
STOP = set("a an the of to in on at and or is are was were be been it its this that these those i you he she we "
           "they my your our their me him her us them do does did not no so as by for with from".split())

sys.path.insert(0, str(REPO))


def _load(name, path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SCA = _load("vsca", V / "tools" / "sca.py")
VLEX = _load("vlex", V / "tools" / "lexicon.py")
COV = _load("vcov", V / "tools" / "coverage.py")


def lexicon():
    with open(V / "lexicon" / "lexicon.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(r):
    return int(r["id"][1:]) if r["id"][1:].isdigit() else 0


def _line(r):
    return f"{{{r['key']}}} {r['vulcan']}: {r['gloss']} ({r['pos']})"


# ---------- items ----------
def sound_items(rows, rng, n=16):
    laws = []
    for b in ("ceremonial", "vulcan", "romulan"):
        info = SCA.RULES["branches"][b]
        head = {"ceremonial": "Classical / Ceremonial Vulcan (from Proto-Vulcan)",
                "vulcan": "Standard Vulcan: first ALL the Classical laws above, in order, then these",
                "romulan": "Romulan (from Proto-Vulcan directly, not from Classical)"}[b]
        laws.append(head + ":")
        laws += [f"  {r['id']}: /{r['pattern']}/ -> {r['replace']}   ({r['note']})" for r in info["rules"]]
    rules = ("Sound laws are ordered regular-expression rewrites applied to the whole word, one after another "
             "($1 is the first group). " + "\n".join(laws))
    pool = [r for r in rows if r["kind"] in ("core", "anchor") and r["proto"] and not r["proto"].startswith("R:")
            and " " not in r["proto"] and "-" not in r["proto"]]
    changed = [r for r in pool if len(SCA.apply(r["proto"], "romulan", True)[1][0]) > 2
               or SCA.apply(r["proto"], "vulcan") != r["proto"]]
    plain = [r for r in pool if r not in changed]
    pick = rng.sample(changed, n - 4) + rng.sample(plain, 4)
    rng.shuffle(pick)
    out = []
    for i, r in enumerate(pick):
        gold = [SCA.apply(r["proto"], "vulcan"), SCA.apply(r["proto"], "romulan")]
        out.append({"id": f"sound-{i + 1:02d}", "family": "sound", "system": rules,
                    "prompt": f"Proto-Vulcan *{r['proto']}. Apply the laws. Give the Standard Vulcan form and the "
                              "Romulan form.\nAnswer on one line exactly: ANSWER: <standard> | <romulan>",
                    "gold": gold})
    return out


def _shape_rules():
    P = VLEX.P
    return ("Proto-Vulcan roots. Sounds (written units): " + " ".join(P["units"]) + ". Vowels: " +
            " ".join(sorted(P["vowels"])) + ". A root: may start with one consonant or one of these clusters: " +
            " ".join(P["onset_clusters"]) + "; has at least one vowel; never has more than two consonants together "
            "after the first vowel (the glottal stop ʼ does not count); may end in a vowel or in one of these single "
            "consonants: " + " ".join(P["finals"]) + "; never ends in a consonant cluster; never starts with a glottal "
            "stop. Units are read greedily: kh, sh, zh, th, lh and kʼ tʼ pʼ are one sound each.")


def shape_items(rows, rng, n=16):
    real = [r["proto"] for r in rows if r["kind"] == "core" and r["proto"] and VLEX.shape_ok(r["proto"])[0]]
    legal, illegal, seen = [], [], set()
    vowels = sorted(VLEX.P["vowels"])
    muts = [lambda w: "ng" + w, lambda w: w + "kt", lambda w: "ʼ" + w, lambda w: w + "b",
            lambda w: w[:2] + "str" + w[2:], lambda w: "rk" + w, lambda w: w + "rst", lambda w: w + "ng"]
    while len(legal) < n // 2 or len(illegal) < n // 2:
        w = rng.choice(real)
        if rng.random() < 0.5:
            v = rng.choice(vowels)
            cand = re.sub(r"(ee|oo|ei|ai|au|uh|[aeiou])", v, w, count=1)
        else:
            cand = rng.choice(muts)(w)
        if cand in seen:
            continue
        seen.add(cand)
        ok = VLEX.shape_ok(cand)[0]
        (legal if ok else illegal).append(cand) if len(legal if ok else illegal) < n // 2 else None
    words = legal + illegal
    rng.shuffle(words)
    return [{"id": f"shape-{i + 1:02d}", "family": "shape", "system": _shape_rules(),
             "prompt": f"Is *{w} a legal Proto-Vulcan root?\nAnswer on one line exactly: ANSWER: legal  or  "
                       "ANSWER: illegal", "gold": "legal" if w in legal else "illegal"} for i, w in enumerate(words)]


def endings(rows):
    """The word-building endings: pieces the dictionary fuses with + (nearly) every time it uses them."""
    plus, minus = {}, {}
    for r in rows:
        for j, k in re.findall(r"([+-]?)\{([^}]+)\}", r["parts"]):
            d = plus if j == "+" else minus
            d[k] = d.get(k, 0) + 1
    return {k for k, n in plus.items() if n >= 2 and n >= 4 * minus.get(k, 0)}


def build_items(rows, rng, n=16):
    keys = {r["key"]: r for r in rows}
    ends = endings(rows)
    pool = [r for r in rows if r["kind"] == "compound" and 1500 < _num(r) < 4600 and r["vulcan"]
            and 2 <= len(re.findall(r"\{([^}]+)\}", r["parts"])) <= 3
            and all(k in keys for k in re.findall(r"\{([^}]+)\}", r["parts"]))]
    roots = [r for r in rows if r["kind"] in ("core", "anchor") and r["vulcan"] and r["pos"] in ("noun", "verb", "adjective")]
    end_lines = "\n".join(_line(keys[k]) for k in sorted(ends) if k in keys)
    out = []
    for i, r in enumerate(rng.sample(pool, n)):
        gold = re.findall(r"\{([^}]+)\}", r["parts"])
        words = set(re.findall(r"[a-z]+", r["gloss"].lower())) - STOP
        near = [x for x in rows if x["key"] not in gold and x["key"] != r["key"] and x["vulcan"] and x["kind"] != "compound"
                and words & set(re.findall(r"[a-z]+", x["gloss"].lower()))]
        offer = [keys[k] for k in gold if k not in ends] + rng.sample(near, min(8, len(near))) + rng.sample(roots, 12)
        offer = list({x["key"]: x for x in offer if x["key"] not in ends}.values())
        rng.shuffle(offer)
        out.append({"id": f"build-{i + 1:02d}", "family": "build",
                    "system": "Vulcan builds new words from older ones: no new roots. Join words and bound words with "
                              "- ; fuse a word-building ending with + . Write each piece as {key}. Example: "
                              "{learn}-{ve} 'learning one, student'; {learn}+{place-suf} 'school'. Endings that fuse "
                              "with +:\n" + end_lines,
                    "prompt": f"Build a Vulcan word meaning \"{r['gloss']}\" ({r['pos']}) from these words only (and "
                              "the endings above):\n" + "\n".join(_line(x) for x in offer) +
                              "\nAnswer on one line exactly: ANSWER: {key}-{key}+{ending}",
                    "gold": r["parts"], "offer": [x["key"] for x in offer]})
    return out


def reuse_items(rows, rng, n=12):
    from utp.core import llm
    audit, _ = COV.audit()
    keys = {r["key"]: r for r in rows}
    reuse = [c for c in audit if c["key"] in COV.COVERED_BY and not COV.COVERED_BY[c["key"]][1].startswith("built in")
             and COV.COVERED_BY[c["key"]][0] in keys]
    skip = [c for c in audit if c["mark"] == "skip"]
    new = [c for c in audit if c["mark"] == "add" and c["field"] in ("kinship", "the-body", "modern-world", "animals",
                                                                       "basic-actions-and-technology")]
    picks = [(c, "reuse " + COV.COVERED_BY[c["key"]][0]) for c in rng.sample(reuse, n // 3)] + \
            [(c, "skip") for c in rng.sample(skip, n // 3)] + [(c, "new") for c in rng.sample(new, n - 2 * (n // 3))]
    rng.shuffle(picks)
    out = []
    for i, (c, gold) in enumerate(picks):
        cands = [r for r in llm.lookup(rows, c["gloss"], "vulcan", 6) if r.get("vulcan")][:6]
        if gold.startswith("reuse") and keys[gold[6:]] not in cands:
            cands = cands[:5] + [keys[gold[6:]]]
            rng.shuffle(cands)
        out.append({"id": f"reuse-{i + 1:02d}", "family": "reuse",
                    "system": "You keep the Vulcan dictionary. Vulcan is a hot desert world; Vulcans eat no meat; Earth "
                              "animals, plants, customs and institutions with no Vulcan counterpart are skipped. A "
                              "meaning an existing word already carries (even under another gloss) is reused, not "
                              "built again.",
                    "prompt": f"Meaning: \"{c['gloss']}\" ({c['pos']}): {c['definition'][:220]}\nClosest dictionary "
                              "words:\n" + ("\n".join(_line(r) for r in cands) or "(none)") +
                              "\nAnswer on one line exactly, one of: ANSWER: reuse <key>  |  ANSWER: new  |  "
                              "ANSWER: skip", "gold": gold})
    return out


def _grammar():
    text = (V / "docs" / "grammar.md").read_text(encoding="utf-8")
    return "Vulcan grammar (summary):\n" + "\n".join(text.splitlines()[:40])[:5000]


def _sentence_help(rows, template, rng):
    keys = {r["key"]: r for r in rows}
    used = [keys[k] for k in dict.fromkeys(re.findall(r"\{([^}]+)\}", template)) if k in keys]
    extra = rng.sample([r for r in rows if r["vulcan"] and r["kind"] != "compound"], 6)
    lines = list({r["key"]: r for r in used + extra}.values())
    rng.shuffle(lines)
    return "Dictionary excerpt:\n" + "\n".join(f"{r['vulcan']}: {r['gloss']} ({r['pos']})" for r in lines)


def phrase_items(rows, rng, n=10):
    with open(V / "corpus" / "phrasebook.csv", newline="", encoding="utf-8") as f:
        book = [p for p in csv.DictReader(f) if p["lang"] == "v" and "canon" not in (p["notes"] or "").lower()
                and 3 <= len(p["vulcan"].split()) <= 8 and p["english"]]
    pick = rng.sample(book, 2 * n)
    from utp.core.pack import Pack
    from utp.core import interlingua as I
    pack = Pack("vulcan")
    for p in pick:                    # today's render, not the stored text (corpus/phrasebook.csv keeps older spellings)
        p["vulcan"] = I.realize(pack, p["template"])
    out = []
    for i, p in enumerate(pick[:n]):
        out.append({"id": f"translate-{i + 1:02d}", "family": "translate", "system": _grammar(),
                    "prompt": _sentence_help(rows, p["template"], rng) + f"\n\nTranslate into Standard Vulcan: "
                              f"\"{re.sub(r'^[(][^)]*[)] *', '', p['english'])}\"\n"
                              "Answer on one line exactly: Translation: <Vulcan>", "gold": p["vulcan"]})
    for i, p in enumerate(pick[n:]):
        out.append({"id": f"read-{i + 1:02d}", "family": "read", "system": _grammar(),
                    "prompt": _sentence_help(rows, p["template"], rng) + f"\n\nTranslate into English: \"{p['vulcan']}\"\n"
                              "Answer on one line exactly: ANSWER: <English>",
                    "gold": re.sub(r"^[(][^)]*[)] *", "", p["english"])})
    return out


def stack_items():
    from utp.core.pack import Pack
    from utp.core import expand as X
    pack = Pack("vulcan")
    rows = pack.rows()
    out = []
    for i, topic in enumerate(["kinship and the household", "the modern world: machines and services"]):
        out.append({"id": f"batch-{i + 1:02d}", "family": "batch", "topic": topic, "n": 8,
                    "messages": X.batch_prompt(pack, rows, topic, 8, "")})
    for i, topic in enumerate(["travel, water and weather in the desert", "buying food and water at the market"]):
        out.append({"id": f"sentences-{i + 1:02d}", "family": "sentences", "topic": topic, "n": 5,
                    "messages": X.sentence_prompt(pack, rows, topic, 5)})
    return out


def items():
    rows = lexicon()
    rng = random.Random(SEED)
    return (sound_items(rows, rng) + shape_items(rows, rng) + build_items(rows, rng) + reuse_items(rows, rng) +
            phrase_items(rows, rng) + stack_items())


# ---------- scoring ----------
def _answer(text, label="ANSWER"):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    m = re.findall(rf"{label}\s*:\s*(.+)", text, re.I)
    return (m[-1] if m else text.strip().splitlines()[-1] if text.strip() else "").strip().strip("*`\"' ")


def _norm(s):
    return re.sub(r"[^\w' -]", "", s.lower().replace("’", "'").replace("ʼ", "'")).strip()


def _f1(a, b, stem=False):
    def toks(s):
        t = [w for w in re.findall(r"[\w']+", s.lower()) if w not in STOP] if stem else _norm(s).split()
        return [re.sub(r"(ing|ed|es|s)$", "", w) if stem and len(w) > 4 else w for w in t]
    x, y = toks(a), toks(b)
    if not x or not y:
        return 0.0
    common = sum(min(x.count(w), y.count(w)) for w in set(x))
    if not common:
        return 0.0
    p, r = common / len(x), common / len(y)
    return 2 * p * r / (p + r)


def _json(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i, ch in enumerate(text[start:], start):
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if depth == 0:
            try:
                return json.loads(text[start:i + 1])
            except ValueError:
                return None
    return None


def score_item(item, text, ctx):
    fam = item["family"]
    if fam == "sound":
        parts = [_norm(p) for p in _answer(text).lstrip("*").split("|")]
        gold = [_norm(g) for g in item["gold"]]
        got = sum(1 for a, b in zip(parts, gold) if a.lstrip("*") == b)
        return 100 * got / 2, ""
    if fam == "shape":
        a = _answer(text).lower()
        said = "illegal" if "illegal" in a or "not legal" in a else "legal" if "legal" in a else "?"
        return (100.0 if said == item["gold"] else 0.0), said
    if fam == "build":
        a = _answer(text).replace(" ", "")
        toks = re.findall(r"([+-]?)\{([^}]+)\}", a)
        if not toks:
            return 0.0, "no {key} parts"
        allowed = set(item["offer"]) | ctx["ends"]
        why = [f"{k} not offered" for _, k in toks if k not in allowed]
        why += [f"{k} must fuse with +" for j, k in toks[1:] if k in ctx["ends"] and j != "+"]
        why += [f"{k} is a word: join with -" for j, k in toks[1:] if k not in ctx["ends"] and j == "+"]
        valid = not why
        gold = set(re.findall(r"\{([^}]+)\}", item["gold"]))
        got = {k for _, k in toks}
        jacc = len(gold & got) / len(gold | got)
        return (40 if valid else 0) + 60 * jacc, "; ".join(why)
    if fam == "reuse":
        a = _answer(text).lower().replace("{", "").replace("}", "")
        g = item["gold"]
        if g.startswith("reuse"):
            if not a.startswith("reuse"):
                return 0.0, a
            return (100.0 if a.split()[-1] == g.split()[-1] else 60.0), a
        return (100.0 if a.startswith(g) else 0.0), a
    if fam == "translate":
        a = _answer(text, "Translation")
        if _norm(a).rstrip(" .?!") == _norm(item["gold"]).rstrip(" .?!"):
            return 100.0, ""
        return 80 * _f1(a, item["gold"]), a
    if fam == "read":
        return 100 * _f1(_answer(text), item["gold"], stem=True), ""
    if fam == "batch":
        from utp.core import expand as X
        ans = _json(text)
        if not isinstance(ans, dict):
            return 0.0, "no JSON"
        entries = ans.get("entries", [])[: item["n"] * 2]
        checked = X.validate(ctx["pack"], ctx["rows"], [e for e in entries if isinstance(e, dict)], item["topic"], None)
        kept = [r for r in checked if r.get("status") == "proposed"]
        good = [r for r in kept if r.get("kind") == "compound"]
        why = sorted({r["why"].split(";")[0] for r in checked if r.get("why")})[:4]
        return 100 * min(len(good), item["n"]) / item["n"], \
            f"{len(good)} built words kept, {len(kept) - len(good)} new roots, {len(checked) - len(kept)} rejected " \
            + ("(" + " / ".join(why) + ")" if why else "")
    if fam == "sentences":
        from utp.core import expand as X
        ans = _json(text)
        if not isinstance(ans, dict):
            return 0.0, "no JSON"
        ok, bad = X._check_sentences(ctx["pack"], item["topic"], ans, item["n"])
        return 100 * min(len(ok), item["n"]) / item["n"], f"{len(ok)} pass, {len(bad)} fail"
    return 0.0, "unknown family"


def _form_map(rows, only=None):
    """Vulcan spelling -> key, for spellings that belong to one key only (among `only`, if given)."""
    seen = {}
    for r in rows:
        if r["vulcan"] and (only is None or r["key"] in only):
            seen.setdefault(_norm(r["vulcan"]), set()).add(r["key"])
    return {f: next(iter(k)) for f, k in seen.items() if len(k) == 1}


def _to_keys(parts, keys, forms):
    """Rewrite parts written with spellings or bare keys ("t'hy'la+ve") into {key} pieces. Keys may hold hyphens,
    so the longest run of pieces that names a key or a spelling wins."""
    bits = re.split(r"([+-])", re.sub(r"[{}\s]", "", parts))
    out, i = [], 0
    while i < len(bits):
        if bits[i] in ("+", "-", ""):
            out.append(bits[i]); i += 1; continue
        for j in range(len(bits) - 1, i - 1, -2):
            span = "".join(bits[i:j + 1])
            if "+" in bits[i:j + 1]:
                continue
            k = span if span in keys else forms.get(_norm(span))
            if k:
                out.append("{" + k + "}"); i = j + 1; break
        else:
            out.append("{" + bits[i] + "}"); i += 1
    return "".join(out)


def forgive(item, text, ctx):
    """The same answer with Vulcan spellings mapped back to their keys: a model that writes {kaun} for {new} knows the
    word but slipped on the format. Only build, reuse and batch answers change."""
    if item["family"] == "reuse":
        a = _answer(text).lower().replace("{", "").replace("}", "").split()
        if len(a) >= 2 and a[0] == "reuse" and a[-1] not in ctx["keys"] and ctx["forms"].get(_norm(a[-1])):
            return "ANSWER: reuse " + ctx["forms"][_norm(a[-1])]
        return text
    if item["family"] == "build":
        allowed = set(item["offer"]) | ctx["ends"]
        a = _answer(text).replace(" ", "")
        if not re.search(r"\{[^}]+\}", a):
            return text
        return "ANSWER: " + _to_keys(a, allowed, _form_map(ctx["lex"], allowed))
    if item["family"] == "batch":
        ans = _json(text)
        if not isinstance(ans, dict):
            return text
        for e in ans.get("entries", []):
            if isinstance(e, dict) and isinstance(e.get("parts"), str) and e["parts"].strip():
                e["parts"] = _to_keys(e["parts"], ctx["keys"], ctx["forms"])
        return json.dumps(ans, ensure_ascii=False)
    return text


def rescore():
    """Add the forgiving score (spellings mapped back to keys) to every saved model result."""
    ctx, its = context(), {it["id"]: it for it in items()}
    done = []
    for path in sorted(OUT.glob("*.json")):
        res = json.loads(path.read_text(encoding="utf-8"))
        if res.get("kind") == "embedding" or not res.get("items"):
            continue
        fams = {}
        for s in res["items"]:
            it = its.get(s["id"])
            sc = s["score"]
            if it and it["family"] in ("build", "reuse", "batch"):
                sc = max(sc, score_item(it, forgive(it, s.get("answer", ""), ctx), ctx)[0])
            fams.setdefault(s["family"], []).append(sc)
        table = {f: round(sum(v) / len(v), 1) for f, v in fams.items()}
        res["forgiving"] = {"overall": round(sum(table.values()) / len(table), 1), "families": table}
        path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        done.append((res["name"], res["overall"], res["forgiving"]["overall"]))
    return done


def context():
    from utp.core.pack import Pack
    pack = Pack("vulcan")
    rows = lexicon()
    return {"pack": pack, "rows": pack.rows(), "ends": endings(rows), "lex": rows,
            "keys": {r["key"] for r in rows}, "forms": _form_map(rows)}


def summarize(name, scored, meta=None):
    fams = {}
    for s in scored:
        fams.setdefault(s["family"], []).append(s)
    table = {f: {"score": round(sum(s["score"] for s in v) / len(v), 1), "items": len(v),
                 "seconds": round(sum(s.get("seconds", 0) for s in v), 1)} for f, v in fams.items()}
    overall = round(sum(t["score"] for t in table.values()) / len(table), 1) if table else 0
    return {"name": name, "date": time.strftime("%Y-%m-%d"), "overall": overall, "families": table,
            "items": scored, **(meta or {})}


def save(result):
    OUT.mkdir(exist_ok=True)
    path = OUT / (re.sub(r"[^\w.-]+", "_", result["name"]) + ".json")
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def score_answers(answers, name, meta=None):
    ctx = context()
    scored = []
    for item in items():
        text = answers.get(item["id"], "")
        s, note = score_item(item, text, ctx)
        scored.append({"id": item["id"], "family": item["family"], "score": round(s, 1), "note": note,
                       "answer": text if item["family"] not in ("batch", "sentences") else text[:4000]})
    return summarize(name, scored, meta)


# ---------- running a model ----------
BUDGET = {"short": 4096, "long": 16384}        # tokens per answer, thinking included
THINK_BUDGET = {"short": 8192, "long": 16384}  # working through the sound laws takes a thinking model 3,000+ tokens
CONTEXT = 24576                                # the batch prompts are about 10,000 tokens


def _ollama(model, msgs, budget, think):
    """Ollama's own chat endpoint: it caps thinking with the answer (num_predict) and takes a context size.
    Without thinking the answer is greedy (temperature 0). With thinking, greedy decoding loops (gemma4 re-checked
    the same letters until it ran out of tokens on every item), and the model makers advise against it, so the
    model's own sampling settings are kept, with a fixed seed."""
    import urllib.request
    opts = {"num_predict": budget, "num_ctx": CONTEXT}
    opts.update({"seed": SEED} if think else {"temperature": 0})
    body = {"model": model.model, "messages": msgs, "stream": False, "options": opts}
    if think is not None:
        body["think"] = think
    base = re.sub(r"/v1/?$", "", model.url)
    req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        d = json.loads(r.read())
    m = d.get("message", {})
    return m.get("content", "") or "", {"tokens": d.get("eval_count", 0), "thinking_chars": len(m.get("thinking") or ""),
                                        "prompt_tokens": d.get("prompt_eval_count", 0),
                                        "hit_budget": d.get("done_reason") == "length"}


def run(connection, model_name=None, only=None, think=None, log=print):
    """Ask every item of a connection's model (or another model on the same server) and score the answers.
    think: None leaves the model's default, False asks Ollama to skip the thinking step, True asks for it,
    and "low", "medium" or "high" sets a reasoning level (gpt-oss cannot switch thinking off; "low" is its least)."""
    from utp.core.models import Model
    model = Model(connection=connection, model=model_name, role="build")
    labels = {None: "", True: " (thinking)", False: " (no thinking)"}
    name = model.model + (labels[think] if think in labels else f" ({think} reasoning)")
    ctx = context()
    scored = []
    for item in items():
        if only and item["family"] not in only:
            continue
        long = item["family"] in ("batch", "sentences")
        msgs = item.get("messages") or [{"role": "system", "content": item["system"]},
                                        {"role": "user", "content": item["prompt"]}]
        t0, info = time.time(), {}
        try:
            if model.provider == "ollama":
                text, info = _ollama(model, msgs, (THINK_BUDGET if think else BUDGET)["long" if long else "short"], think)
            else:
                text = model.chat(msgs, temperature=0.0, max_tokens=BUDGET["long" if long else "short"])
        except Exception as e:                                  # a model that fails an item scores 0 on it
            text = f"ERROR: {e}"
        secs = time.time() - t0
        s, note = score_item(item, text, ctx)
        if info.get("hit_budget") and not text.strip():
            note = "ran out of tokens while thinking"
        scored.append({"id": item["id"], "family": item["family"], "score": round(s, 1), "note": note,
                       "seconds": round(secs, 1), **info,
                       "answer": text if item["family"] in ("batch", "sentences") else text[:4000]})
        log(f"{item['id']:14} {s:5.1f}  {secs:5.1f}s  {info.get('tokens', '')} tok  {note[:70]}")
    result = summarize(name, scored, {"connection": connection, "provider": model.provider, "url": model.url,
                                      "think": think, "dictionary": len(lexicon())})
    if not only:
        log(f"saved {save(result)}")
    else:
        log(f"overall on {', '.join(only)}: {result['overall']} (partial run: not saved)")
    return result


# ---------- embeddings: the reverse dictionary ----------
def revdict_items(n=120):
    audit, _ = COV.audit()
    rows = {r["key"]: r for r in lexicon()}
    pool = [c for c in audit if c["key"] in rows and c["definition"] and len(c["definition"]) > 25 and rows[c["key"]]["vulcan"]]
    return random.Random(SEED).sample(pool, n), [r for r in rows.values() if r["vulcan"] and r["gloss"]]


def _rank(qv, dv):
    def cos(a, b):
        na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
        return sum(x * y for x, y in zip(a, b)) / (na * nb or 1)
    return sorted(range(len(dv)), key=lambda j: -cos(qv, dv[j]))


def _revdict_score(name, queries, docs, ranks, meta=None):
    r1 = r5 = mrr = 0
    for c, order in zip(queries, ranks):
        pos = next((i for i, j in enumerate(order) if docs[j]["key"] == c["key"]), None)
        if pos is not None:
            r1 += pos == 0
            r5 += pos < 5
            mrr += 1 / (pos + 1)
    n = len(queries)
    res = {"name": name, "date": time.strftime("%Y-%m-%d"), "kind": "embedding", "queries": n, "candidates": len(docs),
           "recall@1": round(100 * r1 / n, 1), "recall@5": round(100 * r5 / n, 1), "mrr": round(mrr / n, 3), **(meta or {})}
    return res


def embed(connection, embed_model, log=print, batch=64):
    from utp.core.models import Model
    model = Model(connection=connection, role="build")
    queries, docs = revdict_items()
    t0 = time.time()
    dv = []
    for i in range(0, len(docs), batch):
        dv += model.embed([f"{d['gloss']} ({d['pos']})" for d in docs[i:i + batch]], embed_model)
        log(f"embedded {min(i + batch, len(docs))}/{len(docs)} glosses")
    qv = model.embed([c["definition"] for c in queries], embed_model)
    secs = time.time() - t0
    res = _revdict_score(f"embed: {embed_model}", queries, docs, [_rank(q, dv)[:20] for q in qv],
                         {"seconds": round(secs, 1), "connection": connection})
    log(json.dumps({k: v for k, v in res.items()}, ensure_ascii=False))
    OUT.mkdir(exist_ok=True)
    (OUT / ("embed_" + re.sub(r"[^\w.-]+", "_", embed_model) + ".json")).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def baseline():
    """The reverse dictionary by word overlap (TF-IDF cosine): the floor any embedding model must beat."""
    queries, docs = revdict_items()
    tok = lambda s: [re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w
                     for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP]
    df = {}
    for d in docs:
        for w in set(tok(d["gloss"])):
            df[w] = df.get(w, 0) + 1
    idf = lambda w: math.log((len(docs) + 1) / (df.get(w, 0) + 1)) + 1
    vec = lambda s: {w: idf(w) * c for w, c in ((w, tok(s).count(w)) for w in set(tok(s)))}
    dvs = [vec(d["gloss"]) for d in docs]

    def cos(a, b):
        num = sum(a[w] * b.get(w, 0) for w in a)
        return num / ((math.sqrt(sum(x * x for x in a.values())) * math.sqrt(sum(x * x for x in b.values()))) or 1)
    ranks = []
    for c in queries:
        q = vec(c["definition"])
        ranks.append(sorted(range(len(docs)), key=lambda j: -cos(q, dvs[j]))[:20])
    res = _revdict_score("baseline: word overlap (no model)", queries, docs, ranks)
    OUT.mkdir(exist_ok=True)
    (OUT / "embed_baseline.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


# ---------- report ----------
def report():
    res = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(OUT.glob("*.json"))]
    def fair(r):
        return r.get("forgiving", {}).get("overall", r["overall"])
    llms = sorted([r for r in res if r.get("kind") != "embedding"], key=lambda r: -fair(r))
    embs = sorted([r for r in res if r.get("kind") == "embedding"], key=lambda r: -r["mrr"])
    lines = ["# Conlang bench results", "", "Written by `python -m utp.eval.bench report`. Method and the model shortlist: "
             "`docs/MODEL_EVAL.md`.", "", "## Language models", "",
             "**Overall** forgives one slip: a Vulcan spelling written where the prompt asks for a dictionary key "
             "(`{kaun}` for `{new}`), which `rescore` maps back. **Strict** is the score as answered. Family scores "
             "are the forgiving ones.", "",
             "| Model | Overall | Strict | " + " | ".join(FAMILIES) + " | Time |",
             "|---|---|---|" + "---|" * len(FAMILIES) + "---|"]
    for r in llms:
        f = r["families"]
        g = r.get("forgiving", {}).get("families", {})
        secs = sum(v.get("seconds", 0) for v in f.values())
        lines.append(f"| {r['name']} | **{fair(r)}** | {r['overall']} | "
                     + " | ".join(str(g.get(x, f.get(x, {}).get("score", "-"))) for x in FAMILIES)
                     + f" | {'%d min' % round(secs / 60) if secs else '-'} |")
    lines += ["", "## Embedding models: the reverse dictionary", "",
              "A concept's definition (from the shared concept list) must find its Vulcan word among every gloss.", "",
              "| Model | Recall@1 | Recall@5 | MRR | Time |", "|---|---|---|---|---|"]
    for r in embs:
        lines.append(f"| {r['name']} | {r['recall@1']} | {r['recall@5']} | {r['mrr']} | "
                     f"{'%d s' % r['seconds'] if r.get('seconds') else '-'} |")
    path = pathlib.Path(__file__).resolve().parent / "RESULTS.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = argv[0]
    if cmd == "prompts":
        out = [{k: v for k, v in it.items() if k not in ("gold", "offer")} for it in items()]
        pathlib.Path(argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(out)} prompts written to {argv[1]}")
    elif cmd == "score":
        answers = json.loads(pathlib.Path(argv[1]).read_text(encoding="utf-8"))
        res = score_answers(answers, argv[2], {"provider": "by hand"})
        print(save(res), res["overall"], {f: v["score"] for f, v in res["families"].items()})
    elif cmd == "run":
        think = {"--think": True, "--no-think": False, "--think=low": "low", "--think=medium": "medium", "--think=high": "high"}
        flags = [x for x in argv if x in think]
        args = [x for x in argv[1:] if x not in think]
        run(args[0], args[1] if len(args) > 1 and args[1] != "-" else None, args[2].split(",") if len(args) > 2 else None,
            think[flags[0]] if flags else None)
    elif cmd == "embed":
        embed(argv[1], argv[2])
    elif cmd == "baseline":
        print(baseline())
    elif cmd == "rescore":
        for name, strict, kind in rescore():
            print(f"{name:45} {strict:5}  forgiving {kind}")
    elif cmd == "report":
        print(report())
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
