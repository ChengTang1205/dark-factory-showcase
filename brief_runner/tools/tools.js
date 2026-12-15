"use strict";

const toolsEnglish = typeof location !== "undefined" && new URLSearchParams(location.search).get("lang") === "en";

function toolText(zh, en) {
  return toolsEnglish ? en : zh;
}

function updateLangSwitch() {
  const toggle = document.getElementById("lang-switch");
  if (!toggle) return;
  const url = new URL(location.href);
  if (toolsEnglish) url.searchParams.delete("lang");
  else url.searchParams.set("lang", "en");
  toggle.href = url.pathname + url.search + url.hash;
  toggle.textContent = toolsEnglish ? "中文" : "English";
  toggle.setAttribute("aria-label", toolsEnglish ? "切换为中文界面" : "Switch to English");
}

function applyEnglishTools() {
  document.documentElement.lang = "en";
  for (const node of document.querySelectorAll("[data-en]")) {
    // Translate only the leading text so nested controls and result values stay in place.
    if (node.tagName === "OPTGROUP") node.label = node.dataset.en;
    else if (node.matches(".brand")) node.textContent = node.dataset.en;
    else if (node.firstChild?.nodeType === Node.TEXT_NODE) node.firstChild.nodeValue = node.dataset.en;
  }
  document.title = document.querySelector("h1").textContent + " | Signal Brief";
  document.querySelector('meta[name="description"]').content = document.querySelector(".intro").textContent;
  for (const link of document.links) {
    if (link.id === "lang-switch") continue;
    const url = new URL(link.href);
    if (url.origin !== location.origin || link.getAttribute("href").startsWith("#")) continue;
    if (link.matches(".compare-news a") && /\/stories\/\d{4}-\d{2}-\d{2}\/[A-Za-z0-9_-]+\/$/.test(url.pathname)) {
      url.pathname = url.pathname.replace(/\/stories\/(?=\d{4}-)/, "/en/stories/");
    } else {
      url.searchParams.set("lang", "en");
    }
    link.href = url.href;
  }
  const language = document.querySelector('#compare input[name="lang"]');
  if (language) language.disabled = false;
}

function shareToolUrl(href, english) {
  const url = new URL(href);
  url.search = "?utm_source=tools_share";
  url.hash = "";
  if (english) url.searchParams.set("lang", "en");
  return url;
}

function projectBalance(initial, deposit, annual, years, timing) {
  const factor = (1 + annual / 100) ** (1 / 12);
  const history = [];
  let balance = initial;
  for (let year = 1; year <= years; year++) {
    for (let month = 0; month < 12; month++) {
      if (timing === "start") balance += deposit;
      balance *= factor;
      if (timing === "end") balance += deposit;
    }
    history.push({ year, balance, cost: initial + year * 12 * deposit });
  }
  return history;
}

function normalizeSymbols(value) {
  const parts = value.trim().toUpperCase().split(/[,\s，]+/).filter(Boolean);
  const symbols = [...new Set(parts)];
  if (symbols.length < 2 || symbols.length > 4) return "";
  if (symbols.some(symbol => !/^[A-Z0-9^][A-Z0-9.^=-]{0,19}$/.test(symbol))) return "";
  return symbols.join(",");
}

function validateSymbols(input) {
  const symbols = normalizeSymbols(input.value);
  input.setCustomValidity(symbols ? "" : toolText("请输入 2 至 4 个不同的有效代码，例如 NVDA, TSM。", "Enter two to four different symbols, e.g. NVDA, TSM."));
  if (!input.reportValidity()) return false;
  input.value = symbols;
  return true;
}

