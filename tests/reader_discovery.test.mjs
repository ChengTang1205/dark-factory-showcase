import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
const part = (start, end) => html.slice(html.indexOf(start), html.indexOf(end, html.indexOf(start)));
const code = part("const englishText =", "const entityName =")
  + part("function getSourceSplit(", "function renderGnBar(")
  + part("function firstHomeVisit(", "function rememberEdition(")
  + part("function setSheetTab(", "function openSheet(");

const wire = {title: "Story", title_zh: "报道"};
const story = {...wire, id:"global", source:"Wire", lang:"en", sources:["Wire","中文报"], others:[{title:"报道", title_en:"Coverage", source:"中文报",lang:"zh"}]};
const same = {...story, id:"local", sources:["Wire","Daily"], others:[{...wire, source:"Daily",lang:"en"}]};

function reader(url = "?lang=zh", values = {}) {
  const elements = {}, pulses = [], opened = [];
  const element = () => ({
    hidden: true, dataset: {}, children: [], focus() {}, setAttribute(k,v) { this[k] = v; },
    addEventListener(k,fn) { this[k] = fn; },
    append(...nodes) { for (const el of nodes) { el.parentElement = this; this.children.push(el); } },
    replaceChildren() { this.children = []; },
  });
  const get = id => elements[id] ||= element();
  const ctx = {
    URLSearchParams, location: new URL(url, "https://example.test/app/"), DATA_BASE:".",
    document: {getElementById: get, createElement: element, querySelectorAll: () => []},
    localStorage: {getItem: k => values[k], setItem: (k,v) => { values[k] = v; }},
    transMode:"zh",activeCat:"all", searchRaw:"", activeEntity:"", viewMode:"stream", multiOnly:false, bilingualOnly:false, deepOnly:false,
    D: {events:[same,story]}, en:false, isEn: () => ctx.en, tx:(zh,en) => ctx.en ? en : zh,
    dispEv:r=>({title:ctx.en ? r.title : r.title_zh}), sourceName:r=>r.source, sbPulse:(...args)=>pulses.push(args), openSheet:(...args)=>opened.push(args),
  };
  vm.runInNewContext(code,ctx);
  ctx.renderWelcome();
  ctx.projectLabels();
  return {ctx,get,pulses,opened};
}

test("a new home visit survives hydration and language changes without counting a passive view", () => {
  const values = {};
  const {ctx,get,pulses,opened} = reader("?utm_source=demo", values);
  assert.equal(get("welcomeGuide").hidden,false);
  assert.match(get("welcomeRead").textContent,/2 家媒体/);
  assert.equal(get("welcomeHeadline").textContent, "报道");
  assert.equal(get("welcomeLab").href,"./lab/play/?sample=quick");
  ctx.en = true;
  ctx.renderWelcome();
  assert.equal(get("welcomeRead").textContent,"Compare 2 sources");
  assert.equal(get("welcomeHeadline").textContent,"Story");
  assert.equal(get("welcomeLab").href,"./en/lab/play/?sample=quick");
  assert.equal(get("welcomeTools").href,"./tools/?lang=en");
  assert.deepEqual(pulses,[]);
  get("welcomeRead").onclick();
  assert.deepEqual(opened,[["global","sources"]]);
  assert.deepEqual(pulses,[["tool_use","welcome_sources"]]);
  get("dismissGuide").onclick();
  ctx.renderWelcome();
  assert.equal(get("welcomeGuide").hidden,true);
  assert.equal(reader("?lang=en",values).get("welcomeGuide").hidden,true);
});

test("respect returning readers, filters, owned deep links, and single-source editions", () => {
  for (const url of ["?event=id","?edition=date","?ticker=MSFT","?cat=world","?q=tech","?compare=A,B","#subCard"]) {
    assert.equal(reader(url).get("welcomeGuide").hidden,true,url);
  }
  assert.equal(reader("",{sb_last_edition:"{}"}).get("welcomeGuide").hidden,true);
  const {ctx,get} = reader();
  assert.equal(ctx.coverageExample([same]),same);
  const incomplete = {...story, others:[{source:"Daily",title:"Untranslated"}]};
  const long = {...story, others:[...story.others, ...story.others]};
  assert.equal(ctx.coverageExample([incomplete]),null);
  assert.equal(ctx.coverageExample([long,story]),story);
  assert.equal(ctx.coverageExample([same,long]),long);
  assert.equal(ctx.coverageExample([{...story,others:[]}]),null);
  ctx.D.events = [{id:"only",source:"Wire"}];
  ctx.renderWelcome();
  assert.equal(get("welcomeRead").hidden,true);
  ctx.searchRaw = "tech";
  ctx.renderWelcome();
  assert.equal(get("welcomeGuide").hidden,true);
});

