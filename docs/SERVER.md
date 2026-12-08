# UTP as a shared server

The UTP app normally runs on your own computer for one person: no accounts, listening on 127.0.0.1 only.
The `.exe`, the `Start UTP` files, the language `Open` files and the desktop window all work that way, and
nothing on this page changes them.

**Server mode** runs the same app for several people, in Docker, behind a reverse proxy. It turns on only with
`UTP_MODE=server`. It adds:

- **Accounts:** a username plus a password (8 characters or more) or a PIN (4 digits or more; an admin can raise
  the minimum). Secrets are hashed with scrypt. Five failed sign-ins lock both the account and the address for
  15 minutes.
- **Sessions:** random tokens in `HttpOnly`, `SameSite=Strict` cookies, lasting 14 days. Every request that
  changes something must carry the session's CSRF token, which the app adds by itself.
- **Roles,** checked by the server on every `/api` route. The page only hides what a role cannot use.

| Role | Can |
|---|---|
| **user** | read languages and docs; use Labs, courses, the tutor and chat; keeps their own course progress, conversations and appearance |
| **linguist** | everything a user can, plus create languages, grow them (expand, apply, sentences), the workshop (sources, attested words, design, sound laws), edit files and rebuild |
| **admin** | everything, plus people and roles, model connections and keys, speech, web search, folders, server settings and `utp.py` commands |

On a shared server, pages can reach only the language folders and the workspaces, never the engine or the
settings. A language's private sources library is for linguists only (`sources/public/` stays open to
everyone). Applying a batch or rebuilding happens one at a time. API keys never reach a page.

## Start it

On the server, in a checkout of this repository:

```
echo "UTP_ALLOWED_HOSTS=utp.example.org" > .env      # the name people will use (comma-separate several)
docker compose up -d --build
docker compose ps                                     # "healthy" after about 20 seconds
```

Point the reverse proxy at `127.0.0.1:8765` (below), open the site and **create the first admin.** The page
asks for this only while there are no accounts. Then add people in **Settings → People.** Sign-up is off
by default. If you turn it on (**Settings → This server**), new accounts wait until an admin approves them.

| Setting (`.env` or `docker-compose.yml`) | Default | What it does |
|---|---|---|
| `UTP_ALLOWED_HOSTS` | `localhost` | Host names the server answers to. Any other `Host` is refused, which stops DNS-rebinding attacks. `localhost` and `127.0.0.1` always work, for the healthcheck. |
| `UTP_COOKIE_SECURE` | `1` | The browser sends the session cookie over https only. Set `0` only for plain-http use on a home network. |
| `UTP_PUBLISH_PORT` | `8765` | The port on the host (`127.0.0.1` only) that the proxy connects to. |
| `UTP_UID`, `UTP_GID` | `1000` | Who the app runs as. This user must be able to write the checkout. |
| `UTP_TRUST_PROXY` | `1` in compose | Read the visitor's address from `CF-Connecting-IP` or `X-Forwarded-For`, for the lockout. Use it only when nothing but the proxy can reach the port. |
| `UTP_HOST`, `UTP_PORT` | `0.0.0.0`, `8765` | Where the app listens inside the container. |

What is kept where:

- `/data`, a Docker volume: `users.db` (accounts, sessions, progress, conversations) and `config.json`
  (model connections and their keys).
- `/repo`, your checkout: languages, dictionaries and batches. What linguists grow lands there, ready to
  commit and push. The one-writer rule in `HANDOFF.md` applies here too.

## Behind a reverse proxy

The container publishes one port, on `127.0.0.1` only, so the proxy is the only way in. With Caddy (which
also gets the certificate):

```
utp.example.org {
    reverse_proxy 127.0.0.1:8765 {
        flush_interval -1        # pass streamed answers (chat, builds) through as they come
    }
}
```

With nginx:

```
location / {
    proxy_pass http://127.0.0.1:8765;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;           # streamed answers
    proxy_read_timeout 600s;       # long model calls and rebuilds
    client_max_body_size 50m;      # sources uploads
}
```

If the proxy runs in Docker on the same network, remove `ports:` from `docker-compose.yml`, add
`expose: ["8765"]`, and point the proxy at `utp:8765`.

## Reachable from the internet: put Cloudflare Access in front

UTP's accounts are the second lock, not the only one. If the site can be reached from the internet, put an
identity check in front of it so strangers never reach the sign-in page:

1. Publish it through a **Cloudflare Tunnel** (`cloudflared`, pointing at `http://127.0.0.1:8765`), so no
   port is opened on your router.
2. In **Zero Trust → Access → Applications,** add a self-hosted application for `utp.example.org` with a
   policy such as *Allow: emails in {the people you invited}* (one-time PIN by email, or your identity
   provider). Keep the session duration short (for example 24 hours).
3. Keep `UTP_TRUST_PROXY=1`. Cloudflare sends the visitor's address in `CF-Connecting-IP`, so the lockout
   applies to the real visitor.

