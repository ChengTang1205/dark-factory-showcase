/**
 * Signal Brief Public Read-Only Remote MCP Server (Cloudflare Worker, Streamable HTTP JSON-RPC 2.0).
 *
 * Connects Claude Desktop, Cursor, OpenClaw, Cherry Studio & any MCP client directly to
 * Signal Brief's 100+ live CN/EN deduplicated news signals, risk pulse, entity timeline & calendar.
 *
 * Endpoints:
 *   GET  /        -> Human-friendly setup page with 1-click copy MCP config
 *   GET  /health  -> Service status & live feed metadata
 *   POST /mcp     -> Streamable HTTP MCP JSON-RPC 2.0 endpoint (initialize, tools/list, tools/call, ping)
 */

const PROTOCOL_VERSION = "2025-03-26";

const VALID_CATS = [
  "all", "finance", "ai_tech", "ev_auto", "dev_sec", "startup", "world",
  "science", "crypto", "cn", "gadgets", "gaming", "health", "sports",
];

const SYNONYMS = [
  ["英伟达", "nvidia", "nvda"], ["美联储", "fed", "federal reserve", "fomc"],
  ["降息", "rate cut", "cut rates"], ["通胀", "inflation", "cpi", "pce"],
  ["比特币", "bitcoin", "btc"], ["以太坊", "ethereum", "eth"],
  ["人工智能", "ai", "llm", "大模型", "gpt", "openai"], ["芯片", "半导体", "chip", "gpu", "semiconductor"],
  ["特斯拉", "tesla", "马斯克", "musk"], ["苹果", "apple"], ["微软", "microsoft"], ["谷歌", "google", "gemini"],
  ["比亚迪", "byd"], ["小米", "xiaomi"], ["自动驾驶", "智驾", "fsd", "robotaxi", "waymo"],
  ["黄金", "gold"], ["原油", "oil", "crude"], ["美股", "nasdaq", "s&p", "stocks"],
  ["中国", "china", "a股", "港股", "恒生"], ["开源", "github", "open source"],
];

const TOOLS = [
  {
    name: "get_top_signals",
    description:
      "Fetch top deduplicated high-signal global news from Signal Brief (100+ CN/EN sources across 13 verticals, updated every 30 minutes). Returns Chinese & English titles, multi-source resonance counts, impact insights, multi-source perspective contrasts, and source URLs.",
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: {
      type: "object",
      properties: {
        category: {
          type: "string",
          enum: VALID_CATS,
          description: "Vertical filter (default: 'all').",
        },
        limit: {
          type: "integer",
          minimum: 1,
          maximum: 25,
          description: "Number of stories to return (default: 10, max: 25).",
        },
        multi_source_only: {
          type: "boolean",
          description: "If true, return only multi-source corroborated hot stories (count >= 2).",
        },
      },
    },
  },
  {
    name: "search_signals",
    description:
      "Search across all 550+ live deduplicated global news events by Chinese or English keyword (supports automatic bilingual synonym expansion like 英伟达/NVIDIA, 美联储/Fed, 比特币/BTC).",
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: {
      type: "object",
      required: ["query"],
      properties: {
        query: { type: "string", description: "Search keyword in Chinese or English." },
        sentiment: {
          type: "string",
          enum: ["all", "bullish", "bearish", "risk", "neutral"],
          description: "Optional sentiment filter.",
        },
        limit: { type: "integer", minimum: 1, maximum: 20, description: "Max results (default: 10)." },
      },
    },
  },
  {
    name: "get_market_and_risk_pulse",
    description:
      "Get Signal Brief's live global 9-asset market pulse (S&P 500, NASDAQ, HSI, SSE, Gold, Brent Oil, USD/CNH, BTC, ETH), Global Risk Temperature (0-100), Cross-Domain Convergence hotspots, and 60-second AI Chief Editor overview.",
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: "object", properties: {} },
  },
  {
    name: "get_entity_timeline",
    description:
      "Trace chronological coverage of any tracked entity (company, asset, country, tech theme like 英伟达, 美联储, OpenAI, 比特币, 特斯拉) across up to 7 days of rolling Signal Brief archives.",
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: {
      type: "object",
      required: ["entity"],
      properties: {
        entity: { type: "string", description: "Entity name in Chinese or English." },
        days: { type: "integer", minimum: 1, maximum: 7, description: "Number of archive days to scan (default: 7)." },
      },
    },
  },
  {
    name: "get_catalyst_calendar",
    description:
      "Get Signal Brief's curated list of upcoming high-impact macroeconomic, policy, earnings, crypto, and tech catalysts.",
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: "object", properties: {} },
  },
];

