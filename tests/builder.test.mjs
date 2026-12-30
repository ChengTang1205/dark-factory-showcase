import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import test from "node:test";
import vm from "node:vm";

const page = execFileSync("python3", ["-B", "-c", [
  "from tempfile import TemporaryDirectory",
  "from pathlib import Path",
  "from brief_runner.brief_builder import write_builder",
  "with TemporaryDirectory() as folder:",
  "    write_builder(Path(folder), 'https://sample.github.io/my-brief/', {'events':[{'id':'ev1','title':'Example issue','title_zh':'今日早报','source':'Sample'}]})",
  "    print((Path(folder) / 'builder/index.html').read_text(encoding='utf-8'))",
].join("\n")], {cwd: new URL("../", import.meta.url), encoding: "utf8"});

function loadBuilder(settings, search = "?lang=en") {
  // The generated page only needs these DOM operations to edit and export a config.
  function element() {
    return {
      value: "", children: [],
      add() {}, reset() {},
      showModal() { this.open = true; },
      close() { this.open = false; },
      focus() { this.focused = true; },
      scrollIntoView() { this.scrolled = true; },
      append(...items) { this.children.push(...items); },
      replaceChildren() { this.children = []; },
      setAttribute(name, value) { this[name] = value; },
      removeAttribute(name) { delete this[name]; },
    };
  }
  const nodes = Object.fromEntries([...page.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], element()]));
  nodes.settings.textContent = settings || page.match(/id="settings" type="application\/json">([\s\S]*?)<\/script>/)[1];
  const document = {
    documentElement: {}, getElementById: id => nodes[id],
    querySelectorAll: () => [], createElement: element,
  };
  let blob, version = 0;
  class TestUrl extends URL {
    static createObjectURL(value) { blob = value; return "blob:test" + (++version); }
    static revokeObjectURL() {}
  }
  const js = page.match(/<script>([\s\S]*?)<\/script>/)[1];
  vm.runInNewContext(js, {
    document, window: {}, URL: TestUrl, URLSearchParams, Blob,
    navigator: {clipboard: {writeText: async link => { nodes.copied = link; }}},
    location: {search, href: "https://sample.github.io/my-brief/builder/" + search + "#private"}, Option: class {},
  });
  return {nodes, download: async () => JSON.parse(await blob.text())};
}

test("front page preview follows the selected sources and local exclusions", () => {
  const {nodes} = loadBuilder(JSON.stringify({feeds:[{name:"Sample",category:"finance",url:"https://example.org/rss"}], topic_keywords:{finance:[]}}));
  nodes.showMock.onclick();
  assert.equal(nodes.mock.open, true);
  const link = nodes.mockCards.children[0].children[1];
  assert.equal(link.textContent, "Example issue");
  assert.equal(link.href, "../?lang=en&event=ev1");
  nodes.mute.value = "Example";
  nodes.mute.oninput();
  assert.equal(nodes.showMock.disabled, true);
});

test("available presets export nonempty source lists and preserve feed metadata", async () => {
  assert.match(page, /href="https:\/\/sample.github.io\/my-brief\/builder\/"/);
  const {nodes, download} = loadBuilder();
  const original = JSON.parse(nodes.settings.textContent);
  assert.deepEqual(await download(), original);
  assert.equal(nodes.presets.children.length, 10);
  for (const button of nodes.presets.children) {
    if (button.disabled) continue; // A fork may keep only one category.
    button.onclick();
    const config = await download();
    assert.ok(config.feeds.length);
    for (const feed of config.feeds) {
      assert.deepEqual(feed, original.feeds.find(item => item.url === feed.url));
    }
  }
  nodes.none.onclick();
  assert.equal(nodes.download.href, undefined);
});

test("custom feed, ranking rules and delivery instructions are independent", async () => {
  const {nodes, download} = loadBuilder();
  nodes.none.onclick();
  nodes.name.value = "My feed";
  nodes.url.value = "https://example.org/rss";
  nodes.category.value = "finance";
  nodes.lang.value = "en";
  nodes.custom.onsubmit({preventDefault() {}});
  nodes.boost.value = "New Term，New Term\nSecond";
  nodes.mute.value = "Promo text";
  nodes.boost.oninput();
  nodes.delivery.value = "telegram";
  nodes.delivery.onchange();
  const result = await download();
  assert.equal(result.feeds.length, 1);
  assert.equal(result.feeds[0].name, "My feed");
  assert.deepEqual(result.boost_keywords.slice(-2), ["New Term", "Second"]);
  assert.equal(result.mute_keywords.at(-1), "Promo text");
  assert.match(nodes.secrets.textContent, /TELEGRAM_BOT_TOKEN/);
  assert.doesNotMatch(JSON.stringify(result), /TELEGRAM_BOT_TOKEN/);
});

test("a self-hosted build with a single topic disables empty presets", async () => {
  const settings = JSON.stringify({
    feeds: [{name: "Custom", category: "finance", url: "https://example.org/rss"}],
    boost_keywords: [], mute_keywords: [], topic_keywords: {finance: []},
  });
  const {nodes, download} = loadBuilder(settings);
  assert.equal(nodes.presets.children.filter(button => !button.disabled).length, 2);
  assert.deepEqual(await download(), JSON.parse(settings));
});

test("shared presets restore public selections and exclude private input", async () => {
  const {nodes, download} = loadBuilder(null, "?lang=en&preset=nba&token=private");
  const config = await download();
  assert.ok(config.feeds.length && config.feeds.every(f => /NBA/i.test(f.name)));
  nodes.boost.value = "private phrase";
  nodes.boost.oninput();
  await nodes.sharePreset.onclick();
  const url = new URL(nodes.copied);
  assert.equal(url.pathname, "/my-brief/builder/");
  assert.equal(url.hash, "");
  assert.deepEqual(Object.fromEntries(url.searchParams), {lang:"en", preset:"nba", utm_source:"builder_share"});
  nodes.download.onclick();
  assert.equal(nodes.support.hidden, false);
  nodes.none.onclick();
  assert.equal(nodes.sharePreset.disabled, true);
});

test("preview exports the current config and leads to keyboard-accessible publishing steps", async () => {
  for (const lang of ["zh", "en"]) {
    const config = {feeds:[{name:"Sample", category:"ai_tech", url:"https://example.org/rss"}]};
    const {nodes, download} = loadBuilder(JSON.stringify(config), "?preset=ai&lang=" + lang);
    const initial = nodes.download.href;
    nodes.boost.value = "local keyword";
    nodes.boost.oninput();
    nodes.showMock.onclick();
    assert.equal(nodes.mock.open, true);
    assert.notEqual(nodes.mockDownload.href, initial);
    assert.equal(nodes.mockDownload.href, nodes.download.href);
    assert.equal((await download()).boost_keywords.at(-1), "local keyword");
    nodes.mockDownload.onclick();
    assert.equal(nodes.support.hidden, false);
    nodes.mockGuide.onclick();
    assert.equal(nodes.mock.open, false);
    assert.equal(nodes.createRepo.focused, true);
    assert.equal(nodes.publishSteps.scrolled, true);
    nodes.none.onclick();
    assert.equal(nodes.mockDownload.href, undefined);
    assert.equal(nodes.mockDownload["aria-disabled"], "true");
  }
});
