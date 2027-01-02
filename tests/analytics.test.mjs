import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { timingSafeEqual } from "node:crypto";
import { runInNewContext } from "node:vm";
import { RadarBuffer } from "../cloudflare_subscribe_worker/src/radar.js";
import { handlePulse, handleStatsData, handleStatsPage } from "../cloudflare_subscribe_worker/src/analytics.js";

const origin = "https://brief.test";
const endpoint = origin + "/pulse";

function fixture(t) {
  // Cloudflare's SubtleCrypto includes this extension.
  crypto.subtle.timingSafeEqual ??= timingSafeEqual;
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../cloudflare_subscribe_worker/schema.sql", import.meta.url), "utf8"));
  const env = {
    STATS_ADMIN_KEY: "test-only",
    DB: {
      prepare(sql) {
        const statement = db.prepare(sql);
        let args = [];
        return {
          bind(...values) { args = values; return this; },
          first: () => statement.get(...args),
          run: () => statement.run(...args),
          all: () => ({ results: statement.all(...args) }),
        };
      },
    },
  };
  t.after(() => db.close());
  return { db, env };
}

async function dashboard(env, range = "7d") {
  const url = new URL(origin + "/stats/data?range=" + range);
  const request = new Request(url, { headers: { authorization: "Bearer test-only" } });
  const response = await handleStatsData(request, env, url);
  assert.equal(response.status, 200);
  return response.json();
}

test("reader and tool events reach the dashboard without double counting", async t => {
  const { env } = fixture(t);
  const events = new Set(["outbound", "mcp_modal_open", "asset_compare_modal", "mcp_copy", "watch_updates"]);
  for (const path of ["flagship_index.html", "brief_builder.py", "lab/lab.js", "tools/tools.js"]) {
    const source = readFileSync(new URL("../brief_runner/" + path, import.meta.url), "utf8");
    for (const match of source.matchAll(/sbPulse(?:\?\.)?\("([a-z_]+)"/g)) events.add(match[1]);
  }
  async function post(event, target = "", bot = false) {
    const request = new Request(endpoint, {
      method: "POST",
      headers: { Origin: origin, "User-Agent": "Mozilla/5.0" },
      body: JSON.stringify({ e: "engage", event, t: target, cid: bot ? "robot" : "reader", wd: bot, u: "daily_poster" }),
    });
    return (await handlePulse(request, env, {}, new Set([origin]))).status;
  }
  assert.equal(await post("pv"), 204);
  for (const event of events) assert.equal(await post(event), 204, event);
  assert.equal(await post("outbound", "github_template"), 204);
  assert.equal(await post("outbound", "github_header_star"), 204);
  assert.equal(await post("outbound", "github_source", true), 204);
  assert.equal(await post("unknown"), 400);
  const { summary, features } = await dashboard(env);
  for (const metric of ["uv", "share_uv", "github_uv", "template_uv", "tool_uv"]) {
    assert.equal(summary[metric], 1, metric);
  }
  assert.equal(features.find(row => row.name === "outbound").cnt, 3);
});

test("first external channel credits subsequent actions and excludes bots and immature D1 cohorts", async t => {
  const { db, env } = fixture(t);
  const now = Date.now();
  const day = n => new Date(now + 28800000 + n * 86400000).toISOString().slice(0, 10);
  const hit = db.prepare(`INSERT INTO site_events
    (ts, day_cst, hour_cst, visitor_hash, client_id, event_type, target, utm_source, ref_host, is_bot)
    VALUES (?, ?, '12', ?, ?, ?, ?, ?, ?, ?)`);
  function visit(cid, n, kind = "pv", target = "", source = "", ref = "", bot = 0) {
    // Equal timestamps exercise the event ID tie-breaker.
    hit.run(now + n * 86400000, day(n), cid + day(n), cid, kind, target, source, ref, bot);
  }
  const visitor = db.prepare(`INSERT INTO site_visitors
    (client_id,first_day_cst,last_day_cst,last_ts,visit_days) VALUES(?,?,?,?,?)`);
  visitor.run("a", day(-3), day(-2), now, 2);
  visitor.run("b", day(-3), day(-3), now, 1);
  visitor.run("c", day(-1), day(0), now, 2);
  visitor.run("d", day(0), day(0), now, 1);
  visit("a", -3, "pv", "", "tools_compare");
  visit("a", -3, "outbound", "github_template");
  visit("a", -3, "pv", "", "story_share", "example.org");
  visit("a", -3, "article_click", "github_story");
  visit("a", -3, "outbound", "github_story");
  visit("a", -3, "engage", "builder_preset_ai");
  visit("a", -3, "tool_use", "builder_download");
  visit("a", -3, "pv", "", "other");
  visit("a", -2);
  visit("a", -2); // A second page view must not inflate D1's numerator or denominator.
  visit("b", -3, "pv", "", "", "source.test");
  visit("b", -3);
  visit("b", -2, "engage");
  visit("b", -2, "pv", "", "", "", 1);
  visit("c", -1);
  visit("c", -1, "brief_share", "claude");
  visit("c", 0);
  visit("d", 0, "pv", "", "daily_poster");
  visit("d", 0, "pv", "", "daily_poster");
  visit("d", 0, "pv", "", "calendar_reminder");
  visit("d", 0, "brief_share", "daily_poster");
  for (const target of ["calendar_ics","pwa_install_prompt","pwa_installed","dedup_run"]) {
    visit("d", 0, "tool_use", target);
  }
  visit("bot", 0, "outbound", "github_footer", "", "", 1);
  visit("old", -8);
  const report = await dashboard(env);
  assert.deepEqual(report.retention, { eligible: 2, retained: 1, last_cohort_day: day(-2), d1_pct: 50 });
  assert.deepEqual(report.first_channels.find(row => row.channel === "utm:story_share"), {
    channel: "utm:story_share", uv: 1, pv: 4, action_uv: 1, github_uv: 1,
    star_uv: 0, template_uv: 0, download_uv: 1, repeat_uv: 1,
    article_uv: 0, coverage_open_uv: 0, story_follow_uv: 0, tracked_open_uv: 0,
  });
  assert.equal(report.first_channels.length, 4);
  assert.equal(report.first_channels.find(row => row.channel === "source.test").repeat_uv, 0);
  assert.equal(report.first_channels.reduce((sum, row) => sum + row.uv, 0), 4);
  assert.deepEqual(report.github_entries, [
    { target: "github_story", uv: 1, cnt: 2 }, { target: "github_template", uv: 1, cnt: 1 },
  ]);
  assert.deepEqual(report.share_sources, [
    { source: "daily_poster", uv: 1, pv: 2 }, { source: "story_share", uv: 1, pv: 1 },
  ]);
  assert.equal(report.summary.share_uv, 2);
  assert.equal(report.features.find(row => row.name === "mcp_copy").uv, 1);
  assert.equal(report.summary.tool_uv, 0);
  for (const name of ["share_action","github","template","builder","download","lab","calendar","reminder","install_prompt","installed"]) {
    assert.equal(report.summary[name + "_uv"], 1, name);
  }
  assert.equal((await dashboard(env, "today")).retention.d1_pct, null);
  for (const [range, buckets] of [["constructor", 24], ["7d", 7], ["14d", 14], ["30d", 30]]) {
    const data = await dashboard(env, range);
    assert.equal(data.trend.length, buckets);
    assert.equal(data.summary.uv, range === "constructor" ? 2 : range === "7d" ? 4 : 5);
  }
});

test("private dashboard renders escaped channel labels even when GitHub is unavailable", async t => {
  const { env, db } = fixture(t);
  const url = new URL(origin + "/stats");
  for (const handler of [handleStatsPage, handleStatsData]) {
    assert.equal((await handler(new Request(url), env, url)).status, 401);
  }
  const request = new Request(url, { headers: { authorization: "Bearer test-only" } });
  const html = await (await handleStatsPage(request, env, url)).text();
  const post = new Request(endpoint, {
    method: "POST", headers: { Origin: origin, "User-Agent": "Mozilla/5.0" },
    body: JSON.stringify({ event: "search_ticker", t: "private", p: "/tools/?q=private" }),
  });
  await handlePulse(post, env, {}, new Set([origin]));
  assert.deepEqual({ ...db.prepare("SELECT target,path FROM site_events").get() }, { target: "", path: "/tools/" });
  const data = await dashboard(env, "today");
  data.first_channels.push({ channel: "<img>" });
  data.session_channels.push({ channel: "<script>" });
  data.star_placements.push({ target: "github_lab_star", seen_uv: 4, seen_click_uv: 1, click_uv: 2, dismiss_uv: 0 });
  data.coverage_total = { target: null, seen_uv: 5, eligible_uv: 4, open_uv: 3, seen_open_uv: 2 };
  data.recent_feed.push({ ...data.recent_feed[0], event: "engage", target: "coverage_view_card" });
  const nodes = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], { addEventListener() {} }]));
  runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
    location: url, URLSearchParams, setTimeout() {}, clearTimeout() {},
    document: { addEventListener() {}, getElementById: id => nodes[id] },
    fetch: async path => ({ ok: path.startsWith("/stats/data?"), json: async () => data }),
  });
  await new Promise(resolve => setImmediate(resolve));
  assert.doesNotMatch(nodes.metaTime.textContent, /加载失败/);
  assert.match(nodes.channels.innerHTML, /&lt;img&gt;/);
  assert.match(nodes.sessionChannels.innerHTML, /&lt;script&gt;/);
  assert.match(nodes.starPlacements.innerHTML, /去重案例.*25.00%/);
  assert.match(nodes.coveragePlacements.innerHTML, /三处合计.*50\.00%.*欢迎卡.*新闻卡片.*归档页/);
  assert.doesNotMatch(nodes.coveragePlacements.innerHTML, /Infinity|NaN|undefined/);
  assert.match(nodes.coverageSteps.innerHTML, /主动打开.*详情弹层打开.*欢迎卡打开/);
  assert.match(nodes.feedBody.innerHTML, /看到对读入口/);
  assert.match(nodes.followupSteps.innerHTML, /点击追踪入口.*追踪事件.*取消追踪.*成功复制每日对读 RSS/);
  assert.match(nodes.playSteps.innerHTML, /选择真实案例/);
  assert.match(nodes.otherTools.innerHTML, /打开自建示例站点/);
  assert.doesNotMatch(nodes.starPlacements.innerHTML, /Infinity|NaN/);
  assert.match(nodes.conversions.innerHTML, /暂无完整样本/);
  assert.match(nodes.subscriptionSteps.innerHTML, /新增登记.*更新登记.*提交未确认.*旧版成功提交/);
  assert.match(nodes.followupSteps.innerHTML, /看到跟进.*打开跟进.*每日对读 RSS 到站/);
  assert.match(nodes.playSteps.innerHTML, /分组页到达.*自填成功.*导出结果.*点击反馈链接/);
  assert.match(nodes.playErrors.innerHTML, /条数不符.*单条过长.*输入总量过大/);
  assert.match(nodes.kAllSub.textContent, /有效邮箱登记/);
  assert.match(nodes.feedBody.innerHTML, /全球搜股/);
});

