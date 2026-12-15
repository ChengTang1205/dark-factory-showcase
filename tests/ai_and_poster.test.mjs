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

const icsStart = flagship.indexOf("function buildDailyCalendarIcs(");
const icsEnd = flagship.indexOf("\n// Zero-account retention hooks:", icsStart);
assert.ok(icsStart > 0 && icsEnd > icsStart, "buildDailyCalendarIcs helper found");
const icsCtx = {};
vm.runInNewContext(flagship.slice(icsStart, icsEnd), icsCtx);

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

test("buildDailyCalendarIcs emits RFC-5545 daily 08:30 reminders in CN and EN", () => {
  const before830 = new Date(2026, 11, 15, 7, 15, 0);
  const zhIcs = icsCtx.buildDailyCalendarIcs(false, "https://signal-brief-e8i.pages.dev", before830);
  assert.match(zhIcs, /^BEGIN:VCALENDAR\r\n/);
  assert.match(zhIcs, /DTSTART:20261215T083000\r\n/);
  assert.match(zhIcs, /RRULE:FREQ=DAILY\r\n/);
  assert.match(zhIcs, /URL:https:\/\/signal-brief-e8i\.pages\.dev\/\?lang=zh&utm_source=calendar_reminder\r\n/);
  assert.match(zhIcs, /BEGIN:VALARM\r\nTRIGGER:-PT0M\r\n/);
  assert.match(zhIcs, /SUMMARY:信号早报/);
  const forkIcs = icsCtx.buildDailyCalendarIcs(false, "https://user.github.io/brief/", before830);
  assert.ok(forkIcs.includes("URL:https://user.github.io/brief/?lang=zh&utm_source=calendar_reminder"));

  const after830 = new Date(2026, 11, 15, 9, 0, 0);
  const enIcs = icsCtx.buildDailyCalendarIcs(true, "https://signal-brief-e8i.pages.dev/", after830);
  assert.match(enIcs, /DTSTART:20261216T083000\r\n/);
  assert.match(enIcs, /URL:https:\/\/signal-brief-e8i\.pages\.dev\/\?lang=en&utm_source=calendar_reminder\r\n/);
  assert.match(enIcs, /SUMMARY:Signal Brief/);
  assert.match(enIcs, /END:VCALENDAR\r\n$/);

  assert.match(flagship, /id="installAppBtn"/);
  assert.match(flagship, /id="calRemindBtn"/);
  assert.match(flagship, /beforeinstallprompt/);
});
