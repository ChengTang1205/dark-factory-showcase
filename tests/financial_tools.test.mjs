import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const app = {URL};
vm.runInNewContext(readFileSync(new URL("../brief_runner/tools/tools.js", import.meta.url), "utf8"), app);

test("effective annual return compounds from month to month", () => {
  const history = app.projectBalance(10000, 0, 5, 10, "end");
  assert.equal(history.length, 10);
  assert.equal(history.at(-1).balance.toFixed(2), "16288.95");
  assert.equal(history.at(-1).cost, 10000);
});

test("recurring deposits handle timing, zero and negative rates", () => {
  const amount = (annual, timing) => app.projectBalance(100, 50, annual, 1, timing)[0].balance;
  assert.equal(amount(0, "start"), 700);
  assert.equal(amount(0, "end"), 700);
  assert.equal(amount(-100, "start"), 0);
  assert.equal(amount(-100, "end"), 50);
  assert.ok(Math.abs((amount(5, "start") - amount(5, "end")) - 2.5) < 1e-8);
  assert.ok(amount(-5, "start") < amount(-5, "end"));
});

test("comparison keeps two to four distinct tickers, including non-US symbols", () => {
  assert.equal(app.normalizeSymbols(" nvda， TSM nvda"), "NVDA,TSM");
  assert.equal(app.normalizeSymbols("0700.hk, ^GSPC, BTC-USD, GC=F"), "0700.HK,^GSPC,BTC-USD,GC=F");
  assert.equal(app.normalizeSymbols("QQQ QQQ"), "");
  assert.equal(app.normalizeSymbols("A,B,C,D,E"), "");
  assert.equal(app.normalizeSymbols("TSM,?q"), "");
});

test("backtest uses consecutive completed months in New York and buys fractional shares", () => {
  const prices = {
    symbol: "QQQ", ok: true, interval: "1mo",
    series: [
      { t: Date.UTC(2026, 11, 1, 5) / 1000, c: 80 },
      { t: Date.UTC(2027, 0, 1, 5) / 1000, c: 120 },
      { t: Date.UTC(2027, 1, 1, 5) / 1000, c: 800 },
      { t: Date.UTC(2027, 1, 3, 21) / 1000, c: 999 },
    ],
  };
  const now = new Date("2027-02-04T00:00Z");
  const history = app.monthlyPurchases(prices, "QQQ", 2, 100, now);
  assert.equal(history[0].month, "2026-12");
  assert.equal(history[1].month, "2027-01");
  assert.equal(history[1].value.toFixed(2), "250.00");
  const beforeLocalMidnight = new Date("2027-02-01T04:59Z");
  assert.equal(app.monthlyPurchases(prices, "QQQ", 1, 100, beforeLocalMidnight)[0].month, "2026-12");
  assert.throws(() => app.monthlyPurchases(prices, "QQQ", 3, 100, now), /missing/);
  assert.throws(() => app.monthlyPurchases(prices, "SPY", 1, 100, now), /unavailable/);
  assert.throws(() => app.monthlyPurchases({...prices, interval: "1wk"}, "QQQ", 2, 100, now), /unavailable/);
});

test("tool shares retain the English view without including unrelated input", () => {
  const href = "https://example.org/custom/tools/dca-calculator/?lang=en&initial=100#history";
  assert.equal(app.shareToolUrl(href, true).href,
    "https://example.org/custom/tools/dca-calculator/?utm_source=tools_share&lang=en");
  assert.equal(app.shareToolUrl(href, false).href,
    "https://example.org/custom/tools/dca-calculator/?utm_source=tools_share");
});
