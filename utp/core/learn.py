"""Each language's Lab and course, generated into the language's own folder.

  lab/index.html      dictionary, word builder, glosser, sentence builder, tutor, expansion review
  course/index.html   spaced-repetition course: word units by topic, then sentence units
                      (course/sentences.json, written by utp.py sentences)

Both pages carry their data inside, so they open from the file in any browser with no
internet. The tools that need the engine or a model (word builder, glosser, tutor,
expansion) light up when the page is opened through the UTP app (utp/app/server.py),
which serves it on this machine.
"""
import csv
import datetime
import hashlib
import json
import pathlib
import re

from .speech import phonemes

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
SKIP_FIELDS = {"grammar"}


def _rank(pack):
    return {e["id"]: e["rank"] for e in pack.meta.get("eras", [])}


def _std(pack):
    return pack.meta["derivation"]["standard"]


def entries(pack, rows=None):
    rows = rows if rows is not None else pack.rows()
    br = pack.meta["derivation"]["branches"]
    out = []
    for r in rows:
        forms = {b: r.get(b, "") for b in br}
        if not any(forms.values()):
            continue
        out.append({"k": r["key"], "id": r.get("id", ""), "f": forms, "g": r.get("gloss", ""), "p": r.get("pos", ""),
                    "fd": r.get("field", ""), "e": r.get("era", ""), "kind": r.get("kind", ""),
                    "parts": r.get("parts", ""), "r": r.get("reading", "") or r.get("ipa", ""),
                    "rg": r.get("register", ""), "n": (r.get("notes", "") or "")[:300]})
    return out


def _json_for_html(data):
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def known_sentences(pack, limit=40):
    """Sentences the language already has, for the Lab's sentence panel: the course's (written with the Lab),
    else a phrasebook in the language's own folder (Vulcan's corpus/phrasebook.csv, its standard lines)."""
    have = pack.home / "course" / "sentences.json"
    if have.exists():
        try:
            rows = json.loads(have.read_text(encoding="utf-8"))
            return [{"v": s["v"], "en": s.get("en", ""), "topic": s.get("topic", "")} for s in rows if s.get("v")][-limit:]
        except (ValueError, KeyError, TypeError):
            pass
    book = (pack.root / pack.meta["expand"]["cwd"] / "corpus" / "phrasebook.csv") if "expand" in pack.meta else None
    if book and book.exists():
        with open(book, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if (r.get("lang") or "v") == "v" and r.get("vulcan")]
        return [{"v": r["vulcan"], "en": r.get("english", ""), "topic": r.get("category", "")} for r in rows][:limit]
    return []


def build_lab(pack, rows=None):
    from .llm import grammar_card
    out = pack.learning("utp_lab") or pack.learning("lab") or (pack.home / "lab" / "index.html")
    if not pack.buildable and pack.learning("utp_lab"):
        out = pack.learning("utp_lab")
    rows = rows if rows is not None else pack.rows()
    data = {
        "id": pack.id, "language": pack.meta.get("language", pack.name), "std": _std(pack),
        "branches": pack.meta["derivation"]["branches"],
        "labels": {b: pack.laws.data["branches"].get(b, {}).get("label", b) for b in pack.laws.branches},
        "eras": pack.meta.get("eras", []), "entries": entries(pack, rows), "card": grammar_card(pack),
        "laws": {b: [{"id": x.get("id", ""), "note": x.get("note", ""), "era": x.get("era", "")}
                     for x in pack.laws.data["branches"].get(b, {}).get("rules", [])] for b in pack.laws.branches},
        "proto": {"units": pack.laws.proto.get("units", []), "vowels": pack.laws.proto.get("vowels", [])},
        "buildable": pack.buildable, "built": datetime.date.today().strftime("%d %b %Y"),
        "sentences": known_sentences(pack),
    }
    page = (APP / "lab.template.html").read_text(encoding="utf-8").replace("__TITLE__", f"{data['language']} Lab").replace(
        "__DATA__", _json_for_html(data))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def _reading(pack, text):
    out = []
    for tok in re.findall(r"[^\s.,?!:;]+", text):
        ipa = phonemes(pack, tok)[0].replace("ˈ", "") if tok[:1].islower() else ""
        out.append({"w": tok, "parts": [{"s": tok, "st": False, "join": ""}], "ipa": ipa, "f": []})
    return out


def _item(pack, v, en):
    v = v[:1].upper() + v[1:] if re.search(r"[.?!]$", v) else v
    k = "s" if re.search(r"[.?!]$", v) else ("p" if " " in v else "w")
    return {"id": hashlib.sha1((pack.id + v + en).encode()).hexdigest()[:8], "v": v, "en": en, "k": k,
            "read": _reading(pack, v), "gaps": [], "tiles": re.sub(r"[.?!,:;]", "", v).split()}


