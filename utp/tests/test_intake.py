"""Taking in a canon language (utp/core/intake.py), end to end over HTTP, on an invented "canon" language (Zharvek).

  python3 utp/tests/test_intake.py

No real canon material: the words and the source text below are made up for the test. Temporary folders only.
1. A canon language starts empty (no invented words) and private in git.
2. A word list (tab-separated, with a header) joins the attested words, each cited to the library passage that has
   it, spelled exactly; a word no source has is doubtful.
3. The sound inventory: tlh is found as one sound (it starts and ends words); confirming writes the proto sounds.
4. Adopting: the attested words join the dictionary exactly as attested (Qor and qor are two words), 0 errors;
   doubtful words wait. Recorded in History and undoable.
5. Status walks the canon route: sounds covered, everyday meanings and the gaps.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import urllib.request

UTP = pathlib.Path(__file__).resolve().parent.parent
REPO = UTP.parent
TMP = pathlib.Path(tempfile.mkdtemp())
os.environ.update(UTP_LANGUAGES=str(TMP / "languages"), UTP_HOME=str(TMP / "home"))
for k in ("UTP_MODE", "UTP_LLM_PROVIDER", "UTP_LLM_URL", "UTP_LLM_MODEL", "UTP_LLM_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, str(REPO))

SOURCE = ("# Zharvek field notes\n\nThe hunters greet each other with tlhaq vor. A ghessa is a winter storm; the gate is "
          "called Qor, while qor means bone. Zhatlh is the old word for fire, and the river is ngarak. They call the "
          "stars tlhemi and a blade ghor. To speak is vortlh. Kesh means home.")
WORDS = ("form\tgloss\tpos\ntlhaq\tgreeting\tinterjection\nvor\tpeace\tnoun\nghessa\twinter storm\tnoun\nQor\tgate\tnoun\n"
         "qor\tbone\tnoun\nzhatlh\tfire\tnoun\nngarak\triver\tnoun\ntlhemi\tstars\tnoun\nghor\tblade\tnoun\n"
         "vortlh\tto speak\tverb\nkesh\thome\tnoun\nmavrak\tmoon\tnoun\n")


def main():
    from utp.app import server as S
    from utp.core.pack import Pack
    report, fails = [], 0

    def check(ok, text):
        nonlocal fails
        fails += not ok
        report.append(f"[{'PASS' if ok else 'FAIL'}] {text}")

    srv = S.serve(0, mode="standalone")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    app = f"http://127.0.0.1:{srv.server_port}"

    def get(p):
        with urllib.request.urlopen(app + p) as r:
            return json.loads(r.read())

    def post(p, body, raw=False):
        req = urllib.request.Request(app + p, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            text = r.read().decode()
        return text if raw else json.loads(text)

    def events(text):
        return [json.loads(line[5:]) for line in text.split("\n") if line.startswith("data:")]

    # 1. a canon language starts empty and private
    ev = events(post("/api/new", {"name": "zharvek", "language": "Zharvek", "canon": True}, raw=True))
    home = TMP / "languages" / "zharvek"
    p = Pack("zharvek")
    check(ev[-1].get("done") and p.meta["intake"]["canon"] and not p.rows() and (home / ".gitignore").exists()
          and "!README.md" in (home / ".gitignore").read_text(encoding="utf-8")
          and p.meta["orthography"]["case"] == "significant",
          "new: a canon language starts with no invented words, private in git, with case-significant spelling")

    # 2. a word list, cited to the library
    post("/api/sources/add", {"language": "zharvek", "text": SOURCE, "title": "Zharvek field notes", "tier": "canon"})
    rep = post("/api/intake/import", {"language": "zharvek", "text": WORDS, "tier": "canon", "source": "Zharvek wordlist"})
    att = {r["form"]: r for r in get("/api/attested?language=zharvek")["rows"]}
    check(rep["read"] == 12 and rep["attested"] == 11 and rep["doubtful_words"] == ["mavrak"]
          and att["Qor"]["cite"] and att["qor"]["cite"] and att["mavrak"]["status"] == "doubtful"
          and "capital" in att["kesh"]["notes"] and att["tlhaq"]["tier"] == "canon",
          f"import: 11 words cited to the passage that has them, mavrak doubtful, Qor and qor apart {rep}")

    # 3. the sound inventory
    inv = get("/api/intake/inventory?language=zharvek")
    cands = [c["unit"] for c in inv["candidates"]]
    single = sorted({ch for ch, _ in inv["letters"]})
    post("/api/intake/inventory", {"language": "zharvek", "units": " ".join(single + ["tlh", "gh", "zh", "ng", "sh"]),
                                   "vowels": " ".join(inv["vowels"])})
    inv2 = get("/api/intake/inventory?language=zharvek")
    laws = json.loads((home / "sound_laws.json").read_text(encoding="utf-8"))
    check(cands[0] == "tlh" and "tl" not in cands and inv["vowels"] == ["a", "e", "i", "o"] and inv2["confirmed"]
          and "tlh" in laws["proto"]["units"] and not inv2["uncovered"],
          f"sounds: tlh found as one sound (it starts and ends words), confirmed into the proto-language {cands[:4]}")

    # 4. adopting
    ad = events(post("/api/intake/adopt", {"language": "zharvek"}, raw=True))
    p = Pack("zharvek")
    forms = {r[p.meta["derivation"]["standard"]] for r in p.rows()}
    log = get("/api/log?language=zharvek")["entries"]
    check(ad[-1].get("done") and ad[-1]["added"] == 11 and ad[-1]["errors"] == 0 and not ad[-1]["rolled_back"]
          and {"Qor", "qor", "tlhaq", "zhatlh", "vortlh"} <= forms and "mavrak" not in forms and len(forms) == 11
          and [e["action"] for e in log[:3]] == ["intake_adopt", "intake_sounds", "intake_import"] and log[0].get("undo"),
          f"adopt: 11 words exactly as attested (Qor and qor both), 0 errors, doubtful waits; each step in History {ad[-1]}")

    # 5. status, then undo
    st = get("/api/status?language=zharvek")
    steps = {s["id"]: s for s in st["steps"]}
    check(st["canon"] and steps["sounds"]["state"] == "done" and "covers all 11" in steps["sounds"]["summary"]
          and "everyday meanings" in steps["grow"]["summary"] and st["coverage"]["gaps"]
          and any("Grow the gaps" in a["do"] for a in [st["next"], *st["also"]]),
          f"status: the canon route (inventory covers the attested words; everyday meanings and the gaps) {steps['grow']['summary']}")
    events(post("/api/undo", {"language": "zharvek", "snapshot": log[0]["undo"], "of": "Attested words adopted"}, raw=True))
    check(not Pack("zharvek").rows(), "undo: adopting is undone from History (the dictionary is empty again)")

    srv.shutdown()
    srv.server_close()
    shutil.rmtree(TMP, ignore_errors=True)
    print("\n".join(report))
    print("ALL PASS" if not fails else f"{fails} FAILURES")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
