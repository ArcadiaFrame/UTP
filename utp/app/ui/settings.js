/* Settings: model connections and what each one does, speech, folders, startup, and where everything lives.
   The same page in the browser and in the desktop window; everything is saved in one file on this computer. */
let SET = null, EDIT = null;           // the settings as last loaded; the connection being edited (or "new")

function openSettings() {
  if (!S.tabs.some(t => t.id === "settings")) S.tabs.push({id: "settings", title: "Settings"});
  activate("settings");
}

const SESSION = window.UTP_SESSION || null;          // set only on a shared server (UTP_MODE=server)
const IS_ADMIN = !SESSION || SESSION.role === "admin";

async function renderSettings() {
  const v = $("#settings-view");
  if (!IS_ADMIN) {                                     // a shared server: everyone else sees only their own things
    v.innerHTML = `<div class="settings"><div><h1>Settings</h1><p class="lead">Signed in as <b>${esc(SESSION.username)}</b>
      (${esc(SESSION.role)}). The server's models and folders are set by its administrator.</p></div>
      ${appearanceHTML()}${accountHTML()}</div>`;
    bindAppearance(); bindAccount();
    return;
  }
  try {
    [SET, ABOUT] = await Promise.all([api("/api/settings"), api("/api/about")]);
    if (SESSION && !USERS) USERS = await api("/api/users");
  }
  catch (e) { v.innerHTML = `<div class="settings"><p class="note">${esc(e.message)}</p></div>`; return; }
  const P = SET.providers, roleOf = id => Object.entries(SET.roles).filter(([, v]) => v === id).map(([r]) => r);
  const conns = SET.connections.map(c => EDIT === c.id ? connForm(c) : `
    <div class="conn" data-id="${esc(c.id)}">
      <div class="conn-head"><b>${esc(c.name)}</b><span class="badge">${esc(P[c.provider].label)}</span>
        ${roleOf(c.id).map(r => `<span class="badge role">${r === "chat" ? "chats" : "builds"}</span>`).join("")}
        ${c.key_set ? `<span class="badge ok">key saved</span>` : c.needs_key ? `<span class="badge bad">needs a key</span>` : ""}
        <span class="result" data-result></span></div>
      <div class="meta">${esc(c.model)} · ${esc(c.url)}${c.light ? " · small model: short prompts, no thinking" : ""}</div>
      <div class="acts">
        <button data-test>Test</button><button data-edit>Edit</button>
        ${roleOf(c.id).includes("chat") ? "" : `<button data-role="chat">Use for chat</button>`}
        ${roleOf(c.id).includes("build") ? "" : `<button data-role="build">Use for building</button>`}
        ${SET.connections.length > 1 ? `<button data-delete>Delete</button>` : ""}
      </div>
    </div>`).join("");
  const opts = sel => SET.connections.map(c => `<option value="${esc(c.id)}" ${c.id === sel ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  const env = SET.env_overrides.length ? `<p class="warn">These are set in the environment and override the page: <span class="mono">${esc(SET.env_overrides.join(", "))}</span>.</p>` : "";
  v.innerHTML = `<div class="settings">
    <div><h1>Settings</h1><p class="lead">${SESSION ? "Saved on this server, in" : "Saved only on this computer, in"} <span class="mono">${esc(SET.config_path)}</span>. API keys never leave it except to the service they belong to${SESSION ? "; no page ever receives them" : ""}.</p></div>
    ${env}
    <section>
      <div><h2>Models</h2><p class="lead">Add as many connections as you like: Ollama or LM Studio on this or another machine, OpenAI, or Anthropic's Claude. Pick which one chats and which one builds (expand, sentences, topics); they can differ, for example a local model to chat and Claude to build.</p></div>
      ${conns}
      ${EDIT === "new" ? connForm({provider: "ollama", name: "", url: P.ollama.url, model: P.ollama.model}) : `<div><button data-add>+ Add a connection</button></div>`}
      <div class="row"><label class="row">Chat uses <select id="role-chat">${opts(SET.roles.chat)}</select></label>
        <label class="row">Building uses <select id="role-build">${opts(SET.roles.build)}</select></label></div>
    </section>
    ${appearanceHTML()}
    <section>
      <div><h2>Web search</h2><p class="lead">Your SearXNG, for finding sources in each language's Workshop. Searches go
      only to it; pages you tick are fetched into that language's private library. SearXNG must allow JSON: in its
      <span class="mono">settings.yml</span>, <span class="mono">search: formats: [html, json]</span>.</p></div>
      <div class="form"><label>SearXNG address <input id="sx-url" value="${esc((SET.search || {}).searxng || "")}" placeholder="http://localhost:8080"></label>
        <div class="row"><button data-sx-test>Test</button><button class="primary" data-sx-save>Save</button><span class="result" id="sx-result"></span></div></div>
    </section>
    <section>
      <div><h2>Sources</h2><p class="lead">Each language's library is searched by words. To search by meaning too
      (so "cold" also finds "ice"), name an embedding model on an Ollama or OpenAI-compatible connection, for example
      <span class="mono">nomic-embed-text</span> (<span class="mono">ollama pull nomic-embed-text</span>), then run
      <span class="mono">utp.py sources &lt;language&gt; embed</span>.</p></div>
      <div class="form"><div class="grid2">
        <label>Connection <select id="lb-conn"><option value="">Same as building</option>${SET.connections.filter(c => c.provider !== "anthropic").map(c => `<option value="${esc(c.id)}" ${c.id === (SET.library || {}).embed_connection ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
        <label>Embedding model (blank: off) <input id="lb-model" value="${esc((SET.library || {}).embed_model || "")}" placeholder="nomic-embed-text"></label></div>
        <div class="row"><button class="primary" data-lb-save>Save</button><span class="result" id="lb-result"></span></div></div>
    </section>
    <section>
      <div><h2>Speech</h2><p class="lead">Kokoro-FastAPI reads words aloud: the speaker buttons in Labs and courses, "Say it" on any text you select in a language's page, the terminal tutor and <span class="mono">utp.py say</span>. Each language is spoken from its own reading (IPA), not English spelling. Run it with <span class="mono">docker run -d -p 8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu</span>, or give the address of the machine that runs it. Optional.</p></div>
      <div class="form"><div class="grid2">
        <label>Kokoro address <input id="sp-url" value="${esc(SET.speech.url)}"></label>
        <label>Voice (blank: each language's own) <input id="sp-voice" value="${esc(SET.speech.voice || "")}" placeholder="bm_george"></label></div>
        <div class="row"><button data-sp-test>Test</button><button class="primary" data-sp-save>Save</button><span class="result" id="sp-result"></span></div></div>
      <div class="form"><b style="font-size:14px">Listening (speech to text)</b>
        <span class="muted" style="font-size:12.5px">Whisper writes down what you say: the 🎙 button in the chat, and "Say it back" in the tutor, which scores how close you came to the words. A language of the UTP is matched to its dictionary by sound. Blank address: faster-whisper in this program (Local services below). Or the address of an OpenAI-compatible transcription server (Speaches, or a hosted one).</span>
        <div class="grid2">
        <label>Transcription server (blank: in this program) <input id="ls-url" value="${esc((SET.listen || {}).url || "")}" placeholder="http://192.168.1.143:8000"></label>
        <label>Whisper model <select id="ls-wmodel">${["tiny", "base", "small", "medium", "large-v3-turbo"].map(m => `<option ${((SET.listen || {}).model || "base") === m ? "selected" : ""}>${m}</option>`).join("")}</select></label></div>
        <div class="row"><button data-ls-test title="Kokoro says a sentence and Whisper writes it down">Test listening</button><button class="primary" data-ls-save>Save</button><span class="result" id="ls-wresult"></span></div></div>
    </section>
    <section ${SESSION ? "hidden" : ""}>
      <div><h2>Local services</h2><p class="lead">Optional programs that run on this computer: Kokoro reads words aloud
      on the CPU (about 1.4 GB of memory); Whisper writes down what you say (faster-whisper, 0.4 GB with the base
      model); Ollama runs a small model for the chat and the Lab's tutor; Open WebUI is a chat
      page beside the UTP; Watchtower keeps their Docker containers up to date. Each says what it downloads before you
      start it. Nothing is installed until you press its button. From a terminal: <span class="mono">utp.py setup</span>.</p></div>
      <div class="form" id="ls-body"><span class="muted">Looking at this computer…</span></div>
    </section>
    <section>
      <div><h2>Folders</h2><p class="lead">Where new languages are made, and other folders to show in the file list (your writing, research, exports). Changing the languages folder does not move existing languages.</p></div>
      <div class="form">
        <label>Languages folder <input id="p-lang" value="${esc(SET.paths.languages || "")}" placeholder="${esc(SET.languages_dir)}"></label>
        <div class="row"><button data-p-check>Check</button><button class="primary" data-p-save>Save</button><span class="result" id="p-result">Now: <span class="mono">${esc(SET.languages_dir)}</span></span></div>
      </div>
      <div class="form">
        <b style="font-size:14px">Extra folders in the file list</b>
        ${SET.paths.workspaces.map((w, i) => `<div class="row"><span>${esc(w.name || "")}</span><span class="mono">${esc(w.path)}</span><button data-ws-del="${i}">Remove</button></div>`).join("") || '<span class="muted">None yet.</span>'}
        <div class="grid2"><label>Name <input id="ws-name" placeholder="Writing"></label><label>Folder <input id="ws-path" placeholder="/home/you/Writing"></label></div>
        <div class="row"><button class="primary" data-ws-add>Add folder</button><span class="result" id="ws-result"></span></div>
      </div>
    </section>
    ${SESSION ? accountHTML() + usersHTML() : ""}
    <section ${SESSION ? "hidden" : ""}>
      <div><h2>Startup</h2><p class="lead">What double-clicking <b>Start UTP</b> (or a language's <b>Open …</b> file, or the shortcut) opens.</p></div>
      <div class="form"><div class="grid2">
        <label>Open in <select id="ap-open">
          ${[["auto", "The desktop window if installed, else the browser"], ["desktop", "The desktop window (installs it the first time)"], ["browser", "The browser"]].map(([k, t]) => `<option value="${k}" ${SET.app.open === k ? "selected" : ""}>${t}</option>`).join("")}
        </select></label>
        <label>Port <input id="ap-port" type="number" min="1024" max="65535" value="${esc(SET.app.port)}"></label>
        <label>Python for the desktop window (blank: find it) <input id="ap-python" value="${esc(SET.desktop.python || "")}" placeholder="${esc(ABOUT.python)}"></label>
        <label>Desktop window <input disabled value="${ABOUT.desktop_installed ? "installed" : "not installed (cd desktop && npm install)"}"></label></div>
        <div class="row"><button class="primary" data-ap-save>Save</button><button data-shortcut>Make desktop and menu shortcuts</button><span class="result" id="ap-result"></span></div>
      </div>
    </section>
    <section>
      <div><h2>About this copy</h2></div>
      <dl class="kv"><dt>Repository</dt><dd>${esc(ABOUT.repo)}</dd><dt>Settings file</dt><dd>${esc(SET.config_path)}</dd>
        <dt>Languages</dt><dd>${esc(SET.languages_dir)}</dd><dt>Python</dt><dd>${esc(ABOUT.python)} (${esc(ABOUT.python_version)})</dd>
        <dt>Running as</dt><dd>${esc(ABOUT.mode)}</dd><dt>Address</dt><dd>${esc(location.origin)}</dd></dl>
    </section>
  </div>`;
  bindSettings();
}

function connForm(c) {
  const P = SET.providers, isNew = !c.id;
  return `<div class="form" id="conn-form" data-id="${esc(c.id || "")}">
    <b style="font-size:15px">${isNew ? "New connection" : "Edit " + esc(c.name)}</b>
    <div class="grid2">
      <label>Name <input id="cf-name" value="${esc(c.name)}" placeholder="e.g. Ollama on my desktop, Claude, LM Studio"></label>
      <label>Provider <select id="cf-provider">${Object.entries(P).map(([k, d]) => `<option value="${k}" ${k === c.provider ? "selected" : ""}>${esc(d.label)}</option>`).join("")}</select></label>
      <label>Server address <input id="cf-url" value="${esc(c.url)}"></label>
      <label>Model <span class="row"><input id="cf-model" list="cf-models" value="${esc(c.model)}" style="flex:1"><button type="button" data-cf-load>List models</button></span><datalist id="cf-models"></datalist></label>
      <label id="cf-key-row">API key <input id="cf-key" type="password" autocomplete="off" placeholder="${c.key_set ? "saved: leave blank to keep" : "paste the key"}"></label>
      ${c.key_set ? `<label class="row" style="align-self:end"><input type="checkbox" id="cf-key-clear"> Remove the saved key</label>` : "<span></span>"}
    </div>
    <label class="row"><input type="checkbox" id="cf-light" ${c.light ? "checked" : ""}> Small model: send it short
      prompts (fewer dictionary entries, no design notes) and ask it to skip its thinking step. For a 1 to 4B model on a laptop.</label>
    <p class="lead" id="cf-hint"></p>
    <div class="row"><button data-cf-test>Test</button><span class="spacer"></span><button data-cf-cancel>Cancel</button><button class="primary" data-cf-save>Save</button></div>
    <span class="result" id="cf-result"></span>
  </div>`;
}

const HINTS = {
  ollama: "Ollama: on this machine http://localhost:11434/v1; on another machine use its address, e.g. http://desktop.local:11434/v1. No key.",
  openai: "OpenAI-compatible: LM Studio http://localhost:1234/v1, llama.cpp http://localhost:8080/v1, vLLM, Open WebUI (…/api), or OpenAI itself https://api.openai.com/v1 (key needed).",
  anthropic: "Anthropic: https://api.anthropic.com with a key from console.anthropic.com. Models such as claude-sonnet-5-5, claude-opus-5-5, claude-haiku-5-5.",
};
function draftConn() {
  const f = $("#conn-form");
  return {id: f.dataset.id || null, name: $("#cf-name").value.trim(), provider: $("#cf-provider").value,
          url: $("#cf-url").value.trim(), model: $("#cf-model").value.trim(), light: $("#cf-light").checked};
}
function say(el, ok, text) { el.className = "result " + (ok ? "ok" : "bad"); el.textContent = text; }

/* the colour a Custom slot shows: the saved one, else what the base palette paints now */
function customColour(k) {
  const c = LOOK.custom || {}; if (/^#[0-9a-f]{6}$/i.test(c[k] || "")) return c[k];
  const v = getComputedStyle(document.documentElement).getPropertyValue({act: "--accent", go: "--go", label: "--label"}[k]).trim();
  return /^#[0-9a-f]{6}$/i.test(v) ? v : "#67caf0";
}
function appearanceHTML() {
  return `<section>
      <div><h2>Appearance</h2><p class="lead">For this app and every Lab and course it opens. Pages opened on their own have the same theme switch at the top.</p></div>
      <div class="form"><div class="grid2">
        <label>Theme <select id="ap-theme">${Object.entries(THEMES).map(([k, t]) => `<option value="${k}" ${theme() === k ? "selected" : ""}>${k === "system" ? "Follow the system" : k === "terminal" ? "Terminal (station console: Courier or LCARS colours)" : t}</option>`).join("")}</select></label>
        <label>Layout <select id="ap-layout">${[["auto", "Automatic (PADD on narrow screens)"], ["desktop", "Desktop"], ["padd", "PADD (handheld, for tablets at the table)"]].map(([k, t]) => `<option value="${k}" ${LOOK.layout === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label>Terminal colours <select id="ap-palette">${Object.entries(PALETTES).map(([k, t]) => `<option value="${k}" ${LOOK.palette === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label>Terminal control shape <select id="ap-shape">${Object.entries(SHAPES).map(([k, t]) => `<option value="${k}" ${LOOK.shape === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label>In-universe year, for the stardate <input id="ap-year" type="number" min="2151" max="3300" value="${esc(LOOK.year)}"></label>
        <label class="row" style="align-self:end"><input type="checkbox" id="ap-sounds" ${LOOK.sounds ? "checked" : ""}> Interface sounds</label>
        <label class="row" style="align-self:end" title="Two soft glare columns and an edge vignette over the window, with a little glow (LCARS colours only)"><input type="checkbox" id="ap-glass" ${LOOK.glass ? "checked" : ""}> LCARS glass and glow</label>
      </div>
      <div class="grid2" id="ap-custom" ${LOOK.palette === "custom" ? "" : "hidden"}>
        <label>Custom: base (fonts, greys, glass) <select id="ap-c-base">${UTP_LCARS.map(k => `<option value="${k}" ${(LOOK.custom || {}).base === k ? "selected" : ""}>${esc(PALETTES[k].split(":")[0])}</option>`).join("")}</select></label>
        <div class="row" style="align-self:end">${[["act", "Act"], ["go", "Go"], ["label", "Labels"]].map(([k, t]) =>
          `<label class="row">${t} <input type="color" id="ap-c-${k}" value="${esc(customColour(k))}"></label>`).join(" ")}
          <button class="small" id="ap-c-reset" title="Take the base palette's own colours">From the base</button></div>
      </div><p class="lead">In the Terminal theme each colour has one job: <b style="color:var(--accent)">act</b> (main buttons, your
      choices), <b style="color:var(--go, var(--accent))">go</b> (tabs, steps, links), <b style="color:var(--label, var(--ink))">labels</b>,
      red to remove, green when done. A square box means "any of these", a diamond "one of these". The station header shows the
      program, the stardate (${stardate()} for the year above) and the model link.</p></div>
    </section>`;
}

function bindSettings() {
  const v = $("#settings-view");
  const form = $("#conn-form");
  if (form) {
    const syncHint = () => { const p = $("#cf-provider").value; $("#cf-hint").textContent = HINTS[p]; $("#cf-key-row").hidden = p === "ollama"; };
    syncHint();
    $("#cf-provider").onchange = () => { const p = $("#cf-provider").value; $("#cf-url").value = SET.providers[p].url; $("#cf-model").value = SET.providers[p].model; syncHint(); };
    const test = async () => {
      say($("#cf-result"), true, "Testing…");
      const r = await api("/api/connections/test", {connection: draftConn(), key: $("#cf-key").value || null});
      if (r.ok) { $("#cf-models").innerHTML = r.models.map(m => `<option value="${esc(m)}">`).join("");
        say($("#cf-result"), true, `Connected: ${r.models.length} models offered${r.model_found ? ", including this one" : `; "${draftConn().model}" is not among them`}.`); }
      else say($("#cf-result"), false, "No connection: " + r.problem);
    };
    v.querySelector("[data-cf-test]").onclick = test;
    v.querySelector("[data-cf-load]").onclick = test;
    v.querySelector("[data-cf-cancel]").onclick = () => { EDIT = null; renderSettings(); };
    v.querySelector("[data-cf-save]").onclick = async () => {
      const d = draftConn(); if (!d.name) return say($("#cf-result"), false, "Give it a name.");
      const key = $("#cf-key-clear") && $("#cf-key-clear").checked ? "" : ($("#cf-key").value || null);
      await api("/api/connections", {connection: d, key});
      EDIT = null; renderSettings(); refreshModel();
    };
  }
  v.querySelector("[data-add]")?.addEventListener("click", () => { EDIT = "new"; renderSettings(); });
  v.querySelectorAll(".conn").forEach(card => {
    const id = card.dataset.id, res = card.querySelector("[data-result]");
    card.querySelector("[data-edit]").onclick = () => { EDIT = id; renderSettings(); };
    card.querySelector("[data-test]").onclick = async () => {
      say(res, true, "Testing…");
      const r = await api("/api/connections/test", {connection: SET.connections.find(c => c.id === id)});
      r.ok ? say(res, true, `connected · ${r.models.length} models${r.model_found ? "" : " · this model not offered"}`) : say(res, false, r.problem);
    };
    card.querySelectorAll("[data-role]").forEach(b => b.onclick = async () => { await api("/api/settings", {roles: {[b.dataset.role]: id}}); renderSettings(); refreshModel(); });
    card.querySelector("[data-delete]")?.addEventListener("click", async () => {
      if (!confirm(`Delete the connection "${SET.connections.find(c => c.id === id).name}" and its saved key?`)) return;
      await api("/api/connections/delete", {id}); renderSettings(); refreshModel();
    });
  });
  bindAppearance();
  if (SESSION) { bindAccount(); bindUsers(); }
  $("#role-chat").onchange = async e => { await api("/api/settings", {roles: {chat: e.target.value}}); renderSettings(); refreshModel(); };
  $("#role-build").onchange = async e => { await api("/api/settings", {roles: {build: e.target.value}}); renderSettings(); };

  v.querySelector("[data-sx-test]").onclick = async () => {
    say($("#sx-result"), true, "Searching…");
    const r = await api("/api/search/test", {url: $("#sx-url").value.trim()});
    say($("#sx-result"), r.ok, r.ok ? `SearXNG answers at ${r.url} (${r.results} results for a test search).` : r.problem);
  };
  v.querySelector("[data-sx-save]").onclick = async () => {
    await api("/api/settings", {search: {searxng: $("#sx-url").value.trim().replace(/\/+$/, "")}});
    say($("#sx-result"), true, "Saved.");
  };
  v.querySelector("[data-lb-save]").onclick = async () => {
    await api("/api/settings", {library: {embed_connection: $("#lb-conn").value, embed_model: $("#lb-model").value.trim()}});
    say($("#lb-result"), true, "Saved.");
  };
  v.querySelector("[data-sp-test]").onclick = async () => {
    const r = await api("/api/speech/test", {url: $("#sp-url").value.trim()});
    say($("#sp-result"), r.ok, r.ok ? `Kokoro answers at ${r.url}.` : `No answer at ${r.url}.`);
  };
  v.querySelector("[data-sp-save]").onclick = async () => {
    await api("/api/settings", {speech: {url: $("#sp-url").value.trim(), voice: $("#sp-voice").value.trim()}});
    say($("#sp-result"), true, "Saved.");
  };
  v.querySelector("[data-ls-save]").onclick = async () => {
    SET = {...SET, ...await api("/api/settings", {listen: {url: $("#ls-url").value.trim(), model: $("#ls-wmodel").value}})};
    say($("#ls-wresult"), true, "Saved.");
  };
  v.querySelector("[data-ls-test]").onclick = async () => {
    say($("#ls-wresult"), true, "Kokoro speaks, Whisper listens… (the first time loads the model)");
    try {
      await api("/api/settings", {listen: {url: $("#ls-url").value.trim(), model: $("#ls-wmodel").value}});
      const r = await api("/api/listen/test", {});
      say($("#ls-wresult"), r.ok, r.ok ? `Heard: “${r.heard}” (${r.url ? "at " + r.url : "faster-whisper here"}, ${r.model}).` : r.problem);
    } catch (e) { say($("#ls-wresult"), false, e.message); }
  };

  const checkPath = async (path, out) => {
    const r = await api("/api/paths/check", {path});
    say(out, r.dir || !r.exists, !r.exists ? `${r.path} does not exist yet; it will be made.` :
      !r.dir ? `${r.path} is a file, not a folder.` : `${r.path}: ${r.writable ? "writable" : "NOT writable"}${r.languages.length ? `, ${r.languages.length} languages (${r.languages.join(", ")})` : ""}.`);
    return r;
  };
  v.querySelector("[data-p-check]").onclick = () => checkPath($("#p-lang").value.trim() || SET.languages_dir, $("#p-result"));
  v.querySelector("[data-p-save]").onclick = async () => {
    try { await api("/api/settings", {paths: {languages: $("#p-lang").value.trim()}}); await renderSettings(); loadLanguages(); loadTree("", $("#tree")); say($("#p-result"), true, "Saved."); }
    catch (e) { say($("#p-result"), false, e.message); }
  };
  v.querySelector("[data-ws-add]").onclick = async () => {
    const path = $("#ws-path").value.trim(); if (!path) return;
    const r = await checkPath(path, $("#ws-result")); if (!r.dir) return;
    try { await api("/api/settings", {paths: {workspaces: [...SET.paths.workspaces, {name: $("#ws-name").value.trim(), path: r.path}]}}); renderSettings(); loadTree("", $("#tree")); }
    catch (e) { say($("#ws-result"), false, e.message); }
  };
  v.querySelectorAll("[data-ws-del]").forEach(b => b.onclick = async () => {
    const ws = SET.paths.workspaces.filter((_, i) => i !== +b.dataset.wsDel);
    await api("/api/settings", {paths: {workspaces: ws}}); renderSettings(); loadTree("", $("#tree"));
  });

  v.querySelector("[data-ap-save]")?.addEventListener("click", async () => {
    await api("/api/settings", {app: {open: $("#ap-open").value, port: +$("#ap-port").value || 8765}, desktop: {python: $("#ap-python").value.trim()}});
    say($("#ap-result"), true, "Saved. A new port takes effect the next time the app starts.");
  });
  v.querySelector("[data-shortcut]")?.addEventListener("click", async () => {
    const r = await api("/api/shortcut", {}); say($("#ap-result"), true, r.made.join(" · "));
  });
  if (!SESSION && $("#ls-body")) loadServices();
}

/* ---------- Local services: Kokoro, Ollama, Open WebUI, Watchtower ---------- */
const SERVICE_NAMES = {kokoro: "Kokoro (speech)", whisper: "Whisper (listening)", ollama: "Ollama (a local model)", webui: "Open WebUI", watchtower: "Watchtower (updates)"};
async function loadServices(model) {
  const box = $("#ls-body"); if (!box) return;
  const install = $("#ls-install")?.checked, docker = $("#ls-docker")?.checked;
  let s;
  try { s = await api(`/api/services?model=${encodeURIComponent(model || "")}&install=${install ? 1 : 0}`); }
  catch (e) { if (box.isConnected) box.innerHTML = `<span class="result bad">${esc(e.message)}</span>`; return; }
  if (!box.isConnected) return;                  // Settings was drawn again while this was asked: that one asks for itself
  const m = s.machine, rec = s.recommended_model, state = {
    kokoro: s.kokoro.up ? `running at ${s.kokoro.url}` : s.kokoro.installed_here ? "set up here, not running (Start Kokoro)" : "not running",
    ollama: s.ollama.up ? `running${s.ollama.models.length ? ": " + s.ollama.models.join(", ") : ", no models yet"}` : s.ollama.installed ? "installed, not running" : "not installed",
    whisper: s.whisper.url ? `uses the server at ${s.whisper.url}` : s.whisper.installed ? `ready here: ${s.whisper.model}${s.whisper.downloaded ? "" : " (downloads on first use)"}` : "not installed",
    webui: s.webui.up ? `running at ${s.webui.url}` : "not running",
    watchtower: s.docker ? "runs inside Docker" : "needs Docker",
  };
  box.innerHTML = `<p class="lead">This computer: ${esc(m.system)}, ${esc(m.memory_gb ?? "?")} GB of memory, ${esc(m.cpus)} processors;
      Docker ${s.docker ? "running" : s.tools.docker ? "installed, not running" : "not installed"}.
      For its memory: <b class="mono">${esc(rec.model)}</b> (${esc(rec.note)}).</p>
    <div class="grid2">
      <label>Model for Ollama <input id="ls-model" value="${esc(model || rec.model)}" placeholder="${esc(rec.model)}"></label>
      <span class="row" style="align-self:end;gap:14px">
        <label class="row"><input type="checkbox" id="ls-install" ${install ? "checked" : ""}> Install Ollama itself too</label>
        <label class="row" title="Kokoro only: in a Docker container rather than its own folder"><input type="checkbox" id="ls-docker" ${docker ?? s.docker ? "checked" : ""} ${s.docker ? "" : "disabled"}> Kokoro in Docker</label></span>
    </div>
    ${Object.keys(SERVICE_NAMES).map(k => { const p = s.plans[k]; return `<div class="row" style="align-items:flex-start;gap:10px">
      <b style="min-width:190px">${SERVICE_NAMES[k]}</b>
      <span style="flex:1"><span class="${/running|ready|uses/.test(state[k]) && !/not/.test(state[k]) ? "good" : "muted"}">${esc(state[k])}</span><br>
        <span class="muted" style="font-size:12.5px">${p.how === "missing" ? esc(p.note) : `Downloads ${esc(p.downloads)}; ${esc(p.where)}.`}</span></span>
      <button data-ls-setup="${k}" ${p.how === "missing" ? "disabled" : ""}>Set up</button></div>`; }).join("")}
    <pre class="log" id="ls-log" hidden></pre><span class="result" id="ls-result"></span>`;
  const refresh = () => loadServices($("#ls-model").value.trim());
  $("#ls-install").onchange = refresh; $("#ls-model").onchange = refresh;
  box.querySelectorAll("[data-ls-setup]").forEach(b => b.onclick = async () => {
    const service = b.dataset.lsSetup, p = s.plans[service];
    if (!confirm(`Set up ${SERVICE_NAMES[service]}?\n\nIt downloads ${p.downloads}.\nIt goes to ${p.where}.`)) return;
    const log = $("#ls-log"); log.hidden = false; log.textContent = "";
    box.querySelectorAll("[data-ls-setup]").forEach(x => x.disabled = true);
    try {
      await stream("/api/services/setup", {service, stream: true, model: $("#ls-model").value.trim(), install: $("#ls-install").checked,
                                            docker: service === "kokoro" && s.docker ? $("#ls-docker").checked : undefined}, ev => {
        if (ev.line !== undefined) { log.textContent += ev.line + "\n"; log.scrollTop = log.scrollHeight; }
        if (ev.done) log.textContent += `\n${ev.up === false ? "Started, but not answering yet. " + (ev.note || "") : "Done."}\n`;
      });
      if (["kokoro", "ollama", "whisper"].includes(service)) SET = await api("/api/settings");
      await loadServices($("#ls-model")?.value.trim());
      $("#ls-log").hidden = false; $("#ls-log").textContent = log.textContent;
    } catch (e) { log.textContent += `\nStopped: ${e.message}\n`; box.querySelectorAll("[data-ls-setup]").forEach(x => x.disabled = false); }
  });
}

function bindAppearance() {
  $("#ap-theme").onchange = e => applyTheme(e.target.value);
  $("#ap-layout").onchange = e => setLook({layout: e.target.value});
  $("#ap-palette").onchange = e => {             // an LCARS colour set brings the LCARS shape with it (it can be changed after)
    const p = e.target.value, lcars = LCARS_PALETTES.includes(p), was = LCARS_PALETTES.includes(LOOK.palette);
    const shape = lcars && !was ? "lcars" : !lcars && LOOK.shape === "lcars" ? "cut" : LOOK.shape;
    if (p === "custom" && !UTP_LCARS.includes((LOOK.custom || {}).base))   // start the mix from the palette in use
      LOOK.custom = {base: UTP_LCARS.includes(LOOK.palette) ? LOOK.palette : "titan"};
    setLook({palette: p, shape, ...(p === "custom" ? {custom: LOOK.custom} : {})}); renderSettings();
  };
  const mix = (patch, save = true) => setLook({custom: {...(LOOK.custom || {}), ...patch}}, save);
  $("#ap-c-base").onchange = e => { mix({base: e.target.value}); renderSettings(); };
  ["act", "go", "label"].forEach(k => {           // shown while you drag, saved when you let go
    $(`#ap-c-${k}`).oninput = e => mix({[k]: e.target.value}, false);
    $(`#ap-c-${k}`).onchange = e => mix({[k]: e.target.value}); });
  $("#ap-c-reset").onclick = () => { setLook({custom: {base: LOOK.custom.base}}); renderSettings(); };
  $("#ap-glass").onchange = e => setLook({glass: e.target.checked});
  $("#ap-shape").onchange = e => setLook({shape: e.target.value});
  $("#ap-year").onchange = e => { const y = Math.round(+e.target.value); if (y >= 2151 && y <= 3300) { setLook({year: y}); renderSettings(); } };
  $("#ap-sounds").onchange = e => { setLook({sounds: e.target.checked}); tone("done"); };
}

/* ---------- a shared server (UTP_MODE=server): your account; for admins, the people and the server ---------- */
function accountHTML() {
  if (!SESSION) return "";
  return `<section>
    <div><h2>Your account</h2><p class="lead">Signed in as <b>${esc(SESSION.username)}</b> (${esc(SESSION.role)}). Your appearance,
    course progress and conversations are kept for you on this server.</p></div>
    <div class="form"><div class="grid2">
      <label>Current password or PIN <input id="ac-current" type="password" autocomplete="current-password"></label>
      <label>New one is <select id="ac-kind"><option value="password">a password</option><option value="pin">a PIN (digits)</option></select></label>
      <label>New password or PIN <input id="ac-secret" type="password" autocomplete="new-password"></label>
      <label>The same again <input id="ac-again" type="password" autocomplete="new-password"></label></div>
      <div class="row"><button class="primary" data-ac-save>Change it</button><button data-signout>Sign out</button><span class="result" id="ac-result"></span></div></div>
  </section>`;
}
function bindAccount() {
  const v = $("#settings-view");
  v.querySelector("[data-signout]").onclick = () => window.UTP_SIGN_OUT();
  v.querySelector("[data-ac-save]").onclick = async () => {
    if ($("#ac-secret").value !== $("#ac-again").value) return say($("#ac-result"), false, "The two entries differ.");
    try {
      await api("/api/account", {current: $("#ac-current").value, secret: $("#ac-secret").value, kind: $("#ac-kind").value});
      ["#ac-current", "#ac-secret", "#ac-again"].forEach(s => { $(s).value = ""; });
      say($("#ac-result"), true, "Changed.");
    } catch (e) { say($("#ac-result"), false, e.message); }
  };
}

let USERS = null;
const ROLE_HELP = {user: "reads languages and docs; uses Labs, courses, tutor and chat",
  linguist: "also creates and grows languages: expand, apply, sentences, sources, the workshop, rebuild",
  admin: "everything, plus people, roles, models and keys, speech, search, folders and this server"};
function usersHTML() {
  if (!SESSION || !USERS) return "";
  const st = USERS.settings, roleSel = (u) => `<select data-u-role="${u.id}">${USERS.roles.map(r => `<option ${r === u.role ? "selected" : ""}>${r}</option>`).join("")}</select>`;
  return `<section>
    <div><h2>People</h2><p class="lead">Roles: ${Object.entries(ROLE_HELP).map(([r, t]) => `<b>${r}</b> ${esc(t)}`).join("; ")}.
    The server checks every request against the role; the page only hides what a role cannot use.</p></div>
    <table class="users"><thead><tr><th>Name</th><th>Role</th><th>Status</th><th>Signs in with</th><th>Last sign-in</th><th></th></tr></thead><tbody>
    ${USERS.users.map(u => `<tr data-u="${u.id}"><td>${esc(u.username)}${u.id === SESSION.id ? " (you)" : ""}</td><td>${roleSel(u)}</td>
      <td>${u.status === "pending" ? `<button class="primary small" data-u-approve>Approve</button>` : `<select data-u-status><option ${u.status === "active" ? "selected" : ""}>active</option><option ${u.status === "disabled" ? "selected" : ""}>disabled</option></select>`}</td>
      <td>${esc(u.kind)}</td><td>${u.last_login ? new Date(u.last_login * 1000).toLocaleString() : "never"}</td>
      <td><button class="small" data-u-reset>New secret</button>${u.id === SESSION.id ? "" : ` <button class="small" data-u-delete>Delete</button>`}</td></tr>`).join("")}
    </tbody></table>
    <div class="form"><b style="font-size:14px">Add someone</b><div class="grid2">
      <label>Username <input id="nu-name" autocomplete="off"></label>
      <label>Role <select id="nu-role">${USERS.roles.map(r => `<option>${r}</option>`).join("")}</select></label>
      <label>Signs in with <select id="nu-kind"><option value="password">a password (${8}+ characters)</option><option value="pin">a PIN (${st.pin_min}+ digits)</option></select></label>
      <label>First password or PIN <input id="nu-secret" type="password" autocomplete="new-password"></label></div>
      <div class="row"><button class="primary" data-nu-add>Add</button><span class="result" id="nu-result"></span></div></div>
    <div class="form"><b style="font-size:14px">This server</b><div class="grid2">
      <label>Shortest PIN, in digits <input id="sv-pin" type="number" min="4" max="32" value="${esc(st.pin_min)}"></label>
      <label>People may ask for an account <select id="sv-signup"><option value="off" ${st.signup === "off" ? "selected" : ""}>No (admins add everyone)</option>
        <option value="approval" ${st.signup === "approval" ? "selected" : ""}>Yes, after an admin approves</option></select></label></div>
      <div class="row"><button class="primary" data-sv-save>Save</button><span class="result" id="sv-result"></span></div></div>
  </section>`;
}
function bindUsers() {
  const v = $("#settings-view");
  if (!v.querySelector(".users")) return;
  const save = async (body, out) => { try { USERS.users = (await api("/api/users/save", body)).users; renderSettings(); } catch (e) { alert(e.message); } };
  v.querySelectorAll("tr[data-u]").forEach(tr => {
    const id = +tr.dataset.u, u = USERS.users.find(x => x.id === id);
    tr.querySelector("[data-u-role]").onchange = e => save({id, role: e.target.value});
    tr.querySelector("[data-u-status]")?.addEventListener("change", e => save({id, status: e.target.value}));
    tr.querySelector("[data-u-approve]")?.addEventListener("click", () => save({id, status: "active"}));
    tr.querySelector("[data-u-reset]").onclick = () => {
      const s = prompt(`A new ${u.kind === "pin" ? "PIN" : "password"} for ${u.username} (tell them; they can change it in Settings):`);
      if (s) save({id, secret: s, kind: u.kind});
    };
    tr.querySelector("[data-u-delete]")?.addEventListener("click", async () => {
      if (!confirm(`Delete ${u.username}'s account, progress and conversations? This cannot be undone.`)) return;
      try { USERS.users = (await api("/api/users/delete", {id})).users; renderSettings(); } catch (e) { alert(e.message); }
    });
  });
  v.querySelector("[data-nu-add]").onclick = async () => {
    try {
      await api("/api/users/save", {username: $("#nu-name").value.trim(), role: $("#nu-role").value, kind: $("#nu-kind").value, secret: $("#nu-secret").value});
      USERS = null; renderSettings();
    } catch (e) { say($("#nu-result"), false, e.message); }
  };
  v.querySelector("[data-sv-save]").onclick = async () => {
    try { USERS.settings = (await api("/api/server/settings", {pin_min: +$("#sv-pin").value, signup: $("#sv-signup").value})).settings; say($("#sv-result"), true, "Saved."); }
    catch (e) { say($("#sv-result"), false, e.message); }
  };
}
let ABOUT = null;
