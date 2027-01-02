import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../brief_runner/lab/play.js", import.meta.url), "utf8");
const archive = JSON.parse(readFileSync(new URL("./fixtures/dedup_top10_2026_12.json", import.meta.url), "utf8"));
const group = runInNewContext(script + "\ngroupHeadlines");
const ids = text => Array.from(group(text).groups, g => Array.from(g.members, m => m.line));

test("synthetic Chinese financial reports agree on issuer and period boundaries", () => {
  const pairs = JSON.parse(readFileSync(new URL("./fixtures/financial_headlines.json", import.meta.url), "utf8"));
  assert.equal(pairs.length, 8);
  for (const { name, titles, expected_groups } of pairs) {
    const expected = expected_groups === 2 ? [[1], [2]] : [[1, 2]];
    assert.deepEqual(ids(titles.join("\n")), expected, name);
    assert.deepEqual(ids([...titles].reverse().join("\n")), expected, name);
  }
  assert.deepEqual(ids("远海科技（1234）2026年第一季度净利润增长20%\n远海科技2026年第1季度净利润增长20%"), [[1, 2]]);
  assert.deepEqual(ids("远海科技2026年前三季度营业收入增长20%\n远海科技2026年第三季度营业收入增长20%"), [[1], [2]]);
});

test("four archived title sets preserve issuers, bilingual products, market levels and merger coverage", () => {
  const sample = (day, ranks) => ranks.flatMap(r => archive["2026-12-" + day].ranks[r].titles).join("\n");
  assert.deepEqual(ids(sample("08", [3])), Array.from({length: 14}, (_, i) => [i + 1]));
  assert.deepEqual(ids(sample("08", [2])), [[1,2,3,4,5,6,7]]);
  assert.deepEqual(ids(sample("09", [8])), [[1],[2],[3],[4,5],[6,7],[8],[9]]);
  assert.deepEqual(ids(sample("09", [6,7,110,240])), [[1,2,3,4,5],[6,7,8,9,10],[11]]);
});

test("limits prevent oversized work and preserve original line numbers", () => {
  assert.equal(group("\n \n One").error, "count");
  assert.equal(group("text\n".repeat(101)).error, "count");
  assert.equal(group("text\n".repeat(100)).groups.length, 1);
  assert.equal(group("x\n\n" + "大".repeat(301)).line, 3);
  assert.equal(group("\n".repeat(65001)).error, "size");
  assert.deepEqual(ids("\r\n Example news \n\nEXAMPLE NEWS\r\n 新闻文本"), [[2,4],[5]]);
});

test("title-only grouping rejects conflicting announcements, including indirect matches", () => {
  const text = "Studio launches iPhone 19 in Paris\nStudio launches in Paris\nStudio launches iPhone 18 in Paris";
  assert.ok(!ids(text).some(lines => lines.includes(1) && lines.includes(3)));
  assert.deepEqual(ids("比特币突破100,000美元\n比特币突破110,000美元"), [[1],[2]]);
});

