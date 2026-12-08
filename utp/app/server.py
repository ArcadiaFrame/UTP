"""The UTP app: chat, files, Labs, courses and every engine tool, served on this machine.

  python3 utp/app/server.py [--port 8765] [--open] [--language vulcan] [--page lab|course]
  python3 utp/utp.py app                       the same
  desktop/  (Electron)                         the same, in its own window

Standard library only, so it runs anywhere Python 3.8+ runs, with or without internet.
It listens on 127.0.0.1 only. The model is whatever utp.py config (or the Settings
screen) chose: Anthropic, an OpenAI-compatible server, or Ollama.

With UTP_MODE=server it is a shared server instead (docs/SERVER.md): accounts and roles
(utp/app/accounts.py), CSRF tokens, an allowed-hosts list, and UTP_HOST / UTP_PORT to listen on.
"""
import argparse
import contextlib
import csv
import hmac
import json
import mimetypes
import os
import pathlib
import re
import subprocess
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO))

from utp.core import expand as X  # noqa: E402
from utp.core import interlingua as I  # noqa: E402
from utp.core import config as C  # noqa: E402
from utp.core import guard  # noqa: E402
from utp.core import learn, llm, models as M, newlang  # noqa: E402
from utp.core.pack import Pack, available, languages_dir  # noqa: E402
from utp.app import accounts as A  # noqa: E402

UI = HERE / "ui"
BUILD_LOCK = threading.Lock()          # one apply or rebuild at a time: they rewrite the same dictionary files
HIDDEN = {".git", "__pycache__", "node_modules", ".DS_Store", "dist", "out"}
EDITABLE = {".md", ".csv", ".json", ".txt"}
MAX_READ = 2_000_000
RUNNABLE = {"build", "new", "expand", "apply", "sentences", "topics", "lab", "course", "card", "stats", "packs",
            "derive", "root", "tree", "profile", "context", "render", "parse", "models", "export", "propose", "curate",
            "sources", "audit", "sounds"}


def roots():
    """The folders the app may show: the repository, the languages folder, and your workspaces.
    Paths the page sees: "<repo path>", "languages/<…>", "ws/<name>/<…>"."""
    r = {"": REPO, "languages": languages_dir().resolve()}
    for w in C.workspaces():
        r["ws/" + w["name"]] = w["path"].resolve()
    return r


def resolve(rel):
    """A path the app may show, from the page's form of it; anything else is refused."""
    rel = (rel or "").replace("\\", "/").strip("/")
    base, rest = REPO, rel
    for prefix, folder in sorted(roots().items(), key=lambda kv: -len(kv[0])):
        if prefix and (rel == prefix or rel.startswith(prefix + "/")):
            base, rest = folder, rel[len(prefix):].strip("/")
            break
    p = (base / rest).resolve()
    if p != base and base not in p.parents:
        raise PermissionError("outside the folders this app may show")
    return p


def relpath(p):
    p = pathlib.Path(p).resolve()
    for prefix, folder in sorted(roots().items(), key=lambda kv: -len(kv[0])):
        if prefix and (p == folder or folder in p.parents):
            rest = str(p.relative_to(folder)).replace(os.sep, "/")
            return prefix if rest == "." else f"{prefix}/{rest}"
    return str(p.relative_to(REPO)).replace(os.sep, "/")


def server_areas():
    """Server mode: the only folders pages may read or write: each language's home and pack folder, the
    languages folder and the workspaces (never the engine, the settings or anything else on the server)."""
    areas = [languages_dir().resolve()] + [w["path"].resolve() for w in C.workspaces()]
    for name in available():
        try:
            p = Pack(name)
        except Exception:
            continue
        areas += [p.home.resolve(), p.dir.resolve()]
    return areas


def language_of(path):
    """The language whose folder holds this file, if any."""
    path = pathlib.Path(path).resolve()
    for name in available():
        try:
            home = Pack(name).home
        except Exception:
            continue
        if path == home or home in path.parents:
            return name
    return None


PAGES_LOCK = threading.Lock()


def _newest(*paths):
    """The latest change time among files (globs allowed); 0 if none exist."""
    times = []
    for p in paths:
        p = pathlib.Path(p)
        for f in (p.parent.glob(p.name) if "*" in p.name else [p]):
            try:
                times.append(f.stat().st_mtime)
            except OSError:
                pass
    return max(times, default=0)


def _stale(page, sources):
    """A generated page that is missing, or older than what it is built from."""
    try:
        return not page.exists() or page.stat().st_mtime < sources
    except OSError:
        return True


def ensure_pages(p):
    """Build a language's Lab and course when they are missing (a fresh clone keeps only their sources) or older than
    their templates, generators or dictionary (after a git pull or an app update), so every page has the current
    features and words."""
    try:
        with PAGES_LOCK:                                  # several requests list languages at once: build once
            engine = _newest(HERE / "lab.template.html", HERE / "course.template.html", REPO / "utp" / "core" / "learn.py")
            if p.buildable and p.path("lexicon").exists():
                src = max(engine, _newest(p.path("lexicon"), p.dir / "pack.json"))
                if any(_stale(p.learning(k), src) for k in ("lab", "course") if p.learning(k)):
                    learn.build_all(p)
            elif "expand" in p.meta:
                cwd = (p.root / p.meta["expand"]["cwd"]).resolve()
                words = _newest(cwd / "lexicon" / "*.csv", cwd / "corpus" / "*.csv", cwd / "corpus" / "*.json", p.dir / "pack.json")
                if p.learning("utp_lab") and _stale(p.learning("utp_lab"), max(engine, words)):
                    learn.build_lab(p)
                for key, tool, template in (("lab", "build_lab.py", "lab.template.html"), ("course", "build_course.py", "course.template.html")):
                    f = p.learning(key)
                    if f and (cwd / "tools" / tool).exists() and _stale(f, max(words, _newest(cwd / "tools" / tool, cwd / "tools" / template))):
                        subprocess.run([sys.executable, f"tools/{tool}"], cwd=cwd, capture_output=True, **guard.NO_WINDOW)
            # every language's etymology Lab: from its words, laws, sources and decisions
            files = p.meta.get("files", {})
            own = [(p.root / p.meta["expand"]["cwd"]).resolve()] if "expand" in p.meta else []
            src = _newest(HERE / "etymology.template.html", HERE / "lab.template.html", REPO / "utp" / "core" / "learn.py",
                          p.dir / "pack.json", *(p.path(k) for k in ("lexicon", "sound_laws") if k in files),
                          p.home / "audit" / "attested.csv", p.home / "design" / "decisions.json", p.home / "concepts.csv",
                          p.home / "sources" / "public" / "*.md", *(d / "corpus" / "*.csv" for d in own))
            if ((p.buildable and "lexicon" in files and p.path("lexicon").exists()) or own) and _stale(learn.etymology_path(p), src):
                learn.build_etymology(p)
    except Exception:
        traceback.print_exc()


def languages():
    out = []
    for name in available():
        try:
            p = Pack(name)
        except Exception as e:
            out.append({"id": name, "error": str(e)})
            continue
        ensure_pages(p)
        pages = {}
        for key in ("lab", "course", "utp_lab"):
            f = p.learning(key)
            if f and f.exists():
                pages[key] = relpath(f)
        if learn.etymology_path(p).exists():
            pages["etymology"] = relpath(learn.etymology_path(p))
        if "utp_lab" not in pages and "lab" in pages and p.buildable:
            pages["utp_lab"] = pages["lab"]
        try:
            n = sum(1 for _ in open(p.path("lexicon"), encoding="utf-8")) - 1
        except OSError:
            n = 0
        out.append({"id": name, "language": p.meta.get("language", p.name), "name": p.name, "buildable": p.buildable,
                    "expandable": p.buildable or "expand" in p.meta, "home": relpath(p.home), "pages": pages,
                    "entries": n, "branches": p.meta["derivation"]["branches"], "fixture": name == "sample"})
    return out