test("pulse protects search terms and records only repository-bound placements", () => {
  const script = readFileSync(new URL("../brief_runner/pulse.js", import.meta.url), "utf8");
  function run(path, referrer) {
    const data = [], window = {};
    let click;
    const storage = new Map();
    const store = { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) };
    runInNewContext(script, {
      URL, URLSearchParams, window, crypto, location: new URL(path, origin), setInterval() {},
      localStorage: store, sessionStorage: store,
      navigator: { sendBeacon(_url, body) { data.push(JSON.parse(body)); return true; } },
      document: { currentScript: { dataset: { endpoint } }, referrer,
        addEventListener(name, fn) { if (name === "click") click = fn; } },
    });
    function link(path, githubTarget) {
      const a = Object.assign(new URL(path, "https://github.com"), { dataset: { githubTarget }, closest: () => null });
      click({ target: { closest: () => a } });
    }
    return { data, link, emit: window.sbPulse };
  }
  const { data, link, emit } = run("/?utm_source=story_share&q=private", "https://source.test/page?q=private");
  assert.equal(data[0].u, "story_share");
  assert.equal(data[0].r, "https://source.test");
  emit("search_ticker", "private");
  emit("subscribe_open", "private@example.test");
  link("/ChengTang1205/signal-brief", "github_story");
  link("/ChengTang1205/signal-brief/generate", "github_story");
  link("/ChengTang1205/signal-brief", "github_template");
  link("/ChengTang1205/signal-brief/blob/main/tests/test_news_dedup_engine.py");
  link("/ChengTang1205/elsewhere", "github_test");
  assert.deepEqual(data.slice(2).map(e => e.t), ["github_story", "github_template", "github_source", "github_tests"]);
  assert.ok(data.slice(2).every(e => e.e === "article_click" && e.event === "outbound"));
  assert.doesNotMatch(JSON.stringify(data), /private/);
  for (const outcome of ["jump", "subscribed", "updated", "resubscribed", "failed", "submit"]) {
    emit("subscribe_open", outcome);
    assert.equal(data.at(-1).event, "subscribe_open");
    assert.equal(data.at(-1).t, outcome);
  }
  assert.equal(run("/?utm_source=tools", origin).data[0].u, "");
  assert.equal(run("/?owner=1", origin).data.length, 0);
});

test("Star placements are distinct from repository traffic, visits and active engagement", async t => {
  const { db, env } = fixture(t);
  const now = Date.now();
  const day = new Date(now + 8 * 3600000).toISOString().slice(0, 10);
  const add = db.prepare(`INSERT INTO site_events
    (ts, day_cst, hour_cst, visitor_hash, client_id, session_id, event_type, target, utm_source, is_bot)
    VALUES (?, ?, '10', 'hash', ?, ?, ?, ?, ?, ?)`);
  const log = (user, sid, event, target = "", source = "") =>
    add.run(now, day, user, sid, event, target, source, Number(user === "robot"));
  const star = "github_play_star";
  log("one", "tab", "pv", "", "github_readme");
  log("one", "tab", "star_view", star);
  log("one", "tab", "pv", "", "x_merger_02");
  log("one", "tab", "outbound", star); // New arrival, can't claim the earlier view.
  log("one", "tab", "pv");
  log("one", "tab", "engage", "tour_revenue_replay");
  log("one", "tab", "star_view", star);
  log("one", "tab", "outbound", "github_header_star"); // Different placement.
  log("one", "tab", "outbound", star);
  log("one", "tab", "outbound", star);
  log("one", "tab", "outbound", "github_play_engine");
  log("one", "tab", "outbound", "github_lab_tests");
  log("one", "other", "pv", "", "x_merger_02");
  log("one", "other", "tool_use", "dedup_play");
  log("one", "other", "outbound", "github_template");
  log("two", "tab", "pv", "", "reddit_python");
  log("two", "tab", "star_view", star);
  log("two", "tab", "star_dismiss", star);
  log("three", "tab", "pv", "", "reddit_python");
  log("three", "tab", "star_view", star);
  log("three", "other", "pv", "", "reddit_python");
  log("three", "other", "article_click", star);
  log("four", "tab", "pv", "", "reddit_python");
  log("four", "tab", "star_view", star);
  log("robot", "tab", "pv", "", "bot");
  log("robot", "tab", "outbound", star);

  const d = await dashboard(env);
  const s = d.summary;
  assert.equal(s.uv, 4);
  assert.equal(s.pv, 8);
  assert.equal(s.engaged_uv, 2);
  assert.equal(s.star_uv, 2);
  assert.equal(s.star_seen_uv, 4);
  assert.equal(s.star_dismiss_uv, 1);
  assert.equal(s.template_uv, 1);
  assert.equal(s.lab_uv, 1);
  assert.equal(s.code_uv, 1);
  assert.equal(s.tests_uv, 1);
  assert.equal(s.actions, 10);
  assert.ok(!d.features.some(row => row.name.startsWith("star_")));
  assert.ok(!d.top_targets.some(row => row.event_type.startsWith("star_")));
  assert.deepEqual(d.star_total, { target: null, seen_uv: 4, click_uv: 2, seen_click_uv: 1, dismiss_uv: 1 });
  assert.deepEqual(d.star_placements, [
    { target: star, seen_uv: 4, click_uv: 2, seen_click_uv: 1, dismiss_uv: 1 },
    { target: "github_header_star", seen_uv: 0, click_uv: 1, seen_click_uv: 0, dismiss_uv: 0 },
  ]);
  assert.equal(d.first_channels.find(r => r.channel === "utm:github_readme").star_uv, 1);
  assert.equal(d.first_channels.find(r => r.channel === "utm:reddit_python").action_uv, 1);
  assert.equal(d.first_channels.length, 2);
  assert.equal(d.session_channels.length, 3);
  assert.equal(d.session_channels.find(r => r.channel === "utm:github_readme").github_uv, 0);
  assert.equal(d.session_channels.find(r => r.channel === "utm:reddit_python").seen_click_uv, 0);
  assert.deepEqual(d.session_channels.find(r => r.channel === "utm:x_merger_02"), {
    channel: "utm:x_merger_02", visits: 2, uv: 1, lab_uv: 1, play_uv: 0, play_preview_uv: 0, play_run_uv: 0, play_export_uv: 0, play_example_uv: 0, play_custom_uv: 0,
    github_uv: 1, template_uv: 1, star_seen_uv: 1, seen_click_uv: 1,
  });
});

test("Star events negotiate support on the normal PV and only accept enumerated contexts", async t => {
  const { env } = fixture(t);
  const post = (event, target) => handlePulse(new Request(endpoint, {
    method: "POST", headers: { Origin: origin, "User-Agent": "Mozilla/5.0" },
    body: JSON.stringify({ event, t: target, cid: "reader", sid: "tab" }),
  }), env, {}, new Set([origin]));
  const pv = await post("pv", "");
  assert.equal(pv.headers.get("X-SB-Star"), "1");
  assert.equal(pv.headers.get("Access-Control-Expose-Headers"), "X-SB-Star");
  assert.equal((await post("star_view", "github_template")).status, 400);
  assert.equal((await post("star_dismiss", "private")).status, 400);
  assert.equal((await post("star_view", "github_after_use_compare")).status, 204);
  assert.equal((await post("star_dismiss", "github_after_use_compare")).status, 204);
  const d = await dashboard(env);
  assert.equal(d.summary.star_dismiss_uv, 1);
  assert.equal(d.summary.actions, 0);
  assert.equal(d.summary.engaged_uv, 0);
  assert.equal(d.summary.github_uv, 0);
  assert.equal(d.first_channels[0].action_uv, 0);
});

