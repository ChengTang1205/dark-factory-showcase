import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
function section(from, to) {
  const start = html.indexOf(from), end = html.indexOf(to, start);
  assert.ok(start >= 0 && end > start, from);
  return html.slice(start, end);
}
function reader() {
  const store = new Map();
  const ctx = vm.createContext({
    URL, D: {}, readSet: new Set(), watchTerms: [], followedChannels: [], customTickers: [],
    CAT_EN: {}, CAT_LABEL: {}, ASSET_EN_NAMES: {}, sourceName: x => x.source,
    entityName: x => x, isEn: () => false,
    localStorage: {getItem: k => store.get(k) ?? null, setItem: (k,v) => store.set(k,v)},
  });
  vm.runInContext([
    section("function getSourceSplit(", "function renderGnBar("),
    section("function readHistory(", "const viewedSurfaces"),
    section("function storySearchText(", "function watchTermLabel("),
    section("function matchesAsset(", "let personalVoice"),
  ].join("\n"),ctx);
  return ctx;
}
function story(id,...urls) {
  const rows = urls.map(path => ({url: "https://press.test/" + path, source: path, title:path}));
  return {id,...rows[0],others:rows.slice(1)};
}
test("Unread links survive reload, ignore tracking, and include same-size replacements", () => {
  const c = reader();
  c.rememberReports(story("x","a?utm_source=site#anchor","b"));
  const changed = story("x","a","c","c?fbclid=foo");
  assert.equal(c.followups([changed])[0].added.length, 1);
  assert.equal(c.additions(changed)[0].title, "c");
  c.D._partial = true;
  c.rememberReports(story("x","a"));
  assert.equal(c.additions(story("x","b")).length, 0);
  c.D._partial = false;
  c.rememberReports(changed);
  assert.equal(c.followups([changed]).length,0);
  c.rememberReports(changed,true);
  const next=story("x","a","c","d");
  assert.equal(c.followups([next]).length,0);
  c.D._partial = true;
  c.rememberReports(changed);
  assert.equal(c.additions(next).length,1);
  for (let n=0; n<200; n++) c.rememberReports(story(String(n),"a"));
  assert.equal(c.readHistory().size,160);
});
test("A new representative must have a unique link match, including after ID-only migration",()=>{
  const c=reader();
  c.readSet.add("x");
  c.reconcileReports([story("x","a","b")]);
  const next=story("y","c","a","b");
  c.reconcileReports([next]);
  assert.equal(c.followups([next])[0].added[0].title,"c");
  c.reconcileReports([story("z","a","f"),story("w","b","g")]);
  assert.ok(c.readHistory().has("y"));
  c.rememberReports(story("k","h"));
  c.reconcileReports([story("m","a","h")]);
  assert.ok(!c.readHistory().has("m"));
});
test("Channel labels from one publisher count once, independent of article count",()=>{
  const c=reader();
  const item=story("a","CNBC Top News","CNBC Tech","中央社");
  item.sources=[item.source,...item.others.map(s=>s.source)];
  assert.equal(c.reportsOf(item).length,3);
  assert.equal(c.getSourceSplit(item).total,2);
  assert.ok(c.getSourceSplit(item).isCross);
});
test("Local picks respect whole tickers, exclusions, read state and the five-item cap",()=>{
  const c=reader();
  c.customTickers.push({symbol:"AMD"});
  assert.equal(c.personalMatch(story(1,"dreamdrive")),"");
  c.watchTerms.push("!earnings","+chip");
  c.followedChannels.push("tech");
  assert.equal(c.personalMatch(story(2,"AMD earnings")),"");
  const events=Array.from({length:8},(_,i)=>({...story(i,"news"),category:"tech",signal_score:i}));
  events.push(story(8,"AMD launch"),story(9,"chip market"));
  const picks=c.personalPicks(events);
  assert.equal(picks.length,5);
  assert.deepEqual(Array.from(picks,p=>p.ev.id),[8,9,7,6,5]);
  c.readSet.add(8);
  assert.equal(c.personalPicks(events)[0].ev.id,9);
});

