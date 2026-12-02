/* UTP desktop shell: starts the UTP server (Python, standard library only) and shows it in a window.
   The window is the same app the browser shows; closing the window stops the server.
   File > Update from <server> pulls the repository from its origin (Gitea, GitHub…; fast-forward only) and
   restarts; at start it checks quietly
   whether updates are waiting, and says nothing when offline. */
const { app, BrowserWindow, shell, dialog, Menu, nativeTheme } = require("electron");
const { spawn, execFile } = require("child_process");
const path = require("path");
const fs = require("fs");
const os = require("os");

// Settings live in ~/.utp/config.json (or $UTP_HOME/config.json); the Settings page can name the Python to use.
const CONFIG = path.join(process.env.UTP_HOME || path.join(os.homedir(), ".utp"), "config.json");
function saved() { try { return JSON.parse(fs.readFileSync(CONFIG, "utf8")); } catch (e) { return {}; } }
const desktopCfg = () => saved().desktop || {};
function syncTheme() { const t = (saved().app || {}).theme; nativeTheme.themeSource = t === "terminal" ? "dark" : ["light", "dark"].includes(t) ? t : "system"; }

// The repository the app works in. From source: the one around this folder. Installed: $UTP_REPO, the checkout
// named in Settings ("desktop": {"repo": ...}), the checkout this file was loaded from (see boot.js), or the copy
// bundled with the app.
const isRepo = p => p && fs.existsSync(path.join(p, "utp", "app", "server.py"));
const REPO = (app.isPackaged
  ? [process.env.UTP_REPO, desktopCfg().repo, path.resolve(__dirname, ".."), path.join(process.resourcesPath || "", "repo")]
  : [path.resolve(__dirname, ".."), process.env.UTP_REPO]).find(isRepo);
const IS_GIT = REPO && fs.existsSync(path.join(REPO, ".git"));
// the server updates come from: the checkout's origin (here a home Gitea; GitHub for a GitHub clone)
const SERVER = (() => {
  if (!IS_GIT) return "the server";
  try {
    const url = require("child_process").execFileSync("git", ["-C", REPO, "remote", "get-url", "origin"], { timeout: 5000, windowsHide: true }).toString();
    return /github\.com/i.test(url) ? "GitHub" : /gitlab/i.test(url) ? "GitLab" : /codeberg/i.test(url) ? "Codeberg" : "Gitea";
  } catch (e) { return "the server"; }
})();

// Pythons to try, in order. On Windows "python" may be the Microsoft Store placeholder (exit 9009), so the usual
// install folders are tried too, in case PATH has not caught up with a fresh install.
function windowsPythons() {
  const out = [], local = process.env.LOCALAPPDATA || "", roots = [path.join(local, "Programs", "Python"), process.env.ProgramFiles || "", process.env["ProgramFiles(x86)"] || ""];
  for (const root of roots) {
    let names = [];
    try { names = fs.readdirSync(root).filter(n => /^Python3\d+$/i.test(n)).sort((a, b) => Number(b.slice(7)) - Number(a.slice(7))); } catch (e) { }
    for (const n of names) out.push(path.join(root, n, "python.exe"));
  }
  out.push(path.join(local, "Programs", "Python", "Launcher", "py.exe"), path.join(process.env.WINDIR || "C:\\Windows", "py.exe"));
  return out.filter(p => fs.existsSync(p));
}
const PYTHONS = [...new Set([process.env.UTP_PYTHON, desktopCfg().python,
  ...(process.platform === "win32" ? ["py", ...windowsPythons(), "python", "python3"] : ["python3", "python"])]
  .filter(p => p && !/[\\/]WindowsApps[\\/]/i.test(p)))];

const args = process.argv.slice(app.isPackaged ? 1 : 2);
const pick = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
let server = null, win = null, serverLog = "";

