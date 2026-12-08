"""UTP listening: speech to text with faster-whisper, and what was said matched to a language's dictionary.

Kokoro speaks a language (speech.py); this hears it. Two ways, set in Settings > Speech or config.json "listen":

  in this program   faster-whisper (CTranslate2) on the CPU, int8, one thread per physical core. `utp.py setup
                    whisper` installs it and downloads a model once (into $UTP_HOME/whisper); the model loads on
                    the first request, when there is memory for it, and unloads after two idle minutes.
  a server          "url": any OpenAI-compatible transcription server (POST /v1/audio/transcriptions), such as
                    the UTP's own server, Speaches, or a hosted one. UTP_WHISPER_URL wins over Settings.

Whisper knows human languages, not constructed ones: it writes a Vulcan sentence as English letters that sound
alike ("eh kas"). So for a language of the UTP, each word heard is matched by its sound to the dictionary
(`match`), and when the person was asked to say something (the tutor's TARGET), what they said is scored against
it (`score`). Speaking freely, a human language Whisper is sure of is heard as itself (`detect`); anything else is
heard in English letters, listening for the words of the reply being answered (`hint`). Whisper can also put other
languages into English (task "translate").
"""
import difflib
import io
import json
import os
import re
import threading
import time
import unicodedata
import urllib.request
import uuid

# Whisper models faster-whisper fetches by name: (download MB, memory GB on the CPU at int8, what it suits)
MODELS = {"tiny": (75, 0.3, "fastest, rough"), "base": (145, 0.4, "a laptop such as a Surface Pro 5"),
          "small": (470, 0.8, "16 GB of memory"), "medium": (1500, 1.8, "a server"),
          "large-v3-turbo": (1600, 2.0, "a server; the best for many languages")}
IDLE = 120                 # seconds without a request before the local model leaves memory
SURE = 0.85                # how sure Whisper must be of a human language to hear it as that, not as the UTP's
SPELL = 0.8                # how alike a heard word must be to be written as the dictionary word it sounds like
_LOCK = threading.Lock()
_LOADED = {"name": None, "model": None, "used": 0.0}


class HearingError(Exception):
    pass


def settings():
    from .config import load
    cfg = dict(load().get("listen") or {})
    url = os.environ.get("UTP_WHISPER_URL") or cfg.get("url") or ""
    model = os.environ.get("UTP_WHISPER_MODEL") or cfg.get("model") or "base"
    return {"url": url.rstrip("/"), "model": model}


def models_dir():
    from .config import home
    return home() / "whisper"


def installed():
    """Is faster-whisper importable here (also when it was installed after this program started)?"""
    import importlib
    import importlib.util
    if importlib.util.find_spec("faster_whisper"):
        return True
    try:
        import site
        site.addsitedir(site.getusersitepackages())
        importlib.invalidate_caches()
    except Exception:
        return False
    return bool(importlib.util.find_spec("faster_whisper"))


def recommend(mem_gb=None):
    if mem_gb is None:
        from .guard import memory
        mem_gb = memory()[1]
    return "base" if not mem_gb or mem_gb < 12 else "small"


# ---------- speech to text ----------
def _load(name):
    """The local model, loaded once (after a memory check), kept until IDLE seconds pass unused."""
    from . import guard
    if _LOADED["name"] == name and _LOADED["model"] is not None:
        return _LOADED["model"]
    if not installed():
        raise HearingError("faster-whisper is not installed here: Settings > Local services > Whisper, or "
                           "utp.py setup whisper (or give the address of a transcription server in Settings > Speech)")
    need = MODELS.get(name, (0, 1.0, ""))[1]
    avail = guard.memory()[0]
    if avail is not None and avail < need + guard.MARGIN_GB:
        raise HearingError(f"Only {avail:.1f} GB of memory is free, and the Whisper {name} model needs about {need} GB "
                           f"plus room for the system. Close some programs (or a local model) and try again.")
    from faster_whisper import WhisperModel
    _LOADED.update(name=None, model=None)
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=guard.physical_cores(),
                         download_root=str(models_dir()))
    _LOADED.update(name=name, model=model, used=time.time())
    threading.Thread(target=_unload_when_idle, daemon=True, name="utp-whisper-idle").start()
    return model


