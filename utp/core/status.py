"""A language's check-in: where it stands on the seven steps of utp/METHOD.md, how healthy its dictionary is, and
the one thing to do next. The same for every language; nothing here changes a file.

  report(pack) -> {"language", "words", "steps": [...], "health": {...}, "next": {...}, "also": [...]}

Each step: {id, title, state, summary, action}. state is "done", "open", "skipped" (nothing to do: no sources, so
nothing to audit) or "own" (the language does this with its own tools, as Vulcan does). An action names where to
do it: a Lab tab ("tab"), the app's Workshop ("workshop": the section), or a command ("command").

The next step is chosen in this order, so the most urgent thing comes first and the rest waits:
  1. dictionary errors, words that sound or are spelled the same          (the language is broken)
  2. model answers waiting for review: word batches, sentence drafts      (work already done, not yet kept)
  3. the first step of the method that is still open                      (Gather, Audit, Decide, Sounds...)
  4. meanings listed twice, confusable pairs                              (polish)
  5. grow toward the language's goal
"""
import json


def _step(sid, title, state, summary, action=None):
    return {"id": sid, "title": title, "state": state, "summary": summary, "action": action or {}}


ROADMAP_ACTION = {                         # where each kind of roadmap batch is done
    "words": {"label": "Grow", "tab": "grow"},
    "decide": {"label": "Design", "workshop": "design"},
    "sounds": {"label": "Sound laws", "workshop": "sounds"},
    "polish": {"label": "Status", "tab": "status"},
    "teach": {"label": "Sentences", "tab": "sent"},
}


def roadmap(pack, words):
    """The language's tiered plan from pack.json "roadmap", or None. A tier is finished when every batch in it is
    "done" or "skipped"; the current tier is the first one that is not. Returns the tiers with their counts, the
    current tier, its next batch (with the action that does it) and the roadmap's open decisions."""
    rm = pack.meta.get("roadmap")
    if not isinstance(rm, dict) or not isinstance(rm.get("tiers"), list):
        return None
    tiers, current, nxt = [], None, None
    for t in rm["tiers"]:
        bs = [x for x in t.get("batches") or [] if isinstance(x, dict)]
        done = sum(x.get("status") in ("done", "skipped") for x in bs)
        target = t.get("target") if isinstance(t.get("target"), int) else None
        tier = {"id": t.get("id", ""), "title": t.get("title", ""), "target": target, "about": t.get("about", ""),
                "needs": t.get("needs"), "done": done, "total": len(bs),
                "state": "done" if done == len(bs) else "open", "batches": bs}
        tiers.append(tier)
        if current is None and tier["state"] == "open":
            current = tier
            b = next(x for x in bs if x.get("status") not in ("done", "skipped"))
            nxt = {**b, "tier": tier["id"], "action": ROADMAP_ACTION.get(b.get("kind", "words"), ROADMAP_ACTION["words"])}
    decisions = [d for d in rm.get("decisions") or [] if isinstance(d, dict) and d.get("status") != "decided"]
    return {"checkpoint": rm.get("checkpoint"), "updated": rm.get("updated"), "words": words, "tiers": tiers,
            "current": current and {k: current[k] for k in ("id", "title", "target", "done", "total")},
            "next": nxt, "decisions": decisions, "done": rm.get("done") or []}