test("Star observer skips partial/background views, handles reused anchors, and preserves legacy clicks", async () => {
  const script = readFileSync(new URL("../brief_runner/pulse.js", import.meta.url), "utf8");
  async function run(modern) {
    const posted = [], listeners = {};
    const link = Object.assign(new URL("https://github.com/ChengTang1205/signal-brief"), {
      dataset: { starContext: "lab_star", githubTarget: "github_lab_star" },
      matches: () => true, isConnected: true, checkVisibility: () => true,
    });
    const document = {
      currentScript: { dataset: { endpoint } }, visibilityState: "hidden",
      querySelectorAll: () => [link],
      addEventListener(name, fn) { listeners[name] = fn; },
    };
    const storage = { getItem: () => null, setItem() {} };
    let intersection, mutation, observed;
    runInNewContext(script, {
      URL, URLSearchParams, document, crypto, location: new URL(origin), window: {}, setInterval() {},
      localStorage: storage, sessionStorage: storage,
      navigator: { sendBeacon(_url, body) { posted.push(JSON.parse(body)); return true; } },
      async fetch(_url, {body}) {
        posted.push(JSON.parse(body));
        return new Response(null, { status: 204, headers: modern ? { "X-SB-Star": "1" } : {} });
      },
      IntersectionObserver: class {
        constructor(fn) { intersection = fn; }
        observe(el) { observed = el; }
        unobserve() { observed = null; }
      },
      MutationObserver: class {
        constructor(fn) { mutation = fn; }
        observe() {}
      },
    });
    const show = ratio => intersection([{ target: observed, isIntersecting: true, intersectionRatio: ratio, intersectionRect: {width: 20, height: 10} }]);
    show(1);
    document.visibilityState = "visible";
    listeners.visibilitychange();
    show(0.3);
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(posted.map(row => row.event), ["pv"]);
    show(1);
    show(1);
    link.dataset.starContext = "after_use_save";
    link.dataset.githubTarget = "github_after_use_save";
    mutation([{ type: "attributes", target: link }]);
    show(1);
    show(1);
    await new Promise(resolve => setImmediate(resolve));
    listeners.click({ target: { closest: selector => selector.startsWith("a") ? link : null } });
    for (const value of ["private", "after_use_save", "after_use_save"]) {
      listeners.click({ target: { closest: selector => selector.startsWith("button") ? {dataset: {starDismiss: value}} : null } });
    }
    await new Promise(resolve => setImmediate(resolve));
    return posted.map(row => [row.event, row.t]);
  }
  const out = ["outbound", "github_after_use_save"];
  assert.deepEqual(await run(false), [["pv", ""], out]);
  assert.deepEqual(await run(true), [
    ["pv", ""], ["star_view", "github_lab_star"], ["star_view", "github_after_use_save"],
    out, ["star_dismiss", "github_after_use_save"],
  ]);
});

test("dashboard pauses hidden tabs, serializes each range and clearly identifies stale or missing data", async t => {
  const { env } = fixture(t);
  const url = new URL(origin + "/stats");
  const request = new Request(url, { headers: { authorization: "Bearer test-only" } });
  const html = await (await handleStatsPage(request, env, url)).text();
  const data = await dashboard(env, "today");
  const events = {}, timers = new Map(), requests = [];
  const nodes = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], {
    addEventListener(name, fn) { events[this.id + ":" + name] = fn; }, id: m[1],
  }]));
  const document = {
    visibilityState: "hidden",
    getElementById: id => nodes[id],
    querySelectorAll: () => [],
    addEventListener(name, fn) { events[name] = fn; },
  };
  let timerId = 0;
  runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
    location: url, URLSearchParams, document,
    setTimeout(fn, ms) { timers.set(++timerId, { fn, ms }); return timerId; },
    clearTimeout(id) { timers.delete(id); },
    fetch(path) {
      if (!path.startsWith("/stats/data?")) return Promise.resolve({ ok: false });
      return new Promise(resolve => requests.push({ path, resolve }));
    },
  });
  const switchTo = range => events["rangeSeg:click"]({ target: { closest: () => ({ dataset: { range } }) } });
  const visibility = state => { document.visibilityState = state; events.visibilitychange(); };
  const answer = async (range, body, status = 200) => {
    const call = requests.shift();
    assert.equal(call.path, "/stats/data?range=" + range);
    call.resolve({ ok: status === 200, status, json: async () => body });
    await new Promise(resolve => setImmediate(resolve));
  };
  const scheduled = () => { assert.equal(timers.size, 1); return [...timers.values()][0]; };

  assert.equal(requests.length, 0);
  visibility("visible");
  events["refreshBtn:click"]();
  assert.equal(requests.length, 1);
  await answer("today", data);
  assert.equal(scheduled().ms, 60000);
  visibility("hidden");
  assert.equal(timers.size, 0);
  visibility("visible");
  assert.equal(requests.length, 1);
  await answer("today", { code: "db_unavailable" }, 503);
  assert.equal(nodes.report.hidden, false);
  assert.ok(nodes.metaTime.textContent.includes(data.now_cst));
  assert.match(nodes.metaTime.textContent, /暂时不可用.*保留上次数据/);
  assert.equal(scheduled().ms, 120000);
  scheduled().fn();
  await answer("today", { code: "db_quota", retry_after_sec: 600 }, 503);
  assert.match(nodes.metaTime.textContent, /额度/);
  assert.equal(scheduled().ms, 600000);
  scheduled().fn();
  switchTo("7d");
  assert.equal(nodes.report.hidden, true);
  switchTo("today");
  switchTo("7d");
  assert.equal(requests.length, 2);
  await answer("today", data);
  assert.equal(nodes.report.hidden, true);
  assert.equal(timers.size, 0);
  await answer("7d", {}, 500);
  assert.equal(nodes.report.hidden, true);
  assert.doesNotMatch(nodes.metaTime.textContent, /保留上次数据/);
  assert.equal(scheduled().ms, 600000);
  scheduled().fn();
  const week = await dashboard(env, "7d");
  await answer("7d", { ...week, stale: true, retry_after_sec: 900 });
  assert.equal(nodes.report.hidden, false);
  assert.match(nodes.metaTime.textContent, /缓存数据/);
  assert.ok(nodes.metaTime.textContent.includes(week.now_cst));
  assert.equal(scheduled().ms, 900000);
  scheduled().fn();
  await answer("7d", { ...week, partial: true, buffered_since_cst: "2026-12-16 15:40" });
  assert.match(nodes.metaTime.textContent, /临时统计.*15:40/);
  assert.equal(nodes.kAll.textContent, "—");
  assert.match(nodes.kUvSub.textContent, /历史恢复/);
  scheduled().fn();
  await answer("7d", week);
  assert.doesNotMatch(nodes.metaTime.textContent, /缓存数据|失败/);
  assert.equal(scheduled().ms, 300000);
  scheduled().fn();
  await answer("7d", {}, 401);
  assert.equal(nodes.report.hidden, true);
  assert.equal(timers.size, 0);
});

test("reader and lab adoption distinguishes arrivals, outcomes and exposures in one bounded scan", async t => {
  const { db, env } = fixture(t);
  const now = Date.parse("2026-12-19T07:45:00Z");
  t.mock.method(Date, "now", () => now);
  async function post(cid, event, target = "", p = "/", u = "", wd = false) {
    const req = new Request(endpoint, { method: "POST",
      headers: { Origin: origin, "User-Agent": "Mozilla/5.0" },
      body: JSON.stringify({ cid, sid: cid, event, t: target, p, u, wd }) });
    return (await handlePulse(req, env, {}, new Set([origin]))).status;
  }
  assert.equal(await post("r", "subscribe_open", "private@example.test"), 400);
  await post("glance", "pv");
  await post("glance", "watch_updates", "followup_view");
  await post("glance", "watch_updates", "followup_view");
  let d = await dashboard(env, "today");
  assert.equal(d.summary.followup_view_uv, 1);
  assert.equal(d.summary.actions, 0);
  assert.equal(d.summary.engaged_uv, 0);
  assert.equal(d.first_channels[0].action_uv, 0);
  assert.deepEqual(d.features, []);
  await post("old", "subscribe_open", "submit");
  d = await dashboard(env, "today");
  assert.equal(d.summary.subscribe_legacy_uv, 1);
  assert.equal(d.summary.subscribe_new_uv, 0);
  assert.equal(d.summary.subscribe_updated_uv, 0);
  for (const t of ["jump", "jump", "subscribed", "updated", "resubscribed", "failed"]) {
    assert.equal(await post("reader", "subscribe_open", t), 204);
  }
  await post("second", "subscribe_open", "jump");
  await post("robot", "subscribe_open", "subscribed", "/", "", true);
  await post("reader", "pv", "", "/lab/play/", "daily_comparison_rss");
  await post("reader", "pv", "", "/en/lab/play/index.html", "calendar_reminder");
  await post("second", "pv", "", "/en/lab/play");
  await post("third", "pv", "", "/lab/playback/");
  for (const target of ["personal_open", "followup_view", "followup_open", "followup_source"]) {
    await post("reader", "watch_updates", target);
  }
  for (const t of ["run", "input", "custom", "text", "export", "zip", "copy_command",
    "invalid_count", "invalid_size", "invalid_length"]) await post("reader", "tool_use", "dedup_play_" + t);
  await post("second", "article_click", "followup_source:example.test");
  await post("second", "engage", "dedup_play_run");
  await post("second", "article_click", "github_play_package");
  await post("reader", "outbound", "github_play_feedback");
  for (const t of ["daily_rss", "podcast_rss", "apple_podcast"]) await post("reader", "tool_use", t);
  const prepare = env.DB.prepare.bind(env.DB);
  const queries = [];
  env.DB.prepare = sql => { queries.push(sql); return prepare(sql); };
  d = await dashboard(env, "today");
  assert.equal(queries.filter(sql => sql.includes("WITH activity AS")).length, 1);
  assert.equal(d.summary.subscribe_jump_uv, 2);
  assert.equal(d.summary.play_uv, 2);
  assert.equal(d.summary.play_example_uv, 2);
  assert.equal(d.summary.followup_view_uv, 2);
  assert.equal(d.summary.followup_source_uv, 2);
  for (const key of ["subscribe_new", "subscribe_updated", "subscribe_resub", "subscribe_failed",
    "subscribe_legacy", "personal_open", "followup_open", "play_input", "play_custom",
    "play_export", "play_zip", "play_command", "play_docs", "play_text", "play_feedback", "play_invalid_count",
    "play_invalid_size", "play_invalid_length", "daily_rss", "podcast_rss", "apple_podcast", "rss_arrival", "reminder"]) {
    assert.equal(d.summary[key + "_uv"], 1, key);
  }
  assert.doesNotMatch(JSON.stringify(d), /private@example/);
  assert.equal(d.realtime.active_subscribers, 0); // No email is submitted or created by a beacon.
  db.exec(`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<1501)
    INSERT INTO site_events(ts, day_cst, hour_cst, visitor_hash, client_id, event_type, target)
    SELECT ${now},'2026-12-19','15','other','reader','watch_updates','followup_view' FROM n`);
  queries.length = 0;
  const busy = await dashboard(env, "today");
  assert.equal(queries.filter(sql => sql.includes("AS subscribe_new_uv")).length, 1);
  assert.deepEqual({ ...busy.summary, ip_ua_uv: 0 }, { ...d.summary, ip_ua_uv: 0 });
});