test("A replacement lead keeps read progress and paused coverage through reloads", () => {
  for (const mute of [false, true]) {
    const c = reader();
    c.readSet.add("old");
    c.rememberReports(story("old", "a", "b"), mute);
    const next = story("new", "b?utm_source=app", "a", "c");
    c.D._partial = true;
    c.reconcileReports([next]);
    assert.equal(c.readSet.has("new"), false);
    c.D._partial = false;
    c.reconcileReports([next]);
    assert.deepEqual(Array.from(c.readSet), ["new"]);
    assert.deepEqual(JSON.parse(c.localStorage.getItem("daily_brief_read_v1")), ["new"]);
    assert.equal(c.readHistory().get("new") === null, mute);
    assert.equal(c.followups([next]).length, mute ? 0 : 1);
    vm.runInContext("pausedReports = new Map(); seenReports = readHistory(pausedReports);", c);
    c.reconcileReports([story("latest", "b", "f")]);
    assert.deepEqual(Array.from(c.readSet), ["latest"]);
    assert.equal(c.readHistory().get("latest") === null, mute);
  }
});

test("A legacy pause migrates only after seeing that ID, and never follows ambiguous splits", () => {
  const c = reader();
  c.readSet.add("old");
  c.localStorage.setItem("sb_coverage_v1", JSON.stringify([["old", null]]));
  vm.runInContext("seenReports = readHistory(pausedReports);", c);
  c.reconcileReports([story("other", "a")]);
  assert.equal(c.readHistory().has("other"), false);
  c.reconcileReports([story("old", "a", "b")]);
  c.reconcileReports([story("x", "a"), story("y", "b")]);
  assert.deepEqual(Array.from(c.readSet), ["old"]);
  c.reconcileReports([story("both", "a", "b")]);
  assert.equal(c.readHistory().get("both"), null);
  assert.deepEqual(Array.from(c.readSet), ["both"]);
  c.rememberReports(story("both", "a", "b"));
  assert.equal(c.additions(story("both", "a", "c")).length, 1);
});

test("Current publisher mapping overrides legacy channel heuristics", () => {
  const c = reader();
  const ev = story("x", "Daily Tech", "Daily Markets", "中文媒体");
  ev.sources = ["Daily Tech", "Daily Markets", "中文媒体"];
  ev.publishers = ["Daily Tech", "中文媒体"];
  assert.equal(c.getSourceSplit(ev).total, 2);
  assert.equal(c.getSourceSplit(ev).isCross, true);
});

test("Explicit follows survive reload, ID changes and routine reads, then mute on request", () => {
  const c = reader(), old = story("x", "one", "two");
  c.rememberReports(old);
  assert.equal(c.matchesWatchlist(old), false);
  c.rememberReports(old, false, true);
  vm.runInContext("storyFollows = new Set(); seenReports = readHistory(pausedReports, storyFollows);", c);
  assert.equal(c.matchesWatchlist(old), true);
  c.rememberReports(old);
  for (let i = 0; i < 161; i++) c.rememberReports(story(String(i), String(i)));
  const next = story("new", "one", "two", "three");
  c.reconcileReports([next]);
  assert.equal(c.matchesWatchlist(next), true);
  assert.deepEqual(Array.from(c.followups([next])[0].added, r=>r.title), ["three"]);
  c.rememberReports(next, true, true);
  assert.equal(c.matchesWatchlist(next), false);
  assert.equal(c.followups([story("new", "one", "four")]).length, 0);
});

test("Shared links prefer a static page, keep the correct edition, and constrain expired destinations", () => {
  const c = reader();
  Object.assign(c, {URLSearchParams, document:{baseURI:"https://news.test/app/"}, archiveCache:{},
    isEn:()=>true, tx:(_,en)=>en, activeReport:ev=>ev});
  vm.runInContext(section("function linkTo(", "function storyAnchor("), c);
  const ev = story("story", "one?utm_source=ads&a=2#abc");
  c.archiveCache["2026-12-20"] = [ev];
  c.D = {events:[], date:"2026-12-22"};
  const link = new URL(c.storyLink(ev));
  assert.equal(link.searchParams.get("edition"), "2026-12-20");
  assert.equal(link.searchParams.get("event"), "story");
  assert.equal(c.expiredLinks(link.searchParams, link.hash)[0][0], "https://press.test/one?a=2");
  link.searchParams.set("story", "stable_1");
  assert.equal(c.expiredLinks(link.searchParams, "")[0][0], "./en/stories/2026-12-20/stable_1/#timeline");
  link.searchParams.set("story", "../x");
  for (const unsafe of ["javascript:alert(1)", "//evil.test", "https://user@bad.test", "https://127.0.0.1/"]) {
    assert.equal(c.expiredLinks(link.searchParams, "#original="+encodeURIComponent(unsafe)).length, 1);
  }
  ev.event_path_en = "en/stories/2026-12-20/story/";
  assert.equal(new URL(c.storyLink(ev)).pathname, "/app/en/stories/2026-12-20/story/");
});

