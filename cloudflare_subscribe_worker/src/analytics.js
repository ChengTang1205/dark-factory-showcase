/**
 * First-party real-time privacy-preserving analytics & private cockpit for Signal Brief.
 *
 * Design principles:
 * - Zero raw IP storage: daily salted SHA-256(day_cst | ip | ua | salt) + anonymous random client_id.
 * - Anti-adblock benign endpoint: POST /pulse (accepts sendBeacon text/plain or JSON, 0 CORS preflight).
 * - Automatic bot filtering (UA patterns + client webdriver flag), never mixed into human UV.
 * - GMT+8 (Asia/Shanghai) calendar days and hourly buckets for Chinese editorial cadence.
 * - Constant-time secret check (SHA-256 + crypto.subtle.timingSafeEqual) on /stats & /stats/data.
 */

const VALID_EVENTS = new Set([
  "pv",
  "engage",
  "asset_open",
  "asset_compare",
  "heatmap_open",
  "search_ticker",
  "watchlist_add",
  "ai_ask",
  "podcast_play",
  "article_click",
  "brief_share",
  "subscribe_open",
  "outbound",
  "mcp_modal_open",
  "mcp_copy",
  "asset_compare_modal",
  "share_preview",
  "watch_updates",
  "tool_use",
]);

const BOT_UA_RE =
  /bot|crawl|spider|slurp|headless|playwright|puppeteer|selenium|phantom|lighthouse|pagespeed|curl|wget|python-requests|python-urllib|axios|node-fetch|go-http-client|java\/|okhttp|facebookexternalhit|twitterbot|slackbot|discordbot|telegrambot|whatsapp|linkedinbot|pinterest|preview|uptime|monitor|check_http|ahrefs|semrush|mj12bot|dotbot|bytespider|petalbot|bingpreview|googlebot|yandex|baiduspider|sogou|360spider|duckduckbot|applebot|gptbot|claudebot|oai-searchbot|perplexitybot|ccbot|postman|insomnia/i;

function escHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

export async function verifySecret(provided, expected) {
  const aStr = String(provided || "").trim();
  const bStr = String(expected || "").trim();
  if (!aStr || !bStr) return false;
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(aStr)),
    crypto.subtle.digest("SHA-256", enc.encode(bStr)),
  ]);
  if (typeof crypto.subtle.timingSafeEqual === "function") {
    return crypto.subtle.timingSafeEqual(a, b);
  }
  const ua = new Uint8Array(a);
  const ub = new Uint8Array(b);
  let diff = 0;
  for (let i = 0; i < ua.length; i++) diff |= ua[i] ^ ub[i];
  return diff === 0;
}

function getCstParts(ms) {
  const shifted = new Date(ms + 8 * 3600 * 1000);
  const iso = shifted.toISOString();
  return {
    day: iso.slice(0, 10),
    hour: iso.slice(11, 13),
    hms: iso.slice(11, 19),
    full: `${iso.slice(0, 10)} ${iso.slice(11, 19)}`,
  };
}

function shiftCstDay(nowMs, deltaDays) {
  return getCstParts(nowMs + deltaDays * 86400 * 1000).day;
}

async function sha256Hex(input) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function parseUA(uaRaw) {
  const ua = String(uaRaw || "");
  let os = "Other";
  if (/iPhone|iPad|iPod/i.test(ua)) os = "iOS";
  else if (/Android/i.test(ua)) os = "Android";
  else if (/Mac OS X|Macintosh/i.test(ua)) os = "macOS";
  else if (/Windows NT/i.test(ua)) os = "Windows";
  else if (/Linux/i.test(ua)) os = "Linux";

  let device = "desktop";
  if (/iPad|Tablet|PlayBook/i.test(ua) || (/Android/i.test(ua) && !/Mobile/i.test(ua))) {
    device = "tablet";
  } else if (/Mobile|iPhone|iPod|Android/i.test(ua)) {
    device = "mobile";
  }

  let browser = "Other";
  if (/MicroMessenger/i.test(ua)) browser = "WeChat";
  else if (/EdgA?|Edge/i.test(ua)) browser = "Edge";
  else if (/OPR|Opera/i.test(ua)) browser = "Opera";
  else if (/Firefox|FxiOS/i.test(ua)) browser = "Firefox";
  else if (/Chrome|CriOS/i.test(ua)) browser = "Chrome";
  else if (/Safari/i.test(ua)) browser = "Safari";

  return { os, device, browser };
}

function normalizeRefHost(rawRef, allowedOrigins) {
  const s = String(rawRef || "").trim();
  if (!s) return "";
  try {
    const u = new URL(s.startsWith("http") ? s : `https://${s}`);
    const host = u.hostname.toLowerCase().replace(/^www\./, "");
    for (const o of allowedOrigins) {
      try {
        const oh = new URL(o).hostname.toLowerCase().replace(/^www\./, "");
        if (host === oh) return "";
      } catch {}
    }
    return host.slice(0, 80);
  } catch {
    return "";
  }
}

function sanitizeId(raw, maxLen = 40) {
  return String(raw || "").trim().replace(/[^a-zA-Z0-9_-]/g, "").slice(0, maxLen);
}

function sanitizeText(raw, maxLen = 80) {
  return String(raw || "").replace(/[\r\n\t]/g, " ").trim().slice(0, maxLen);
}

function extractAdminKey(request, url) {
  const auth = request.headers.get("Authorization") || "";
  if (auth.startsWith("Bearer ")) return auth.slice(7).trim();
  return String(url.searchParams.get("key") || "").trim();
}

