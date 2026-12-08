"""Model, speech and tutor integration, against mock servers that answer like Ollama and Kokoro-FastAPI.

  python3 utp/tests/test_offline_tools.py

Uses only localhost. Proves the request shapes and the safety checks; it cannot prove
how a particular model or voice sounds.
"""
import csv
import http.server
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time

UTP = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(UTP.parent))
CALLS = []


class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        CALLS.append(("GET", self.path, None))
        self._send({"data": [{"id": "mock"}]} if self.path.endswith("/models") else {"voices": ["am_michael"]})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.endswith(("/transcriptions", "/translations")):   # a transcription server (Whisper, OpenAI-compatible)
            CALLS.append(("POST", self.path, raw))
            return self._send({"text": " Wan mocha eh kas.", "language": "english", "duration": 1.5})
        body = json.loads(raw)
        CALLS.append(("POST", self.path, body))
        if self.path.endswith("/chat/completions"):
            system = body["messages"][0]["content"]
            if "propose how to build" in system:
                content = json.dumps({"proposals": [
                    {"key": ASK["ok"], "parts": "{water}-{house}", "basis": "water house"},
                    {"key": ASK["ok2"], "parts": "{nonexistent}-{water}", "basis": "bad"},
                    {"key": ASK["ok3"], "parts": "{" + ASK["ok3"] + "}-{water}", "basis": "circular"},
                    {"key": "not-asked", "parts": "{water}-{fire}", "basis": "x"}]})
            elif "Some come out absurd" in system:
                content = json.dumps({"drop": [{"key": ASK["tpl"], "why": "absurd"}]})
            else:
                content = "<think>plan</think>TARGET: Ushal.\nGLOSS: water\nENGLISH: Water.\nNOTE: a first word"
            self._send({"choices": [{"message": {"content": content}}]})
        else:
            self._send(b"RIFF\x00\x00\x00\x00WAVEfake", "audio/wav")