On a home network only (reached over your router's VPN when away), a plain reverse proxy is enough.

## Backups

Back up **`/data`** (accounts and keys) and **the checkout** (the languages).

```
# a consistent copy of the accounts database while the app runs
docker compose exec utp python -c "import sqlite3; sqlite3.connect('/data/users.db').backup(sqlite3.connect('/data/users-backup.db'))"
# then copy the whole volume off the machine
docker run --rm -v utp_utp-data:/data -v "$PWD":/out alpine tar czf /out/utp-data-$(date +%F).tgz -C /data .
```

The volume is named after the folder that holds `docker-compose.yml`; `docker volume ls` shows its name.
`config.json` holds API keys, so keep backups private. For the languages, commit and push the checkout:
`git status` shows what linguists changed.

## Speech (Kokoro)

`docker-compose.yml` also starts Kokoro-FastAPI (`ghcr.io/remsky/kokoro-fastapi-cpu`). UTP reaches it at
`http://kokoro:8880` on the Docker network; no port is published. Every role can use the speaker buttons and
"Say it". Each word is spoken from the language's own reading (IPA) and kept in `/data/audio-cache` (the last
500), so a word heard once plays again quickly. With Kokoro on another machine, set
`UTP_KOKORO_URL=http://192.168.1.20:8880` in `.env` and remove the `kokoro` service. With an NVIDIA GPU, use the
`kokoro-fastapi-gpu` image instead.

## Listening (speech to text)

The image includes faster-whisper, so everyone who uses the server can speak to it: the 🎙 button in the chat,
and the tutor's "Say it back", which scores how close they came to the words (a language of the UTP is matched
to its dictionary by sound, since Whisper knows only human languages). It runs inside the `utp` container on the
CPU; the model (`UTP_WHISPER_MODEL`, `small` by default: 470 MB, 0.8 GB of memory while in use) is downloaded
into the data volume on first use and leaves memory after two idle minutes. Browsers allow the microphone only
over https (or on localhost), which the reverse proxy gives. To leave it out: `UTP_WHISPER=0` in `.env`, then
`docker compose build`. To use a transcription server elsewhere: `UTP_WHISPER_URL` (any OpenAI-compatible
`/v1/audio/transcriptions`).

## Optional services

The compose file has three more services, each off until you name its profile:

| profile | service | what it is |
|---|---|---|
| `llm` | `ollama` | a local model for the chat and tutor; add it in Settings → Models as `http://ollama:11434/v1` |
| `webui` | `open-webui` | Open WebUI on `127.0.0.1:3000`, using Ollama and reading aloud through Kokoro |
| `autoupdate` | `watchtower` | pulls new images for `kokoro`, `ollama` and `open-webui` once a day |

```
docker compose --profile llm --profile webui up -d                # or COMPOSE_PROFILES=llm,webui,autoupdate in .env
docker compose exec ollama ollama pull qwen3:8b                   # 16 GB of memory; qwen3:4b-instruct for 8 GB, qwen3:14b for 32 GB
```

Open WebUI is published on this machine only; put it behind the reverse proxy (with its own accounts) to reach it
from elsewhere. The first account made there is its admin. To give it the dictionaries, follow "Setting up a chat
app" in `LLM-INSTRUCTIONS.md`. With Ollama elsewhere, set `OLLAMA_BASE_URL` in `.env` and leave `llm` off.

Watchtower updates only containers labelled `com.centurylinklabs.watchtower.enable=true`; UTP itself is built from
the checkout and updated with `git pull`. It mounts the Docker socket, which is root on the host, so leave
`autoupdate` off if that is not acceptable. The `containrrr/watchtower` image is no longer actively maintained;
a maintained fork that reads the same labels and settings can be put in its place.

On a single computer without the server, `utp.py setup` does the same for one person (`utp/OFFLINE.md`).

## Reaching a model server

The app talks to models from inside the container, so `localhost` there means the container itself, not your
model server. In **Settings → Models**, give the server's address on your network:

- Ollama on another machine: `http://192.168.1.20:11434/v1` (its LAN address). Start Ollama there with
  `OLLAMA_HOST=0.0.0.0` so it listens on the network.
- Ollama on the Docker host itself: `http://host.docker.internal:11434/v1`.
- Over a VPN: the address the VPN gives the model server.

**Never expose a raw Ollama port to the internet.** It has no authentication. Keep it on the home network
or VPN, or put an authenticating proxy in front of it.

## Running it

```
docker compose logs -f utp                                   # what it is doing
git pull && docker compose up -d --build                     # update
docker compose exec utp python utp/app/accounts.py list      # accounts and roles
docker compose exec utp python utp/app/accounts.py reset NAME          # a forgotten password (asks for the new one)
docker compose exec utp python utp/app/accounts.py reset NAME --role admin   # make someone admin again
docker compose exec utp python utp/app/accounts.py unlock    # lift every sign-in lockout
```

Without Docker, the same server mode runs from a checkout:
`UTP_MODE=server UTP_ALLOWED_HOSTS=utp.lan UTP_HOST=0.0.0.0 python3 utp/app/server.py`.

The tests for all of this are in `utp/tests/test_server_mode.py`.
