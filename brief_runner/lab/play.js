// Local, title-only approximation of news_dedup_engine.py. No translation,
// article leads, centroid re-clustering or network access is required.
function groupHeadlines(raw) {
  if (raw.length > 65000) return { error: "size" };
  const rows = raw.split(/\r\n?|\n/).map((text, i) => ({ line: i + 1, title: text.trim() })).filter(row => row.title);
  const n = rows.length;
  if (n < 2 || n > 100) return { error: "count" };
  const long = rows.find(row => [...row.title].length > 300);
  if (long) return { error: "length", line: long.line };

  const stop = new Set("in is are this on at the a an to by from for after of and as new it be how with has up says said will its what why their they do news today over off again own more or you into without out take under reports now".split(" "));
  const df = new Map();
  function describe({ title }) {
    const clean = title.normalize("NFKC").replace(/(\d),(?=\d{3}\b)/g, "$1").toLowerCase();
    const subject = {};
    const month = clean.match(/^([a-z0-9\p{Script=Han}]{2,12}?)(?:\(\d{4,6}\))?\s*(1[0-2]|0?[1-9])\s*月(?:合并)?营收/u);
    if (month) subject.revenue = month[1] + ":" + Number(month[2]);
    const price = clean.match(/^(?:现货)?(黄金|白银|比特币|以太坊|以太币|[a-z]{2,8})\s*(突破|跌破|站上|跌至|升至)\s*(\d+(?:\.\d+)?)/);
    if (price) {
      const asset = ({ 比特币: "btc", 以太坊: "eth", 以太币: "eth" })[price[1]] || price[1];
      subject.quote = asset + price[2] + price[3];
    }
    const stock = clean.match(/^([a-z][a-z0-9.-]*)(?:\(([a-z][a-z0-9.-]*)\))?\s*股票盘中/);
    if (stock) subject.quote = stock[2] || stock[1];
    const product = clean.match(/\b(nano banana|pixel|iphone|ipad|ios|gpt|chatgpt|airpods|apple watch|gemini minis|claude (?:code|opus|sonnet|haiku))\b(?:[ -]*(\d+(?:\.\d+)*)(?:\s+(pro|mini|ultra))?)?/);
    if (product) {
      subject.product = product[1] === "chatgpt" ? "gpt" : product[1];
      if (product[2]) subject.version = product[2] + (product[3] || "");
      if (/上手|实测|教程|\b(hands[- ]on|review|how to)\b/.test(clean)) subject.story = "review";
      else if (/推出|开放|发布|launch|unveil|introduc/.test(clean)) subject.story = "launch";
    }
    if (/\bminis\b/.test(clean) && /google|谷歌|gemini/.test(clean)) subject.product = "gemini minis";
    if (/\b(ai agents?|virtual co-workers?)\b|工作助手|ai\s*(助手|同事|代理)/.test(clean)) subject.kind = "agent";
    else if (/image (model|generat|edit)|图像(生成|模型)|[修改]图|拆图层/.test(clean)) subject.kind = "image";

    const names = new Set((title.match(/\b[A-Z][a-zA-Z]{2,}\b/g) || []).map(word => word.toLowerCase()));
    const tf = new Map();
    for (const token of clean.match(/[\p{Script=Han}]+|[a-z]+\d*|\d+(?:\.\d+)?/gu) || []) {
      if (stop.has(token)) continue;
      const add = key => tf.set(key, (tf.get(key) || 0) + 1);
      if (/\p{Script=Han}/u.test(token)) {
        const chars = [...token];
        for (let j = 1; j < chars.length; j++) add(chars[j-1] + chars[j]);
      } else {
        add(token);
      }
    }
    for (const term of tf.keys()) df.set(term, (df.get(term) || 0) + 1);
    return { clean, tf, subject, names };
  }

  const docs = rows.map(describe);
  for (const doc of docs) {
    let norm = 0;
    for (const [term, freq] of doc.tf) {
      const weight = Math.log1p(freq) * Math.log1p((n + 1) / (df.get(term) + 0.5));
      doc.tf.set(term, weight);
      norm += weight * weight;
    }
    doc.norm = Math.sqrt(norm);
  }
  function similarity(a, b) {
    for (const key of Object.keys(a.subject)) {
      if (b.subject[key] && b.subject[key] !== a.subject[key]) return -1;
    }
    if (a.clean === b.clean) return 1;
    if (!a.norm || !b.norm) return 0;
    let dot = 0;
    for (const [token, weight] of a.tf) dot += weight * (b.tf.get(token) || 0);
    let sim = dot / (a.norm * b.norm);
    // Weight a pair of matching names more than a shared company alone.
    let common = 0;
    for (const word of a.names) if (a.tf.has(word) && b.names.has(word)) common++;
    if (common >= 2 && sim >= 0.05) sim = Math.min(1, sim + 0.16);
    const family = a.subject.product;
    if (family && family === b.subject.product && (family === "gemini minis" ||
        (a.subject.version && a.subject.version === b.subject.version))) {
      if ((a.subject.story === "review") !== (b.subject.story === "review")) return -1;
      if (/[\u4e00-\u9fff]/.test(a.clean + b.clean)) sim = Math.max(sim, 0.55);
    }
    return sim;
  }
  const scores = docs.map((a, i) => docs.map((b, j) => j > i ? similarity(a, b) : 0));
  // Complete conflict veto, then average linkage with a density floor. At 100
  // rows or fewer we can recompute each candidate from the pair table.
  const clusters = docs.map((_, i) => [i]);
  function link(left, right) {
    let sum = 0, edges = 0;
    for (const a of left) for (const b of right) {
      const score = scores[Math.min(a,b)][Math.max(a,b)];
      if (score < 0) return -1;
      sum += score;
      if (score >= 0.105) edges++;
    }
    const pairs = left.length * right.length;
    return edges / pairs >= 0.55 ? sum / pairs : -1;
  }
  while (clusters.length > 1) {
    let best = 0.18, to = 0, from = -1;
    for (let i = 0; i < clusters.length; i++) {
      for (let j = i + 1; j < clusters.length; j++) {
        const score = link(clusters[i], clusters[j]);
        if (score > best) { best = score; to = i; from = j; }
      }
    }
    if (from === -1) break;
    clusters[to].push(...clusters.splice(from, 1)[0]);
  }

  const groups = clusters.map(ids => {
    const counts = new Map();
    for (const i of ids) for (const key of docs[i].tf.keys()) counts.set(key, (counts.get(key) || 0) + 1);
    const shared = [...counts].filter(([, count]) => count > 1)
      .sort((a,b) => b[1] - a[1]).slice(0, 5).map(([key]) => key);
    const members = ids.sort((a,b) => a - b).map(i => rows[i]);
    return { members, shared };
  });
  return { engine: "signal-brief-browser-v1", count: n, groups };
}