function playground(navigator = {}, search = "", options = {}) {
  const nodes = {}, events = [], downloads = [];
  const element = () => ({
    children: [], append(child) { this.children.push(child); },
    replaceChildren() { this.children.length = 0; },
    setAttribute(name, value) { this[name] = value; }, getAttribute(name) { return this[name]; },
    removeAttribute(name) { delete this[name]; }, focus() {}, scrollIntoView() {}, click() {},
    before(child) { this.above = child; }, after(child) { this.below = child; },
    set innerHTML(_) { throw Error("unsafe rendering"); }
  });
  const samples = ["merger", "markets"].map((sample, i) => {
    const textContent = i ? "黄金突破前高\n白银突破前高" : "Merger talks fail\nShares slide";
    nodes["data-" + sample] = { content: { textContent } };
    return { ...element(), dataset: { sample }, "aria-pressed": String(!i) };
  });
  if (options.edition) {
    nodes["data-edition"] = {content:{textContent:"Alpha new phone\nRetail Q3\nAlpha phone\nQ3 retail sales"}};
    samples.push({...element(), dataset:{sample:"edition"}, "aria-pressed":"false"});
  }
  if (options.contrast) {
    nodes["data-contrast"] = {content:{textContent:"星屿科技本周没有发布新一代激光雷达\n星屿科技本周发布新一代激光雷达"}};
    samples.push({...element(), dataset:{sample:"contrast"}, "aria-pressed":"false"});
  }
  if (options.issuer) {
    nodes["data-issuer"] = {content:{textContent:options.issuer}};
    samples.push({...element(), dataset:{sample:"issuer"}, "aria-pressed":"false"});
  }
  if (options.quick) {
    const models = ["6","7","110","240"].flatMap(r => archive["2026-12-09"].ranks[r].titles);
    nodes["data-quick"] = {content:{textContent:[2,6,1,7,4,8].map(n => models[n-1]).join("\n")}};
    samples.push({...element(), dataset:{sample:"quick"}, "aria-pressed":"false"});
  }
  nodes.replay = { href: "https://example.test/en/lab/dedup/" };
  nodes.titles = { ...element(), value: nodes["data-merger"].content.textContent };
  if (options.draft) {
    nodes.titles.defaultValue = nodes.titles.value;
    nodes.titles.value = options.draft;
  }
  const listeners = {};
  const document = {
    readyState: options.readyState, visibilityState: options.visibilityState, addEventListener(key, fn) { listeners[key] = fn; },
    documentElement: { lang: options.lang || "en" }, getElementById: id => nodes[id] ??= element(),
    querySelectorAll: () => samples, createElement: element
  };
  runInNewContext(script, {
    document, navigator, URLSearchParams, window: { location: { search, hash:options.hash, pathname:"/lab/play/" },
      history:{replaceState(_a, _b, url) { nodes.replaced=url; }}, sbPulse: (...args) => events.push(args) },
    Blob: class { constructor(data) { downloads.push(data[0]); } },
    URL: { createObjectURL() { return "blob:fake"; } }, setTimeout() {}
  });
  return { nodes, samples, events, downloads, document, listeners };
}

test("live example keeps passive previews, active runs and draft restores separate", () => {
  const {nodes, samples, events, downloads} = playground({}, "?sample=edition", {edition:true});
  assert.equal(nodes["edition-result"].hidden, false);
  assert.equal(nodes["browser-lines"].textContent, nodes["group-lines"].textContent);
  assert.deepEqual(events.map(e => e[1]), ["dedup_play_preview"]);
  nodes.run.onclick();
  assert.equal(events.at(-1)[1], "dedup_play_run");
  nodes.titles.value = "My private draft\nSecond";
  nodes.titles.oninput();
  samples.at(-1).onclick({});
  nodes["edition-save"].onclick();
  assert.equal(downloads[0], nodes["data-edition"].content.textContent);
  assert.ok(events.some(([, t]) => t === "dedup_play_real"));
  nodes.restore.onclick();
  assert.match(nodes.titles.value, /private draft/);
  assert.doesNotMatch(JSON.stringify(events), /private draft/);
});

test("fictional pair toggles negation locally, preserves drafts and counts only explicit runs", () => {
  for (const lang of ["zh-CN", "en"]) {
    const {nodes, samples, events, downloads} = playground({}, "?sample=contrast&private=value", {contrast:true,lang});
    assert.equal(nodes.language.search, "?sample=contrast");
    assert.equal(nodes.replay.href, "https://example.test/en/lab/dedup/");
    assert.equal(nodes["group-lines"].textContent, "[[1],[2]]");
    assert.equal(nodes["quick-note"].hidden, true);
    assert.equal(nodes.wheel.hidden, true);
    assert.equal(nodes["zip-panel"].open, true);
    assert.deepEqual(events, [["tool_use", "dedup_play_preview"]]);
    nodes["contrast-toggle"].onclick();
    assert.equal(nodes["group-lines"].textContent, "[[1,2]]");
    nodes.txt.onclick();
    assert.equal(downloads[0], nodes["data-contrast"].content.textContent.replace("没有",""));
    nodes["contrast-toggle"].onclick();
    assert.equal(nodes["group-lines"].textContent, "[[1],[2]]");
    assert.deepEqual(events.slice(1).map(e => e[1]), ["dedup_play_run","dedup_play_text","dedup_play_run"]);
    nodes.titles.value = "Private\ndraft";
    nodes.titles.oninput();
    assert.equal(nodes.wheel.hidden, false);
    assert.equal(nodes.language.search, "");
    samples.at(-1).onclick({});
    nodes["contrast-toggle"].onclick();
    nodes.restore.onclick();
    assert.equal(nodes.titles.value, "Private\ndraft");
    assert.doesNotMatch(JSON.stringify(events), /Private|draft|星屿/);
    samples[0].onclick({});
    nodes.run.onclick();
    assert.equal(nodes["contrast-example"].hidden, true);
  }
});

