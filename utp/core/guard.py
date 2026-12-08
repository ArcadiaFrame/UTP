"""Keeps a local model from freezing a small computer.

On an 8 GB laptop (a Surface Pro 5) Ollama loaded qwen3:1.7b with 2.5 GB free, used all four processor threads at
normal priority, and Windows locked up while paging: twice the Surface had to be switched off. Ollama measures what
it may use against all of memory, not what is free, so the UTP checks before each request to a model on this
computer:

  room        the model is loaded already, or there is room for it (its size, its working memory and a margin for
              Windows); if not, the request is refused with what to do, rather than freezing the machine
  priority    Ollama's processes run below normal priority, so the screen, mouse and keyboard always come first
              (a runner started by a below-normal server inherits it)
  one at a time  local requests wait for each other instead of loading or running side by side
  watch       while it answers, memory is checked every second; below 0.3 GB the model is stopped at once and the
              chat says why (other programs can grow while a model works, which is how the second freeze came)

The edge model (setup.py) also caps threads at the physical cores and the context at 2048 tokens, and the Ollama
settings unload a model two minutes after its last use.
"""
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request

# Windows: run a console program (powershell, python, taskkill) with no window of its own. Without it, each one
# flashes a console window when the UTP runs from its shortcut (pythonw, which has no console to share).
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
MARGIN_GB = 0.5        # left for Windows and the apps already open, beyond what the model takes (Watch below
                       # stops the model if memory runs short while it answers)
WORK_GB = 0.35         # the model's working memory at 2048 tokens (context cache and scratch) on a 1 to 2B model
_ONE = threading.Lock()


def memory():
    """(available, total) memory in GB. Available counts what the system can hand out now (free and cache)."""
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ave", ctypes.c_ulonglong)]
            m = MS(); m.len = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.avail / 2 ** 30, m.total / 2 ** 30
        if sys.platform == "darwin":
            total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2 ** 30
            vm = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
            page = int(re.search(r"page size of (\d+)", vm).group(1))
            pages = sum(int(n) for k, n in re.findall(r"Pages (free|inactive|speculative):\s+(\d+)", vm))
            return pages * page / 2 ** 30, total
        info = dict(line.split(":", 1) for line in open("/proc/meminfo"))
        kb = lambda k: int(info[k].split()[0]) / 2 ** 20
        return kb("MemAvailable"), kb("MemTotal")
    except Exception:
        return None, None


_CORES = []


def physical_cores():
    """Physical processor cores (hyperthreads do little for a model, and leave the desktop room to breathe)."""
    if _CORES:
        return _CORES[0]
    _CORES.append(_physical_cores())
    return _CORES[0]


