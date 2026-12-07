"""Server mode: accounts, sessions, roles and each person's own data, in one SQLite file ($UTP_HOME/users.db).

Used only when the app runs with UTP_MODE=server (see docs/SERVER.md). The standalone app (one person, on
127.0.0.1, no accounts) never opens this file.

  users      username, role (user | linguist | admin), a password or PIN hashed with scrypt, status
             (active | pending | disabled), appearance choices
  sessions   random tokens (only their SHA-256 is stored), each with its CSRF token
  failures   failed sign-ins per account and per address: 5 lock both for 15 minutes
  settings   the PIN minimum and whether people may ask for an account
  progress   course progress, per person and page
  chats      the app's conversations, per person

Standard library only: sqlite3, hashlib.scrypt, secrets, hmac.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time

if __name__ == "__main__":                       # run as a script: make the utp package importable
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from utp.core import config as C  # noqa: E402

COOKIE = "utp_session"
ROLES = ("user", "linguist", "admin")
RANK = {r: i for i, r in enumerate(ROLES)}
KINDS = ("password", "pin")
STATUSES = ("active", "pending", "disabled")
APPEARANCE = ("theme", "layout", "year", "sounds", "palette", "shape", "glass", "custom")
LOCK_AFTER = 5
LOCK_SECONDS = 15 * 60
SESSION_SECONDS = 14 * 24 * 3600
PIN_MIN = 4
PASSWORD_MIN = 8
MAX_PROGRESS = 2_000_000
MAX_CHAT = 2_000_000
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}
USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,31}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, role TEXT NOT NULL,
  secret TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
  prefs TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL, last_login REAL);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS failures (key TEXT PRIMARY KEY, count INTEGER NOT NULL, last REAL NOT NULL, locked_until REAL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS progress (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, page TEXT NOT NULL, doc TEXT NOT NULL,
  data TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY (user_id, page, doc));
CREATE TABLE IF NOT EXISTS chats (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL,
  language TEXT, messages TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
"""


def enabled():
    """True when this process should run as a shared server (UTP_MODE=server)."""
    return os.environ.get("UTP_MODE", "").strip().lower() == "server"


class AuthError(Exception):
    """A refused sign-in, sign-up or change; the message is safe to show."""