test("comparison reach matches only later, same-placement opens in the same visit in both paths", async t => {
  const { db, env } = fixture(t);
  const now = Date.parse("2026-12-29T07:00:00Z");
  t.mock.method(Date, "now", () => now);
  const add = db.prepare(`INSERT INTO site_events
    (ts, day_cst, hour_cst, visitor_hash, client_id, session_id, event_type, target, utm_source, is_bot)
    VALUES (?, '2026-12-29', '15', 'hash', ?, ?, ?, ?, ?, ?)`);
  const log = (cid, target, event = "tool_use", sid = "tab", source = "") =>
    add.run(now, cid, sid, event, target, source, +(cid === "bot"));
  log("h", "", "pv");
  log("h", "coverage_view_welcome", "engage");
  log("h", "coverage_view_welcome");
  log("bot", "coverage_view_card");
  log("bot", "coverage_open_card");
  const passive = await dashboard(env, "today");
  assert.deepEqual([passive.summary.coverage_view_uv, passive.summary.coverage_open_uv, passive.summary.actions,
    passive.summary.engaged_uv, passive.first_channels[0].action_uv], [1,0,0,0,0]);
  assert.deepEqual(passive.features, []);
  assert.deepEqual(passive.top_targets, []);
  for (const area of ["welcome", "card", "archive"]) {
    log("a", "coverage_view_" + area);
    for (const event of ["engage", "tool_use"]) log("a", area === "welcome" ? "welcome_sources" : "coverage_open_" + area, event);
  }
  log("b", "coverage_open_archive");
  log("b", "coverage_view_archive");
  log("c", "coverage_view_card");
  log("c", "coverage_open_archive");
  log("d", "coverage_view_archive");
  log("d", "coverage_open_archive", "tool_use", "other-tab");
  log("e", "coverage_view_card");
  log("e", "", "pv", "tab", "external");
  log("e", "coverage_open_card");
  log("f", "coverage_view_welcome", "tool_use", "");
  log("f", "welcome_sources", "tool_use", "");
  log("g", "coverage_open_sheet", "engage");
  log("a", "coverage_open_sheet");
  for (const t of ["daily_rss_copy", "dedup_play_real", "builder_preview", "comparison_original",
    "story_follow_entry", "story_follow", "story_unfollow"]) {
    log("a", t, "engage");
    log("b", t, t.startsWith("story_") ? "watch_updates" : "tool_use");
  }
  const { prepare } = env.DB;
  const queries = [];
  env.DB.prepare = sql => { queries.push(sql); return prepare(sql); };
  const small = await dashboard(env, "today");
  assert.equal(queries.filter(sql => sql.includes("WITH activity AS")).length, 1);
  assert.deepEqual(small.coverage_total, { target: null, seen_uv: 7, eligible_uv: 6, open_uv: 6, seen_open_uv: 1 });
  assert.deepEqual(small.coverage_placements, [
    { target: "welcome", seen_uv: 3, eligible_uv: 2, open_uv: 2, seen_open_uv: 1 },
    { target: "card", seen_uv: 3, eligible_uv: 3, open_uv: 2, seen_open_uv: 1 },
    { target: "archive", seen_uv: 3, eligible_uv: 3, open_uv: 4, seen_open_uv: 1 },
  ]);
  assert.deepEqual([small.summary.coverage_view_uv, small.summary.coverage_open_uv,
    small.summary.play_run_uv, small.summary.daily_rss_uv, small.summary.template_uv], [7,7,0,0,0]);
  assert.deepEqual(small.star_placements, []);
  for (const name of ["coverage_open_sheet", "compare_open", "compare_original", "story_follow_entry",
    "story_follow", "story_unfollow", "daily_rss_copy", "play_real", "builder_preview"]) {
    assert.equal(small.summary[name + "_uv"], 2, name);
  }
  queries.length = 0;
  for (let i = 0; i < 1501; i++) log("h", "coverage_view_welcome", "engage");
  const large = await dashboard(env, "today");
  assert.equal(queries.filter(sql => sql.includes("AS eligible_uv")).length, 1);
  for (const key of ["summary", "coverage_total", "coverage_placements", "star_total", "star_placements"]) {
    assert.deepEqual(large[key], small[key], key);
  }
});

test("small-window report matches full SQL and never truncates a busy day", async t => {
  const { db, env } = fixture(t);
  const now = Date.now();
  const day = new Date(now + 28800000).toISOString().slice(0, 10);
  const insert = db.prepare(`INSERT INTO site_events
    (ts, day_cst, hour_cst, visitor_hash, client_id, session_id, event_type, target, utm_source)
    VALUES (?, ?, '08', 'hash', 'reader', 'tab', ?, ?, ?)`);
  function hit(kind, target = "", source = "", ts = now) {
    insert.run(ts, day, kind, target, source);
  }
  const prepare = env.DB.prepare.bind(env.DB);
  let statements = 0;
  env.DB.prepare = sql => { statements++; return prepare(sql); };
  hit("pv");
  hit("pv", "", "story_share");
  hit("star_view", "github_header_star");
  hit("article_click", "github_header_star");
  hit("pv", "", "github_readme");
  hit("engage", "dedup_replay");
  hit("outbound", "github_template");
  for (let i = 0; i < 50; i++) hit("engage", "", "", now - 1);
  const small = await dashboard(env, "today");
  assert.ok(statements < 15);
  statements = 0;
  // Extra old heartbeats from the same reader affect neither UV nor actions.
  for (let i = 0; i < 1501; i++) hit("engage", "", "", now - 2);
  const large = await dashboard(env, "today");
  assert.ok(statements > 15);
  assert.deepEqual({ ...large, now_cst: "" }, { ...small, now_cst: "" });
  hit("pv", "", "late_source");
  const latest = await dashboard(env, "today");
  assert.equal(latest.summary.pv, 4);
  assert.ok(latest.session_channels.some(row => row.channel === "utm:late_source"));
});

function radarFixture(t) {
  const { env, db } = fixture(t);
  const sqlite = new DatabaseSync(":memory:");
  t.after(() => sqlite.close());
  const kv = new Map();
  const storage = {
    sql: { exec(query, ...args) {
      const rows = sqlite.prepare(query).all(...args);
      return { toArray: () => rows };
    } },
    async get(key) { return structuredClone(kv.get(key)); },
    async put(key, value) { kv.set(key, structuredClone(value)); },
    async delete(keys) { for (const k of keys) kv.delete(k); },
    transactionSync(fn) { fn(); },
    async setAlarm(at) { this.next = at; },
  };
  const state = { blocked: true, lostAck: false, reads: 0 };
  const { prepare } = env.DB;
  env.DB.prepare = text => {
    state.reads++;
    if (state.blocked) throw new Error("D1_ERROR: Your account has exceeded D1's free tier daily row read limit");
    return prepare(text);
  };
  env.DB.batch = async stmts => {
    db.exec("BEGIN");
    try {
      for (const stmt of stmts) stmt.run();
      db.exec("COMMIT");
    } catch (err) {
      db.exec("ROLLBACK");
      throw err;
    }
    if (state.lostAck) throw new Error("Reply lost after transaction committed");
  };
  const restart = () => { state.object = new RadarBuffer({ storage }, env); };
  restart();
  env.RADAR = {
    idFromName: key => key,
    get: () => ({ fetch: (...args) => state.object.fetch(new Request(...args)) }),
  };
  async function post(wd = false) {
    const req = new Request(endpoint, { method: "POST",
      headers: { Origin: origin, "User-Agent": "Mozilla/5.0", "CF-Connecting-IP": "192.0.2.14" },
      body: JSON.stringify({ event: "pv", cid: "reader", sid: "tab", p: "/path?private=1", wd }),
    });
    return (await handlePulse(req, env, {}, new Set([origin]))).status;
  }
  return { db, env, storage, state, post, restart, sqlite };
}