def _physical_cores():
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | "
                                  "Measure-Object NumberOfCores -Sum).Sum"], capture_output=True, text=True, timeout=20,
                                 **NO_WINDOW)
            return max(1, int(out.stdout.strip()))
        if sys.platform == "darwin":
            return max(1, int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True).stdout))
        cores = {line for line in open("/proc/cpuinfo") if line.startswith("core id")}
        return max(1, len(cores) or (os.cpu_count() or 2) // 2)
    except Exception:
        return max(1, (os.cpu_count() or 2) // 2)


def is_local(url):
    return (urllib.parse.urlparse(url or "").hostname or "").lower() in LOCAL_HOSTS


def _api(url, path):
    base = re.sub(r"/v1/?$", "", (url or "").rstrip("/"))
    with urllib.request.urlopen(base + path, timeout=5) as r:
        return json.loads(r.read())


def need_gb(url, model):
    """What loading model would take: its file size and working memory, or None when Ollama does not list it."""
    try:
        sizes = {m["name"]: m.get("size", 0) for m in _api(url, "/api/tags").get("models", [])}
    except Exception:
        return None
    size = sizes.get(model) or sizes.get(model + ":latest")
    return size / 1e9 + WORK_GB if size else None


def loaded(url, model):
    try:
        return any(m.get("name") in (model, model + ":latest") for m in _api(url, "/api/ps").get("models", []))
    except Exception:
        return False


OLLAMA_EXES = ("ollama.exe", "llama-server.exe", "ollama_llama_server.exe")


def _processes():
    """Windows: [(pid, parent pid, program name)] of every process."""
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    out, e = [], PE()
    e.dwSize = ctypes.sizeof(PE)
    try:
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append((e.th32ProcessID, e.th32ParentProcessID, e.szExeFile.lower()))
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def _with_process(pid, access, act):
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(access, False, pid)
    if not h:
        return False
    try:
        return bool(act(k, h))
    finally:
        k.CloseHandle(h)


def lower_priority(names=OLLAMA_EXES):
    """Windows: put Ollama's server and runners below normal priority (they stay fast when the computer is idle)."""
    if os.name != "nt":
        return 0
    return sum(_with_process(pid, 0x0200 | 0x1000, lambda k, h: k.SetPriorityClass(h, 0x4000))   # BELOW_NORMAL
               for pid, _, name in _processes() if name in names)


def stop_runner(url, model):
    """Stop the model now. Windows: end Ollama's runner, the child of its server that holds the model (the server
    stays, and starts a fresh runner for the next request); elsewhere ask Ollama to unload it."""
    if os.name == "nt":
        procs = _processes()
        servers = {pid for pid, _, name in procs if name == "ollama.exe"}
        runners = [pid for pid, parent, name in procs if parent in servers and name in OLLAMA_EXES]
        done = sum(_with_process(pid, 0x0001, lambda k, h: k.TerminateProcess(h, 1)) for pid in runners)
        threading.Thread(target=_unload, args=(url, model), daemon=True).start()   # and Ollama stops listing it
        return done
    return _unload(url, model)


def _unload(url, model):
    try:
        base = re.sub(r"/v1/?$", "", (url or "").rstrip("/"))
        req = urllib.request.Request(base + "/api/generate", json.dumps({"model": model, "keep_alive": 0}).encode(),
                                     {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
        return 1
    except Exception:
        return 0


FLOOR_GB = 0.3         # while a local model answers: below this much available memory it is stopped at once


class Watch:
    """While a local model answers, look at memory every second (at normal priority, so it still runs when the
    model is busy); if available memory falls below FLOOR_GB, stop the model before Windows starts to thrash."""

    def __init__(self, url, model, floor=FLOOR_GB, every=1.0):
        self.url, self.model, self.floor, self.every = url, model, floor, every
        self.tripped, self.low = None, None
        self._stop = threading.Event()

    def __enter__(self):
        threading.Thread(target=self._run, daemon=True, name="utp-memory-watch").start()
        return self

    def _run(self):
        while not self._stop.wait(self.every):
            avail = memory()[0]
            if avail is None:
                continue
            self.low = avail if self.low is None else min(self.low, avail)
            if avail < self.floor:
                self.tripped = avail
                stop_runner(self.url, self.model)
                return

    def __exit__(self, *a):
        self._stop.set()
        return False

    def message(self):
        return (f"Stopped the local model: memory fell to {self.tripped:.2f} GB while it answered, and going on could "
                f"freeze this computer. Close some programs and ask again, or use a connection on another machine.")


class NoRoom(Exception):
    pass


def check(url, model, provider="ollama"):
    """Before a request to a model on this computer: below-normal priority, and room to load it. Raises NoRoom."""
    if provider != "ollama" or not is_local(url):
        return
    try:
        lower_priority()
    except Exception:
        pass
    if loaded(url, model):
        return
    need, (avail, total) = need_gb(url, model), memory()
    if need is None or avail is None:
        return
    if avail < need + MARGIN_GB:
        raise NoRoom(f"Only {avail:.1f} GB of memory is free, and {model} needs about {need:.1f} GB plus room for "
                     f"Windows ({need + MARGIN_GB:.1f} GB in all). Loading it now could freeze this computer. Close "
                     f"some programs (games, chat apps, browser tabs) and ask again, or pick a connection on another "
                     f"machine for this chat.")


def one_at_a_time(url, provider="ollama", wait=600):
    """A lock for requests to a model on this computer (a context manager); other models get none."""
    if provider != "ollama" or not is_local(url):
        return _Nothing()
    return _Held(wait)


class _Nothing:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Held:
    def __init__(self, wait):
        self.wait = wait

    def __enter__(self):
        if not _ONE.acquire(timeout=self.wait):
            raise NoRoom("the local model is still busy with another request; try again in a moment")
        return self

    def __exit__(self, *a):
        _ONE.release()
        return False
