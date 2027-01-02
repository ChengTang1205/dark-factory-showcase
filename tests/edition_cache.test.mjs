import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const folder = new URL("../brief_runner/", import.meta.url);
const sw = execFileSync("python3", ["-B", "-c", "from brief_enhancers import _PWA_SW_JS; print(_PWA_SW_JS)"],
  {cwd: folder, encoding: "utf8"});
const html = readFileSync(new URL("flagship_index.html", folder), "utf8");
const boot = html.slice(html.indexOf("// Boot + Progressive Hydration")).split("</script>")[0];
const origin = "https://example.test";
const base = origin + "/news/data/latest";
const full = base + ".json";
const top = base + "-top.json";
const item = id => ({id, title: "Report " + id, category:"world", source:"Wire", url:origin + "/" + id});
const edition = (ts, partial = false, names = ["one"]) => ({
  generated_ts:ts, date:"2026-12-21", generated_at:"2026-12-21 10:" + ts, feeds_ok:1, feeds_total:1,
  _partial:partial, events:names.map(item), stats:{unique_events:names.length}
});
const ok = data => new Response(JSON.stringify(data));
const marked = r => r.headers.get("X-SB-Edition-Cache") === "1";

function worker(fetch) {
  const handlers = {};
  const stored = new Map();
  const caches = {open:async()=>({put:async(k,r)=>stored.set(k,r)}), match:async k=>stored.get(k)?.clone()};
  const ctx = {URL, Response, location:{origin}, caches, fetch, AbortSignal, self:{
    addEventListener:(key, fn)=>{ handlers[key] = fn; }
  }};
  vm.runInNewContext(sw,ctx);
  return {stored, ctx, get:url=>new Promise(resolve=>handlers.fetch({
    request:{method:"GET",url}, respondWith:resolve
  }))};
}

test("the reader and worker validate the same snapshot contract", () => {
  const validator = source => source.match(/function validEdition\([^]*?\n\}/)[0];
  assert.equal(validator(boot),validator(sw));
});

test("errors, timeout, invalid 200 and older reports cannot poison a good v5 snapshot", async () => {
  let network;
  const {get,stored} = worker((request, {signal})=>network(signal));
  const good = edition(42);
  network = ()=>ok(good);
  assert.equal(marked(await get(full+"?t=1")),false);
  for (network of [
    ()=>new Response(null,{status:503}),
    signal=>{assert.ok(signal); throw new DOMException("timed out","TimeoutError");},
    ()=>new Response("<html>Error</html>"),
    ()=>ok({...good,events:[]}),
    ()=>ok({...good,events:[{id:"bad"}]}),
    ()=>ok({...good,events:[{...item("broken"), others:[null]}]}),
    ()=>ok({...good,events:[{...item("broken"), entities:"unexpected string"}]}),
    ()=>ok({...good,market_ticker:[null]}),
    ()=>ok({...good,stats:{unique_events:25}}),
    ()=>ok({...good,generated_ts:"new"}),
    ()=>ok(edition(43,true)),
    ()=>ok(edition(32))
  ]) {
    const response = await get(full+"?t=2");
    assert.equal(marked(response),true);
    assert.deepEqual(await response.json(),good);
    assert.deepEqual(await stored.get(full).clone().json(),good);
  }
  stored.set(full, new Response("old invalid cache"));
  network = ()=>new Response("offline",{status:503});
  assert.equal((await get(full)).type,"error");
  stored.set(full,ok(good)); // Earlier v5 entries had no extra headers.
  assert.equal(marked(await get(full)),true);
  assert.equal((await get(top)).type,"error");
});

test("a slow request across tabs cannot regress the stored generation", async () => {
  let release;
  const {get,stored} = worker(request=>request.url.includes("slow")
    ? new Promise(resolve=>{release=resolve;}) : ok(edition(50)));
  const slow = get(full+"?slow");
  const current = await get(full);
  assert.equal(marked(current),false);
  release(ok(edition(23)));
  const late = await slow;
  assert.ok(marked(late));
  assert.deepEqual(await late.json(),edition(50));
  assert.deepEqual(await stored.get(full).clone().json(),edition(50));
});

