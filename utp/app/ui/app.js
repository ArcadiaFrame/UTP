/* UTP app: languages and files on the left, chat and opened files on the right. Talks only to the local server. */
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const md = text => DOMPurify.sanitize(marked.parse(text || "", {gfm: true, breaks: false}));

const S = {langs: [], lang: "", mode: "assistant", history: [], attached: [], tabs: [{id: "chat", title: "Chat"}], active: "chat", files: {}};
// a shared server (UTP_MODE=server) says who is signed in; the standalone app has one person, who may do anything.
// Only a convenience: the server checks every request against the role.
const WHO = window.UTP_SESSION || null;
const CAN_GROW = !WHO || WHO.role !== "user";

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const j = await r.json().catch(() => ({error: r.statusText}));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
async function stream(path, body, on) {
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || r.statusText); }
  const reader = r.body.getReader(), dec = new TextDecoder(); let buf = "";
  for (;;) {
    const {done, value} = await reader.read(); if (done) break;
    buf += dec.decode(value, {stream: true});
    let i; while ((i = buf.indexOf("\n\n")) >= 0) {
      const line = buf.slice(0, i).split("\n").find(l => l.startsWith("data:")); buf = buf.slice(i + 2);
      if (!line) continue;
      const ev = JSON.parse(line.slice(5));
      if (ev.error) throw new Error(ev.error);
      on(ev);
    }
  }
}

/* ---------- languages ---------- */
async function loadLanguages() {
  try { S.langs = (await api("/api/languages")).languages; } catch (e) { S.langs = []; }
  const visible = S.langs.filter(l => !l.fixture || S.langs.length === 1);
  $("#langs").innerHTML = visible.map(l => {
    const p = l.pages || {}, acts = [];
    if (p.utp_lab) acts.push(`<a href="#" data-open="${esc(p.utp_lab)}">Lab</a>`);
    if (p.lab && p.lab !== p.utp_lab) acts.push(`<a href="#" data-open="${esc(p.lab)}">${l.id === "vulcan" ? "Vuhlkansu Lab" : "Lab (own)"}</a>`);
    if (p.etymology) acts.push(`<a href="#" data-open="${esc(p.etymology)}" title="Where each word comes from: proto-forms, sound laws, what it is built from; attested words; the people">Etymology</a>`);
    if (p.course) acts.push(`<a href="#" data-open="${esc(p.course)}">Course</a>`);
    if (CAN_GROW && l.expandable && p.utp_lab) acts.push(`<a href="#" data-open="${esc(p.utp_lab)}" data-hash="grow">Grow</a>`);
    if (CAN_GROW) acts.push(`<a href="#" data-workshop="${esc(l.id)}" title="Sources, attested words, design decisions, sound laws">Workshop</a>`);
    if (p.utp_lab) acts.push(`<a href="#" data-open="${esc(p.utp_lab)}" data-hash="status" title="Where the language stands, its checks, and the next step">Status</a>`);
    if (p.utp_lab) acts.push(`<a href="#" data-open="${esc(p.utp_lab)}" data-hash="hist" title="What was grown, written and changed, newest first">History</a>`);
    acts.push(`<a href="#" data-folder="${esc(l.home)}">Folder</a>`);
    if (CAN_GROW && l.expandable) acts.push(`<a href="#" data-rebuild="${esc(l.id)}">Rebuild</a>`);
    return `<li class="lang ${S.lang === l.id ? "active" : ""}" data-lang="${esc(l.id)}">
      <div class="name"><span>${esc(l.language || l.id)}</span><span class="count">${(l.entries || 0).toLocaleString()}</span></div>
      <div class="acts">${acts.join("")}</div></li>`;
  }).join("") || '<li class="muted">No languages yet.</li>';
  $("#chat-lang").innerHTML = '<option value="">None</option>' + visible.map(l => `<option value="${esc(l.id)}">${esc(l.language || l.id)}</option>`).join("");
  $("#chat-lang").value = S.lang;
}
function selectLanguage(id) {
  S.lang = id; $("#chat-lang").value = id;
  document.querySelectorAll(".lang").forEach(li => li.classList.toggle("active", li.dataset.lang === id));
}
$("#langs").addEventListener("click", async e => {
  const a = e.target.closest("a"); const li = e.target.closest(".lang");
  if (a) {
    e.preventDefault();
    if (a.dataset.open) openFile(a.dataset.open, a.dataset.hash);
    if (a.dataset.folder) revealFolder(a.dataset.folder);
    if (a.dataset.workshop) openWorkshop(a.dataset.workshop);
    if (a.dataset.rebuild) runCommand(`/build ${a.dataset.rebuild}`);
    return;
  }
  if (li) selectLanguage(li.dataset.lang);
});
$("#chat-lang").onchange = e => selectLanguage(e.target.value);
$("#chat-mode").onchange = e => { S.mode = e.target.value; };

