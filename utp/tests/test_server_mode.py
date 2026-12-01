"""Server mode (UTP_MODE=server): accounts, sessions, roles, CSRF and the hardening around them.

  python3 utp/tests/test_server_mode.py

Uses only localhost and temporary folders: no real model, and nothing in the repository changes.
1. The standalone app is unchanged: no accounts, no users.db, every route open on 127.0.0.1.
2. First run: the sign-in page, a setup page for the first admin, then no second setup.
3. Hosts: only UTP_ALLOWED_HOSTS (and this machine) are answered.
4. Sessions: HttpOnly, SameSite=Strict cookies; CSRF token on every POST; cross-site Origin refused; logout.
5. Secrets: scrypt-hashed passwords and PINs; the PIN minimum; lockout of account and address after 5 failures.
6. Roles: every /api route against anonymous, user, linguist and admin, enforced on the server.
7. Files: only the language and workspace folders; a language's private sources need linguist; writes need linguist.
8. Per person: course progress, chat history and appearance; API keys never reach a page.
9. Sign-up: off by default; with approval, an account waits until an admin approves it.
"""
import http.client
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import threading
import time

UTP = pathlib.Path(__file__).resolve().parent.parent
REPO = UTP.parent
TMP = pathlib.Path(tempfile.mkdtemp())
(TMP / "languages").mkdir()
(TMP / "ws").mkdir()
os.environ.update(UTP_LANGUAGES=str(TMP / "languages"), UTP_HOME=str(TMP / "home"),
                  UTP_ALLOWED_HOSTS="utp.example,utp.lan", UTP_TRUST_PROXY="1")
for k in ("UTP_MODE", "UTP_LLM_PROVIDER", "UTP_LLM_URL", "UTP_LLM_MODEL", "UTP_LLM_KEY", "ANTHROPIC_API_KEY",
          "OPENAI_API_KEY", "UTP_COOKIE_SECURE"):
    os.environ.pop(k, None)
sys.path.insert(0, str(REPO))

from utp.app import accounts as A  # noqa: E402
from utp.app import server as S  # noqa: E402
from utp.core import config as C  # noqa: E402

# nothing listens here, so a route that reaches for a model fails at once instead of waiting
C.update({"speech": {"url": "http://127.0.0.1:9"}})
C.upsert_connection({"id": "local", "name": "Nowhere", "provider": "ollama", "url": "http://127.0.0.1:9/v1", "model": "m"})


