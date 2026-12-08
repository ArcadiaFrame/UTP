# Running the UTP offline

Everything runs on your own machines. The engine needs Python 3.8 or newer and nothing else. A local model server and a local Kokoro server are optional.

## 1. The engine

Clone the repository and run from its top folder (the one holding `utp/` and `vulcan-conlang/`):

```
python3 utp/tests/test_vulcan_pack.py      # should end ALL PASS
python3 utp/utp.py build sample            # 9,584 entries in about a second
```

The repository carries the Vulcan files the UTP reads: rules, sound-change and spelling tools, the dictionary, and the dictionary and grammar docs. The full Vulcan toolkit (export, Lab, course) is in `vulcan-conlang/tools/`.

## 2. A model (optional): local, or hosted

Save as many model connections as you like, and give each a job:

- **chat**: the app's chat, the Lab's tutor and `tutor.py`
- **build**: `expand`, `sentences`, `topics`, `propose` and `curate`

They can be the same connection or different ones, for example a small local model to chat and Claude to build.
Manage them in the app under **Settings** (add, edit, test, delete, "Use for chat", "Use for building"), or here:

```
python3 utp/utp.py config                                                                           # list them
python3 utp/utp.py config --name "Ollama here" --provider ollama --url http://localhost:11434/v1 --model qwen3.5:9b
python3 utp/utp.py config --name "LM Studio" --provider openai --url http://localhost:1234/v1 --model <name> --role build
python3 utp/utp.py config --name OpenAI --provider openai --url https://api.openai.com/v1 --model <name> --key sk-...
python3 utp/utp.py config --name Claude --provider anthropic --model claude-sonnet-5-5 --key sk-ant-... --role both
python3 utp/utp.py models --role build                                                              # what the build server offers
```

`--role chat|build|both` says which job the connection takes (default: chat). A server on this machine or your home
network (LM Studio, llama.cpp, vLLM, Open WebUI) needs no key; Anthropic and OpenAI do.

Settings live in `~/.utp/config.json` (or `$UTP_HOME/config.json`), readable only by you. The same file holds
the Kokoro address (`--kokoro`), where new languages go (`--languages`), extra folders for the app's file list
(`--workspace ~/Writing`) and startup choices. Environment variables override it:
`UTP_LLM_PROVIDER`, `UTP_LLM_URL`, `UTP_LLM_MODEL`, `UTP_LLM_KEY` (or `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`),
`UTP_KOKORO_URL`, `UTP_LANGUAGES`; the Settings page warns when one is set.
With Ollama or LM Studio on your own machine, nothing leaves it.

**Open WebUI:** follow "Setting up a chat app" in `LLM-INSTRUCTIONS.md`. Load the dictionary files as a knowledge collection and use the "Translator and writer" section as the system prompt.

## The app

Double-click `Start UTP.command` (macOS), `Start UTP.bat` (Windows) or `start-utp.sh` (Linux), or a language
folder's `Open <Language>` file. Or from a terminal:

```
python3 utp/utp.py app                 # in your browser, at http://127.0.0.1:8765
python3 languages/<name>/open.py       # the same, opened on one language (vulcan-conlang/open.py for Vulcan)
cd desktop && npm install && npm start # in its own window (Electron)
python3 utp/utp.py shortcut            # desktop and menu shortcuts for this computer
```

It runs on this machine only (127.0.0.1) and needs no internet unless you pick a hosted model.

## The workshop: sources, attested words, design, sound laws

All offline: the library is SQLite (part of Python), and the model can be local.

```
python3 utp/utp.py sources <language> add notes.md scripts/*.srt book.epub --tier canon
python3 utp/utp.py sources <language> search "ice"
python3 utp/utp.py audit <language>                  # attested words, each checked against its passage
python3 utp/utp.py design <language>                 # draft and answer the design questions
python3 utp/utp.py sounds <language>                 # proposed laws, run on the attested words; then --accept
```

With your SearXNG set (`utp.py config --searxng http://localhost:8080`, or Settings > Web search; its `settings.yml`
needs `search: formats: [html, json]`), `utp.py sources <language> web "query"` searches and
`utp.py sources <language> url <address> --tier canon` fetches a page into the private library. Sites that refuse
programs can be saved from your browser and dropped in as files.

PDFs need `pip install pypdf` (or the `pdftotext` program); everything else (text, Markdown, HTML, subtitles, Word,
EPUB) is read with Python alone. For search by meaning as well as by words, pull an embedding model
(`ollama pull nomic-embed-text`), name it in Settings > Sources, then run `utp.py sources <language> embed`.

## 3. Kokoro speech (optional)

Run Kokoro-FastAPI in Docker on any machine with a GPU to spare, or on CPU (or let `utp.py setup kokoro` do it,
with or without Docker: see "Local services" below):