test("new adoption metrics survive offline buffering, object eviction and replay", async t => {
  const { env, state, restart } = radarFixture(t);
  for (const [event, t] of [["pv",""], ["subscribe_open","subscribed"], ["watch_updates","followup_view"],
    ["watch_updates","followup_open"], ["tool_use","dedup_play_custom"],
    ["engage","coverage_view_archive"], ["tool_use","coverage_open_archive"], ["watch_updates","story_follow"],
    ["tool_use","daily_rss_copy"], ["tool_use","builder_preview"]]) {
    const req = new Request(endpoint, { method: "POST",
      headers: { Origin: origin, "User-Agent": "Mozilla/5.0" },
      body: JSON.stringify({ cid: "reader", sid: "tab", event, t, p: "/lab/play/" }) });
    assert.equal((await handlePulse(req, env, {}, new Set([origin]))).status, 204);
  }
  restart();
  const partial = await dashboard(env, "today");
  assert.equal(partial.partial, true);
  assert.equal(partial.realtime.active_subscribers, null);
  state.blocked = false;
  await state.object.alarm(); // Commit the batch.
  await state.object.alarm(); // Confirm the queue is empty before resuming D1.
  const full = await dashboard(env, "today");
  assert.ok(!full.partial);
  for (const report of [partial, full]) {
    assert.equal(report.summary.actions, 7);
    assert.equal(report.coverage_total.seen_open_uv, 1);
    for (const key of ["play_uv", "play_custom_uv", "subscribe_new_uv", "followup_view_uv", "followup_open_uv",
      "coverage_view_uv", "coverage_open_uv", "daily_rss_copy_uv", "story_follow_uv", "builder_preview_uv"]) {
      assert.equal(report.summary[key], 1, key);
    }
  }
});

test("quota outage buffers privately and replays across restarts, batches and lost acknowledgments", async t => {
  const { db, env, storage, state, post, restart, sqlite } = radarFixture(t);
  const count = () => db.prepare("SELECT COUNT(*) AS n FROM site_events").get().n;
  const url = new URL(origin + "/stats/data");
  assert.equal((await handleStatsData(new Request(url), env, url)).status, 401);
  assert.equal(state.reads, 0);
  const before = Date.now();
  assert.equal(await post(), 204);
  assert.equal(storage.next, (Math.floor(before / 86400000) + 1) * 86400000 + 60000);
  restart();
  for (let i = 1; i < 14; i++) assert.equal(await post(), 204);
  assert.equal(await post(true), 204);
  assert.equal(state.reads, 1);
  const rows = sqlite.prepare("SELECT * FROM site_events").all();
  assert.doesNotMatch(JSON.stringify(rows), /192\.0\.2\.14|Mozilla|private=1|test-only/);
  for (const range of ["today","7d","14d","30d"]) {
    const d = await dashboard(env, range);
    assert.equal(d.partial, true);
    assert.deepEqual(d.cohort_channels, []);
    assert.equal(d.retention.d1_pct, null);
    assert.ok(d.buffered_since_cst);
    assert.equal(d.summary.pv, 14);
    assert.equal(d.summary.uv, 1);
    assert.equal(d.summary.bots_filtered, 1);
    assert.equal(d.summary.all_time_uv, null);
    assert.equal(d.realtime.active_subscribers, null);
  }
  await state.object.alarm();
  assert.equal(count(), 0);
  state.blocked = false;
  state.lostAck = true;
  await state.object.alarm();
  assert.equal(count(), 12);
  state.lostAck = false;
  restart();
  await post();
  await state.object.alarm();
  assert.equal(count(), 16);
  await state.object.alarm();
  await state.object.alarm();
  assert.equal(count(), 16);
  assert.equal(sqlite.prepare("SELECT COUNT(*) AS n FROM site_events").get().n, 0);
  assert.equal(db.prepare("SELECT pv_count FROM site_visitors").get().pv_count, 15);
  const full = await dashboard(env, "today");
  assert.ok(!full.partial);
  assert.equal(full.summary.pv, 15);
  const reads = state.reads;
  restart();
  await dashboard(env, "today");
  assert.equal(state.reads, reads);
  state.blocked = true;
  assert.equal(await post(), 204);
  state.blocked = false;
  await state.object.alarm();
  await state.object.alarm();
  assert.equal(count(), 17);
  assert.equal(db.prepare("SELECT pv_count FROM site_visitors").get().pv_count, 16);
});

test("outage on the first report schedules recovery, storage failures never masquerade as successful writes", async t => {
  const { env, storage, post, state } = radarFixture(t);
  const report = await dashboard(env, "today");
  assert.equal(report.partial, true);
  assert.equal(report.summary.pv, 0);
  assert.ok(storage.next > Date.now());
  state.blocked = false;
  await state.object.alarm();
  assert.equal(await post(), 204);
  assert.equal((await dashboard(env, "today")).summary.pv, 1);
  state.blocked = true;
  delete env.RADAR;
  assert.equal(await post(), 503);
});

test("ambiguous first write is checked against the committed event on replay", async t => {
  const { env, db, state, post, restart } = radarFixture(t);
  state.blocked = false;
  state.lostAck = true;
  assert.equal(await post(), 204);
  assert.equal((await dashboard(env, "today")).partial, true);
  state.lostAck = false;
  restart();
  await state.object.alarm();
  await state.object.alarm();
  assert.equal((await dashboard(env, "today")).summary.pv, 1);
  assert.equal(db.prepare("SELECT pv_count FROM site_visitors").get().pv_count, 1);
});