if (typeof document !== "undefined") {
  const $ = id => document.getElementById(id);
  const t = (zh, en) => document.documentElement.lang === "en" ? en : zh;
  const titles = $("titles");
  const samples = document.querySelectorAll("[data-sample]");
  const pulse = action => window.sbPulse?.("tool_use", action);
  // Compare locally so reordering or combining archived samples doesn't count
  // as trying a new headline. Only fixed event names go to analytics.
  const key = title => title.normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ");
  const sampleTitles = new Set();
  let report;
  // A sample click must not destroy pasted work. Keep at most one draft,
  // in memory for this page only, and drop it on an explicit clear.
  let draft = "";
  function reset(sample) {
    report = null;
    $("groups").replaceChildren();
    $("results").hidden = true;
    $("error").textContent = "";
    titles.removeAttribute("aria-invalid");
    $("own").hidden = !sample || !!draft;
    $("restore").hidden = !sample || !draft;
    $("txt").disabled = !titles.value.trim();
    for (const button of samples) button.setAttribute("aria-pressed", String(button === sample));
  }
  for (const button of samples) {
    const text = $("data-" + button.dataset.sample).content.textContent;
    for (const title of text.split("\n")) sampleTitles.add(key(title));
    button.onclick = () => {
      titles.value = text;
      reset(button);
    };
  }
  titles.oninput = () => {
    draft = titles.value;
    reset();
  };
  $("restore").onclick = () => {
    titles.value = draft;
    reset();
    titles.focus();
  };
  $("own").disabled = false;
  $("own").onclick = $("clear").onclick = () => {
    draft = titles.value = "";
    reset();
    titles.focus();
  };
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    $("copy-commands").hidden = false;
    $("copy-commands").onclick = async () => {
      try {
        await navigator.clipboard.writeText($("commands").textContent);
        $("copy-status").textContent = t("已复制", "Copied");
      } catch {
        $("copy-status").textContent = t("请手动复制上方命令。", "Select the commands above to copy manually.");
      }
    };
  }
  function save(filename, data, type) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([data], {type}));
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }
  function node(tag, value, parent) {
    const el = document.createElement(tag);
    el.textContent = value;
    parent.append(el);
    return el;
  }
  $("run").disabled = $("txt").disabled = false;
  $("txt").onclick = () => {
    save("headlines.txt", titles.value, "text/plain;charset=utf-8");
    pulse("dedup_play_text");
  };
  $("zip").onclick = () => pulse("dedup_play_zip");
  $("json").onclick = () => {
    if (!report) return;
    save("groups.json", JSON.stringify(report, null, 2), "application/json");
    pulse("dedup_play_export");
  };
  $("run").onclick = () => {
    const result = groupHeadlines(titles.value);
    if (result.error) {
      const line = result.line;
      $("error").textContent = {
        count: t("请输入 2–100 条标题。", "Enter 2–100 headlines."),
        length: t("第 " + line + " 行超过 300 个字符。", "Line " + line + " exceeds 300 characters."),
        size: t("输入内容太长，请分批处理。", "Too much text. Try a smaller batch.")
      }[result.error];
      titles.setAttribute("aria-invalid", "true");
      titles.focus();
      return;
    }
    report = result;
    const count = report.groups.length;
    $("summary").textContent = t(report.count + " 条标题，分为 " + count + " 组",
      report.count + " headlines in " + count + (count === 1 ? " group" : " groups"));
    const groups = $("groups");
    groups.replaceChildren();
    for (const [i, {members, shared}] of report.groups.entries()) {
      const cluster = node("section", "", groups);
      cluster.className = "cluster";
      node("h3", t("第 " + (i+1) + " 组 · " + members.length + " 条",
        "Group " + (i+1) + " · " + members.length + (members.length === 1 ? " headline" : " headlines")), cluster);
      if (shared.length) {
        node("p", t("重复出现的词或数字　", "Repeated terms and numbers · ") + shared.join(" · "), cluster).className = "why";
      }
      const list = node("ul", "", cluster);
      for (const member of members) {
        const item = node("li", "", list);
        node("span", "#" + member.line, item);
        node("bdi", member.title, item);
      }
    }
    $("results").hidden = false;
    $("summary").focus({preventScroll:true});
    $("summary").scrollIntoView({block: "start"});
    const custom = report.groups.some(g => g.members.some(m => !sampleTitles.has(key(m.title))));
    pulse(custom ? "dedup_play_custom" : "dedup_play_run");
  };
}