test("only active multi-source use earns a single invitation, with normal outbound tracking", () => {
  const values = {};
  const {ctx,get,pulses} = reader("",values);
  const sheet = get("readerSheet"), note = get("projectNote");
  ctx.setSheetTab("sources");
  assert.equal(note.hidden,true);
  sheet.dataset.multi = "1";
  ctx.setSheetTab("brief");
  assert.equal(note.hidden,true);
  ctx.setSheetTab("sources");
  assert.equal(note.hidden,false);
  assert.equal(note.parentElement,sheet);
  ctx.en = true;
  ctx.projectLabels();
  assert.match(get("projectLink").textContent,/Star on GitHub/);
  get("dismissProject").onclick();
  ctx.offerProject(sheet);
  assert.equal(note.hidden,true);
  const reload = reader("",values);
  reload.ctx.offerProject(sheet);
  assert.equal(reload.get("projectNote").hidden,true);
  assert.deepEqual(pulses,[]);
  assert.match(html,/id="projectLink"[^>]+href="https:\/\/github.com\/ChengTang1205\/signal-brief"[^>]+data-github-target="github_after_use"/);
});

test("an earlier header click suppresses the invitation without claiming a Star", () => {
  const {ctx,get} = reader();
  get("ghStarBtn").click();
  ctx.offerProject(get("readerSheet"));
  assert.equal(get("projectNote").hidden,true);
});

test("invitations preserve the relevant destination and measured placement in both languages", () => {
  for (const [scene, route] of Object.entries({sources: "lab/play/", save: "builder/", compare: "open-source/"})) {
    const {ctx,get} = reader();
    ctx.offerProject(get("readerSheet"), scene);
    assert.equal(get("projectLearn").href, "./" + route);
    assert.equal(get("projectLink").dataset.githubTarget, "github_after_use_" + scene);
    assert.equal(get("projectLink").dataset.starContext, "after_use_" + scene);
    assert.equal(get("dismissProject").dataset.starDismiss, "after_use_" + scene);
    ctx.en = true;
    ctx.projectLabels();
    assert.equal(get("projectLearn").href, scene === "save" ? "./builder/?lang=en" : "./en/" + route);
    assert.doesNotMatch(get("projectReason").textContent, /\p{Script=Han}/u);
  }
});

function linkedPair() {
  const zh = { source:"甲报", title:"某公司发布新芯片", url:"https://first.test/1", lang:"zh" };
  const en = { source:"Wire", title:"Chip arrives", url:"https://second.test/2", lang:"en" };
  return {id:"new", ...zh, sources:[zh.source, en.source], others:[en],
    comparison_zh: {bilingual:true,common:"两篇标题都提到芯片。", reports:[
      {...zh, cites:"Wire"}, {...en, title:"芯片面世", translated:true},
    ]},
    comparison_en: {bilingual:true,common:"Both headlines mention chips.", reports:[
      en, {...zh, title:"Maker launches chip", source:"First", cites:"Wire", translated:true},
    ]},
  };
}
test("Linked headlines on repeat visits stay localized, credited and dismissible for one edition day", () => {
  const {ctx,get,pulses,opened}=reader("",{sb_last_edition:"{}"});
  const pair=linkedPair();
  ctx.D={events:[pair],date:"2026-12-20"};
  ctx.renderWelcome();
  assert.equal(get("welcomeGuide").hidden,false);
  assert.equal(get("welcomePair").children.length,2);
  const [zh,en]=get("welcomePair").children;
  assert.equal(zh.children[1].href,pair.url);
  assert.match(zh.children[2].textContent,/引述了 Wire/);
  assert.equal(en.children[1].textContent,"芯片面世");
  assert.equal(en.children[1].href,pair.others[0].url);
  assert.deepEqual(pulses,[]);
  const toggle=en.children[0].children[2];
  toggle.onclick();
  assert.equal(en.children[1].textContent,"Chip arrives");
  toggle.onclick();
  assert.equal(en.children[1].textContent,"芯片面世");
  assert.deepEqual(pulses,[["tool_use","comparison_original"]]);
  ctx.en=true;
  ctx.renderWelcome();
  assert.equal(get("welcomeHeadline").textContent,"Both headlines mention chips.");
  assert.equal(get("welcomePair").children[1].children[1].textContent,"Maker launches chip");
  assert.equal(get("welcomeLab").href,"./en/lab/play/?sample=quick");
  get("welcomeRead").onclick();
  assert.deepEqual(opened,[["new","sources"]]);
  get("dismissGuide").onclick();
  ctx.renderWelcome();
  assert.equal(get("welcomeGuide").hidden,true);
  ctx.D.date="2026-12-21";
  ctx.renderWelcome();
  assert.equal(get("welcomeGuide").hidden,false);
});

