import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../brief_runner/lab/lab.js", import.meta.url), "utf8");

function openCase({ clipboard, legacy = false }) {
  const events = [];
  const calls = {};
  const manual = { focus() {}, select() {} };
  const feedback = {};
  const state = { events, manual, feedback };
  const button = { addEventListener(name, fn) { calls[name] = fn; } };
  const panel = {
    dataset: { permalink: "./" },
    querySelectorAll: () => [],
    querySelector: sel => ({ ".share": button, ".manual": manual, ".feedback": feedback })[sel],
  };
  const search = legacy ? "?lang=en&utm_source=example" : "?owner=1&utm_source=example&filter=test";
  const document = {
    documentElement: { lang: legacy ? "zh-CN" : "en", classList: { add() {} } },
    getElementById: key => key === "language" ? { href: "https://example.org/custom/en/lab/dedup/" } : { addEventListener() {} },
    querySelectorAll: sel => sel === ".case" ? [panel] : [],
  };
  runInNewContext(source, {
    URL, URLSearchParams, document, navigator: { clipboard },
    location: {
      search, hash: "#markets", href: "https://example.org/custom/en/lab/dedup/models/" + search + "#download",
      replace: value => { state.redirect = value; },
    },
    window: { addEventListener() {}, sbPulse: (...args) => events.push(args) },
  });
  return { state, click: calls.click };
}

const publicLink = "https://example.org/custom/en/lab/dedup/models/?utm_source=dedup_share";

test("case share links drop the incoming campaign, private query and hash", async () => {
  let value;
  const { state, click } = openCase({ clipboard: { writeText: async text => { value = text; } } });
  await click();
  assert.equal(value, publicLink);
  assert.deepEqual(state.events, [["brief_share", "dedup_link"]]);
  assert.equal(state.manual.hidden, true);
});

test("a blocked clipboard offers the clean URL without counting a successful copy", async () => {
  const { state, click } = openCase({});
  await click();
  assert.equal(state.manual.value, publicLink);
  assert.equal(state.manual.hidden, false);
  assert.deepEqual(state.events, []);
});

test("legacy English links preserve the chosen example and source through the redirect", () => {
  const { state } = openCase({ legacy: true });
  assert.equal(state.redirect, "https://example.org/custom/en/lab/dedup/?utm_source=example#markets");
});