test("dashboard separates complete and partial reports, scopes aggregate storage and warns at 80% of D1 reads", async t => {
  const { env } = fixture(t);
  const url = new URL(origin + "/stats");
  const store = new Map();
  const localStorage = {
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => store.set(key, value),
  };
  const sample = await dashboard(env, "today");
  const base = {
    ...sample, now_cst: "2026-12-15 16:00:00", today_cst: "2026-12-15", start_day_cst: "2026-12-15",
    summary: { ...sample.summary, uv: 23, pv: 64, all_time_uv: 235, all_time_pv: 12345 },
    quota: { source: "account", limit: 5000000, reads: 4000000, level: "normal",
      estimated: false, exhausted: false, reset_cst: "2026-12-16 08:00:00", since_cst: "2026-12-15 08:00:00" },
  };
  async function view(data, admin = env.STATS_ADMIN_KEY, storage = localStorage) {
    const req = new Request(url, { headers: { authorization: "Bearer " + admin } });
    const html = await (await handleStatsPage(req, { ...env, STATS_ADMIN_KEY: admin }, url)).text();
    assert.ok(!html.includes(admin));
    const nodes = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], { addEventListener() {} }]));
    const delays = [];
    runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
      location: url, URLSearchParams, localStorage: storage,
      document: { getElementById: id => nodes[id], addEventListener() {} },
      setTimeout: (_fn, ms) => delays.push(ms), clearTimeout() {},
      fetch: async path => ({ ok: path.startsWith("/stats/data?"), json: async () => data }),
    });
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(nodes.report.hidden, false, nodes.metaTime.textContent);
    assert.deepEqual(delays, [Math.max(60, data.retry_after_sec || 0) * 1000]);
    return nodes;
  }

  const full = await view(base);
  assert.equal(full.partialNotice.hidden, true);
  assert.equal(full.kAllPv.textContent, "12,345");
  assert.match(full.kAllPvSub.textContent, /已保存/);
  assert.match(full.quota.className, /warning/);
  assert.match(full.quotaNote.textContent, /账户总用量.*08:00:00 重置/);
  assert.match(full.quotaValue.textContent, /80%/);
  assert.equal(full.quotaBar.max, 5000000);
  assert.equal(full.quotaBar.value, 4000000);
  assert.equal(store.size, 1);
  const [[key, saved]] = store;
  assert.match(key, /^sb_radar_v1:[0-9a-f]{32}:today$/);
  const snap = { range: "today", now_cst: base.now_cst, start_day_cst: base.start_day_cst,
    today_cst: base.today_cst, uv: 23, pv: 64, all_time_uv: 235, all_time_pv: 12345 };
  assert.deepEqual(JSON.parse(saved), snap);

  const partial = {
    ...base, partial: true, last_complete: null, now_cst: "2026-12-16 13:00:00",
    today_cst: "2026-12-16", start_day_cst: "2026-12-16", buffered_since_cst: "2026-12-16 12:30:00",
    summary: { ...base.summary, uv: 4, pv: 7 }, retry_after_sec: 900,
    quota: { ...base.quota, source: "worker", estimated: true, reads: 1000000, exhausted: true, level: "exhausted" },
  };
  const layered = await view({
    ...base, detail_cst: base.now_cst, counts_cst: "2026-12-15 16:02:00",
    live_cst: "2026-12-15 16:03:00", detail_uv: 4, detail_pv: 12,
    summary: { ...base.summary, github_uv: 1 },
  }, "demo-layered-key");
  assert.equal(layered.liveTime.textContent, "16:03:00");
  assert.equal(layered.countsTime.textContent, "16:02:00");
  assert.match(layered.detailTime.textContent, /16:00:00.*10 分钟/);
  assert.match(layered.conversions.innerHTML, /25\.00%/);
  const paused = { ok: false, range: "today", code: "report_paused",
    quota: { ...base.quota, reads: 3500000, protected: true, report_cap: 3500000 }, retry_after_sec: 600 };
  const empty = await view(paused, "demo-empty-key");
  assert.equal(empty.reportBody.hidden, true);
  assert.equal(empty.pausedNotice.hidden, false);
  assert.match(empty.pausedSummary.textContent, /暂无完整快照/);
  assert.match(empty.quotaState.textContent, /读取保护中/);
  const frozen = await view(paused, "demo-layered-key");
  assert.match(frozen.pausedSummary.textContent, /4 UV.*12 PV/);
  const offline = await view(partial);
  assert.equal(offline.partialNotice.hidden, false);
  assert.equal(offline.kAllPv.textContent, "—");
  assert.equal(offline.bufferCounts.textContent, "4 UV · 7 PV");
  assert.match(offline.bufferWhen.textContent, /12:30/);
  assert.match(offline.snapshotLabel.textContent, /历史日期/);
  assert.equal(offline.snapshotCounts.textContent, "23 UV · 64 PV");
  assert.match(offline.snapshotWhen.textContent, /2026-12-15 16:00:00.*235 UV.*12,345 PV/);
  assert.match(offline.quotaState.textContent, /已用完/);
  assert.match(offline.quotaNote.textContent, /Worker.*估算下限.*可能更高/);
  assert.match(offline.quotaValue.textContent, /至少.*20%/);
  const confirmed = await view({ ...partial, quota: { ...partial.quota, reads: 0, confirmed_limit: true },
    trend: [{ label: "08:00", unknown: true, pv: null, uv: null }, { label: "09:00", pv: 4, uv: 3 }] });
  assert.equal(confirmed.quotaBar.value, 5000000);
  assert.match(confirmed.quotaValue.textContent, /已达 5,000,000 行/);
  assert.match(confirmed.quotaNote.textContent, /08:00:00 重置/);
  assert.match(confirmed.chartTitle.textContent, /待恢复/);
  assert.match(confirmed.trendChart.innerHTML, /暂存开始前/);
  assert.equal(store.get(key), saved);
  const rotated = await view({ ...partial, last_complete: { ...snap, range: "7d" } }, "rotated-key");
  assert.match(rotated.snapshotCounts.textContent, /暂无完整快照/);
  const newer = { ...snap, now_cst: "2026-12-15 16:35:00", pv: 69 };
  const remote = await view({ ...partial, last_complete: { ...newer, feed: ["private"] } });
  assert.equal(remote.snapshotCounts.textContent, "23 UV · 69 PV");
  assert.deepEqual(JSON.parse(store.get(key)), newer);
  const blocked = { getItem() { throw new Error(); }, setItem() { throw new Error(); } };
  const fallback = await view({ ...partial, last_complete: snap }, "rotated-key", blocked);
  assert.equal(fallback.snapshotCounts.textContent, "23 UV · 64 PV");
  const stale = await view({ ...base, stale: true, now_cst: "2026-12-15 17:00:00",
    quota: { ...base.quota, reads: 3999999 }, summary: { ...base.summary, all_time_pv: null } });
  assert.equal(stale.quota.className, "quota normal");
  assert.equal(stale.kAllPv.textContent, "—");
  assert.deepEqual(JSON.parse(store.get(key)), newer);
  const oldSnapshot = await view({ ...base, stale: true, coverage_placements: undefined, coverage_total: undefined,
    summary: { ...base.summary, play_uv: undefined, coverage_view_uv: undefined, story_follow_uv: undefined } });
  assert.match(oldSnapshot.playSteps.innerHTML, /分组页到达 <strong>—<\/strong>/);
  assert.match(oldSnapshot.coveragePlacements.innerHTML, /旧快照暂无分入口统计/);
  assert.match(oldSnapshot.coverageSteps.innerHTML, /看到对读入口 <strong>—<\/strong>/);
  assert.match(oldSnapshot.followupSteps.innerHTML, /追踪事件 <strong>—<\/strong>/);
});

test("lifetime counts survive event pruning, quota failure, restarts and replay across days", async t => {
  let now = Date.parse("2026-01-20T07:15:00Z");
  t.mock.method(Date, "now", () => now);
  const { state, env, db, post, restart, sqlite } = radarFixture(t);
  state.blocked = false;
  await post();
  await post();
  await post(true);
  const old = await dashboard(env, "today");
  assert.equal(old.summary.all_time_pv, 2);
  assert.equal(old.summary.all_time_uv, 1);
  db.exec("DELETE FROM site_events");
  now += 86400000;
  state.blocked = true;
  await post();
  restart();
  const d = await dashboard(env, "today");
  assert.equal(d.partial, true);
  assert.equal(d.summary.all_time_pv, null);
  assert.deepEqual([d.summary.uv, d.summary.pv], [1, 1]);
  assert.deepEqual(d.last_complete, {
    now_cst: old.now_cst, today_cst: old.today_cst, start_day_cst: old.start_day_cst,
    range: "today", uv: 1, pv: 2, all_time_uv: 1, all_time_pv: 2,
  });
  assert.ok(d.trend.slice(0, 15).every(row => row.unknown && row.uv === null && row.pv === null));
  assert.equal(d.trend[15].pv, 1);
  assert.equal(d.quota.level, "exhausted");
  assert.equal(d.quota.confirmed_limit, true);
  assert.equal(d.quota.reset_cst, "2026-01-22 08:00:00");
  const week = await dashboard(env, "7d");
  assert.equal(week.last_complete, null);
  assert.ok(week.trend[0].unknown);
  assert.equal(sqlite.prepare("SELECT COUNT(*) AS n FROM radar_complete").get().n, 1);
  now = Date.parse("2026-01-22T00:01:00Z");
  assert.equal((await dashboard(env, "today")).quota.level, "normal");
  state.blocked = false;
  await state.object.alarm();
  restart();
  await state.object.alarm();
  const restored = await dashboard(env, "7d");
  assert.equal(restored.summary.all_time_uv, 1);
  assert.equal(restored.summary.all_time_pv, 3);
  assert.equal(restored.summary.pv, 1);
  assert.equal(restored.summary.loyal_uv, 1);
  assert.ok(!restored.partial);
});

test("observed batch and report rows pace every tab at 80% and 95%, then reset at UTC midnight", async t => {
  let now = Date.parse("2026-01-20T12:00:00Z");
  t.mock.method(Date, "now", () => now);
  const { state, env, post, restart } = radarFixture(t);
  state.blocked = false;
  const { prepare, batch } = env.DB;
  env.DB.prepare = text => {
    const stmt = prepare(text);
    if (text.includes("MAX(id) AS id")) {
      const all = stmt.all;
      stmt.all = () => ({ ...all(), meta: { rows_read: 9 } });
    }
    return stmt;
  };
  let cost = 3999990;
  env.DB.batch = async stmts => {
    await batch(stmts);
    return [{meta:{rows_read:cost-1}}, {meta:{rows_read:1}}];
  };
  await post();
  const normal = await dashboard(env, "today");
  assert.equal(normal.quota.reads, 3999999);
  assert.equal(normal.quota.level, "normal");
  assert.equal(normal.retry_after_sec, 60);
  cost = 1;
  await post();
  now += 61000;
  restart();
  let calls = state.reads;
  const warning = await dashboard(env, "today");
  assert.equal(warning.quota.level, "warning");
  assert.equal(warning.quota.reads, 4000000);
  assert.equal(warning.retry_after_sec, 119);
  assert.equal(state.reads, calls);
  cost = 750000;
  await post();
  now += 125000;
  calls = state.reads;
  const slow = await dashboard(env, "today");
  assert.equal(slow.quota.level, "critical");
  assert.equal(slow.retry_after_sec, 414);
  assert.equal(state.reads, calls);
  now += 415000;
  assert.equal((await dashboard(env, "today")).retry_after_sec, 600);
  assert.ok(state.reads > calls);
  now = Date.parse("2026-01-21T00:00:00Z");
  const reset = await dashboard(env, "today");
  assert.equal(reset.quota.reads, 9);
  assert.equal(reset.quota.level, "normal");
  assert.equal(reset.retry_after_sec, 60);
});

test("pre-upgrade outage keeps its alarm and queue, imports only verified per-range counters", async t => {
  const now = Date.parse("2026-01-20T06:30:00Z");
  t.mock.method(Date, "now", () => now);
  const { env, restart, sqlite, storage, post } = radarFixture(t);
  await post();
  const alarm = storage.next;
  sqlite.exec("DROP TABLE radar_usage; DROP TABLE radar_complete");
  await storage.put("snapshot:today", { since: now, created: now, until: now + 60000,
    data: { partial: true, today_cst: "2026-01-20", summary: { pv: 55 } } });
  env.RADAR_BASELINE = JSON.stringify({ captured: now - 7200000, today: [7, 10], "7d": [17, 20],
    "14d": [-1, 9], "30d": [9, 2, "private"], read_limit_utc: "2026-01-20" });
  restart();
  delete env.RADAR_BASELINE;
  restart();
  const data = await dashboard(env, "today");
  assert.equal(storage.next, alarm);
  assert.equal(data.summary.pv, 1);
  assert.equal(data.last_complete.pv, 10);
  assert.equal(data.last_complete.all_time_pv, null);
  assert.equal(data.quota.confirmed_limit, true);
  const week = await dashboard(env, "7d");
  assert.equal(week.last_complete.start_day_cst, "2026-01-14");
  assert.equal(week.last_complete.uv, 17);
  assert.equal((await dashboard(env, "14d")).last_complete, null);
  assert.equal((await dashboard(env, "30d")).last_complete, null);
  assert.equal(sqlite.prepare("SELECT COUNT(*) AS n FROM site_events").get().n, 1);
});