def _unload_when_idle():
    while True:
        time.sleep(15)
        with _LOCK:
            if _LOADED["model"] is None:
                return
            if time.time() - _LOADED["used"] > IDLE:
                _LOADED.update(name=None, model=None)
                return


def _decode(audio):
    """Any recording (webm, ogg, m4a, wav, mp3) as 16 kHz mono samples, the way Whisper takes them. Done here with
    PyAV's plain API rather than faster-whisper's own reader, which breaks when PyAV changes (PyAV 19 dropped an
    argument faster-whisper 1.2 passes)."""
    import av
    import numpy as np
    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    parts = []
    try:
        with av.open(io.BytesIO(audio), mode="r") as c:
            for frame in c.decode(audio=0):
                frame.pts = None
                parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
            parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    except av.error.FFmpegError as e:
        raise HearingError(f"could not read the recording: {e}")
    return (np.concatenate(parts) if parts else np.zeros(0, np.int16)).astype(np.float32) / 32768.0


def _local(audio, model, language, prompt, task):
    samples = _decode(audio)
    if not len(samples):
        raise HearingError("the recording has no sound in it")
    with _LOCK:                                   # one at a time: a second request waits rather than doubling memory
        m = _load(model)
        _LOADED["used"] = time.time()
        segments, info = m.transcribe(samples, language=language, task=task, initial_prompt=prompt or None,
                                      beam_size=1, vad_filter=True, condition_on_previous_text=False,
                                      temperature=0.0)   # one pass: falling back to warmer ones took 3.8 s, not 1.1,
                                                         # and made a phrase come out differently each time
        text = " ".join(s.text.strip() for s in segments).strip()
        _LOADED["used"] = time.time()
    return {"text": text, "language": info.language, "probability": round(float(info.language_probability), 2),
            "duration": round(float(info.duration), 1)}


def _multipart(fields, audio, filename, ctype):
    b = uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        if v not in (None, ""):
            out.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    out.write(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
              f'Content-Type: {ctype}\r\n\r\n'.encode("utf-8"))
    out.write(audio)
    out.write(f"\r\n--{b}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={b}"


def _remote(audio, url, model, language, prompt, task, ctype, timeout=120):
    path = "/v1/audio/translations" if task == "translate" else "/v1/audio/transcriptions"
    base = re.sub(r"/v1/?$", "", url)
    ext = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/mp4": "m4a", "audio/ogg": "ogg", "audio/mpeg": "mp3"}
    body, header = _multipart({"model": model, "language": language, "prompt": prompt, "response_format": "verbose_json"},
                              audio, "speech." + ext.get(ctype.split(";")[0], "webm"), ctype)
    req = urllib.request.Request(base + path, data=body, headers={"Content-Type": header})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read())
    except Exception as e:
        raise HearingError(f"the transcription server at {base} did not answer: {e}")
    lang = (j.get("language") or "").lower()
    return {"text": (j.get("text") or "").strip(), "language": NAMES.get(lang, lang),
            "probability": j.get("language_probability"), "duration": j.get("duration")}


NAMES = {"english": "en", "spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt",
         "japanese": "ja", "chinese": "zh", "hindi": "hi", "russian": "ru", "arabic": "ar", "korean": "ko"}


def transcribe(audio, language=None, prompt=None, task="transcribe", ctype="audio/webm"):
    """{text, language (ISO code), probability, duration} for recorded speech (webm, ogg, m4a, wav, mp3)."""
    if not audio:
        raise HearingError("no sound was recorded")
    s = settings()
    if s["url"]:
        return _remote(audio, s["url"], s["model"], language, prompt, task, ctype)
    return _local(audio, s["model"], language, prompt, task)


def detect(audio, ctype="audio/webm"):
    """Which human language the recording is in: {language, probability}, and text when finding out meant hearing it
    all (a server has no way to only detect). In this program only the start is looked at, which is quick."""
    if not audio:
        raise HearingError("no sound was recorded")
    s = settings()
    if s["url"]:
        return _remote(audio, s["url"], s["model"], None, None, "transcribe", ctype)
    samples = _decode(audio)
    if not len(samples):
        raise HearingError("the recording has no sound in it")
    with _LOCK:
        m = _load(s["model"])
        _LOADED["used"] = time.time()
        lang, prob, _ = m.detect_language(audio=samples, vad_filter=True)
    return {"language": lang, "probability": round(float(prob), 2)}


