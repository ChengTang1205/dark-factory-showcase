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

test("Chinese reading mode keeps originals opt-in, including timeline reports without a language tag", () => {
  const story = { title: "Apple previews new devices", snippet: "News from the US", title_zh: "苹果预告新款 iPhone" };
  const result = render(story, "zh", "zh", true);
  assert.equal(result.title, story.title_zh);
  assert.equal(result.snip, "");
  assert.equal(result.sub, "");
  assert.equal(render(story, "zh", "orig").title, story.title);
  assert.equal(render(story, "zh", "bi").sub, story.title);
  const missing = render({title: story.title, title_zh: story.title, snippet: story.snippet}, "zh", "zh");
  assert.match(missing.title, /译文暂不可用/);
  assert.equal(missing.snip, "");
});

const preferences = html.slice(html.indexOf("const ZH_READING_KEY ="), html.indexOf("function applyTrans("));
test("old original-only preferences cannot override Chinese, including explicit edition URLs", () => {
  const preferred = (search, storage) => vm.runInNewContext(preferences + "\ninitialReadingMode()", {
    isEn: () => false, location: { search }, URLSearchParams,
    localStorage: { getItem: k => storage[k] },
  });
  assert.equal(preferred("", { signal_brief_trans_y: "orig" }), "zh");
  assert.equal(preferred("", { signal_brief_trans_y: "bi" }), "zh");
  assert.equal(preferred("", { sb_zh_reading_v2: "bi" }), "bi");
  assert.equal(preferred("?lang=zh", { sb_zh_reading_v2: "orig" }), "zh");
});

const digestCode = html.slice(html.indexOf("function editionDigest("), html.indexOf("function renderSidebar("));
const stories = [
  {id: "en", category: "ai_tech", title: "New chips arrive", title_zh: "新款芯片上市"},
  {id: "zh", category: "world", title: "国际会议开幕", title_en: "Summit opens"},
];
function digest(lang, daily_digest, category = "all") {
  const env = {
    isEn: () => lang === "en", tx: (zh, en) => lang === "en" ? en : zh, catName: () => category,
    D: {events: stories, daily_digest}, category, getFiltered: () => stories.filter(e => e.category === category),
  };
  return vm.runInNewContext(reader + digestCode + "\neditionDigest(category)", env);
}

test("the editor's fallback ignores stale mixed-language summaries and follows the same ranked stories", () => {
  const old = {source: "rule-fallback", summary: "今日重点关注：New chips arrive", channels: {world: "New chips arrive"}};
  const zh = digest("zh", old);
  const en = digest("en", old);
  assert.equal(zh.summary, "新款芯片上市；国际会议开幕");
  assert.equal(en.summary, "New chips arrive · Summit opens");
  assert.equal(zh.links[0].id, en.links[0].id);
  assert.equal(digest("zh", old, "world").summary, "国际会议开幕");
  assert.equal(digest("en", old, "world").summary, "Summit opens");
});

test("the editor's global and channel summaries use localized copy, with a fallback if a translation failed", () => {
  const copy = {source: "deepseek-cached", headline: "主编点评", headline_en: "Editor’s note",
    summary: "今日简报", summary_en: "Daily brief", channels: { world: "频道简报" }, channels_en: { world: "World brief" }};
  assert.equal(digest("zh", copy).summary, copy.summary);
  assert.equal(digest("en", copy).headline, copy.headline_en);
  assert.equal(digest("en", copy).summary, copy.summary_en);
  assert.equal(digest("zh", copy, "world").summary, "频道简报");
  assert.equal(digest("en", copy, "world").summary, "World brief");
  assert.equal(digest("en", {...copy, summary_en: "中文"}, "all").summary, "New chips arrive · Summit opens");
});

test("manual quote refresh follows language changes both during and after a request", () => {
  const code = html.slice(html.indexOf("function renderQuoteRefresh("), html.indexOf("async function refreshLiveQuotes("));
  const button = {disabled: true};
  const label = lang => vm.runInNewContext(code + "\nrenderQuoteRefresh(button); button.textContent", {
    button, tx: (zh, en) => lang === "en" ? en : zh,
  });
  assert.equal(label("zh"), "刷新中");
  assert.equal(label("en"), "Syncing");
  button.disabled = false;
  assert.equal(label("en"), "Refresh");
  assert.equal(label("zh"), "刷新");
});

test("saved and archived Chinese prose is repaired without changing identity or real 幺", () => {
  const old = {id: "ev_art_7c2aa4c8b8a4", title: "要幺收入增长，要幺出售算力", snippet: "这幺做是为什幺？",
    url: "/什幺", others: [{title_zh: "怎幺办", title: "想要幺妹，不要幺蛾子"}],
    bullets_zh: ["那幺好", "幺幺零、幺鸡、那幺妹", "想要幺妹，想要幺弟"]};
  const story = vm.runInNewContext(reader + "\nrestoreSavedChinese(old)", {old});
  assert.equal(story.id, "ev_art_7c2aa4c8b8a4");
  assert.equal(story.url, "/什幺");
  assert.equal(render(story, "zh", "orig").title, "要么收入增长，要么出售算力");
  assert.equal(render(story, "zh", "zh").snip, "这么做是为什么？");
  assert.equal(render(story.others[0], "zh", "zh").title, "怎么办");
  assert.equal(story.others[0].title, "想要幺妹，不要幺蛾子");
  assert.deepEqual([...story.bullets_zh], ["那么好", "幺幺零、幺鸡、那幺妹", "想要幺妹，想要幺弟"]);
});

test("legacy Chinese comparison and saved translations keep their source and English data", () => {
  const terms = readFileSync(new URL("../brief_runner/legacy_zh.json", import.meta.url), "utf8");
  const code = reader.replace('"__LEGACY_ZH__"', terms);
  const old = {title: "程序员谈 Linux 内核和布尔值", snippet_zh: "规仿真扩大，内核 PCE 显着上升",
    comparison_zh: {common:"人道信道", reports:[{title:"进程员",detail:"擡头",source:"进程员",url:"/进程员"}]},
    comparison_en: {reports:[{title:"进程员"}]}, others:[{title:"华为升腾",url:"/华为升腾"}]};
  const restored = vm.runInNewContext(code + "\nrestoreSavedChinese(old)", {old});
  assert.equal(restored.title,"程序员谈 Linux 内核和布尔值");
  assert.equal(restored.snippet_zh,"规模拟扩大，核心 PCE 显著上升");
  assert.equal(restored.comparison_zh.common,"人道通道");
  assert.deepEqual(restored.comparison_zh.reports[0], {title:"程序员",detail:"抬头",source:"进程员",url:"/进程员"});
  assert.equal(restored.comparison_en.reports[0].title, "进程员");
  assert.deepEqual(restored.others[0], {title:"华为昇腾",url:"/华为升腾"});
});