# ---------- chat ----------
def system_prompt(language, mode, messages, files, resolver=None, light=False):
    """light: for a small local model (a connection marked "small model"): fewer, shorter dictionary entries, no
    design notes or README, shorter files, and a reminder to keep to the entries."""
    resolve_file = resolver or resolve
    parts = []
    if language:
        pack = Pack(language)
        lang = pack.meta.get("language", pack.name)
        if mode == "tutor":
            parts.append(llm.section("Tutor").replace("{LANGUAGE}", lang).replace("{LEVEL}", "beginner"))
        elif mode == "translator":
            parts.append(llm.section("Translator and writer"))
        else:
            parts.append(llm.section("Assistant in the app"))
        recent = " ".join(m["content"] for m in messages[-4:] if m["role"] == "user")
        parts.append(llm.context(pack, recent, limit=15 if light else 40, compact=light))
        notes = "" if light else X.design_notes(pack, 2500)
        if notes and mode != "tutor":
            parts.append("Design notes for this language:\n" + notes)
    else:
        parts.append("You are the assistant in the UTP app, a toolkit for building constructed languages "
                     "(sound laws, roots, derivation, dictionaries, grammar frames, Labs and courses). "
                     "Help the person design, build, learn and write in their languages. When they ask for new "
                     "vocabulary, suggest the Grow tool or `utp.py expand` rather than inventing words.")
        readme = REPO / "README.md"
        if readme.exists() and not light:
            parts.append(readme.read_text(encoding="utf-8")[:3000])
    for rel in files or []:
        try:
            p = resolve_file(rel)
            parts.append(f"File {rel}:\n```\n{p.read_text(errors='replace', encoding='utf-8')[:4000 if light else 20000]}\n```")
        except Exception as e:
            parts.append(f"(could not read {rel}: {e})")
    if light and language:
        parts.append("Keep answers short. Use only words from the dictionary entries above; if a word is not there, "
                     "say so rather than making one up.")
    return "\n\n".join(parts)


LCARS = ("cerritos", "titan", "tng", "voyager", "utopia", "tos")   # the Terminal theme's LCARS colours (ui/lcars.css)
PALETTES = ("amber-blue", "amber", "blue") + LCARS + ("custom",)     # custom: an LCARS base with your own act, go, label
SHAPES = ("cut", "square", "rounded", "lcars")
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _custom(c):
    """A Custom colour mix, cleaned: {base: an LCARS palette, act, go, label: #rrggbb} (bad colours dropped)."""
    c = c if isinstance(c, dict) else {}
    out = {"base": c.get("base") if c.get("base") in LCARS else "titan"}
    out.update({k: c[k].lower() for k in ("act", "go", "label") if isinstance(c.get(k), str) and HEX.fullmatch(c[k])})
    return out


def theme_tag(prefs=None):
    """The theme and look for a page; on a shared server, the signed-in person's own choices win."""
    a = {**C.load().get("app", {}), **{k: v for k, v in (prefs or {}).items() if k in A.APPEARANCE}}
    t = a.get("theme", "system")
    t = t if t in ("system", "light", "dark", "terminal") else "system"
    look = {"layout": a.get("layout", "auto"), "year": a.get("year", 2371), "sounds": bool(a.get("sounds")),
            "palette": a.get("palette") if a.get("palette") in PALETTES else "amber-blue",
            "shape": a.get("shape") if a.get("shape") in SHAPES else "cut",
            "glass": bool(a.get("glass")), "custom": _custom(a.get("custom"))}
    return ('<link rel="stylesheet" href="/ui/vendor/fonts/courier-prime.css"><link rel="stylesheet" href="/ui/lcars.css">'
            '<script src="/ui/paint.js"></script>'
            f'<script>window.UTP_THEME={json.dumps(t)};window.UTP_LOOK={json.dumps(look)};'
            'var d=document.documentElement;utpPaint(d,UTP_LOOK,false);'
            'if(UTP_THEME!=="system")d.dataset.theme=UTP_THEME;</script>').encode()


ASSISTANT_TAG = ('<script>window.UTP_LANGUAGE={lang};</script><script src="/ui/assistant.js" defer></script>'
                 '<script src="/ui/speak.js" defer></script>')