test("cache failure cannot force a second D1 scan or duplicate a committed visit", async t => {
  const { env, post, state, storage, db } = radarFixture(t);
  state.blocked = false;
  storage.put = async () => { throw new Error("no cache"); };
  const { batch } = env.DB;
  env.DB.batch = async stmts => { await batch(stmts); return [{meta: {rows_read: 25}}]; };
  const exec = storage.sql.exec;
  storage.sql.exec = (sql, ...args) => {
    if (sql.startsWith("INSERT OR REPLACE INTO radar_usage")) throw new Error("no meter");
    return exec(sql, ...args);
  };
  assert.equal(await post(), 204);
  const d = await dashboard(env, "today");
  assert.equal(d.summary.pv, 1);
  assert.equal(d.quota.reads, 25);
  assert.equal(storage.next, undefined);
  const before = state.reads;
  await dashboard(env, "today");
  assert.equal(state.reads, before);
  assert.equal(db.prepare("SELECT SUM(pv_count) AS n FROM site_visitors").get().n, 1);
});

// Exercise report pacing with the real SQLite schema and a persistent mock DO.
function observeReports(t) {
  const f = radarFixture(t);
  f.state.blocked = false;
  let now = Date.parse("2026-01-20T05:30:00Z");
  t.mock.method(Date, "now", () => now);
  const statements = [];
  const prepare = f.env.DB.prepare;
  f.env.DB.prepare = sql => {
    const stmt = prepare(sql), all = stmt.all;
    stmt.all = () => {
      statements.push(sql);
      return { ...all(), meta: { rows_read: f.cost?.(sql) || 0 } };
    };
    return stmt;
  };
  const put = f.db.prepare(`INSERT INTO site_events
    (ts,day_cst,hour_cst,visitor_hash,client_id,session_id,event_type,target,utm_source,is_bot)
    VALUES(?,?,?,?,?,'tab',?,?,?,?)`);
  f.hit = (id, event = "pv", ms = now, bot = 0, target = "", utm = "") => {
    const iso = new Date(ms + 28800000).toISOString();
    put.run(ms, iso.slice(0, 10), iso.slice(11, 13), "hash" + id, id, event, target, utm, bot);
  };
  f.tick = seconds => { now += seconds * 1000; statements.length = 0; };
  f.report = (range = "today") => dashboard(f.env, range);
  f.rollup = () => f.state.object.fetch(new Request("https://radar.internal/rollup", { method: "POST" }));
  f.queries = statements;
  return f;
}

test("previous dashboard snapshots refresh once or remain available during read protection", async t => {
  const { hit, storage, report, restart, tick, state, queries } = observeReports(t);
  hit("a", "pv");
  hit("a", "subscribe_open", Date.now(), 0, "submit");
  const d = await report();
  const old = await storage.get("snapshot:today");
  old.version = 6;
  delete old.data.coverage_placements;
  delete old.data.coverage_total;
  delete old.data.summary.coverage_view_uv;
  delete old.data.summary.readme_demo_uv;
  await storage.put("snapshot:today", old);
  restart();
  tick(1);
  const fresh = await report();
  assert.equal(fresh.summary.subscribe_legacy_uv, 1);
  assert.equal(fresh.summary.subscribe_new_uv, 0);
  assert.equal(fresh.summary.pv, d.summary.pv);
  assert.equal(fresh.summary.readme_demo_uv, 0);
  assert.equal(fresh.summary.coverage_view_uv, 0);
  assert.equal(fresh.coverage_total.seen_open_uv, 0);
  assert.equal((await storage.get("snapshot:today")).version, 8);
  restart();
  tick(1);
  await report();
  assert.equal(queries.length, 0);
  state.object.record(4800000);
  await storage.put("snapshot:today", old);
  restart();
  const stale = await report();
  assert.equal(stale.stale, true);
  assert.equal(stale.summary.readme_demo_uv, undefined);
  assert.equal(stale.coverage_placements, undefined);
  assert.equal(stale.summary.coverage_view_uv, undefined);
  assert.equal(stale.summary.pv, d.summary.pv);
  assert.equal(queries.length, 0);
});

test("minutes update only live data and appended IDs, attribution waits ten minutes", async t => {
  const { hit, tick, report, queries, restart } = observeReports(t);
  hit("a", "pv", Date.now(), 0, "", "campaign");
  hit("a", "star_view", Date.now(), 0, "github_header_star");
  const initial = await report();
  assert.equal(initial.summary.pv, 1);
  assert.ok(!queries.some(s => s.includes("return_days")));
  tick(61);
  hit("a", "pv");
  hit("b", "pv");
  hit("b", "engage");
  hit("bot", "pv", Date.now(), 1);
  const next = await report();
  assert.equal(next.detail_cst, initial.now_cst);
  assert.equal(next.detail_uv, 1);
  assert.deepEqual([next.summary.uv, next.summary.pv, next.summary.engaged_uv], [2, 3, 1]);
  assert.equal(next.trend[13].uv, 2);
  assert.equal(next.trend[13].pv, 3);
  assert.equal(next.recent_feed.length, 5);
  assert.ok(queries.some(s => s.includes("id > ? AND id <= ?")));
  assert.ok(!queries.some(s => s.includes("site_visitors")));
  tick(320);
  const idle = await report();
  assert.deepEqual(idle.recent_feed, next.recent_feed);
  assert.equal(idle.realtime.online_5m_uv, 0);
  assert.equal(idle.realtime.online_30m_uv, 2);
  assert.equal(queries.length, 2);
  restart();
  tick(1);
  assert.equal((await report()).summary.pv, 3);
  assert.equal(queries.length, 0);
  tick(230);
  const updated = await report();
  assert.notEqual(updated.detail_cst, next.detail_cst);
  assert.equal(updated.summary.bots_filtered, 1);
  assert.equal(updated.detail_uv, 2);
  tick(1200);
  assert.equal((await report()).detail_cst, updated.detail_cst);
  assert.equal(queries.length, 2);
});

test("closed days survive restart; replay into yesterday rebuilds that day without summing UV", async t => {
  const { hit, tick, report, queries, sqlite, restart, rollup } = observeReports(t);
  const yesterday = Date.now() - 86400000;
  hit("reader", "pv", yesterday);
  hit("bot", "pv", yesterday, 1);
  hit("reader");
  assert.equal((await rollup()).status, 204);
  const stored = () => sqlite.prepare("SELECT buckets FROM radar_calendar").get().buckets;
  assert.deepEqual(JSON.parse(stored()), [{ bucket: "2026-01-19", uv: 1, pv: 1 }]);
  assert.doesNotMatch(stored(), /reader|hash|bot/);
  restart();
  tick(1);
  const week = await report("7d");
  assert.equal(week.summary.uv, 1);
  assert.deepEqual(week.trend.slice(-2).map(b => b.pv), [1,1]);
  assert.ok(!queries.some(s => s.includes("GROUP BY day_cst")));
  tick(301);
  hit("new", "pv", yesterday + 3000);
  hit("new", "pv", yesterday + 5000);
  assert.equal((await report("7d")).summary.pv, 2);
  tick(601);
  const rebuilt = await report("7d");
  assert.deepEqual(rebuilt.trend.slice(-2).map(b => [b.uv,b.pv]), [[2,3],[1,1]]);
  assert.deepEqual([rebuilt.summary.uv,rebuilt.summary.pv], [2,4]);
  tick(86400);
  await rollup();
  assert.deepEqual(JSON.parse(stored()).map(row => row.pv), [3,1]);
  const tomorrow = await report();
  assert.equal(tomorrow.summary.pv, 0);
  assert.equal((await report("30d")).summary.uv, 2);
});

test("3.5M stops analysis across all ranges but ingestion continues; 4.8M stops polling D1", async t => {
  const { state, tick, report, post, restart, rollup, queries, storage, sqlite } = observeReports(t);
  await post();
  const baseline = await report();
  state.object.record(3500000);
  await post();
  tick(75);
  const [a, b, c] = await Promise.all([report(), report("7d"), report("30d")]);
  assert.equal(a.stale, true);
  assert.equal(a.quota.protected, true);
  assert.equal(a.quota.exhausted, false);
  assert.equal(a.summary.pv, baseline.summary.pv);
  assert.equal(a.recent_feed.length, 2);
  assert.equal(b.code, "report_paused");
  assert.equal(c.code, "report_paused");
  assert.equal(b.last_complete, null);
  await rollup();
  assert.equal(queries.length, 3);
  assert.ok(!queries.some(q => q.includes("site_visitors")));
  assert.equal(storage.next, undefined);
  assert.equal(sqlite.prepare("SELECT COUNT(*) AS n FROM outage").get().n, 0);
  state.object.record(1300000);
  tick(800);
  restart();
  await post();
  assert.equal((await report()).stale, true);
  assert.equal((await report("7d")).ok, false);
  assert.equal(queries.length, 0);
  tick(86400);
  const after = await report("7d");
  assert.equal(after.quota.protected, false);
  assert.deepEqual([after.summary.uv,after.summary.pv], [1,3]);
});

