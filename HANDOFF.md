# Handoff for working sessions

Read this first in any Claude Code session on this repository. Much of the Vulcan work was planned in a separate
claude.ai project that Claude Code cannot open, so this page carries what was decided there. **Update it at the end
of every session:** state, decisions, open items. Keep it to one page's worth of each.

## State (2 Dec 2026, tag `checkpoint-2026-12-02`)

- **Vulcan:** 5,224 dictionary entries after batch 30 and the plural change (8 Dec), 0 errors, 68 accepted warnings. Coverage: tier 1 322 of 323,
  tier 2 1,150 of 1,219 (closed: the other 69 are Earth-only), tier 3 1,720 of 2,558 with 382 to add
  (`vulcan-conlang/analysis/coverage.md`). Roots *feira* "boat" and
  *soomus* "sound" approved by Arcadia on 2 Dec. This repository is the only current copy. The claude.ai project's
  `vulcan-conlang/` folder stopped at batch 23 and must never be copied back over these files.
- **Course:** 31 units: Foundations, Conversation (with "Keeping the herd" and "At the market" from batches 27 to
  29) and the first Literary and Ceremonial units (tales). Academy is not started. `docs_src/poetics.md` written.
- **Sources:** `vulcan-conlang/sources/public/` holds the reference pages (species bible, history and culture, the
  canon telepathy catalogue, the 18 Nov decisions). `utp.py expand vulcan` cites them.
- **Andorian:** 9,584 words; 7 of 12 design questions decided; none of its 54 attested words has a proto-form yet;
  the course has no sentences.
- **App look (6 Dec):** the Terminal theme takes LCARS colours from Arcadia's LCARS kit 0.4 (Cerritos, Titan, TNG,
  Voyager, Utopia, TOS, or a Custom mix over one of them), an LCARS control shape (pills, elbow frames) and LCARS
  glass and glow: `utp/app/ui/lcars.css`, `paint.js`, Settings > Appearance. Only the colours and the OFL fonts
  (Antonio, Oswald) are in the repository; the kit and its meWho artwork stay private (`.gitignore`). The Files panel
  shows only the language folders.