def hash_secret(secret):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(secret.encode("utf-8"), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${h.hex()}"


def verify_secret(secret, stored):
    try:
        _, n, r, p, salt, want = stored.split("$")
        got = hashlib.scrypt(secret.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got.hex(), want)
    except (ValueError, TypeError):
        return False


_DUMMY = None


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Store:
    def __init__(self, path=None):
        self.path = path or (C.home() / "users.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        if os.name != "nt":
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def _q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _one(self, sql, args=()):
        rows = self._q(sql, args)
        return rows[0] if rows else None

    # ---------- server settings ----------
    def setting(self, key, default=None):
        row = self._one("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else default

    def server_settings(self):
        return {"pin_min": max(PIN_MIN, int(self.setting("pin_min", PIN_MIN))),
                "signup": self.setting("signup", "off") if self.setting("signup", "off") in ("off", "approval") else "off"}

    def set_server_settings(self, pin_min=None, signup=None):
        with self.lock:
            if pin_min is not None:
                pin_min = int(pin_min)
                if not PIN_MIN <= pin_min <= 32:
                    raise AuthError(f"the PIN minimum must be between {PIN_MIN} and 32 digits")
                self.db.execute("INSERT OR REPLACE INTO settings VALUES ('pin_min', ?)", (json.dumps(pin_min),))
            if signup is not None:
                if signup not in ("off", "approval"):
                    raise AuthError("sign-up is 'off' or 'approval'")
                self.db.execute("INSERT OR REPLACE INTO settings VALUES ('signup', ?)", (json.dumps(signup),))
        return self.server_settings()

    # ---------- users ----------
    def check_secret(self, secret, kind):
        if kind not in KINDS:
            raise AuthError("choose a password or a PIN")
        secret = secret or ""
        if kind == "pin":
            n = self.server_settings()["pin_min"]
            if not secret.isdigit() or len(secret) < n:
                raise AuthError(f"a PIN is at least {n} digits, digits only")
        elif len(secret) < PASSWORD_MIN:
            raise AuthError(f"a password is at least {PASSWORD_MIN} characters")
        return secret

    def count_users(self):
        return self._one("SELECT COUNT(*) AS n FROM users")["n"]

    def setup_needed(self):
        return self.count_users() == 0

    def create_user(self, username, secret, kind="password", role="user", status="active", first_admin=False):
        username = (username or "").strip()
        if not USERNAME.match(username):
            raise AuthError("a username is 2 to 32 letters, digits, dots, dashes or underscores")
        if role not in ROLES or status not in STATUSES:
            raise AuthError("unknown role or status")
        self.check_secret(secret, kind)
        with self.lock:
            if first_admin and self.count_users():
                raise AuthError("this server already has an administrator")
            try:
                cur = self.db.execute("INSERT INTO users (username, role, secret, kind, status, created) VALUES (?, ?, ?, ?, ?, ?)",
                                      (username, role, hash_secret(secret), kind, status, time.time()))
            except sqlite3.IntegrityError:
                raise AuthError("that username is taken") from None
        return self.user(cur.lastrowid)

    def user(self, uid):
        row = self._one("SELECT * FROM users WHERE id = ?", (uid,))
        return self._public(row) if row else None

    @staticmethod
    def _public(row):
        return {"id": row["id"], "username": row["username"], "role": row["role"], "kind": row["kind"],
                "status": row["status"], "created": row["created"], "last_login": row["last_login"]}

    def users(self):
        return [self._public(r) for r in self._q("SELECT * FROM users ORDER BY username COLLATE NOCASE")]

    def _active_admins(self, excluding=None):
        return self._one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND status = 'active' AND id != ?",
                         (excluding or -1,))["n"]

    def update_user(self, uid, role=None, status=None, secret=None, kind=None):
        with self.lock:
            row = self._one("SELECT * FROM users WHERE id = ?", (uid,))
            if not row:
                raise AuthError("no such user")
            role, status = role or row["role"], status or row["status"]
            if role not in ROLES or status not in STATUSES:
                raise AuthError("unknown role or status")
            if row["role"] == "admin" and (role != "admin" or status != "active") and not self._active_admins(uid):
                raise AuthError("keep at least one active administrator")
            self.db.execute("UPDATE users SET role = ?, status = ? WHERE id = ?", (role, status, uid))
            if secret:
                kind = kind or row["kind"]
                self.check_secret(secret, kind)
                self.db.execute("UPDATE users SET secret = ?, kind = ? WHERE id = ?", (hash_secret(secret), kind, uid))
            if secret or status != "active" or role != row["role"]:
                self.db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))   # sign them out everywhere
        return self.user(uid)

    def delete_user(self, uid):
        with self.lock:
            row = self._one("SELECT * FROM users WHERE id = ?", (uid,))
            if not row:
                raise AuthError("no such user")
            if row["role"] == "admin" and not self._active_admins(uid):
                raise AuthError("keep at least one active administrator")
            self.db.execute("DELETE FROM users WHERE id = ?", (uid,))

    def change_own_secret(self, uid, current, secret, kind):
        row = self._one("SELECT * FROM users WHERE id = ?", (uid,))
        if not row or not verify_secret(current or "", row["secret"]):
            raise AuthError("the current password or PIN is not right")
        self.check_secret(secret, kind)
        with self.lock:
            self.db.execute("UPDATE users SET secret = ?, kind = ? WHERE id = ?", (hash_secret(secret), kind, uid))

    # ---------- sign-in, lockout, sessions ----------
    def _locked(self, key, now):
        row = self._one("SELECT * FROM failures WHERE key = ?", (key,))
        return row["locked_until"] if row and row["locked_until"] and row["locked_until"] > now else None

    def _fail(self, key, now):
        with self.lock:
            row = self._one("SELECT * FROM failures WHERE key = ?", (key,))
            count = 0 if not row or now - row["last"] > LOCK_SECONDS or (row["locked_until"] and row["locked_until"] <= now) else row["count"]
            count += 1
            self.db.execute("INSERT OR REPLACE INTO failures VALUES (?, ?, ?, ?)",
                            (key, count, now, now + LOCK_SECONDS if count >= LOCK_AFTER else None))

    def login(self, username, secret, ip):
        """Check a sign-in. Returns (user, token, csrf); raises AuthError with a message to show."""
        global _DUMMY
        now = time.time()
        keys = [f"user:{(username or '').strip().lower()}", f"ip:{ip}"]
        until = max([t for t in (self._locked(k, now) for k in keys) if t] or [0])
        if until:
            raise AuthError(f"Too many failed sign-ins. Try again in {max(1, round((until - now) / 60))} minutes.")
        row = self._one("SELECT * FROM users WHERE username = ?", ((username or "").strip(),))
        if row:
            ok = verify_secret(secret or "", row["secret"])
        else:                                                       # same work either way: no hint which names exist
            _DUMMY = _DUMMY or hash_secret("not a user")
            verify_secret(secret or "", _DUMMY)
            ok = False
        if not ok or row["status"] == "disabled":
            for k in keys:
                self._fail(k, now)
            raise AuthError("That username and password or PIN do not match.")
        if row["status"] == "pending":
            raise AuthError("Your account is waiting for an administrator's approval.")
        with self.lock:
            self.db.execute("DELETE FROM failures WHERE key = ?", (keys[0],))
            self.db.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        token, csrf = self.new_session(row["id"])
        return self.user(row["id"]), token, csrf

    def new_session(self, uid):
        token, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
        with self.lock:
            self.db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)", (_token_hash(token), uid, csrf, now, now + SESSION_SECONDS))
            self.db.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, uid))
        return token, csrf

    def session(self, token):
        """The signed-in person for a session cookie: {id, username, role, csrf, prefs}, or None."""
        if not token:
            return None
        row = self._one("SELECT s.csrf, s.expires, u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
                        (_token_hash(token),))
        if not row or row["expires"] < time.time() or row["status"] != "active":
            return None
        return {**self._public(row), "csrf": row["csrf"], "prefs": json.loads(row["prefs"] or "{}")}

    def logout(self, token):
        with self.lock:
            self.db.execute("DELETE FROM sessions WHERE token = ?", (_token_hash(token or ""),))

    # ---------- each person's own data ----------
    def set_prefs(self, uid, patch):
        with self.lock:
            row = self._one("SELECT prefs FROM users WHERE id = ?", (uid,))
            prefs = json.loads(row["prefs"] or "{}") if row else {}
            prefs.update({k: v for k, v in patch.items() if k in APPEARANCE})
            self.db.execute("UPDATE users SET prefs = ? WHERE id = ?", (json.dumps(prefs), uid))
        return prefs

    def progress(self, uid, page, doc):
        row = self._one("SELECT data FROM progress WHERE user_id = ? AND page = ? AND doc = ?", (uid, page, doc))
        return json.loads(row["data"]) if row else None

    def set_progress(self, uid, page, doc, data):
        text = json.dumps(data, ensure_ascii=False)
        if len(text) > MAX_PROGRESS or len(page) > 400 or len(doc) > 400:
            raise AuthError("progress record too large")
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO progress VALUES (?, ?, ?, ?, ?)", (uid, page, doc, text, time.time()))

    def chats(self, uid, limit=40):
        return [dict(r) for r in self._q("SELECT id, title, language, updated FROM chats WHERE user_id = ? ORDER BY updated DESC LIMIT ?",
                                         (uid, limit))]

    def chat(self, uid, cid):
        row = self._one("SELECT * FROM chats WHERE id = ? AND user_id = ?", (cid, uid))
        return {"id": row["id"], "title": row["title"], "language": row["language"],
                "messages": json.loads(row["messages"]), "updated": row["updated"]} if row else None

    def save_chat(self, uid, cid, messages, language=None):
        """Store a conversation; cid None (or not this person's) starts a new one. Returns its id."""
        text, now = json.dumps(messages, ensure_ascii=False), time.time()
        if len(text) > MAX_CHAT:
            raise AuthError("conversation too long to keep")
        first = next((m["content"] for m in messages if m.get("role") == "user"), "Conversation")
        title = " ".join(first.split())[:70] or "Conversation"
        with self.lock:
            if cid and self._one("SELECT id FROM chats WHERE id = ? AND user_id = ?", (cid, uid)):
                self.db.execute("UPDATE chats SET messages = ?, language = ?, updated = ? WHERE id = ?", (text, language, now, cid))
                return cid
            cur = self.db.execute("INSERT INTO chats (user_id, title, language, messages, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
                                  (uid, title, language, text, now, now))
            return cur.lastrowid

    def delete_chat(self, uid, cid):
        with self.lock:
            self.db.execute("DELETE FROM chats WHERE id = ? AND user_id = ?", (cid, uid))

    def close(self):
        with self.lock:
            self.db.close()


