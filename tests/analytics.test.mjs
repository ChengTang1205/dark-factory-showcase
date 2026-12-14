import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { timingSafeEqual } from "node:crypto";
import { handlePulse, handleStatsData } from "../cloudflare_subscribe_worker/src/analytics.js";

const origin = "https://brief.test";
const endpoint = origin + "/pulse";

test("reader and tool events reach the dashboard without double counting", async () => {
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
  const url = new URL(origin + "/stats/data?range=7d");
  const request = new Request(url, { headers: { authorization: "Bearer test-only" } });
  const response = await handleStatsData(request, env, url);
  const { summary, features } = await response.json();
  assert.equal(response.status, 200);
  for (const metric of ["uv", "share_uv", "github_uv", "template_uv", "tool_uv"]) {
    assert.equal(summary[metric], 1, metric);
  }
  assert.equal(features.find(row => row.name === "outbound").cnt, 3);
  db.close();
});
