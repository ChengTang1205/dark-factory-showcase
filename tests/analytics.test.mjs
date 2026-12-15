import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { timingSafeEqual } from "node:crypto";
import { runInNewContext } from "node:vm";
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
    template_uv: 0, download_uv: 1, repeat_uv: 1,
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
  const nodes = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], { addEventListener() {} }]));
  runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
    location: url, URLSearchParams, setInterval() {},
    document: { getElementById: id => nodes[id] },
    fetch: async path => ({ ok: path.startsWith("/stats/data?"), json: async () => data }),
  });
  await new Promise(resolve => setImmediate(resolve));
  assert.doesNotMatch(nodes.metaTime.textContent, /加载失败/);
  assert.match(nodes.channels.innerHTML, /&lt;img&gt;/);
  assert.match(nodes.conversions.innerHTML, /暂无完整样本/);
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
  link("/ChengTang1205/signal-brief", "github_story");
  link("/ChengTang1205/signal-brief/generate", "github_story");
  link("/ChengTang1205/signal-brief", "github_template");
  link("/ChengTang1205/elsewhere", "github_test");
  assert.deepEqual(data.slice(2).map(e => e.t), ["github_story", "github_template", "github_source"]);
  assert.ok(data.slice(2).every(e => e.e === "article_click" && e.event === "outbound"));
  assert.doesNotMatch(JSON.stringify(data), /private/);
  assert.equal(run("/?utm_source=tools", origin).data[0].u, "");
  assert.equal(run("/?owner=1", origin).data.length, 0);
});