function showProjection(form) {
  const valid = form.checkValidity();
  document.getElementById("invalid").hidden = valid;
  document.getElementById("outcome").hidden = !valid;
  if (!valid) return;
  const fields = form.elements;
  const history = projectBalance(
    fields.initial.valueAsNumber, fields.deposit.valueAsNumber,
    fields.annual.valueAsNumber, fields.years.valueAsNumber, fields.timing.value
  );
  const last = history.at(-1);
  const fmt = new Intl.NumberFormat(toolText("zh-CN", "en-US"), {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const amount = n => fmt.format(Math.abs(n) < 0.005 ? 0 : n);
  document.getElementById("term").textContent = toolText(`第 ${last.year} 年末余额`, `Balance at the end of year ${last.year}`);
  document.getElementById("balance").textContent = amount(last.balance);
  document.getElementById("cost").textContent = amount(last.cost);
  document.getElementById("gain").textContent = amount(last.balance - last.cost);
  const plot = document.getElementById("plot");
  const rows = document.getElementById("rows");
  const max = Math.max(...history.map(row => Math.max(row.cost, row.balance))) || 1;
  plot.replaceChildren();
  rows.replaceChildren();
  for (const {year, cost, balance} of history) {
    const bar = document.createElement("div");
    bar.style.setProperty("--balance", (100 * balance / max) + "%");
    bar.style.setProperty("--cost", (100 * cost / max) + "%");
    bar.title = toolText(
      `第 ${year} 年 · 余额 ${amount(balance)} · 投入 ${amount(cost)}`,
      `Year ${year} · Balance ${amount(balance)} · Contributions ${amount(cost)}`
    );
    plot.append(bar);
    const row = rows.insertRow();
    for (const value of [year, amount(cost), amount(balance)]) {
      row.insertCell().textContent = value;
    }
  }
}

// The quotes Worker may append an intraday price to its monthly bars.
// Requiring a consecutive series ending last month also rejects stale data.
function monthlyPurchases(data, symbol, months, deposit, now = new Date()) {
  if (!data.ok || data.symbol !== symbol || data.interval !== "1mo" || !Array.isArray(data.series)) {
    throw new Error("monthly data unavailable");
  }
  const calendar = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit",
  });
  function monthIndex(date) {
    const [month, year] = calendar.format(date).split("/").map(Number);
    return year * 12 + month - 1;
  }
  const end = monthIndex(now);
  const prices = new Map();
  for (const {t, c} of data.series) {
    if (!Number.isFinite(t) || !Number.isFinite(c) || c <= 0) continue;
    const index = monthIndex(new Date(t * 1000));
    if (!prices.has(index) || t > prices.get(index).t) prices.set(index, {t, c});
  }
  const history = [];
  let shares = 0;
  for (let index = end - months; index < end; index++) {
    const price = prices.get(index)?.c;
    if (!price) throw new Error("missing monthly close");
    shares += deposit / price;
    const month = Math.floor(index / 12) + "-" + String(index % 12 + 1).padStart(2, "0");
    history.push({month, price, value: shares * price});
  }
  return history;
}

function initBacktest(form, base) {
  document.getElementById("history-link").hidden = false;
  document.getElementById("history").hidden = false;
  const result = document.getElementById("historical-result");
  const status = document.getElementById("historical-status");
  const button = form.querySelector("button");
  const fields = form.elements;
  const fmt = new Intl.NumberFormat(toolText("zh-CN", "en-US"), {minimumFractionDigits: 2, maximumFractionDigits: 2});
  let pending;
  form.addEventListener("input", () => {
    pending?.abort();
    pending = null;
    result.hidden = true;
    button.disabled = false;
    status.textContent = toolText("参数已更改，请重新运行回测。", "Inputs changed. Run the backtest again.");
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    pending?.abort();
    const controller = new AbortController();
    pending = controller;
    const timer = setTimeout(() => controller.abort(), 12000);
    const symbol = fields.symbol.value;
    const deposit = fields.deposit.valueAsNumber;
    const months = Number(fields.months.value);
    result.hidden = true;
    status.textContent = toolText("正在查询历史月线…", "Loading monthly prices…");
    button.disabled = true;
    try {
      const url = new URL(base.replace(/\/$/, "") + "/history");
      url.searchParams.set("symbol", symbol);
      url.searchParams.set("range", "max");
      const response = await fetch(url, {signal: controller.signal});
      if (!response.ok) throw new Error("quotes unavailable");
      const rows = monthlyPurchases(await response.json(), symbol, months, deposit);
      if (pending !== controller || controller.signal.aborted) return;
      const final = rows.at(-1);
      const cost = deposit * months;
      const gain = final.value - cost;
      status.textContent = toolText(
        `${symbol} · ${rows[0].month} 至 ${final.month} · 共 ${months} 次买入`,
        `${symbol} · ${rows[0].month} to ${final.month} · ${months} purchases`
      );
      document.getElementById("market-value").textContent = fmt.format(final.value);
      document.getElementById("historical-cost").textContent = fmt.format(cost);
      document.getElementById("historical-gain").textContent = fmt.format(Math.abs(gain) < 0.005 ? 0 : gain);
      const purchases = document.getElementById("purchases");
      purchases.replaceChildren();
      for (const row of rows) {
        const tr = purchases.insertRow();
        for (const value of [row.month, fmt.format(row.price), fmt.format(row.value)]) {
          tr.insertCell().textContent = value;
        }
      }
      result.hidden = false;
      window.sbPulse?.("tool_use", "dca_history");
    } catch {
      if (pending === controller) status.textContent = toolText("暂时无法取得连续完整月线，请缩短期限、更换标的或稍后重试。", "Monthly data is incomplete. Try a shorter period, another symbol or retry later.");
    } finally {
      clearTimeout(timer);
      if (pending === controller) button.disabled = false;
    }
  });
}

