import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
const code = html.slice(html.indexOf("function crossLanguagePeers("), html.indexOf("function reportHeadline("));

function reader(english) {
  const en = {id:"en", title:"Model code stolen", lang:"en", cross_language_ids:["zh"], related_ids:["zh","older"]};
  const zh = {id:"zh", title:"模型代码<被盗>", lang:"zh", cross_language_ids:["en"]};
  const ctx = {
    D: {events:[en,zh]}, tx:(a,b) => english ? b : a,
    fmtRel:() => "12:00", sourceName:() => "Source", reportHeadline:r => r.title,
    esc:s => s.replaceAll("<","&lt;").replaceAll(">","&gt;"),
  };
  vm.runInNewContext(code, ctx);
  return {ctx, en, zh};
}

test("both editions link to a separate original language group and escape its headline", () => {
  for (const english of [false, true]) {
    const {ctx, en, zh} = reader(english);
    const entry = ctx.crossLanguageEntry(en);
    assert.match(entry, /data-open="zh" data-open-tab="sources"/);
    assert.doesNotMatch(entry, /<被盗>/);
    assert.match(entry, english ? /Related Chinese coverage/ : /相关中文报道/);
    assert.match(ctx.crossLanguageEntry(zh), english ? /Related English coverage/ : /相关英文报道/);
    assert.match(ctx.crossLanguageDetails(en), /data-related="zh"/);
    assert.match(ctx.crossLanguageDetails(en), /&lt;被盗&gt;/);
    assert.deepEqual(ctx.otherRelatedIds(en), ["older"]);
  }
});

test("avoid stale, self-referential, same-language and partial links", () => {
  const {ctx, en, zh} = reader(false);
  assert.equal(ctx.crossLanguageEntry({...en}), "");
  ctx.D._partial = true;
  assert.equal(ctx.crossLanguageEntry(en), "");
  ctx.D._partial = false;
  zh.others = [en];
  assert.equal(ctx.crossLanguageDetails(en), "");
  en.cross_language_ids = ["en","missing"];
  assert.equal(ctx.crossLanguageEntry(en), "");
  delete en.cross_language_ids;
  assert.equal(ctx.crossLanguageDetails(en), "");
});