class Client:
    """One browser: its cookie and CSRF token, its Host and address."""

    def __init__(self, port, host="utp.example", ip="10.0.0.1"):
        self.port, self.host, self.ip, self.cookie, self.csrf = port, host, ip, None, None

    def req(self, method, path, body=None, csrf=True, origin=None, host=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": host or self.host, "X-Forwarded-For": self.ip, **(headers or {})}
        if self.cookie:
            h["Cookie"] = f"{A.COOKIE}={self.cookie}"
        if method == "POST":
            h["Content-Type"] = "application/json"
            if csrf and self.csrf:
                h["X-CSRF-Token"] = self.csrf
            if origin:
                h["Origin"] = origin
        c.request(method, path, json.dumps(body or {}).encode() if method == "POST" else None, h)
        r = c.getresponse()
        text = r.read().decode("utf-8", "replace")
        cookie = r.getheader("Set-Cookie")
        c.close()
        if cookie and cookie.startswith(A.COOKIE + "="):
            self.cookie = cookie.split(";")[0].split("=", 1)[1] or None
            self.last_cookie = cookie
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict) and data.get("csrf"):
            self.csrf = data["csrf"]
        return r.status, data, text

    def get(self, path, **kw):
        return self.req("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.req("POST", path, body, **kw)

    def login(self, username, secret):
        self.cookie = self.csrf = None
        return self.post("/api/login", {"username": username, "secret": secret})


def main():
    report, fails = [], 0

    def check(ok, text):
        nonlocal fails
        fails += not ok
        report.append(f"[{'PASS' if ok else 'FAIL'}] {text}")

    # 1. standalone: exactly as before
    solo = S.serve(0, mode="standalone")
    threading.Thread(target=solo.serve_forever, daemon=True).start()
    sc = Client(solo.server_port, host=f"127.0.0.1:{solo.server_port}")
    st_langs, langs, _ = sc.get("/api/languages")
    st_page, _, page = sc.get("/")
    st_der, der, _ = sc.post("/api/derive", {"language": "vulcan", "proto": "*sehaik"})
    st_sess, sess, _ = sc.get("/api/session")
    st_x, _, _ = sc.post("/api/derive", {"language": "vulcan", "proto": "*sehaik"}, origin="http://evil.example")
    check(st_langs == 200 and "vulcan" in {l["id"] for l in langs["languages"]} and st_page == 200 and "/ui/app.js" in page
          and "UTP_SESSION" not in page and st_der == 200 and der["branches"] and sess == {"mode": "standalone", "user": None}
          and st_x == 403 and not (TMP / "home" / "users.db").exists(),
          "standalone: no accounts and no users.db; app, languages and engine open; cross-site POST still refused")
    solo.shutdown()
    solo.server_close()

    # 2. server mode, first run
    srv = S.serve(0, mode="server")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_port
    anon = Client(port)
    st, data, page = anon.get("/")
    _, sess, _ = anon.get("/api/session")
    st_h, health, _ = anon.get("/api/health")
    st_l, _, _ = anon.get("/api/languages")
    st_f, _, _ = anon.get("/files/vulcan-conlang/README.md")
    check(st == 200 and 'id="login"' in page and "/ui/app.js" not in page and sess["setup"] is True and sess["user"] is None
          and health == {"ok": True, "mode": "server"} and st_l == 401 and st_f == 401,
          "server: signed out, / is the sign-in page; health says only ok; routes and pages need a session")

    admin = Client(port)
    st_bad, err, _ = admin.post("/api/setup", {"username": "arcadia", "secret": "short", "kind": "password"})
    st, data, _ = admin.post("/api/setup", {"username": "arcadia", "secret": "correct horse", "kind": "password"})
    cookie = admin.last_cookie
    st2, err2, _ = Client(port).post("/api/setup", {"username": "mallory", "secret": "another one", "kind": "password"})
    check(st_bad == 400 and "at least 8" in err["error"] and st == 200 and data["user"]["role"] == "admin"
          and "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Secure" not in cookie
          and st2 == 400 and "already" in err2["error"],
          "setup: the first admin (password of 8+), HttpOnly SameSite=Strict cookie; no second setup")
    st, data, page = admin.get("/")
    check(st == 200 and "/ui/app.js" in page and "window.UTP_SESSION=" in page and admin.csrf in page and "/ui/server.js" in page,
          "server: signed in, / is the app, with the session and CSRF token in the page")

    # 3. hosts
    st_evil, _, _ = admin.get("/api/languages", host="evil.example")
    st_lan, _, _ = admin.get("/api/languages", host="utp.lan:8765")
    st_local, h2, _ = Client(port, host=f"127.0.0.1:{port}").get("/api/health")
    check(st_evil == 400 and st_lan == 200 and st_local == 200 and h2["ok"],
          "hosts: an unlisted Host is refused; UTP_ALLOWED_HOSTS (any port) and this machine answer")

    # 4. CSRF and Origin
    st_no, e_no, _ = admin.post("/api/server/settings", {}, csrf=False)
    st_wrong, _, _ = admin.req("POST", "/api/server/settings", {}, csrf=False, headers={"X-CSRF-Token": "nope"})
    st_x, _, _ = admin.post("/api/server/settings", {}, origin="https://evil.example")
    st_ok, _, _ = admin.post("/api/server/settings", {}, origin="https://utp.example")
    check(st_no == 403 and "CSRF" in e_no["error"] and st_wrong == 403 and st_x == 403 and st_ok == 200,
          "csrf: a POST without the token, with a wrong one, or from another site is refused")

    # 5. accounts, secrets, lockout
    _, made, _ = admin.post("/api/users/save", {"username": "lin", "secret": "linguist pass", "kind": "password", "role": "linguist"})
    _, made_u, _ = admin.post("/api/users/save", {"username": "kid", "secret": "1234", "kind": "pin", "role": "user"})
    st_pin, e_pin, _ = admin.post("/api/users/save", {"username": "tiny", "secret": "12", "kind": "pin"})
    st_alpha, _, _ = admin.post("/api/users/save", {"username": "alpha", "secret": "12ab", "kind": "pin"})
    admin.post("/api/server/settings", {"pin_min": 6})
    st_pin6, e_pin6, _ = admin.post("/api/users/save", {"username": "kid2", "secret": "1234", "kind": "pin"})
    st_pin6ok, _, _ = admin.post("/api/users/save", {"username": "kid3", "secret": "123456", "kind": "pin"})
    admin.post("/api/server/settings", {"pin_min": 4})
    db = sqlite3.connect(str(TMP / "home" / "users.db"))
    stored = dict(db.execute("SELECT username, secret FROM users").fetchall())
    check(made["user"]["role"] == "linguist" and made_u["user"]["kind"] == "pin" and st_pin == 400 and "4 digits" in e_pin["error"]
          and st_alpha == 400 and st_pin6 == 400 and "6 digits" in e_pin6["error"] and st_pin6ok == 200
          and all(v.startswith("scrypt$") and "1234" not in v and "pass" not in v for v in stored.values()),
          "secrets: passwords and PINs of 4+ digits (an admin can raise it), stored only as scrypt hashes")

    lin, kid = Client(port, ip="10.0.0.2"), Client(port, ip="10.0.0.3")
    st_l, _, _ = lin.login("lin", "linguist pass")
    st_k, _, _ = kid.login("kid", "1234")
    check(st_l == 200 and st_k == 200 and lin.cookie and kid.cookie, "login: a password and a PIN sign in")

    attacker = Client(port, ip="10.9.9.9")
    for _ in range(5):
        st_f, e_f, _ = attacker.login("kid", "0000")
    st_lock, e_lock, _ = attacker.login("kid", "1234")                     # right PIN, locked account and address
    st_ip, e_ip, _ = attacker.login("lin", "linguist pass")                 # another account from the locked address
    st_acc, e_acc, _ = Client(port, ip="10.0.0.50").login("kid", "1234")    # the locked account from elsewhere
    st_other, _, _ = Client(port, ip="10.0.0.51").login("lin", "linguist pass")
    check(st_f == 400 and "do not match" in e_f["error"] and st_lock == 400 and "Too many" in e_lock["error"]
          and st_ip == 400 and "Too many" in e_ip["error"] and st_acc == 400 and "Too many" in e_acc["error"] and st_other == 200,
          "lockout: 5 failures lock the account and the address for 15 minutes; others are unaffected")
    db.execute("UPDATE failures SET locked_until = ?", (time.time() - 1,))
    db.commit()
    st_after, _, _ = Client(port, ip="10.0.0.52").login("kid", "1234")
    st_nouser, e_nouser, _ = Client(port, ip="10.0.0.53").login("nobody", "whatever1")
    check(st_after == 200 and st_nouser == 400 and e_nouser["error"] == e_f["error"],
          "lockout: lifted after 15 minutes; an unknown name gets the same answer as a wrong secret")

    gone = Client(port, ip="10.0.0.4")
    gone.login("lin", "linguist pass")
    old_cookie, old_csrf = gone.cookie, gone.csrf
    st_out, _, _ = gone.post("/api/logout")
    gone.cookie, gone.csrf = old_cookie, old_csrf
    st_after, _, _ = gone.get("/api/languages")
    check(st_out == 200 and st_after == 401, "logout: the session ends on the server, not only in the browser")

    # 6. every route against every role
    who = {"anonymous": Client(port, ip="10.0.1.1"), "user": kid, "linguist": lin, "admin": admin}
    skip = {"/api/login", "/api/logout", "/api/setup", "/api/signup"}
    wrong = []
    for method, table in (("GET", S.Handler.GET), ("POST", S.Handler.POST)):
        for path, (_, need) in table.items():
            if path in skip:
                continue
            for role, client in who.items():
                if need is None:
                    allowed = True
                elif role == "anonymous" or need == "off":
                    allowed = False
                else:
                    allowed = A.RANK[role] >= A.RANK[need]
                st, data, _ = client.req(method, path, {} if method == "POST" else None)
                refused = st in (401, 403) and not (data or {}).get("error", "").startswith("only ")
                if role == "anonymous" and need is not None:
                    ok = st == 401
                else:
                    ok = refused != allowed
                if not ok:
                    wrong.append(f"{method} {path} as {role}: {st} {str(data)[:80]}")
    routes = len(S.Handler.GET) + len(S.Handler.POST) - len(skip)
    check(not wrong, f"roles: {routes} routes x 4 (anonymous 401; user, linguist, admin as the table says) {wrong[:6]}")
    st_run, _, _ = admin.post("/api/run", {"args": ["stats", "sample"]})
    st_short, _, _ = admin.post("/api/shortcut", {})
    check(st_run == 200 and st_short == 403, "hardening: /api/run is admin only; /api/shortcut is off on a server")

    # 7. files
    C.update({"paths": {"workspaces": [{"name": "Notes", "path": str(TMP / "ws")}]}})
    st_eng, _, _ = kid.get("/api/file?path=utp/app/server.py")
    st_cfg, _, _ = admin.get("/api/file?path=" + str(TMP / "home" / "config.json"))
    st_doc, doc, _ = kid.get("/api/file?path=vulcan-conlang/README.md")
    st_pub, _, _ = kid.get("/api/tree?path=vulcan-conlang/sources/public")
    st_priv, _, _ = kid.get("/api/tree?path=vulcan-conlang/sources")
    st_priv_l, _, _ = lin.get("/api/tree?path=vulcan-conlang/sources")
    _, top, _ = kid.get("/api/tree")
    _, vtree, _ = kid.get("/api/tree?path=vulcan-conlang")
    st_page, _, page = kid.get("/files/vulcan-conlang/README.md")
    st_eng_page, _, _ = kid.get("/files/utp/app/accounts.py")
    check(st_eng == 403 and st_cfg == 403 and st_doc == 200 and "Vulcan" in doc["text"] and st_pub == 200
          and st_priv == 403 and st_priv_l == 200 and {e["path"] for e in top["entries"]} >= {"vulcan-conlang", "ws/notes"}
          and "utp" not in {e["path"] for e in top["entries"]} and not any(e["name"] == "sources" for e in vtree["entries"])
          and st_page == 200 and st_eng_page == 403,
          "files: only the language and workspace folders; private sources hidden from users, open to linguists")
    st_uw, _, _ = kid.post("/api/file", {"path": "ws/notes/note.md", "text": "hello"})
    st_lw, _, _ = lin.post("/api/file", {"path": "ws/notes/note.md", "text": "hello"})
    st_lo, _, _ = lin.post("/api/file", {"path": "utp/README.md", "text": "x"})
    st_aw, _, _ = admin.post("/api/apply", {"language": "vulcan", "path": "vulcan-conlang/README.md"})
    check(st_uw == 403 and st_lw == 200 and (TMP / "ws" / "note.md").read_text(encoding="utf-8") == "hello" and st_lo == 403
          and st_aw == 403, "files: writing needs linguist, only inside those folders; apply takes only the language's batches")

    # 8. each person's own data
    page_path = "/files/vulcan-conlang/course/vuhlkansu-course.html"
    kid.post("/api/progress", {"page": page_path, "doc": "learners/2", "data": {"v": 1, "items": {"a": 1}}})
    _, mine, _ = kid.get(f"/api/progress?page={page_path}&doc=learners/2")
    _, theirs, _ = lin.get(f"/api/progress?page={page_path}&doc=learners/2")
    check(mine == {"exists": True, "data": {"v": 1, "items": {"a": 1}}} and theirs == {"exists": False, "data": None},
          "progress: each person's course progress is kept on the server, apart from everyone else's")
    kid.post("/api/settings", {"app": {"theme": "dark", "palette": "blue"}})
    st_srv, _, _ = kid.post("/api/settings", {"app": {"port": 9999}})
    _, _, kid_page = kid.get("/")
    _, _, lin_page = lin.get("/")
    _, kid_set, _ = kid.get("/api/settings")
    check('window.UTP_THEME="dark"' in kid_page and 'window.UTP_THEME="dark"' not in lin_page and st_srv == 403
          and kid_set["app"]["theme"] == "dark" and "paths" not in kid_set and C.load()["app"].get("theme") != "dark",
          "appearance: each person's own; a user cannot change the server's settings")
    st_chat, _, chat_text = kid.post("/api/chat", {"messages": [{"role": "user", "content": "hello"}], "chat": "new"})
    cid = srv.store.save_chat(kid_id := kid.get("/api/session")[1]["user"]["id"], None,
                              [{"role": "user", "content": "Tell me about kethra"}, {"role": "assistant", "content": "Ice."}])
    _, hist, _ = kid.get("/api/history")
    _, one, _ = kid.get(f"/api/history?id={cid}")
    st_other, _, _ = lin.get(f"/api/history?id={cid}")
    _, lin_hist, _ = lin.get("/api/history")
    check(st_chat == 200 and kid_id and any(c["title"] == "Tell me about kethra" for c in hist["chats"])
          and one["chat"]["messages"][1]["content"] == "Ice." and st_other == 404 and not lin_hist["chats"],
          "chat history: kept per person; nobody else can open it")
    admin.post("/api/connections", {"connection": {"name": "Claude", "provider": "anthropic", "url": "https://api.anthropic.com",
                                                   "model": "claude-sonnet-5-5"}, "key": "sk-ant-very-secret"})
    leaks = [p for c, p in ((admin, "/api/settings"), (admin, "/api/config"), (kid, "/api/settings"), (admin, "/"),
                            (kid, "/api/health"), (admin, "/api/health")) if "very-secret" in c.get(p)[2]]
    check(not leaks, f"keys: API keys never reach a page {leaks}")

    # 9. sign-up
    st_closed, _, _ = Client(port, ip="10.0.2.1").post("/api/signup", {"username": "newbie", "secret": "new person 1"})
    admin.post("/api/server/settings", {"signup": "approval"})
    st_open, _, _ = Client(port, ip="10.0.2.1").post("/api/signup", {"username": "newbie", "secret": "new person 1"})
    st_wait, e_wait, _ = Client(port, ip="10.0.2.1").login("newbie", "new person 1")
    nid = next(u["id"] for u in admin.get("/api/users")[1]["users"] if u["username"] == "newbie")
    admin.post("/api/users/save", {"id": nid, "status": "active"})
    st_in, data_in, _ = Client(port, ip="10.0.2.1").login("newbie", "new person 1")
    check(st_closed == 403 and st_open == 200 and st_wait == 400 and "approval" in e_wait["error"] and st_in == 200
          and data_in["user"]["role"] == "user", "sign-up: off by default; with approval, the account waits for an admin")
    aid = admin.get("/api/session")[1]["user"]["id"]
    st_demote, e_demote, _ = admin.post("/api/users/save", {"id": aid, "role": "user"})
    st_kick, _, _ = admin.post("/api/users/save", {"id": made_u["user"]["id"], "status": "disabled"})
    st_kid, _, _ = kid.get("/api/languages")
    check(st_demote == 400 and "administrator" in e_demote["error"] and st_kick == 200 and st_kid == 401,
          "admin: the last admin stays; disabling an account signs it out at once")

    srv.shutdown()
    srv.server_close()
    srv.store.close()
    db.close()
    shutil.rmtree(TMP, ignore_errors=True)
    print("\n".join(report))
    print("ALL PASS" if not fails else f"{fails} FAILURES")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
