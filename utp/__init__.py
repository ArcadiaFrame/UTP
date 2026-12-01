"""UTP: the conlang engine. See utp/README.md."""
import os as _os
import sys as _sys

# Windows: the languages are full of letters outside the old "ANSI" code page (ʃ, ˈ, ...). Print them as UTF-8
# even when the output is a pipe (the desktop window, a log file), and let every Python this one starts
# (the Vulcan tools, builds) do the same.
if _sys.platform == "win32":
    _os.environ.setdefault("PYTHONUTF8", "1")
    _os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    for _s in (_sys.stdout, _sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