/* ---------- files ---------- */
const ICON = {md: "md", csv: "csv", json: "{}", py: "py", html: "web", js: "js", css: "css", txt: "txt", pdf: "pdf"};
async function loadTree(path, el) {
  const r = await api(`/api/tree?path=${encodeURIComponent(path)}`);
  el.innerHTML = r.entries.map(n => `<div class="item" data-path="${esc(n.path)}" data-dir="${n.dir}">
    <div class="node" role="treeitem" tabindex="0"><span class="tw">${n.dir ? "▸" : ""}</span><span class="ic">${n.dir ? "" : esc(ICON[n.name.split(".").pop()] || "")}</span><span>${esc(n.name)}</span></div>
    ${n.dir ? '<div class="kids" hidden></div>' : ""}</div>`).join("");
}
async function toggle(item, open) {
  const kids = item.querySelector(":scope > .kids"); if (!kids) return;
  const show = open ?? kids.hidden;
  if (show && !kids.dataset.loaded) { await loadTree(item.dataset.path, kids); kids.dataset.loaded = "1"; }
  kids.hidden = !show; item.querySelector(".tw").textContent = show ? "▾" : "▸";
}
$("#tree").addEventListener("click", e => {
  const item = e.target.closest(".item"); if (!item) return;
  if (item.dataset.dir === "true") toggle(item); else openFile(item.dataset.path);
});
$("#tree").addEventListener("keydown", e => { if (e.key === "Enter") e.target.click(); });
async function revealFolder(path) {
  const parts = path.split("/"); let el = $("#tree");
  // the top level holds whole folders (languages/andorian, vulcan-conlang): start below the one that holds the path
  const top = [...el.querySelectorAll(":scope > .item")].map(x => x.dataset.path)
    .filter(p => path === p || path.startsWith(p + "/")).sort((a, b) => b.length - a.length)[0];
  if (!top) return;
  const start = top.split("/").length;
  { const item = [...el.querySelectorAll(":scope > .item")].find(x => x.dataset.path === top);
    await toggle(item, true); if (start === parts.length) return item.scrollIntoView({block: "nearest"});
    el = item.querySelector(":scope > .kids"); }
  for (let i = start + 1; i <= parts.length; i++) {
    const item = [...el.querySelectorAll(":scope > .item")].find(x => x.dataset.path === parts.slice(0, i).join("/"));
    if (!item) return;
    await toggle(item, true); el = item.querySelector(":scope > .kids");
    if (i === parts.length) item.scrollIntoView({block: "nearest"});
  }
}
$("#refresh").onclick = () => { loadTree("", $("#tree")); loadLanguages(); };