def course_data(pack, rows=None, per_unit=6, max_units=40):
    rows = rows if rows is not None else pack.rows()
    std, rank = _std(pack), _rank(pack)
    words = [r for r in rows if r.get(std) and r.get("field") not in SKIP_FIELDS and r.get("pos") not in ("suffix", "prefix")]
    words.sort(key=lambda r: (rank.get(r.get("era"), 9), r.get("kind") != "root", r.get("id", "")))
    by_field = {}
    for r in words:
        by_field.setdefault(r.get("field") or "other", []).append(r)
    units = []
    # interleave fields so the first units cover the most basic words of every topic
    queues = sorted(by_field.items(), key=lambda kv: -len(kv[1]))
    seen = set()
    while len(units) < max_units and any(q for _, q in queues):
        for field, q in queues:
            chunk = [r for r in q[:per_unit] if r[std] not in seen]
            del q[:per_unit]
            if len(chunk) < 3 or len(units) >= max_units:
                continue
            seen |= {r[std] for r in chunk}
            n = sum(1 for u in units if u["field"] == field) + 1
            units.append({"id": f"w-{field}-{n}", "title": field.replace("-", " ").capitalize() + (f" {n}" if n > 1 else ""),
                          "field": field, "from": "Words: " + field.replace("-", " "), "level": "foundations",
                          "tip": "Each word comes back for review just before you would forget it.",
                          "items": [_item(pack, r[std], r["gloss"]) for r in chunk], "errors": []})
    sentences_path = pack.home / "course" / "sentences.json"
    sentences = json.loads(sentences_path.read_text(encoding="utf-8")) if sentences_path.exists() else []
    by_topic = {}
    for s in sentences:
        by_topic.setdefault(s.get("topic", "sentences"), []).append(s)
    for topic, ss in by_topic.items():
        for i in range(0, len(ss), per_unit):
            chunk = ss[i:i + per_unit]
            units.append({"id": f"s-{re.sub(r'[^a-z0-9]+', '-', topic.lower())}-{i // per_unit + 1}",
                          "title": topic.capitalize() + (f" {i // per_unit + 1}" if len(ss) > per_unit else ""),
                          "from": "Sentences: " + topic, "level": "conversation",
                          "tip": "Every sentence was rendered by the language's own grammar from a meaning frame.",
                          "items": [_item(pack, s["v"], s["en"]) for s in chunk], "errors": []})
    for u in units:
        u.pop("field", None)
    return {"levels": [{"id": "foundations", "title": "Words", "about": "The core vocabulary, oldest and most basic first."},
                       {"id": "conversation", "title": "Sentences",
                        "about": "Sentences made with utp.py sentences or the Lab's Sentences tab."}],
            "units": units, "stories": [], "built": datetime.date.today().strftime("%d %b %Y"), "lexiconSize": len(rows)}


def build_course(pack, rows=None):
    out = pack.learning("course") or (pack.home / "course" / "index.html")
    if not pack.buildable:
        return None                               # Vulcan has its own course (vulcan-conlang/tools/build_course.py)
    data = course_data(pack, rows)
    lang = pack.meta.get("language", pack.name)
    page = (APP / "course.template.html").read_text(encoding="utf-8").replace("__TITLE__", f"{lang} Course").replace(
        "__STORE__", f"utp-course-{pack.id}-v1").replace("__DATA__", _json_for_html(data))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def build_all(pack, rows=None):
    rows = rows if rows is not None else pack.rows()
    return [p for p in (build_lab(pack, rows), build_course(pack, rows), build_etymology(pack, rows)) if p]


# ---------- the etymology Lab: every language, from its own files (the standard counterpart of the Vuhlkansu Lab) ----------
def etymology_path(pack):
    rel = pack.meta.get("learning", {}).get("etymology")
    return (pack.home / rel).resolve() if rel else pack.home / "lab" / "etymology.html"


def _attested_rows(pack):
    """Attested words: the Workshop's audit, or a language's own canon corpus (Vulcan: corpus/canon.csv)."""
    from .workshop import read_attested
    rows = read_attested(pack)
    if rows:
        return ([{k: r.get(k, "") for k in ("form", "gloss", "kind", "tier", "source", "cite", "status")} for r in rows],
                "From the Workshop's audit: each word found in a source, checked against the passage it cites.")
    if "expand" in pack.meta:
        canon = (pack.root / pack.meta["expand"]["cwd"]).resolve() / "corpus" / "canon.csv"
        if canon.exists():
            with open(canon, newline="", encoding="utf-8") as f:
                out = [{"form": r.get("form", ""), "gloss": r.get("gloss", ""), "kind": r.get("type", ""),
                        "tier": r.get("maker_layer", ""), "source": r.get("source", ""), "cite": "",
                        "status": r.get("proposed_stage", "")} for r in csv.DictReader(f)]
            return out, "From the language's own canon corpus: every word used on screen or in the licensed books, with who made it."
    return [], "No attested words yet: the Workshop's Audit step finds the words a language's sources already use."


def _concepts(pack):
    """Words that resist translation: <language>/concepts.csv, or the language's own corpus (Vulcan's)."""
    paths = [pack.home / "concepts.csv"]
    if "expand" in pack.meta:
        paths.append((pack.root / pack.meta["expand"]["cwd"]).resolve() / "corpus" / "concepts.csv")
    for p in paths:
        if p.exists():
            with open(p, newline="", encoding="utf-8") as f:
                return [{"term": r.get("term", ""), "range": r.get("semantic_range", "") or r.get("domain", ""),
                         "why": r.get("why_it_resists_translation", "") or r.get("notes", ""),
                         "parallels": r.get("earth_parallels", "")} for r in csv.DictReader(f) if r.get("term")]
    return []