test("case links use an allowlisted sample and keep the draft local", () => {
  const { nodes, samples, events } = playground({}, "?sample=markets&other=private");
  assert.match(nodes.titles.value, /黄金/);
  assert.equal(nodes.language.search, "?sample=markets");
  assert.equal(nodes.replay.href, "https://example.test/en/lab/dedup/markets/");
  assert.deepEqual(events, []);
  nodes.run.onclick();
  assert.equal(nodes["replace-sample"].hidden, false);
  nodes["replace-sample"].onclick();
  assert.equal(nodes.titles.value, "");
  nodes.titles.value = "Private\nSecond";
  nodes.titles.oninput();
  assert.equal(nodes.language.search, "");
  assert.equal(nodes.replay.href, "https://example.test/en/lab/dedup/");
  samples[0].onclick();
  nodes.run.onclick();
  nodes["replace-sample"].onclick();
  assert.equal(nodes.titles.value, "Private\nSecond");
  assert.equal(nodes["group-lines"].textContent, "");
  nodes.run.onclick();
  assert.equal(nodes["replace-sample"].hidden, true);
  assert.equal(nodes["group-lines"].textContent, "[[1],[2]]");
  assert.doesNotMatch(JSON.stringify(events), /Private|Second|private/);
  const unknown = playground({}, "?sample=private").nodes;
  assert.match(unknown.titles.value, /Merger/);
  assert.equal(unknown.language.search, "?sample=merger");
  assert.doesNotMatch(unknown.replay.href, /private/);
});

test("invalid inputs send each fixed reason only once and never upload a draft", () => {
  const { nodes, events } = playground();
  for (const value of ["Secret", "Another draft", "Secret\n" + "x".repeat(301), "x".repeat(65001)]) {
    nodes.titles.value = value;
    nodes.titles.oninput();
    nodes.run.onclick();
  }
  assert.deepEqual(events, [
    ["tool_use", "dedup_play_input"], ["tool_use", "dedup_play_invalid_count"],
    ["tool_use", "dedup_play_invalid_length"], ["tool_use", "dedup_play_invalid_size"]
  ]);
});

test("only successful runs with a non-archive title count as custom", () => {
  const { nodes, samples, events } = playground();
  for (const sample of samples) {
    sample.onclick();
    nodes.run.onclick();
  }
  nodes.titles.value = " SHARES   SLIDE \n\n黄金突破前高\nMerger talks fail ";
  nodes.titles.oninput();
  nodes.run.onclick();
  assert.deepEqual(events, [
    ["tool_use", "dedup_play_run"], ["tool_use", "dedup_play_run"],
    ["tool_use", "dedup_play_input"], ["tool_use", "dedup_play_run"]
  ]);
  nodes.clear.onclick();
  samples[0].onclick();
  assert.equal(nodes.own.hidden, false);
  nodes.own.onclick();
  assert.equal(nodes.titles.value, "");
  assert.equal(nodes.txt.disabled, true);
  nodes.titles.value = "Private story";
  nodes.titles.oninput();
  nodes.run.onclick();
  assert.equal(nodes.titles["aria-invalid"], "true");
  assert.deepEqual(events.slice(4), [["tool_use", "dedup_play_invalid_count"]]);
  nodes.titles.value += "\nShares slide";
  nodes.titles.oninput();
  samples[1].onclick();
  assert.equal(nodes.own.hidden, true);
  assert.equal(nodes.restore.hidden, false);
  nodes.restore.onclick();
  assert.equal(nodes.titles.value, "Private story\nShares slide");
  assert.equal(nodes.txt.disabled, false);
  nodes.run.onclick();
  assert.deepEqual(events.slice(5), [["tool_use", "dedup_play_custom"]]);
});

