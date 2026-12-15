(() => {
  "use strict";

  const english = new URLSearchParams(location.search).get("lang") === "en";
  const links = document.querySelectorAll("[data-case]");
  const cases = document.querySelectorAll(".case");
  const command = document.getElementById("command");
  const status = document.getElementById("status");
  const language = document.getElementById("language");
  const translations = {
    revenue: [
      "Revenue reports", "One month, 14 companies",
      "These headlines all report November revenue. The engine checks the issuer and month to keep different companies separate.",
    ],
    models: [
      "Bilingual AI news", "Two product launches and a hands-on review",
      "Find the English and Chinese coverage of Nano Banana 3 and Gemini Minis. See how the review is handled alongside launch stories.",
    ],
    markets: [
      "Market alerts", "Multiple assets crossing price thresholds",
      "Prices can be written as 1,500 or 1500. Check which Bitcoin and Ethereum headlines describe the same price moves.",
    ],
    merger: [
      "Merger talks", "Seven headlines on one merger negotiation",
      "Some stories focus on valuation, others on share prices. Company names and transaction terms help link them.",
    ],
  };

  function translatePage() {
    document.documentElement.lang = "en";
    document.title = "News deduplication lab | Signal Brief";
    language.textContent = "中文";
    for (const node of document.querySelectorAll("[data-en]")) node.textContent = node.dataset.en;
    for (const link of links) link.textContent = translations[link.dataset.case][0];
    for (const panel of cases) {
      const [, heading, note] = translations[panel.id];
      panel.querySelector("h2").textContent = heading;
      panel.querySelector(".note").textContent = note;
      const caption = panel.querySelector(".caption");
      caption.textContent = caption.textContent.replace("归档", "archive").replace("条标题", "headlines");
      panel.querySelector(".modes").setAttribute("aria-label", "Group headlines by");
      for (const button of panel.querySelectorAll("[data-mode]")) {
        const name = button.dataset.mode === "original" ? "Archive" : "Replay";
        const count = button.querySelector("b").textContent;
        button.textContent = name + " · " + count + (count === "1" ? " group" : " groups");
      }
      for (const counter of panel.querySelectorAll(".count")) {
        counter.firstChild.textContent = counter.firstChild.textContent.replace("组", "Group");
        const label = counter.querySelector("span");
        const count = parseInt(label.textContent, 10);
        label.textContent = count + (count === 1 ? " title" : " titles");
      }
    }
  }

  function selectCase(key) {
    const current = Array.from(cases).find(panel => panel.id === key) || cases[0];
    for (const panel of cases) panel.hidden = panel !== current;
    for (const link of links) {
      if (link.dataset.case === current.id) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    const url = new URL(location.href);
    url.searchParams.set("lang", english ? "zh" : "en");
    url.hash = current.id;
    language.href = url.href;
    command.textContent = "python3 signal-brief-dedup.zip --example " + current.id;
    status.textContent = "";
  }

  if (english) translatePage();
  selectCase(location.hash.slice(1));
  document.documentElement.classList.add("ready");

  for (const link of links) {
    link.addEventListener("click", event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (link.hash !== location.hash) history.pushState(null, "", link.hash);
      selectCase(link.dataset.case);
      window.sbPulse?.("tool_use", "dedup_example");
    });
  }
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#download") selectCase(location.hash.slice(1));
  });

  for (const panel of cases) {
    const buttons = panel.querySelectorAll("[data-mode]");
    for (const button of buttons) {
      button.addEventListener("click", () => {
        for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
        for (const result of panel.querySelectorAll("[data-result]")) {
          result.hidden = result.dataset.result !== button.dataset.mode;
        }
        window.sbPulse?.("tool_use", "dedup_example");
      });
    }
  }

  document.getElementById("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(command.textContent);
      status.textContent = english ? "Copied." : "命令已复制。";
      window.sbPulse?.("tool_use", "dedup_copy");
    } catch {
      const selection = window.getSelection();
      selection?.selectAllChildren(command);
      status.textContent = english ? "Copy the selected text manually." : "请手动复制选中的命令。";
    }
  });

  for (const link of document.querySelectorAll("a[download]")) {
    link.addEventListener("click", () => {
      window.sbPulse?.("tool_use", "dedup_download");
      document.getElementById("labStar").hidden = false;
    });
  }
})();