test("A broken link or a single publisher cannot be featured as two outlets", () => {
  const {ctx} = reader();
  const pair = linkedPair();
  assert.equal(ctx.frontComparison([{...pair,publishers:["Wire"]}]),null);
  assert.equal(ctx.frontComparison([{...pair,others:[]}]),null);
  assert.equal(ctx.frontComparison([{...pair,url:"https://stale.test/1"}]),null);
  pair.url=pair.comparison_zh.reports[0].url="javascript:alert(1)";
  assert.equal(ctx.frontComparison([pair]),null);
});
test("Personal feeds and search results start with the requested items", () => {
  const {ctx,get}=reader();
  ctx.activeCat="following";
  ctx.renderWelcome();
  assert.ok(get("frontPage").hidden && get("mustWrap").hidden);
  ctx.activeCat="world";
  ctx.renderWelcome();
  assert.equal(get("frontPage").hidden,false);
  assert.equal(get("mustWrap").hidden,true);
  ctx.activeCat="all";
  ctx.searchRaw="keyword";
  ctx.renderWelcome();
  assert.ok(get("frontPage").hidden && get("mustWrap").hidden);
  ctx.searchRaw="";
  ctx.renderWelcome();
  assert.ok(!get("frontPage").hidden && !get("mustWrap").hidden);
});

test("bilingual filtering checks original headlines across all members, with or without localized evidence", () => {
  const {ctx} = reader();
  const triple = {...same, publishers:["Daily"], others:[...same.others,{title:"另一篇原文",lang:"zh-CN"}]};
  assert.equal(ctx.hasBothOriginals(triple),true);
  assert.equal(ctx.hasBothOriginals(same),false);
  assert.equal(ctx.hasBothOriginals({...same, others:[{title:"日本語の見出し",lang:"ja"}]}),false);
  assert.equal(ctx.hasBothOriginals({title:"Headlines",title_zh:"新闻译文",lang:"en"}),false);
  Object.assign(ctx,{D:{events:[same,triple]}, bilingualOnly:true, parseQuery:()=>({inc:[],exc:[]}), sortMode:"time"});
  vm.runInNewContext(part("function getFiltered()", "function renderNav()"),ctx);
  assert.deepEqual(Array.from(ctx.getFiltered()),[triple]);
  ctx.multiOnly=true;
  assert.equal(ctx.getFiltered().length,0);
});

test("an explicit difference outranks a mere citation in equally bilingual pairs", () => {
  const {ctx}=reader();
  const next=linkedPair();
  next.id="difference";
  next.comparison_zh.reports[0].cites="";
  next.comparison_zh.reports[0].detail="预训练";
  assert.equal(ctx.frontComparison([linkedPair(),next]).story.id,"difference");
});

test("lead with the credited contrast and retain the original language toggle", () => {
  const {ctx,get} = reader();
  const story = linkedPair();
  story.comparison_zh.reports[0].detail = "芯片转运";
  story.comparison_zh.contrast = "甲报的标题提到芯片转运。";
  story.comparison_en.reports[1].detail = "chip transshipment";
  story.comparison_en.contrast = "First’s headline mentions chip transshipment.";
  ctx.D.events = [story];
  for (const en of [false, true]) {
    ctx.en = en;
    ctx.renderWelcome();
    const view = en ? story.comparison_en : story.comparison_zh;
    assert.equal(get("welcomeHeadline").textContent, view.contrast);
    const translated = get("welcomePair").children[1];
    translated.children[0].children[2].onclick();
    assert.equal(translated.children[1].textContent, en ? story.title : story.others[0].title);
    assert.equal(translated.children[1].href, view.reports[1].url);
  }
});

test("The home comparison credits both title differences and checks the original languages", () => {
  const {ctx,get} = reader();
  const pair = linkedPair();
  pair.comparison_zh.reports[0].detail = "芯片";
  pair.comparison_zh.reports[1].detail = "iPhone";
  const invalid = {...pair, id:"stale", others:[{...pair.others[0], lang:"zh"}]};
  assert.equal(ctx.comparisonView(invalid).bilingual, false);
  ctx.D.events = [invalid, linkedPair(), pair];
  ctx.renderWelcome();
  const [a, b] = get("welcomePair").children;
  assert.match(a.children[2].textContent, /仅此标题提到 芯片/);
  assert.match(b.children[2].textContent, /仅此标题提到 iPhone/);
  assert.equal(a.children[2].className, "coverage-detail");
  assert.match(get("welcomeQuestion").textContent, /中英文/);
});

test("a frozen comparison can open a rotated event only by its unique dated path", () => {
  const saved = {id:"saved"};
  const ctx = {findEv: id => id === "saved" ? saved : null};
  vm.runInNewContext(part("function landingEvent(", "function expiredLinks("), ctx);
  const now = {id:"current", event_path:"stories/2026-12-30/original/"};
  const qs = new URLSearchParams("event=old&edition=2026-12-30&story=original&follow=1&lang=en");
  assert.equal(ctx.landingEvent(qs, [now]), now);
  assert.equal(ctx.landingEvent(qs, [now, {...now,id:"other"}]), null);
  assert.equal(ctx.landingEvent(qs, []), null);
  for (const [key,value] of [["edition","2026-12-29"], ["story","../original"], ["follow","0"]]) {
    const wrong = new URLSearchParams(qs);
    wrong.set(key, value);
    assert.equal(ctx.landingEvent(wrong, [now]), null);
  }
  qs.set("event","saved");
  assert.equal(ctx.landingEvent(qs, [now]), saved);
});
