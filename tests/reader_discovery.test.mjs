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
  const get = id => elements[id] ||= {
    hidden: true, dataset: {}, focus() {}, setAttribute(k,v) { this[k] = v; },
    addEventListener(k,fn) { this[k] = fn; }, append(el) { el.parentElement = this; },
  };
  const ctx = {
    URLSearchParams, location: new URL(url, "https://example.test/app/"), DATA_BASE:".",
    document: {getElementById: get, querySelectorAll: () => []},
    localStorage: {getItem: k => values[k], setItem: (k,v) => { values[k] = v; }},
    transMode:"zh",activeCat:"all", searchRaw:"", activeEntity:"", viewMode:"stream", multiOnly:false, deepOnly:false,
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
  assert.equal(get("welcomeLab").href,"./lab/dedup/models/");
  ctx.en = true;
  ctx.renderWelcome();
  assert.equal(get("welcomeRead").textContent,"Compare 2 sources");
  assert.equal(get("welcomeHeadline").textContent,"Story");
  assert.equal(get("welcomeLab").href,"./en/lab/dedup/models/");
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
