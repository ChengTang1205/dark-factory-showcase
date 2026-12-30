import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const page = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
function section(start, finish) {
  const a = page.indexOf(start), b = page.indexOf(finish, a);
  assert.ok(a >= 0 && b > a);
  return page.slice(a, b);
}
const ctx = vm.createContext({
  URL, CAT_LABEL:{}, CAT_EN:{}, ASSET_EN_NAMES:{NVDA:"NVIDIA", "0700.HK":"Tencent"},
  entityName:x=>x, sourceName:ev=>ev.source,
});
vm.runInContext(
  section("function reportKey(", "function reportsOf(") +
  section("function matchesAsset(", "function personalMatch(") +
  section("function storySearchText(", "function watchTermLabel(") +
  section("const sparkSvg =", "const storyImpact =") +
  section("function fmtPx(", "function fmtVol(") +
  section("function marketQuoteParts(", "function renderTapeAndMarket(") +
  section("function marketTapeItems(", "function renderWatchHeadlines("),ctx);
const pinned = [{symbol:"0700.HK",label:"腾讯"}, {symbol:"NVDA",label:"英伟达"}];

test("the watchlist leads the tape without displacing unique index quotes",()=>{
  const market = [{symbol:"^GSPC",tape:true}, {symbol:"NVDA",tape:true}, {symbol:"MSFT"}];
  const symbols = items => Array.from(items,x=>x.symbol);
  assert.deepEqual(symbols(ctx.marketTapeItems(market,[])), ["^GSPC","NVDA"]);
  assert.deepEqual(symbols(ctx.marketTapeItems(market,pinned)), ["0700.HK","NVDA","^GSPC"]);
  assert.deepEqual(symbols(ctx.marketTapeItems([],pinned)), ["0700.HK","NVDA"]);
  assert.equal(market[0].symbol, "^GSPC");
});

test("watchlist news requires a title or entity and deduplicates stories and tracked links",()=>{
  const events = [
    {id:"other",title:"Chips",snippet:"NVDA",category:"ai_tech"},
    {id:"substring",title:"devNVDAtool"},
    {id:"match",title:"腾讯 x NVIDIA",url:"https://paper.test/a?utm_source=share"},
    {id:"match",title:"NVDA"},
    {id:"repeat",title:"Tencent story",url:"https://paper.test/a#comments"},
    {id:"entity",title:"Developer conference",entities:["英伟达"]},
    {id:"extra",title:"Chip report",title_zh:"英伟达财报"}
  ];
  const picks = (tickers, terms=[]) => Array.from(ctx.watchHeadlinePicks(events, tickers, terms),x=>[x.ev.id, x.symbol]);
  assert.deepEqual(picks([]), []);
  assert.deepEqual(picks(pinned), [["match","0700.HK"], ["entity","NVDA"]]);
  assert.deepEqual(picks(pinned,["!conference"]), [["match","0700.HK"], ["extra","NVDA"]]);
  assert.deepEqual(picks([{symbol:"UNKNOWN"}]), []);
  events[2].cross_language_ids = ["entity"];
  assert.deepEqual(picks(pinned), [["match","0700.HK"], ["extra","NVDA"]]);
});

test("missing quotes and partial series never produce made-up trends or changes",()=>{
  const parts = ctx.marketQuoteParts;
  assert.equal(parts({price:null, pct:0}).px, "—");
  assert.equal(parts({price:null, pct:0}).pct, "");
  assert.equal(parts({price:100, pct:null}).pct, "");
  assert.match(parts({price:100, pct:0}).pct, /\+0\.00%/);
  assert.equal(parts({price:100, pct:1, spark:[null, 100]}).spark, "");
  assert.match(parts({price:100, pct:1, spark:[99, 100]}).spark, /<svg/);
});
