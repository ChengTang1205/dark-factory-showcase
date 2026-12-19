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
  const subscriptionTargets = new Set(["jump", "submit", "subscribed", "updated", "resubscribed", "failed"]);
  function send(event, target = "") {
    try {
      if (localStorage.getItem("sb_owner_mute") === "1") return;
      if (event === "subscribe_open" && !subscriptionTargets.has(target)) return;
      const body = JSON.stringify({
        e: legacy[event] || event, event, t: event === "search_ticker" ? "" : String(target).slice(0, 80),
        p: location.pathname,
        r: internal ? "" : referrer,
        u: internal ? "" : source, cid, sid, wd: navigator.webdriver ? 1 : 0,
      });
      // Negotiate optional signals with the normal page view. Older Workers
      // cannot accept them. Never relabel an impression as an engagement.
      if (event === "pv" && typeof fetch === "function" && typeof IntersectionObserver === "function") {
        return fetch(endpoint, { method: "POST", body, keepalive: true, credentials: "omit" })
          .then(res => res.ok && res.headers.get("X-SB-Star") === "1").catch(() => false);
      }
      if (!navigator.sendBeacon?.(endpoint, body)) {
        fetch(endpoint, { method: "POST", body, keepalive: true }).catch(() => {});
      }
    } catch { /* Storage and reporting are optional. */ }
  }
  window.sbPulse = send;
  const supportsStar = send("pv");
  let seconds = 0;
  const timer = setInterval(() => {
    if (document.visibilityState === "visible") seconds += 5;
    if (seconds >= 30) {
      clearInterval(timer);
      send("engage");
    }
  }, 5000);

  // The same CTA may move into a drawer, or be reused for a different action.
  // Send only enumerated placement names, never text, headlines or attributes.
  const contexts = new Set(["header_star", "after_use_sources", "after_use_save", "after_use_compare",
    "lab_star", "tour_end", "builder_star", "play_star", "open_star", "guide_star", "mcp_star"]);
  const reported = new Set();
  function reportOnce(event, context) {
    if (!contexts.has(context) || reported.has(event + context)) return;
    reported.add(event + context);
    supportsStar.then(enabled => { if (enabled) send(event, "github_" + context); });
  }
  if (supportsStar) {
    const selector = "a[data-star-context], a#ghStarBtn";
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const el = entry.target;
        if (!entry.isIntersecting || entry.intersectionRatio < 0.5 ||
            !entry.intersectionRect.width || !entry.intersectionRect.height ||
            !el.isConnected || document.visibilityState !== "visible") continue;
        if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
        reportOnce("star_view", el.id === "ghStarBtn" ? "header_star" : el.dataset.starContext);
      }
    }, { threshold: 0.5 });
    function watch(el) {
      observer.unobserve(el);
      if (el.matches(selector) && el.isConnected) observer.observe(el);
    }
    function scan(root) { root.querySelectorAll(selector).forEach(watch); }
    scan(document);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") scan(document);
    });
    new MutationObserver(records => {
      for (const change of records) {
        if (change.type === "attributes") watch(change.target);
        else for (const el of [...change.addedNodes, ...change.removedNodes]) {
          if (el.nodeType !== 1) continue;
          if (el.matches(selector)) watch(el);
          scan(el);
        }
      }
    }).observe(document.documentElement, {
      subtree: true, childList: true, attributes: true, attributeFilter: ["data-star-context"],
    });
  }

  document.addEventListener("click", event => {
    if (supportsStar) {
      const dismiss = event.target.closest("button[data-star-dismiss]");
      if (dismiss) reportOnce("star_dismiss", dismiss.dataset.starDismiss);
    }
    const link = event.target.closest("a[href]");
    if (!link || !/^https?:$/.test(link.protocol) || link.origin === location.origin) return;
    const host = link.hostname.replace(/^www\./, "");
    if (host === "github.com") {
      if (!/^\/ChengTang1205\/signal-brief(?:\/|$)/i.test(link.pathname)) return;
      let target = "github_source";
      const placement = link.dataset?.githubTarget || "";
      if (/\/generate\/?$/.test(link.pathname)) target = "github_template";
      else if (/^github_[a-z0-9_]{1,48}$/.test(placement) && placement !== "github_template") target = placement;
      else if (/\/(?:blob|tree)\/[^/]+\/tests(?:\/|$)/.test(link.pathname)) target = "github_tests";
      else if (link.id === "ghStarBtn") target = "github_header_star";
      else if (link.closest("#mcpMask")) target = "github_mcp";
      else if (link.closest("footer")) target = "github_footer";
      send("outbound", target);
    } else if (link.closest("article, #feedBody, #heroBlock, #readerSheet, #assetNews")) {
      send("article_click", link.hasAttribute?.("data-added-source") ? "followup_source:" + host : host);
    }
  }, { passive: true, capture: true });
})();
