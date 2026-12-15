import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../brief_runner/tools/tools.js", import.meta.url), "utf8");

test("a chart share stays on its comparison page and preserves the selected range", async () => {
  const location = new URL("https://brief.test/app/compare/qqq-vs-voo/?view=chart&lang=en&range=3Y&extra=1");
  const listeners = {};
  const pulse = [];
  const node = props => ({
    setAttribute(name, value) { this[name] = value; },
    addEventListener(name, fn) { listeners[this.id + name] = fn; },
    ...props,
  });
  const periods = ["1M", "1Y", "3Y"];
  const buttons = periods.map(period => node({id: period, dataset: {period}}));
  const panels = periods.map(range => ({dataset: {range}}));
  const elements = {
    comparison: {dataset: {}, querySelectorAll: s => s === "[data-period]" ? buttons : panels},
    "expand-chart": node({id: "expand", href: "https://brief.test/app/?compare=QQQ,VOO&lang=en"}),
    "lang-switch": node({}),
    copy: node({id: "copy"}),
    status: {},
  };
  let copied;
  vm.runInNewContext(source, {
    URL, URLSearchParams, location,
    window: {sbPulse: (...args) => pulse.push(args)},
    navigator: {clipboard: {writeText: async text => { copied = new URL(text); }}},
    history: {replaceState: (_state, _title, url) => { location.href = url.href; }},
    document: {
      documentElement: {}, links: [],
      querySelector: () => ({}), querySelectorAll: () => [],
      getElementById: key => elements[key],
    },
  });
  assert.deepEqual(panels.map(p => p.hidden), [true, true, false]);
  assert.equal(location.pathname, "/app/compare/qqq-vs-voo/");
  listeners["1Mclick"]();
  assert.deepEqual(panels.map(p => p.hidden), [false, true, true]);
  assert.equal(new URL(elements["expand-chart"].href).searchParams.get("range"), "1M");
  assert.equal(new URL(elements["lang-switch"].href, location).searchParams.get("range"), "1M");
  await listeners.copyclick();
  assert.equal(copied.pathname, location.pathname);
  assert.deepEqual(Object.fromEntries(copied.searchParams),
    {view: "chart", range: "1M", lang: "en", utm_source: "compare_share"});
  assert.deepEqual(pulse, [["tool_use", "compare_range"], ["brief_share", "compare_link"]]);
});
