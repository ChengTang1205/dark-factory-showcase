import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
function section(from, to) {
  const i = html.indexOf(from), j = html.indexOf(to, i);
  assert.ok(i >= 0 && j > i, from);
  return html.slice(i,j);
}

test("daily highlights prefer independent stories without changing the full edition", () => {
  const ctx = {frontComparison: () => null};
  vm.runInNewContext(section("function dailyHighlights(", "function renderMustRead("), ctx);
  const stories = ["a","b","c","d","e","f","g"].map(id => ({id}));
  stories[0].cross_language_ids = ["b","d"];
  const snapshot = structuredClone(stories);
  assert.deepEqual(Array.from(ctx.dailyHighlights(stories), e => e.id), ["a","c","e","f","g"]);
  assert.deepEqual(stories,snapshot);
  assert.deepEqual(ctx.dailyHighlights(stories.slice(0,5)), stories.slice(0,5));
  assert.deepEqual(ctx.dailyHighlights([]), []);
});

test("a lower-ranked group may link back after the lead's two suggestions filled up", () => {
  const stories = ["lead","second","otherLanguage","third","fourth","comparison","fifth"].map(id => ({id}));
  stories[0].cross_language_ids = ["later1", "later2"];
  stories[2].cross_language_ids = ["lead"];
  const ctx = {frontComparison: () => ({story:stories[5]})};
  vm.runInNewContext(section("function dailyHighlights(", "function renderMustRead("), ctx);
  const snapshot = structuredClone(stories);
  const ids = events => Array.from(ctx.dailyHighlights(events), e => e.id);
  assert.deepEqual(ids(stories), ["lead","second","third","fourth","fifth"]);
  assert.deepEqual(ids(stories.slice(0,6)), ["lead","second","third","fourth","comparison"]);
  assert.deepEqual(stories, snapshot);
});

test("the featured comparison and its direct companions leave room for other headlines", () => {
  const stories = ["feature","a","b","c","d","e","f","g"].map(id => ({id}));
  stories[0].cross_language_ids = ["a"];
  stories[2].cross_language_ids = ["feature"];
  const ctx = {frontComparison: () => ({story:stories[0]})};
  vm.runInNewContext(section("function dailyHighlights(", "function renderMustRead("), ctx);
  assert.deepEqual(Array.from(ctx.dailyHighlights(stories), e => e.id), ["c","d","e","f","g"]);
});

test("mark only exact phrases, prefer the full bound and preserve headline text safely", () => {
  const ctx = {document:{createElement:tagName => ({tagName})}};
  vm.runInNewContext(section("function markHeadline(", "function renderHeadlines("), ctx);
  const children = [];
  const link = {
    set textContent(value){ children.splice(0,children.length,value); },
    replaceChildren(){ children.length=0; }, append(...nodes){ children.push(...nodes); },
  };
  const title = "<em>Example</em> up to $16 billion & more";
  ctx.markHeadline(link, title, ["up to $16", "$16 billion", "up to $16 billion"]);
  assert.deepEqual(children,["<em>Example</em> ", {tagName:"mark",textContent:"up to $16 billion"}, " & more"]);
  ctx.markHeadline(link,"最多160亿美元",["$16 billion"]);
  assert.deepEqual(children,["最多160亿美元"]);
});

test("headlines use the in-site reader, the separate original link opens the active source", () => {
  const ctx = {esc:s=>s,storyEdition:()=>"2026-12-30",activeReport:e=>e,tx:x=>x};
  vm.runInNewContext(section("function headlineLink(", "function headlineMeta("), ctx);
  const story = {id:"a",url:"https://example.org/a"};
  assert.match(ctx.headlineLink(story,"Headline"),/href="\?event=a&amp;edition=2026-12-30" data-open="a" data-open-tab="brief"/);
  assert.match(ctx.headlineLink({...story,others:[{}]},"Title"), /data-open-tab="sources"/);
  assert.match(ctx.originalEntry(story), /href="https:\/\/example.org\/a" target="_blank" rel="noopener noreferrer"/);
});

test("multiple reports from one publisher never claim independent sources", () => {
  const ctx = {getSourceSplit:()=>({total:1}),tx:x=>x,esc:x=>x};
  vm.runInNewContext(section("function renderGnBar(", "function renderSemaforSplit("), ctx);
  assert.equal(ctx.renderGnBar({id:"one"}),"");
  const banner = ctx.renderGnBar({id:"two",others:[{}]});
  assert.match(banner,/同一媒体更新 · 2 篇/);
  assert.doesNotMatch(banner,/家媒体|中英对读/);
});

test("edition cutoff survives reload, excludes missing dates and ignores partial editions", () => {
  const store = new Map();
  const ctx = {localStorage:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)},reconcileReports(){},
    D:{generated_ts:100,events:[]},previousEditionTs:0};
  vm.runInNewContext(section("function rememberEdition(", "// Keep only public article URLs")+
    section("function earlierReport(", "function priorityCoverage("),ctx);
  ctx.rememberEdition();
  ctx.D = {generated_ts:150,_partial:true};
  ctx.rememberEdition();
  ctx.D = {generated_ts:200,events:[]};
  ctx.rememberEdition();
  ctx.previousEditionTs = 0;
  ctx.rememberEdition();
  assert.equal(ctx.previousEditionTs,100);
  assert.equal(ctx.earlierReport({published_ts:99}),true);
  for (const published_ts of [undefined,0,100,101]) assert.equal(ctx.earlierReport({published_ts}),false);
});