def main(argv=None):
    """For the server's operator, from a shell on the server (docker compose exec utp python utp/app/accounts.py ...):
    list the accounts, set a new password or PIN (a forgotten admin's, say), or lift a lockout."""
    import argparse
    import getpass
    ap = argparse.ArgumentParser(description=main.__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the accounts and their roles")
    r = sub.add_parser("reset", help="set a new password or PIN; asks for it, and signs the account out everywhere")
    r.add_argument("username")
    r.add_argument("--pin", action="store_true", help="a PIN instead of a password")
    r.add_argument("--role", choices=ROLES, help="also give this role")
    sub.add_parser("unlock", help="lift every sign-in lockout")
    a = ap.parse_args(argv)
    store = Store()
    if a.cmd == "list":
        for u in store.users():
            print(f"{u['username']:<24} {u['role']:<9} {u['status']:<9} {u['kind']}")
        return 0
    if a.cmd == "unlock":
        with store.lock:
            store.db.execute("DELETE FROM failures")
        print("lockouts lifted")
        return 0
    row = store._one("SELECT id FROM users WHERE username = ?", (a.username,))
    if not row:
        print(f"no account named {a.username}")
        return 1
    secret = getpass.getpass("New PIN: " if a.pin else "New password: ")
    if secret != getpass.getpass("Again: "):
        print("the two entries differ")
        return 1
    try:
        store.update_user(row["id"], role=a.role, status="active", secret=secret, kind="pin" if a.pin else "password")
    except AuthError as e:
        print(e)
        return 1
    print(f"{a.username}: new {'PIN' if a.pin else 'password'} set; signed out everywhere")
    return 0


if __name__ == "__main__":
    sys.exit(main())