function corsHeaders(origin) {
  return {
    "Access-Control-Allow-Origin": origin || "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version",
    "Access-Control-Expose-Headers": "Mcp-Session-Id",
  };
}

function expandTerms(raw) {
  const t = String(raw || "").trim().toLowerCase();
  if (!t) return [];
  const set = new Set([t]);
  for (const grp of SYNONYMS) {
    if (grp.some((w) => w === t || (t.length >= 2 && w.includes(t)) || (w.length >= 2 && t.includes(w)))) {
      for (const w of grp) set.add(w);
    }
  }
  return [...set];
}

function matchesQuery(ev, terms) {
  const hay = [
    ev.title, ev.title_zh, ev.snippet, ev.snippet_zh, ev.impact_zh,
    ev.source, ...(ev.sources || []), ...(ev.entities || []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return terms.some((t) => hay.includes(t));
}

function compactEvent(ev) {
  return {
    id: ev.id,
    title_zh: ev.title_zh || ev.title,
    title_orig: ev.lang === "en" ? ev.title : undefined,
    category: ev.category,
    source: ev.source,
    sources_count: ev.unique_sources || 1,
    articles_count: ev.count || 1,
    signal_score: ev.signal_score,
    sentiment: ev.sentiment || "neutral",
    trend_tag: ev.trend_tag || undefined,
    impact_zh: ev.impact_zh || undefined,
    angles_zh: ev.angles_zh || undefined,
    bullets_zh: ev.bullets_zh && ev.bullets_zh.length ? ev.bullets_zh : undefined,
    entities: ev.entities || [],
    published_ts: ev.published_ts,
    url: ev.url,
  };
}

async function fetchJsonCached(url) {
  const r = await fetch(url, { cf: { cacheTtl: 180, cacheEverything: true } });
  if (!r.ok) throw new Error(`Upstream HTTP ${r.status}`);
  return await r.json();
}

async function runTool(name, args, siteBase) {
  const latest = await fetchJsonCached(`${siteBase}/data/latest.json`);
  const events = Array.isArray(latest.events) ? latest.events : [];

  if (name === "get_top_signals") {
    const cat = VALID_CATS.includes(args && args.category) ? args.category : "all";
    const limit = Math.max(1, Math.min(25, Number((args && args.limit) || 10)));
    const multiOnly = Boolean(args && args.multi_source_only);
    const filtered = events
      .filter((e) => (cat === "all" || e.category === cat) && (!multiOnly || (e.count || 1) >= 2))
      .slice(0, limit)
      .map(compactEvent);
    return {
      generated_at: latest.generated_at,
      feeds_ok: latest.feeds_ok,
      category: cat,
      count: filtered.length,
      site_url: `${siteBase}/`,
      signals: filtered,
    };
  }

  if (name === "search_signals") {
    const q = String((args && args.query) || "").trim();
    if (!q) throw new Error("Missing required parameter: query");
    const terms = expandTerms(q);
    const sent = String((args && args.sentiment) || "all");
    const limit = Math.max(1, Math.min(20, Number((args && args.limit) || 10)));
    const hits = events
      .filter((e) => (sent === "all" || e.sentiment === sent) && matchesQuery(e, terms))
      .slice(0, limit)
      .map(compactEvent);
    return {
      generated_at: latest.generated_at,
      query: q,
      expanded_terms: terms.slice(0, 8),
      matched: hits.length,
      signals: hits,
    };
  }

  if (name === "get_market_and_risk_pulse") {
    return {
      generated_at: latest.generated_at,
      feeds_ok: latest.feeds_ok,
      feeds_total: latest.feeds_total,
      risk_pulse: latest.risk_pulse || null,
      daily_digest: latest.daily_digest || null,
      market_ticker: latest.market_ticker || [],
      hot_entities: (latest.hot_entities || []).slice(0, 12),
      audio_brief_url: latest.audio_mp3 ? `${siteBase}/data/daily_brief.mp3` : null,
      site_url: `${siteBase}/`,
    };
  }

  if (name === "get_entity_timeline") {
    const entity = String((args && args.entity) || "").trim();
    if (!entity) throw new Error("Missing required parameter: entity");
    const maxDays = Math.max(1, Math.min(7, Number((args && args.days) || 7)));
    const terms = expandTerms(entity);
    const curDate = latest.date || new Date().toISOString().slice(0, 10);
    const dates = [...new Set([curDate, ...(latest.archive_dates || [])])].slice(0, maxDays).sort();
    const timeline = [];
    for (const dt of dates) {
      let dayEvs = dt === curDate ? events : [];
      if (dt !== curDate) {
        try {
          const arch = await fetchJsonCached(`${siteBase}/data/archive/${encodeURIComponent(dt)}.json`);
          dayEvs = Array.isArray(arch.events) ? arch.events : [];
        } catch {}
      }
      const hits = dayEvs
        .filter((e) => (e.entities || []).includes(entity) || matchesQuery(e, terms))
        .slice(0, 6)
        .map(compactEvent);
      if (hits.length) timeline.push({ date: dt, count: hits.length, stories: hits });
    }
    return { entity, days_scanned: dates.length, matched_days: timeline.length, timeline };
  }

  if (name === "get_catalyst_calendar") {
    return {
      date: latest.date,
      generated_at: latest.generated_at,
      upcoming_calendar: latest.upcoming_calendar || [],
      site_url: `${siteBase}/`,
    };
  }

  throw new Error(`Unknown tool: ${name}`);
}

function rpcOk(id, result, cors) {
  return new Response(JSON.stringify({ jsonrpc: "2.0", id, result }), {
    status: 200,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
  });
}

function rpcErr(id, code, message, cors) {
  return new Response(JSON.stringify({ jsonrpc: "2.0", id: id ?? null, error: { code, message } }), {
    status: 200,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
  });
}

function renderLandingHtml(workerOrigin, siteBase) {
  const mcpUrl = `${workerOrigin}/mcp`;
  const cfgJson = JSON.stringify(
    { mcpServers: { "signal-brief": { url: mcpUrl } } },
    null,
    2
  );
  return `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
<title>⚡ 信号早报 Remote MCP Server</title>
<style>
  body{margin:0;background:#080d1a;color:#eef3fb;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;padding:28px 16px;line-height:1.65;}
  .box{max-width:740px;margin:0 auto;background:#10192e;border:1px solid #233152;border-radius:16px;padding:24px;}
  h1{margin:0 0 6px;font-size:22px;} .muted{color:#93a6c8;font-size:13.5px;}
  pre{background:#090f1f;border:1px solid #233152;border-radius:10px;padding:14px;overflow:auto;color:#38bdf8;font-size:13px;}
  .tag{display:inline-block;background:rgba(56,189,248,0.14);color:#38bdf8;font-size:12px;font-weight:800;padding:2px 9px;border-radius:99px;margin-right:6px;}
  a{color:#38bdf8;}
</style></head><body><div class="box">
  <div><span class="tag">MCP Protocol ${PROTOCOL_VERSION}</span><span class="tag">Read-Only · Free</span></div>
  <h1>⚡ 信号早报 Public Remote MCP Server</h1>
  <p class="muted">将 100+ 全球中英文一手信源（每 30 分钟跨语种去重、风险温度计、7 天实体脉络与催化日程）一键接入 Claude / Cursor / OpenClaw / Cherry Studio。</p>
  <h3>🔌 Streamable HTTP Endpoint</h3>
  <pre>${mcpUrl}</pre>
  <h3>📋 客户端配置示例（MCP JSON）</h3>
  <pre>${cfgJson}</pre>
  <h3>🛠️ 内置 5 个只读工具</h3>
  <ul>
    <li><code>get_top_signals</code> — 按 13 个领域拉取高信号去重热点（含核心影响与多源视角对比）</li>
    <li><code>search_signals</code> — 中英同义词互通检索全站 550+ 条实时事件</li>
    <li><code>get_market_and_risk_pulse</code> — 获取 9 大全球资产行情、风险温度计与跨领域共振</li>
    <li><code>get_entity_timeline</code> — 回溯任意实体（英伟达/美联储/BTC等）近 7 天演进脉络</li>
    <li><code>get_catalyst_calendar</code> — 获取近期重磅财经与科技催化日程</li>
  </ul>
  <p class="muted">👉 访问完整可视化网页版：<a href="${siteBase}/">${siteBase}/</a></p>
</div></body></html>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin);
    const siteBase = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    if (url.pathname === "/" && request.method === "GET") {
      return new Response(renderLandingHtml(url.origin, siteBase), {
        status: 200,
        headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=300" },
      });
    }

    if (url.pathname === "/health" && request.method === "GET") {
      return new Response(
        JSON.stringify({
          ok: true,
          service: "signal-brief-mcp",
          protocol: PROTOCOL_VERSION,
          endpoint: `${url.origin}/mcp`,
          tools: TOOLS.map((t) => t.name),
          site_base_url: siteBase,
        }),
        { status: 200, headers: { ...cors, "Content-Type": "application/json; charset=utf-8" } }
      );
    }

    if (url.pathname === "/mcp" && request.method === "POST") {
      let msg;
      try {
        msg = await request.json();
      } catch {
        return rpcErr(null, -32700, "Parse error: invalid JSON", cors);
      }

      if (!msg || typeof msg !== "object" || msg.jsonrpc !== "2.0") {
        return rpcErr(msg && msg.id, -32600, "Invalid Request: expected JSON-RPC 2.0", cors);
      }

      const { id, method, params } = msg;

      if (method === "notifications/initialized" || method === "notifications/cancelled") {
        return new Response(null, { status: 202, headers: cors });
      }

      if (method === "ping") {
        return rpcOk(id, {}, cors);
      }

      if (method === "initialize") {
        return rpcOk(
          id,
          {
            protocolVersion: (params && params.protocolVersion) || PROTOCOL_VERSION,
            capabilities: { tools: { listChanged: false } },
            serverInfo: { name: "signal-brief-mcp", version: "1.0.0" },
            instructions:
              "Use Signal Brief MCP tools to retrieve real-time deduplicated bilingual global news signals, risk pulse, cross-domain convergence, 7-day entity timelines, and upcoming catalysts.",
          },
          cors
        );
      }

      if (method === "tools/list") {
        return rpcOk(id, { tools: TOOLS }, cors);
      }

      if (method === "tools/call") {
        const toolName = params && params.name;
        const toolArgs = (params && params.arguments) || {};
        try {
          const data = await runTool(toolName, toolArgs, siteBase);
          return rpcOk(
            id,
            {
              content: [{ type: "text", text: JSON.stringify(data, null, 2) }],
              isError: false,
            },
            cors
          );
        } catch (err) {
          return rpcOk(
            id,
            {
              content: [{ type: "text", text: `Error: ${err && err.message ? err.message : String(err)}` }],
              isError: true,
            },
            cors
          );
        }
      }

      return rpcErr(id, -32601, `Method not found: ${method}`, cors);
    }

    return new Response(JSON.stringify({ error: "Not Found. Use POST /mcp or GET /health" }), {
      status: 404,
      headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
    });
  },
};