# ---------- what was said, in a language of the UTP ----------
SOUND = [("ay", "e"), ("ey", "e"), ("ai", "e"), ("ph", "f"), ("ck", "k"), ("qu", "kw"), ("c", "k"), ("q", "k"), ("x", "ks"), ("y", "i"), ("ee", "i"),
         ("oo", "u"), ("ou", "u"), ("ah", "a"), ("eh", "e"), ("uh", "u")]


def sound_key(text):
    """Letters reduced to roughly how they sound, so Whisper's English spelling of a word ("eh-kas", "mocha") lands
    near its dictionary form (ekas, makha). Apostrophes, hyphens, spaces and doubled letters do not count."""
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(c for c in s if c.isascii() and c.isalpha())
    for a, b in SOUND:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


def _similar(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def _forms(pack, rows=None):
    std = pack.meta["derivation"]["standard"]
    rows = rows or pack.rows()
    by = {}
    for r in rows:
        f = (r.get(std) or "").strip()
        if f and " " not in f:
            k = sound_key(f)
            if k and k not in by:
                by[k] = (f, re.split(r"[,;(]", r.get("gloss", ""))[0].strip())
    return by


def _needed(key, cutoff):
    """How alike a heard sound must be to a dictionary word's: short words match nearly anything ("er", "the" for
    te), so up to three sounds must be the same, and four or five may differ by little."""
    return 1.0 if len(key) <= 3 else max(cutoff, 0.8) if len(key) <= 5 else cutoff


def match(pack, text, rows=None, cutoff=0.72, english=False):
    """Each word heard, with the dictionary word it sounds most like: [{heard, word, gloss, score}] (word None when
    nothing is close). Up to three heard pieces are also tried together, since Whisper splits words it does not know
    ("na-sh-veh" for nash-ve). english: English words may stand for the language's words ("mocha" for makha), as when
    the person was asked to say something; otherwise an English word heard is taken as English."""
    from . import llm
    rows = rows or pack.rows()
    by = _forms(pack, rows)
    keys = list(by)
    plain = set() if english else llm._english(rows) | llm.STOP
    toks = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)*", text or "")

    def word(i, n):
        if any(t.lower() in plain for t in toks[i:i + n]):
            return None
        heard = " ".join(toks[i:i + n])
        k = sound_key(heard)
        hit = difflib.get_close_matches(k, keys, n=1, cutoff=_needed(k, cutoff)) if k else []
        if not hit or (n > 1 and _similar(k, hit[0]) < 0.85):
            return None
        return {"heard": heard, "word": by[hit[0]][0], "gloss": by[hit[0]][1], "score": round(_similar(k, hit[0]), 2)}

    # the split of the whole that places the most, best: "Sik tok" is sik + tok (two exact words), not seetok; "nash
    # veir" is nash-veh, not nash and an unknown
    best = [(0.0, [])] * (len(toks) + 1)
    for i in range(len(toks) - 1, -1, -1):
        options = [(best[i + 1][0], [{"heard": toks[i], "word": None, "gloss": "", "score": 0.0}] + best[i + 1][1])]
        for n in (1, 2, 3):
            w = word(i, n) if i + n <= len(toks) else None
            if w:
                options.append((w["score"] * n + best[i + n][0], [w] + best[i + n][1]))
        best[i] = max(options, key=lambda o: (round(o[0], 6), -len(o[1])))   # a tie goes to fewer, longer words: "eh kas" is ekas
    return best[0][1]


def score(heard, expected):
    """How close what was said is to what was asked: {score 0 to 1, verdict right/close/again, words: [{word,
    heard, score}]} (each expected word against the best stretch of what was heard)."""
    want = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", expected or "")
    got = sound_key(heard)
    whole = _similar(got, sound_key(expected))
    words = []
    toks = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", heard or "")
    for w in want:
        k = sound_key(w)
        best = max(((_similar(k, sound_key(" ".join(toks[a:b]))), " ".join(toks[a:b]))
                    for a in range(len(toks)) for b in range(a + 1, min(len(toks), a + 3) + 1)), default=(0.0, ""))
        words.append({"word": w, "heard": best[1], "score": round(best[0], 2)})
    s = sum(w["score"] for w in words) / len(words) if words else whole
    worst = min((w["score"] for w in words), default=whole)
    verdict = "right" if s >= 0.8 and worst >= 0.75 else "close" if s >= 0.6 else "again"   # every word must be there
    return {"score": round(s, 2), "verdict": verdict, "words": words}