/* ---------- tabs ---------- */
function drawTabs() {
  $("#tabs").innerHTML = S.tabs.map(t => `<div class="tab" role="tab" data-tab="${esc(t.id)}" aria-selected="${t.id === S.active}" title="${esc(t.id)}">
    <span>${esc(t.title)}</span>${t.id === "chat" ? "" : `<button class="x" data-close="${esc(t.id)}" aria-label="Close">×</button>`}</div>`).join("");
}
const isPage = id => /\.html?$/i.test(id);
function activate(id) {
  S.active = id; drawTabs();
  const kind = id === "chat" ? "chat" : id === "settings" ? "settings" : id.startsWith("workshop:") ? "workshop" : isPage(id) ? "page" : "file";
  $("#chat-view").hidden = kind !== "chat"; $("#file-view").hidden = kind !== "file"; $("#page-view").hidden = kind !== "page";
  $("#settings-view").hidden = kind !== "settings"; $("#workshop-view").hidden = kind !== "workshop";
  if (kind === "settings") renderSettings();
  else if (kind === "workshop") renderWorkshop(id.slice(9));
  else if (kind === "page") showPage(id);
  else if (kind === "file") renderFile(id);
}
$("#tabs").addEventListener("click", e => {
  const c = e.target.closest("[data-close]");
  if (c) { S.tabs = S.tabs.filter(t => t.id !== c.dataset.close); delete S.files[c.dataset.close]; pane(c.dataset.close)?.remove(); activate(S.active === c.dataset.close ? "chat" : S.active); return; }
  const t = e.target.closest("[data-tab]"); if (t) activate(t.dataset.tab);
});
const PAGE_NAMES = {utp_lab: "Lab", course: "Course", etymology: "Etymology"};
function tabTitle(path) {                                 // "Andorian: Etymology" rather than "etymology.html"
  for (const l of S.langs) for (const [k, v] of Object.entries(l.pages || {}))
    if (v === path) return `${l.language || l.id}: ${k === "lab" ? (l.pages.utp_lab && l.pages.utp_lab !== v ? (l.id === "vulcan" ? "Vuhlkansu Lab" : "own Lab") : "Lab") : PAGE_NAMES[k] || k}`;
  return path.split("/").pop();
}
function openFile(path, hash) {
  if (!S.tabs.some(t => t.id === path)) S.tabs.push({id: path, title: tabTitle(path)});
  S.files[path] = {...(S.files[path] || {}), hash: hash || ""};
  const open = pane(path);                                  // already open: go to the asked-for part, keep its state
  if (open && hash) try { open.querySelector("iframe").contentWindow.location.hash = hash; } catch (e) { }
  activate(path);
}

/* ---------- pages (Labs, courses, docs): each lives in its own pane while its tab is open, so switching tabs
   keeps what it is doing (a model writing sentences, a half-done review); Reload starts it afresh ---------- */
const pane = path => [...$("#page-view").children].find(p => p.dataset.page === path);
function showPage(path) {
  let p = pane(path);
  if (!p) {
    const f = S.files[path] || {};
    p = document.createElement("div"); p.className = "page-pane"; p.dataset.page = path;
    p.innerHTML = `<div class="file-bar"><span class="path">${esc(path)}</span><button data-act="attach">Attach to chat</button>`
      + `<button data-act="window">Open in browser</button><button data-act="reload" title="Load this page afresh">Reload</button></div>`
      + `<div class="file-body flush"><iframe src="/files/${encodeURI(path)}${f.hash ? "#" + f.hash : ""}" title="${esc(path)}"></iframe></div>`;
    p.querySelectorAll("[data-act]").forEach(b => b.onclick = () => {
      const act = b.dataset.act, frame = p.querySelector("iframe");
      if (act === "attach") { if (!S.attached.includes(path)) S.attached.push(path); drawAttached(); activate("chat"); }
      if (act === "window") window.open(`/files/${encodeURI(path)}`, "_blank");
      if (act === "reload") try { frame.contentWindow.location.reload(); } catch (e) { frame.src = frame.src; }
    });
    $("#page-view").appendChild(p);
  }
  [...$("#page-view").children].forEach(x => { x.hidden = x !== p; });
}