test("Only foreground, unobscured, visible controls contribute one impression per surface", () => {
  const observations = [], logs = [];
  let visible = false;
  const button = {isConnected:true, contains:()=>visible, getBoundingClientRect:()=>({width:42,height:44,left:0,top:0})};
  const ctx = {document:{hidden:false, querySelectorAll:()=>[button],elementFromPoint:()=>button},
    IntersectionObserver: class { constructor(cb){observations.push(cb)} observe(){} disconnect(){} },
    sbPulse:(...args)=>logs.push(args)};
  vm.runInNewContext(section("const viewedSurfaces", 'document.addEventListener("visibilitychange"'), ctx);
  ctx.observeCoverage();
  const trigger = (ratio = 1) => observations.forEach(cb=>cb([{target:button,isIntersecting:true,intersectionRatio:ratio}]));
  trigger();
  visible = true;
  ctx.document.hidden = true;
  trigger();
  ctx.document.hidden = false;
  trigger(0.3);
  assert.deepEqual(logs, []);
  trigger();
  trigger();
  ctx.observeCoverage();
  trigger();
  assert.deepEqual(logs, [["tool_use","coverage_view_welcome"],["tool_use","coverage_view_card"]]);
});

function loadDatedBookmarks(c, rows) {
  c.localStorage.setItem("sb_coverage_v1",JSON.stringify(rows));
  vm.runInContext("pausedReports=new Map();storyFollows=new Set();storyBookmarks=new Map();seenReports=readHistory(pausedReports, storyFollows, storyBookmarks)",c);
}

test("a dated bookmark follows a changed lead, but not a split, stale edition or one unrelated match",()=>{
  const c=reader(), path="stories/2027-01-01/ev_first/", key="story:"+path;
  const urls=["a","b"].map(s=>"https://press.test/"+s);
  loadDatedBookmarks(c, [[key,urls,true,{path,urls,title:"First"}]]);
  const next=story("new","b?utm_source=x","c","a");
  c.D._partial=true;
  c.reconcileReports([next]);
  assert.ok(c.readHistory().has(key));
  c.D._partial=false;
  c.reconcileReports([next]);
  assert.ok(c.readHistory().has("new"));
  assert.equal(c.additions(next).length,1);
  assert.equal(c.additions(next)[0].title,"c");
  c.reconcileReports([story("new","b","d"),story("split","a","e")]);
  assert.ok(c.readHistory().has(key));
  assert.equal(c.followups([next]).length,0);
  c.reconcileReports([story("one","a","e")]);
  assert.ok(c.readHistory().has(key));
  c.reconcileReports([{...story("one","a","e"),event_path:path}]);
  assert.ok(c.readHistory().has("one"));
  c.rememberReports(story("one","a","e"),true,true);
  assert.equal(c.readHistory().get("one"),null);
  assert.equal(vm.runInContext("storyBookmarks.size",c),0);
});

test("passive cross-tab remapping never writes back, explicit cancellation uses the new lead",()=>{
  const c=reader(), path="stories/2027-01-01/ev_x/", next=story("new","b","a");
  const urls=["a","b"].map(s=>"https://press.test/"+s);
  loadDatedBookmarks(c,[["old",urls,true,{path,urls,title:"X"}]]);
  c.D.events=[next];
  c.reconcileReports(c.D.events,false);
  assert.equal(vm.runInContext('storyFollows.has("new")',c),true);
  assert.ok(c.readHistory().has("old"));
  c.rememberReports(next,true,true);
  assert.equal(c.readHistory().size,1);
  assert.equal(c.readHistory().get("new"),null);
});

test("follow limit keeps all existing saves and rejects unsafe permalink metadata",()=>{
  const c=reader(),rows=Array.from({length:160},(_,i)=>[String(i),[],true,{path:"../private",title:"No",urls:[]}]);
  loadDatedBookmarks(c,rows);
  assert.equal(vm.runInContext("storyBookmarks.size",c),0);
  assert.equal(c.rememberReports(story("extra","a"),false,true),null);
  assert.deepEqual(JSON.parse(c.localStorage.getItem("sb_coverage_v1")),rows);
});
