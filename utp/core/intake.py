"""Taking in a canon language: reverse-engineering a language that already exists in its sources (Klingon, say),
the same way for every one (utp/METHOD.md, "Taking in a canon language").

A canon language starts empty (`utp.py new <name> --canon`): nothing invented before its attested words are in.
Then, each step recorded in the language's history and undoable like every other:

  import_words(pack, text, ...)   a word list (pasted or a file: "form <tab> meaning", CSV, "form = meaning", ...)
                                  joins audit/attested.csv. Each word is looked for in the language's library and
                                  cited to the passage that has it, spelled exactly (canon spellings can be
                                  case-sensitive: q and Q); a word no source has is kept as doubtful.
  inventory(pack, units)          the sound system as the attested words show it: which letter groups act as one
                                  sound, the vowels, which clusters start and end words, the word shapes. A report
                                  to confirm, not a guess written anywhere.
  accept_inventory(pack, ...)     the confirmed inventory becomes the proto-language's sounds (sound_laws.json) and
                                  the shapes the generator uses, so any new root sounds like the canon ones.
  adopt(pack)                     attested words join the dictionary exactly as attested (proto-form = the attested
                                  form; the build reproduces it and its E6 check proves it).
  coverage(pack)                  which everyday meanings (the shared concept list, tier by tier) the language has,
                                  and the gaps: grow only those, from its own words first.

Material from canon sources belongs to its makers: a canon language's folder is private in git by default
(its .gitignore), and its library is private as always. Publish only what is yours.
"""
import collections
import csv
import io
import re

from . import workshop as W
from .builder import CONCEPTS

SPLIT = re.compile(r"\t|\s+[=—–:]\s+|\s+-\s+")
APOS = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})
DIGRAPHS = {"ch", "sh", "zh", "th", "kh", "gh", "ng", "tlh", "ts", "dz", "ph", "qh", "dh", "bh", "rh", "hl", "lh", "ny", "ll"}


def _clean(form):
    return (form or "").translate(APOS).strip().strip(".,;")


def parse_wordlist(text):
    """[{form, gloss, pos, notes}] from a pasted list or a CSV with a header (form/word, gloss/meaning/english, pos)."""
    text = (text or "").strip()
    if not text:
        return []
    first = text.splitlines()[0].lower()
    if any(h in first for h in ("form", "word")) and any(h in first for h in ("gloss", "meaning", "english")):
        out = []                                  # a table with a header row: comma- or tab-separated
        for r in csv.DictReader(io.StringIO(text), delimiter="\t" if "\t" in first else ","):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            form = r.get("form") or r.get("word") or ""
            gloss = r.get("gloss") or r.get("meaning") or r.get("english") or ""
            if form:
                out.append({"form": _clean(form), "gloss": gloss, "pos": r.get("pos", ""), "notes": r.get("notes", "")})
        return out
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in SPLIT.split(line, maxsplit=3) if p.strip()]
        if len(parts) == 1 and "," in line:
            parts = [p.strip() for p in line.split(",", 2)]
        out.append({"form": _clean(parts[0]), "gloss": parts[1] if len(parts) > 1 else "",
                    "pos": parts[2] if len(parts) > 2 else "", "notes": parts[3] if len(parts) > 3 else ""})
    return [r for r in out if r["form"]]


def _find(src, form):
    """(cite, how) for the first library passage that has the form: exactly, or only ignoring case."""
    loose = None
    pat = re.compile(r"(?<![\w'])" + re.escape(form) + r"(?![\w'])")
    for hit in src.search(form, k=25):
        text = hit.get("text", "").translate(APOS)
        if pat.search(text):
            return hit["id"], hit
        if not loose and re.search(pat.pattern, text, re.I):
            loose = (hit["id"], hit)
    return (loose[0], dict(loose[1], loose=True)) if loose else (None, None)


def import_words(pack, text, tier="canon", kind="word", source=""):
    """Add a word list to the attested words, each cited to the library passage that has it. Returns a report."""
    from .library import Sources
    rows = W.read_attested(pack)
    have = {(_clean(r["form"]), r["kind"]) for r in rows}
    std = pack.meta["derivation"]["standard"]
    words, added, doubtful, skipped, loose = parse_wordlist(text), [], [], [], []
    src = Sources(pack.home, include_shared=False)
    try:
        for w in words:
            if (w["form"], kind) in have:
                skipped.append(w["form"])
                continue
            cite, hit = _find(src, w["form"])
            row = {k: "" for k in W.ATTESTED}
            row.update({"form": w["form"], "gloss": w["gloss"], "pos": w["pos"], "kind": kind, "branch": std,
                        "tier": (hit or {}).get("tier") or tier, "source": (hit or {}).get("title") or source,
                        "cite": cite or "", "confidence": "high" if cite and not (hit or {}).get("loose") else "low",
                        "status": "attested" if cite else "doubtful",
                        "notes": "; ".join(x for x in (w["notes"],
                                                       "found only with other capital letters (perhaps at the start of a sentence): check the spelling" if (hit or {}).get("loose") else "",
                                                       "" if cite else f"not found in the library (from: {source or 'an imported list'})") if x)})
            rows.append(row)
            have.add((w["form"], kind))
            (added if cite else doubtful).append(w["form"])
            if (hit or {}).get("loose"):
                loose.append(w["form"])
    finally:
        src.close()
    W.write_attested(pack, rows)
    return {"read": len(words), "attested": len(added), "doubtful": len(doubtful), "already": len(skipped),
            "case_only": loose[:40], "doubtful_words": doubtful[:60]}


