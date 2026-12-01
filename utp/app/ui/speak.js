/* Read-aloud: the UTP server adds this to every page it serves (Labs, courses, docs). Select any text in the
   language and press "Say it", or click any element with data-say="..." (data-say-lang for another language).
   Sound comes from /api/say: the language's own reading (IPA), voiced by Kokoro (Settings > Speech). */
(function () {
  if (window.UTP_SAY) return;
  const enc = encodeURIComponent, cache = new Map();
  let playing = null;
  document.documentElement.classList.add("utp-can-say");
  const css = document.createElement("style");
  css.textContent = `html.utp-can-say .say{display:inline-flex}
    .utp-say-pop{position:fixed;z-index:9999;font:13px system-ui,sans-serif;padding:4px 10px;border-radius:6px;border:1px solid #888;background:#222;color:#fff;cursor:pointer}
    .utp-say-msg{position:fixed;z-index:9999;left:50%;bottom:20px;transform:translateX(-50%);font:13px system-ui,sans-serif;padding:8px 12px;border-radius:6px;background:#422;color:#fff;max-width:80vw}`;
  document.head.appendChild(css);
  function tell(text) {
    const m = document.createElement("div"); m.className = "utp-say-msg"; m.textContent = text;
    document.body.appendChild(m); setTimeout(() => m.remove(), 6000);
  }
  async function say(text, language) {
    language = language || window.UTP_LANGUAGE; text = (text || "").trim();
    if (!text || !language) return;
    const key = language + "\n" + text;
    try {
      let url = cache.get(key);
      if (!url) {
        const r = await fetch(`/api/say?language=${enc(language)}&text=${enc(text)}`);
        if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || r.statusText); }
        url = URL.createObjectURL(await r.blob()); cache.set(key, url);
      }
      if (playing) playing.pause();
      playing = new Audio(url); await playing.play();
    } catch (e) { tell(e.message); }
  }
  window.UTP_SAY = say;
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-say]"); if (!b) return;
    e.preventDefault(); e.stopPropagation(); say(b.dataset.say, b.dataset.sayLang);
  }, true);
  let pop = null;
  document.addEventListener("mouseup", () => setTimeout(() => {
    if (pop) { pop.remove(); pop = null; }
    const sel = window.getSelection(), text = sel ? sel.toString().trim() : "";
    if (!text || text.length > 400 || !window.UTP_LANGUAGE || (document.activeElement && /INPUT|TEXTAREA/.test(document.activeElement.tagName))) return;
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    pop = document.createElement("button"); pop.className = "utp-say-pop"; pop.textContent = "Say it";
    pop.style.left = Math.max(4, rect.left) + "px"; pop.style.top = Math.max(4, rect.top - 34) + "px";
    pop.onmousedown = ev => { ev.preventDefault(); say(text); pop.remove(); pop = null; };
    document.body.appendChild(pop);
  }, 0));
})();
