/* UTP desktop entry point.
   Run from the repository (npm start), it just loads ./main.js.
   Installed (UTP.exe), it looks for the git checkout named in ~/.utp/config.json ("desktop": {"repo": ...}) or
   $UTP_REPO, and runs that checkout's desktop/main.js. So `git pull` (File > Update from Gitea, or GitHub) updates the app
   itself as well as the languages; the installer only needs rebuilding when Electron changes.
   With no checkout (or a broken one), it runs the copy bundled inside the installed app. */
const { app } = require("electron");
const path = require("path");
const fs = require("fs");
const os = require("os");

function checkout() {
  if (!app.isPackaged) return null;
  let repo = process.env.UTP_REPO;
  if (!repo) {
    const cfg = path.join(process.env.UTP_HOME || path.join(os.homedir(), ".utp"), "config.json");
    try { repo = (JSON.parse(fs.readFileSync(cfg, "utf8")).desktop || {}).repo; } catch (e) { }
  }
  const main = repo && path.join(repo, "desktop", "main.js");
  return main && fs.existsSync(main) && fs.existsSync(path.join(repo, "utp", "app", "server.py")) ? main : null;
}

const external = checkout();
let loaded = false;
if (external) {
  try { require(external); loaded = true; }
  catch (e) { console.error(`UTP: could not load ${external}, using the bundled copy:`, e); }
}
if (!loaded) require("./main.js");