# ---------- the sound system the attested words show ----------
def _attested_forms(pack, kinds=("word", "name", "place", "title")):
    return [_clean(r["form"]) for r in W.read_attested(pack)
            if r["status"] == "attested" and r["kind"] in kinds and r["form"] and " " not in r["form"].strip()]


def _segment(form, units):
    """Longest-match split into units; letters no unit covers come back as themselves, flagged."""
    out, i, bad = [], 0, []
    ordered = sorted(units, key=len, reverse=True)
    while i < len(form):
        u = next((u for u in ordered if form.startswith(u, i)), None)
        if u is None:
            bad.append(form[i])
            u = form[i]
        out.append(u)
        i += len(u)
    return out, bad


def inventory(pack, units=None, vowels=None):
    """What the attested words show about the sounds: a report to confirm (nothing is written)."""
    forms = _attested_forms(pack)
    letters = collections.Counter(ch for f in forms for ch in f)
    vowels = set(vowels or [c for c in letters if c.lower() in "aeiouäëïöüåæøœáéíóúàèìòùâêîôûy" and c != "y"])
    # consonant groups at the edges of words: a group that starts AND ends words is usually one sound
    groups = collections.defaultdict(lambda: collections.Counter())
    for f in forms:
        for m in re.finditer(r"[^" + re.escape("".join(sorted(vowels))) + r"']+", f):
            g = m.group(0)
            if len(g) < 2:
                continue
            where = "initial" if m.start() == 0 else "final" if m.end() == len(f) else "medial"
            for size in (3, 2):
                for i in range(len(g) - size + 1):
                    groups[g[i:i + size]][where] += 1
    candidates = []
    for g, c in groups.items():
        known = g.lower() in DIGRAPHS
        both_edges = c["initial"] >= 2 and c["final"] >= 2
        if known or both_edges:
            candidates.append({"unit": g, "initial": c["initial"], "final": c["final"], "medial": c["medial"],
                               "why": "starts and ends words, as single sounds do" if both_edges else "a common spelling of one sound"})
    longer = {c["unit"]: c for c in candidates if len(c["unit"]) == 3}
    candidates = [c for c in candidates                # tl and lh are only pieces of tlh when they never occur apart
                  if not any(c["unit"] in u and (c["initial"], c["final"]) == (l["initial"], l["final"]) for u, l in longer.items())
                  or len(c["unit"]) == 3]
    candidates.sort(key=lambda c: (-len(c["unit"]), -(c["initial"] + c["final"] + c["medial"])))
    if units is None:
        units = sorted(set(letters) | {c["unit"] for c in candidates if c["initial"] + c["final"] + c["medial"] >= 2})
    shapes, onsets, finals, unknown = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    uses = collections.Counter()
    for f in forms:
        seg, bad = _segment(f, units)
        unknown.update(bad)
        uses.update(seg)
        cv = "".join("V" if (u in vowels or u[:1] in vowels) else "C" for u in seg if u != "'") if seg else ""
        shapes[cv] += 1
        i = 0
        while i < len(seg) and not (seg[i] in vowels or seg[i][:1] in vowels):
            i += 1
        if i >= 2:
            onsets["".join(seg[:i])] += 1
        j = len(seg)
        while j > 0 and not (seg[j - 1] in vowels or seg[j - 1][:1] in vowels):
            j -= 1
        if j < len(seg):
            finals["".join(seg[j:])] += 1
    return {"words": len(forms), "letters": letters.most_common(), "vowels": sorted(vowels), "candidates": candidates[:30],
            "units": sorted(units, key=lambda u: (-uses[u], u)), "uses": dict(uses), "shapes": shapes.most_common(12),
            "onsets": onsets.most_common(30), "finals": finals.most_common(30), "uncovered": unknown.most_common()}