/* ---------- file view ---------- */
function parseCSV(text) {
  const rows = []; let row = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n") { row.push(cell.replace(/\r$/, "")); rows.push(row); row = []; cell = ""; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}
async function renderFile(path) {
  const v = $("#file-view"), ext = path.split(".").pop().toLowerCase(), f = S.files[path] || {};
  const bar = actions => `<div class="file-bar"><span class="path">${esc(path)}</span>${actions}</div>`;
  const common = `<button data-act="attach">Attach to chat</button><button data-act="window">Open in browser</button>`;
  if (ext === "html" || ext === "htm") {
    v.innerHTML = bar(common + `<button data-act="reload">Reload</button>`) + `<div class="file-body flush"><iframe src="/files/${encodeURI(path)}${f.hash ? "#" + f.hash : ""}" title="${esc(path)}"></iframe></div>`;
    return bindBar(path);
  }
  let r;
  try { r = await api(`/api/file?path=${encodeURIComponent(path)}`); } catch (e) { v.innerHTML = bar("") + `<div class="file-body"><p class="note">${esc(e.message)}</p></div>`; return; }
  if (r.binary) { v.innerHTML = bar(common) + `<div class="file-body"><p class="note">Not a text file (${r.size.toLocaleString()} bytes). Open it in the browser.</p></div>`; return bindBar(path); }
  const trunc = r.truncated ? `<p class="note">Large file: the first 2 MB are shown.</p>` : "";
  const edit = r.editable ? `<button data-act="edit">Edit</button>` : "";
  let body;
  if (f.editing) {
    body = `<div class="file-body"><textarea class="editor" id="editor">${esc(r.text)}</textarea></div>`;
    v.innerHTML = bar(`<button data-act="cancel">Cancel</button><button class="primary" data-act="save">Save</button>`) + body;
    return bindBar(path, r);
  }
  if (ext === "md") body = `<div class="md">${md(r.text)}</div>`;
  else if (ext === "csv") body = csvTable(path, r.text);
  else if (ext === "json") { let t = r.text; try { t = JSON.stringify(JSON.parse(r.text), null, 2); } catch (e) {} body = `<pre class="code">${esc(t)}</pre>`; }
  else body = `<pre class="code">${esc(r.text)}</pre>`;
  const batch = isBatch(r.text) ? `<button data-act="tick">Tick all valid</button><button class="primary" data-act="apply">Add ticked words and rebuild</button>` : "";
  v.innerHTML = bar(batch + common + edit) + `<div class="file-body">${trunc}${body}<div class="log" id="file-log" hidden></div></div>`;
  bindBar(path, r);
}
const isBatch = text => /^key,gloss,pos,field,era,register,kind,parts,basis,status,why,approve/.test(text);
function csvTable(path, text) {
  const rows = parseCSV(text.trim()); if (!rows.length) return '<p class="muted">Empty.</p>';
  const head = rows[0], batch = isBatch(text), si = head.indexOf("status"), ai = head.indexOf("approve"), ki = head.indexOf("key");
  const max = 2000, note = rows.length - 1 > max ? `<p class="note">${(rows.length - 1).toLocaleString()} rows; the first ${max} are shown.</p>` : "";
  const intro = batch ? `<p class="note">A batch proposed by a model. Tick the words to keep; <b>Add ticked words and rebuild</b> adds them to the language and rebuilds its dictionary, Lab and course. Rejected rows say why.</p>` : "";
  return intro + note + `<table class="csv"><thead><tr>${batch ? "<th>Add</th>" : ""}${head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${
    rows.slice(1, max + 1).map(r => `<tr class="${batch && r[si] === "rejected" ? "rejected" : ""}">${batch ? `<td>${r[si] === "proposed" ? `<input type="checkbox" data-key="${esc(r[ki])}" ${/^(y|yes|1|true|x)$/i.test(r[ai]) ? "checked" : ""} aria-label="add ${esc(r[ki])}">` : esc(r[si])}</td>` : ""}${r.map((c, j) => `<td>${/^(sources|cite)$/.test(head[j]) ? citeChips(c) : esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function bindBar(path, r) {
  $("#file-view").querySelectorAll("[data-act]").forEach(b => b.onclick = async () => {
    const act = b.dataset.act;
    if (act === "attach") { if (!S.attached.includes(path)) S.attached.push(path); drawAttached(); activate("chat"); }
    if (act === "window") window.open(`/files/${encodeURI(path)}`, "_blank");
    if (act === "reload") renderFile(path);
    if (act === "edit") { S.files[path].editing = true; renderFile(path); }
    if (act === "cancel") { S.files[path].editing = false; renderFile(path); }
    if (act === "save") { await api("/api/file", {path, text: $("#editor").value}); S.files[path].editing = false; renderFile(path); }
    if (act === "tick") $("#file-view").querySelectorAll("input[data-key]").forEach(c => c.checked = true);
    if (act === "apply") {
      const keys = [...$("#file-view").querySelectorAll("input[data-key]:checked")].map(c => c.dataset.key);
      const lang = r && r.language || S.lang; const log = $("#file-log");
      if (!keys.length) return;
      log.hidden = false; log.textContent = `Adding ${keys.length} words to ${lang}…\n`; b.disabled = true;
      try { await stream("/api/apply", {language: lang, path, keys}, ev => { if (ev.line) log.textContent += ev.line + "\n"; if (ev.done) log.textContent += ev.rolled_back ? `\nNothing was added: ${ev.reason}, so the change was rolled back by itself.` : `\nAdded ${ev.added}; ${ev.errors} build errors.`; }); }
      catch (e) { log.textContent += "\n" + e.message; }
      b.disabled = false; loadLanguages();
    }
  });
}

/* ---------- chat ---------- */
function drawAttached() {
  $("#attached").innerHTML = S.attached.map(p => `<span class="chip" title="${esc(p)}">${esc(p.split("/").pop())}<button data-unattach="${esc(p)}" aria-label="Remove">×</button></span>`).join("");
}
$("#attached").onclick = e => { const b = e.target.closest("[data-unattach]"); if (b) { S.attached = S.attached.filter(p => p !== b.dataset.unattach); drawAttached(); } };
function addMsg(role, html, cls = "") {
  $("#empty") && $("#empty").remove();
  const d = document.createElement("div"); d.className = `msg ${role} ${cls}`; d.innerHTML = html;
  $("#messages").appendChild(d); $("#messages").scrollTop = 1e9; return d;
}
async function sendChat(text) {
  addMsg("user", esc(text)); S.history.push({role: "user", content: text});
  const d = addMsg("assistant", '<div class="md cursor"></div>'), box = d.querySelector(".md"); let reply = "";
  try {
    const body = {messages: S.history, language: S.lang || null, mode: S.mode, files: S.attached, connection: S.connection || null};
    if (WHO) body.chat = S.chatId || "new";              // a shared server keeps the conversation for you
    await stream("/api/chat", body, ev => {
      if (ev.text) { reply += ev.text; box.innerHTML = md(reply); box.classList.add("cursor"); $("#messages").scrollTop = 1e9; }
      if (ev.chat) { const first = !S.chatId; S.chatId = ev.chat; if (first) loadHistory(); }
    });
  } catch (e) { box.innerHTML = `<p class="note">The model did not answer: ${esc(e.message)}. Check <b>Model</b> at the bottom left.</p>`; }
  box.classList.remove("cursor");
  if (reply) { S.history.push({role: "assistant", content: reply}); addSayButtons(box, reply); }
}

/* ---------- hearing and speaking: Kokoro reads the answer's language lines, Whisper hears you ---------- */
const LANG_LINE = /^[\s>*_-]*(?:TARGET|Sentence|Translation|Line)[\s*_]*:[\s*_]*(.+)$/gmi;
const clean = s => s.split("|")[0].replace(/[*_`]/g, "").trim();
let rec = null;
function listenNote(html) { const n = $("#listen-note"); n.hidden = !html; n.innerHTML = html || ""; }
function expectedLine() {                          // in the tutor: what it last asked you to say
  if (S.mode !== "tutor" || !S.lang) return "";
  const last = [...S.history].reverse().find(m => m.role === "assistant"); if (!last) return "";
  const m = /^[\s>*_-]*TARGET[\s*_]*:[\s*_]*(.+)$/mi.exec(last.content); return m ? clean(m[1]) : "";
}
async function playSay(text) {
  try {
    const r = await fetch(`/api/say?language=${encodeURIComponent(S.lang)}&text=${encodeURIComponent(text)}`);
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || r.statusText); }
    await new Audio(URL.createObjectURL(await r.blob())).play();
  } catch (e) { listenNote(`<span class="bad">${esc(e.message)}</span>`); }
}
function addSayButtons(box, text) {
  if (!S.lang) return;
  const lines = [...text.matchAll(LANG_LINE)].map(m => clean(m[1])).filter(Boolean).slice(0, 4); if (!lines.length) return;
  const bar = document.createElement("div"); bar.className = "say-bar";
  bar.innerHTML = lines.map((l, i) => `<button type="button" class="ghost" data-say-line="${i}" title="Hear it (Kokoro)">🔊 ${esc(l)}</button>`).join("")
    + (S.mode === "tutor" ? `<button type="button" class="ghost" data-say-back title="Say it, and hear how close you were">🎙 Say it back</button>` : "");
  bar.onclick = e => {
    const b = e.target.closest("[data-say-line]"); if (b) playSay(lines[+b.dataset.sayLine]);
    if (e.target.closest("[data-say-back]")) $("#mic").click();
  };
  box.after(bar);
}
const langName = code => { try { return new Intl.DisplayNames(["en"], {type: "language"}).of(code); } catch (e) { return code; } };
function showHeard(j, expected) {
  if (!j.said) return listenNote("Nothing was heard. Try again, a little closer to the microphone.");
  const t = $("#input"); t.value = (t.value ? t.value + " " : "") + j.said; autosize(); t.focus();
  const lang = j.heard_as || (j.language ? langName(j.language) : "");
  let html = `Heard${lang ? ` (${esc(lang)})` : ""}: <i>${esc(j.text)}</i>`;
  const found = (j.matches || []).filter(m => m.word);
  if (found.length) html += ` · ${found.map(m => `<b>${esc(m.word)}</b>${m.score < 0.8 ? "?" : ""} ${esc(m.gloss)}`).join(", ")}`;
  if (j.score) {
    const s = j.score, pct = Math.round(s.score * 100), off = s.words.filter(w => w.score < 0.8);
    html += `<br><span class="${s.verdict === "right" ? "good" : s.verdict === "again" ? "bad" : ""}">${s.verdict === "right" ? "✓ Well said" : s.verdict === "close" ? "Close" : "Not yet"}</span>: ${pct}% like <b>${esc(expected)}</b>`
      + (off.length ? " · " + off.map(w => `<b>${esc(w.word)}</b> heard as “${esc(w.heard || "nothing")}”`).join(", ") : "")
      + ` <button type="button" class="ghost" data-say-expected>🔊 Hear it</button>`;
  }
  listenNote(html);
  $("#listen-note [data-say-expected]")?.addEventListener("click", () => playSay(expected));
}
$("#mic").onclick = async () => {
  if (rec) { rec.stop(); return; }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
    return listenNote(`<span class="bad">This page cannot use a microphone. Open the UTP on this computer, or over https.</span>`);
  let mic;
  try { mic = await navigator.mediaDevices.getUserMedia({audio: true}); }
  catch (e) { return listenNote(`<span class="bad">No microphone: ${esc(e.message)}</span>`); }
  const chunks = [], expected = expectedLine(), r = new MediaRecorder(mic);
  rec = r;
  r.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
  r.onstop = async () => {
    mic.getTracks().forEach(t => t.stop()); clearTimeout(r.limit); rec = null;
    $("#mic").classList.remove("recording"); $("#mic").textContent = "🎙";
    const blob = new Blob(chunks, {type: r.mimeType || "audio/webm"});
    listenNote("Listening…");
    try {
      const last = [...S.history].reverse().find(m => m.role === "assistant");   // its words are listened for
      const q = new URLSearchParams({language: S.lang || "", expected, context: S.lang && last ? last.content.slice(-1500) : ""});
      const res = await fetch(`/api/listen?${q}`, {method: "POST", headers: {"Content-Type": blob.type}, body: blob});
      const j = await res.json().catch(() => ({error: res.statusText}));
      if (!res.ok || j.error) throw new Error(j.error || res.statusText);
      showHeard(j, expected);
    } catch (e) { listenNote(`<span class="bad">${esc(e.message)}</span>`); }
  };
  r.start(); r.limit = setTimeout(() => r.state === "recording" && r.stop(), 60000);
  $("#mic").classList.add("recording"); $("#mic").textContent = "■";
  listenNote(expected ? `Say <b>${esc(expected)}</b>, then click ■.` : "Speak, then click ■.");
};