_SAMPLE = {}


def hint(pack, rows=None, context=None, size=12, limit=600):
    """What Whisper is told before it listens for the language: the language's words in `context` (what was just
    said to the person, which they will likely answer with), as written there, then a fixed sample of its vocabulary.
    Without it Whisper hears a Vulcan sentence as German, Welsh or Arabic. Measured on the Surface (Kokoro speaking,
    base model), mean likeness of what was heard to what was said: no hint 0.68; the reply's words and twelve sample
    words 0.84, with tonk'peh and wan makha ekas heard as written. A long sample is worse: its words appear in the
    transcript ("ikhik-e'os" for ekas)."""
    from . import llm
    rows = rows or pack.rows()
    by = _forms(pack, rows)
    plain = llm._english(rows) | llm.STOP
    seen, words = set(), []
    for t in re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", context or ""):
        k = sound_key(t)
        if k in by and k not in seen and t.lower() not in plain:
            seen.add(k)
            words.append(t)
    words = words[-60:]
    if pack.name not in _SAMPLE:
        import random
        forms = sorted({f for f, _ in by.values() if 2 < len(f) < 12})
        _SAMPLE[pack.name] = random.Random(pack.name).sample(forms, min(size, len(forms)))
    sample = [f for f in _SAMPLE[pack.name] if sound_key(f) not in seen]
    text = "" if words else f"{pack.meta.get('language', pack.name)}: "
    for w in words + sample:
        if len(text) + len(w) + 1 > limit:
            break
        text += w + " "
    return text.strip()


def _english_share(pack, text, rows):
    from . import llm
    plain = llm._english(rows) | llm.STOP
    toks = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)*", text or "")
    return sum(1 for t in toks if t.lower() in plain) / len(toks) if toks else 0.0


def listen(audio, pack=None, expected=None, task="transcribe", ctype="audio/webm", rows=None, context=None):
    """Speech in, what it says out. With a language of the UTP: its words matched to the dictionary, and (expected:
    what the person was asked to say) a score. context: what was last said to the person (the tutor's or chat's
    reply), whose words of the language Whisper is told to listen for. {text, language, heard: in English or the
    language, said: the text to use (the dictionary's spelling when it was the language), matches, in_language,
    score?}"""
    t0 = time.time()
    rows = (rows or pack.rows()) if pack else None
    if not pack or task == "translate":
        r = transcribe(audio, task=task, ctype=ctype)
        return {**r, "said": r["text"], "seconds": round(time.time() - t0, 1)}
    if not expected:
        # A human language Whisper is sure of (Spanish 0.99) is heard as itself: told to write English, Whisper would
        # translate it. Vulcan is never sure (German 0.71, Welsh 0.35, Arabic 0.38), and English goes on as below.
        d = detect(audio, ctype)
        if d["language"] != "en" and (d.get("probability") or 0) >= SURE:
            r = d if "text" in d else transcribe(audio, language=d["language"], task=task, ctype=ctype)
            return {**r, "said": r["text"], "matches": [], "in_language": 0.0, "seconds": round(time.time() - t0, 1)}
    # the language in Latin letters, close to its sounds, listening for its words; English comes through as English
    r = transcribe(audio, language="en", prompt=expected or hint(pack, rows, context), task=task, ctype=ctype)
    out = {**r, "said": r["text"]}
    m = match(pack, r["text"], rows, english=bool(expected)) if r["text"] else []
    share = sum(1 for x in m if x["word"]) / len(m) if m else 0.0
    out.update(matches=m, in_language=round(share, 2))
    if share >= 0.5:
        out["said"] = " ".join(x["word"] if x["word"] and x["score"] >= SPELL else x["heard"] for x in m)
        out["heard_as"] = pack.meta.get("language", pack.name)
    elif not expected and _english_share(pack, r["text"], rows) < 0.6:
        out["language"] = None             # neither: English was only how it was written down, so do not call it that
    if expected:
        out["score"] = score(out["text"], expected)
    out["seconds"] = round(time.time() - t0, 1)
    return out
