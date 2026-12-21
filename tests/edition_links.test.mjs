import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
const python = source => execFileSync("python3", ["-B","-c",source],
  {cwd: new URL("../brief_runner/", import.meta.url), encoding:"utf8"});
const pages = JSON.parse(python("from brief_tools import COMPARE\nimport json\nprint(json.dumps({v[0]:k for k,v in COMPARE.items()}))"));

test("every comparison shares the selected range, language and project prefix", () => {
  const helpers = html.slice(html.indexOf("function linkTo("), html.indexOf("async function copyAndTrack("))
    .replace('"__COMPARISON_PAGES__"', JSON.stringify(pages));
  assert.equal(Object.keys(pages).length,20);
  for(const en of [true,false]) {
    const ctx = {URL,document:{baseURI:"https://sample.github.io/news/?lang=zh"},isEn:()=>en};
    vm.runInNewContext(helpers,ctx);
    for (const [tickers,slug] of Object.entries(pages)) {
      ctx.cmpSyms=tickers.split(",");
      for (const range of ["1M","3M","6M","1Y","3Y","5Y","YTD","MAX"]) {
        ctx.cmpRange=range;
        const url = new URL(ctx.comparisonLink());
        assert.equal(url.pathname,range==="MAX"?"/news/":"/news/compare/"+slug+"/");
        if(range==="MAX")assert.equal(url.searchParams.get("compare"),tickers);
        assert.equal(url.searchParams.get("range"),range);
        assert.equal(url.searchParams.get("lang"),en?"en":null);
      }
    }
    const path = "stories/2026-12-15/a-b_0/";
    assert.equal(ctx.storyPath({event_path:path,event_path_en:"en/"+path}),en?"./en/"+path:"./"+path);
    assert.equal(ctx.storyPath({event_path:"//bad.example",event_path_en:"../"}),"");
  }
});

test("offline cache survives the next timestamp but is scoped to the edition file", async () => {
  const code=python("from brief_enhancers import _PWA_SW_JS\nprint(_PWA_SW_JS)");
  const handlers={}, entries=new Map(), origin="https://sample.github.io";
  const full=JSON.stringify({generated_ts:1797858000,date:"2026-12-21",generated_at:"2026-12-21 21:00",
    feeds_ok:1,feeds_total:1,events:[{id:"one",title:"Title",source:"RSS",category:"world",url:"https://example.test/one"}]});
  let online=true;
  const ctx={URL,Response,location:{origin},self:{addEventListener:(key,fn)=>handlers[key]=fn},
    caches:{open:async()=>({put:async(k,v)=>entries.set(k,v)}),match:async k=>entries.get(k)?.clone()},
    fetch:async()=>{if(!online) throw new Error("offline");return new Response(full)}};
  vm.runInNewContext(code,ctx);
  const get=path=>new Promise(resolve=>handlers.fetch({request:{url:origin+path,method:"GET"},respondWith:resolve}));
  await get("/news/data/latest.json?t=100");
  online=false;
  assert.equal(await (await get("/news/data/latest.json?t=120")).text(),full);
  assert.equal((await get("/news/data/latest-top.json?t=120")).type,"error");
  assert.equal((await get("/other/data/latest.json?t=120")).type,"error");
});