class Handler(BaseHTTPRequestHandler):
    server_version = "UTP/1"

    def log_message(self, fmt, *args):
        if os.environ.get("UTP_LOG"):
            sys.stderr.write("%s\n" % (fmt % args))

    # ---------- plumbing ----------
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, obj)

    def _error(self, msg, code=400):
        self._json({"error": str(msg)}, code)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _sse_start(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _sse(self, obj):
        self.wfile.write(b"data: " + json.dumps(obj, ensure_ascii=False).encode() + b"\n\n")
        self.wfile.flush()

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if not origin or origin == "null":
            return True
        host = urllib.parse.urlparse(origin)
        return host.hostname in ("127.0.0.1", "localhost") and str(host.port) == str(self.server.server_port)

    # ---------- routes: the method that answers, and (server mode only) who may call it ----------
    # None: anyone, signed in or not; "user" < "linguist" < "admin"; "off": refused in server mode.
    # The standalone app ignores the roles: its one person is the admin.
    GET = {
        "/api/health": ("health", None), "/api/session": ("session_info", None),
        "/api/languages": ("list_languages", "user"), "/api/settings": ("get_settings", "user"),
        "/api/about": ("about", "user"), "/api/tree": ("tree", "user"), "/api/file": ("read_file", "user"),
        "/api/models": ("list_models", "user"), "/api/history": ("history", "user"), "/api/progress": ("get_progress", "user"),
        "/api/say": ("say", "user"),
        "/api/config": ("get_config", "admin"), "/api/users": ("list_users", "admin"),
        "/api/batches": ("batches", "linguist"), "/api/batch": ("batch", "linguist"),
        "/api/log": ("language_log", "user"), "/api/sentences/drafts": ("sentence_drafts", "linguist"),
        "/api/status": ("language_status", "user"),
        "/api/intake/inventory": ("intake_inventory", "linguist"), "/api/intake/coverage": ("intake_coverage", "user"),
        "/api/sources": ("sources", "linguist"), "/api/sources/search": ("sources_search", "linguist"),
        "/api/sources/passage": ("sources_passage", "linguist"), "/api/attested": ("attested", "linguist"),
        "/api/design": ("design", "linguist"), "/api/sounds": ("sounds", "linguist"), "/api/search": ("web_search", "linguist"),
        "/api/services": ("services", "off"),              # Kokoro, Ollama, Open WebUI on this computer
    }
    POST = {
        "/api/login": ("login", None), "/api/logout": ("logout", None), "/api/setup": ("first_admin", None),
        "/api/signup": ("signup", None),
        "/api/chat": ("chat", "user"), "/api/derive": ("derive", "user"), "/api/compound": ("compound", "user"),
        "/api/listen": ("listen", "user"), "/api/listen/test": ("test_listen", "admin"),
        "/api/gloss": ("gloss", "user"), "/api/render": ("render", "user"),
        "/api/settings": ("set_settings", "user"),          # appearance for anyone (their own); the rest admin
        "/api/account": ("account", "user"), "/api/progress": ("set_progress", "user"),
        "/api/history/delete": ("history_delete", "user"),
        "/api/file": ("write_file", "linguist"), "/api/undo": ("undo", "linguist"),
        "/api/relations": ("relation", "linguist"),
        "/api/intake/import": ("intake_import", "linguist"), "/api/intake/inventory": ("intake_accept", "linguist"),
        "/api/intake/adopt": ("intake_adopt", "linguist"), "/api/expand": ("expand", "linguist"), "/api/apply": ("apply", "linguist"),
        "/api/sentences": ("sentences", "linguist"), "/api/sentences/add": ("sentences_add", "linguist"),
        "/api/topics": ("topics", "linguist"), "/api/new": ("new", "linguist"), "/api/rebuild": ("rebuild", "linguist"),
        "/api/sources/add": ("sources_add", "linguist"), "/api/sources/remove": ("sources_remove", "linguist"),
        "/api/sources/url": ("sources_url", "linguist"), "/api/audit": ("audit", "linguist"),
        "/api/attested/set": ("attested_set", "linguist"), "/api/design/draft": ("design_draft", "linguist"),
        "/api/design/decide": ("design_decide", "linguist"), "/api/design/ask": ("design_ask", "linguist"),
        "/api/sounds/propose": ("sounds_propose", "linguist"), "/api/sounds/accept": ("sounds_accept", "linguist"),
        "/api/config": ("set_config", "admin"), "/api/connections": ("save_connection", "admin"),
        "/api/connections/delete": ("delete_connection", "admin"), "/api/connections/test": ("test_connection", "admin"),
        "/api/speech/test": ("test_speech", "admin"), "/api/search/test": ("web_search_test", "admin"),
        "/api/run": ("run", "admin"), "/api/paths/check": ("check_path", "admin"),
        "/api/users/save": ("save_user", "admin"), "/api/users/delete": ("delete_user", "admin"),
        "/api/server/settings": ("set_server_settings", "admin"),
        "/api/shortcut": ("shortcut", "off"),              # makes icons on the computer the server runs on
        "/api/services/setup": ("services_setup", "off"),  # downloads and starts one of them (asked for in Settings)
    }
    RAW = {"/api/listen"}                                  # bodies that are a recording, not JSON
    MAX_BODY = 256 * 2 ** 20                               # larger requests are refused unread
    MAX_AUDIO = 25 * 2 ** 20                               # a recording: a few minutes of speech

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if not self._gate("GET", u.path):
                return
            if u.path in ("/", "/index.html"):
                if self.server_mode and not self.user:
                    return self._static(UI / "login.html")
                return self._static(UI / "index.html")
            if u.path.startswith("/ui/"):
                return self._static(UI / u.path[4:])
            if u.path.startswith("/files/"):
                return self._file(urllib.parse.unquote(u.path[7:]))
            route = self.GET.get(u.path)
            if not route:
                return self._error("not found", 404)
            getattr(self, route[0])(q)
        except A.AuthError as e:
            self._error(e, 400)
        except PermissionError as e:
            self._error(e, 403)
        except FileNotFoundError as e:
            self._error(f"not found: {e}", 404)
        except Exception as e:
            traceback.print_exc()
            self._error(f"{type(e).__name__}: {e}", 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if not self.server_mode and not self._same_origin():
            return self._error("cross-site request refused", 403)
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > self.MAX_BODY:
                self.close_connection = True
                return self._error("too large", 413)
            raw = self.rfile.read(size)                    # read it all, even to refuse it
            if not self._gate("POST", u.path):
                return
            if u.path in self.RAW:                         # a recording: the body is the sound, the rest is the query
                body = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                body.update(audio=raw, type=self.headers.get("Content-Type") or "audio/webm")
            else:
                body = json.loads(raw or b"{}") if raw else {}
            route = self.POST.get(u.path)
            if not route:
                return self._error("not found", 404)
            getattr(self, route[0])(body)
        except A.AuthError as e:
            self._error(e, 400)
        except M.ModelError as e:
            self._error(e, 502)
        except (ValueError, KeyError) as e:
            self._error(e, 400)
        except PermissionError as e:
            self._error(e, 403)
        except Exception as e:
            traceback.print_exc()
            self._error(f"{type(e).__name__}: {e}", 500)

    # ---------- server mode: hosts, sessions, CSRF, roles ----------
    user = None                                            # the signed-in person (server mode), set by _gate

    @property
    def server_mode(self):
        return getattr(self.server, "mode", "standalone") == "server"

    @property
    def store(self):
        return self.server.store

    def _role_ok(self, need):
        """Standalone: always (its one person is the admin). Server mode: the signed-in person's role is enough."""
        if not self.server_mode or need is None:
            return True
        return bool(self.user) and need != "off" and A.RANK[self.user["role"]] >= A.RANK[need]

    def _cookie(self, name):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return None

    def _client_ip(self):
        if os.environ.get("UTP_TRUST_PROXY") == "1":
            cf = self.headers.get("CF-Connecting-IP")
            if cf:
                return cf.strip()
            xff = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
            if xff:
                return xff[-1]                                 # the address the nearest proxy saw
        return self.client_address[0]

    def _host_ok(self, value):
        host = urllib.parse.urlsplit("//" + (value or "")).hostname
        return bool(host) and host.lower() in self.server.allowed_hosts

    def _gate(self, method, path):
        """Server mode: refuse unknown hosts, find the session, check CSRF on every POST and the route's role.
        Sends the refusal itself and returns False; True to go on. The standalone app passes straight through."""
        if not self.server_mode:
            return True
        if not self._host_ok(self.headers.get("Host")):
            self._error("unknown host (add it to UTP_ALLOWED_HOSTS)", 400)
            return False
        self.user = self.store.session(self._cookie(A.COOKIE))
        if method == "POST":
            origin = self.headers.get("Origin")
            if origin and origin != "null" and not self._host_ok(urllib.parse.urlsplit(origin).netloc):
                self._error("cross-site request refused", 403)
                return False
            if self.user and not hmac.compare_digest(self.headers.get("X-CSRF-Token") or "", self.user["csrf"]):
                self._error("missing or wrong CSRF token; reload the page", 403)
                return False
        if path in ("/", "/index.html") or path.startswith("/ui/"):
            return True                                        # the sign-in page and its styles
        table = self.GET if method == "GET" else self.POST
        # pages need a session; so do unknown routes (404 for the signed in, 401 for everyone else)
        need = "user" if path.startswith("/files/") or path not in table else table[path][1]
        if need is not None and not self.user:
            self._error("sign in first", 401)
            return False
        if not self._role_ok(need):
            self._error("your role does not allow this" if need != "off" else "not available on a shared server", 403)
            return False
        return True

    def _set_cookie(self, token, max_age):
        secure = os.environ.get("UTP_COOKIE_SECURE") == "1" or (
            os.environ.get("UTP_TRUST_PROXY") == "1" and (self.headers.get("X-Forwarded-Proto") or "").lower() == "https")
        return {"Set-Cookie": f"{A.COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}" + ("; Secure" if secure else "")}

    def _head_tags(self):
        """What every page this server sends gets in its <head>: the theme, and in server mode who is signed in."""
        tags = theme_tag(self.user["prefs"] if self.user else None)
        if self.server_mode and self.user:
            who = {k: self.user[k] for k in ("id", "username", "role", "csrf")}
            tags += (f'<script>window.UTP_SESSION={json.dumps(who)};</script>'
                     '<script src="/ui/server.js"></script>').encode()
        return tags

    def _path(self, rel, write=False):
        """A path the page may read (or write). Server mode: only inside the language, pack and workspace folders;
        a language's private sources library needs linguist; writing needs linguist."""
        p = resolve(rel)
        if not self.server_mode:
            return p
        if write and not self._role_ok("linguist"):
            raise PermissionError("your role does not allow changing files")
        if not any(p == a or a in p.parents for a in server_areas()):
            raise PermissionError("outside the language folders")
        parts = [x.lower() for x in p.parts]
        if "sources" in parts and not self._role_ok("linguist"):
            i = parts.index("sources")
            if i + 1 >= len(parts) or parts[i + 1] != "public":
                raise PermissionError("a language's sources library is for linguists")
        return p

    # ---------- files ----------
    def _static(self, p):
        p = p.resolve()
        if UI not in p.parents or not p.is_file():
            return self._error("not found", 404)
        data = p.read_bytes()
        if p.suffix == ".html":
            data = re.sub(rb"(<head[^>]*>)", lambda m: m.group(1) + self._head_tags(), data, count=1)
        self._send(200, data, (mimetypes.guess_type(p.name)[0] or "application/octet-stream") +
                   ("; charset=utf-8" if p.suffix in (".html", ".js", ".css") else ""))

    def _file(self, rel):
        p = self._path(rel)
        if not p.is_file():
            return self._error("not found", 404)
        data = p.read_bytes()
        ctype = mimetypes.guess_type(p.name)[0] or "text/plain"
        if p.suffix in (".html", ".htm"):
            lang = language_of(p)
            tag = ASSISTANT_TAG.format(lang=json.dumps(lang)).encode()
            data = data.replace(b"</body>", tag + b"</body>", 1) if b"</body>" in data else data + tag
            data = self._head_tags() + data if not data.lstrip().lower().startswith(b"<!doctype") else \
                re.sub(rb"(<head[^>]*>)", lambda m: m.group(1) + self._head_tags(), data, count=1)
            ctype = "text/html; charset=utf-8"
        elif ctype.startswith("text/") or p.suffix in (".md", ".csv", ".json", ".py"):
            ctype = "text/plain; charset=utf-8"
        self._send(200, data, ctype)

    def tree(self, q):
        rel = q.get("path", "")
        entries = []
        if not rel.strip("/"):                 # the top shows each language's folder and the workspaces, not the engine
            tops = {}
            for name in available():
                if name == "sample":                          # the test fixture, hidden like in the language list
                    continue
                try:
                    pk = Pack(name)
                    tops.setdefault(pk.home.resolve(), pk.meta.get("language") or None)
                except Exception:
                    continue
            for w in C.workspaces():
                tops[w["path"].resolve()] = w["label"]
            for c, label in sorted(tops.items(), key=lambda kv: kv[0].name.lower()):
                if c.is_dir():
                    entries.append({"name": label or c.name, "path": relpath(c), "dir": True, "size": None, "root": True})
            return self._json({"path": rel, "entries": entries})
        p = self._path(rel)
        if p.is_dir():
            kids = [(c, None) for c in p.iterdir()]
            for c, label in sorted(kids, key=lambda k: (k[1] is not None, not k[0].is_dir(), k[0].name.lower())):
                if c.name in HIDDEN or (c.name.startswith(".") and c.name != ".gitignore" and label is None):
                    continue
                if not c.exists():
                    continue
                if self.server_mode:
                    try:
                        self._path(relpath(c))
                    except PermissionError:
                        continue
                entries.append({"name": label or c.name, "path": relpath(c), "dir": c.is_dir(),
                                "size": c.stat().st_size if c.is_file() else None, "root": label is not None})
        self._json({"path": rel, "entries": entries})

    def read_file(self, q):
        p = self._path(q["path"])
        size = p.stat().st_size
        with open(p, "rb") as f:
            raw = f.read(MAX_READ)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return self._json({"path": q["path"], "binary": True, "size": size})
        self._json({"path": q["path"], "text": text, "size": size, "truncated": size > MAX_READ,
                    "editable": p.suffix in EDITABLE, "language": language_of(p)})

    def write_file(self, b):
        p = self._path(b["path"], write=True)
        if p.suffix not in EDITABLE:
            raise PermissionError(f"only {', '.join(sorted(EDITABLE))} files can be edited here")
        lang = language_of(p)
        if lang:                                           # a language's file: snapshotted and in its history
            with self._logged(Pack(lang), "edit", snapshot=True, file=b["path"]):
                p.write_text(b["text"], encoding="utf-8")
        else:
            p.write_text(b["text"], encoding="utf-8")
        self._json({"saved": b["path"]})

    # ---------- model ----------
    def health(self, q):
        if self.server_mode and not self.user:
            return self._json({"ok": True, "mode": "server"})     # the container healthcheck; nothing more
        m = M.Model()
        b = M.Model(role="build")
        out = {"ok": True, "provider": m.provider, "model": f"{m.model} ({m.provider})", "connection": m.connection,
               "build": f"{b.model} ({b.provider})", "repo": str(REPO), "config": str(C.path())}
        if self.server_mode and not self._role_ok("admin"):
            out.pop("repo"), out.pop("config")
        self._json(out)

    def list_languages(self, q):
        self._json({"languages": languages()})

    def get_settings(self, q):
        """Standalone: everything (no keys). Server mode: an admin sees everything, with their own appearance;
        anyone else only what the chat bar and Appearance need."""
        pub = C.public()
        if not self.server_mode:
            return self._json(pub)
        pub["app"] = {**pub["app"], **{k: v for k, v in self.user["prefs"].items() if k in A.APPEARANCE}}
        if self._role_ok("admin"):
            return self._json({**pub, "server": self.store.server_settings()})
        self._json({"connections": [{k: c.get(k) for k in ("id", "name", "provider", "model")} for c in pub["connections"]],
                    "roles": pub["roles"], "app": {k: pub["app"].get(k) for k in A.APPEARANCE}})

    def get_config(self, q):
        self._json(M.public_config())

    def set_config(self, b):
        cfg = {k: b[k] for k in ("provider", "url", "model") if b.get(k) is not None}
        if b.get("key") is not None:
            cfg["keys"] = {b.get("provider") or M.Model().provider: b["key"]}
        M.save_config(cfg)
        self._json(M.public_config())

    def list_models(self, q):
        try:
            self._json({"models": M.Model(connection=q.get("connection") or None,
                                          role=q.get("role") or "chat").models()})
        except M.ModelError as e:
            self._json({"models": [], "error": str(e)})

    # ---------- settings ----------
    def set_settings(self, b):
        if self.server_mode:
            # appearance is each person's own; everything else is the server's and needs an admin
            app = dict(b.get("app") or {})
            mine = {k: app.pop(k) for k in list(app) if k in A.APPEARANCE}
            rest = {k: v for k, v in b.items() if k != "app"}
            if app:
                rest["app"] = app
            if rest and not self._role_ok("admin"):
                raise PermissionError("only an admin can change the server's settings")
            if mine:
                self.user["prefs"] = self.store.set_prefs(self.user["id"], mine)
            if not rest:
                return self.get_settings({})
            b = rest
        if "paths" in b:
            for w in b["paths"].get("workspaces", []):
                if not pathlib.Path(w.get("path", "")).expanduser().is_dir():
                    raise ValueError(f"not a folder: {w.get('path')}")
            lang = b["paths"].get("languages")
            if lang:
                pathlib.Path(lang).expanduser().mkdir(parents=True, exist_ok=True)
        C.update(b)
        if self.server_mode:
            return self.get_settings({})
        self._json(C.public())

    def save_connection(self, b):
        cid = C.upsert_connection(b["connection"], key=b.get("key"))
        if b.get("roles"):
            C.update({"roles": {r: cid for r in b["roles"] if r in C.ROLES}})
        self._json({"id": cid, "settings": C.public()})

    def delete_connection(self, b):
        C.delete_connection(b["id"])
        self._json(C.public())

    def test_connection(self, b):
        """Test a saved connection, or a draft from the form (its key, or the saved one if blank)."""
        d = b.get("connection") or {}
        saved = C.connection(d.get("id")) if d.get("id") else {}
        key = b.get("key") or (saved.get("key") if saved.get("provider") == d.get("provider") else "") or None
        try:
            m = M.Model(provider=d.get("provider"), url=d.get("url") or None, model=d.get("model") or None, key=key,
                        connection=d.get("id"), timeout=15)
            if m.needs_key() and not m.key:
                return self._json({"ok": False, "problem": "this server needs an API key"})
            names = m.models()
            self._json({"ok": True, "models": names, "model_found": m.model in names})
        except Exception as e:
            self._json({"ok": False, "problem": str(e)})

    def say(self, q):
        """A word or sentence in a language, as WAV: the language's own reading (its IPA), voiced by Kokoro.
        Kept in $UTP_HOME/audio-cache, so a word heard once plays again with Kokoro off."""
        import hashlib
        from utp.core.speech import Kokoro, phonemes
        text = (q.get("text") or "").strip()[:400]
        pack = Pack(q["language"])
        ph, _ = phonemes(pack, text)
        if not ph.strip():
            return self._error("nothing to say")
        voice = C.load()["speech"].get("voice") or pack.meta.get("speech", {}).get("voice", "am_michael")
        cache = C.home() / "audio-cache"
        f = cache / (hashlib.sha256(f"{voice}\n{ph}".encode("utf-8")).hexdigest()[:32] + ".wav")
        if not f.exists():
            k = Kokoro(timeout=30)
            try:
                wav = k.say_phonemes(ph, voice)
            except Exception as e:
                where = "" if self.server_mode and not self._role_ok("admin") else f" at {k.url}"
                return self._error(f"Kokoro is not answering{where} (Settings > Speech): {e}", 502)
            cache.mkdir(parents=True, exist_ok=True)
            f.write_bytes(wav)
            old = sorted(cache.glob("*.wav"), key=lambda p: p.stat().st_mtime)
            for p in old[:-500]:                       # keep the last 500
                p.unlink(missing_ok=True)
        self._send(200, f.read_bytes(), "audio/wav")

    def test_speech(self, b):
        from utp.core.speech import Kokoro
        k = Kokoro(b.get("url") or None)
        self._json({"ok": k.available(), "url": k.url})

    def listen(self, b):
        """A recording (the request body) to text, through faster-whisper or the transcription server in Settings.
        language: a language of the UTP, whose words are then matched to its dictionary; expected: what the person was
        asked to say (scored); context: the reply the person is answering, whose words of the language Whisper listens
        for; task translate: other languages into English."""
        from utp.core import hearing as H
        if len(b["audio"]) > self.MAX_AUDIO:
            return self._error("the recording is too long (keep it under a few minutes)", 413)
        pack = Pack(b["language"]) if b.get("language") else None
        try:
            r = H.listen(b["audio"], pack=pack, expected=(b.get("expected") or "").strip()[:400] or None,
                         task="translate" if b.get("task") == "translate" else "transcribe", ctype=b.get("type"),
                         context=(b.get("context") or "")[-1500:] or None)
        except H.HearingError as e:
            return self._error(str(e), 502)
        self._json(r)

    def test_listen(self, b):
        """Settings > Speech > Test listening: Kokoro says a sentence, Whisper hears it (both ends at once)."""
        from utp.core import hearing as H
        from utp.core.speech import Kokoro
        try:
            wav = Kokoro(timeout=30).say_text("The child drinks water from the mountain stream.", "af_heart")
        except Exception as e:
            return self._json({"ok": False, "problem": f"Kokoro did not answer, so there was nothing to hear: {e}"})
        try:
            r = H.transcribe(wav, language="en", ctype="audio/wav")
        except H.HearingError as e:
            return self._json({"ok": False, "problem": str(e)})
        self._json({"ok": bool(r["text"]), "heard": r["text"], **H.settings()})

    # ---------- the workshop: sources, attested words, design, sound laws ----------
    def _src(self, lang):
        from utp.core.library import Sources
        return Sources(Pack(lang).home)

    def sources(self, q):
        from utp.core.library import TIERS, embedder
        src = self._src(q["language"])
        try:
            from utp.core.websearch import address
            self._json({"docs": src.docs(), "passages": src.count(), "tiers": TIERS, "web": bool(address()),
                        "embeddings": bool(embedder()[1]), "folder": relpath(src.dir)})
        finally:
            src.close()

    def sources_search(self, q):
        src = self._src(q["language"])
        try:
            tiers = [t for t in (q.get("tiers") or "").split(",") if t] or None
            self._json({"hits": src.search(q.get("q", ""), k=int(q.get("k", 12)), tiers=tiers)})
        finally:
            src.close()

    def sources_passage(self, q):
        src = self._src(q["language"])
        try:
            p = src.passage(q.get("id", ""))
            self._json(p) if p else self._error("no such passage", 404)
        finally:
            src.close()

    def sources_add(self, b):
        import base64
        import tempfile
        src = self._src(b["language"])
        try:
            lib, tier, out = src.lib(bool(b.get("shared"))), b.get("tier") or "canon", []
            for f in b.get("files", []):
                name = pathlib.Path(f["name"]).name
                with tempfile.TemporaryDirectory() as tmp:
                    path = pathlib.Path(tmp) / name
                    path.write_bytes(base64.b64decode(f["data"]))
                    try:
                        doc, n = lib.add_file(path, tier, b.get("title") if len(b["files"]) == 1 else None,
                                              url=b.get("url", ""))
                        out.append({"name": name, "id": f"{lib.prefix}{doc}", "passages": n})
                    except ValueError as e:
                        out.append({"name": name, "problem": str(e)})
            if (b.get("text") or "").strip():
                doc, n = lib.add_text(b["text"], b.get("title") or "Pasted text", tier, url=b.get("url", ""))
                out.append({"name": b.get("title") or "Pasted text", "id": f"{lib.prefix}{doc}", "passages": n})
            self._json({"added": out})
        finally:
            src.close()

    def web_search(self, q):
        from utp.core import websearch as WS
        try:
            res = WS.search(q.get("q", ""), n=int(q.get("n", 10)), page=int(q.get("page", 1)))
        except WS.SearchError as e:
            return self._json({"results": [], "problem": str(e), "configured": bool(WS.address())})
        if q.get("language"):
            src = self._src(q["language"])
            try:
                have = {d["url"] for d in src.docs() if d.get("url")}
            finally:
                src.close()
            for r in res:
                r["have"] = r["url"] in have
        self._json({"results": res, "configured": True})

    def web_search_test(self, b):
        from utp.core import websearch as WS
        self._json(WS.test(b.get("url") or None))

    def sources_url(self, b):
        """Fetch ticked web pages into the language's private library."""
        from utp.core import websearch as WS
        src = self._src(b["language"])
        out = []
        try:
            lib = src.lib(bool(b.get("shared")))
            for item in b.get("urls", []):
                item = item if isinstance(item, dict) else {"url": item}
                try:
                    cid, n, title = WS.add_url(lib, item["url"], item.get("tier") or None, item.get("title") or None)
                    out.append({"url": item["url"], "id": cid, "passages": n, "title": title})
                except (WS.SearchError, ValueError) as e:
                    out.append({"url": item["url"], "problem": str(e)})
            self._json({"added": out})
        finally:
            src.close()

    def sources_remove(self, b):
        src = self._src(b["language"])
        try:
            cid = str(b["id"])
            src.libs["G" if cid.upper().startswith("G") else "S"].remove(int(cid.lstrip("SGsg")))
            self._json({"ok": True})
        finally:
            src.close()

    def audit(self, b):
        from utp.core import workshop as W
        pack = Pack(b["language"])

        def work(log):
            with self._logged(pack, "audit", snapshot=True, query=b.get("query") or "") as res:
                added, rejected = W.audit(pack, M.Model(role="build"), query=b.get("query") or None,
                                          max_passages=int(b.get("max") or 240), log=log)
                res.update(added=added, rejected=len(rejected))
            for r in rejected[:40]:
                log(f"rejected {r['form']}: {r['why']}")
            return {"added": added, "rejected": len(rejected)}
        self._job(work)

    def attested(self, q):
        from utp.core import workshop as W
        pack = Pack(q["language"])
        rows = W.read_attested(pack)
        canon = bool(pack.meta.get("intake", {}).get("canon"))
        not_adopted = 0
        if canon:
            from utp.core import intake as IN
            have = {r.get(pack.meta["derivation"]["standard"], "") for r in pack.rows()}
            not_adopted = sum(1 for r in rows if r["status"] == "attested" and r["kind"] == "word" and IN._clean(r["form"]) not in have)
        self._json({"rows": rows, "problems": dict(W.check_attested(pack)),
                    "branches": pack.meta["derivation"]["branches"], "canon": canon, "not_adopted": not_adopted})

    def attested_set(self, b):
        """Change a row's status (attested, doubtful, rejected), or add a row by hand (checked against its source)."""
        from utp.core import workshop as W
        pack = Pack(b["language"])
        rows = W.read_attested(pack)
        if b.get("add"):
            row = {k: "" for k in W.ATTESTED}
            row.update({k: str(v) for k, v in b["add"].items() if k in W.ATTESTED})
            row["status"], row["kind"] = "attested", row["kind"] or "word"
            row["branch"] = row["branch"] or pack.meta["derivation"]["standard"]
            if row["cite"]:
                src = self._src(b["language"])
                try:
                    why = W.check_word(src, row)
                    p = src.passage(row["cite"].split()[0])
                    if p:
                        row["tier"], row["source"] = row["tier"] or p["tier"], p["title"]
                finally:
                    src.close()
                if why:
                    return self._error(why)
            W.merge_attested(rows, [row])
        else:
            for r in rows:
                if r["form"] == b["form"] and r["kind"] == b.get("kind", r["kind"]):
                    r.update({k: str(b[k]) for k in ("status", "gloss", "pos", "branch", "key", "notes") if k in b})
        with self._logged(pack, "attested_set", snapshot=True,
                          word=(b.get("add") or {}).get("form") or b.get("form", ""), status=b.get("status", "")):
            W.write_attested(pack, rows)
        self._json({"rows": W.read_attested(pack)})

    def design(self, q):
        from utp.core import workshop as W
        pack = Pack(q["language"])
        self._json({**W.read_decisions(pack), "design": relpath(pack.home / "DESIGN.md")})

    def design_draft(self, b):
        from utp.core import workshop as W
        pack = Pack(b["language"])

        def work(log):
            with self._logged(pack, "design_draft", snapshot=True) as res:
                done = W.draft(pack, M.Model(role="build"), ids=b.get("ids") or None, n=int(b.get("n") or 3), log=log)
                res["questions"] = [q.get("question") or q.get("id", "") for q in done]
            return {"drafted": [q["id"] for q in done]}
        self._job(work)

    def design_decide(self, b):
        from utp.core import workshop as W
        pack = Pack(b["language"])
        with self._logged(pack, "design_decide", snapshot=True, question=b["id"], choice=b.get("choice", "")):
            q = W.decide(pack, b["id"], b.get("choice", ""), b.get("reason", ""))
        self._json({"question": q})

    def design_ask(self, b):
        from utp.core import workshop as W
        self._json({"question": W.ask(Pack(b["language"]), b["question"], b.get("angles") or ("canon", "society"))})

    def sounds(self, q):
        from utp.core import workshop as W
        pack = Pack(q["language"])
        p = W.proposal_path(pack)
        self._json({"proposal": json.loads(p.read_text(encoding="utf-8")) if p.exists() else None, "current": W.check_sounds(pack),
                    "buildable": pack.buildable, "approved_words": pack.buildable and W.has_approved_words(pack)})

    def sounds_propose(self, b):
        from utp.core import workshop as W
        pack = Pack(b["language"])

        def work(log):
            with self._logged(pack, "sounds_propose"):
                proposal = W.propose_sounds(pack, M.Model(role="build"), log=log)
            return {"proposal": proposal}
        self._answer(b, work)

    def sounds_accept(self, b):
        from utp.core import workshop as W
        from utp.core import snapshots as SN
        pack = Pack(b["language"])

        def work(log):
            with BUILD_LOCK, self._logged(pack, "sounds_accept", snapshot=True) as res:
                before = SN.error_count(pack)
                words, tests = W.accept_sounds(pack, only_fitting=b.get("only_fitting", True), fresh=b.get("fresh"))
                log(f"sound_laws.json updated: {tests} tests; {words} attested words joined meanings.csv")
                errors = X.rebuild(Pack(b["language"]), log=log)
                for e in errors[:20]:
                    log("error: " + " ".join(map(str, e))[:300])
                res.update(tests=tests, words=words, errors=len(errors))
                rolled = self._guard(pack, res, before, [] if pack.buildable else errors, log)
            return {"errors": len(errors), "rolled_back": rolled, "reason": res.get("reason", "")}
        self._job(work)

    def about(self, q):
        from utp.app.launch import electron
        if self.server_mode:
            out = {"mode": "server", "port": self.server.server_port}
            if self._role_ok("admin"):
                out.update({"repo": str(REPO), "python": sys.executable, "python_version": sys.version.split()[0],
                            "desktop_installed": False, "users_db": str(self.store.path)})
            return self._json(out)
        self._json({"repo": str(REPO), "python": sys.executable, "python_version": sys.version.split()[0],
                    "desktop_installed": bool(electron()), "mode": os.environ.get("UTP_MODE", "browser"),
                    "port": self.server.server_port})

    def shortcut(self, b):
        from utp.app.launch import install_shortcuts
        self._json({"made": install_shortcuts()})

    def services(self, q):
        """What this computer has (memory, Docker), what runs, the model that fits, and what each setup downloads."""
        from utp.core import setup as SU
        s = SU.status()
        model = q.get("model") or s["recommended_model"]["model"]
        s["plans"] = {k: SU.plan(k, model=model, install=q.get("install") == "1") for k in SU.SERVICES}
        self._json(s)

    def services_setup(self, b):
        from utp.core import setup as SU
        if b.get("service") not in SU.SERVICES:
            return self._error(f"service must be one of {', '.join(SU.SERVICES)}")
        kw = {"docker": b.get("docker"), "model": b.get("model") or None, "install": bool(b.get("install"))}
        self._answer(b, lambda log: SU.run(b["service"], log, **kw))

    def check_path(self, b):
        p = pathlib.Path(b.get("path", "")).expanduser()
        self._json({"path": str(p), "exists": p.exists(), "dir": p.is_dir(),
                    "writable": os.access(p if p.exists() else p.parent, os.W_OK),
                    "languages": sorted(x.parent.name for x in p.glob("*/pack.json")) if p.is_dir() else []})

    def chat(self, b):
        messages = [m for m in b.get("messages", []) if m.get("role") in ("user", "assistant") and m.get("content")]
        model = M.Model(connection=b.get("connection") or None, role="chat")
        system = system_prompt(b.get("language"), b.get("mode", "assistant"), messages, b.get("files"), resolver=self._path,
                               light=model.light)
        # on a shared server the app's chat is kept for its person (the page sends "chat": an id, or "new")
        keep = self.server_mode and self.user and "chat" in b
        self._sse_start()
        try:
            reply = []
            for piece in model.stream([{"role": "system", "content": system}] + messages):
                reply.append(piece)
                self._sse({"text": piece})
            if b.get("language"):                       # the answer's words, checked against the dictionary
                try:
                    asked = next((m["content"] for m in reversed(messages) if m["role"] == "user"), None)
                    res = llm.check_reply(Pack(b["language"]), "".join(reply),
                                          asked=llm.request_text(asked, b.get("mode") == "translator"))
                    note = llm.check_note(res)
                except Exception:
                    res, note = None, ""
                if note:
                    reply.append(note)
                    self._sse({"text": note, "check": res})
            done = {"done": True}
            if keep:
                cid = b["chat"] if isinstance(b["chat"], int) else None
                done["chat"] = self.store.save_chat(self.user["id"], cid, messages + [{"role": "assistant", "content": "".join(reply)}],
                                                    b.get("language") or None)
            self._sse(done)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._sse({"error": str(e)})

    # ---------- engine ----------
    def derive(self, b):
        pack = Pack(b["language"])
        proto = b["proto"].strip().lstrip("*")
        std = pack.meta["derivation"]["standard"]
        rows = []
        for br in pack.laws.branches:
            res, trace = pack.laws.apply(proto, br, trace=True)
            rows.append({"branch": br, "form": pack.spell(res) if br == std else res,
                         "trace": [" > ".join(t) for t in trace]})
        ok, why = pack.phonotactics.check(proto)
        self._json({"branches": rows, "legal": ok, "why": why})

    def compound(self, b):
        pack = Pack(b["language"])
        d = pack.deriver()
        self._json({"forms": {br: d._compound(b["parts"], br) for br in pack.meta["derivation"]["branches"]}})

    def gloss(self, b):
        pack = Pack(b["language"])
        rd = I.Reader(pack)
        gl = {r["key"]: r["gloss"] for r in pack.rows()}
        words = []
        for w in b["text"].split():
            core = w.strip(".,?!:;")
            t = rd.word(core) or {}
            key = t.get("key", "").split("+")[0]
            words.append({"w": w, "key": key or None, "name": t.get("name"), "gloss": gl.get(key, ""), "marks": t.get("marks", [])})
        try:
            frame = I.parse(pack, b["text"])
        except Exception:
            frame = None
        self._json({"words": words, "frame": frame})

    def render(self, b):
        pack = Pack(b["language"])
        t, text, why = X.check_frame(pack, b["frame"])
        self._json({"template": t, "text": text if text else why, "why": why})

    # ---------- every action the same way: recorded, streamed, snapshotted, guarded ----------
    @contextlib.contextmanager
    def _logged(self, pack, action, snapshot=False, **info):
        """Record an action in the language's history: running now, then done (with what the block put in the
        yielded dict) or failed (with why). With snapshot=True the language's files are copied first
        (utp/core/snapshots.py): History then offers Undo, and if the action fails half-way its files are put back.
        The work goes on even if the history cannot be written."""
        from utp.core import history as H, snapshots as SN
        if self.server_mode and self.user:
            info["who"] = self.user["username"]
        sid = None
        if snapshot:
            try:
                sid = SN.take(pack, action)
                info["undo"] = sid
            except OSError:
                pass
        try:
            hid = H.start(pack, action, **info)
        except OSError:
            hid = None
        result = {"undo": sid} if sid else {}
        try:
            yield result
        except BaseException as e:
            restored = False
            if sid:
                try:
                    SN.restore(pack, sid)
                    restored = True
                except Exception:
                    traceback.print_exc()
            if hid:
                H.finish(pack, hid, "failed", error=f"{type(e).__name__}: {e}"[:600], restored=restored)
            raise
        if hid:
            H.finish(pack, hid, result.pop("status", "done"), **result)

    def _job(self, work):
        """Run work(log) in the background and stream it: each log line, "still working" every 15 s when nothing
        else is said, then done (with what work returned) or the error. If the page goes away, the work still
        finishes and its history and files are written; only the stream stops."""
        import queue
        import time as _time
        q, t0 = queue.Queue(), _time.time()

        def run():
            try:
                q.put(("done", work(lambda line: q.put(("line", str(line))))))
            except Exception as e:
                traceback.print_exc()
                q.put(("error", e))
        threading.Thread(target=run, daemon=True).start()
        self._sse_start()
        try:
            while True:
                try:
                    kind, val = q.get(timeout=15)
                except queue.Empty:
                    self._sse({"line": f"still working… {_time.time() - t0:.0f} s", "wait": True})
                    continue
                if kind == "line":
                    self._sse({"line": val})
                elif kind == "done":
                    return self._sse({"done": True, **(val or {})})
                else:
                    return self._sse({"error": f"{type(val).__name__}: {val}"})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                                          # the page left; the work carries on

    def _answer(self, b, work):
        """Streamed when the page asks ("stream": true), else one JSON answer (scripts, tests, older pages)."""
        if b.get("stream"):
            return self._job(work)
        self._json(work(lambda line: None))

    def _guard(self, pack, res, before, failed, log):
        """After a change that rebuilds: if the dictionary check got worse, or a build step failed, put the files
        back as they were, rebuild, and say why. res carries the snapshot id ("undo")."""
        from utp.core import snapshots as SN
        after = SN.error_count(pack)
        worse = (before is not None and after is not None and after > before) or bool(failed)
        res.update(errors_before=before, errors_after=after)
        if not worse or not res.get("undo"):
            log(f"checks: {after if after is not None else '?'} errors (before: {before if before is not None else '?'})")
            return False
        why = f"errors went from {before} to {after}" if after != before else f"a build step failed: {str(failed[0][0])[:120]}"
        log(f"the change made the checks worse ({why}): putting the files back as they were")
        SN.restore(pack, res["undo"])
        X.rebuild(pack, log=log)
        res.update(status="rolled_back", reason=why)
        log("rolled back; the language is as it was before")
        return True

    # ---------- taking in a canon language (utp/core/intake.py) ----------
    def intake_import(self, b):
        """A word list joins the attested words, each cited to the library passage that has it, or doubtful."""
        from utp.core import intake as IN
        pack = Pack(b["language"])
        with self._logged(pack, "intake_import", snapshot=True, source=b.get("source", ""), tier=b.get("tier") or "canon") as res:
            rep = IN.import_words(pack, b["text"], tier=b.get("tier") or "canon", kind=b.get("kind") or "word",
                                  source=b.get("source", ""))
            res.update(read=rep["read"], attested=rep["attested"], doubtful=rep["doubtful"], words=rep["doubtful_words"][:40])
        self._json(rep)

    def intake_inventory(self, q):
        """The sounds the attested words show, for the units and vowels given (or the confirmed ones, or a first guess)."""
        from utp.core import intake as IN
        pack = Pack(q["language"])
        proto = pack.laws.data.get("proto", {})
        confirmed = "(intake)" in proto.get("about", "")
        units = q["units"].split() if q.get("units") else (proto.get("units") if confirmed else None)
        vowels = q["vowels"].split() if q.get("vowels") else (proto.get("vowels") if confirmed else None)
        self._json({**IN.inventory(pack, units, vowels), "confirmed": confirmed})

    def intake_accept(self, b):
        """The confirmed inventory becomes the proto-language's sounds and the generator's shapes."""
        from utp.core import intake as IN
        pack = Pack(b["language"])
        units, vowels = str(b["units"]).split(), str(b["vowels"]).split()
        with self._logged(pack, "intake_sounds", snapshot=True, units=" ".join(units), vowels=" ".join(vowels)):
            proto = IN.accept_inventory(pack, units, vowels)
        self._json({"proto": proto})

    def intake_adopt(self, b):
        """Attested words join the dictionary exactly as attested; rebuilt, and rolled back if the checks get worse."""
        from utp.core import intake as IN, snapshots as SN
        pack = Pack(b["language"])

        def work(log):
            with BUILD_LOCK, self._logged(pack, "intake_adopt", snapshot=True) as res:
                before = SN.error_count(pack)
                r = IN.adopt(pack)
                log(f"{r['added']} attested words join meanings.csv with their forms fixed; rebuilding")
                errors = X.rebuild(Pack(b["language"]), log=log)
                for e in errors[:20]:
                    log("error: " + " ".join(map(str, e))[:300])
                res.update(added=r["added"], errors=len(errors))
                rolled = self._guard(pack, res, before, [], log)
            return {"added": 0 if rolled else r["added"], "errors": len(errors), "rolled_back": rolled, "reason": res.get("reason", "")}
        self._job(work)

    def intake_coverage(self, q):
        from utp.core import intake as IN
        self._json(IN.coverage(Pack(q["language"]), limit=int(q.get("limit", 60))))

    def language_status(self, q):
        """The check-in: the seven steps, the checks, and the one next step (utp/core/status.py)."""
        from utp.core import status as ST
        self._json(ST.report(Pack(q["language"]), quality_limit=int(q.get("limit", 12))))

    def relation(self, b):
        """Record two words as synonyms, antonyms, or a confusable pair reviewed and kept (relations.csv)."""
        from utp.core import quality as QL
        pack = Pack(b["language"])
        with self._logged(pack, "relation", snapshot=True, words=[b["a"], b["b"]], relation=b["relation"]):
            QL.add_relation(pack, b["a"], b["b"], b["relation"], b.get("note", ""))
        self._json({"ok": True})

    def language_log(self, q):
        from utp.core import history as H
        self._json({"entries": H.read(Pack(q["language"]), limit=int(q.get("limit", 80)))})

    def undo(self, b):
        """Put a language's files back as they were before an action (its History entry's "undo"), then rebuild.
        The undo is itself snapshotted, so it can be undone too."""
        from utp.core import snapshots as SN
        pack, sid = Pack(b["language"]), b["snapshot"]

        def work(log):
            with BUILD_LOCK, self._logged(pack, "undo", undid=sid, of=b.get("of", "")) as res:
                log(f"putting back the files saved before: {b.get('of') or sid}")
                before, changed = SN.restore(pack, sid)
                names = [c.split("/", 1)[1] for c in changed]
                log(f"{len(changed)} files restored" + (": " + ", ".join(names[:12]) if names else ""))
                errors = X.rebuild(pack, log=log)
                res.update(undo=before, files=names[:60], errors=len(errors))
            return {"restored": len(changed), "errors": len(errors)}
        self._job(work)

    # ---------- growing a language ----------
    def expand(self, b):
        pack = Pack(b["language"])
        model, n = M.Model(role="build"), int(b.get("n", 30))

        def work(log):
            with self._logged(pack, "expand", topic=b["topic"], n=n, model=model.model) as res:
                path, rows = X.propose_batch(pack, b["topic"], model, n=n, extra=b.get("extra", ""), log=log)
                res.update(batch=relpath(path), proposed=sum(r.get("status") == "proposed" for r in rows),
                           words=[f"{r.get('key')} ({r.get('gloss')})" for r in rows if r.get("status") == "proposed"][:40])
            return {"name": path.stem, "path": relpath(path), "rows": rows}
        self._answer(b, work)

    def batches(self, q):
        pack = Pack(q["language"])
        out = []
        for p in sorted(X.batches_dir(pack).glob("*.csv"), reverse=True):
            rows = X.read_batch(p)
            out.append({"name": p.stem, "path": relpath(p), "proposed": sum(r.get("status") == "proposed" for r in rows),
                        "applied": sum(r.get("status") == "applied" for r in rows)})
        self._json({"batches": out})

    def batch(self, q):
        p = self._path(q["path"])
        self._json({"name": p.stem, "path": q["path"], "rows": X.read_batch(p)})

    def apply(self, b):
        """Add the ticked words and rebuild, snapshotted first; rolled back by itself if the checks get worse."""
        from utp.core import snapshots as SN
        pack = Pack(b["language"])
        path = self._path(b["path"], write=True)
        if self.server_mode and (path.suffix != ".csv" or path.parent.resolve() != X.batches_dir(pack).resolve()):
            raise PermissionError("not one of this language's batches")

        def work(log):
            with BUILD_LOCK, self._logged(pack, "apply", snapshot=True, batch=relpath(path)) as res:
                before = SN.error_count(pack)
                log(f"snapshot taken, so this can be undone; the dictionary check has "
                    f"{before if before is not None else '?'} errors now")
                if "keys" in b:                                    # the ticks from the Lab or the app
                    rows = X.read_batch(path)
                    for r in rows:
                        if r.get("status") == "proposed":
                            r["approve"] = "yes" if r["key"] in b["keys"] else ""
                    with open(path, "w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, fieldnames=X.FIELDS, extrasaction="ignore")
                        w.writeheader()
                        w.writerows(rows)
                added, errors = X.apply_batch(pack, path, log=log)
                for e in errors[:20]:
                    log("error: " + " ".join(map(str, e))[:500])
                gloss = {r["key"]: r.get("gloss", "") for r in X.read_batch(path)}
                res.update(added=added, errors=len(errors),
                           words=[f"{k} ({gloss.get(k, '')})" for k in (b.get("keys") or [])][:60])
                rolled = self._guard(pack, res, before, [] if pack.buildable else errors, log)
            return {"added": 0 if rolled else added, "errors": len(errors), "rolled_back": rolled,
                    "reason": res.get("reason", "")}
        self._job(work)

    def rebuild(self, b):
        pack = Pack(b["language"])

        def work(log):
            with BUILD_LOCK, self._logged(pack, "rebuild", snapshot=True) as res:
                errors = X.rebuild(pack, log=log)
                res["errors"] = len(errors)
            return {"errors": len(errors)}
        self._job(work)

    def sentences(self, b):
        """Write sentences. The result is saved as a draft before it is sent, so it is not lost if the page that
        asked has gone (another tab, a reload, the app closed); the Lab shows the newest draft when it opens."""
        pack = Pack(b["language"])
        model, n = M.Model(role="build"), int(b.get("n", 8))

        def work(log):
            with self._logged(pack, "sentences", topic=b["topic"], n=n, model=model.model) as res:
                ok, bad = X.propose_sentences(pack, b["topic"], model, n=n, log=log)
                name = X.save_sentence_draft(pack, b["topic"], ok, bad, model.model)
                log(f"saved as draft {name}")
                res.update(draft=name, passed=len(ok), rejected=len(bad),
                           sentences=[f"{s['v']} ({s['en']})" for s in ok][:20])
            return {"ok": ok, "bad": bad, "draft": name}
        self._answer(b, work)

    def sentence_drafts(self, q):
        pack = Pack(q["language"])
        if q.get("name"):
            return self._json({"name": q["name"], **X.read_draft(pack, q["name"])})
        self._json({"drafts": X.sentence_drafts(pack)})

    def sentences_add(self, b):
        pack = Pack(b["language"])
        with BUILD_LOCK, self._logged(pack, "sentences_add", snapshot=True, draft=b.get("draft") or "") as res:
            path, added = X.add_sentences(pack, b["sentences"])
            if b.get("draft"):
                X.mark_draft_added(pack, b["draft"], [s["v"] for s in b["sentences"]])
            if pack.buildable:
                learn.build_course(pack)
            res.update(added=added, sentences=[f"{s['v']} ({s.get('en', '')})" for s in b["sentences"]][:40])
        self._json({"added": added, "path": relpath(path)})

    def topics(self, b):
        pack = Pack(b["language"])
        model = M.Model(role="build") if b.get("ai") else None

        def work(log):
            if not model:
                return {"topics": X.suggest_topics(pack, None)}
            with self._logged(pack, "topics", model=model.model) as res:
                topics = X.suggest_topics(pack, model, log=log)
                res["topics"] = topics
            return {"topics": topics}
        self._answer(b, work)

    def new(self, b):
        self._sse_start()
        try:
            home = newlang.create(b["name"], language=b.get("language") or None, order=b.get("order", "SOV"),
                                  branches=str(b.get("branches") or "standard").split(","),
                                  eras=str(b.get("eras") or "Ancient,Old,Middle,Modern").split(","),
                                  consonants=b.get("consonants") or newlang.DEFAULT_CONSONANTS,
                                  vowels=b.get("vowels") or newlang.DEFAULT_VOWELS, about=b.get("about", ""),
                                  canon=bool(b.get("canon")))
            if b.get("design"):
                (home / "DESIGN.md").write_text((home / "DESIGN.md").read_text(encoding="utf-8").replace(
                    "## Who speaks it\n", "## Who speaks it\n\n" + b["design"].strip() + "\n", 1), encoding="utf-8")
            self._sse({"line": f"created {relpath(home)}"})
            with BUILD_LOCK:
                rows, errors, warnings = newlang.first_build(home)
            try:
                from utp.core import history as H
                H.note(Pack(home.name), "new", entries=len(rows), errors=len(errors),
                       **({"who": self.user["username"]} if self.server_mode and self.user else {}))
            except Exception:
                pass
            self._sse({"line": f"first build: {len(rows)} entries, {len(errors)} errors; Lab and course written"})
            self._sse({"done": True, "id": home.name, "home": relpath(home)})
        except Exception as e:
            self._sse({"error": f"{type(e).__name__}: {e}"})

    def run(self, b):
        args = [str(a) for a in b.get("args", [])]
        if not args or args[0] not in RUNNABLE:
            return self._error(f"not a UTP command (one of: {', '.join(sorted(RUNNABLE))})")
        self._sse_start()
        proc = subprocess.Popen([sys.executable, str(REPO / "utp" / "utp.py"), *args], cwd=REPO, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1,
                                **guard.NO_WINDOW)
        for line in proc.stdout:
            self._sse({"line": line.rstrip("\n")})
        self._sse({"done": True, "code": proc.wait()})


    # ---------- server mode: accounts ----------
    def session_info(self, q):
        if not self.server_mode:
            return self._json({"mode": "standalone", "user": None})
        st = self.store.server_settings()
        user = {k: self.user[k] for k in ("id", "username", "role", "kind")} if self.user else None
        self._json({"mode": "server", "setup": self.store.setup_needed(), "signup": st["signup"], "pin_min": st["pin_min"],
                    "password_min": A.PASSWORD_MIN, "user": user})

    def _need_server(self):
        if not self.server_mode:
            raise PermissionError("accounts exist only on a shared server (UTP_MODE=server)")

    def _signed_in(self, user, token, csrf, code=200):
        self._send(code, {"user": {k: user[k] for k in ("id", "username", "role")}, "csrf": csrf},
                   extra=self._set_cookie(token, A.SESSION_SECONDS))

    def first_admin(self, b):
        """The first admin, on a server with no accounts yet."""
        self._need_server()
        user = self.store.create_user(b.get("username"), b.get("secret"), b.get("kind") or "password", role="admin",
                                      first_admin=True)
        token, csrf = self.store.new_session(user["id"])
        self._signed_in(user, token, csrf)

    def login(self, b):
        self._need_server()
        user, token, csrf = self.store.login(b.get("username"), b.get("secret"), self._client_ip())
        self._signed_in(user, token, csrf)

    def logout(self, b):
        self._need_server()
        self.store.logout(self._cookie(A.COOKIE))
        self._send(200, {"ok": True}, extra=self._set_cookie("", 0))

    def signup(self, b):
        self._need_server()
        if self.store.server_settings()["signup"] != "approval":
            raise PermissionError("this server does not take sign-ups; ask its administrator for an account")
        self.store.create_user(b.get("username"), b.get("secret"), b.get("kind") or "password", role="user", status="pending")
        self._json({"ok": True, "pending": True})

    def account(self, b):
        """Change your own password or PIN (the current one is needed)."""
        self._need_server()
        self.store.change_own_secret(self.user["id"], b.get("current"), b.get("secret"), b.get("kind") or "password")
        self._json({"ok": True})

    def get_progress(self, q):
        if not self.server_mode:
            return self._json({"exists": False, "data": None})
        data = self.store.progress(self.user["id"], q.get("page", ""), q.get("doc", ""))
        self._json({"exists": data is not None, "data": data})

    def set_progress(self, b):
        self._need_server()
        self.store.set_progress(self.user["id"], str(b["page"]), str(b["doc"]), b.get("data"))
        self._json({"ok": True})

    def history(self, q):
        if not self.server_mode:
            return self._json({"chats": []})
        if q.get("id"):
            c = self.store.chat(self.user["id"], int(q["id"]))
            return self._json({"chat": c}) if c else self._error("no such conversation", 404)
        self._json({"chats": self.store.chats(self.user["id"])})

    def history_delete(self, b):
        self._need_server()
        self.store.delete_chat(self.user["id"], int(b["id"]))
        self._json({"chats": self.store.chats(self.user["id"])})

    def list_users(self, q):
        self._need_server()
        self._json({"users": self.store.users(), "settings": self.store.server_settings(), "roles": list(A.ROLES)})

    def save_user(self, b):
        """Create an account (no id) or change one: role, status (approve a sign-up, disable), a new secret."""
        self._need_server()
        if b.get("id"):
            user = self.store.update_user(int(b["id"]), role=b.get("role"), status=b.get("status"),
                                          secret=b.get("secret") or None, kind=b.get("kind") or None)
        else:
            user = self.store.create_user(b.get("username"), b.get("secret"), b.get("kind") or "password",
                                          role=b.get("role") or "user")
        self._json({"user": user, "users": self.store.users()})

    def delete_user(self, b):
        self._need_server()
        if int(b["id"]) == self.user["id"]:
            raise A.AuthError("you cannot delete your own account")
        self.store.delete_user(int(b["id"]))
        self._json({"users": self.store.users()})

    def set_server_settings(self, b):
        self._need_server()
        self._json({"settings": self.store.set_server_settings(pin_min=b.get("pin_min"), signup=b.get("signup"))})


def allowed_hosts():
    """Server mode: the names this server answers to (UTP_ALLOWED_HOSTS, comma-separated), plus this machine's own
    names for the healthcheck. Requests for any other Host are refused, which stops DNS rebinding."""
    names = {h.strip().lower() for h in os.environ.get("UTP_ALLOWED_HOSTS", "").split(",") if h.strip()}
    return names | {"localhost", "127.0.0.1", "::1"}


def serve(port=8765, host="127.0.0.1", mode=None):
    """The app's HTTP server. mode "server" (or UTP_MODE=server) turns on accounts; anything else is the
    standalone app: one person, no accounts."""
    server_mode = mode == "server" or (mode is None and A.enabled())
    for p in ([port] if server_mode and port else [port, 0] if port else [0]):
        try:
            srv = ThreadingHTTPServer((host, p), Handler)
            break
        except OSError:
            continue
    else:
        raise OSError(f"port {port} is busy" if server_mode else "no free port")
    srv.mode = "server" if server_mode else "standalone"
    if server_mode:
        srv.store = A.Store()
        srv.allowed_hosts = allowed_hosts()
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the app in the browser")
    ap.add_argument("--language")
    ap.add_argument("--page", choices=["lab", "course"])
    ap.add_argument("--print-port", action="store_true", help="print UTP_PORT=<port> (for the desktop shell)")
    a = ap.parse_args(argv)
    if A.enabled():                                    # a shared server (Docker): see docs/SERVER.md
        host = os.environ.get("UTP_HOST", "127.0.0.1")
        port = int(os.environ.get("UTP_PORT") or a.port)
        srv = serve(port, host=host, mode="server")
        print(f"UTP server on {host}:{srv.server_port}; answers to {', '.join(sorted(srv.allowed_hosts))}; "
              f"accounts in {srv.store.path}" + ("; open it to create the first admin" if srv.store.setup_needed() else ""),
              flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    srv = serve(a.port, mode="standalone")
    port = srv.server_port
    url = f"http://127.0.0.1:{port}/"
    if a.language and a.page:
        page = next((l["pages"].get("utp_lab" if a.page == "lab" else "course") or l["pages"].get(a.page)
                     for l in languages() if l["id"] == a.language), None)
        url += f"files/{page}" if page else f"#lang={a.language}"
    elif a.language:
        url += f"#lang={a.language}"
    if a.print_port:
        print(f"UTP_PORT={port}", flush=True)
    print(f"UTP app: {url}   (Ctrl+C to stop)", flush=True)
    if a.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
