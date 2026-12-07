"""Optional local services, set up on this computer when you ask: nothing here runs by itself.

  kokoro      Kokoro-FastAPI: read-aloud for every language. Small (82M parameters) and runs on the CPU in about
              1 GB of memory, so it suits a tablet such as a Surface Pro. With Docker: one container. Without:
              its own Python environment (uv), in $UTP_HOME/services/kokoro-fastapi, started by a launcher.
  ollama      Ollama with a small multilingual model, for the chat and tutor. Optional: on 8 GB of memory a 2 to
              4 GB model runs on the CPU, slowly; the chat looks every word up in the dictionary first, so a small
              model translates far better here than it would alone.
  webui       Open WebUI, a chat app beside the UTP, wired to Ollama and to Kokoro for speech. Needs Docker.
  watchtower  keeps the Kokoro, Open WebUI and Ollama containers up to date. Needs Docker.

`utp.py setup` (status), `utp.py setup kokoro|ollama|webui|watchtower`, or Settings > Local services. Each step says
what it downloads and where it goes before it starts. On a shared server, docker-compose.yml runs these instead
(profiles llm, webui, autoupdate; docs/SERVER.md)."""
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request

from . import config as C

KOKORO_IMAGE = "ghcr.io/remsky/kokoro-fastapi-cpu:latest"
KOKORO_REPO = "https://github.com/remsky/Kokoro-FastAPI.git"
WEBUI_IMAGE = "ghcr.io/open-webui/open-webui:main"
WATCHTOWER_IMAGE = "containrrr/watchtower:latest"
OLLAMA_URL = "http://localhost:11434"
WEBUI_URL = "http://localhost:3000"
# small multilingual models by the memory they leave room for (Ollama library tags); --model picks any other
MODELS = [(0, "qwen3:1.7b", "about 1.4 GB; fast on a CPU, plain translation"),
          (7, "qwen3:4b-instruct", "about 2.5 GB; the best fit for 8 GB machines such as a Surface Pro 5 (no thinking "
                                   "step, so it answers sooner than qwen3:4b)"),
          (14, "qwen3:8b", "about 5 GB; for 16 GB of memory"),
          (30, "qwen3:14b", "about 9 GB; for 32 GB, or a GPU")]
SERVICES = ("kokoro", "ollama", "webui", "watchtower")


def services_dir():
    d = C.home() / "services"
    d.mkdir(parents=True, exist_ok=True)
    return d


def memory_gb():
    """Installed memory in GB, or None when the system will not say."""
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ave", ctypes.c_ulonglong)]
            m = MS(); m.len = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.total / 2 ** 30, 1)
        if sys.platform == "darwin":
            return round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2 ** 30, 1)
        with open("/proc/meminfo") as f:
            return round(int(f.readline().split()[1]) / 2 ** 20, 1)
    except Exception:
        return None


def recommend_model(mem=None):
    mem = memory_gb() if mem is None else mem
    pick = MODELS[1] if mem is None else [m for m in MODELS if mem >= m[0]][-1]
    return {"model": pick[1], "note": pick[2]}


def _get(url, timeout=2):
    url = url.replace("//localhost:", "//127.0.0.1:")    # Windows tries ::1 first and waits a second to be refused
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except Exception:
        return None, b""


_DOCKER = [0.0, False]


def docker_running():
    """Docker installed and its engine answering (remembered for 20 seconds: docker info is slow)."""
    import time
    if not shutil.which("docker"):
        return False
    if time.time() - _DOCKER[0] < 20:
        return _DOCKER[1]
    try:
        up = subprocess.run(["docker", "info"], capture_output=True, timeout=15).returncode == 0
    except Exception:
        up = False
    _DOCKER[:] = [time.time(), up]
    return up


def status():
    """What this computer has and what is running. Reads only; changes nothing."""
    from concurrent.futures import ThreadPoolExecutor
    kokoro = C.kokoro_url().rstrip("/")
    with ThreadPoolExecutor(4) as ex:                    # all at once: a service that is not there costs a second
        k, o, w, d = (ex.submit(_get, kokoro + "/v1/audio/voices"), ex.submit(_get, OLLAMA_URL + "/api/tags"),
                      ex.submit(_get, WEBUI_URL + "/health"), ex.submit(docker_running))
        (k_code, _), (o_code, tags), (w_code, _), docker = k.result(), o.result(), w.result(), d.result()
    try:
        models = [m["name"] for m in json.loads(tags or b"{}").get("models", [])]
    except ValueError:
        models = []
    mem = memory_gb()
    native = services_dir() / "kokoro-fastapi"
    return {
        "machine": {"system": platform.system(), "memory_gb": mem, "cpus": os.cpu_count()},
        "tools": {t: bool(shutil.which(t)) for t in ("git", "uv", "docker", "ollama", "winget", "brew")},
        "docker": docker,
        "kokoro": {"url": kokoro, "up": k_code == 200, "installed_here": native.exists()},
        "ollama": {"url": OLLAMA_URL, "up": o_code == 200, "installed": bool(ollama_exe()), "models": models},
        "webui": {"url": WEBUI_URL, "up": w_code == 200},
        "recommended_model": recommend_model(mem),
    }


