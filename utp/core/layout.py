"""The standard layout: the files every language has, by role, wherever that language keeps them.

Languages made with `utp.py new` keep them in one folder (languages/<name>/). Vulcan, older than the UTP, keeps
them in vulcan-conlang/ in its own arrangement and names them in its pack.json ("files", "learning", "expand").
Either way the same roles exist, so every tool, page and person can find them by role:

  settings      pack.json: branches, eras, sounds, grammar, speech              required
  readme        README.md: what the language is and how to use it               required
  design        DESIGN.md: who speaks it and why it sounds as it does           required (own docs for Vulcan)
  sound_laws    the proto-language and each branch's sound laws                 required
  meanings      meanings added and how each is built (languages made by UTP     when words are added
                take the rest from the shared concept list)
  dictionary    the built dictionary, every word in every branch                required
  check         the dictionary check: errors and warnings                       required
  lab           the Lab: dictionary, builder, glosser, sentences, grow, status  required (built)
  etymology     the etymology Lab: word histories, laws, attested words, people required (built)
  course        the course                                                      required (built)
  batches       words proposed by a model, waiting for review                   required (folder)
  sources       the sources library (private) and public reference pages        when sources are used
  attested      the words the sources attest                                    after the Audit step
  decisions     the design questions and answers                                after the Decide step
  drafts        sentences proposed by a model, waiting for review               when sentences are written
  relations     synonym, antonym and reviewed pairs                             when pairs are recorded
  history       what was asked and what changed                                 when the app is used

  check(pack) -> [{role, about, path, exists, required}]      missing(pack) -> the required roles not there
"""

ROLES = [
    ("settings", "the language's settings: branches, eras, sounds, grammar, speech"),
    ("readme", "what the language is and how to use it"),
    ("design", "who speaks it and why it sounds as it does"),
    ("sound_laws", "the proto-language and each branch's sound laws"),
    ("meanings", "meanings added, and how each is built"),
    ("dictionary", "the built dictionary"),
    ("check", "the dictionary check: errors and warnings"),
    ("lab", "the Lab"),
    ("etymology", "the etymology Lab"),
    ("course", "the course"),
    ("batches", "words proposed by a model, waiting for review"),
    ("sources", "the sources library and public reference pages"),
    ("attested", "the words the sources attest"),
    ("decisions", "the design questions and answers"),
    ("drafts", "sentences proposed by a model, waiting for review"),
    ("relations", "synonym, antonym and reviewed pairs"),
    ("history", "what was asked of the model and what changed"),
]
REQUIRED = {"settings", "readme", "design", "sound_laws", "dictionary", "check", "lab", "etymology",
            "course", "batches"}


def paths(pack):
    from .expand import batches_dir
    from .learn import etymology_path
    files = pack.meta.get("files", {})
    own = (pack.root / pack.meta["expand"]["cwd"]).resolve() if "expand" in pack.meta else None
    home = pack.home

    def first(*candidates):
        cands = [c for c in candidates if c is not None]
        return next((c for c in cands if c.exists()), cands[0] if cands else None)
    return {
        "settings": pack.dir / "pack.json",
        "readme": home / "README.md",
        "design": first(home / "DESIGN.md", (own / "docs") if own else None),
        "sound_laws": pack.path("sound_laws") if "sound_laws" in files else home / "sound_laws.json",
        "meanings": pack.path("meanings") if "meanings" in files else
                    pack.dir / pack.meta.get("build", {}).get("meanings", "meanings.csv"),
        "dictionary": pack.path("lexicon") if "lexicon" in files else home / "build" / "lexicon.csv",
        "check": first(home / "build" / "check_report.md", (own / "lexicon" / "check_report.md") if own else None),
        "lab": pack.learning("utp_lab") or pack.learning("lab") or home / "lab" / "index.html",
        "etymology": etymology_path(pack),
        "course": pack.learning("course") or home / "course" / "index.html",
        "batches": batches_dir(pack),
        "sources": home / "sources",
        "attested": home / "audit" / "attested.csv",
        "decisions": home / "design" / "decisions.json",
        "drafts": home / "drafts",
        "relations": home / "relations.csv",
        "history": home / "history.jsonl",
    }


def check(pack):
    from .pack import REPO
    found = paths(pack)
    out = []
    for role, about in ROLES:
        p = found[role]
        try:
            shown = str(p.resolve().relative_to(REPO)).replace("\\", "/")
        except ValueError:
            shown = str(p)
        out.append({"role": role, "about": about, "path": shown, "exists": p.exists(), "required": role in REQUIRED})
    return out


def missing(pack):
    return [r for r in check(pack) if r["required"] and not r["exists"]]


def text(pack):
    rows = check(pack)
    out = [f"{pack.meta.get('language', pack.name)}: the standard files", ""]
    out += [f"  {'ok ' if r['exists'] else ('MISSING' if r['required'] else '  -  '):<7} {r['role']:<11} {r['path']}" for r in rows]
    gone = [r["role"] for r in rows if r["required"] and not r["exists"]]
    out += ["", "  every required file is there" if not gone else f"  missing: {', '.join(gone)} (utp.py build {pack.id} makes the built ones)"]
    return "\n".join(out)
