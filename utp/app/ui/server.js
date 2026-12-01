/* Server mode only (UTP_MODE=server): the server puts this, and window.UTP_SESSION, at the top of every page it sends
   to a signed-in person. It
   - adds the session's CSRF token to every request that changes something (the server refuses POSTs without it),
   - sends anyone whose session ended back to the sign-in page,
   - keeps course progress per person on the server: the course pages ask window.claude for a "user" and a "db",
     and here those are the signed-in person and /api/progress.
   The standalone app never loads it. */
(function () {
  const S = window.UTP_SESSION;
  if (!S) return;
  const native = window.fetch.bind(window);
  const same = url => new URL(url, location.href).origin === location.origin;
  window.fetch = function (input, init) {
    init = init || {};
    const url = typeof input === "string" ? input : input.url;
    const method = (init.method || (typeof input !== "string" && input.method) || "GET").toUpperCase();
    if (same(url) && method !== "GET" && method !== "HEAD") {
      const headers = new Headers(init.headers || (typeof input !== "string" ? input.headers : undefined) || {});
      headers.set("X-CSRF-Token", S.csrf);
      init = Object.assign({}, init, {headers});
    }
    return native(input, init).then(r => {
      if (r.status === 401 && same(url)) (window.top || window).location.href = "/";
      return r;
    });
  };
  window.UTP_SIGN_OUT = async () => {
    try { await window.fetch("/api/logout", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); } catch (e) { }
    (window.top || window).location.href = "/";
  };
  if (!window.claude) {
    const q = encodeURIComponent;
    window.claude = {
      use: async name => name === "user" ? {id: async () => String(S.id)}
        : name === "db" ? {doc: path => ({
            get: async () => {
              const r = await native(`/api/progress?page=${q(location.pathname)}&doc=${q(path)}`);
              if (!r.ok) throw {code: r.status};
              const j = await r.json();
              return {exists: j.exists, data: () => j.data};
            },
            set: async data => {
              const r = await window.fetch("/api/progress", {method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({page: location.pathname, doc: path, data})});
              if (!r.ok) throw {code: r.status};
            }})}
        : null,
    };
  }
})();