def accept_inventory(pack, units, vowels):
    """The confirmed sounds become the proto-language's inventory and the generator's word shapes, so new roots
    (Grow) sound like the canon words. Returns the inventory as written."""
    import json
    rep = inventory(pack, units, vowels)
    if rep["uncovered"]:
        raise ValueError("these letters are in no unit: " + " ".join(ch for ch, _ in rep["uncovered"][:20]))
    laws_path = W._laws_file(pack)
    laws = json.loads(laws_path.read_text(encoding="utf-8"))
    laws["proto"] = {**laws.get("proto", {}),
                     "about": f"The sounds of {pack.meta.get('language', pack.name)} as its {rep['words']} attested words show them (intake).",
                     "units": sorted(set(units), key=lambda u: (-len(u), u)), "vowels": sorted(set(vowels)),
                     "onset_clusters": [o for o, _ in rep["onsets"]], "finals": sorted({f for f, _ in rep["finals"]} |
                                                                                       {u for u in units if u not in vowels})}
    laws_path.write_text(json.dumps(laws, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    meta_path = pack.dir / "pack.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    total = sum(n for _, n in rep["shapes"]) or 1
    common = [[s, round(100 * n / total)] for s, n in rep["shapes"] if s and n / total >= 0.03][:8]
    if common:
        gen = meta.setdefault("generator", {})
        gen["shapes"] = {k: common for k in ("noun", "verb", "adjective")} | {"short": [s for s in common if len(s[0]) <= 3] or common}
        gen["harsh"] = [u for u in gen.get("harsh", []) if u in units]
        gen["soft"] = [u for u in gen.get("soft", []) if u in units]
    meta.setdefault("phonotactics", {})["max_medial_cluster"] = max([len(o) for o, _ in rep["onsets"]] + [2])
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return laws["proto"]


# ---------- adopting the attested words ----------
def _key(gloss, taken):
    base = re.sub(r"[^a-z0-9]+", "-", re.split(r"[;,(]", gloss.lower())[0]).strip("-")[:40] or "word"
    k, i = base, 2
    while k in taken:
        k, i = f"{base}-{i}", i + 1
    taken.add(k)
    return k


def adopt(pack):
    """Attested words (status attested, kind word) join meanings.csv with their form fixed as attested.
    Returns {"added", "already"}. Rebuild afterwards (the app does)."""
    std = pack.meta["derivation"]["standard"]
    path = pack.dir / pack.meta.get("build", {}).get("meanings", "meanings.csv")
    rows = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    taken = {r["key"] for r in rows}
    present = {_clean(r.get(f"attested_{std}") or r.get("proto") or "") for r in rows}
    era = (pack.meta.get("eras") or [{"id": ""}])[-1]
    era = era.get("id", "") if isinstance(era, dict) else era
    added = 0
    for a in W.read_attested(pack):
        form = _clean(a["form"])
        if a["status"] != "attested" or a["kind"] != "word" or not form or form in present:
            continue
        rows.append({"key": a.get("key") or _key(a["gloss"] or form, taken), "gloss": a["gloss"] or "(meaning not given)",
                     "pos": a["pos"] or "word", "field": "attested", "era": era, "kind": "root", "parts": "",
                     "proto": form, f"attested_{std}": form, "source": a.get("source", ""),
                     "notes": f"attested: {a.get('cite', '')}".strip()})
        present.add(form)
        added += 1
    fields = list(dict.fromkeys(["key", "gloss", "pos", "field", "era", "kind", "parts", "proto", f"attested_{std}",
                                 "source", "notes"] + [k for r in rows for k in r]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return {"added": added, "already": len(present) - added}


# ---------- what it has, and the gaps ----------
def _senses(gloss):
    g = re.sub(r"\(.*?\)", "", (gloss or "").lower())
    return {re.sub(r"^(to|a|an|the)\s+", "", s.strip()) for s in re.split(r"[;,/]| or ", g) if s.strip()}


def coverage(pack, limit=40):
    """The shared concept list, tier by tier: how much of it the language has a word for, and the gaps
    (tier 1, the most everyday, first). Matching is by meaning: one of a word's senses equals the concept's."""
    have = set()
    for r in pack.rows():
        have |= _senses(r.get("gloss", ""))
    tiers, gaps = collections.defaultdict(lambda: [0, 0]), []
    with open(CONCEPTS / "concepts.csv", newline="", encoding="utf-8") as f:
        concepts = sorted(csv.DictReader(f), key=lambda c: (int(c["tier"]), int(c["rank"])))
    for c in concepts:
        t = int(c["tier"])
        tiers[t][1] += 1
        if _senses(c["gloss"]) & have or c["key"].replace("-", " ") in have:
            tiers[t][0] += 1
        elif len(gaps) < limit:
            gaps.append({"key": c["key"], "gloss": c["gloss"], "pos": c["pos"], "field": c["field"], "tier": t})
    return {"tiers": [{"tier": t, "covered": n, "total": tot} for t, (n, tot) in sorted(tiers.items())], "gaps": gaps}
