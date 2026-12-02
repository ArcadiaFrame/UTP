# Handoff for working sessions

Read this first in any Claude Code session on this repository. Much of the Vulcan work was planned in a separate
claude.ai project that Claude Code cannot open, so this page carries what was decided there. **Update it at the end
of every session:** state, decisions, open items. Keep it to one page's worth of each.

## State (1 Dec 2026)

- **Vulcan:** 3,800 dictionary entries after batch 26, 0 errors, 65 accepted warnings. 3,701 entries have a Standard
  Vulcan form; 99 are Romulan-only. This repository is the only current copy. The claude.ai project's
  `vulcan-conlang/` folder stopped at batch 23 and must never be copied back over these files.
- **Course:** Foundations (18 units), Conversation (9 units, from the batch 21 and 22 scenes) and the first two
  Literary and Ceremonial units (tales). Academy is not started.
- **Sources:** `vulcan-conlang/sources/public/` holds the reference pages (species bible, history and culture, the
  canon telepathy catalogue, the 18 Nov decisions). `utp.py expand vulcan` cites them.
- **Andorian:** seven design questions drafted, waiting for Arcadia's decisions.
- **Windows:** runs on the Surface Pro 5 (UTF-8 fixes, UTP.exe from `desktop\Build UTP.bat`, File > Update from
  GitHub). Python 3.12 is installed per user there.
- **Server mode:** in `main` (accounts, roles, CSRF, lockout, per-person progress and chats, Docker,
  `docs/SERVER.md`, `utp/tests/test_server_mode.py`). The Docker image has not been built yet (no Docker on the
  Surface).

## How work moves

- **GitHub is the home; Gitea is the backup** (decided 1 Dec). Pull and push `origin`, GitHub (`ArcadiaFrame/UTP`):
  it is reachable anywhere and suits a public fan homage. Arcadia's Gitea (`http://192.168.1.111:3001/Ty/UTP`, home
  network) is a pull mirror of it: it copies GitHub on a timer, so every push is backed up there by itself
  ("Synchronize now" in its settings for a fresh copy). Never push to the mirror: on the Surface the `gitea` remote
  is fetch-only. Nothing private reaches either: libraries, sync files and canon-language folders stay out of git.
- **One writer at a time.** Pull before starting; push before another session or the desktop app starts work.
  Two writers editing `vulcan-conlang/lexicon/derivations.csv` or `meanings.csv` at once will conflict.
  Long parallel work goes on its own branch.
