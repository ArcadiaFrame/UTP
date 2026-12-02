"""Word-quality checks beyond the build's E1-E11, by sound (each language's own reading), for every language.

A language needs enough distinct words to be usable: synonyms and antonyms are fine, but too many words that
sound alike make it pointless. These checks read the dictionary and change nothing:

  homophones      different meanings that sound the same (should be none; the build's E4 forbids them)
  confusable      pairs one sound apart in the same field and part of speech, which context cannot tell
                  apart (two body parts, two kin terms); every natural language has many one-sound pairs
                  (pin/bin), so only these are worth a look, shortest (most common-sounding) first
  same meaning    two keys with the same gloss, part of speech and register, unless recorded as synonyms
                  (a bracketed sense, "spoil (become spoiled)", is part of the meaning)
  same spelling   two keys spelled the same in the standard branch

Synonyms, antonyms and reviewed pairs are recorded in <language>/relations.csv (a, b, relation, note, added): a
synonym pair is no longer reported as the same meaning, a reviewed pair no longer as confusable, and antonyms
are shown (and stay confusable if they sound alike: opposites one sound apart are the worst case). So intended pairs
are not reported as duplicates, and so the Lab and the course can show them.
"""
import collections
import csv
import datetime
import re

RELATIONS = ("synonym", "antonym", "reviewed")   # reviewed: a confusable pair looked at and kept as it is
TOKEN = re.compile(r".[ːˑʰʲʷʼ̩̃]*")


def _forms(pack):
    """[(key, form, gloss, pos, field, register)] for the standard branch: single words, no affixes."""
    std = pack.meta["derivation"]["standard"]
    out = []
    for r in pack.rows():
        f = (r.get(std) or "").strip()
        pos = (r.get("pos") or "").strip()
        if f and " " not in f and not re.search(r"fix", pos) and r.get("kind") != "affix":
            out.append((r.get("key", ""), f, (r.get("gloss") or "").strip(), pos, (r.get("field") or "").strip(),
                        (r.get("register") or "").strip()))
    return out


def sounds(pack, form):
    """The word as a tuple of sounds (stress and syllable marks dropped)."""
    from .speech import phonemes
    ph = phonemes(pack, form)[0]
    return tuple(TOKEN.findall(re.sub(r"[ˈˌ.\-\s]", "", ph)))


def norm_gloss(g):
    g = re.sub(r"^(to|a|an|the)\s+", "", g.lower().strip())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9'() ]+", " ", g)).strip()


# ---------- synonyms and antonyms ----------
def relations_path(pack):
    return pack.home / "relations.csv"


def read_relations(pack):
    p = relations_path(pack)
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("a") and r.get("b") and r.get("relation") in RELATIONS]


def add_relation(pack, a, b, relation, note=""):
    if relation not in RELATIONS:
        raise ValueError(f"relation is one of {', '.join(RELATIONS)}")
    keys = {r.get("key") for r in pack.rows()}
    for k in (a, b):
        if k not in keys:
            raise ValueError(f"no word with key {k}")
    if a == b:
        raise ValueError("a word is not its own synonym")
    rows = [r for r in read_relations(pack) if {r["a"], r["b"]} != {a, b}]
    rows.append({"a": a, "b": b, "relation": relation, "note": note, "added": datetime.date.today().isoformat()})
    with open(relations_path(pack), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["a", "b", "relation", "note", "added"])
        w.writeheader()
        w.writerows(rows)
    return rows


# ---------- the checks ----------
def check(pack, limit=40):
    words = _forms(pack)
    snd = {k: sounds(pack, f) for k, f, *_ in words}
    info = {k: {"key": k, "form": f, "gloss": g, "pos": p, "field": fd, "register": rg} for k, f, g, p, fd, rg in words}
    rel = read_relations(pack)
    pairs = {frozenset((r["a"], r["b"])): r["relation"] for r in rel}

    by_sound = collections.defaultdict(list)
    for k, s in snd.items():
        if s:
            by_sound[s].append(k)
    homophones = [[info[k] for k in ks] for ks in by_sound.values() if len(ks) > 1]

    by_spelling = collections.defaultdict(list)
    for k, f, *_ in words:
        by_spelling[f if pack.meta.get("orthography", {}).get("case") == "significant" else f.lower()].append(k)
    same_spelling = [[info[k] for k in ks] for ks in by_spelling.values() if len(ks) > 1]

    # one sound apart: substitutions share (position, the rest); insertions/deletions match a whole word
    neighbours = collections.defaultdict(set)
    subs = collections.defaultdict(list)
    for k, s in snd.items():
        for i in range(len(s)):
            subs[(i, s[:i] + s[i + 1:])].append(k)
    for ks in subs.values():
        if 1 < len(ks) < 60:
            for a in ks:
                neighbours[a].update(b for b in ks if b != a and snd[b] != snd[a])
    for k, s in snd.items():
        for i in range(len(s)):
            for b in by_sound.get(s[:i] + s[i + 1:], []):
                neighbours[k].add(b)
                neighbours[b].add(k)
    with_neighbour = sum(1 for k in snd if neighbours[k])
    confusable, seen = [], set()
    for a in sorted(neighbours):
        for b in sorted(neighbours[a]):
            pair = frozenset((a, b))
            if pair in seen or pairs.get(pair) == "reviewed":            # antonyms stay: opposites that sound alike are the worst case
                continue
            seen.add(pair)
            ia, ib = info[a], info[b]
            if ia["field"] and ia["field"] == ib["field"] and ia["pos"] == ib["pos"]:
                confusable.append([ia, ib])
    confusable.sort(key=lambda pr: (min(len(snd[pr[0]["key"]]), len(snd[pr[1]["key"]])), pr[0]["form"]))

    by_meaning = collections.defaultdict(list)
    for k, f, g, p, fd, rg in words:
        if norm_gloss(g):
            by_meaning[(norm_gloss(g), p, rg)].append(k)
    same_meaning = []
    for ks in by_meaning.values():
        if len(ks) > 1 and not all(pairs.get(frozenset((a, b))) == "synonym" for i, a in enumerate(ks) for b in ks[i + 1:]):
            same_meaning.append([info[k] for k in ks])

    n = len(snd) or 1
    return {
        "words": len(snd),
        "homophones": homophones[:limit], "homophone_count": len(homophones),
        "same_spelling": same_spelling[:limit], "same_spelling_count": len(same_spelling),
        "confusable": confusable[:limit], "confusable_count": len(confusable),
        "with_neighbour": with_neighbour, "with_neighbour_share": round(100 * with_neighbour / n, 1),
        "same_meaning": same_meaning[:limit], "same_meaning_count": len(same_meaning),
        "synonyms": sum(r["relation"] == "synonym" for r in rel), "antonyms": sum(r["relation"] == "antonym" for r in rel),
        "reviewed": sum(r["relation"] == "reviewed" for r in rel),
        "relations": rel[-limit:],
    }