def _run(cmd, log, cwd=None, check=True, env=None):
    """Run a command, passing each line of its output to log."""
    log("$ " + " ".join(cmd))
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env=env)
    for line in p.stdout:
        line = line.rstrip()
        if line:
            log(line)
    code = p.wait()
    if check and code:
        raise RuntimeError(f"{cmd[0]} stopped with code {code}")
    return code


def _detached(cmd, cwd, logfile, env=None):
    """Start a long-running server that outlives this program; its output goes to logfile."""
    out = open(logfile, "ab")
    if os.name != "nt":
        return subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                start_new_session=True)
    # Windows: no console window and its own process group (a detached console program loses its output), and out
    # of this program's job if allowed, so closing the app or the terminal does not stop the server
    no_window, group, breakaway = 0x08000000, 0x00000200, 0x01000000
    for flags in (no_window | group | breakaway, no_window | group):
        try:
            return subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                    env=env, creationflags=flags)
        except OSError:
            continue
    raise RuntimeError(f"could not start {cmd[0]}")


def _wait_up(url, log, seconds, what):
    import time
    t0 = time.time()
    while time.time() - t0 < seconds:
        if _get(url, timeout=3)[0] == 200:
            log(f"{what} is answering at {url}")
            return True
        time.sleep(5)
    return False


def _docker_container(name, image, args, log):
    """(Re)create one container, restarting with the computer, on this machine only."""
    if not docker_running():
        raise RuntimeError("Docker is not running here. Start Docker Desktop (or install it from docker.com), or use the "
                           "setup without Docker where there is one")
    _run(["docker", "rm", "-f", name], log, check=False)
    _run(["docker", "pull", image], log)
    _run(["docker", "run", "-d", "--name", name, "--restart", "unless-stopped",
          "--label", "com.centurylinklabs.watchtower.enable=true", *args, image], log)


# ---------- Kokoro ----------
def plan_kokoro(docker=None):
    use_docker = docker_running() if docker is None else docker
    if use_docker:
        return {"how": "docker", "downloads": f"the {KOKORO_IMAGE} image (about 1.5 GB)",
                "where": "a Docker container named utp-kokoro, on 127.0.0.1:8880"}
    return {"how": "native", "downloads": f"Kokoro-FastAPI ({KOKORO_REPO}), uv, then its Python packages and the "
            "Kokoro model on first start (about 1 to 1.5 GB in all)",
            "where": str(services_dir() / "kokoro-fastapi") + ", started by 'Start Kokoro' in " + str(services_dir())}