- **Claude Code sessions** (Arcadia's Surface) build, commit and push. **The Surface Pro 5** runs UTP offline as the
  test machine and takes each push with File > Update from GitHub. Words grown in the app (expand, review, apply)
  stay local until Arcadia commits and pushes them.
- **The claude.ai project** plans, reviews and writes the prompts. It does not push, except for material only it
  can read (as with `sources/`).
- **Vulcan build order:** `derivation.py > lexicon.py build > export.py > build_lab.py > build_course.py`.
  Every batch: 0 errors, no earlier form or id changed, `python3 utp/tests/test_vulcan_pack.py` passes, and
  every course and phrasebook sentence comes back understood by the Lab glosser. One commit per batch; update
  `lexicon/changelog.md`, `lexicon/check_report.md` and the status lines in both READMEs.
- **Arcadia's preferences:** large batches pushed together, few new files. English is never the basis of a word:
  build from roots by derivation, cross-checked against Latin and Japanese, and flag calques. Story material from
  his fiction (characters, plot) stays out of this public repository; anthropology, physiology and andrology
  are fine.

## Decisions made in the claude.ai project

**Tales** (`docs/tales.md`). A tale opens with one *k'en* (*Ok'ut-pon ... k'en*, "long ago, it is told") that
covers the whole telling. It does not soften events (VOY "Innocence": Vulcan parents never shield children from the
truth), and it closes with *Took'wul nawak. Wakli tu liyan?*, "The tale ends. What do you conclude?" The listener
answers with *aukh*; the teller never states the lesson. Known tales shrink into sayings.

**Falor's Journey.** Canon (VOY "Innocence"): a tale of enlightenment in 348 verses that Tuvok sings to frightened
children. The few lines sung on screen were written by Lisa Klink, unrhymed on purpose. Do not reproduce or
translate her lyrics. Use only the canon facts: the clouded shores of Raal, the barren Fire Plains, the sage
T'Para, the silent monks of Kir, and the moral that knowledge shared is worth more than knowledge gained. The
verses now in `docs_src/tales.md` miss these and must be rewritten around them, in original wording.

**Verse and rhetoric** (a planned `docs_src/poetics.md`). Three forms, each in its place in history:
- *Epic song* (Tribal and Classical), oral-formulaic like Homer: numbered verses, a refrain, fixed epithets,
  catalogues of places, ring composition, sung a few verses a night. Falor's Journey is the model.
- *Compressed verse* (Surakian), like haiku: short, one image and a turn. The evidential or *kon* closes the verse
  the way a cutting word does in haiku.
- *Oratory* (Unified and Standard, Council and Academy), the Roman order of a speech: opening, statement of facts,
  proof, rebuttal, conclusion, each move marked by its evidential; Cicero's tricolon.
Give each form a syllable count. The ritual count by sevens may set the sacred forms.

**Open language items**
- *pok'*: the dictionary's IPA drops the final glottal stop (/pok/ for /pokʔ/).
- *t'sai-vel*: add it as the Classical, esoteric, almost mythological term for a liminal, hyper-sensory state like
  Buddhist enlightenment, with time felt slowly; its standing is like *t'hy'la*. Also add a general built term
  for the same state.
- The Classical sweet-rite forms in `sources/public/vulcanoid-species-bible.md` §14a: proposed only. **Do not add
  them without Arcadia's approval.**
- The Literary level still needs its units on Surak's Teachings; the Academy level needs planning.
- Arcadia learns by reading the spelling and working out the sound. **Audio was started on 1 Dec at his request:**
  speaker buttons in Labs and courses, "Say it" on selected text, all through Kokoro from each language's IPA
  reading (`/api/say`, `utp/app/ui/speak.js`). Stress is still the first-syllable placeholder in `pack.json`.

## Next work, in order

1. **Server mode** (prompt below): done and merged. Left: the first `docker compose up -d --build` on the server
   machine (`docs/SERVER.md`).
2. **One standard protocol for every language** (decided 1 Dec; Arcadia: "all of these, in order"). Every language,
   Vulcan included, follows the same steps, files and checks, and nothing leaves the user in the dark:
   1. *Live progress and a safety net* (**done 1 Dec**; METHOD.md "How every action runs"): every model and build
      action streams what it is doing; snapshots in `$UTP_HOME/snapshots/`; Undo in History; apply and
      sounds_accept roll back by themselves when the checks get worse. Code: server.py `_logged`, `_job`,
      `_guard`, `undo`; `utp/core/snapshots.py`; `structured.ask(log=)`.
   2. *Check-in and audit* (**done 1 Dec**; METHOD.md "Check in"): the Lab's Status tab and `utp.py status`; checks
      by sound in `utp/core/quality.py`; pairs in `<language>/relations.csv`. First readings: Vulcan 0 homophones,
      0 duplicate meanings, 179 confusable pairs; Andorian 0 homophones, 1 duplicate meaning (make dry), 1,080
      confusable pairs (e.g. aam "eleven" / aat "hundred", aak "behind" / iik "in front of"), next step: decide the
      5 open design questions. Also fixed: the Workshop read Vulcan's sound laws from the wrong folder.
   3. *The same set-up as Vulcan for every language* (**done 1 Dec**; METHOD.md "The same set-up"): standard roles in
      `utp/core/layout.py` (`utp.py layout`), checked by Status's Make step; the Etymology Lab
      (`utp/app/etymology.template.html`, `learn.build_etymology`) for every language, rebuilt with the others and
      when stale; Etymology beside each language in the app. The page runs the same sound laws as the build (Vulcan's
      6 test cases pass in both). Fixed in passing: tabs named by language and page.
   4. *Canon-language intake* (**done 1 Dec**; METHOD.md "Taking in a canon language"; `utp/core/intake.py`,
      `utp/tests/test_intake.py` on an invented language, Zharvek): canon mode for new languages (starts empty,
      case-significant, private `.gitignore`); word-list import cited to the library or doubtful; the sound inventory
      from the attested words, confirmed into the proto-language; adoption exactly as attested; Status's canon route
      with everyday-meaning coverage and gaps. **Klingon** is next, by Arcadia from sources he owns: no Klingon
      material is in the repository, and the language's folder stays private unless he decides otherwise.
   Keep it light for people and models: small batches, only the entries a prompt needs, one decision at a time.
3. **Vocabulary to 12,000** (prompt below), about 20 batches of about 400 entries.

### Vocabulary prompt

```
Work only in vulcan-conlang/ unless a step says otherwise. Follow HANDOFF.md.
1. Coverage audit. Write tools/coverage.py to match lexicon.csv against
   utp/concepts/concepts.csv. Write analysis/coverage.md listing the gaps by field
   and tier. Mark each Earth-only meaning (kangaroo, coconut) to replace with a
   Vulcan equivalent or to skip. A rough match on 1 Dec found about 250 of 323
   tier-1 meanings covered, 520 of 1,219 tier-2 and 430 of 2,558 tier-3.
2. The open language items in HANDOFF.md: fix pok', add t'sai-vel and its general
   term, rewrite the Falor's Journey verses around the canon anchors, write
   docs_src/poetics.md.
3. Batches 27 onward, about 400 entries each, in coverage order. Finish tier 1
   first. Then: Vulcan animals and plants; the body; kinship; house and food;
   clothing; the physical world; actions and tools; perception; emotions and
   values; law; religion. Then tier 3 and the template words (agent, place,
   instrument...). Use sources/public/ for anatomy, medicine, touch and culture.
   Use roots only where the coverage report shows no older word to build from.
   Add course units every second batch. Stop at 12,000 entries and report.
```

### Server mode prompt

```
Add a self-hosted server mode for Docker. The standalone app (.exe, macOS, Linux
launchers, Electron) must behave exactly as now: no accounts, the one user is admin,
127.0.0.1 only. Server mode turns on only with UTP_MODE=server. Use only the Python
standard library (sqlite3, hashlib.scrypt, secrets, hmac). utp/tests/test_vulcan_pack.py
and test_app.py must still pass.
1. Accounts. Users in SQLite at $UTP_HOME/users.db: username plus a password or a PIN
   of at least 4 digits (an admin can raise the minimum). Secrets hashed with scrypt.
   Lock the account and IP for 15 minutes after 5 failed logins. Sessions are random
   tokens in HttpOnly, SameSite=Strict cookies, with a CSRF token on every POST. On
   first run with no users, a setup page creates the first admin. Public sign-up is
   off by default; admins can turn it on, with approval.
2. Roles. user: read languages and docs; use Labs, courses, tutor and chat; own course
   progress and chat history. linguist: everything a user can do, plus create
   languages, expand and apply, sentences, sources, the workshop (design, attested
   words, sound laws) and rebuild. admin: everything, plus users and roles, model
   connections and keys, Kokoro, SearXNG, folders and server settings. Enforce every
   role on the server, per /api route; the UI only hides controls.
3. Hardening in server mode. /api/run, /api/shortcut and /api/paths/check are admin
   only, or disabled. /api/file reads and writes stay inside the languages and
   workspace folders, and writes need linguist. API keys never reach a page. Replace
   the localhost Host check with an allowed-hosts list (UTP_ALLOWED_HOSTS) and bind to
   UTP_HOST. One lock serializes apply and rebuild.
4. Per-user data: course progress, chat history and appearance live per user. Labs and
   courses read and write progress through the server, not only localStorage.
5. Docker: a Dockerfile (python slim, plus git); docker-compose.yml with volumes for
   /data ($UTP_HOME) and the repository checkout, env UTP_MODE=server, UTP_HOST=0.0.0.0
   and UTP_ALLOWED_HOSTS, a healthcheck on /api/health, and only the one port the
   reverse proxy uses. Write docs/SERVER.md: behind a reverse proxy, a Cloudflare Access
   policy in front if it is reachable from the internet, backups of /data, and reaching
   a model server by its LAN address from inside the container.
6. utp/tests/test_server_mode.py: login, lockout and logout; each role against each
   route; CSRF; the standalone mode unchanged. Commit in steps and push.
```

## Model connections (decided 1 Dec)

- Nothing small enough to run a model on the Surface Pro 5. It reaches Arcadia's home model server over the home
  network, or over his router's VPN when away. The Ollama URL takes the form `http://<server>:11434/v1`, with
  Ollama started with `OLLAMA_HOST=0.0.0.0` on the server.
- **Never expose a raw Ollama endpoint to the internet:** it has no authentication. If remote access is ever
  needed without the VPN, put an authenticating layer in front, or use a chat platform's key-checked
  OpenAI-compatible API.
- Roles: a strong hosted model for **build** (dictionary quality), a local model for **chat**.
- First real connection (1 Dec): Ollama at `192.168.1.143`, `qwen3.8:27b-mlx`. Ollama's MLX engine refuses structured
  output (501), so `utp/core/structured.py` asks in plain text with the schema in the prompt, checks the JSON and asks
  again with the problems; Write sentences sends rejected frames back once with their reasons (1 of 4 Vulcan
  sentences passed before, 3 of 4 after; about 3.5 minutes on that model).