function startServer() {
  return new Promise((resolve, reject) => {
    if (!REPO) return reject(new Error("The UTP files were not found. Set \"desktop\": {\"repo\": \"<your UTP folder>\"} in " + CONFIG + ", or reinstall."));
    const tried = [];
    const tryNext = i => {
      if (i >= PYTHONS.length) return reject(new Error("Python 3 was not found (tried: " + tried.join(", ") + ").\n\nInstall Python 3.8 or newer "
        + (process.platform === "win32" ? "(winget install Python.Python.3.12, or python.org)" : "") + ", or put its path in Settings > Startup (saved in " + CONFIG + ")."));
      tried.push(PYTHONS[i]);
      const p = spawn(PYTHONS[i], [path.join(REPO, "utp", "app", "server.py"), "--port", "0", "--print-port"],
                      { cwd: REPO, windowsHide: true, env: { ...process.env, PYTHONUNBUFFERED: "1", PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8", UTP_MODE: "desktop window" } });
      let out = "", done = false;
      p.on("error", () => { if (!done) { done = true; tryNext(i + 1); } });
      p.stdout.on("data", d => {
        out += d.toString();
        const m = out.match(/UTP_PORT=(\d+)/);
        if (m && !done) { done = true; server = p; resolve(Number(m[1])); }
      });
      p.stderr.on("data", d => { serverLog = (serverLog + d.toString()).slice(-4000); process.stderr.write(d); });
      p.on("exit", code => {
        if (done) return;
        done = true;
        // 9009 / 127: no such command (or the Store placeholder); 49: py.exe found no Python 3; 103: py.exe's "no installed Python"
        if ([9009, 127, 49, 103].includes(code) || /Python was not found/i.test(serverLog)) { serverLog = ""; tryNext(i + 1); }
        else reject(new Error(`The UTP server stopped (exit ${code}) using ${PYTHONS[i]}.\n\n${serverLog.slice(-1500)}`));
      });
    };
    tryNext(0);
  });
}

// ---------- updates: git, in the repository the app works in ----------
function git(gitArgs, timeout = 60000) {
  return new Promise(resolve => execFile("git", ["-C", REPO, ...gitArgs], { timeout, windowsHide: true },
    (err, stdout, stderr) => resolve({ ok: !err, out: (stdout || "").trim(), err: (stderr || (err && err.message) || "").trim() })));
}
async function behindCount() {
  const f = await git(["fetch", "--quiet"], 20000);
  if (!f.ok) return null;                                   // offline, or no remote: say nothing
  const c = await git(["rev-list", "--count", "HEAD..@{u}"]);
  return c.ok ? Number(c.out) || 0 : null;
}
async function quietUpdateCheck() {
  if (!IS_GIT || !win) return;
  const n = await behindCount();
  if (n && win && !win.isDestroyed()) win.setTitle(`UTP: ${n} update${n === 1 ? "" : "s"} on ${SERVER} (File > Update from ${SERVER})`);
}
async function updateFromServer() {
  if (!IS_GIT) {
    dialog.showMessageBox(win, { type: "info", title: "Update", message: "This copy of UTP is not a git checkout.",
      detail: `It runs from ${REPO}.\n\nTo get updates, clone the repository (git clone https://github.com/ArcadiaFrame/UTP) and run desktop\\build-windows.ps1 there; the app then uses that folder.` });
    return;
  }
  const before = (await git(["rev-parse", "HEAD"])).out;
  const branch = (await git(["rev-parse", "--abbrev-ref", "HEAD"])).out;
  const pull = await git(["pull", "--ff-only"], 120000);
  const after = (await git(["rev-parse", "HEAD"])).out;
  if (!pull.ok) {
    dialog.showMessageBox(win, { type: "warning", title: "Update", message: `Could not update from ${SERVER}.`,
      detail: `${pull.err || pull.out}\n\nOffline? Nothing is lost; try again later. If your own changes conflict with the update, commit or stash them first (in ${REPO}).` });
    return;
  }
  if (before === after) {
    dialog.showMessageBox(win, { type: "info", title: "Update", message: "UTP is up to date.", detail: `Branch ${branch} in ${REPO}.` });
    return;
  }
  const log = (await git(["log", "--oneline", "--no-decorate", `${before}..${after}`])).out.split("\n").slice(0, 15).join("\n");
  const r = await dialog.showMessageBox(win, { type: "info", title: "Update", message: `Updated from ${SERVER}.`,
    detail: `${log}\n\nRestart UTP to use the new version.`, buttons: ["Restart now", "Later"], defaultId: 0, cancelId: 1 });
  if (r.response === 0) { app.relaunch(); app.quit(); }
}
async function showStatus() {
  if (!IS_GIT) return dialog.showMessageBox(win, { type: "info", title: "Repository", message: `UTP runs from ${REPO} (not a git checkout).` });
  const st = await git(["status", "--short", "--branch"]);
  const lines = st.out.split("\n");
  const changed = lines.slice(1).filter(Boolean);
  dialog.showMessageBox(win, { type: "info", title: "Repository", message: `${REPO}\n${lines[0].replace(/^## /, "branch ")}`,
    detail: changed.length ? `${changed.length} changed file(s), not yet committed:\n${changed.slice(0, 20).join("\n")}${changed.length > 20 ? "\n…" : ""}\n\nCommit and push them with git (or VS Code) when you are ready.`
      : "No uncommitted changes." });
}

async function createWindow() {
  syncTheme();
  let port;
  try { port = await startServer(); }
  catch (e) { dialog.showErrorBox("UTP could not start", e.message); app.quit(); return; }
  win = new BrowserWindow({
    width: 1360, height: 880, minWidth: 900, minHeight: 600, title: "UTP", backgroundColor: nativeTheme.shouldUseDarkColors ? "#171514" : "#f6f5f2",
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.on("page-title-updated", e => { if (win.getTitle().startsWith("UTP: ")) e.preventDefault(); });
  const lang = pick("--language"), page = pick("--page");
  const hash = [lang && `lang=${encodeURIComponent(lang)}`, lang && page && `page=${page === "course" ? "course" : "lab"}`].filter(Boolean).join("&");
  try { fs.watch(path.dirname(CONFIG), () => syncTheme()); } catch (e) { }
  win.loadURL(`http://127.0.0.1:${port}/` + (args.includes("--settings") ? "#settings" : hash ? "#" + hash : ""));
  // links to other sites open in the normal browser; the app's own pages stay in the window
  win.webContents.setWindowOpenHandler(({ url: u }) => {
    if (u.startsWith(`http://127.0.0.1:${port}/`)) return { action: "allow" };
    shell.openExternal(u); return { action: "deny" };
  });
  win.webContents.on("will-navigate", (e, u) => { if (!u.startsWith(`http://127.0.0.1:${port}/`)) { e.preventDefault(); shell.openExternal(u); } });
  setTimeout(quietUpdateCheck, 5000);
}

const openSettings = () => { if (win) win.webContents.executeJavaScript("openSettings()"); };
const settingsItem = { label: "Settings…", accelerator: "CmdOrCtrl+,", click: openSettings };
const repoItems = [
  { label: `Update from ${SERVER}…`, click: updateFromServer },
  { label: "Repository status…", click: showStatus },
  { label: "Open UTP folder", click: () => REPO && shell.openPath(REPO) },
];
Menu.setApplicationMenu(Menu.buildFromTemplate([
  ...(process.platform === "darwin" ? [{ label: app.name, submenu: [{ role: "about" }, { type: "separator" }, settingsItem,
    { type: "separator" }, { role: "hide" }, { role: "hideOthers" }, { role: "unhide" }, { type: "separator" }, { role: "quit" }] }] : []),
  { label: "File", submenu: [...(process.platform === "darwin" ? [] : [settingsItem, { type: "separator" }]),
    ...repoItems, { type: "separator" },
    { label: "Open in browser", click: () => win && shell.openExternal(win.webContents.getURL()) }, { type: "separator" },
    process.platform === "darwin" ? { role: "close" } : { role: "quit" }] },
  { role: "editMenu" }, { role: "viewMenu" }, { role: "windowMenu" },
]));
app.whenReady().then(createWindow);
app.on("window-all-closed", () => app.quit());
app.on("quit", () => { if (server) server.kill(); });
app.on("activate", () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
// Nothing from Node is exposed to the page: the window talks to the local UTP server over HTTP, like a browser.
