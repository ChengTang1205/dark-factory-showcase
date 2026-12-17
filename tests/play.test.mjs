import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../brief_runner/lab/play.js", import.meta.url), "utf8");
const archive = JSON.parse(readFileSync(new URL("./fixtures/dedup_top10_2026_12.json", import.meta.url), "utf8"));
const group = runInNewContext(script + "\ngroupHeadlines");
const ids = text => Array.from(group(text).groups, g => Array.from(g.members, m => m.line));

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

function playground(navigator = {}) {
  const nodes = {}, events = [], downloads = [];
  const element = () => ({
    children: [], append(child) { this.children.push(child); },
    replaceChildren() { this.children.length = 0; },
    setAttribute(name, value) { this[name] = value; },
    removeAttribute(name) { delete this[name]; }, focus() {}, scrollIntoView() {}, click() {},
    set innerHTML(_) { throw Error("unsafe rendering"); }
  });
  const samples = ["merger", "markets"].map((sample, i) => {
    const textContent = i ? "黄金突破前高\n白银突破前高" : "Merger talks fail\nShares slide";
    nodes["data-" + sample] = { content: { textContent } };
    return { ...element(), dataset: { sample } };
  });
  const document = {
    documentElement: { lang: "en" }, getElementById: id => nodes[id] ??= element(),
    querySelectorAll: () => samples, createElement: element
  };
  runInNewContext(script, {
    document, navigator, window: { sbPulse: (...args) => events.push(args) },
    Blob: class { constructor(data) { downloads.push(data[0]); } },
    URL: { createObjectURL() { return "blob:fake"; } }, setTimeout() {}
  });
  return { nodes, samples, events, downloads };
}

test("only successful runs with a non-archive title count as custom", () => {
  const { nodes, samples, events } = playground();
  for (const sample of samples) {
    sample.onclick();
    nodes.run.onclick();
  }
  nodes.titles.value = " SHARES   SLIDE \n\n黄金突破前高\nMerger talks fail ";
  nodes.titles.oninput();
  nodes.run.onclick();
  assert.deepEqual(events, Array(3).fill(["tool_use", "dedup_play_run"]));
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
  assert.equal(events.length, 3);
  nodes.titles.value += "\nShares slide";
  nodes.titles.oninput();
  samples[1].onclick();
  assert.equal(nodes.own.hidden, true);
  assert.equal(nodes.restore.hidden, false);
  nodes.restore.onclick();
  assert.equal(nodes.titles.value, "Private story\nShares slide");
  assert.equal(nodes.txt.disabled, false);
  nodes.run.onclick();
  assert.deepEqual(events.slice(3), [["tool_use", "dedup_play_custom"]]);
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
  assert.deepEqual(events, []);
});

test("rendering and exports handle untrusted titles with no network calls or content in analytics", () => {
  const { nodes, events, downloads } = playground();
  const payload = "<img src=x onerror=alert(1)>";
  nodes.titles.value = payload + "\n" + payload;
  nodes.run.onclick();
  assert.equal(nodes.results.hidden, false);
  nodes.json.onclick();
  nodes.txt.onclick();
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
