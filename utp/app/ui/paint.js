/* Paints the Terminal theme's look on a document: colours (palette), control shape, LCARS glass, and a Custom
   colour mix. The app (look.js) and every page the server sends (server.py theme_tag) call this one function,
   so the window and the Labs, courses and etymology pages inside it never disagree.
     look = {palette, shape, glass, custom: {base, act, go, label}}
   Custom keeps an LCARS palette as its base (its fonts, greys and glass) and swaps the three working colours:
   act (main buttons, your choices), go (tabs, steps, links) and label (headings). Glass is for the window only. */
window.UTP_LCARS = ["cerritos", "titan", "tng", "voyager", "utopia", "tos"];
window.utpPaint = function (d, look, top) {
  look = look || {};
  const c = look.palette === "custom" && look.custom && UTP_LCARS.includes(look.custom.base) ? look.custom : null;
  d.dataset.palette = c ? c.base : (look.palette || "amber-blue");
  d.dataset.shape = look.shape || "cut";
  if (top) d.dataset.glass = look.glass ? "on" : "off";
  ["--accent", "--act", "--accent-tint", "--go", "--go-tint", "--label"].forEach(v => d.style.removeProperty(v));
  if (!c) return;
  const hex = /^#[0-9a-f]{6}$/i, tint = x => `color-mix(in srgb, ${x} 18%, var(--bg))`;
  if (hex.test(c.act || "")) { d.style.setProperty("--accent", c.act); d.style.setProperty("--act", c.act); d.style.setProperty("--accent-tint", tint(c.act)); }
  if (hex.test(c.go || "")) { d.style.setProperty("--go", c.go); d.style.setProperty("--go-tint", tint(c.go)); }
  if (hex.test(c.label || "")) d.style.setProperty("--label", c.label);
};
