(() => {
  "use strict";

  const english = document.documentElement.lang === "en";
  const language = document.getElementById("language");
  const requested = new URLSearchParams(location.search).get("lang");
  // Old links used the query for language and a fragment to select the case.
  if (requested === (english ? "zh" : "en")) {
    const other = new URL(language.href);
    other.search = location.search;
    other.searchParams.delete("lang");
    other.hash = location.hash;
    location.replace(other.href);
    return;
  }

  const panels = [...document.querySelectorAll(".case")];
  const command = document.getElementById("command");
  const status = document.getElementById("status");
  const star = document.getElementById("labStar");

  function selectLegacyCase() {
    if (panels.length === 1) return;
    const current = panels.find(panel => location.hash === "#" + panel.id) || panels[0];
    for (const panel of panels) panel.hidden = panel !== current;
    for (const link of document.querySelectorAll("[data-case]")) {
      if (link.dataset.case === current.id) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    command.textContent = "python3 signal-brief-dedup.zip --example " + current.id;
    // Preserve the active case for older hash-based links as well as permalinks.
    document.getElementById("playCase").search = "?sample=" + current.id;
    language.hash = current.id;
    status.textContent = "";
  }
  selectLegacyCase();
  document.documentElement.classList.add("ready");
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#download") selectLegacyCase();
  });

  for (const link of document.querySelectorAll("[data-case]")) {
    link.addEventListener("click", () => window.sbPulse?.("tool_use", "dedup_example"));
  }
  for (const panel of panels) {
    const buttons = panel.querySelectorAll("[data-mode]");
    for (const button of buttons) {
      button.addEventListener("click", () => {
        if (button.getAttribute("aria-pressed") === "true") return;
        for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
        for (const result of panel.querySelectorAll("[data-result]")) {
          result.hidden = result.dataset.result !== button.dataset.mode;
        }
        panel.querySelector(".actions").after(star);
        star.hidden = false;
        window.sbPulse?.("tool_use", "dedup_example");
      });
    }
    panel.querySelector(".share").addEventListener("click", async () => {
      // Construct the public permalink from scratch, never copying private query parameters.
      const url = new URL(panel.dataset.permalink, location.href);
      url.search = "?utm_source=dedup_share";
      const feedback = panel.querySelector(".feedback");
      const manual = panel.querySelector(".manual");
      manual.hidden = true;
      try {
        await navigator.clipboard.writeText(url.href);
        feedback.textContent = english ? "Case link copied." : "案例链接已复制。";
        window.sbPulse?.("brief_share", "dedup_link");
      } catch {
        manual.value = url.href;
        manual.hidden = false;
        manual.focus();
        manual.select();
        feedback.textContent = english ? "Copy the selected link." : "请手动复制选中的链接。";
      }
    });
  }

  document.getElementById("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(command.textContent);
      status.textContent = english ? "Copied." : "命令已复制。";
      status.after(star);
      window.sbPulse?.("tool_use", "dedup_copy");
    } catch {
      window.getSelection()?.selectAllChildren(command);
      status.textContent = english ? "Copy the selected text manually." : "请手动复制选中的命令。";
    }
  });

  for (const link of document.querySelectorAll("a[download]")) {
    link.addEventListener("click", () => {
      window.sbPulse?.("tool_use", "dedup_download");
      document.getElementById("download").append(star);
      star.hidden = false;
    });
  }
})();
