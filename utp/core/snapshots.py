"""The safety net: a copy of a language's files before anything changes them, so any change can be undone.

  $UTP_HOME/snapshots/<language>/<time>-<action>-<id>/   the files, plus manifest.json

Before the app adds words, accepts sound laws, adds sentences, records attested words or design decisions, edits
a file or rebuilds, it copies the language's source files (dictionary, meanings, sound laws, settings, audit,
design, course sentences, batches) here. History shows Undo for that action: restore() puts the files back
(after taking one more snapshot, so the undo can itself be undone) and the language is rebuilt.

Snapshots stay on this computer (not in git: git is the shared backup). The newest 40 per language are kept.
The private sources library, history.jsonl and generated pages (Labs, courses) are never snapshotted: the
library is not changed by these actions, history must record the undo, and pages are rebuilt.

  take(pack, "apply") -> id          restore(pack, id) -> files restored
  listing(pack) -> newest first      error_count(pack) -> errors in the last dictionary check, or None
"""
import datetime
import hashlib
import json
import pathlib
import re
import secrets
import shutil

KEEP = 40
SUFFIXES = {".csv", ".json", ".md", ".txt", ".jsonl", ".tsv"}
SKIP_DIRS = {"sources", "lab", "__pycache__", ".git", "node_modules", "drafts"}
SKIP_FILES = {"history.jsonl"}


def root(pack):
    from .config import home
    return home() / "snapshots" / pack.id


def _folders(pack):
    """The folders a language's files live in: its home, and its pack folder when that is elsewhere."""
    out = [pack.home.resolve()]
    d = pack.dir.resolve()
    if d != out[0] and out[0] not in d.parents:
        out.append(d)
    return out


def tracked(pack):
    """{relative name: path} of the files a snapshot keeps."""
    files = {}
    for i, base in enumerate(_folders(pack)):
        for p in base.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in SUFFIXES or p.name in SKIP_FILES:
                continue
            rel = p.relative_to(base)
            if any(part in SKIP_DIRS for part in rel.parts[:-1]):
                continue
            files[f"{i}/{rel.as_posix()}"] = p
    return files


def take(pack, action):
    """Copy the language's files; returns the snapshot id."""
    now = datetime.datetime.now()
    sid = f"{now:%Y%m%d-%H%M%S}-{re.sub(r'[^a-z0-9]+', '-', action.lower())}-{secrets.token_hex(3)}"
    dest = root(pack) / sid
    files = tracked(pack)
    manifest = {"id": sid, "action": action, "at": now.astimezone().isoformat(timespec="seconds"),
                "folders": [str(f) for f in _folders(pack)], "files": {}}
    for rel, src in files.items():
        to = dest / "files" / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, to)
        manifest["files"][rel] = hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    _prune(pack)
    return sid


def _prune(pack):
    snaps = sorted(p for p in root(pack).glob("*") if p.is_dir())
    for old in snaps[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)


def listing(pack):
    out = []
    for d in sorted((p for p in root(pack).glob("*") if p.is_dir()), reverse=True):
        try:
            m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
            out.append({"id": m["id"], "action": m["action"], "at": m["at"], "files": len(m["files"])})
        except (OSError, ValueError, KeyError):
            continue
    return out


def changed_since(pack, sid):
    """Relative names of the files that differ from the snapshot (added, changed or removed since)."""
    m = json.loads((root(pack) / sid / "manifest.json").read_text(encoding="utf-8"))
    now = {rel: hashlib.sha256(p.read_bytes()).hexdigest()[:16] for rel, p in tracked(pack).items()}
    return sorted(rel for rel in set(now) | set(m["files"]) if now.get(rel) != m["files"].get(rel))


def restore(pack, sid):
    """Put the language's files back as they were in the snapshot. Returns (the snapshot taken just before, so
    this can be undone too; the files that changed). Files made after the snapshot are removed (they are kept in
    that new snapshot)."""
    if not re.fullmatch(r"[\w-]+", sid or "") or not (root(pack) / sid / "manifest.json").exists():
        raise ValueError(f"no snapshot {sid} for {pack.id}")
    m = json.loads((root(pack) / sid / "manifest.json").read_text(encoding="utf-8"))
    changed = changed_since(pack, sid)
    before = take(pack, f"before undo of {m['action']}")
    folders = _folders(pack)
    now = tracked(pack)
    for rel in changed:
        i, name = rel.split("/", 1)
        target = folders[int(i)] / name
        src = root(pack) / sid / "files" / rel
        if src.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
        elif rel in now:
            now[rel].unlink()
    return before, changed


def error_count(pack):
    """Errors in the language's last dictionary check (build/check_report.md, or Vulcan's lexicon/check_report.md)."""
    candidates = [pack.home / "build" / "check_report.md"]
    if "expand" in pack.meta:
        candidates.append((pack.root / pack.meta["expand"]["cwd"]).resolve() / "lexicon" / "check_report.md")
    candidates += list(pack.home.glob("*/check_report.md"))
    for p in candidates:
        if p.exists():
            m = re.search(r"([\d,]+) errors?", p.read_text(encoding="utf-8")[:2000])
            if m:
                return int(m.group(1).replace(",", ""))
    return None