export async function handlePulse(request, env, cors, allowedOrigins) {
  const origin = request.headers.get("Origin") || "";
  const reqRef = request.headers.get("Referer") || "";

  let originAllowed = false;
  if (origin && allowedOrigins.has(origin)) {
    originAllowed = true;
  } else if (!origin && reqRef) {
    try {
      if (allowedOrigins.has(new URL(reqRef).origin)) originAllowed = true;
    } catch {}
  }
  if (!originAllowed) {
    return new Response(null, { status: 403, headers: cors });
  }

  let body;
  try {
    const raw = await request.text();
    if (!raw || raw.length > 4096) {
      return new Response(null, { status: 400, headers: cors });
    }
    body = JSON.parse(raw);
  } catch {
    return new Response(null, { status: 400, headers: cors });
  }

  const eventType = String(body.event || body.e || "pv").trim();
  if (!VALID_EVENTS.has(eventType)) {
    return new Response(null, { status: 400, headers: cors });
  }

  const nowMs = Date.now();
  const cst = getCstParts(nowMs);
  const ua = request.headers.get("User-Agent") || "";
  const ip = request.headers.get("CF-Connecting-IP") || "";
  const cf = request.cf || {};

  const isBot =
    !ua ||
    body.wd === 1 ||
    body.wd === true ||
    BOT_UA_RE.test(ua) ||
    (cf.botManagement && typeof cf.botManagement.score === "number" && cf.botManagement.score < 25)
      ? 1
      : 0;

  const salt = String(env.ANALYTICS_SALT || env.STATS_ADMIN_KEY || "signal-brief-default-salt");
  const visitorHash = (await sha256Hex(`${cst.day}|${ip}|${ua}|${salt}`)).slice(0, 24);
  const clientId = sanitizeId(body.cid, 36);
  const sessionId = sanitizeId(body.sid, 24);
  const target = sanitizeText(body.t, 80);
  const pathRaw = sanitizeText(body.p || "/", 120);
  const path = pathRaw.startsWith("/") ? pathRaw : "/";
  const refHost = normalizeRefHost(body.r, allowedOrigins);
  const utmSource = sanitizeText(body.u, 40).toLowerCase();
  const country = sanitizeText(cf.country || "", 8).toUpperCase();
  const city = sanitizeText(cf.city || "", 48);
  const { os, device, browser } = parseUA(ua);

  let isReturning = 0;
  try {
    if (!isBot && clientId) {
      const existing = await env.DB.prepare(
        "SELECT first_day_cst, last_day_cst FROM site_visitors WHERE client_id = ?"
      )
        .bind(clientId)
        .first();

      if (existing) {
        if (existing.first_day_cst < cst.day) isReturning = 1;
        if (eventType === "pv") {
          const dayInc = existing.last_day_cst < cst.day ? 1 : 0;
          await env.DB.prepare(
            `UPDATE site_visitors
             SET last_day_cst = ?, last_ts = ?, visit_days = visit_days + ?, pv_count = pv_count + 1,
                 last_country = CASE WHEN ? != '' THEN ? ELSE last_country END,
                 last_city = CASE WHEN ? != '' THEN ? ELSE last_city END,
                 last_os = ?, last_browser = ?
             WHERE client_id = ?`
          )
            .bind(cst.day, nowMs, dayInc, country, country, city, city, os, browser, clientId)
            .run();
        } else {
          await env.DB.prepare("UPDATE site_visitors SET last_ts = ? WHERE client_id = ?")
            .bind(nowMs, clientId)
            .run();
        }
      } else if (eventType === "pv") {
        await env.DB.prepare(
          `INSERT OR IGNORE INTO site_visitors
           (client_id, first_day_cst, last_day_cst, last_ts, visit_days, pv_count, last_country, last_city, last_os, last_browser, first_ref)
           VALUES (?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?)`
        )
          .bind(clientId, cst.day, cst.day, nowMs, country, city, os, browser, refHost || utmSource)
          .run();
      }
    }

    await env.DB.prepare(
      `INSERT INTO site_events
       (ts, day_cst, hour_cst, event_type, target, path, visitor_hash, client_id, session_id,
        ref_host, utm_source, country, city, device, os, browser, is_returning, is_bot)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
    )
      .bind(
        nowMs, cst.day, cst.hour, eventType, target, path, visitorHash, clientId, sessionId,
        refHost, utmSource, country, city, device, os, browser, isReturning, isBot
      )
      .run();
  } catch (err) {
    console.log(JSON.stringify({ event: "pulse_db_err", err: String(err) }));
  }

  return new Response(null, { status: 204, headers: { ...cors, "Cache-Control": "no-store" } });
}

export async function handleStatsData(request, env, url) {
  const key = extractAdminKey(request, url);
  const authorized = await verifySecret(key, env.STATS_ADMIN_KEY);
  const baseHeaders = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
  };
  if (!authorized) {
    return new Response(JSON.stringify({ ok: false, error: "Unauthorized" }), { status: 401, headers: baseHeaders });
  }

  const rangeParam = String(url.searchParams.get("range") || "today").toLowerCase();
  const rangeMap = { today: 1, "7d": 7, "14d": 14, "30d": 30 };
  const days = rangeMap[rangeParam] || 1;
  const rangeKey = rangeMap[rangeParam] ? rangeParam : "today";

  const nowMs = Date.now();
  const cst = getCstParts(nowMs);
  const startDay = shiftCstDay(nowMs, -(days - 1));
  const fiveMinAgo = nowMs - 5 * 60 * 1000;
  const thirtyMinAgo = nowMs - 30 * 60 * 1000;

  const visitorExpr = "COALESCE(NULLIF(client_id, ''), visitor_hash)";

  try {
    const [
      online5Row,
      online30Row,
      summaryRow,
      engagedRow,
      botRow,
      allTimeRow,
      subRow,
      retBreakdownRow,
      trendRes,
      refRes,
      geoRes,
      devRes,
      osRes,
      browserRes,
      featRes,
      targetRes,
      pathRes,
      feedRes,
    ] = await Promise.all([
      env.DB.prepare(`SELECT COUNT(DISTINCT ${visitorExpr}) AS uv FROM site_events WHERE ts >= ? AND is_bot = 0`)
        .bind(fiveMinAgo).first(),
      env.DB.prepare(`SELECT COUNT(DISTINCT ${visitorExpr}) AS uv FROM site_events WHERE ts >= ? AND is_bot = 0`)
        .bind(thirtyMinAgo).first(),
      env.DB.prepare(
        `SELECT
           COUNT(DISTINCT ${visitorExpr}) AS uv,
           COUNT(DISTINCT visitor_hash) AS ip_ua_uv,
           SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv,
           COUNT(DISTINCT CASE WHEN event_type IN ('outbound','article_click') AND target GLOB 'github_*'
                              THEN ${visitorExpr} END) AS github_uv,
          COUNT(DISTINCT CASE WHEN event_type IN ('outbound','article_click') AND target = 'github_template'
                              THEN ${visitorExpr} END) AS template_uv,
          COUNT(DISTINCT CASE WHEN event_type IN ('tool_use', 'asset_compare', 'asset_compare_modal', 'mcp_copy', 'watch_updates')
                              THEN ${visitorExpr} END) AS tool_uv,
          COUNT(DISTINCT CASE WHEN event_type = 'pv' AND utm_source IN
                             ('ticker_share', 'daily_poster', 'story_share', 'compare_share', 'tools_share')
                              THEN ${visitorExpr} END) AS share_uv,
          SUM(CASE WHEN event_type NOT IN ('pv', 'engage') THEN 1 ELSE 0 END) AS actions
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0`
      ).bind(startDay).first(),
      env.DB.prepare(
        `SELECT COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0 AND event_type != 'pv'`
      ).bind(startDay).first(),
      env.DB.prepare(
        `SELECT COUNT(*) AS cnt FROM site_events WHERE day_cst >= ? AND is_bot = 1`
      ).bind(startDay).first(),
      env.DB.prepare(
        `SELECT
           COUNT(*) AS total_uv,
           SUM(CASE WHEN visit_days >= 2 THEN 1 ELSE 0 END) AS loyal_uv
         FROM site_visitors`
      ).first(),
      env.DB.prepare(
        `SELECT COUNT(*) AS cnt FROM subscribers WHERE status = 'active'`
      ).first(),
      rangeKey === "today"
        ? env.DB.prepare(
            `SELECT
               SUM(CASE WHEN first_day_cst >= ? THEN 1 ELSE 0 END) AS new_uv,
               SUM(CASE WHEN first_day_cst < ? THEN 1 ELSE 0 END) AS returning_uv
             FROM site_visitors
             WHERE last_day_cst >= ?`
          ).bind(startDay, startDay, startDay).first()
        : env.DB.prepare(
            `SELECT
               SUM(CASE WHEN first_day_cst >= ? AND visit_days <= 1 THEN 1 ELSE 0 END) AS new_uv,
               SUM(CASE WHEN first_day_cst < ? OR visit_days >= 2 THEN 1 ELSE 0 END) AS returning_uv
             FROM site_visitors
             WHERE last_day_cst >= ?`
          ).bind(startDay, startDay, startDay).first(),
      rangeKey === "today"
        ? env.DB.prepare(
            `SELECT hour_cst AS bucket,
                    COUNT(DISTINCT ${visitorExpr}) AS uv,
                    SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
             FROM site_events
             WHERE day_cst = ? AND is_bot = 0
             GROUP BY hour_cst
             ORDER BY hour_cst ASC`
          ).bind(cst.day).all()
        : env.DB.prepare(
            `SELECT day_cst AS bucket,
                    COUNT(DISTINCT ${visitorExpr}) AS uv,
                    SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
             FROM site_events
             WHERE day_cst >= ? AND is_bot = 0
             GROUP BY day_cst
             ORDER BY day_cst ASC`
          ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT
           CASE
             WHEN utm_source != '' THEN 'utm:' || utm_source
             WHEN ref_host != '' THEN ref_host
             ELSE '直接访问 / 书签'
           END AS source,
           COUNT(DISTINCT ${visitorExpr}) AS uv,
           COUNT(*) AS pv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0 AND event_type = 'pv'
         GROUP BY source
         ORDER BY uv DESC, pv DESC
         LIMIT 12`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT
           CASE WHEN country != '' THEN country ELSE '未知' END AS country,
           city,
           COUNT(DISTINCT ${visitorExpr}) AS uv,
           SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0
         GROUP BY country, city
         ORDER BY uv DESC, pv DESC
         LIMIT 12`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT device AS name, COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0
         GROUP BY device ORDER BY uv DESC`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT os AS name, COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0
         GROUP BY os ORDER BY uv DESC LIMIT 8`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT browser AS name, COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0
         GROUP BY browser ORDER BY uv DESC LIMIT 8`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT event_type AS name,
                COUNT(*) AS cnt,
                COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0 AND event_type NOT IN ('pv', 'engage')
         GROUP BY event_type
         ORDER BY cnt DESC`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT event_type, target,
                COUNT(*) AS cnt,
                COUNT(DISTINCT ${visitorExpr}) AS uv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0 AND target != '' AND event_type NOT IN ('pv', 'engage')
         GROUP BY event_type, target
         ORDER BY cnt DESC
         LIMIT 12`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT path,
                COUNT(DISTINCT ${visitorExpr}) AS uv,
                COUNT(*) AS pv
         FROM site_events
         WHERE day_cst >= ? AND is_bot = 0 AND event_type = 'pv'
         GROUP BY path
         ORDER BY pv DESC
         LIMIT 10`
      ).bind(startDay).all(),
      env.DB.prepare(
        `SELECT ts, day_cst, event_type, target, path,
                SUBSTR(COALESCE(NULLIF(client_id, ''), visitor_hash), 1, 6) AS vtag,
                is_returning, ref_host, utm_source, country, city, device, os, browser
         FROM site_events
         WHERE is_bot = 0
         ORDER BY ts DESC
         LIMIT 40`
      ).all(),
    ]);

    const uv = Number(summaryRow?.uv || 0);
    const pv = Number(summaryRow?.pv || 0);
    const engagedUv = Number(engagedRow?.uv || 0);

    // Gap-fill trend buckets cleanly
    const rawBuckets = new Map((trendRes?.results || []).map((r) => [String(r.bucket), r]));
    const trend = [];
    if (rangeKey === "today") {
      const curH = Number(cst.hour);
      for (let h = 0; h <= Math.max(curH, 23); h++) {
        const keyH = String(h).padStart(2, "0");
        const row = rawBuckets.get(keyH);
        trend.push({
          label: `${keyH}:00`,
          uv: Number(row?.uv || 0),
          pv: Number(row?.pv || 0),
          future: h > curH,
        });
      }
    } else {
      for (let i = days - 1; i >= 0; i--) {
        const dStr = shiftCstDay(nowMs, -i);
        const row = rawBuckets.get(dStr);
        trend.push({
          label: dStr.slice(5),
          day: dStr,
          uv: Number(row?.uv || 0),
          pv: Number(row?.pv || 0),
          future: false,
        });
      }
    }

    const recentFeed = (feedRes?.results || []).map((r) => {
      const t = getCstParts(Number(r.ts || nowMs));
      return {
        ts: Number(r.ts),
        day: r.day_cst,
        time: t.hms,
        event: r.event_type,
        target: r.target || "",
        path: r.path || "/",
        vtag: String(r.vtag || "").toUpperCase(),
        returning: Boolean(r.is_returning),
        ref: r.utm_source ? `utm:${r.utm_source}` : r.ref_host || "直接访问",
        country: r.country || "",
        city: r.city || "",
        device: r.device || "",
        os: r.os || "",
        browser: r.browser || "",
      };
    });

    return new Response(
      JSON.stringify({
        ok: true,
        now_cst: cst.full,
        today_cst: cst.day,
        range: rangeKey,
        start_day_cst: startDay,
        realtime: {
          online_5m_uv: Number(online5Row?.uv || 0),
          online_30m_uv: Number(online30Row?.uv || 0),
          active_subscribers: Number(subRow?.cnt || 0),
        },
        summary: {
          uv,
          ip_ua_uv: Number(summaryRow?.ip_ua_uv || 0),
          pv,
          pv_per_uv: uv > 0 ? Number((pv / uv).toFixed(2)) : 0,
          new_uv: Number(retBreakdownRow?.new_uv || 0),
          returning_uv: Number(retBreakdownRow?.returning_uv || 0),
          github_uv: Number(summaryRow?.github_uv || 0),
          template_uv: Number(summaryRow?.template_uv || 0),
          tool_uv: Number(summaryRow?.tool_uv || 0),
          share_uv: Number(summaryRow?.share_uv || 0),
          engaged_uv: engagedUv,
          engage_rate: uv > 0 ? Number(((engagedUv / uv) * 100).toFixed(1)) : 0,
          actions: Number(summaryRow?.actions || 0),
          bots_filtered: Number(botRow?.cnt || 0),
          all_time_uv: Number(allTimeRow?.total_uv || 0),
          loyal_uv: Number(allTimeRow?.loyal_uv || 0),
        },
        trend,
        referrers: refRes?.results || [],
        geo: geoRes?.results || [],
        devices: {
          device: devRes?.results || [],
          os: osRes?.results || [],
          browser: browserRes?.results || [],
        },
        features: featRes?.results || [],
        top_targets: targetRes?.results || [],
        paths: pathRes?.results || [],
        recent_feed: recentFeed,
      }),
      { status: 200, headers: baseHeaders }
    );
  } catch (err) {
    console.log(JSON.stringify({ event: "stats_query_err", err: String(err) }));
    return new Response(JSON.stringify({ ok: false, error: "Query failed" }), { status: 500, headers: baseHeaders });
  }
}

export async function handleStatsPage(request, env, url) {
  const key = extractAdminKey(request, url);
  const authorized = await verifySecret(key, env.STATS_ADMIN_KEY);
  const siteBase = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");
  const headers = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Frame-Options": "DENY",
  };

  if (!authorized) {
    const loginHtml = `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
    <meta name="robots" content="noindex,nofollow" /><title>信号早报 · 实时访客雷达</title>
    <style>
      body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#F7F5F0;color:#111315;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif;padding:20px;}
      .card{width:100%;max-width:360px;background:#fff;border:1px solid #DFDCD4;padding:26px 24px;}
      h1{margin:0 0 8px;font-size:18px;font-weight:700;letter-spacing:-.01em;}
      p{margin:0 0 16px;font-size:13px;color:#5D626B;line-height:1.6;}
      input{width:100%;box-sizing:border-box;padding:9px 11px;border:1px solid #C8C4BA;font-size:14px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;margin-bottom:12px;}
      button{width:100%;padding:10px;background:#0F4C81;color:#fff;border:0;font-size:14px;font-weight:600;cursor:pointer;}
      button:hover{background:#0B3A63;}
    </style></head><body>
    <form class="card" method="GET" action="/stats">
      <h1>信号早报 · 站长实时雷达</h1>
      <p>请输入私密访问密钥以查看第一方真实去重 UV 与实时行为流水。</p>
      <input type="password" name="key" placeholder="输入 STATS_ADMIN_KEY" required autofocus />
      <button type="submit">验证并进入</button>
    </form></body></html>`;
    return new Response(loginHtml, { status: 401, headers });
  }

  const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<meta name="robots" content="noindex,nofollow" />
<meta name="referrer" content="no-referrer" />
<title>信号早报 · 实时访客雷达（第一方精准 UV）</title>
<style>
  :root {
    --bg: #F7F5F0;
    --surface: #FFFFFF;
    --subtle: #F2EFE9;
    --ink: #111315;
    --ink-2: #4B515B;
    --muted: #767C87;
    --rule: #E3DFD6;
    --rule-strong: #C9C4B8;
    --brand: #0F4C81;
    --up: #0E7A4B;
    --warn: #B45309;
    --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 13px; line-height: 1.5; -webkit-font-smoothing: antialiased; }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 18px 16px 40px; }
  .topbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 14px; border-bottom: 2px solid var(--ink); margin-bottom: 16px; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .brand-bar { width: 4px; height: 22px; background: var(--brand); }
  .brand h1 { margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -.01em; }
  .live-pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px; border: 1px solid #B7E1CD; background: #ECFDF5; color: var(--up); font-size: 11.5px; font-weight: 600; }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--up); animation: pulse 1.8s infinite; }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: .28; } }
  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .seg { display: inline-flex; border: 1px solid var(--rule-strong); background: var(--surface); }
  .seg button { border: 0; border-right: 1px solid var(--rule); background: transparent; padding: 5px 11px; font-size: 12px; font-weight: 600; color: var(--ink-2); cursor: pointer; }
  .seg button:last-child { border-right: 0; }
  .seg button.active { background: var(--ink); color: #fff; }
  .btn { border: 1px solid var(--rule-strong); background: var(--surface); color: var(--ink); padding: 5px 10px; font-size: 12px; font-weight: 600; cursor: pointer; }
  .btn:hover { background: var(--subtle); }
  .meta-line { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 14px; color: var(--muted); font-size: 12px; }
  .mono { font-family: var(--mono); font-variant-numeric: tabular-nums; }

  .kpis { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-bottom: 14px; }
  @media (max-width: 960px) { .kpis { grid-template-columns: repeat(2, 1fr); } }
  .kpi { background: var(--surface); border: 1px solid var(--rule); padding: 13px 14px; }
  .kpi.hl { border-top: 3px solid var(--up); }
  .kpi.hl-brand { border-top: 3px solid var(--brand); }
  .kpi-label { font-size: 11.5px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .03em; }
  .kpi-val { font-size: 28px; font-weight: 800; margin: 4px 0 2px; line-height: 1.15; letter-spacing: -.02em; }
  .kpi-sub { font-size: 11.5px; color: var(--ink-2); }

  .panel { background: var(--surface); border: 1px solid var(--rule); padding: 14px 16px; margin-bottom: 14px; }
  .panel-hd { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid var(--rule); }
  .panel-title { font-size: 13.5px; font-weight: 800; letter-spacing: -.01em; }
  .panel-sub { font-size: 11.5px; color: var(--muted); }

  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
  @media (max-width: 820px) { .grid2 { grid-template-columns: 1fr; } }

  .bar-list { display: flex; flex-direction: column; gap: 8px; }
  .bar-row { display: grid; grid-template-columns: 1fr auto; gap: 8px; align-items: center; }
  .bar-name { font-size: 12.5px; font-weight: 600; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar-num { font-size: 12px; color: var(--ink-2); white-space: nowrap; }
  .bar-track { grid-column: 1 / -1; height: 5px; background: var(--subtle); overflow: hidden; }
  .bar-fill { height: 100%; background: var(--brand); }
  .bar-fill.green { background: var(--up); }

  .chip-grid { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .chip { border: 1px solid var(--rule); background: var(--subtle); padding: 3px 8px; font-size: 11.5px; color: var(--ink-2); }
  .chip strong { color: var(--ink); }

  .chart-wrap { width: 100%; overflow-x: auto; }
  svg.chart { display: block; width: 100%; height: 185px; }

  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th { text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--ink); color: var(--muted); font-weight: 700; font-size: 11px; white-space: nowrap; }
  td { padding: 7px 8px; border-bottom: 1px solid var(--rule); vertical-align: middle; white-space: nowrap; }
  tr:hover td { background: #FAF8F4; }
  .vtag { display: inline-block; padding: 1px 6px; font-size: 11px; font-weight: 700; background: var(--subtle); border: 1px solid var(--rule-strong); }
  .badge-new { display: inline-block; padding: 1px 5px; font-size: 10.5px; font-weight: 700; background: #EFF6FF; color: var(--brand); border: 1px solid #BFDBFE; margin-left: 4px; }
  .badge-ret { display: inline-block; padding: 1px 5px; font-size: 10.5px; font-weight: 700; background: #ECFDF5; color: var(--up); border: 1px solid #A7F3D0; margin-left: 4px; }
  .ev-pill { display: inline-block; padding: 1px 6px; font-size: 11px; font-weight: 600; background: var(--subtle); color: var(--ink); }
  .ev-pill.pv { background: #F1F5F9; color: #334155; }
  .ev-pill.act { background: #FEF3C7; color: #92400E; }

  .owner-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; background: var(--surface); border: 1px solid var(--rule-strong); border-left: 4px solid var(--brand); padding: 11px 14px; font-size: 12px; }
  .owner-bar code { background: var(--subtle); padding: 2px 6px; font-family: var(--mono); font-size: 11.5px; }
  .empty { color: var(--muted); font-size: 12px; padding: 12px 0; text-align: center; }
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand">
      <div class="brand-bar"></div>
      <h1>信号早报 · 实时访客雷达</h1>
      <span class="live-pill"><span class="dot"></span>第一方精准 UV · 15s 实时刷新</span>
    </div>
    <div class="controls">
      <div class="seg" id="rangeSeg">
        <button data-range="today" class="active">今日</button>
        <button data-range="7d">近 7 天</button>
        <button data-range="14d">近 14 天</button>
        <button data-range="30d">近 30 天</button>
      </div>
      <button class="btn" id="refreshBtn">立即刷新</button>
    </div>
  </div>

  <div class="meta-line">
    <span id="metaTime">正在加载实时数据…</span>
    <span id="metaBots">已自动过滤爬虫与自动化测试</span>
  </div>

  <div class="kpis">
    <div class="kpi hl">
      <div class="kpi-label">此刻活跃 (近 5 分钟)</div>
      <div class="kpi-val mono" id="kOnline">-</div>
      <div class="kpi-sub" id="kOnlineSub">近 30 分钟活跃 - 人</div>
    </div>
    <div class="kpi hl-brand">
      <div class="kpi-label">真实独立访客 (UV)</div>
      <div class="kpi-val mono" id="kUv">-</div>
      <div class="kpi-sub" id="kUvSub">新客 - · 回访 - · 指纹 -</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">页面浏览 (PV)</div>
      <div class="kpi-val mono" id="kPv">-</div>
      <div class="kpi-sub" id="kPvSub">人均浏览 - 页</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">深度阅读 / 互动率</div>
      <div class="kpi-val mono" id="kEng">-</div>
      <div class="kpi-sub" id="kEngSub">停留≥30s 或交互 - 人 · - 次交互</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">累计独立访客</div>
      <div class="kpi-val mono" id="kAll">-</div>
      <div class="kpi-sub" id="kAllSub">跨天回访老客 - · 邮件订阅 -</div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">分享与 GitHub 引流</span>
      <span class="panel-sub">各项独立去重 · 跳转与 Star 分开统计</span>
    </div>
    <div class="chips" id="conversions"></div>
    <div class="panel-sub" id="githubSnapshot"></div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title" id="chartTitle">今日分时独立访客 UV / 浏览 PV（北京时间 GMT+8）</span>
      <span class="panel-sub">深蓝柱：独立访客 UV · 浅灰线：页面浏览 PV</span>
    </div>
    <div class="chart-wrap" id="trendChart"><div class="empty">加载中…</div></div>
  </div>

  <div class="grid2">
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">流量来源 (Referers / UTM)</span>
        <span class="panel-sub">按去重 UV 排序</span>
      </div>
      <div class="bar-list" id="refList"><div class="empty">暂无数据</div></div>
    </div>
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">核心功能热度 & 热门标的</span>
        <span class="panel-sub">真实交互行为统计</span>
      </div>
      <div class="bar-list" id="featList"><div class="empty">暂无交互数据</div></div>
      <div class="chip-grid" id="targetChips"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">访客地区分布 (Country / City)</span>
        <span class="panel-sub">Cloudflare 边缘精准定位</span>
      </div>
      <div class="bar-list" id="geoList"><div class="empty">暂无数据</div></div>
    </div>
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">设备、系统与浏览器</span>
        <span class="panel-sub">一眼区分桌面/移动及浏览器</span>
      </div>
      <div id="devSummary"><div class="empty">暂无数据</div></div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">最新真实访客实时流水（近 40 条 · 自动排除爬虫与站长）</span>
      <span class="panel-sub">按北京时间倒序，秒级落库</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>时间 (GMT+8)</th>
            <th>访客 ID</th>
            <th>行为 / 目标</th>
            <th>来源</th>
            <th>地区</th>
            <th>设备 / 系统 / 浏览器</th>
          </tr>
        </thead>
        <tbody id="feedBody"><tr><td colspan="6" class="empty">加载中…</td></tr></tbody>
      </table>
    </div>
  </div>

  <div class="owner-bar">
    <div>
      <strong>站长永久免统计：</strong>在你自己的电脑与手机浏览器里打开一次
      <code id="ownerLink">${escHtml(siteBase)}/?owner=1</code>
      即可永久屏蔽本设备（可随时用 <code>?owner=0</code> 恢复）。
    </div>
    <button class="btn" id="copyOwnerBtn">复制免统计链接</button>
  </div>
</div>

<script>
(() => {
  const key = new URLSearchParams(location.search).get("key") || "";
  const EVENT_LABELS = {
    pv: "打开页面",
    engage: "深度停留 ≥30s",
    asset_open: "查看标的抽屉",
    asset_compare: "标的叠加对比",
    heatmap_open: "打开全市场热力图",
    search_ticker: "全球搜股",
    watchlist_add: "加入自选行情",
    ai_ask: "发起 AI 追问",
    podcast_play: "播放双人播客",
    article_click: "点击阅读原文",
    brief_share: "复制分享内容 / 下载",
    share_preview: "预览海报",
    outbound: "前往 GitHub",
    mcp_modal_open: "打开接入配置",
    mcp_copy: "复制接入配置",
    asset_compare_modal: "多标的对比",
    watch_updates: "查看关注更新",
    tool_use: "使用工具",
    subscribe_open: "打开邮件订阅",
  };
  const COUNTRY_MAP = {
    CN: "中国内地", HK: "中国香港", TW: "中国台湾", MO: "中国澳门",
    US: "美国", SG: "新加坡", JP: "日本", GB: "英国", DE: "德国",
    CA: "加拿大", AU: "澳大利亚", FR: "法国", KR: "韩国", NL: "荷兰",
  };
  let curRange = "today";
  async function showStarCount() {
    const el = document.getElementById("githubSnapshot");
    try {
      const response = await fetch("https://api.github.com/repos/ChengTang1205/signal-brief", { referrerPolicy: "no-referrer" });
      if (!response.ok) return;
      const repo = await response.json();
      const day = new Date(Date.now() + 28800000).toISOString().slice(0, 10);
      el.textContent = "GitHub 现有 " + repo.stargazers_count + " Stars · " + repo.forks_count + " Forks";
      const log = JSON.parse(localStorage.getItem("sb_star_history") || "{}");
      log[day] = repo.stargazers_count;
      const dates = Object.keys(log).sort().slice(-31);
      if (dates.length > 1) {
        const delta = log[day] - log[dates[0]];
        el.textContent += " · 自本机 " + dates[0] + " 记录以来净增 " + delta;
      }
      localStorage.setItem("sb_star_history", JSON.stringify(Object.fromEntries(dates.map(key => [key, log[key]]))));
    } catch { /* GitHub rate limits must not block the private dashboard. */ }
  }
  showStarCount();

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  function renderBars(el, items, getLabel, getVal, getSub, green = false) {
    if (!items || !items.length) {
      el.innerHTML = '<div class="empty">当前时间范围暂无真实数据</div>';
      return;
    }
    const maxV = Math.max(1, ...items.map(getVal));
    el.innerHTML = items.map((it) => {
      const v = getVal(it);
      const pct = Math.max(3, Math.round((v / maxV) * 100));
      return '<div class="bar-row">' +
        '<div class="bar-name" title="' + esc(getLabel(it)) + '">' + esc(getLabel(it)) + '</div>' +
        '<div class="bar-num mono">' + esc(getSub(it)) + '</div>' +
        '<div class="bar-track"><div class="bar-fill ' + (green ? 'green' : '') + '" style="width:' + pct + '%"></div></div>' +
      '</div>';
    }).join("");
  }

  function renderTrend(trend, range) {
    const box = document.getElementById("trendChart");
    if (!trend || !trend.length) {
      box.innerHTML = '<div class="empty">暂无趋势数据</div>';
      return;
    }
    const W = 1100, H = 180, padL = 34, padR = 14, padT = 16, padB = 28;
    const innerW = W - padL - padR;
    const innerH = H - padT - padB;
    const maxY = Math.max(2, ...trend.map((d) => Math.max(d.pv || 0, d.uv || 0)));
    const step = innerW / trend.length;
    const barW = Math.max(6, Math.min(28, step * 0.56));

    let grid = "";
    for (let i = 0; i <= 3; i++) {
      const val = Math.round((maxY * i) / 3);
      const y = padT + innerH - (innerH * i) / 3;
      grid += '<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="#ECE9E2" stroke-width="1" />';
      grid += '<text x="' + (padL - 6) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end" font-size="10" fill="#767C87" font-family="ui-monospace,monospace">' + val + '</text>';
    }

    const pvPts = [];
    let bars = "";
    let labels = "";
    const labelEvery = trend.length > 20 ? 3 : trend.length > 12 ? 2 : 1;

    trend.forEach((d, idx) => {
      const cx = padL + idx * step + step / 2;
      const uvH = ((d.uv || 0) / maxY) * innerH;
      const pvY = padT + innerH - ((d.pv || 0) / maxY) * innerH;
      if (!d.future) pvPts.push(cx.toFixed(1) + "," + pvY.toFixed(1));
      bars += '<rect x="' + (cx - barW / 2).toFixed(1) + '" y="' + (padT + innerH - uvH).toFixed(1) + '" width="' + barW.toFixed(1) + '" height="' + Math.max(0, uvH).toFixed(1) + '" fill="' + (d.future ? '#E5E7EB' : '#0F4C81') + '" opacity="' + (d.future ? '0.4' : '0.88') + '"><title>' + esc(d.label + ' | UV: ' + d.uv + ' | PV: ' + d.pv) + '</title></rect>';
      if (idx % labelEvery === 0 || idx === trend.length - 1) {
        labels += '<text x="' + cx.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="10" fill="#767C87" font-family="ui-monospace,monospace">' + esc(d.label) + '</text>';
      }
    });

    const poly = pvPts.length > 1
      ? '<polyline fill="none" stroke="#94A3B8" stroke-width="2" points="' + pvPts.join(" ") + '" />'
      : "";

    box.innerHTML = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none">' + grid + bars + poly + labels + '</svg>';
    document.getElementById("chartTitle").textContent =
      range === "today" ? "今日分时独立访客 UV / 浏览 PV（北京时间 GMT+8）" : "近 " + trend.length + " 天每日独立访客 UV / 浏览 PV（北京时间 GMT+8）";
  }

  async function loadData() {
    try {
      const resp = await fetch("/stats/data?range=" + encodeURIComponent(curRange), {
        headers: { Authorization: "Bearer " + key },
        cache: "no-store",
      });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const d = await resp.json();
      if (!d.ok) throw new Error(d.error || "API error");

      document.getElementById("metaTime").textContent =
        "统计范围：" + d.start_day_cst + " 至 " + d.today_cst + " (GMT+8) · 最后刷新 " + d.now_cst;
      document.getElementById("metaBots").textContent =
        "已自动过滤 " + d.summary.bots_filtered + " 次爬虫 / 自动化测试请求";

      document.getElementById("kOnline").textContent = d.realtime.online_5m_uv;
      document.getElementById("kOnlineSub").textContent = "近 30 分钟活跃 " + d.realtime.online_30m_uv + " 人";

      const metrics = [
        ["分享带来", d.summary.share_uv], ["主动使用工具", d.summary.tool_uv],
        ["前往 GitHub", d.summary.github_uv], ["打开自建模板", d.summary.template_uv],
      ];
      document.getElementById("conversions").innerHTML = metrics.map(([label, count]) =>
        '<span class="chip">' + label + ' <strong>' + Number(count) + '</strong> 人</span>').join("");
      document.getElementById("kUv").textContent = d.summary.uv;
      document.getElementById("kUvSub").textContent =
        "新客 " + d.summary.new_uv + " · 回访 " + d.summary.returning_uv + " · 独立网络指纹 " + d.summary.ip_ua_uv;

      document.getElementById("kPv").textContent = d.summary.pv;
      document.getElementById("kPvSub").textContent = "人均浏览 " + d.summary.pv_per_uv + " 页";

      document.getElementById("kEng").textContent = d.summary.engage_rate + "%";
      document.getElementById("kEngSub").textContent =
        "深度阅读/互动 " + d.summary.engaged_uv + " 人 · " + d.summary.actions + " 次功能点击";

      document.getElementById("kAll").textContent = d.summary.all_time_uv;
      document.getElementById("kAllSub").textContent =
        "跨天回访老客 " + d.summary.loyal_uv + " · 邮件订阅 " + d.realtime.active_subscribers;

      renderTrend(d.trend, d.range);

      renderBars(
        document.getElementById("refList"),
        d.referrers,
        (r) => r.source,
        (r) => Number(r.uv || 0),
        (r) => r.uv + " UV / " + r.pv + " PV"
      );

      renderBars(
        document.getElementById("featList"),
        d.features,
        (r) => EVENT_LABELS[r.name] || r.name,
        (r) => Number(r.cnt || 0),
        (r) => r.cnt + " 次 · " + r.uv + " 人",
        true
      );

      const chipsEl = document.getElementById("targetChips");
      chipsEl.innerHTML = (d.top_targets || []).length
        ? d.top_targets.map((t) => '<span class="chip"><strong>' + esc(t.target) + '</strong> ' + esc(EVENT_LABELS[t.event_type] || t.event_type) + ' · ' + t.cnt + '</span>').join("")
        : "";

      renderBars(
        document.getElementById("geoList"),
        d.geo,
        (g) => (COUNTRY_MAP[g.country] || g.country) + (g.city ? " · " + g.city : ""),
        (g) => Number(g.uv || 0),
        (g) => g.uv + " UV"
      );

      const devEl = document.getElementById("devSummary");
      const fmtChips = (title, arr) =>
        '<div style="margin-bottom:10px;"><div style="font-size:11.5px;font-weight:700;color:#767C87;margin-bottom:4px;">' + title + '</div>' +
        '<div class="chip-grid" style="margin-top:0;">' +
        ((arr && arr.length) ? arr.map((x) => '<span class="chip"><strong>' + esc(x.name || "未知") + '</strong> ' + x.uv + ' UV</span>').join("") : '<span class="chip">暂无</span>') +
        '</div></div>';
      devEl.innerHTML =
        fmtChips("终端类型", d.devices.device) +
        fmtChips("操作系统", d.devices.os) +
        fmtChips("浏览器", d.devices.browser);

      const tbody = document.getElementById("feedBody");
      if (!d.recent_feed || !d.recent_feed.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty">还没有真实访客记录（部署后第一位陌生访客进入会秒级出现在这里）</td></tr>';
      } else {
        tbody.innerHTML = d.recent_feed.map((f) => {
          const evLabel = EVENT_LABELS[f.event] || f.event;
          const evCls = f.event === "pv" ? "pv" : f.event === "engage" ? "" : "act";
          const targetTxt = f.target ? ' · <strong>' + esc(f.target) + '</strong>' : (f.path && f.path !== "/" ? ' · <span>' + esc(f.path) + '</span>' : "");
          const geoTxt = (COUNTRY_MAP[f.country] || f.country || "未知") + (f.city ? " · " + f.city : "");
          const retBadge = f.returning ? '<span class="badge-ret">回访</span>' : '<span class="badge-new">新客</span>';
          return '<tr>' +
            '<td class="mono">' + esc(f.day.slice(5) + " " + f.time) + '</td>' +
            '<td><span class="vtag mono">#' + esc(f.vtag || "ANON") + '</span>' + retBadge + '</td>' +
            '<td><span class="ev-pill ' + evCls + '">' + esc(evLabel) + '</span>' + targetTxt + '</td>' +
            '<td>' + esc(f.ref) + '</td>' +
            '<td>' + esc(geoTxt) + '</td>' +
            '<td>' + esc([f.device, f.os, f.browser].filter(Boolean).join(" · ")) + '</td>' +
          '</tr>';
        }).join("");
      }
    } catch (e) {
      document.getElementById("metaTime").textContent = "加载失败：" + String(e);
    }
  }

  document.getElementById("rangeSeg").addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-range]");
    if (!btn) return;
    curRange = btn.dataset.range;
    document.querySelectorAll("#rangeSeg button").forEach((b) => b.classList.toggle("active", b === btn));
    loadData();
  });

  document.getElementById("refreshBtn").addEventListener("click", loadData);
  document.getElementById("copyOwnerBtn").addEventListener("click", async () => {
    const txt = document.getElementById("ownerLink").textContent.trim();
    try {
      await navigator.clipboard.writeText(txt);
      const btn = document.getElementById("copyOwnerBtn");
      btn.textContent = "已复制";
      setTimeout(() => { btn.textContent = "复制免统计链接"; }, 1800);
    } catch {}
  });

  loadData();
  setInterval(loadData, 15000);
})();
</script>
</body>
</html>`;

  return new Response(html, { status: 200, headers });
}

export async function pruneOldAnalytics(env, retentionDays = 90) {
  const cutoffMs = Date.now() - retentionDays * 86400 * 1000;
  try {
    const res = await env.DB.prepare("DELETE FROM site_events WHERE ts < ?").bind(cutoffMs).run();
    console.log(JSON.stringify({ event: "analytics_pruned", deleted: res?.meta?.changes || 0 }));
  } catch (err) {
    console.log(JSON.stringify({ event: "analytics_prune_err", err: String(err) }));
  }
}