def etymology_data(pack, rows=None):
    import collections
    from .quality import sounds
    from .workshop import read_decisions
    rows = rows if rows is not None else pack.rows()
    br, std = pack.meta["derivation"]["branches"], _std(pack)
    words = []
    for r in rows:
        forms = {b: r.get(b, "") for b in br}
        if not any(forms.values()):
            continue
        words.append({"k": r["key"], "f": forms, "g": r.get("gloss", ""), "p": r.get("pos", ""), "fd": r.get("field", ""),
                      "e": r.get("era", ""), "kind": r.get("kind", ""), "parts": r.get("parts", ""), "pr": r.get("proto", ""),
                      "rg": r.get("register", ""), "src": (r.get("source", "") or "")[:160], "n": (r.get("notes", "") or "")[:300]})
    reach = {b: collections.Counter() for b in pack.laws.branches}
    for w in words:
        if w["pr"]:
            for b in pack.laws.branches:
                try:
                    _, traces = pack.laws.apply(w["pr"], b, trace=True)
                except Exception:
                    continue
                for steps in traces:
                    for s in steps[1:]:
                        reach[b][s.split(":", 1)[0]] += 1
    attested, attested_from = _attested_rows(pack)
    decisions, design = [], ""
    if (pack.home / "design" / "decisions.json").exists():
        decisions = [{"question": q["question"], "status": q["status"], "answer": q.get("answer", ""), "reason": q.get("reason", "")}
                     for q in read_decisions(pack)["questions"]]
    elif (pack.home / "DESIGN.md").exists():
        design = (pack.home / "DESIGN.md").read_text(encoding="utf-8")[:6000]
    references = []                                    # the language's published reference pages (sources/public)
    for p in sorted((pack.home / "sources" / "public").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        head = re.search(r"^#\s+(.+)", text, re.M)
        body = [b.strip() for b in re.split(r"\n\s*\n", re.sub(r"^#.*$", "", text, flags=re.M)) if b.strip() and not b.strip().startswith(("|", "-", "*", ">"))]
        references.append({"title": head.group(1).strip() if head else p.stem, "file": f"sources/public/{p.name}",
                           "excerpt": (body[0] if body else "")[:600]})
    eras = [e["id"] if isinstance(e, dict) else e for e in sorted(pack.meta.get("eras", []), key=lambda e: e.get("rank", 0) if isinstance(e, dict) else 0)]
    era_n = collections.Counter(w["e"] for w in words if w["e"])
    freq, example, lengths, total = collections.Counter(), {}, collections.Counter(), 0
    for w in sorted(words, key=lambda w: len(w["f"].get(std) or "")):
        f = w["f"].get(std) or ""
        if not f or " " in f:
            continue
        s = sounds(pack, f)
        lengths[len(s)] += 1
        for ph in s:
            freq[ph] += 1
            total += 1
            example.setdefault(ph, (f, w["g"]))
    return {
        "id": pack.id, "language": pack.meta.get("language", pack.name), "std": std, "branches": br,
        "labels": {b: pack.laws.data["branches"].get(b, {}).get("label", b) for b in br}, "eras": eras,
        "built": datetime.date.today().strftime("%d %b %Y"), "words": words,
        "laws": {"branches": pack.laws.data.get("branches", {}), "tests": pack.laws.data.get("tests", []),
                 "proto": pack.laws.data.get("proto", {})},
        "reach": {b: dict(c) for b, c in reach.items()},
        "attested": attested, "attested_from": attested_from,
        "culture": {"decisions": decisions, "design": design, "concepts": _concepts(pack), "references": references,
                    "fields": collections.Counter(w["fd"] for w in words if w["fd"]).most_common(40),
                    "eras": [(e, era_n[e]) for e in eras if era_n[e]] + [(e, n) for e, n in era_n.items() if e not in eras]},
        "sounds": {"freq": [{"s": ph, "pct": round(100 * n / max(total, 1), 1), "ex": example[ph][0], "exg": example[ph][1]}
                            for ph, n in freq.most_common()],
                   "lengths": [(str(k), lengths[k]) for k in sorted(lengths)]},
    }


def build_etymology(pack, rows=None):
    """<language>/lab/etymology.html: the language's history, laws, sources and people, from its own files."""
    lab = (APP / "lab.template.html").read_text(encoding="utf-8")
    style = lab[lab.index("<style>"):lab.index("</style>") + len("</style>")]
    theme = lab[lab.rindex("<script>"):lab.rindex("</script>") + len("</script>")]
    data = etymology_data(pack, rows)
    page = ((APP / "etymology.template.html").read_text(encoding="utf-8")
            .replace("__STYLE__", style).replace("__THEME__", theme)
            .replace("__TITLE__", f"{data['language']} Etymology Lab").replace("__DATA__", _json_for_html(data)))
    out = etymology_path(pack)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
