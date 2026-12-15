// Shared analytics for the reader, tools and static archives.
(() => {
  const endpoint = document.currentScript.dataset.endpoint;
  if (!endpoint) return;
  const params = new URLSearchParams(location.search);
  const source = (params.get("utm_source") || "").toLowerCase().replace(/[^\w-]/g, "").slice(0, 40);
  let referrer = "";
  try { referrer = document.referrer ? new URL(document.referrer).origin : ""; } catch {}
  const internal = referrer === location.origin;
  function anonymousId(storage, key, bytes) {
    let value = storage.getItem(key);
    if (!value) {
      const random = crypto.getRandomValues(new Uint8Array(bytes));
      value = Array.from(random, n => n.toString(16).padStart(2, "0")).join("");
      storage.setItem(key, value);
    }
    return value;
  }
  let cid, sid;
  try {
    if (params.get("owner") === "1") localStorage.setItem("sb_owner_mute", "1");
    if (params.get("owner") === "0") localStorage.removeItem("sb_owner_mute");
    cid = anonymousId(localStorage, "sb_cid", 12);
    sid = anonymousId(sessionStorage, "sb_sid", 8);
  } catch { return; }

  // Older Workers accept only a fixed list of events. Carry the specific event
  // alongside its compatible category until every deployment understands it.
  const legacy = {
    outbound: "article_click",
    asset_compare_modal: "asset_compare",
    mcp_copy: "brief_share",
    mcp_modal_open: "engage",
    tool_use: "engage",
    watch_updates: "engage",
    share_preview: "engage",
  };
  function send(event, target = "") {
    try {
      if (localStorage.getItem("sb_owner_mute") === "1") return;
      const body = JSON.stringify({
        e: legacy[event] || event, event, t: event === "search_ticker" ? "" : String(target).slice(0, 80),
        p: location.pathname,
        r: internal ? "" : referrer,
        u: internal ? "" : source, cid, sid, wd: navigator.webdriver ? 1 : 0,
      });
      if (!navigator.sendBeacon?.(endpoint, body)) {
        fetch(endpoint, { method: "POST", body, keepalive: true }).catch(() => {});
      }
    } catch { /* Storage and reporting are optional. */ }
  }
  window.sbPulse = send;
  send("pv");
  let seconds = 0;
  const timer = setInterval(() => {
    if (document.visibilityState === "visible") seconds += 5;
    if (seconds >= 30) {
      clearInterval(timer);
      send("engage");
    }
  }, 5000);

  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link || !/^https?:$/.test(link.protocol) || link.origin === location.origin) return;
    const host = link.hostname.replace(/^www\./, "");
    if (host === "github.com") {
      if (!/^\/ChengTang1205\/signal-brief(?:\/|$)/i.test(link.pathname)) return;
      let target = "github_source";
      const placement = link.dataset?.githubTarget || "";
      if (/\/generate\/?$/.test(link.pathname)) target = "github_template";
      else if (/^github_[a-z0-9_]{1,48}$/.test(placement) && placement !== "github_template") target = placement;
      else if (link.id === "ghStarBtn") target = "github_header_star";
      else if (link.closest("#mcpMask")) target = "github_mcp";
      else if (link.closest("footer")) target = "github_footer";
      send("outbound", target);
    } else if (link.closest("article, #feedBody, #heroBlock, #readerSheet, #assetNews")) {
      send("article_click", host);
    }
  }, { passive: true });
})();