test("copy uses only the two public commands and allows manual fallback", async () => {
  let copied;
  const clipboard = { writeText: text => { copied = text; } };
  const { nodes, events } = playground({ clipboard });
  nodes.titles.value = "Local headline";
  nodes.commands = { textContent: "install\nrun" };
  await nodes["copy-commands"].onclick();
  assert.equal(copied, "install\nrun");
  assert.equal(nodes["copy-status"].textContent, "Copied");
  clipboard.writeText = async () => { throw Error("permission denied"); };
  await nodes["copy-commands"].onclick();
  assert.match(nodes["copy-status"].textContent, /manually/);
  assert.deepEqual(events, [["tool_use", "dedup_play_copy_command"]]);
});

test("rendering and exports handle untrusted titles with no network calls or content in analytics", () => {
  const { nodes, events, downloads } = playground();
  const payload = "<img src=x onerror=alert(1)>";
  nodes.titles.value = payload + "\n" + payload;
  nodes.run.onclick();
  assert.equal(nodes.results.hidden, false);
  nodes.json.onclick();
  nodes.txt.onclick();
  assert.equal(JSON.parse(downloads[0]).engine, "signal-brief-browser-v2");
  assert.equal(JSON.parse(downloads[0]).groups[0].members[0].title, payload);
  assert.equal(downloads[1], nodes.titles.value);
  assert.deepEqual(events, [
    ["tool_use", "dedup_play_custom"],
    ["tool_use", "dedup_play_export"], ["tool_use", "dedup_play_text"]
  ]);
  nodes.titles.oninput();
  assert.equal(nodes.results.hidden, true);
  assert.equal(nodes.groups.children.length, 0);
  nodes.titles.value = "Sample";
  nodes.restore.onclick();
  assert.equal(nodes.titles.value, downloads[1]);
  nodes.clear.onclick();
  nodes.restore.onclick();
  assert.equal(nodes.titles.value, "");
});

test("README opens the requested challenge or a blank editor without running it", () => {
  const demo = playground({}, "?sample=merger&utm_source=github_readme_demo_en");
  assert.match(demo.nodes.challenge.textContent, /deals/);
  assert.equal(demo.nodes.results.hidden, true);
  assert.deepEqual(demo.events, []);
  const own = playground({}, "?mode=own&utm_source=github_readme");
  assert.equal(own.nodes.titles.value, "");
  assert.equal(own.nodes.language.search, "?mode=own");
  assert.equal(own.nodes.challenge.hidden, true);
  assert.equal(own.nodes.txt.disabled, true);
  assert.deepEqual(own.events, []);
});

test("offline and browser guards share the same finance, product and topic boundaries", () => {
  const cases = JSON.parse(readFileSync(new URL("./fixtures/event_boundaries.json", import.meta.url), "utf8"));
  for (const { name, titles, groups } of cases) {
    for (const order of [titles, [...titles].reverse()]) {
      const result = group(order.join("\n"));
      assert.equal(result.groups.length, groups, name);
      assert.deepEqual(Array.from(result.groups).flatMap(g => Array.from(g.members, m => m.title)), order);
    }
  }
});

test("the six real titles preview both clusters without recording a run in either language", () => {
  for (const lang of ["en", "zh-CN"]) {
    const { nodes, samples, events } = playground({}, "?sample=quick&other=private", {quick:true, lang});
    assert.equal(nodes["group-lines"].textContent, "[[1,3,5],[2,4,6]]");
    assert.equal(nodes.summary.textContent, lang === "en" ? "6 headlines in 2 groups" : "6 条标题，分为 2 组");
    assert.deepEqual(nodes.groups.children.map(g=>g.children[0].textContent), ["Nano Banana 3", "Gemini Minis"]);
    assert.equal(nodes.editor.above, nodes.results);
    assert.equal(nodes["quick-note"].hidden, false);
    assert.equal(nodes.language.search, "?sample=quick");
    assert.equal(nodes.replay.href, "https://example.test/en/lab/dedup/models/");
    assert.equal(nodes.results.hidden, false);
    samples.at(-1).onclick();
    assert.deepEqual(events, [["tool_use","dedup_play_preview"]]);
    nodes.run.onclick();
    assert.equal(nodes.editor.below, nodes.results);
    assert.equal(nodes["quick-note"].hidden, true);
    assert.deepEqual(events[1], ["tool_use","dedup_play_run"]);
    nodes["replace-sample"].onclick();
    assert.equal(nodes.titles.value, "");
    nodes.titles.value = "private\nsecond";
    nodes.titles.oninput();
    samples.at(-1).onclick();
    nodes["replace-sample"].onclick();
    assert.equal(nodes.titles.value, "private\nsecond");
    nodes.run.onclick();
    assert.deepEqual(events.slice(2), [["tool_use","dedup_play_input"], ["tool_use","dedup_play_custom"]]);
  }
});