/* ---------- a shared server: your earlier conversations ---------- */
async function loadHistory() {
  if (!WHO) return;
  try {
    const {chats} = await api("/api/history");
    $("#hist-wrap").hidden = !chats.length;
    $("#chat-hist").innerHTML = '<option value="">Earlier conversations…</option>' + chats.map(c =>
      `<option value="${c.id}" ${c.id === S.chatId ? "selected" : ""}>${esc(c.title)} · ${new Date(c.updated * 1000).toLocaleDateString()}</option>`).join("");
  } catch (e) { }
}
async function openChat(id) {
  const {chat} = await api(`/api/history?id=${id}`);
  S.chatId = chat.id; S.history = chat.messages; $("#messages").innerHTML = "";
  if (chat.language && S.langs.some(l => l.id === chat.language)) selectLanguage(chat.language);
  for (const m of chat.messages) addMsg(m.role, m.role === "user" ? esc(m.content) : `<div class="md">${md(m.content)}</div>`);
  activate("chat");
}
if (WHO) {
  $("#chat-hist").onchange = e => { if (e.target.value) openChat(+e.target.value); };
  const out = document.createElement("button");
  out.className = "ghost"; out.id = "signout"; out.title = `Signed in as ${WHO.username} (${WHO.role}). Click to sign out.`;
  out.textContent = `Sign out ${WHO.username}`; out.onclick = () => window.UTP_SIGN_OUT();
  $(".side-foot").prepend(out);
}
if (!CAN_GROW) { $("#new-lang").hidden = true; document.querySelector('[data-cmd="/new"]')?.remove(); }
const HELP = `**Commands** (the language defaults to the one selected):

| Type | Does |
|---|---|
| \`/new\` | create a language: folder, settings, first dictionary, Lab and course |
| \`/expand <language> <topic>\` | a model proposes a checked batch of new words; it opens for review |
| \`/sentences <language> <topic>\` | course sentences, rendered by the grammar and checked by a round trip |
| \`/topics <language>\` | what to grow next |
| \`/build <language>\` | rebuild dictionary, docs, Lab and course |
| \`/lab <language>\`, \`/course <language>\` | open them here |
| \`/run <utp.py arguments>\` | any engine command, e.g. \`/run derive vulcan *sehaik\` |

Files you open can be **attached** to the chat, so the model reads them with your question.`;
function langArg(words) {
  if (words[0] && S.langs.some(l => l.id === words[0])) return [words[0], words.slice(1)];
  return [S.lang, words];
}
async function runCommand(text) {
  const [cmd, ...rest] = text.slice(1).trim().split(/\s+/);
  const [lang, args] = langArg(rest);
  const need = () => { if (!lang) { addMsg("assistant", `<p class="note">Choose a language first (left), or name it: <code>/${esc(cmd)} vulcan …</code></p>`); return true; } };
  if (cmd === "help" || !cmd) return addMsg("assistant", `<div class="md">${md(HELP)}</div>`);
  if (cmd === "new") return openNewLanguage();
  if (cmd === "lab" || cmd === "course") {
    if (need()) return; const l = S.langs.find(x => x.id === lang), p = l && (cmd === "lab" ? (l.pages.utp_lab || l.pages.lab) : l.pages.course);
    return p ? openFile(p) : addMsg("assistant", `<p class="note">${esc(lang)} has no ${cmd} yet: run /build ${esc(lang)}.</p>`);
  }
  const box = addMsg("assistant", `<div class="log">/${esc(cmd)} ${esc([lang, ...args].filter(Boolean).join(" "))}\n</div>`, "tool").querySelector(".log");
  const t0 = Date.now(); let waiting = false;
  const log = (s, wait) => {                          // one "still working" line at a time, with the time since start
    if (wait && waiting) box.textContent = box.textContent.replace(/[^\n]*\n$/, "");
    box.textContent += `[${Math.round((Date.now() - t0) / 1000)} s] ${s}\n`; waiting = !!wait; $("#messages").scrollTop = 1e9;
  };
  const live = async (path, body) => { let out = null; await stream(path, {...body, stream: true}, ev => { if (ev.line) log(ev.line, ev.wait); if (ev.done) out = ev; }); return out; };
  try {
    if (cmd === "build") { if (need()) return; const r = await live("/api/rebuild", {language: lang}); log(`done, ${r.errors} errors`); loadLanguages(); }
    else if (cmd === "expand") {
      if (need()) return; const topic = args.join(" "); if (!topic) return log("Name a topic: /expand vulcan weather and the sky");
      const b = await live("/api/expand", {language: lang, topic, n: 30});
      const ok = b.rows.filter(r => r.status === "proposed").length;
      log(`${ok} proposals to review, ${b.rows.length - ok} rejected with reasons -> ${b.path}`); openFile(b.path);
    } else if (cmd === "sentences") {
      if (need()) return; const topic = args.join(" ") || "greetings";
      const r = await live("/api/sentences", {language: lang, topic, n: 8});
      r.ok.forEach(s => log(`✓ ${s.v}   ${s.en}`)); r.bad.forEach(s => log(`✗ ${s.en}: ${s.why}`));
      log(`Saved as a draft. Tick the ones to keep in the Lab's Sentences tab (opening it now); nothing joins the course unreviewed.`);
      const l = S.langs.find(x => x.id === lang); if (l && l.pages.utp_lab) openFile(l.pages.utp_lab, "sent");
    } else if (cmd === "topics") {
      if (need()) return; (await live("/api/topics", {language: lang, ai: true})).topics.forEach(t => log("• " + t));
    } else if (cmd === "run") {
      await stream("/api/run", {args: rest}, ev => { if (ev.line !== undefined) log(ev.line); if (ev.done) log(`(exit ${ev.code})`); });
    } else log(`Unknown command. Type /help.`);
  } catch (e) { log("Error: " + e.message); }
}
$("#composer").onsubmit = e => {
  e.preventDefault(); const text = $("#input").value.trim(); if (!text) return;
  $("#input").value = ""; autosize();
  text.startsWith("/") ? runCommand(text) : sendChat(text);
};
const autosize = () => { const t = $("#input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 220) + "px"; };
$("#input").addEventListener("input", autosize);
$("#input").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#composer").requestSubmit(); } });
document.addEventListener("click", e => { const b = e.target.closest("[data-cmd]"); if (b) runCommand(b.dataset.cmd); });
$("#new-chat").onclick = () => { S.history = []; S.chatId = null; $("#messages").innerHTML = ""; if (WHO) $("#chat-hist").value = ""; activate("chat"); $("#input").focus(); };

/* ---------- model status (the Settings page itself is in settings.js) ---------- */
async function refreshModel() {
  try {
    const h = await api("/api/health"); $("#model-label").textContent = h.model;
    const m = await api("/api/models"); $("#model-dot").className = "dot " + (m.error ? "bad" : "ok");
    $("#model-dot").title = m.error || "connected";
  } catch (e) { $("#model-dot").className = "dot bad"; }
  loadConnections();
}
async function loadConnections() {
  try {
    const s = await api("/api/settings");
    const chat = s.roles.chat;
    $("#chat-conn").innerHTML = s.connections.map(c => `<option value="${esc(c.id)}" ${c.id === (S.connection || chat) ? "selected" : ""}>${esc(c.name)}${c.id === chat ? " (default)" : ""}</option>`).join("");
  } catch (e) { }
}
$("#chat-conn").onchange = e => { S.connection = e.target.value; };
$("#settings-btn").onclick = () => openSettings();

/* ---------- theme: light, dark, or the system's; saved in Settings, passed to every open Lab and course ---------- */
const THEMES = {system: "System", light: "Light", dark: "Dark", terminal: "Terminal"};
const NEXT_THEME = {system: "light", light: "dark", dark: "terminal", terminal: "system"};
function theme() { return document.documentElement.dataset.theme || "system"; }
function applyTheme(t, save = true) {
  if (t === "system") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = t;
  window.UTP_THEME = t;
  document.querySelectorAll("iframe").forEach(f => { try { f.contentWindow.postMessage({utpTheme: t}, location.origin); } catch (e) { } });
  $("#theme-btn").textContent = THEMES[t]; $("#theme-btn").title = `Theme: ${THEMES[t]}. Click for ${THEMES[NEXT_THEME[t]]}.`;
  if ($("#ap-theme")) $("#ap-theme").value = t;
  if (save) api("/api/settings", {app: {theme: t}}).catch(() => { });
}
$("#theme-btn").onclick = () => applyTheme(NEXT_THEME[theme()]);
window.addEventListener("message", e => { if (e.origin === location.origin && e.data && e.data.utpTheme) applyTheme(e.data.utpTheme, false); });
applyTheme(window.UTP_THEME || "system", false);

/* ---------- new language ---------- */
function openNewLanguage() { $("#newlang-log").hidden = true; $("#newlang").showModal(); }
$("#new-lang").onclick = openNewLanguage;
$("#newlang-go").onclick = async () => {
  const f = $("#newlang-form"); if (!f.reportValidity()) return;
  const body = Object.fromEntries(new FormData(f)); const log = $("#newlang-log");
  log.hidden = false; log.textContent = "Creating…\n"; $("#newlang-go").disabled = true;
  try {
    await stream("/api/new", body, async ev => {
      if (ev.line) log.textContent += ev.line + "\n";
      if (ev.done) { await loadLanguages(); await loadTree("", $("#tree")); selectLanguage(ev.id); $("#newlang").close(); openFile(`${ev.home}/README.md`); revealFolder(ev.home); }
    });
  } catch (e) { log.textContent += "Error: " + e.message; }
  $("#newlang-go").disabled = false;
};

/* ---------- start ---------- */
(async () => {
  drawTabs();
  await Promise.all([loadLanguages(), loadTree("", $("#tree"))]);
  refreshModel();
  loadHistory();
  const m = location.hash.match(/lang=([\w-]+)/);
  if (m) {
    selectLanguage(m[1]); const l = S.langs.find(x => x.id === m[1]); if (l) revealFolder(l.home);
    const pg = location.hash.match(/page=(lab|course)/); if (pg) runCommand(`/${pg[1]} ${m[1]}`);
  }
  if (/settings/.test(location.hash)) openSettings();
  $("#input").focus();
})();
