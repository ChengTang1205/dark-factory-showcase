import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const aiCandidate1 = new URL("../cloudflare_ai_worker/src/index.js", import.meta.url);
const aiCandidate2 = new URL("../workers/ai_qa/src/index.js", import.meta.url);
const aiWorkerUrl = existsSync(aiCandidate1) ? aiCandidate1 : aiCandidate2;
const { buildMessages } = await import(aiWorkerUrl);

const flagship = readFileSync(new URL("../brief_runner/flagship_index.html", import.meta.url), "utf8");
const wrapStart = flagship.indexOf("function wrapLines(");
const wrapEnd = flagship.indexOf("\nfunction linkTo(", wrapStart);
assert.ok(wrapStart > 0 && wrapEnd > wrapStart, "wrapLines helper found");
const wrapCtx = {};
vm.runInNewContext(flagship.slice(wrapStart, wrapEnd), wrapCtx);

test("AI worker uses English system prompts and labels when lang=en", () => {
  const art = buildMessages({
    mode: "article",
    lang: "en",
    title: "Oracle beats on revenue and guidance",
    source: "CNBC",
    snippet: "Cloud revenue jumped 80%.",
    question: "What are the key takeaways?",
  });
  assert.match(art[0].content, /in English/i);
  assert.doesNotMatch(art[0].content, /简体中文/);
  assert.match(art[1].content, /\[Headline\]/);

  const brief = buildMessages({
    mode: "brief",
    lang: "en",
    scope: "Global Briefing",
    contextList: ["1. Oracle beats revenue"],
    question: "Summarize key themes",
  });
  assert.match(brief[0].content, /authoritative English/i);
  assert.match(brief[1].content, /\[Key Stories\]/);

  const zh = buildMessages({
    mode: "article",
    lang: "zh",
    title: "测试新闻",
    question: "核心影响是什么？",
  });
  assert.match(zh[0].content, /简体中文/);
  assert.match(zh[1].content, /【标题】/);
});

test("Daily Poster wrapLines preserves English word boundaries and wraps CJK cleanly", () => {
  const fakeCtx = { measureText: (s) => ({ width: Array.from(s).reduce((w, ch) => w + (/[\u3400-\u9fff]/.test(ch) ? 16 : 9), 0) }) };
  const enLines = wrapCtx.wrapLines(
    fakeCtx,
    "AI safety and refreshing new products drive remote cloud revenue higher",
    220,
    4
  );
  assert.ok(enLines.length >= 2);
  for (const line of enLines) {
    assert.doesNotMatch(line, /\bsaf$/);
    assert.doesNotMatch(line, /^ety\b/);
    assert.doesNotMatch(line, /\brefresh$/);
  }
  assert.equal(enLines.join(" "), "AI safety and refreshing new products drive remote cloud revenue higher");

  const truncated = wrapCtx.wrapLines(
    fakeCtx,
    "AI safety and refreshing new products drive remote cloud revenue higher this quarter",
    160,
    2
  );
  assert.equal(truncated.length, 2);
  assert.ok(truncated[1].endsWith("…"));

  const zhLines = wrapCtx.wrapLines(fakeCtx, "全球高信号财经科技与人工智能实时早报测试长句自动换行", 160, 3);
  assert.equal(zhLines.length, 3);
});