def setup_kokoro(log, docker=None):
    p = plan_kokoro(docker)
    log(f"Kokoro: downloads {p['downloads']}; goes to {p['where']}.")
    if p["how"] == "docker":
        _docker_container("utp-kokoro", KOKORO_IMAGE, ["-p", "127.0.0.1:8880:8880"], log)
    else:
        if not shutil.which("git"):
            raise RuntimeError("git is needed to fetch Kokoro-FastAPI (Windows: winget install Git.Git)")
        uv = shutil.which("uv")
        if not uv:
            _run([sys.executable, "-m", "pip", "install", "--user", "uv"], log)
            uv = shutil.which("uv") or _user_script("uv")
        if not uv:
            raise RuntimeError("uv was installed but is not on the PATH; open a new terminal and run this again")
        home = services_dir() / "kokoro-fastapi"
        if (home / ".git").exists():
            _run(["git", "-C", str(home), "pull", "--ff-only"], log, check=False)
        else:
            _run(["git", "clone", "--depth", "1", KOKORO_REPO, str(home)], log)
        script = home / ("start-cpu.ps1" if os.name == "nt" else "start-cpu.sh")
        if not script.exists():
            raise RuntimeError(f"Kokoro-FastAPI no longer has {script.name}; see its README in {home}")
        uv_dir = os.path.dirname(uv)
        env = {**os.environ, "PATH": os.pathsep.join([uv_dir, os.environ.get("PATH", "")]), "PYTHONUTF8": "1"}
        if not (home / ".venv").exists():                 # its start script installs into an environment, not makes one
            _run([uv, "venv", "--python", sys.executable], log, cwd=home, env=env)
        log("installing its packages (PyTorch for the CPU and the rest: a few hundred MB, once)")
        _run([uv, "pip", "install", "-e", ".[cpu]"], log, cwd=home, env=env)
        log("downloading the Kokoro model (about 330 MB, once)")
        _run([uv, "run", "--no-sync", "python", "docker/scripts/download_model.py", "--output", "api/src/models/v1_0"],
             log, cwd=home, env=env)
        start = (["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)] if os.name == "nt"
                 else ["bash", str(script)])
        _write_launcher("Start Kokoro", start, home, path=uv_dir)
        _detached(start, home, services_dir() / "kokoro.log", env)
        log(f"started; its output is in {services_dir() / 'kokoro.log'}")
    C.update({"speech": {"url": "http://localhost:8880"}})
    up = _wait_up("http://localhost:8880/v1/audio/voices", log, 90, "Kokoro")
    return {"service": "kokoro", "up": up, "url": "http://localhost:8880",
            "note": "" if up else "still starting: test it in Settings > Speech in a few minutes"}


def _user_script(name):
    """A script pip --user put outside the PATH (on Windows, the user Scripts folder)."""
    import sysconfig
    scheme = "nt_user" if os.name == "nt" else "osx_framework_user" if sys.platform == "darwin" else "posix_user"
    try:
        exe = os.path.join(sysconfig.get_path("scripts", scheme), name + (".exe" if os.name == "nt" else ""))
    except KeyError:
        return None
    return exe if os.path.exists(exe) else None


def _write_launcher(title, cmd, cwd, path=None):
    """A file to double-click that starts a service again (after a restart). path: a folder to put on its PATH."""
    d = services_dir()
    if os.name == "nt":
        pre = f'set "PATH={path};%PATH%"\r\n' if path else ""
        (d / f"{title}.bat").write_text(f'@echo off\r\n{pre}cd /d "{cwd}"\r\n' + subprocess.list2cmdline(cmd) + "\r\n",
                                        encoding="utf-8")
    else:
        f = d / f"{title}.sh"
        pre = f'PATH="{path}:$PATH"\nexport PATH\n' if path else ""
        f.write_text(f'#!/bin/sh\n{pre}cd "{cwd}"\nexec ' + " ".join(f'"{c}"' for c in cmd) + "\n", encoding="utf-8")
        f.chmod(0o755)


# ---------- Ollama ----------
def ollama_exe():
    """Ollama's program: on the PATH, or where its Windows installer puts it (a terminal opened before the install
    does not have it on its PATH yet)."""
    found = shutil.which("ollama")
    if found or os.name != "nt":
        return found
    exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return exe if os.path.exists(exe) else None


def plan_ollama(model=None, install=False):
    model = model or recommend_model()["model"]
    steps = []
    if not ollama_exe():
        if not install:
            return {"how": "missing", "model": model, "downloads": "", "where": "",
                    "note": "Ollama is not installed. Install it from https://ollama.com/download, or have it "
                            "installed too (--install, or 'Install Ollama itself too' in Settings; Windows: winget, "
                            "macOS: Homebrew)."}
        steps.append("Ollama (about 1 GB)")
    steps.append(f"the model {model}")
    return {"how": "native", "model": model, "downloads": " and ".join(steps),
            "where": "Ollama's own folder (~/.ollama/models)", "note": ""}


def setup_ollama(log, model=None, install=False):
    p = plan_ollama(model, install)
    if p["how"] == "missing":
        raise RuntimeError(p["note"])
    log(f"Ollama: downloads {p['downloads']}; goes to {p['where']}.")
    if not ollama_exe():
        if os.name == "nt" and shutil.which("winget"):
            _run(["winget", "install", "--id", "Ollama.Ollama", "-e", "--accept-source-agreements",
                  "--accept-package-agreements"], log)
        elif sys.platform == "darwin" and shutil.which("brew"):
            _run(["brew", "install", "ollama"], log)
        else:
            raise RuntimeError("install Ollama from https://ollama.com/download, then run this again")
    exe = ollama_exe()
    if _get(OLLAMA_URL + "/api/tags")[0] != 200:
        _detached([exe, "serve"], str(services_dir()), services_dir() / "ollama.log")
        if not _wait_up(OLLAMA_URL + "/api/tags", log, 60, "Ollama"):
            raise RuntimeError(f"Ollama did not start; see {services_dir() / 'ollama.log'}")
    _run([exe, "pull", p["model"]], log)
    light = (memory_gb() or 8) < 15                    # under 16 GB: short prompts and no thinking step
    cid = C.upsert_connection({"name": f"Ollama here: {p['model']}", "provider": "ollama", "url": OLLAMA_URL + "/v1",
                               "model": p["model"], "light": light}) if not _has_connection(p["model"]) else None
    if cid:
        C.update({"roles": {"chat": cid}})
        log(f"added the connection 'Ollama here: {p['model']}', used for the chat and tutor"
            + (" (marked as a small model: short prompts, no thinking step)" if light else ""))
    return {"service": "ollama", "up": True, "model": p["model"]}


def _has_connection(model):
    return any(c.get("provider") == "ollama" and c.get("url", "").startswith(OLLAMA_URL) and c.get("model") == model
               for c in C.load()["connections"])


# ---------- Open WebUI and Watchtower (Docker) ----------
def plan_webui():
    return {"how": "docker", "downloads": f"the {WEBUI_IMAGE} image (about 4 GB)",
            "where": "a Docker container named utp-open-webui, on http://localhost:3000, its data in the volume utp-open-webui"}


def setup_webui(log):
    log(f"Open WebUI: downloads {plan_webui()['downloads']}.")
    _docker_container("utp-open-webui", WEBUI_IMAGE, [
        "-p", "127.0.0.1:3000:8080", "--add-host", "host.docker.internal:host-gateway",
        "-v", "utp-open-webui:/app/backend/data",
        "-e", "OLLAMA_BASE_URL=http://host.docker.internal:11434",
        "-e", "AUDIO_TTS_ENGINE=openai", "-e", "AUDIO_TTS_OPENAI_API_BASE_URL=http://host.docker.internal:8880/v1",
        "-e", "AUDIO_TTS_OPENAI_API_KEY=not-needed", "-e", "AUDIO_TTS_MODEL=kokoro", "-e", "AUDIO_TTS_VOICE=af_heart"], log)
    up = _wait_up(WEBUI_URL + "/health", log, 120, "Open WebUI")
    log("Open it at http://localhost:3000; the first account made there is its admin. For the UTP's dictionaries "
        "there, follow 'Setting up a chat app' in LLM-INSTRUCTIONS.md.")
    return {"service": "webui", "up": up, "url": WEBUI_URL}


def plan_watchtower():
    return {"how": "docker", "downloads": f"the {WATCHTOWER_IMAGE} image (about 15 MB)",
            "where": "a Docker container named utp-watchtower; it updates only containers labelled for it (utp-kokoro, "
                     "utp-open-webui, Ollama in the compose file) once a day"}


def setup_watchtower(log):
    log(f"Watchtower: downloads {plan_watchtower()['downloads']}.")
    _docker_container("utp-watchtower", WATCHTOWER_IMAGE, [
        "-v", "/var/run/docker.sock:/var/run/docker.sock", "-e", "WATCHTOWER_LABEL_ENABLE=true",
        "-e", "WATCHTOWER_CLEANUP=true", "-e", "WATCHTOWER_POLL_INTERVAL=86400"], log)
    return {"service": "watchtower", "up": True}


NO_DOCKER = ("Docker is not running here. Install Docker Desktop (https://www.docker.com/products/docker-desktop/) "
             "and start it, or use the compose file on a server (docs/SERVER.md).")


def plan(service, **kw):
    p = {"kokoro": lambda: plan_kokoro(kw.get("docker")), "ollama": lambda: plan_ollama(kw.get("model"), kw.get("install")),
         "webui": plan_webui, "watchtower": plan_watchtower}[service]()
    if p["how"] == "docker" and not docker_running():
        p.update(how="missing", note=NO_DOCKER)
    return p


def run(service, log, **kw):
    if service not in SERVICES:
        raise ValueError(f"service must be one of {', '.join(SERVICES)}")
    if service == "kokoro":
        return setup_kokoro(log, kw.get("docker"))
    if service == "ollama":
        return setup_ollama(log, kw.get("model"), kw.get("install"))
    if not docker_running():
        raise RuntimeError(NO_DOCKER)
    return {"webui": setup_webui, "watchtower": setup_watchtower}[service](log)


def text(s):
    """The status as plain lines, for utp.py setup."""
    m, rec = s["machine"], s["recommended_model"]
    on = lambda b: "running" if b else "not running"
    lines = [f"This computer: {m['system']}, {m['memory_gb'] or '?'} GB of memory, {m['cpus']} processors; "
             f"Docker {'running' if s['docker'] else 'installed, not running' if s['tools']['docker'] else 'not installed'}",
             "",
             f"  kokoro      speech            {on(s['kokoro']['up'])} at {s['kokoro']['url']}",
             f"  ollama      local model       {on(s['ollama']['up'])}"
             + (f"; models: {', '.join(s['ollama']['models'])}" if s['ollama']['models'] else "")
             + ("" if s['ollama']['installed'] else " (not installed)"),
             f"  webui       Open WebUI        {on(s['webui']['up'])} at {s['webui']['url']}",
             "",
             f"For this computer's memory: {rec['model']} ({rec['note']}).",
             "Set one up: utp.py setup kokoro [--docker|--native] | ollama [--model M] [--install] | webui | watchtower"]
    return "\n".join(lines)