async function reader(head, rest) {
  const nodes = {brandStatus:{}, partialRetry:{hidden:true}, feedBody:{}};
  const revisions = [];
  const ctx = {location:{search:""}, URLSearchParams, DATA_BASE:".", D:null, CAT_LABEL:{},
    setTimeout(){}, document:{getElementById:id=>nodes[id]}, uiLang:"zh", esc:String,
    tx:(cn,en)=>ctx.uiLang==="zh"?cn:en,
    fetch:async url=>url.includes("latest-top")?head:rest,
    rememberEdition(){revisions.push(ctx.D.generated_ts);},
    applyUiLang(){ctx.renderEditionStatus();},
    renderAll(){}
  };
  await vm.runInNewContext(boot,ctx);
  await new Promise(resolve=>setImmediate(resolve));
  return {ctx,nodes,revisions};
}

test("stale and inconsistent full payloads keep top stories and expose a retry", async () => {
  for (const rest of [ok(edition(20)),ok(edition(40,false,["other"])),
    ok(edition(42,true)),new Response("wrong type"),new Response(null,{status:503})]) {
    const {ctx,nodes,revisions}=await reader(ok(edition(40,true)), rest);
    assert.deepEqual(revisions,[40]);
    assert.equal(ctx.D._partial,true);
    assert.equal(nodes.partialRetry.hidden,false);
    assert.match(nodes.brandStatus.textContent,/10:40/);
  }
});

test("a newer smaller edition refreshes the visible time and a failed top fetch falls back to full", async () => {
  const {ctx,nodes,revisions}=await reader(ok(edition(23,true,["one","two"])),ok(edition(45)));
  assert.deepEqual(revisions,[23,45]);
  assert.equal(ctx.D.events.length,1);
  assert.match(nodes.brandStatus.textContent,/10:45/);
  assert.equal(nodes.partialRetry.hidden,true);
  const fallback=await reader(new Response("<html>502</html>"),ok(edition(45)));
  assert.deepEqual(fallback.revisions,[45]);
});

test("mobile and desktop both indicate cached data and clear the notice on fresh hydration", async () => {
  const {get,stored}=worker(()=>new Response(null,{status:503}));
  stored.set(top,ok(edition(31,true)));
  stored.set(full,ok(edition(31)));
  const {ctx,nodes}=await reader(await get(top),await get(full));
  assert.match(nodes.brandStatus.textContent,/缓存.*10:31/);
  assert.equal(nodes.partialRetry.hidden,false);
  assert.match(nodes.partialRetry.textContent,/缓存版.*10:31/);
  ctx.uiLang="en";
  ctx.renderEditionStatus();
  assert.match(nodes.partialRetry.textContent,/Cached.*10:31/);
  const online=await reader(await get(top),ok(edition(55)));
  assert.equal(online.nodes.partialRetry.hidden,true);
  assert.doesNotMatch(online.nodes.brandStatus.textContent,/缓存/);
  assert.match(online.nodes.brandStatus.textContent,/10:55/);
});

test("the feed breakdown counts successful cache fallbacks separately and never guesses from a partial edition",async()=>{
  const {ctx}=await reader(ok(edition(1,true)),ok(edition(2)));
  const counts={feeds_total:3,feeds_ok:2,feed_status:[
    {ok:true,cached:false},{ok:true,cached:true},{ok:false,cached:false}]};
  assert.equal(ctx.feedBreakdown(counts),"本轮成功 1 · 沿用缓存 1 · 失败 1");
  ctx.uiLang="en";
  assert.equal(ctx.feedBreakdown(counts),"1 fresh · 1 cached · 1 failed");
  assert.equal(ctx.feedBreakdown({...counts,feeds_total:4}),"");
  assert.equal(ctx.feedBreakdown({...counts,feeds_ok:3}),"");
  assert.equal(ctx.feedBreakdown(edition(3,true)),"");
});