def report(pack, quality_limit=12):
    from . import expand as X, quality as Q, snapshots as SN, workshop as W
    from .library import Sources

    lang = pack.meta.get("language", pack.name)
    rows = pack.rows()
    own = not pack.buildable                      # built by its own tools (Vulcan): Workshop steps are optional
    steps = []

    # 1. Make: every file of the standard layout (utp/core/layout.py) is there
    from . import layout as LY
    gone = [r["role"] for r in LY.missing(pack)]
    steps.append(_step("make", "Make", "open" if gone else "done",
                       f"{len(rows):,} words; " + (f"missing: {', '.join(gone)}" if gone else
                                                   "every standard file is there (Lab, etymology Lab, course, dictionary, check)"),
                       {"label": "Rebuild", "command": f"utp.py build {pack.id}"}))

    # 2. Gather
    try:
        src = Sources(pack.home, include_shared=False)
        docs = src.docs()
        src.close()
    except Exception:
        docs = []
    tiers = {}
    for d in docs:
        tiers[d.get("tier", "?")] = tiers.get(d.get("tier", "?"), 0) + 1
    steps.append(_step("gather", "Gather", "done" if docs else ("own" if own else "skipped"),
                       f"{len(docs)} sources" + (f" ({', '.join(f'{n} {t}' for t, n in sorted(tiers.items()))})" if docs else
                                                   ": none (fine when building from nothing)"),
                       {"label": "Sources", "workshop": "sources"}))

    # 3. Audit
    att = W.read_attested(pack)
    counted = {s: sum(r["status"] == s for r in att) for s in ("attested", "doubtful", "rejected")}
    steps.append(_step("audit", "Audit", "done" if att else ("open" if docs and not own else ("own" if own else "skipped")),
                       f"{counted['attested']} attested words, {counted['doubtful']} doubtful" if att else
                       ("its attested (canon) words are kept in its own corpus files" if own else
                        "sources not yet searched for the words they use" if docs else "nothing to audit without sources"),
                       {"label": "Attested words", "workshop": "attested"}))

    # 4. Decide
    recorded = (pack.home / "design" / "decisions.json").exists()
    qs = W.read_decisions(pack).get("questions", []) if recorded else []
    open_qs = [q for q in qs if q["status"] != "decided"]
    if not recorded and own:
        steps.append(_step("decide", "Decide", "own", "designed before the Workshop: decisions are in its own docs",
                           {"label": "Design", "workshop": "design"}))
    else:
        steps.append(_step("decide", "Decide", "done" if qs and not open_qs else "open",
                           f"{len(qs) - len(open_qs)} of {len(qs)} design questions decided" if qs else "no design questions yet",
                           {"label": "Design", "workshop": "design"}))

    # 5. Sounds
    words_att = [r for r in att if r["status"] == "attested" and r["kind"] in ("word", "name", "place", "title")]
    with_proto = [r for r in words_att if r.get("proto")]
    try:
        fitted = W.check_sounds(pack)
        misses = [f for f in fitted if not f["ok"]]
    except Exception as e:
        fitted, misses = [], [{"form": "", "why": f"the sound laws could not be read: {e}"}]
    report_text = ""
    for p in (pack.home / "build" / "check_report.md", pack.home / "lexicon" / "check_report.md"):
        if p.exists():
            report_text = p.read_text(encoding="utf-8")[:3000]
    canon = bool(pack.meta.get("intake", {}).get("canon"))
    adopt_n, cov = 0, None
    if canon:                                     # a canon language: the sound inventory its attested words show
        from . import intake as IN
        proto = pack.laws.data.get("proto", {})
        confirmed = "(intake)" in proto.get("about", "")
        inv = IN.inventory(pack, proto.get("units") or None, proto.get("vowels") or None) if confirmed else IN.inventory(pack)
        gaps_l = " ".join(ch for ch, _ in inv["uncovered"][:12])
        if not inv["words"]:
            steps.append(_step("sounds", "Sounds", "open", "no attested words yet to read the sounds from",
                               {"label": "Sound inventory", "workshop": "sounds"}))
        elif not confirmed:
            steps.append(_step("sounds", "Sounds", "open",
                               f"the sound inventory of its {inv['words']} attested words is not confirmed yet "
                               f"({len(inv['letters'])} letters, {len(inv['candidates'])} letter groups that may be one sound)",
                               {"label": "Sound inventory", "workshop": "sounds"}))
        else:
            steps.append(_step("sounds", "Sounds", "open" if gaps_l else "done",
                               f"letters in attested words that are in no sound of the inventory: {gaps_l}" if gaps_l else
                               f"the confirmed sound inventory covers all {inv['words']} attested words",
                               {"label": "Sound inventory", "workshop": "sounds"}))
        std_forms = {r.get(pack.meta["derivation"]["standard"], "") for r in rows}
        adopt_n = sum(1 for r in att if r["status"] == "attested" and r["kind"] == "word" and IN._clean(r["form"]) not in std_forms)
        cov = IN.coverage(pack, limit=12)
    elif own:
        tests_ok = "Sound-law test cases: all pass" in report_text
        steps.append(_step("sounds", "Sounds", "own" if tests_ok else "open",
                           "sound laws in its own tools; their test cases all pass" if tests_ok else
                           "sound laws in its own tools: check its report", {"label": "Sound laws", "workshop": "sounds"}))
    elif not words_att:
        steps.append(_step("sounds", "Sounds", "skipped", "no attested words to explain: the generated roots follow the laws",
                           {"label": "Sound laws", "workshop": "sounds"}))
    else:
        steps.append(_step("sounds", "Sounds", "done" if len(with_proto) == len(words_att) and not misses else "open",
                           f"{len(with_proto)} of {len(words_att)} attested words have a proto-form the laws turn into them"
                           + (f"; {len(misses)} the laws miss" if misses else ""),
                           {"label": "Sound laws", "workshop": "sounds"}))

    # 6. Grow
    pending = []
    for p in sorted(X.batches_dir(pack).glob("*.csv"), reverse=True):
        n = sum(r.get("status") == "proposed" for r in X.read_batch(p))
        if n:
            pending.append({"batch": p.stem, "proposed": n})
    goal = pack.meta.get("goal")
    goal = goal if isinstance(goal, int) else None
    t1 = next((t for t in (cov or {}).get("tiers", []) if t["tier"] == 1), None)
    rm = roadmap(pack, len(rows))
    rm_next = rm and rm["next"]
    steps.append(_step("grow", "Grow", "open" if pending or adopt_n or (goal and len(rows) < goal) or rm_next else "done",
                       f"{len(rows):,} words" + (f" of a goal of {goal:,}" if goal else "")
                       + (f"; roadmap tier {rm['current']['id']} ({rm['current']['title']}), next batch {rm_next['id']}"
                          if rm_next else "")
                       + (f"; {adopt_n} attested words not yet in the dictionary" if adopt_n else "")
                       + (f"; {t1['covered']} of {t1['total']} everyday meanings (tier 1)" if t1 else "")
                       + (f"; {sum(b['proposed'] for b in pending)} proposed words waiting in {len(pending)} batches" if pending else ""),
                       {"label": "Adopt" if adopt_n else "Grow", **({"workshop": "attested"} if adopt_n else {"tab": "grow"})}))

    # 7. Teach
    sent_file = pack.home / "course" / "sentences.json"
    try:
        sentences = len(json.loads(sent_file.read_text(encoding="utf-8"))) if sent_file.exists() else 0
    except ValueError:
        sentences = 0
    known = 0
    try:
        from .learn import known_sentences
        known = len(known_sentences(pack, limit=100000))
    except Exception:
        pass
    drafts = [d for d in X.sentence_drafts(pack, limit=50) if d["ok"] > d["added"]]
    steps.append(_step("teach", "Teach", "open" if drafts or not known else "done",
                       f"{known} sentences in the course" + (f" ({sentences} written with the Lab)" if sentences and sentences != known else "")
                       + (f"; {len(drafts)} drafts with sentences not yet looked at" if drafts else ""),
                       {"label": "Sentences", "tab": "sent"}))

    # health
    q = Q.check(pack, limit=quality_limit)
    errors = SN.error_count(pack)
    health = {"errors": errors, "quality": q}

    # one next step, and the rest
    todo = []
    if gone:
        todo.append({"why": f"standard files missing: {', '.join(gone)}", "do": "Rebuild the language (it makes the built files)",
                     "action": {"label": "Rebuild", "command": f"utp.py build {pack.id}"}})
    if errors:
        todo.append({"why": f"the dictionary check has {errors} errors", "do": "Open the check report and fix them, or Undo the change that caused them in History",
                     "action": {"label": "History", "tab": "hist"}})
    if q["homophone_count"]:
        todo.append({"why": f"{q['homophone_count']} sets of words sound the same", "do": "Give one word in each set another form",
                     "action": {"label": "Status", "tab": "status"}})
    if q["same_spelling_count"]:
        todo.append({"why": f"{q['same_spelling_count']} spellings are used twice", "do": "Give one word in each pair another form",
                     "action": {"label": "Status", "tab": "status"}})
    if pending:
        todo.append({"why": f"{sum(b['proposed'] for b in pending)} proposed words are waiting for review",
                     "do": f"Review the batch {pending[0]['batch']}: tick the words to keep, then add them", "action": {"label": "Grow", "tab": "grow"}})
    if drafts:
        todo.append({"why": f"{len(drafts)} sentence drafts have sentences not yet looked at",
                     "do": "Open the newest draft and keep the sentences you want", "action": {"label": "Sentences", "tab": "sent"}})
    for s in steps:
        if s["state"] == "open" and s["id"] not in ("grow", "teach", "make"):
            todo.append({"why": f"step {s['title']}: {s['summary']}", "do": (CANON_DO if canon else {}).get(s["id"]) or NEXT_DO[s["id"]],
                         "action": s["action"]})
            break
    if canon and adopt_n:
        todo.append({"why": f"{adopt_n} attested words are not yet in the dictionary",
                     "do": "Adopt them: they join the dictionary exactly as attested", "action": {"label": "Adopt", "workshop": "attested"}})
    if canon and cov and cov["gaps"] and not adopt_n:
        todo.append({"why": f"{t1['covered']} of {t1['total']} everyday meanings have a word" if t1 else "meanings it lacks",
                     "do": "Grow the gaps, built from its own words first: " + ", ".join(g["gloss"] for g in cov["gaps"][:6]),
                     "action": {"label": "Grow", "tab": "grow"}})
    if q["same_meaning_count"]:
        todo.append({"why": f"{q['same_meaning_count']} meanings are listed twice",
                     "do": "For each pair, mark them as synonyms if both are wanted, or remove one", "action": {"label": "Status", "tab": "status"}})
    if q["confusable_count"]:
        todo.append({"why": f"{q['confusable_count']} pairs of words in the same field sound one sound apart",
                     "do": "Look at the first few (shortest words first): change one form, or mark the pair reviewed",
                     "action": {"label": "Status", "tab": "status"}})
    if rm_next:
        cur = rm["current"]
        todo.append({"why": f"roadmap tier {cur['id']}, {cur['title']}: {cur['done']} of {cur['total']} batches done"
                            + (f"; {len(rows):,} of {goal:,} words" if goal else ""),
                     "do": f"Batch {rm_next['id']}: {rm_next['topic']}", "action": rm_next["action"]})
    for d in (rm or {}).get("decisions", []):
        rec = next((c for c in d.get("choices", []) if c.get("id") == d.get("recommended")), None)
        todo.append({"why": "a roadmap choice is open" + (f"; recommended: {rec['label']}" if rec else ""),
                     "do": f"Choose: {d.get('question', d.get('id', ''))}", "action": {"label": "Status", "tab": "status"}})
    if goal and len(rows) < goal and not rm_next:
        todo.append({"why": f"{len(rows):,} of {goal:,} words", "do": "Grow the next topic (Suggest topics helps choose)",
                     "action": {"label": "Grow", "tab": "grow"}})
    if not todo:
        todo.append({"why": "nothing open", "do": "Grow a new topic, or write sentences for the course", "action": {"label": "Grow", "tab": "grow"}})
    return {"language": lang, "id": pack.id, "words": len(rows), "own_tools": own, "canon": canon, "steps": steps,
            "health": health, "coverage": cov, "roadmap": rm, "next": todo[0], "also": todo[1:6]}