ASK = {}


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Mock)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    os.environ.update(UTP_LLM_PROVIDER="ollama", UTP_LLM_URL=base + "/v1", UTP_LLM_MODEL="mock", UTP_KOKORO_URL=base)
    tmp = pathlib.Path(tempfile.mkdtemp())
    os.environ["HOME"] = str(tmp)
    from utp.core import Pack
    from utp.core import llm as L
    from utp.core.builder import Builder
    from utp.core.speech import Kokoro, phonemes
    import utp.tutor as T
    T.HOME = tmp / ".utp"
    report, fails = [], 0

    def check(ok, text):
        nonlocal fails
        fails += not ok
        report.append(f"[{'PASS' if ok else 'FAIL'}] {text}")

    # a private copy of the sample pack
    work = tmp / "packs" / "sample"
    shutil.copytree(UTP / "packs" / "sample", work, ignore=shutil.ignore_patterns("build", "meanings.csv", "exclude.txt"))
    shutil.copytree(UTP / "concepts", tmp / "concepts")
    pack = Pack(work)
    Builder(pack).build()
    rows = pack.rows()
    late = [r for r in rows if r["kind"] == "root" and r["status"] == "generated" and r["era"] in ("Middle", "Modern")
            and r["field"] != "grammar"]
    ASK.update(ok=late[0]["key"], ok2=late[1]["key"], ok3=late[2]["key"],
               tpl=next(r["key"] for r in rows if r["source"].startswith("template")))

    m = L.LLM()
    check(m.available() and m.chat([{"role": "user", "content": "hi"}]).startswith("TARGET"),
          "model client: available(), chat(), reasoning text stripped")
    ok, bad = L.propose(pack, rows, m, limit=3, batch=3, out=tmp / "proposals.csv")
    why = {b["key"]: b["why"] for b in bad}
    check([a["key"] for a in ok] == [ASK["ok"]] and why.get(ASK["ok2"], "").startswith("unknown meaning")
          and why.get(ASK["ok3"]) == "names itself" and why.get("not-asked") == "not asked",
          f"propose(): 1 valid kept, 3 invalid rejected with reasons {why}")
    flags = L.curate(pack, rows, m, limit=10, batch=10, out=tmp / "curation.csv")
    check([f["key"] for f in flags] == [ASK["tpl"]], "curate(): flags only keys it was asked about")

    # apply an approved proposal and an approved drop, then rebuild
    import utp.utp as U
    prop = list(csv.DictReader(open(tmp / "proposals.csv", encoding="utf-8")))
    for p in prop:
        p["approve"] = "yes" if p["key"] == ASK["ok"] else "no"
    with open(tmp / "proposals.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(prop[0]))
        w.writeheader()
        w.writerows(prop)
    cur = list(csv.DictReader(open(tmp / "curation.csv", encoding="utf-8")))
    cur[0]["approve"] = "yes"
    with open(tmp / "curation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cur[0]))
        w.writeheader()
        w.writerows(cur)
    U.main(["apply", str(work), str(tmp / "proposals.csv")])
    U.main(["apply", str(work), str(tmp / "curation.csv")])
    rows2, errors, _ = Builder(Pack(work)).build()
    by2 = {r["key"]: r for r in rows2}
    check(not errors and by2[ASK["ok"]]["parts"] == "{water}-{house}" and ASK["tpl"] not in by2,
          f"apply: approved derivation built, approved drop removed, {len(errors)} errors")

    # speech
    vul = Pack("vulcan")
    k = Kokoro()
    wav, ph, dropped = k.say_word(vul, "Sik tok nash-ve kon")
    sent = [c for c in CALLS if c[1] == "/dev/generate_from_phonemes"][-1][2]
    check(wav.startswith(b"RIFF") and sent == {"phonemes": phonemes(vul, "Sik tok nash-ve kon")[0], "voice": "bm_george"}
          and not dropped, f"Kokoro phoneme request for Vulcan: {sent}")
    k.say_text("Hola, ¿cómo estás?", "ef_dora")
    sent = [c for c in CALLS if c[1] == "/v1/audio/speech"][-1][2]
    check(sent["voice"] == "ef_dora" and sent["input"].startswith("Hola"), "Kokoro text request for a human language")

    # tutor: drill twice (second time nothing new is due), then a conversation
    class A:
        reverse = False; speak = True; n = 4; era = None; field = None  # noqa: E702
    std_rows = [r for r in pack.rows()]
    answers = iter([r for r in []])  # noqa
    by = {r["key"]: r for r in std_rows}
    out = []
    first4 = []

    def inp_factory():
        def inp(prompt):
            return "x"
        return inp
    right = T.drill(Pack(work), A, inp=inp_factory(), out=out.append)
    deck = json.loads((tmp / ".utp" / "progress" / "sample.json").read_text(encoding="utf-8"))
    check(right == 0 and len(deck) == 4 and all(c["box"] == 0 for c in deck.values()),
          "drill: 4 cards graded wrong go back to box 0, progress saved")
    keys = list(deck)
    answers = iter([by[k]["east"] for k in keys] + ["/quit"])
    right = T.drill(Pack(work), A, inp=lambda p: next(answers), out=out.append)
    check(right >= 2 and (tmp / ".utp" / "audio" / "last.wav").exists(), f"drill: correct answers advance ({right} right), audio played/saved")

    class B:
        pack = "vulcan"; language = None; level = "beginner"; speak = True  # noqa: E702
    said = iter(["Ushal?", "/quit"])
    out = []
    T.talk(B, inp=lambda p: next(said), out=out.append, llm=m)
    tutor_calls = [c for c in CALLS if c[1] == "/v1/chat/completions" and "patient, exacting tutor" in c[2]["messages"][0]["content"]]
    check(tutor_calls and any("Dictionary entries" in x["content"] for x in tutor_calls[-1][2]["messages"])
          and any("target: Ushal." in line for line in out),
          "talk: tutor prompt + dictionary context sent each turn, TARGET line parsed and spoken")

    # a language's library opened by several requests at once (the Workshop page does this) indexes its public
    # files once, without "UNIQUE constraint failed" or "database is locked"
    import sqlite3
    from utp.core.library import Sources
    lang = tmp / "parallel"
    (lang / "sources" / "public").mkdir(parents=True)
    for i in range(4):
        (lang / "sources" / "public" / f"canon-note-{i}.md").write_text(f"# Note {i}\n\n" + f"Passage {i}. " * 400, encoding="utf-8")
    errors = []

    def open_library():
        try:
            Sources(lang, include_shared=False).close()
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
    threads = [threading.Thread(target=open_library) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    db = sqlite3.connect(str(lang / "sources" / "library.sqlite"))
    docs = db.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    db.close()
    check(not errors and docs == 4, f"sources: 8 requests opening one library at once index its public files once {errors[:2]}")

    from utp.core.llm import lookup
    W = lambda key, form, gloss, kind="core", reg="everyday": {"key": key, "x": form, "gloss": gloss, "pos": "noun",
                                                                  "kind": kind, "register": reg}
    words = [W("voice", "star", "voice"), W("star", "mune", "star"), W("night", "kihzhoo", "night"),
             W("drink-hon", "sesar", "drink (to a superior)", reg="honorific"), W("drink", "makha", "drink"),
             W("translate", "p'i-shele", "translate", "compound"), W("water", "ekas", "water")] + \
        [W(f"pot-{c}", f"ekas-{c}", f"water vessel {c}", "compound") for c in "abcdef"]
    keys = lambda q, **kw: [r["key"] for r in lookup(words, q, "x", 15, **kw)]
    asked, native = keys("Translate: the stars drink tonight."), keys("ekas", weak=2)
    check(set(asked[:3]) == {"star", "night", "drink"} and "voice" not in asked and "translate" not in asked and asked.index("drink") < asked.index("drink-hon")
          and native[0] == "water" and len(native) == 3 and "translate" in keys("What is the word for translate?"),
          f"lookup: English words are not read as the language's words (star), the request's own words are skipped, "
          f"plain words come before honorifics, tonight finds night, loose matches are capped {asked} {native}")

    # answers checked against the dictionary (a small language: the suffix -un, a phrase, a hyphenated compound)
    from utp.core.llm import check_note, check_reply

    class Tiny:
        name = "tiny"; meta = {"derivation": {"standard": "x"}}; typology = {"x": {"plural": "-un"}}  # noqa: E702
    tiny = words + [W("child", "wan", "child"), W("we", "ekh", "we"), W("mountain", "heya", "mountain"),
                    W("hello", "tonk peh", "hello", "phrase"), W("teapot", "ekas-makha", "teapot", "compound")]
    ck = lambda reply, asked=None: check_reply(Tiny, reply, tiny, asked)
    good = ck("TARGET: wan-un makha ekas\nGLOSS: children drink water", "Translate: the child drinks water.")
    kinds = lambda r: {i["word"]: i["kind"] for i in r["issues"]}
    bad = kinds(ck("Sentence: ekas-heya makhq the mountain\nGloss: ekh (walk) heya (mountain)"))
    miss = kinds(ck("Sentence: ekas makha ekas", "Translate: the child drinks water."))
    phrase = ck("TARGET: tonk peh\nTARGET: ekas-makha")
    from utp.core.llm import request_text
    extra = kinds(ck("Sentence: ekas-a makha ekas", request_text("How do I say: we drink water?")))
    check(extra == {"ekas-a": "extra"} and request_text("What is the word for water?") is None
          and request_text("the child drinks", translator=True) == "the child drinks",
          f"answer check: a word that adds a meaning nobody asked for is named (water vessel for water); requests are read "
          f"from 'How do I say:' anywhere and from every translator message {extra}")
    check(not good["issues"] and good["words"] == 3 and not phrase["issues"] and phrase["words"] == 2
          and bad == {"ekas-heya": "compound", "makhq": "unknown", "the mountain": "english", "ekh": "meaning"}
          and miss == {"child": "missing"} and "wan" in check_note(ck("Sentence: ekas makha ekas", "Translate: the child"))
          and check_note(good).startswith("\n\n---\n✓") and check_note({"words": 0, "issues": []}) == "",
          f"answer check: endings, phrases and compounds pass; made-up compounds, unknown words, English left in, wrong "
          f"meanings and untranslated words are named {bad} {miss}")

    # listening: a transcription server, and what was said matched to the dictionary by sound
    from utp.core import hearing as H
    os.environ["UTP_WHISPER_URL"] = base
    heard = H.transcribe(b"RIFFfakeWAVE", ctype="audio/wav")
    sent = [c for c in CALLS if c[1] == "/v1/audio/transcriptions"][-1][2]
    said = H.listen(b"RIFFfakeWAVE", pack=Tiny, expected="wan makha ekas", ctype="audio/wav", rows=tiny)
    english = H.match(Tiny, "the child drinks water", tiny)
    check(heard["text"] == "Wan mocha eh kas." and heard["language"] == "en" and b'filename="speech.wav"' in sent
          and b'name="response_format"' in sent and said["said"] == "wan makha ekas" and said["score"]["verdict"] == "right"
          and [m["gloss"] for m in said["matches"]] == ["child", "drink", "water"]
          and not any(m["word"] for m in english) and H.score("one marker", "wan makha ekas")["verdict"] == "again"
          and H.score("wan sisar ekas", "wan makha ekas")["verdict"] == "close",
          f"listen: a recording goes to the transcription server; 'Wan mocha eh kas' is heard as wan makha ekas and "
          f"scored right, plain English stays English, a poor try is 'again', one wrong word is only 'close' {said['said']!r} {said['score']['score']}")
    del os.environ["UTP_WHISPER_URL"]

    # free speech (no line to say): a human language Whisper is sure of is heard as itself; anything else is heard in
    # Latin letters, listening for the words of the reply being answered
    pieces = lambda text: [(m["heard"], m["word"]) for m in H.match(Tiny, text, tiny, english=True)]
    hint = H.hint(Tiny, tiny, context="**Wan** drinks. Try: *wan makha ekas*, the child drinks water.")
    calls, real_detect, real_tr = [], H.detect, H.transcribe
    H.transcribe = lambda audio, **kw: calls.append(kw) or {"text": {"es": "El niño bebe agua."}.get(kw.get("language"), "wan makha eka s"),
                                                            "language": kw.get("language") or "en", "probability": 1.0}
    try:
        H.detect = lambda audio, ctype=None: {"language": "es", "probability": 0.99}
        spanish = H.listen(b"x", pack=Tiny, rows=tiny, context="wan makha ekas")
        H.detect = lambda audio, ctype=None: {"language": "de", "probability": 0.71}     # what Whisper makes of Vulcan
        vulcan = H.listen(b"x", pack=Tiny, rows=tiny, context="Try: wan makha ekas")
    finally:
        H.detect, H.transcribe = real_detect, real_tr
    check(pieces("wan ekh") == [("wan", "wan"), ("ekh", "ekh")] and pieces("ek wan")[0] == ("ek", None)
          and pieces("eka s")[0] == ("eka s", "ekas") and hint.lower().split()[:3] == ["wan", "makha", "ekas"]
          and "drinks" not in hint and "child" not in hint
          and spanish["said"] == "El niño bebe agua." and calls[0]["language"] == "es" and not calls[0].get("prompt")
          and vulcan["said"] == "wan makha ekas" and calls[1]["language"] == "en" and calls[1]["prompt"].startswith("wan makha ekas"),
          f"listen: free speech: Spanish Whisper is sure of stays Spanish (not translated into English); Vulcan is heard "
          f"listening for the reply's words ({hint!r}); short words must match exactly, split pieces join {pieces('eka s wan')}")
    real_installed, real_decode = H.installed, H._decode
    H._decode = lambda audio: [0.0]                  # the checks before a model loads, not the sound itself
    from utp.core import guard as G
    real_mem = G.memory
    try:
        H.installed = lambda: False
        try:
            H.transcribe(b"x")
            not_here = ""
        except H.HearingError as e:
            not_here = str(e)
        H.installed, G.memory = (lambda: True), (lambda: (0.5, 8.0))
        try:
            H.transcribe(b"x")
            no_room = ""
        except H.HearingError as e:
            no_room = str(e)
    finally:
        H.installed, G.memory, H._decode = real_installed, real_mem, real_decode
    check("setup whisper" in not_here and no_room.startswith("Only 0.5 GB"),
          "listen: with no faster-whisper here it says how to set it up; with too little memory the model is not loaded")

    from utp.core import guard as G, models as M, setup as SU
    real = (G.memory, G.need_gb, G.loaded, G.lower_priority)
    try:
        G.lower_priority = lambda *a, **k: 0
        G.memory, G.need_gb, G.loaded = (lambda: (1.0, 8.0)), (lambda url, m: 1.7), (lambda url, m: False)
        local = M.Model(url="http://localhost:9/v1", model="tiny", provider="ollama")
        try:
            local.chat([{"role": "user", "content": "hi"}])
            refused = ""
        except M.ModelError as e:
            refused = str(e)
        far_ok = True
        try:
            G.check("http://192.168.1.20:11434/v1", "tiny")        # another machine: its memory is not ours to judge
        except G.NoRoom:
            far_ok = False
        G.loaded = lambda url, m: True
        try:
            G.check("http://127.0.0.1:11434/v1", "tiny")           # already loaded: nothing more to load
            loaded_ok = True
        except G.NoRoom:
            loaded_ok = False
        G.memory, G.loaded = (lambda: (4.0, 8.0)), (lambda url, m: False)
        try:
            G.check("http://127.0.0.1:11434/v1", "tiny")
            roomy_ok = True
        except G.NoRoom:
            roomy_ok = False
    finally:
        G.memory, G.need_gb, G.loaded, G.lower_priority = real
    order, busy = [], threading.Event()

    def hold():
        with G.one_at_a_time("http://localhost:11434/v1"):
            order.append("first in"); busy.set(); time.sleep(0.3); order.append("first out")
    th = threading.Thread(target=hold); th.start(); busy.wait(2)
    with G.one_at_a_time("http://localhost:11434/v1"):
        order.append("second in")
    th.join()
    check(refused.startswith("Only 1.0 GB of memory is free") and "could freeze" in refused and far_ok and loaded_ok
          and roomy_ok and order == ["first in", "first out", "second in"],
          "guard: a model on this computer is refused when it would not fit (with what to do), not when it is loaded "
          "or there is room or it runs elsewhere; local requests take turns")
    real_stop, stopped = G.stop_runner, []
    try:
        G.stop_runner = lambda url, model: stopped.append(model) or 1
        w = G.Watch("http://localhost:11434/v1", "tiny", floor=10 ** 6, every=0.05)   # any memory is "too little"
        with w:
            time.sleep(0.3)
        calm = G.Watch("http://localhost:11434/v1", "tiny", floor=-1, every=0.05)
        with calm:
            time.sleep(0.2)
    finally:
        G.stop_runner = real_stop
    check(w.tripped is not None and stopped == ["tiny"] and w.message().startswith("Stopped the local model")
          and calm.tripped is None,
          "watch: while a local model answers, memory running short stops it at once (and says why); otherwise it "
          "is left alone")
    SU_dir = tmp / "svc"
    SU_dir.mkdir()
    real_dir = SU.services_dir
    try:
        SU.services_dir = lambda: SU_dir
        SU._write_launcher("Start Test", ["python", "-c", "pass"], tmp, env={"OMP_NUM_THREADS": "2"})
        # Kokoro: started straight from its environment (no install, no download), and not without memory for it
        (SU_dir / "kokoro-fastapi" / ".venv" / ("Scripts" if os.name == "nt" else "bin")).mkdir(parents=True)
        fake_py = SU.kokoro_command()[0][0]
        open(fake_py, "w").close()
        SU.write_kokoro_launcher()
        kl = (SU_dir / ("Start Kokoro.bat" if os.name == "nt" else "Start Kokoro.sh")).read_text(encoding="utf-8")
        real_get, real_mem, started = SU._get, G.memory, []
        real_detached = SU._detached
        SU._get, G.memory = (lambda url, timeout=2: (None, None)), (lambda: (0.9, 8.0))
        SU._detached = lambda *a, **k: started.append(a)
        try:
            SU.start_kokoro(lambda s: None, wait=0)
            refused = ""
        except RuntimeError as e:
            refused = str(e)
        G.memory = lambda: (4.0, 8.0)
        SU.start_kokoro(lambda s: None, wait=0)
        SU._get, G.memory, SU._detached = real_get, real_mem, real_detached
        cmd, env = SU.kokoro_command()
        check(refused.startswith("Only 0.9 GB") and len(started) == 1 and started[0][0][1:4] == ["-m", "uvicorn", "api.src.main:app"]
              and "127.0.0.1" in cmd and "install" not in " ".join(cmd) and env["OMP_NUM_THREADS"]
              and "start kokoro" in kl and (os.name != "nt" or "if errorlevel 1 pause" in kl),
              f"Kokoro starts from its own environment without reinstalling, on this computer only, and is refused "
              f"when memory is short {refused[:60]!r}")
    finally:
        SU.services_dir = real_dir
    launcher = (SU_dir / ("Start Test.bat" if os.name == "nt" else "Start Test.sh")).read_bytes()
    check(b"OMP_NUM_THREADS" in launcher and (b"/BELOWNORMAL" in launcher or b"nice -n 10" in launcher)
          and b"\r\r" not in launcher and SU.edge_name("qwen3:1.7b") == "utp-edge-qwen3-1.7b",
          "launchers start services below normal priority with their threads capped; the edge model's name")
    srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n".join(report))
    print("ALL PASS" if not fails else f"{fails} FAILURES")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