function initComparison(panel) {
  const buttons = [...panel.querySelectorAll("[data-period]")];
  const expand = document.getElementById("expand-chart");
  function select(period) {
    if (!buttons.some(b => b.dataset.period === period)) period = "1Y";
    panel.dataset.active = period;
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(button.dataset.period === period));
    }
    for (const result of panel.querySelectorAll("[data-range]")) {
      result.hidden = result.dataset.range !== period;
    }
    if (expand) {
      const link = new URL(expand.href);
      link.searchParams.set("range", period);
      expand.href = link.href;
    }
    document.getElementById("status").textContent = "";
  }
  select(new URL(location.href).searchParams.get("range"));
  for (const button of buttons) {
    button.addEventListener("click", () => {
      const period = button.dataset.period;
      select(period);
      const url = new URL(location.href);
      url.searchParams.set("range", period);
      history.replaceState(history.state, "", url);
      updateLangSwitch();
      window.sbPulse?.("tool_use", "compare_range");
    });
  }
  expand?.addEventListener("click", () => window.sbPulse?.("tool_use", "compare_expand"));
}

function initTools() {
  if (toolsEnglish) applyEnglishTools();
  updateLangSwitch();
  const backtest = document.getElementById("backtest");
  if (backtest && window.SIGNAL_QUOTES_BASE) initBacktest(backtest, window.SIGNAL_QUOTES_BASE);
  const comparison = document.getElementById("comparison");
  if (comparison) initComparison(comparison);
  const compare = document.getElementById("compare");
  if (compare) {
    const input = compare.elements.compare;
    input.addEventListener("input", () => input.setCustomValidity(""));
    compare.addEventListener("submit", event => {
      if (!validateSymbols(input)) {
        event.preventDefault();
        return;
      }
      window.sbPulse?.("tool_use", "stock_compare");
    });
  }
  const calculator = document.getElementById("calculator");
  if (calculator) {
    calculator.addEventListener("input", () => showProjection(calculator));
    calculator.addEventListener("submit", event => {
      event.preventDefault();
      showProjection(calculator);
      window.sbPulse?.("tool_use", calculator.dataset.tool);
    });
    showProjection(calculator);
  }
  document.getElementById("copy").addEventListener("click", async () => {
    const url = shareToolUrl(location.href, toolsEnglish);
    if (comparison) {
      url.searchParams.set("range", comparison.dataset.active);
      url.searchParams.set("view", "chart");
      url.searchParams.set("utm_source", "compare_share");
    }
    const period = compare?.elements.range.value;
    if (period) {
      const input = compare.elements.compare;
      if (!validateSymbols(input)) return;
      url.searchParams.set("range", period);
      if (input.type === "text") url.searchParams.set("symbols", input.value);
    }
    try {
      await navigator.clipboard.writeText(url.href);
      document.getElementById("status").textContent = toolText("链接已复制", "Link copied");
      window.sbPulse?.("brief_share", comparison ? "compare_link" : "tools_link");
    } catch {
      window.prompt(toolText("复制本页链接", "Copy page link"), url.href);
    }
  });
  if (compare) {
    const params = new URL(location.href).searchParams;
    const symbols = params.get("symbols");
    if (symbols && symbols.length <= 64 && compare.elements.compare.type === "text" && normalizeSymbols(symbols)) {
      compare.elements.compare.value = normalizeSymbols(symbols);
    }
    const range = params.get("range");
    const select = compare.elements.range;
    if (Array.from(select.options).some(o => o.value === range)) select.value = range;
  }
}

if (typeof document !== "undefined") initTools();