test("a statement that crosses the cap stops the remaining heavy SQL without triggering replay", async t => {
  const f = observeReports(t);
  f.hit("reader");
  f.state.object.record(3499999);
  f.cost = sql => sql.includes("is_bot = 1") ? 5 : 0;
  const result = await f.report();
  assert.equal(result.code, "report_paused");
  assert.equal(result.quota.reads, 3500004);
  assert.ok(!f.queries.some(q => q.includes("site_visitors")));
  assert.equal(f.storage.next, undefined);
  assert.equal(await f.post(), 204);
  assert.equal(f.db.prepare("SELECT COUNT(*) AS n FROM site_events").get().n, 2);
});

test("today crosses the in-memory window without truncating or sampling events", async t => {
  const { hit, tick, report, queries } = observeReports(t);
  for (let i=0; i<1500; i++) hit("r" + (i % 120));
  assert.equal((await report()).summary.pv, 1500);
  tick(601);
  hit("more");
  const busy = await report();
  assert.deepEqual([busy.summary.uv,busy.summary.pv], [121,1501]);
  assert.equal(busy.trend[13].pv, 1501);
  assert.equal(busy.first_channels[0].pv, 1501);
  assert.ok(queries.some(q => q.includes("FIRST_VALUE")));
  assert.ok(!queries.some(q => q.includes("return_days")));
});

test("README demo arrivals, runs and custom use stay distinct in both report paths", async t => {
  const { db, env } = fixture(t);
  const now = Date.now();
  const day = new Date(now + 8 * 3600000).toISOString().slice(0, 10);
  const add = db.prepare(`INSERT INTO site_events
    (ts, day_cst, hour_cst, visitor_hash, client_id, session_id, event_type, target, utm_source, path)
    VALUES (?, ?, '10', 'hash', ?, 'tab', ?, ?, ?, ?)`);
  const log = (user, kind, target = "", source = "", path = "/lab/play/") =>
    add.run(now, day, user, kind, target, source, path);
  log("a", "pv", "", "github_readme_demo_zh");
  log("a", "tool_use", "dedup_play_preview");
  log("a", "engage", "dedup_play_preview");
  const passive = await dashboard(env, "today");
  assert.deepEqual([passive.summary.play_preview_uv, passive.summary.play_run_uv, passive.summary.engaged_uv,
    passive.summary.lab_uv, passive.summary.actions, passive.first_channels[0].action_uv], [1,0,0,0,0,0]);
  log("b", "pv", "", "github_readme_demo_en", "/en/lab/play/");
  log("b", "tool_use", "dedup_play_run");
  log("b", "tool_use", "dedup_play_run");
  log("b", "pv", "", "social");
  log("b", "tool_use", "dedup_play_custom");
  log("c", "pv", "", "github_readme", "/");
  log("c", "tool_use", "welcome_sources");
  log("c", "tool_use", "comparison_original");
  log("c", "tool_use", "bilingual_filter");
  log("c", "tool_use", "related_open");
  log("b", "tool_use", "dedup_play_export");
  const small = await dashboard(env, "today");
  assert.equal(small.summary.readme_demo_uv, 2);
  assert.equal(small.summary.compare_open_uv, 1);
  assert.equal(small.summary.compare_original_uv, 1);
  const readme = small.session_channels.find(r => r.channel === "utm:github_readme");
  assert.deepEqual([readme.uv, readme.play_uv, readme.play_example_uv, readme.play_custom_uv], [3,2,1,0]);
  assert.equal(small.session_channels.find(r => r.channel === "utm:social").play_custom_uv, 1);
  assert.equal(small.summary.star_uv, 0);
  assert.equal(small.first_channels.find(r => r.channel === "utm:github_readme").uv, 3);
  for (let i = 0; i < 1501; i++) log("c", "watch_updates", "followup_view");
  const large = await dashboard(env, "today");
  assert.deepEqual(large.session_channels, small.session_channels);
  assert.equal(large.summary.readme_demo_uv, 2);
  for (const report of [small, large]) {
    const s = report.summary;
    assert.deepEqual([s.bilingual_filter_uv,s.related_open_uv,s.play_preview_uv,s.play_run_uv,s.play_export_uv],[1,1,1,1,1]);
    const demo = report.session_channels.find(r => r.channel === "utm:github_readme");
    assert.deepEqual([demo.play_preview_uv, demo.play_run_uv, demo.play_export_uv], [1,1,0]);
    assert.equal(report.session_channels.find(r => r.channel === "utm:social").play_export_uv, 1);
  }
});

test("landing cohorts stay on day zero, actions use their first tagged entry and ignore passive updates", async t => {
  const { env, db } = fixture(t);
  const now = Date.now();
  const day = n => new Date(now + 28800000 + n * 86400000).toISOString().slice(0,10);
  const person = db.prepare("INSERT INTO site_visitors(client_id, first_day_cst, last_day_cst, last_ts) VALUES(?,?,?,?)");
  const insert = db.prepare(`INSERT INTO site_events
    (ts,day_cst,hour_cst,visitor_hash,client_id,event_type,target,utm_source,is_bot)
    VALUES(?,?,'12',?,?,?,?,?,?)`);
  const send = (id, n, type = "pv", target = "", tag = "", bot = 0) =>
    insert.run(now + n * 86400000, day(n), id + n, id, type, target, tag, bot);
  for (const id of ["a","b","c"]) person.run(id,day(-2),day(0),now);
  person.run("new",day(-1),day(0),now);
  send("a",-2);
  send("a",-2,"article_click","before.test");
  send("a",-2,"pv","","x_negation");
  send("a",-2,"tool_use","coverage_open_sheet");
  send("a",-2,"engage","story_follow");
  send("a",-1,"pv","","later");
  send("a",-1);
  send("a",-1,"engage","followup_tracked_view");
  send("a",-1,"watch_updates","followup_tracked_open");
  send("b",-2,"pv","","x_negation");
  send("b",-2,"watch_updates","followup_read_view");
  send("b",-1,"pv","","",1);
  send("b",0);
  send("c",-2,"pv","","github_readme_demo_en");
  send("c",-2,"engage","followup_read_open");
  send("c",-2,"article_click","example.org");
  send("c",-2,"article_click","example.org");
  send("c",-1);
  send("new",-1,"pv","","too_early");
  send("new",0);
  const small = await dashboard(env);
  assert.deepEqual(small.cohort_channels.map(r=>[r.channel,r.eligible,r.retained]).sort(), [
    ["utm:github_readme",1,1], ["utm:x_negation",1,0], ["直接访问 / 未知",1,1],
  ]);
  assert.equal(small.retention.eligible, 3);
  assert.equal(small.retention.retained, 2);
  assert.deepEqual((await dashboard(env,"today")).cohort_channels, []);
  const campaign = small.first_channels.find(r=>r.channel==="utm:x_negation");
  assert.deepEqual([campaign.uv,campaign.action_uv,campaign.article_uv,campaign.coverage_open_uv,
    campaign.story_follow_uv,campaign.tracked_open_uv],[2,1,0,1,1,1]);
  const s = small.summary;
  assert.deepEqual([s.followup_view_uv,s.followup_open_uv,s.tracked_view_uv,s.read_view_uv,
    s.tracked_open_uv,s.read_open_uv],[2,2,1,1,1,1]);
  assert.equal(small.first_channels.find(r=>r.channel==="utm:github_readme").article_uv,1);
  for (let i=0;i<1501;i++) send("b",-2,"watch_updates","followup_read_view");
  const large = await dashboard(env);
  assert.deepEqual(large.first_channels,small.first_channels);
  assert.deepEqual(large.cohort_channels,small.cohort_channels);
  assert.equal(large.summary.actions,small.summary.actions);
  assert.equal(large.summary.engaged_uv,small.summary.engaged_uv);
});

test("a story page view, source click, failed save and completed follow are distinct",async t=>{
  const {env}=fixture(t);
  const path="/app/en/stories/2027-01-01/ev_art_abc/";
  async function send(cid,event,target="",p=path){
    const r=new Request(endpoint,{method:"POST",headers:{Origin:origin,"User-Agent":"Mozilla/5.0"},
      body:JSON.stringify({e:event==="watch_updates"?"engage":event,event,t:target,p,cid,sid:"tab"})});
    assert.equal((await handlePulse(r,env,{},new Set([origin]))).status,204);
  }
  await send("reader","pv");await send("reader","pv");
  await send("reader","watch_updates","story_follow_entry");
  await send("reader","watch_updates","story_save_failed");
  await send("directory","pv","","/stories/");
  await send("home","watch_updates","story_follow","/");
  const a=(await dashboard(env)).summary;
  assert.deepEqual([a.story_page_uv,a.story_follow_entry_uv,a.story_save_failed_uv,a.story_page_follow_uv,
    a.story_follow_uv,a.story_article_uv,a.coverage_open_uv],[1,1,1,0,1,0,0]);
  await send("reader","watch_updates","story_follow");
  await send("reader","article_click","source.test");
  await send("other","pv","","/stories/2027-01-01/ev_y/");
  for(const range of ["today","7d"]){
    const s=(await dashboard(env,range)).summary;
    assert.deepEqual([s.story_page_uv,s.story_follow_uv,s.story_page_follow_uv,s.story_article_uv],[2,2,1,1]);
  }
});