```
docker run -p 8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu:latest      # or kokoro-fastapi-gpu:latest
export UTP_KOKORO_URL=http://<that machine>:8880
python3 utp/utp.py say vulcan "Dif-tor heh smusma" --out greeting.wav
```

The UTP sends Vulcan to Kokoro's phoneme endpoint (`/dev/generate_from_phonemes`), not as text, so Kokoro speaks the IPA rather than guessing from English spelling. Human languages go through `/v1/audio/speech` with a voice for the language: English, British English, Spanish, French, Hindi, Italian, Japanese, Portuguese and Mandarin.

What to expect:
- Kokoro has no ɬ and no ejective stops. The Vulcan pack says ɬ as ʃl and an ejective as a stop plus a glottal stop; change `speech` → `map` in `packs/vulcan/pack.json` to taste.
- Stress is still an open design question. First-syllable stress is a placeholder.
- The voice is `bm_george` by default. Try `am_onyx`, `bm_lewis` or a voice blend.

## 3b. Listening: faster-whisper (optional)

Kokoro speaks; Whisper listens. With both, the app's chat becomes a spoken lesson: the tutor's line has a 🔊
button (Kokoro reads it in the language's own sounds), and **🎙 Say it back** records you, writes down what you
said, and scores it against the line ("Close: 71% like *wan makha ekas* · *makha* heard as 'mocha'"). The 🎙
button beside Send works in every mode: speak English to the translator, or speak the language to the assistant.

Whisper knows about a hundred human languages, not constructed ones, so it writes Vulcan as English letters that
sound alike ("Wan mocha eh kas"). The UTP then matches each word to the dictionary by its sound (*wan* child,
*makha* drink, *ekas* water) and, when that is most of what was said, puts the dictionary's spelling in the
message box. It also says which human language it heard, and can put another language into English.

Speaking freely (no line to say back) is harder, and is done in two steps. Whisper first checks whether it is
sure of a human language: Spanish comes out 99% Spanish and is written as Spanish. Vulcan never does: it comes
out 71% German, 35% Welsh or 38% Arabic. Anything Whisper isn't sure of is heard in English letters, with Whisper
told to listen for the Vulcan words in the reply being answered. Measured on the Surface (Kokoro speaking, base
model), the mean likeness of what was heard to what was said:

| What Whisper was told | Likeness |
|---|---|
| nothing | 0.68 ("The Tunk Bay" for *tonk'peh*) |
| the reply's words, plus twelve sample words | 0.84 (*tonk'peh* and *wan makha ekas* exactly) |

Words outside the reply are still often missed, and a word that only roughly matches is shown with a "?". Each
recording takes 2–3.5 s.

```
python3 utp/utp.py setup whisper                                  # faster-whisper for this Python, and the base model
python3 utp/utp.py listen --language vulcan --expect "wan makha ekas"   # Kokoro says it, Whisper hears it, scored
python3 utp/utp.py listen recording.m4a --language vulcan               # what a recording says
```

- **Here:** faster-whisper on the CPU (int8, one thread per physical core). The model loads on the first
  recording, only when there is memory for it, and leaves memory after two idle minutes. `base` (145 MB to
  download, about 0.4 GB while listening) suits an 8 GB laptop; `small` suits 16 GB.
- **Elsewhere:** Settings → Speech → Listening takes the address of any OpenAI-compatible transcription server
  (`/v1/audio/transcriptions`), and the UTP server image has faster-whisper inside (docs/SERVER.md), so phones
  and tablets that use the server at home can speak to it too.
- **The microphone** works in the desktop window and in a browser on this computer. Another device's browser
  allows it only over https, which the server's reverse proxy gives.

## Local services: set up Kokoro and a small model here

`utp.py setup` (or **Settings → Local services** in the app) puts the optional programs on this computer for you.
Each one says what it downloads and where it goes before anything starts, and `--dry` shows only that.

```
python3 utp/utp.py setup                                  # this computer's memory, Docker, what runs, the model that fits
python3 utp/utp.py setup kokoro                           # Kokoro-FastAPI on the CPU: Docker if it runs, else its own folder
python3 utp/utp.py setup kokoro --native                  # without Docker: git, uv, then ~/.utp/services/kokoro-fastapi
python3 utp/utp.py setup whisper                          # listening: faster-whisper and its model (base for 8 GB)
python3 utp/utp.py setup ollama --model qwen3:1.7b        # pull a model into Ollama and add it as the chat connection
python3 utp/utp.py setup ollama --install                 # install Ollama itself first (winget on Windows, Homebrew on macOS)
python3 utp/utp.py setup webui                            # Open WebUI on http://localhost:3000, using Ollama and Kokoro (Docker)
python3 utp/utp.py setup watchtower                       # updates those containers once a day (Docker)
python3 utp/utp.py start kokoro                           # start Kokoro set up without Docker (after a restart)
```

- **Kokoro** runs on the CPU in about 1.4 GB of memory, so it suits a laptop such as a Surface Pro 5. Set up
  without Docker, it gets a **Start Kokoro** launcher in `~/.utp/services` (the same as `utp.py start kokoro`):
  it starts the server straight from its installed environment, below normal priority, on this computer only
  (127.0.0.1), with no package install or download, so it starts offline too; and not at all when less than
  1.9 GB is free, saying what to close instead. The speech address in Settings is `http://localhost:8880` either
  way. Measured on the Surface: answering about 90 seconds after starting, then 4 to 5 seconds a line, the
  desktop never more than 5 ms late. Kokoro and the local model together need about 3.6 GB free: with the
  Claude app open they do not both fit, and the model is refused rather than freezing the computer.
- **A local model** wants memory. The setup suggests one by what this computer has: `qwen3:1.7b` under 7 GB,
  `qwen3:4b-instruct` for 8 GB (a Surface Pro 5), `qwen3:8b` for 16 GB, `qwen3:14b` from 32 GB. These are
  multilingual and good enough for the chat and the tutor, because the UTP gives the model the dictionary entries
  for each question (the "dictionary-first" chat): the model writes the sentence, the dictionary supplies the
  words. Growing languages (`expand`, `sentences`) is better done with a larger model or a hosted one: keep a
  second connection for **build**.
- **Small model** (a tick box on each connection in Settings; the setup ticks it on computers under 16 GB): the
  chat and tutor send it short prompts (the grammar card and the matching words only, no design notes) and ask
  Ollama to skip the model's thinking step. Plain `qwen3:4b` thinks whatever it is told, so on a laptop use
  `qwen3:4b-instruct` or `qwen3:1.7b`. Measured on a Surface Pro 5 (i7-7660U, 8 GB, with other apps open):
  `qwen3:1.7b` answers a Vulcan tutor or translation question through the app in about 25 seconds; `qwen3:4b`
  had not finished after 8 minutes. The first question after starting also waits while the model loads.
- **It will not freeze the computer.** Ollama decides what a model may use from all of memory, not what is free, and
  runs it on every processor thread: on the Surface that locked Windows up twice. So before each request to a model
  on this computer the UTP checks there is room to load it (its size, its working memory and 0.5 GB for Windows)
  and otherwise says how much is free and what to close; it puts Ollama below normal priority, lets one local
  request run at a time, and watches memory every second while the model answers: below 0.3 GB it stops the
  model at once and says why (`utp/core/guard.py`). Tested on the Surface with the Claude app open (2.75 GB
  free): eight tutor and translator questions in 11 to 13 seconds each (38 for the first, which loads the
  model), the desktop never more than 220 ms late and mostly under 15 ms, at least 1 GB left free throughout. On a computer under 16 GB the setup also makes an edge copy of the
  model (`utp-edge-qwen3-1.7b`: one thread per physical core, a 2048-token context, no extra download), sets
  Ollama to unload after 2 minutes and keep one model at a time, and starts Kokoro below normal priority with its
  threads capped the same way.
- **Every answer is checked against the dictionary.** A small model often writes a word that does not exist,
  leaves English in, joins two real words into a compound the dictionary lacks, gives a real word the wrong
  meaning ("ekh (walk)": *ekh* is "we"), picks a word that adds a meaning nobody asked for ("water pot" for
  "we", "star system" for "stars"), or drops a word it was asked to translate ("How do I say: ..." in any mode,
  every message in the translator; a dropped pronoun is not counted, since Vulcan drops them). Under each answer in the app's
  chat and in `tutor.py talk` the UTP reads the language lines (TARGET, Sentence, Translation, Line) and the
  "word (meaning)" pairs and lists what it finds, with the nearest real word, or "all N words are in the
  dictionary" (`check_reply` in `utp/core/llm.py`). It knows the endings and prefixes of the grammar card, so
  *wan-un* passes. It cannot judge the meaning of a whole phrase: "kener-mune t'ei" glossed as "see the star"
  passes word by word. It runs for every model, large ones too.
- **Open WebUI and Watchtower** need Docker. On a server, use the compose file's profiles instead
  (`docs/SERVER.md`, "Optional services").
- Nothing is sent anywhere: the model and the voice run on this computer.

## 4. Lessons

```
python3 utp/tutor.py drill vulcan --speak --n 20     # spaced repetition, oldest words first
python3 utp/tutor.py drill vulcan --reverse          # see the word, recall the meaning
python3 utp/tutor.py talk vulcan --speak             # conversation; every turn checked against the dictionary
python3 utp/tutor.py talk --language Japanese --speak
```

Progress is saved in `~/.utp/progress/`. Audio plays through `afplay` (macOS) or `aplay`/`paplay`/`ffplay` (Linux), and the last clip is always kept at `~/.utp/audio/last.wav`.
