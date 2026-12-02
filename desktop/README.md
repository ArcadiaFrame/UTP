# UTP desktop (Electron)

The UTP app in its own window. It starts the same local server the browser version uses
(`utp/app/server.py`, Python standard library only) and shows it; closing the window stops it.
Nothing leaves your machine unless you choose a hosted model (Anthropic or OpenAI) in **Settings**.

## Run from the repository

Needs Node.js 18+ and Python 3.8+.

```
cd desktop
npm install
npm start                                  # the whole app
npm start -- --language vulcan             # opened on one language
npm start -- --language vulcan --page lab  # straight to its Lab
npm start -- --settings                    # straight to Settings
```

Or double-click `Start UTP` in the repository (or a language's `Open <Language>` file): with Node.js installed
they open this window, running `npm install` the first time. **Settings → Startup** chooses the window or the
browser, and makes desktop and menu shortcuts.

No Electron? The same app runs in any browser: `python3 utp/utp.py app`, or `python3 languages/<name>/open.py`.

## Build an installer

```
npm run dist        # AppImage (Linux), .dmg (macOS) or installer (Windows) in desktop/dist/
```

The installer bundles the repository (engine, languages, Labs and courses, but never a language's private
sources library); it still uses the Python already on the computer. If Python is not on the PATH, give its
path in **Settings → Startup** (or set `UTP_PYTHON`).

### Windows: build, install, work in your checkout

Double-click **`desktop\Build UTP.bat`**. Or, from the repository in a terminal:

```
powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
```

Typing `.\desktop\build-windows.ps1` on its own fails with "running scripts is disabled on this system": Windows
blocks PowerShell scripts by default. Both ways above allow this one script for that run only, without changing
any setting on the computer. Options go after either: `"Build UTP.bat" -Pull -Test`.

It checks for Python and Node.js (`winget install Python.Python.3.12`, `winget install OpenJS.NodeJS.LTS`),
builds `desktop\dist\UTP-Setup-<version>.exe`, installs it for you (Start menu and desktop icon, no admin)
and sets `"desktop": {"repo": "<this checkout>"}` in `~/.utp/config.json`. The installed **UTP.exe** then:

- **works in your checkout**: new words, batches and languages land in the git folder, ready to commit and push;
- **runs its window code from the checkout** (`desktop/boot.js` loads the checkout's `desktop/main.js`), so pulling
  updates the app as well as the languages. Rebuild only when `desktop/package.json` changes (a new Electron);
- **updates from its server**: **File → Update from GitHub…** (or Gitea, whichever the checkout's `origin` is) pulls
  (fast-forward only, your uncommitted work is never overwritten) and offers to restart; at start it checks quietly
  and puts "N updates on GitHub" in the title.
  Offline, everything works and the check says nothing. **File → Repository status…** lists what you have changed.

Options: `-Pull` (git pull first), `-Test` (run the engine tests first), `-NoInstall` (just build; the app is also
in `desktop\dist\win-unpacked\UTP.exe`), `-Clean` (fresh `node_modules`). Without a checkout setting the installed
app uses the copy bundled inside it.

## Settings

**File → Settings…** (Ctrl+,) or **UTP → Settings…** (Cmd+, on macOS) opens the same Settings page as the
browser: model connections (add, edit, test, delete; one to chat, one to build), speech, folders, startup.
They are saved in `~/.utp/config.json` (or `$UTP_HOME/config.json`). From a terminal:

```
python3 utp/utp.py config                                          # show the connections
python3 utp/utp.py config --name "Ollama on my desktop" --provider ollama --url http://desktop.local:11434/v1 --model qwen3.5:9b
python3 utp/utp.py config --name Claude --provider anthropic --model claude-sonnet-5-5 --key sk-ant-... --role build
```