test("deferred preview waits for a visible page, preserves drafts and skips abandoned previews", () => {
  const draft = "private\nsecond";
  const restored = playground({}, "?sample=quick", {quick:true,draft});
  assert.equal(restored.nodes.titles.value, draft);
  assert.deepEqual(restored.events, []);
  for (const dismissed of [true,false]) {
    const {nodes, events, listeners, document} = playground({}, "?sample=quick", {quick:true,readyState:"loading",visibilityState:"hidden"});
    assert.deepEqual(events, []);
    listeners.DOMContentLoaded();
    assert.deepEqual(events, []);
    if (dismissed) nodes["replace-sample"].onclick();
    document.visibilityState = "visible";
    listeners.visibilitychange();
    assert.deepEqual(events, dismissed ? [] : [["tool_use","dedup_play_preview"]]);
  }
});

test("fictional issuer swap changes groups without counting a custom run", () => {
  for (const [lang, issuer] of [
    ["zh-CN","星屿科技2026年第三季度营收增长20%\n远海科技2026年第三季度营收增长20%"],
    ["en","LumenBay reports Q3 2026 revenue up 20%\nOrbitCo reports Q3 2026 revenue up 20%"]
  ]) {
    const {nodes, events} = playground({}, "?sample=issuer", {lang, issuer});
    assert.equal(nodes["group-lines"].textContent, "[[1],[2]]");
    nodes["contrast-toggle"].onclick();
    assert.equal(nodes["group-lines"].textContent, "[[1,2]]");
    nodes["contrast-toggle"].onclick();
    assert.equal(nodes.titles.value, issuer);
    assert.deepEqual(events.map(e => e[1]), ["dedup_play_preview", "dedup_play_run", "dedup_play_run"]);
  }
});

test("story headlines stay local and only altered titles count as a custom run", () => {
  const pair = ["Polymarket bets before US strikes on Cuba", "Polymarket bets before US strikes on Iran"];
  const hash = "#pair=" + encodeURIComponent(JSON.stringify(pair));
  const {nodes, events} = playground({}, "?mode=own", {hash});
  assert.equal(nodes.replaced, "/lab/play/?mode=own");
  assert.equal(nodes.titles.value, pair.join("\n"));
  assert.equal(nodes.language.search, "?mode=own");
  assert.deepEqual(events, []);
  nodes.run.onclick();
  assert.match(nodes["pair-why"].textContent, /strike locations/);
  nodes.titles.value = pair[0] + "\n" + pair[1].replace("Iran","Chile");
  nodes.titles.oninput();
  nodes.run.onclick();
  assert.deepEqual(events, ["dedup_play_run","dedup_play_input","dedup_play_custom"].map(v=>["tool_use",v]));
  const draft = "Private\nwork";
  assert.equal(playground({}, "?mode=own", {hash, draft}).nodes.titles.value, draft);
  for (const value of [null, {}, [1,2], ["","b"], ["a","b","c"], ["a\nb","c"], ["a","b".repeat(201)]]) {
    const invalid = "#pair=" + encodeURIComponent(JSON.stringify(value));
    assert.equal(playground({}, "?mode=own", {hash:invalid}).nodes.titles.value, "");
  }
  assert.equal(playground({}, "?mode=own", {hash:"#pair=%FF"}).nodes.titles.value, "");
});
