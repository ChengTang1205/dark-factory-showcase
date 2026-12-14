import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
const reader = html.slice(html.indexOf("const englishText ="), html.indexOf("const mktName ="))
  + html.slice(html.indexOf("const dispEv ="), html.indexOf("const parseQuery ="));
function render(story, lang, mode = "orig", original = false) {
  const env = { isEn: () => lang === "en", story, transMode: mode, original, D: {} };
  return vm.runInNewContext(reader + "\n({ ...dispEv(story, original), source: sourceName(story, original), url: activeReport(story).url })", env);
}

test("English source choice preserves publisher, description and language preference", () => {
  const story = { title: "中文主稿", title_en: "Translated title", snippet: "中文摘要",
    snippet_en: "Translated summary", source: "中文媒体", source_en: "China Daily Test", url: "/zh",
    preferred_en: { title: "Native headline", source: "Reporter", url: "/en", snippet: "Native summary" } };
  const en = render(story, "en", "bi");
  assert.equal(en.title, "Native headline");
  assert.equal(en.snip, "Native summary");
  assert.equal(en.source, "Reporter");
  assert.equal(en.url, "/en");
  const original = render(story, "en", "orig", true);
  assert.equal(original.source, "China Daily Test");
  assert.equal(original.title, "Translated title");
  const zh = render(story, "zh", "bi");
  assert.equal(zh.title, story.title);
  assert.equal(zh.source, story.source);
  assert.equal(zh.url, "/zh");
});

test("English edition handles a missing translation without reverting to Chinese", () => {
  const older = {title: "旧稿", snippet: "中文旧数据", source: "中文媒体", url: "/old"};
  assert.doesNotMatch(JSON.stringify(render(older, "en")), /\p{Script=Han}/u);
  const native = {title: "Native", lang: "en", title_zh: "译文", source: "Wire"};
  assert.equal(render(native, "en", "zh").title, "Native");
  assert.equal(render(native, "zh", "zh").title, "译文");
  assert.equal(render(native, "zh", "bi").sub, "Native");
});
