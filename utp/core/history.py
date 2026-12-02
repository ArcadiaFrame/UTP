"""A language's history: what was asked of a model and what changed, newest first.

  <language>/history.jsonl     one line per event, in the language's folder (in git, like batches/)

Every model or build action the app runs is written when it starts ("running") and again when it ends ("done",
with what came of it, or "failed", with why). Reading merges the two, so the Lab's History shows what is still
running, what finished while you were elsewhere, and the newest words and sentences first. An action still
"running" long after it started (the app was closed mid-way) reads as "stopped".

  start(pack, "sentences", topic="greetings", who="arcadia") -> id
  finish(pack, id, "done", added=3, sentences=[...])
  read(pack, limit=80) -> [{id, action, status, at, ended, ...}]   newest first
"""
import datetime
import json
import secrets
import threading

_LOCK = threading.Lock()
STOPPED_AFTER = 3 * 3600           # seconds: a "running" entry older than this was cut off (app closed)
LABELS = {"expand": "Grow: words proposed", "apply": "Words added", "sentences": "Sentences written",
          "sentences_add": "Sentences added to the course", "rebuild": "Rebuilt", "new": "Language created",
          "audit": "Sources audited", "design_draft": "Design questions drafted", "design_decide": "Design decided",
          "sounds_propose": "Sound laws proposed", "sounds_accept": "Sound laws accepted", "topics": "Topics suggested",
          "undo": "Undone", "edit": "File edited", "attested_set": "Attested words changed",
          "relation": "Word pair recorded", "intake_import": "Word list imported",
          "intake_sounds": "Sound inventory confirmed", "intake_adopt": "Attested words adopted"}


def path(pack):
    return pack.home / "history.jsonl"


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _write(pack, entry):
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _LOCK:
        with open(path(pack), "a", encoding="utf-8", newline="\n") as f:
            f.write(line)


def start(pack, action, **info):
    hid = secrets.token_hex(5)
    _write(pack, {"id": hid, "at": _now(), "action": action, "status": "running", **info})
    return hid


def finish(pack, hid, status="done", **info):
    _write(pack, {"id": hid, "ended": _now(), "status": status, **info})


def note(pack, action, **info):
    """A one-step event (nothing to wait for)."""
    hid = start(pack, action, **info)
    finish(pack, hid)
    return hid


def read(pack, limit=80):
    p = path(pack)
    if not p.exists():
        return []
    merged, order = {}, []
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("id") not in merged:
                order.append(e.get("id"))
                merged[e.get("id")] = {}
            merged[e["id"]].update(e)
    now = datetime.datetime.now().astimezone()
    out = []
    for hid in reversed(order):
        e = merged[hid]
        if "action" not in e:
            continue
        e["label"] = LABELS.get(e["action"], e["action"])
        if e.get("status") == "running":
            try:
                if (now - datetime.datetime.fromisoformat(e["at"])).total_seconds() > STOPPED_AFTER:
                    e["status"] = "stopped"
            except (KeyError, ValueError):
                pass
        out.append(e)
        if len(out) >= limit:
            break
    return out
