// Inline on permanent story pages, including restored archives. The HTML link
// remains a fallback for clients that do not support on-device storage.
(() => {
  const link = document.getElementById("followStory");
  if (!link || document.querySelector("[data-" + "archive-note]")) return;
  const params = new URL(link.href).searchParams;
  const day = params.get("edition"), slug = params.get("story");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day || "") || !/^[\w-]{1,96}$/.test(slug || "")) return;
  const path = "stories/" + day + "/" + slug + "/";
  const following = new URL(link.href);
  following.search = new URLSearchParams({lang: params.get("lang") || "zh", cat:"following"});
  following.hash = "watchPanel";
  const title = document.querySelector("h1")?.textContent.trim().slice(0,240);
  const urls = new Set();
  for (const a of document.querySelectorAll("article ol.list a[href]")) {
    const u = new URL(a.href);
    if (!/^https?:$/.test(u.protocol)) continue;
    u.hash = "";
    for (const key of [...u.searchParams.keys()]) {
      if (/^(utm_|fbclid$|gclid$)/i.test(key)) u.searchParams.delete(key);
    }
    urls.add(u.href);
  }
  if (!title || urls.size < 2) return;
  const en = document.documentElement.lang === "en";
  const key = "sb_coverage_v1";
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.className = "note";
  link.parentElement.after(status);
  const button = document.createElement("button");
  button.type = "button";
  button.id = "followStory";
  link.replaceWith(button);
  function load() {
    const entries = JSON.parse(localStorage.getItem(key) || "[]");
    if (!Array.isArray(entries)) throw new Error("Invalid history");
    return entries.filter(r => Array.isArray(r) && typeof r[0] === "string");
  }
  function match(rows) {
    const exact = rows.find(r => r[3]?.path === path || r[0] === "story:" + path);
    if (exact) return exact;
    const hits = rows.filter(r => {
      const links = r[1] === null ? r[2] : r[2] === true && !r[3] ? r[1] : null;
      return Array.isArray(links) && new Set(links.filter(u => urls.has(u))).size >= 2;
    });
    return hits.length === 1 ? hits[0] : undefined;
  }
  function paint(active, failed = false) {
    button.setAttribute("aria-pressed", String(active));
    button.textContent = active ? (en ? "Following · Undo" : "已追踪 · 取消") :
      (en ? "Follow this story" : "追踪这件事");
    status.textContent = failed
      ? (en ? "Could not save. Check browser storage and try again." : "未能保存更改，请检查浏览器存储后重试。")
      : active ? (en ? "Saved on this device. " : "已保存在本机。")
      : (en ? "Saved on this device only." : "追踪记录仅保存在本机。");
    if (active && !failed) {
      const back = document.createElement("a");
      back.href = following.href;
      back.textContent = en ? "Check My Brief for updates →" : "到「我的早报」查看后续 →";
      status.append(back);
    }
  }
  function refresh() {
    try { paint(match(load())?.[2] === true); }
    catch { paint(false, true); }
  }
  button.addEventListener("click", e => {
    if (!e.isTrusted) return;
    if (button.getAttribute("aria-pressed") !== "true") window.sbPulse?.("watch_updates", "story_follow_entry");
    try {
      const rows = load();
      const prev = match(rows);
      const remove = prev?.[2] === true;
      if (prev) rows.splice(rows.indexOf(prev), 1);
      if (remove) rows.push([prev[0], null, prev[1]]);
      else rows.push(["story:" + path, [...urls], true, {path, title, urls:[...urls]}]);
      while (rows.length > 160) {
        const i = rows.findIndex(row => row[2] !== true);
        if (i === -1) throw new Error("Follow limit reached");
        rows.splice(i, 1);
      }
      localStorage.setItem(key, JSON.stringify(rows));
      paint(!remove);
      window.sbPulse?.("watch_updates", remove ? "story_unfollow" : "story_follow");
    } catch (err) {
      paint(button.getAttribute("aria-pressed") === "true", true);
      if (err?.message === "Follow limit reached") {
        status.textContent = en ? "Following 160 stories. Unfollow one first." : "已追踪 160 个事件，请先取消一项。";
      }
      window.sbPulse?.("watch_updates", "story_save_failed");
    }
  });
  refresh();
  window.addEventListener("storage", e => { if (!e.key || e.key === key) refresh(); });
  window.addEventListener("pageshow", refresh);
})();