- **Local services (6 Dec):** `utp.py setup` and Settings > Local services set up Kokoro (Docker or its own
  folder), Ollama with a model fitted to the memory, Open WebUI and Watchtower (`utp/core/setup.py`); the
  compose file has the same as profiles `llm`, `webui`, `autoupdate`. Nothing is installed until asked.
  On the Surface (7 Dec): Kokoro runs from `~/.utp/services` (Start Kokoro after a restart: no reinstall, a memory check first,
  1.4 GB; not enough room beside the local model with the Claude app open); Ollama has
  qwen3:1.7b only (the chat connection, about 25 s an answer; qwen3:4b was removed: it always thinks). Connections
  marked "Small model" get short prompts and no thinking step. Build stays on the 27B model at 192.168.1.143.
  The local model froze the Surface twice (7 Dec: 4 threads, 4096 context, 2.5 GB free with Steam, Discord and
  the Claude app open). Now guarded (`utp/core/guard.py`): refused unless there is room, below normal priority,
  one request at a time, and stopped mid-answer if memory falls below 0.3 GB; the chat uses
  `utp-edge-qwen3-1.7b` (2 threads, 2048 context). It needs about 2.2 GB available: quit Steam, Discord and
  the browser from the tray first. Live test (7 Dec): no freeze, 11 to 13 s an answer, 14 of 16 words real
  (but often the wrong word: "water pot" for child). So every answer now carries a dictionary check
  (unknown words, English left in, made-up compounds, wrong meanings, untranslated words).
  Listening (8 Dec): faster-whisper is wired in (`utp/core/hearing.py`: the chat's 🎙, the tutor's 🔊 and
  "Say it back", `utp.py listen`, `setup whisper`, and inside the server image). Whisper writes Vulcan as English
  letters; the UTP matches them to the dictionary by sound and scores them against the tutor's line.
  Free speech (8 Dec): the language is detected first, so Spanish stays Spanish; Vulcan is transcribed with a short
  hint of the reply's words and matched by sound (0.68 to 0.84 of words right on the test recordings, 2 to 3.5 s each).
  Plural decided (8 Dec): *-nsu* everywhere, reconstructed back from Romulan *Rihannsu* (the generated *-k'oo* is gone).
- **Model choice (8 to 9 Dec):** `utp/eval/bench.py` tests open models on 84 Vulcan items scored by the language's own tools; `docs/MODEL_EVAL.md` has the method, results and recommendation; `utp/eval/RESULTS.md` the scores. Control (Claude Opus 5.5, blind) 91.1. Best open model: gemma4:31b-mlx (84.3 thinking, 81.0 without in 11 min); qwen3.8 with thinking 80.0 and best at word batches. Embeddings: qwen3-embedding:4b. Biggest stack finding: models write spellings where keys are asked (`{kaun}` for `{new}`); `expand.validate` should map them back. Thinking calls must keep the model's own sampling (temperature 0 loops). Setup's chat `MODELS` list not changed yet (needs a Surface test and your go-ahead).
- **Windows:** runs on the Surface Pro 5 (UTF-8 fixes, UTP.exe from `desktop\Build UTP.bat`, File > Update from
  GitHub). Python 3.12 is installed per user there. The UTP's own commands start no console window
  (`guard.NO_WINDOW`, 8 Dec).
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
  their fiction (characters, plot) stays out of this public repository; anthropology, physiology and andrology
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
- Done 2 Dec: *pok'* IPA fixed (/pokʔ/); *t'sai-vel* added with its general built term; Falor's Journey rewritten
  around the canon anchors; `docs_src/poetics.md` written.
- Confusable pairs (8 Dec): the 55 shortest pairs reviewed and kept, in `vulcan-conlang/relations.csv` (after/before
  marked antonyms). **Five left for Arcadia:** *nu*/*pu*, *et*/*en*, *ke*/*te*, *ein*/*eiv*, *khe*/*eh*.
- The Classical sweet-rite forms in `sources/public/vulcanoid-species-bible.md` §14a: proposed only. **Do not add
  them without Arcadia's approval.**
- The Literary level still needs its units on Surak's Teachings; the Academy level needs planning.
- Arcadia learns by reading the spelling and working out the sound. **Audio was started on 1 Dec at their request:**
  speaker buttons in Labs and courses, "Say it" on selected text, all through Kokoro from each language's IPA
  reading (`/api/say`, `utp/app/ui/speak.js`). Stress is still the first-syllable placeholder in `pack.json`.

## Checkpoint and roadmaps (2 Dec 2026)

Each language's plan is in its `pack.json` as `"goal"` and `"roadmap"` (format in `utp/METHOD.md`, "Check in"), so
the app's Status tab and `utp.py status <language>` show the current tier, the next batch and the open choices.
**Mark a batch `done` in its pack.json in the same commit that lands it.** In short:

- **Vulcan** (goal 12,000; `utp/packs/vulcan/pack.json`). Batches of about 400, course units every second batch.
  - T1 Close the coverage list, to about 5,400: batch 30 (done 8 Dec, 267 entries: tier 2 closed; tier-3 space, time,
    colours, motion, physical world, function words), batch 31 (tier-3 numbers, kinship, body, animals, actions, modern world).
  - T2 Body, mind and society, to 7,000: 32 anatomy and medicine; 33 touch, mind and katra; 34 law and the High
    Council; 35 the Academy, learning and logic.
  - T3 Sciences and crafts, to 8,600: 36 physics and astronomy; 37 mathematics and computation; 38 desert life;
    39 crafts, trades and engineering.
  - T4 History, ritual and the branches, to 10,200: 40 Classical history and Surak; 41 religion and ritual (sweet-rite
    forms only with Arcadia's approval); 42 the Romulan branch; 43 space travel and the Federation.
  - T5 Regular derivations and register, to 12,000: 44 agent nouns; 45 place and instrument nouns; 46 quality and
    abstract nouns, adverbs; 47 Ceremonial register and last gaps, then stop and report.
  - **Open choice for Arcadia** (before batch 32): after the coverage list, *Sources and culture first* (T2 to T4,
    then T5; recommended) or *Regular derivations first* (T5 first: faster, risks filler).
- **Andorian** (goal 12,000, a placeholder; `languages/andorian/pack.json`).
  - T1 Finish the design: D1 writing, D2 registers, D3 numbers, D4 names, D5 metaphor and taboos (Workshop, Design).
  - T2 Explain the attested words: S1 to S3, proto-forms for the 54 attested words, 18 at a time.
  - T3 Polish: P1 the meaning listed twice (make dry); P2 to P4 the 1,080 confusable pairs, 360 at a time.
  - T4 Teach: C1 and C2 Foundations sentences, C3 Conversation scenes.
  - T5 Grow to the goal: W1 register words, W2 numbers, W3 names, W4 music and the antennae senses, W5 ice, cities,
    the bond of four, W6 the Aenar branch (about 400 each).
- **Klingon:** not in the repository. When Arcadia starts it from Arcadia's own sources, its private folder's `pack.json`
  gets the same `goal` and `roadmap`.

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
      with everyday-meaning coverage and gaps. **Klingon** is next, by Arcadia from sources they own: no Klingon
      material is in the repository, and the language's folder stays private unless they decide otherwise.
   Keep it light for people and models: small batches, only the entries a prompt needs, one decision at a time.
3. **Vocabulary to 12,000** (prompt below): batches 27 to 30 and the swearing batch done (5,225 entries); next is batch 31; the rest follows the Vulcan
   roadmap above.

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
   docs_src/poetics.md. (Done 2 Dec.)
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
  network, or over their router's VPN when away. The Ollama URL takes the form `http://<server>:11434/v1`, with
  Ollama started with `OLLAMA_HOST=0.0.0.0` on the server.
- **Never expose a raw Ollama endpoint to the internet:** it has no authentication. If remote access is ever
  needed without the VPN, put an authenticating layer in front, or use a chat platform's key-checked
  OpenAI-compatible API.
- Roles: a strong hosted model for **build** (dictionary quality), a local model for **chat**.
- First real connection (1 Dec): Ollama at `192.168.1.143`, `qwen3.8:27b-mlx`. Ollama's MLX engine refuses structured
  output (501), so `utp/core/structured.py` asks in plain text with the schema in the prompt, checks the JSON and asks
  again with the problems; Write sentences sends rejected frames back once with their reasons (1 of 4 Vulcan
  sentences passed before, 3 of 4 after; about 3.5 minutes on that model).