CANON_DO = {                               # the same steps, for a language taken in from its sources
    "gather": "Add the sources you own (scripts, dictionaries, wiki pages, your notes) to the private library, each with its tier",
    "audit": "Import its word lists (Workshop: Attested words, Import a word list): each word is cited to the library or marked doubtful",
    "sounds": "Confirm the sound inventory its attested words show: which letter groups are one sound, which are vowels",
}

NEXT_DO = {
    "gather": "Add sources (scripts, wiki pages, novels, your notes) to the language's library, each with its tier",
    "audit": "Run the audit: a model finds the words the sources already use, each checked against its passage",
    "decide": "Decide the next design question (the Workshop drafts options from your sources)",
    "sounds": "Propose sound laws that turn proto-forms into the attested words, then accept the ones that fit",
}


def text(r):
    """The report as plain lines, for utp.py status."""
    mark = {"done": "done", "open": "OPEN", "skipped": "skip", "own": "own"}
    q = r["health"]["quality"]
    out = [f"{r['language']}: {r['words']:,} words", ""]
    out += [f"  {i}. {s['title']:<7} {mark[s['state']]:<5} {s['summary']}" for i, s in enumerate(r["steps"], 1)]
    out += ["", f"  checks: {r['health']['errors'] if r['health']['errors'] is not None else '?'} dictionary errors; "
                f"{q['homophone_count']} homophones; {q['same_spelling_count']} spellings twice; "
                f"{q['same_meaning_count']} meanings twice; {q['confusable_count']} confusable pairs "
                f"({q['with_neighbour_share']}% of words have a one-sound neighbour, which is normal); "
                f"{q['synonyms']} synonym and {q['antonyms']} antonym pairs recorded", ""]
    out += [f"  NEXT: {r['next']['do']}", f"        ({r['next']['why']})"]
    if r["also"]:
        out += ["", "  then:"] + [f"    - {a['do']} ({a['why']})" for a in r["also"]]
    rm = r.get("roadmap")
    if rm:
        out += ["", "  roadmap" + (f" ({rm['checkpoint']})" if rm.get("checkpoint") else "") + ":"]
        for t in rm["tiers"]:
            out.append(f"    {t['id']:<3} {mark[t['state']]:<5} {t['title']}: {t['done']} of {t['total']} batches"
                       + (f", toward {t['target']:,} words" if t["target"] else ""))
            if rm["current"] and t["id"] == rm["current"]["id"]:
                out += [f"          {'next' if x.get('id') == rm['next']['id'] else '    '} "
                        f"{x.get('id', '')}: {x.get('topic', '')}" for x in t["batches"]
                        if x.get("status") not in ("done", "skipped")]
        for d in rm["decisions"]:
            out.append(f"    choose: {d.get('question', '')} "
                       + " | ".join(c.get("label", "") + (" (recommended)" if c.get("id") == d.get("recommended") else "")
                                    for c in d.get("choices", [])))
    return "\n".join(out)
