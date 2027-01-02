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
  "star_view",
  "star_dismiss",
]);

// The newsletter endpoint owns the email address. Analytics receives only
// these outcomes, never an address, a subscriber identifier or an error.
const SUBSCRIPTION_TARGETS = new Set(["jump", "submit", "subscribed", "updated", "resubscribed", "failed"]);

// Only links asking for a Star belong here. Names are also the public
// pulse.js context contract. Keep old explicit invitations in historical data.
const STAR_LABELS = {
  github_header_star: "顶部 Star",
  github_after_use: "使用后提示（旧版）",
  github_after_use_sources: "多源对读后",
  github_after_use_save: "收藏后",
  github_after_use_compare: "行情对比后",
  github_lab_star: "去重案例",
  github_tour_end: "英文导览",
  github_builder_star: "自建早报",
  github_play_star: "自定义标题分组",
  github_open_star: "开源介绍",
  github_guide_star: "教程",
  github_mcp_star: "MCP 接入",
};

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

export function getCstParts(ms) {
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
  if (!VALID_EVENTS.has(eventType) ||
      (eventType === "subscribe_open" && body.t && !SUBSCRIPTION_TARGETS.has(body.t)) ||
      (eventType.startsWith("star_") && (typeof body.t !== "string" || !Object.hasOwn(STAR_LABELS, body.t)))) {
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
  const target = eventType === "search_ticker" ? "" : sanitizeText(body.t, 80);
  const pathRaw = sanitizeText(body.p || "/", 120).split(/[?#]/, 1)[0];
  const path = pathRaw.startsWith("/") ? pathRaw : "/";
  const refHost = normalizeRefHost(body.r, allowedOrigins);
  const utmSource = sanitizeId(body.u, 40).toLowerCase();
  const country = sanitizeText(cf.country || "", 8).toUpperCase();
  const city = sanitizeText(cf.city || "", 48);
  const { os, device, browser } = parseUA(ua);

  const event = {
    ts: nowMs, day_cst: cst.day, hour_cst: cst.hour, event_type: eventType, target, path,
    visitor_hash: visitorHash, client_id: clientId, session_id: sessionId, ref_host: refHost,
    utm_source: utmSource, country, city, device, os, browser, is_bot: isBot,
  };
  try {
    if (env.RADAR) {
      const reply = await radar(env).fetch("https://radar.internal/event", {
        method: "POST", body: JSON.stringify(event),
      });
      if (!reply.ok) throw new Error("Analytics unavailable");
    } else {
      const statements = eventStatements(env.DB, event);
      if (env.DB.batch) await env.DB.batch(statements);
      else for (const stmt of statements) await stmt.run();
    }
  } catch {
    console.warn("pulse_storage_unavailable");
    return new Response(null, { status: 503, headers: { ...cors, "Retry-After": "60" } });
  }

  return new Response(null, { status: 204, headers: {
    ...cors, "Cache-Control": "no-store",
    "Access-Control-Expose-Headers": "X-SB-Star", "X-SB-Star": "1",
  } });
}

function radar(env) {
  return env.RADAR.get(env.RADAR.idFromName("analytics-v1"));
}

// Only normalized fields cross the private binding. Replay uses the original
// clock, fingerprint and campaign fields, never the IP, UA or admin token.
export const eventFields = [
  "ts", "day_cst", "hour_cst", "event_type", "target", "path", "visitor_hash", "client_id",
  "session_id", "ref_host", "utm_source", "country", "city", "device", "os", "browser", "is_bot",
];

export function eventStatements(db, e) {
  const statements = [];
  const known = !e.is_bot && e.client_id;
  if (known && e.event_type === "pv") {
    statements.push(db.prepare(`INSERT INTO site_visitors
      (client_id, first_day_cst, last_day_cst, last_ts, last_country, last_city, last_os, last_browser, first_ref)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(client_id) DO UPDATE SET
        visit_days = visit_days + (excluded.last_day_cst > last_day_cst),
        last_day_cst = max(last_day_cst, excluded.last_day_cst),
        last_ts = max(last_ts, excluded.last_ts), pv_count = pv_count + 1,
        last_country = coalesce(nullif(excluded.last_country,''),last_country),
        last_city = coalesce(nullif(excluded.last_city,''),last_city),
        last_os = excluded.last_os, last_browser = excluded.last_browser`)
      .bind(e.client_id, e.day_cst, e.day_cst, e.ts, e.country, e.city, e.os, e.browser, e.ref_host || e.utm_source));
  } else if (known) {
    statements.push(db.prepare("UPDATE site_visitors SET last_ts = max(last_ts, ?) WHERE client_id = ?")
      .bind(e.ts, e.client_id));
  }
  statements.push(db.prepare(`INSERT INTO site_events (${eventFields.join(",")},is_returning)
    VALUES (${eventFields.map(() => "?").join(",")},
      EXISTS(SELECT 1 FROM site_visitors WHERE client_id = ? AND first_day_cst < ?))`)
    .bind(...eventFields.map(k => e[k]), known || null, e.day_cst));
  return statements;
}

export function quotaError(err) {
  return /daily.*(?:limit|quota)|exceeded.*row|free tier/i.test(String(err));
}

// Older deployments used the 'e' compatibility field from pulse.js. Recover
// known targets at query time without rewriting historical telemetry.
const VISITOR = "COALESCE(NULLIF(client_id, ''), visitor_hash)";
// D1 counts probes of transient IN lists as reads. Expand these short lists
// of compile-time literals into comparisons. None of these values are user input.
function anyOf(column, ...values) {
  return "(" + values.map(value => column + " = '" + value + "'").join(" OR ") + ")";
}
function noneOf(column, ...values) {
  return "(" + values.map(value => column + " != '" + value + "'").join(" AND ") + ")";
}
// The original welcome click keeps its name and historical metric. A sheet
// open has no corresponding visibility beacon and is never a matched open.
const COVERAGE = {
  welcome: { view: "coverage_view_welcome", open: "welcome_sources", label: "欢迎卡" },
  card: { view: "coverage_view_card", open: "coverage_open_card", label: "新闻卡片" },
  archive: { view: "coverage_view_archive", open: "coverage_open_archive", label: "归档页" },
};
const coverageViews = Object.values(COVERAGE).map(p => p.view);
const coverageOpens = Object.values(COVERAGE).map(p => p.open);
const coveragePlacement = new Map(Object.entries(COVERAGE).flatMap(([key, p]) => [[p.view, key], [p.open, key]]));
const storyActions = ["story_follow_entry", "story_follow", "story_unfollow", "story_save_failed"];
const updateViews = ["followup_view", "followup_tracked_view", "followup_read_view"];
const updateOpens = ["followup_open", "followup_tracked_open", "followup_read_open"];
const pageSource = `CASE
      WHEN ${anyOf("utm_source", "github_readme_demo_zh", "github_readme_demo_en")} THEN 'utm:github_readme'
      WHEN ${noneOf("utm_source", "", "tools", "tools_compare", "compare_news", "brief")} AND utm_source NOT GLOB 'internal_*'
        THEN 'utm:' || utm_source
      WHEN ref_host != '' THEN ref_host
    END`;
const activitySql = (dayFilter, extra = "", limit = "", byId = false) => `activity AS (
  SELECT id, ts, day_cst, ${VISITOR} AS visitor, session_id, visitor_hash, path, target, utm_source,
    CASE
      WHEN ${anyOf("event_type", "tool_use", "engage")} AND target = 'dedup_play_preview' THEN 'play_preview'
      WHEN ${anyOf("event_type", "tool_use", "engage")} AND ${anyOf("target", ...coverageViews)} THEN 'coverage_impression'
      WHEN event_type = 'engage' AND ${anyOf("target", "bilingual_filter", "related_open", ...coverageOpens,
        "coverage_open_sheet", "comparison_original", "daily_rss_copy")} THEN 'tool_use'
      WHEN event_type = 'article_click' AND target GLOB 'github_*' THEN 'outbound'
      WHEN ${anyOf("event_type", "watch_updates", "engage")} AND ${anyOf("target", ...updateViews)} THEN 'followup_impression'
      WHEN event_type = 'engage' AND ${anyOf("target", ...updateOpens, "followup_source", "personal_open", ...storyActions)} THEN 'watch_updates'
      WHEN event_type = 'brief_share' AND ${anyOf("target", "claude", "cursor", "stdio", "skill", "url")} THEN 'mcp_copy'
      WHEN event_type = 'engage' AND (
        ${anyOf("target", "compound", "dca", "dca_history", "stock_compare", "sync_export", "calendar_ics",
          "daily_rss", "podcast_rss", "apple_podcast")}
        OR target GLOB 'builder_*' OR target GLOB 'dedup_*' OR target GLOB 'tour_*'
        OR target GLOB 'compare_*' OR target GLOB 'pwa_*'
      ) AND target != 'compare_png' THEN 'tool_use'
      WHEN event_type = 'engage' AND ${anyOf("target", "daily_poster", "compare_png", "card")} THEN 'share_preview'
      ELSE event_type
    END AS kind,
    ${pageSource} AS source${extra}
  FROM site_events${byId ? " NOT INDEXED" : ""} WHERE ${dayFilter} AND is_bot = 0${limit}
)`;
// These are independent visitor counts, not funnel stages. Only constant SQL
// fragments live here. Never interpolate query parameters or beacon values.
const PASSIVE = ["pv", "star_view", "star_dismiss", "followup_impression", "play_preview", "coverage_impression"];
const ACTIVE = noneOf("kind", "engage", ...PASSIVE);
const STAR_TARGET = anyOf("target", ...Object.keys(STAR_LABELS));
const UV_RULES = {
  engaged_uv: noneOf("kind", ...PASSIVE),
  github_uv: "kind = 'outbound' AND target GLOB 'github_*'",
  star_uv: "kind = 'outbound' AND " + STAR_TARGET,
  star_seen_uv: "kind = 'star_view'",
  star_dismiss_uv: "kind = 'star_dismiss'",
  code_uv: `kind = 'outbound' AND (
    ${anyOf("target", "github_source", "github_en_hub", "github_compare", "github_tools")}
    OR target GLOB 'github_*_engine' OR target GLOB 'github_*_code' OR target GLOB 'github_*_source')`,
  tests_uv: "kind = 'outbound' AND (target = 'github_tests' OR target GLOB 'github_*_tests')",
  template_uv: "kind = 'outbound' AND target = 'github_template'",
  tool_uv: `${anyOf("kind", "asset_compare", "asset_compare_modal", "heatmap_open")} OR
    (kind = 'tool_use' AND (${anyOf("target", "stock_compare", "compound", "dca", "dca_history")} OR target GLOB 'compare_*'))`,
  share_uv: "kind = 'pv' AND source IS NOT NULL AND (utm_source = 'daily_poster' OR utm_source GLOB '*_share')",
  share_action_uv: "kind = 'brief_share'",
  builder_uv: "kind = 'tool_use' AND target GLOB 'builder_preset_*'",
  download_uv: "kind = 'tool_use' AND target = 'builder_download'",
  lab_uv: "kind = 'tool_use' AND (target GLOB 'dedup_*' OR target GLOB 'tour_*')",
  calendar_uv: "kind = 'tool_use' AND target = 'calendar_ics'",
  reminder_uv: "kind = 'pv' AND utm_source = 'calendar_reminder'",
  install_prompt_uv: `kind = 'tool_use' AND ${anyOf("target", "pwa_install_prompt", "pwa_install_tip")}`,
  // One distinct visitor even when the same person runs both sample and own titles.
  play_run_uv: `kind = 'tool_use' AND ${anyOf("target", "dedup_play_run", "dedup_play_custom")}`,
  bilingual_filter_uv: "kind = 'tool_use' AND target = 'bilingual_filter'",
  related_open_uv: "kind = 'tool_use' AND target = 'related_open'",
  installed_uv: "kind = 'tool_use' AND target = 'pwa_installed'",
};
// Keep these in the existing bounded fetch / full-window aggregate, including
// buffered events. A separate bit mask avoids JS truncation beyond 32 bits.
const DETAIL_RULES = {
  subscribe_jump_uv: "kind = 'subscribe_open' AND target = 'jump'",
  subscribe_new_uv: "kind = 'subscribe_open' AND target = 'subscribed'",
  subscribe_updated_uv: "kind = 'subscribe_open' AND target = 'updated'",
  subscribe_resub_uv: "kind = 'subscribe_open' AND target = 'resubscribed'",
  subscribe_failed_uv: "kind = 'subscribe_open' AND target = 'failed'",
  subscribe_legacy_uv: "kind = 'subscribe_open' AND target = 'submit'",
  play_uv: "kind = 'pv' AND (rtrim(path,'/') GLOB '*/lab/play' OR path GLOB '*/lab/play/index.html')",
  play_example_uv: "kind = 'tool_use' AND target = 'dedup_play_run'",
  play_input_uv: "kind = 'tool_use' AND target = 'dedup_play_input'",
  play_custom_uv: "kind = 'tool_use' AND target = 'dedup_play_custom'",
  play_export_uv: "kind = 'tool_use' AND target = 'dedup_play_export'",
  play_text_uv: "kind = 'tool_use' AND target = 'dedup_play_text'",
  play_zip_uv: "kind = 'tool_use' AND target = 'dedup_play_zip'",
  play_command_uv: "kind = 'tool_use' AND target = 'dedup_play_copy_command'",
  play_docs_uv: "kind = 'outbound' AND target = 'github_play_package'",
  play_feedback_uv: "kind = 'outbound' AND target = 'github_play_feedback'",
  play_invalid_count_uv: "kind = 'tool_use' AND target = 'dedup_play_invalid_count'",
  play_invalid_length_uv: "kind = 'tool_use' AND target = 'dedup_play_invalid_length'",
  play_invalid_size_uv: "kind = 'tool_use' AND target = 'dedup_play_invalid_size'",
  personal_open_uv: "kind = 'watch_updates' AND target = 'personal_open'",
  followup_view_uv: "kind = 'followup_impression'",
  followup_open_uv: `kind = 'watch_updates' AND ${anyOf("target", ...updateOpens)}`,
  followup_source_uv: "(kind = 'watch_updates' AND target = 'followup_source') OR (kind = 'article_click' AND target GLOB 'followup_source:*')",
  daily_rss_uv: "kind = 'tool_use' AND target = 'daily_rss'",
  podcast_rss_uv: "kind = 'tool_use' AND target = 'podcast_rss'",
  apple_podcast_uv: "kind = 'tool_use' AND target = 'apple_podcast'",
  compare_open_uv: "kind = 'tool_use' AND target = 'welcome_sources'",
  compare_original_uv: "kind = 'tool_use' AND target = 'comparison_original'",
  readme_demo_uv: `kind = 'pv' AND ${anyOf("utm_source", "github_readme_demo_zh", "github_readme_demo_en")} AND (rtrim(path,'/') GLOB '*/lab/play' OR path GLOB '*/lab/play/index.html')`,
  play_preview_uv: "kind = 'play_preview'",
  rss_arrival_uv: "kind = 'pv' AND utm_source = 'daily_comparison_rss'",
};
// Use only the already recorded pathname. Exclude the index, date and RSS pages.
const STORY_PATH = "path GLOB '*/stories/????-??-??/?*'";
const GROWTH_RULES = {
  tracked_view_uv: "kind = 'followup_impression' AND target = 'followup_tracked_view'",
  tracked_open_uv: "kind = 'watch_updates' AND target = 'followup_tracked_open'",
  read_view_uv: "kind = 'followup_impression' AND target = 'followup_read_view'",
  read_open_uv: "kind = 'watch_updates' AND target = 'followup_read_open'",
  article_uv: "kind = 'article_click'",
  coverage_view_uv: "kind = 'coverage_impression'",
  coverage_open_uv: `kind = 'tool_use' AND ${anyOf("target", ...coverageOpens, "coverage_open_sheet")}`,
  coverage_open_sheet_uv: "kind = 'tool_use' AND target = 'coverage_open_sheet'",
  story_follow_entry_uv: "kind = 'watch_updates' AND target = 'story_follow_entry'",
  story_follow_uv: "kind = 'watch_updates' AND target = 'story_follow'",
  story_unfollow_uv: "kind = 'watch_updates' AND target = 'story_unfollow'",
  daily_rss_copy_uv: "kind = 'tool_use' AND target = 'daily_rss_copy'",
  play_real_uv: "kind = 'tool_use' AND target = 'dedup_play_real'",
  builder_preview_uv: "kind = 'tool_use' AND target = 'builder_preview'",
  story_page_uv: `kind = 'pv' AND ${STORY_PATH}`,
  story_article_uv: `kind = 'article_click' AND ${STORY_PATH}`,
  story_page_follow_uv: `kind = 'watch_updates' AND target = 'story_follow' AND ${STORY_PATH}`,
  story_save_failed_uv: "kind = 'watch_updates' AND target = 'story_save_failed'",
};
const allRules = { ...UV_RULES, ...DETAIL_RULES, ...GROWTH_RULES };
const uvColumns = Object.entries(allRules)
  .map(([name, rule]) => `COUNT(DISTINCT CASE WHEN ${rule} THEN visitor END) AS ${name}`).join(", ");

// Each audience member belongs to one channel in the selected window. A
// bookmark or an internal hop must not replace a known source. Attribute only
// actions after the first attributable page view, using event ID to break ties.
// Carry the selected PV down its visitor partition. Joining back to the
// expression-based visitor key would re-scan the full window for each PV.
const channelSql = activity => `WITH ${activity},
  entrances AS (
    SELECT *,
      FIRST_VALUE(kind) OVER entry AS entry_kind,
      FIRST_VALUE(source) OVER entry AS entry_source,
      FIRST_VALUE(ts) OVER entry AS entry_ts,
      FIRST_VALUE(id) OVER entry AS entry_id
    FROM activity
    WINDOW entry AS (
      PARTITION BY visitor ORDER BY kind != 'pv', source IS NULL, ts, id
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
  ),
  visitors AS (
    SELECT visitor, entry_source AS source,
      SUM(kind = 'pv') AS pv,
      MAX(${ACTIVE}) AS acted,
      MAX(${GROWTH_RULES.article_uv}) AS article,
      MAX(${GROWTH_RULES.coverage_open_uv}) AS comparison,
      MAX(${GROWTH_RULES.story_follow_uv}) AS followed,
      MAX(${GROWTH_RULES.tracked_open_uv}) AS reopened,
      MAX(${UV_RULES.github_uv}) AS github,
      MAX(${UV_RULES.star_uv}) AS star,
      MAX(${UV_RULES.template_uv}) AS template,
      MAX(${UV_RULES.download_uv}) AS downloaded,
      COUNT(DISTINCT CASE WHEN kind = 'pv' THEN day_cst END) AS visit_days
    FROM entrances WHERE entry_kind = 'pv' AND (ts, id) >= (entry_ts, entry_id)
    GROUP BY visitor, entry_source
  )
  SELECT COALESCE(source, '直接访问 / 未知') AS channel, COUNT(*) AS uv,
    SUM(pv) AS pv, SUM(acted) AS action_uv, SUM(github) AS github_uv, SUM(star) AS star_uv,
    SUM(template) AS template_uv, SUM(downloaded) AS download_uv,
    SUM(article) AS article_uv, SUM(comparison) AS coverage_open_uv,
    SUM(followed) AS story_follow_uv, SUM(reopened) AS tracked_open_uv,
    SUM(visit_days >= 2) AS repeat_uv
  FROM visitors GROUP BY source ORDER BY uv DESC, pv DESC, channel LIMIT 20`;

// The tab's anonymous session ID may survive another external arrival. Start
// a new attribution window at each tagged/referring PV and carry its source
// through internal navigation. A prior click or a view elsewhere cannot
// improve this placement's click-through rate.
const arrivalsSql = activity => `${activity},
  arrivals AS (
    SELECT *, SUM(kind = 'pv' AND source IS NOT NULL) OVER (
      PARTITION BY visitor, session_id ORDER BY ts, id
    ) AS arrival
    FROM activity
  )`;
const visitsSql = activity => `${arrivalsSql(activity)},
  attributed AS (
    SELECT *, MAX(kind = 'star_view') OVER (
      PARTITION BY visitor, session_id, arrival, target ORDER BY ts, id
    ) AS seen
    FROM arrivals
  )`;

const sessionSql = activity => `WITH ${visitsSql(activity)},
  visits AS (
    SELECT visitor, MAX(CASE WHEN kind = 'pv' THEN source END) AS channel,
      MAX(${UV_RULES.lab_uv}) AS lab,
      MAX(${DETAIL_RULES.play_uv}) AS arrived,
      MAX(${DETAIL_RULES.play_preview_uv}) AS preview,
      MAX(${DETAIL_RULES.play_export_uv}) AS exported,
      MAX(${UV_RULES.play_run_uv}) AS ran,
      MAX(${DETAIL_RULES.play_example_uv}) AS example,
      MAX(${DETAIL_RULES.play_custom_uv}) AS custom,
      MAX(${UV_RULES.star_seen_uv}) AS exposed,
      MAX(seen AND ${UV_RULES.star_uv}) AS clicked,
      MAX(${UV_RULES.github_uv}) AS github,
      MAX(${UV_RULES.template_uv}) AS template
    FROM attributed WHERE session_id != ''
    GROUP BY visitor, session_id, arrival HAVING MAX(kind = 'pv')
  )
  SELECT COALESCE(channel, '直接访问 / 未知') AS channel, COUNT(*) AS visits,
    COUNT(DISTINCT visitor) AS uv,
    COUNT(DISTINCT CASE WHEN lab THEN visitor END) AS lab_uv,
    COUNT(DISTINCT CASE WHEN arrived THEN visitor END) AS play_uv,
    COUNT(DISTINCT CASE WHEN preview THEN visitor END) AS play_preview_uv,
    COUNT(DISTINCT CASE WHEN exported THEN visitor END) AS play_export_uv,
    COUNT(DISTINCT CASE WHEN ran THEN visitor END) AS play_run_uv,
    COUNT(DISTINCT CASE WHEN example THEN visitor END) AS play_example_uv,
    COUNT(DISTINCT CASE WHEN custom THEN visitor END) AS play_custom_uv,
    COUNT(DISTINCT CASE WHEN exposed THEN visitor END) AS star_seen_uv,
    COUNT(DISTINCT CASE WHEN clicked THEN visitor END) AS seen_click_uv,
    COUNT(DISTINCT CASE WHEN github THEN visitor END) AS github_uv,
    COUNT(DISTINCT CASE WHEN template THEN visitor END) AS template_uv
  FROM visits GROUP BY channel ORDER BY uv DESC, visits DESC, channel LIMIT 30`;

// Project both the named placement and an aggregate row. Count a reader
// who used several invitations just once in the all-placements click rate.
// Reuse the existing Star scan for comparison placements. Limit the extra
// window sort to relevant events, after the arrival has been assigned.
const placementSql = activity => `WITH ${arrivalsSql(activity)},
  invitations AS (
    SELECT visitor, session_id, arrival, ts, id,
      ${anyOf("kind", "coverage_impression", "tool_use")} AS coverage,
      CASE ${Object.entries(COVERAGE).map(([key, p]) =>
        `WHEN ${anyOf("target", p.view, p.open)} THEN '${key}'`).join(" ")} ELSE target END AS placement,
      ${anyOf("kind", "star_view", "coverage_impression")} AS shown,
      ${anyOf("kind", "outbound", "tool_use")} AS opened,
      kind = 'star_dismiss' AS dismissed
    FROM arrivals WHERE (${STAR_TARGET} AND ${anyOf("kind", "star_view", "star_dismiss", "outbound")})
      OR kind = 'coverage_impression' OR (kind = 'tool_use' AND ${anyOf("target", ...coverageOpens)})
  ),
  attributed AS (
    SELECT visitor, session_id, coverage, placement, shown, opened, dismissed,
      MAX(shown) OVER (PARTITION BY visitor, session_id, arrival, placement ORDER BY ts, id) AS seen
    FROM invitations
  )
  SELECT coverage, placement AS target,
    COUNT(DISTINCT CASE WHEN shown THEN visitor END) AS seen_uv,
    COUNT(DISTINCT CASE WHEN coverage AND shown AND session_id != '' THEN visitor END) AS eligible_uv,
    COUNT(DISTINCT CASE WHEN dismissed THEN visitor END) AS dismiss_uv,
    COUNT(DISTINCT CASE WHEN opened THEN visitor END) AS click_uv,
    COUNT(DISTINCT CASE WHEN seen AND opened AND session_id != '' THEN visitor END) AS seen_click_uv
  FROM (
    SELECT * FROM attributed
    UNION ALL SELECT visitor, session_id, coverage, NULL, shown, opened, dismissed, seen FROM attributed
  )
  GROUP BY coverage, placement ORDER BY seen_uv DESC, click_uv DESC, target`;

// For a small reporting window, fetch normalized events once instead of
// scanning site_events separately for each chart. The extra row is a sentinel:
// larger windows still use the full SQL aggregates below, never a sample.
const WINDOW_LIMIT = 1500;
const ruleNames = Object.keys(UV_RULES);
const flag = Object.fromEntries(ruleNames.map((name, i) => [name, 2 ** i]));
const detailNames = Object.keys(DETAIL_RULES);
const growthNames = Object.keys(GROWTH_RULES);
const channelGrowth = ["article_uv", "coverage_open_uv", "story_follow_uv", "tracked_open_uv"]
  .map(name => [name, 2 ** growthNames.indexOf(name)]);
const visitDetails = ["play_uv", "play_preview_uv", "play_example_uv", "play_custom_uv", "play_export_uv"].map(name =>
  [name, 2 ** detailNames.indexOf(name)]);
if ([ruleNames, detailNames, growthNames].some(names => names.length > 31)) throw new Error("Split analytics bit mask before adding metrics");
export const windowLimit = WINDOW_LIMIT;
export const engagedFlag = flag.engaged_uv;
const windowSql = (filter, byId = false) => `WITH ${activitySql(
  filter, ", hour_cst, ref_host, country, city, device, os, browser", " LIMIT " + (WINDOW_LIMIT + 1), byId
)}
  SELECT *, (${ACTIVE}) AS acted,
    ${ruleNames.map(name => `((${UV_RULES[name]}) * ${flag[name]})`).join(" | ")} AS flags,
    ${detailNames.map((name, i) => `((${DETAIL_RULES[name]}) * ${2 ** i})`).join(" | ")} AS detail_flags,
    ${growthNames.map((name, i) => `((${GROWTH_RULES[name]}) * ${2 ** i})`).join(" | ")} AS growth_flags
  FROM activity`;

async function boundedRows(stmt) {
  const { results } = await stmt.all();
  return results.length > WINDOW_LIMIT ? null : results;
}

// Use the day index for a cold start and the integer primary key for deltas.
// The upper watermark keeps concurrent appends out until the next refresh.
export async function readWindow(db, startDay, afterId, throughId) {
  if (afterId > 0) {
    return boundedRows(db.prepare(windowSql("id > ? AND id <= ? AND day_cst = ?", true))
      .bind(afterId, throughId, startDay));
  }
  return boundedRows(db.prepare(windowSql("day_cst = ? AND id <= ?")).bind(startDay, throughId));
}

export function aggregateWindow(results, startDay, hourly, dailyTrend) {
  const ordered = results.toSorted((a, b) => a.ts - b.ts || a.id - b.id);
  const summary = { pv: 0, actions: 0 };
  const first = new Map(), tabs = new Map(), visits = [];
  const channels = new Map(), sessions = new Map(), placements = new Map();
  const github = new Map(), shares = new Map(), trend = new Map(), refs = new Map();
  const geo = new Map(), device = new Map(), os = new Map(), browser = new Map();
  const features = new Map(), targets = new Map(), paths = new Map();

  function group(map, key, initial) {
    if (!map.has(key)) map.set(key, initial);
    return map.get(key);
  }
  function distinct(row, key, visitor) {
    (row[key] ??= new Set()).add(visitor);
  }
  function hit(map, key, fields, visitor, column, amount = 1) {
    const row = group(map, key, fields);
    distinct(row, "uv", visitor);
    if (column) row[column] = (row[column] || 0) + amount;
  }
  for (const e of ordered) {
    const { visitor, kind, target, source, flags } = e;
    const pv = Number(kind === "pv");
    const arrival = pv && source !== null;
    distinct(summary, "uv", visitor);
    distinct(summary, "ip_ua_uv", e.visitor_hash);
    summary.pv += pv;
    summary.actions += e.acted;
    for (const name of ruleNames) if (flags & flag[name]) distinct(summary, name, visitor);
    if (e.detail_flags) {
      for (let i = 0; i < detailNames.length; i++) {
        if (e.detail_flags & (1 << i)) distinct(summary, detailNames[i], visitor);
      }
    }
    if (e.growth_flags) {
      for (let i = 0; i < growthNames.length; i++) {
        if (e.growth_flags & (1 << i)) distinct(summary, growthNames[i], visitor);
      }
    }

    // First attributable PV supersedes earlier direct traffic and its actions.
    let reader = first.get(visitor);
    if (pv && (!reader || (arrival && reader.source === null))) {
      first.set(visitor, reader = { source, pv: 0, days: new Set(), flags: 0, growth: 0, acted: 0 });
    }
    if (reader) {
      if (pv) reader.days.add(e.day_cst);
      reader.pv += pv;
      reader.flags |= flags;
      reader.growth |= e.growth_flags;
      reader.acted |= e.acted;
    }

    // Reset exposure history on each externally attributed arrival in a tab.
    let visit;
    if (e.session_id) {
      const tab = JSON.stringify([visitor, e.session_id]);
      visit = tabs.get(tab);
      if (!visit || arrival) {
        visit = { visitor, source: arrival ? source : null, flags: 0, seen: new Set() };
        tabs.set(tab, visit);
        visits.push(visit);
      }
      visit.pv ||= pv;
      visit.flags |= flags;
      visit.details = (visit.details || 0) | e.detail_flags;
      if (kind === "star_view") visit.seen.add(target);
    }
    const area = coveragePlacement.get(target);
    if (area && (kind === "coverage_impression" || (kind === "tool_use" && target === COVERAGE[area].open))) {
      const shown = kind === "coverage_impression";
      if (shown) visit?.seen.add(area);
      for (const placement of [area, null]) {
        const row = group(placements, "coverage_" + placement, { target: placement, coverage: 1 });
        distinct(row, shown ? "seen_uv" : "click_uv", visitor);
        if (shown && visit) distinct(row, "eligible_uv", visitor);
        if (!shown && visit?.seen.has(area)) distinct(row, "seen_click_uv", visitor);
      }
    }
    if (Object.hasOwn(STAR_LABELS, target) && (kind === "star_view" || kind === "star_dismiss" || kind === "outbound")) {
      const action = kind === "outbound" ? "click_uv" : kind === "star_view" ? "seen_uv" : "dismiss_uv";
      const clicked = kind === "outbound" && visit?.seen.has(target);
      if (clicked) visit.clicked = true;
      for (const placement of [target, null]) {
        const row = group(placements, placement, { target: placement });
        distinct(row, action, visitor);
        if (clicked) distinct(row, "seen_click_uv", visitor);
      }
    }
    if (flags & flag.github_uv) hit(github, target, { target }, visitor, "cnt");
    if (flags & flag.share_uv) hit(shares, e.utm_source, { source: e.utm_source }, visitor, "pv");
    if (pv) {
      const ref = e.utm_source ? "utm:" + e.utm_source : e.ref_host || "直接访问 / 书签";
      hit(refs, ref, { source: ref }, visitor, "pv");
      hit(paths, e.path, { path: e.path }, visitor, "pv");
    }
    if (!dailyTrend && (!hourly || e.day_cst === startDay)) {
      const bucket = hourly ? e.hour_cst : e.day_cst;
      hit(trend, bucket, { bucket }, visitor, "pv", pv);
    }
    hit(geo, JSON.stringify([e.country, e.city]), { country: e.country || "未知", city: e.city }, visitor, "pv", pv);
    hit(device, e.device, { name: e.device }, visitor);
    hit(os, e.os, { name: e.os }, visitor);
    hit(browser, e.browser, { name: e.browser }, visitor);
    if (e.acted) {
      hit(features, kind, { name: kind }, visitor, "cnt");
      if (target && kind !== "search_ticker") {
        hit(targets, JSON.stringify([kind, target]), { event_type: kind, target }, visitor, "cnt");
      }
    }
  }

  for (const r of first.values()) {
    const row = group(channels, r.source, { channel: r.source ?? "直接访问 / 未知", uv: 0, pv: 0,
      action_uv: 0, github_uv: 0, star_uv: 0, template_uv: 0, download_uv: 0, repeat_uv: 0 });
    row.uv++;
    row.pv += r.pv;
    row.action_uv += r.acted;
    for (const [name, mask] of channelGrowth) row[name] = (row[name] || 0) + Number(!!(r.growth & mask));
    row.repeat_uv += Number(r.days.size >= 2);
    for (const k of ["github_uv", "star_uv", "template_uv", "download_uv"]) row[k] += Number(!!(r.flags & flag[k]));
  }
  for (const v of visits) {
    if (!v.pv) continue;
    const row = group(sessions, v.source, { channel: v.source ?? "直接访问 / 未知", visits: 0 });
    row.visits++;
    distinct(row, "uv", v.visitor);
    for (const k of ["lab_uv", "play_run_uv", "star_seen_uv", "github_uv", "template_uv"]) {
      if (v.flags & flag[k]) distinct(row, k, v.visitor);
    }
    for (const [key, mask] of visitDetails) {
      if (v.details & mask) distinct(row, key, v.visitor);
    }
    if (v.clicked) distinct(row, "seen_click_uv", v.visitor);
  }

  function counts(row) {
    for (const key in row) if (row[key] instanceof Set) row[key] = row[key].size;
    return row;
  }
  function list(map, order, limit, defaults) {
    const rows = Array.from(map.values(), r => defaults ? { ...defaults, ...counts(r) } : counts(r));
    if (order) rows.sort(order);
    return { results: rows.slice(0, limit) };
  }
  const cmp = (a, b) => a === b ? 0 : a === null || (b !== null && a < b) ? -1 : 1;
  const byViews = (a, b) => b.uv - a.uv || b.pv - a.pv;
  const byDevice = (a, b) => b.uv - a.uv || cmp(b.name, a.name);
  return {
    summary: counts(summary),
    channels: list(channels, (a, b) => byViews(a, b) || cmp(a.channel, b.channel), 20),
    sessions: list(sessions, (a, b) => b.uv - a.uv || b.visits - a.visits || cmp(a.channel, b.channel), 30,
      { lab_uv: 0, play_uv: 0, play_preview_uv: 0, play_run_uv: 0, play_export_uv: 0, play_example_uv: 0, play_custom_uv: 0, star_seen_uv: 0, seen_click_uv: 0, github_uv: 0, template_uv: 0 }),
    placements: list(placements,
      (a, b) => b.seen_uv - a.seen_uv || b.click_uv - a.click_uv || cmp(a.target, b.target), undefined,
      { seen_uv: 0, dismiss_uv: 0, click_uv: 0, seen_click_uv: 0, eligible_uv: 0 }),
    github: list(github, (a, b) => b.uv - a.uv || b.cnt - a.cnt || cmp(a.target, b.target), 24),
    shares: list(shares, (a, b) => byViews(a, b) || cmp(a.source, b.source), 12),
    trend: list(trend),
    refs: list(refs, (a, b) => byViews(a, b) || cmp(a.source, b.source), 12),
    geo: list(geo, (a, b) => byViews(a, b) || cmp(b.country === "未知" ? "" : b.country, a.country === "未知" ? "" : a.country) || cmp(b.city, a.city), 12),
    device: list(device, byDevice), os: list(os, byDevice, 8), browser: list(browser, byDevice, 8),
    features: list(features, (a, b) => b.cnt - a.cnt || cmp(b.name, a.name)),
    targets: list(targets, (a, b) => b.cnt - a.cnt || cmp(a.event_type, b.event_type) || cmp(a.target, b.target), 12),
    paths: list(paths, (a, b) => b.pv - a.pv || cmp(b.path, a.path), 10),
  };
}

const RANGES = { today: 1, "7d": 7, "14d": 14, "30d": 30 };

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
  const rangeKey = Object.hasOwn(RANGES, rangeParam) ? rangeParam : "today";
  try {
    if (env.RADAR) {
      const reply = await radar(env).fetch("https://radar.internal/report?range=" + rangeKey);
      return new Response(reply.body, { status: reply.status, headers: baseHeaders });
    }
    return Response.json(await queryStats(env.DB, rangeKey), { headers: baseHeaders });
  } catch (error) {
    return Response.json({ ok: false, code: quotaError(error) ? "db_quota" : "db_unavailable" },
      { status: 503, headers: baseHeaders });
  }
}

// Only the active counts change as the clock advances. Callers with an
// unchanged event watermark can reuse a previously sanitized feed.
export async function queryLive(db, nowMs = Date.now(), previousFeed) {
  const [active, feedRes] = await Promise.all([
    db.prepare(`SELECT
        COUNT(DISTINCT CASE WHEN ts >= ? THEN ${VISITOR} END) AS active5,
        COUNT(DISTINCT ${VISITOR}) AS active30
      FROM site_events WHERE ts >= ? AND is_bot = 0`)
      .bind(nowMs - 300000, nowMs - 1800000).first(),
    previousFeed == null ? db.prepare(
      `SELECT ts, day_cst, event_type, target, path,
              SUBSTR(${VISITOR}, 1, 6) AS vtag,
              is_returning, ref_host, utm_source, country, city, device, os, browser
       FROM site_events
       WHERE is_bot = 0
       ORDER BY ts DESC
       LIMIT 40`
    ).all() : null,
  ]);
  const recentFeed = previousFeed ?? (feedRes?.results || []).map((r) => {
    const t = getCstParts(Number(r.ts || nowMs));
    return {
      ts: Number(r.ts),
      day: r.day_cst,
      time: t.hms,
      event: r.event_type,
      target: r.event_type === "search_ticker" ? "" : r.target || "",
      path: (r.path || "/").split(/[?#]/, 1)[0],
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
  return {
    online_5m_uv: Number(active?.active5 || 0),
    online_30m_uv: Number(active?.active30 || 0),
    recent_feed: recentFeed,
  };
}

export async function queryStats(db, rangeKey, nowMs = Date.now(), options = {}) {
  const days = RANGES[rangeKey];
  const cst = getCstParts(nowMs);
  const startDay = shiftCstDay(nowMs, -(days - 1));
  const lastCohortDay = shiftCstDay(nowMs, -2);
  const hourly = rangeKey === "today";
  // Equality uses both leading columns in (day_cst, is_bot, event_type).
  const dayFilter = hourly ? "day_cst = ?" : "day_cst >= ?";
  const activity = activitySql(dayFilter);
  const dailyTrend = hourly ? null : options.dailyTrend;
  // An explicit null is a known oversized window. Never aggregate a prefix.
  const rows = options.windowRows === undefined
    ? await boundedRows(db.prepare(windowSql(dayFilter)).bind(startDay))
    : options.windowRows;
  const small = rows && rows.length <= WINDOW_LIMIT
    ? aggregateWindow(rows, startDay, hourly, dailyTrend) : null;
  const [
    live,
    summaryRow,
    channelRes,
    sessionsRes,
    placementRes,
    githubRes,
    cohorts,
    shareRes,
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
  ] = await Promise.all([
    options.live ?? queryLive(db, nowMs),
    small?.summary ?? db.prepare(
      `WITH ${activity}
       SELECT
         COUNT(DISTINCT visitor) AS uv,
         COUNT(DISTINCT visitor_hash) AS ip_ua_uv,
         SUM(kind = 'pv') AS pv,
         ${uvColumns},
         SUM(${ACTIVE}) AS actions
       FROM activity`
    ).bind(startDay).first(),
    small?.channels ?? db.prepare(channelSql(activity)).bind(startDay).all(),
    small?.sessions ?? db.prepare(sessionSql(activity)).bind(startDay).all(),
    small?.placements ?? db.prepare(placementSql(activity)).bind(startDay).all(),
    small?.github ?? db.prepare(
      `WITH ${activity}
       SELECT target, COUNT(*) AS cnt, COUNT(DISTINCT visitor) AS uv
       FROM activity WHERE ${UV_RULES.github_uv}
       GROUP BY target ORDER BY uv DESC, cnt DESC, target LIMIT 24`
    ).bind(startDay).all(),
    // Same query budget as global D1. Credit the first landing of day zero,
    // never a source discovered after the user returned. One row per visitor
    // per day prevents duplicate reloads and includes the final eligible D+1.
    hourly || options.buffered ? null : db.prepare(
      `WITH return_days AS (
         SELECT client_id, day_cst, ${pageSource} AS channel,
           ROW_NUMBER() OVER (PARTITION BY client_id, day_cst ORDER BY ts, id) AS seq
         FROM site_events
         WHERE day_cst BETWEEN ? AND date(?, '+1 day')
           AND is_bot = 0 AND event_type = 'pv' AND client_id != ''
       ), landings AS (
         SELECT client_id, day_cst, COALESCE(channel,'直接访问 / 未知') AS channel,
           LEAD(day_cst) OVER (PARTITION BY client_id ORDER BY day_cst) AS next_day
         FROM return_days WHERE seq = 1
       )
       SELECT COALESCE(l.channel,'缺少首日记录') AS channel, COUNT(*) AS eligible,
         COUNT(CASE WHEN l.next_day = date(v.first_day_cst,'+1 day') THEN 1 END) AS retained
       FROM site_visitors v LEFT JOIN landings l
         ON l.client_id = v.client_id AND l.day_cst = v.first_day_cst
       WHERE v.first_day_cst BETWEEN ? AND ? AND v.client_id != ''
       GROUP BY l.channel ORDER BY eligible DESC, retained DESC, channel`
    ).bind(startDay, lastCohortDay, startDay, lastCohortDay).all(),
    small?.shares ?? db.prepare(
      `WITH ${activity}
       SELECT utm_source AS source, COUNT(*) AS pv, COUNT(DISTINCT visitor) AS uv
       FROM activity WHERE ${UV_RULES.share_uv}
       GROUP BY utm_source ORDER BY uv DESC, pv DESC, source LIMIT 12`
    ).bind(startDay).all(),
    db.prepare(
      `SELECT COUNT(*) AS cnt FROM site_events WHERE ${dayFilter} AND is_bot = 1`
    ).bind(startDay).first(),
    db.prepare(
      `SELECT
         COUNT(*) AS total_uv,
         COALESCE(SUM(pv_count), 0) AS total_pv,
         SUM(CASE WHEN visit_days >= 2 THEN 1 ELSE 0 END) AS loyal_uv
       FROM site_visitors`
    ).first(),
    db.prepare(
      `SELECT COUNT(*) AS cnt FROM subscribers WHERE status = 'active'`
    ).first(),
    hourly
      ? db.prepare(
          `SELECT
             SUM(CASE WHEN first_day_cst >= ? THEN 1 ELSE 0 END) AS new_uv,
             SUM(CASE WHEN first_day_cst < ? THEN 1 ELSE 0 END) AS returning_uv
           FROM site_visitors
           WHERE last_day_cst = ?`
        ).bind(startDay, startDay, startDay).first()
      : db.prepare(
          `SELECT
             SUM(CASE WHEN first_day_cst >= ? AND visit_days <= 1 THEN 1 ELSE 0 END) AS new_uv,
             SUM(CASE WHEN first_day_cst < ? OR visit_days >= 2 THEN 1 ELSE 0 END) AS returning_uv
           FROM site_visitors
           WHERE last_day_cst >= ?`
        ).bind(startDay, startDay, startDay).first(),
    dailyTrend ?? small?.trend ?? (hourly
      ? db.prepare(
          `SELECT hour_cst AS bucket,
                  COUNT(DISTINCT ${VISITOR}) AS uv,
                  SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
           FROM site_events
           WHERE day_cst = ? AND is_bot = 0
           GROUP BY hour_cst
           ORDER BY hour_cst ASC`
        ).bind(cst.day).all()
      : db.prepare(
          `SELECT day_cst AS bucket,
                  COUNT(DISTINCT ${VISITOR}) AS uv,
                  SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
           FROM site_events
           WHERE ${dayFilter} AND is_bot = 0
           GROUP BY day_cst
           ORDER BY day_cst ASC`
        ).bind(startDay).all()),
    small?.refs ?? db.prepare(
      `SELECT
         CASE
           WHEN utm_source != '' THEN 'utm:' || utm_source
           WHEN ref_host != '' THEN ref_host
           ELSE '直接访问 / 书签'
         END AS source,
         COUNT(DISTINCT ${VISITOR}) AS uv,
         COUNT(*) AS pv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0 AND event_type = 'pv'
       GROUP BY source
       ORDER BY uv DESC, pv DESC
       LIMIT 12`
    ).bind(startDay).all(),
    small?.geo ?? db.prepare(
      `SELECT
         CASE WHEN country != '' THEN country ELSE '未知' END AS country,
         city,
         COUNT(DISTINCT ${VISITOR}) AS uv,
         SUM(CASE WHEN event_type = 'pv' THEN 1 ELSE 0 END) AS pv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0
       GROUP BY country, city
       ORDER BY uv DESC, pv DESC
       LIMIT 12`
    ).bind(startDay).all(),
    small?.device ?? db.prepare(
      `SELECT device AS name, COUNT(DISTINCT ${VISITOR}) AS uv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0
       GROUP BY device ORDER BY uv DESC`
    ).bind(startDay).all(),
    small?.os ?? db.prepare(
      `SELECT os AS name, COUNT(DISTINCT ${VISITOR}) AS uv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0
       GROUP BY os ORDER BY uv DESC LIMIT 8`
    ).bind(startDay).all(),
    small?.browser ?? db.prepare(
      `SELECT browser AS name, COUNT(DISTINCT ${VISITOR}) AS uv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0
       GROUP BY browser ORDER BY uv DESC LIMIT 8`
    ).bind(startDay).all(),
    small?.features ?? db.prepare(
      `WITH ${activity}
       SELECT kind AS name,
              COUNT(*) AS cnt,
              COUNT(DISTINCT visitor) AS uv
       FROM activity
       WHERE ${ACTIVE}
       GROUP BY kind
       ORDER BY cnt DESC`
    ).bind(startDay).all(),
    small?.targets ?? db.prepare(
      `WITH ${activity}
       SELECT kind AS event_type, target,
              COUNT(*) AS cnt,
              COUNT(DISTINCT visitor) AS uv
       FROM activity
       WHERE target != '' AND ${ACTIVE} AND kind != 'search_ticker'
       GROUP BY kind, target
       ORDER BY cnt DESC
       LIMIT 12`
    ).bind(startDay).all(),
    small?.paths ?? db.prepare(
      `SELECT path,
              COUNT(DISTINCT ${VISITOR}) AS uv,
              COUNT(*) AS pv
       FROM site_events
       WHERE ${dayFilter} AND is_bot = 0 AND event_type = 'pv'
       GROUP BY path
       ORDER BY pv DESC
       LIMIT 10`
    ).bind(startDay).all(),
  ]);

  const uv = Number(summaryRow?.uv || 0);
  const pv = Number(summaryRow?.pv || 0);
  const engagedUv = Number(summaryRow?.engaged_uv || 0);
  const cohortRows = cohorts?.results || [];
  const eligible = cohortRows.reduce((count, row) => count + row.eligible, 0);
  const retained = cohortRows.reduce((count, row) => count + row.retained, 0);
  const stars = [], coverage = new Map();
  for (const { coverage: isCoverage, target, seen_uv, eligible_uv, click_uv, seen_click_uv, dismiss_uv } of placementRes.results) {
    if (isCoverage) {
      coverage.set(target, { target, seen_uv, eligible_uv, open_uv: click_uv, seen_open_uv: seen_click_uv });
    } else {
      stars.push({ target, seen_uv, click_uv, seen_click_uv, dismiss_uv });
    }
  }
  const comparison = target => coverage.get(target) ??
    { target, seen_uv: 0, eligible_uv: 0, open_uv: 0, seen_open_uv: 0 };

  // Gap-fill trend buckets cleanly
  const rawBuckets = new Map((trendRes?.results || []).map((r) => [String(r.bucket), r]));
  const trend = [];
  if (hourly) {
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

  return {
    ok: true,
    now_cst: cst.full,
    today_cst: cst.day,
    range: rangeKey,
    start_day_cst: startDay,
    realtime: {
      online_5m_uv: live.online_5m_uv,
      online_30m_uv: live.online_30m_uv,
      active_subscribers: Number(subRow?.cnt || 0),
    },
    summary: {
      uv,
      ip_ua_uv: Number(summaryRow?.ip_ua_uv || 0),
      pv,
      pv_per_uv: uv > 0 ? Number((pv / uv).toFixed(2)) : 0,
      new_uv: Number(retBreakdownRow?.new_uv || 0),
      returning_uv: Number(retBreakdownRow?.returning_uv || 0),
      ...Object.fromEntries(Object.keys(allRules).map(k => [k, Number(summaryRow?.[k] || 0)])),
      engage_rate: uv > 0 ? Number(((engagedUv / uv) * 100).toFixed(1)) : 0,
      actions: Number(summaryRow?.actions || 0),
      bots_filtered: Number(botRow?.cnt || 0),
      all_time_uv: Number(allTimeRow?.total_uv || 0),
      all_time_pv: Number(allTimeRow?.total_pv || 0),
      loyal_uv: Number(allTimeRow?.loyal_uv || 0),
    },
    trend,
    first_channels: channelRes?.results || [],
    cohort_channels: cohortRows.slice(0, 20),
    session_channels: sessionsRes?.results || [],
    coverage_placements: Object.keys(COVERAGE).map(comparison),
    coverage_total: comparison(null),
    star_placements: stars.filter(r => r.target),
    star_total: stars.find(r => r.target === null) ||
      { target: null, seen_uv: 0, dismiss_uv: 0, click_uv: 0, seen_click_uv: 0 },
    github_entries: githubRes?.results || [],
    share_sources: shareRes?.results || [],
    retention: {
      eligible, retained,
      last_cohort_day: lastCohortDay,
      d1_pct: eligible ? Number((100 * retained / eligible).toFixed(1)) : null,
    },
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
    recent_feed: live.recent_feed,
  };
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

  // Scope local aggregate snapshots to the verified admin. A key rotation starts a fresh cache.
  const cacheId = (await sha256Hex(JSON.stringify(["radar-complete-v1", key, env.ANALYTICS_SALT || ""]))).slice(0, 32);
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

  .quota, .partial { margin-bottom: 14px; padding: 11px 14px; border: 1px solid var(--rule); background: var(--surface); overflow-wrap: anywhere; }
  .quota { --tone: var(--brand); }
  .quota.warning, .partial { --tone: #854305; border-color: #EBC582; background: #FFFAEC; }
  .quota.critical, .quota.exhausted { --tone: #A5211D; border-color: #F3B9AE; background: #FFF4F0; }
  .quota-row { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 14px; color: var(--tone); }
  .quota-row progress { flex: 1 1 120px; width: 100%; height: 10px; accent-color: var(--tone); }
  .quota-note, .partial-note { font-size: 12px; color: var(--ink-2); margin-top: 4px; }
  .data-times:not([hidden]) { display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 0 0 10px; font-size: 12px; color: var(--ink-2); font-variant-numeric: tabular-nums; }
  .data-times b { color: var(--brand); margin-right: 5px; }
  .partial { border-left: 4px solid #C87A18; }
  .partial strong { color: var(--tone); font-size: 14px; }
  .comparison { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; margin: 9px 0 4px; }
  .comparison > div { padding: 8px 10px; border: 1px solid #E8D9BB; background: #FFFFFFBF; }
  .comparison .mono { font-size: 15px; margin-top: 3px; font-weight: 700; }
  .kpis { display: grid; grid-template-columns: repeat(6, minmax(0,1fr)); gap: 10px; margin-bottom: 14px; overflow-wrap: anywhere; }
  @media (max-width: 1024px) { .kpis { grid-template-columns: repeat(3, minmax(0,1fr)); } }
  .kpi { background: var(--surface); border: 1px solid var(--rule); padding: 13px 14px; }
  .kpi.hl { border-top: 3px solid var(--up); }
  .kpi.hl-brand { border-top: 3px solid var(--brand); }
  .kpi-label { font-size: 11.5px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .03em; }
  .kpi-val { font-size: 28px; font-weight: 800; margin: 4px 0 2px; line-height: 1.15; letter-spacing: -.02em; }
  .kpi-sub { font-size: 11.5px; color: var(--ink-2); }

  .panel { background: var(--surface); border: 1px solid var(--rule); padding: 14px 16px; margin-bottom: 14px; }
  .panel-hd { display: flex; flex-wrap: wrap; gap: 5px 12px; justify-content: space-between; align-items: baseline; margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid var(--rule); }
  .panel-title { font-size: 13.5px; font-weight: 800; letter-spacing: -.01em; }
  .panel-sub { font-size: 11.5px; color: var(--muted); }

  .grid2 { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 14px; margin-bottom: 14px; }
  @media (max-width: 820px) { .grid2 { grid-template-columns: 1fr; } }
  .panel,.bar-row { min-width: 0; }
  .growth { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 12px; }
  .growth div { display: grid; align-content: start; gap: 3px; }
  .growth span { color: var(--ink-2); font-size: 12px; }
  .growth strong { color: var(--brand); font: 700 23px var(--mono); }
  .growth small { font-size: 11.5px; color: var(--ink-2); }
  .note { color: var(--ink-2); font-size: 12px; margin: 8px 0 0; line-height: 1.7; }
  .rates td:not(:first-child),.rates th:not(:first-child) { text-align: right; font-variant-numeric: tabular-nums; }
  .rates tbody tr:first-child td { font-weight: 700; }
  #githubSnapshot { padding-top: 10px; margin-top: 12px; border-top: 1px solid var(--rule); color: var(--ink-2); }
  .chip,.owner-bar code { overflow-wrap: anywhere; }
  @media(max-width:640px) {
    .kpis { grid-template-columns: repeat(2,minmax(0,1fr)); }
    .kpi-val { font-size: clamp(20px,5.4vw,26px); }
    .comparison { grid-template-columns: 1fr; gap: 6px; }
    .quota, .partial { padding: 10px; }
    .quota-row progress { flex-basis: 100%; order: 1; }
    .growth { grid-template-columns: repeat(2,minmax(0,1fr)); }
    .wrap { padding: 12px 10px; }
    .brand { flex-wrap: wrap; }
    .seg button { padding: 6px 8px; }
    .kpi { padding: 10px; }
    .panel { padding: 12px; }
    svg.chart { min-width: 610px; }
  }

  .bar-list { display: flex; flex-direction: column; gap: 8px; }
  .bar-row { display: grid; grid-template-columns: 1fr auto; gap: 8px; align-items: center; }
  .bar-name { font-size: 12.5px; font-weight: 600; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar-num { font-size: 12px; color: var(--ink-2); white-space: nowrap; }
  .bar-track { grid-column: 1 / -1; height: 5px; background: var(--subtle); overflow: hidden; }
  .bar-fill { height: 100%; background: var(--brand); }
  .bar-fill.green { background: var(--up); }

  .chip-grid { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .panel h3 { margin: 14px 0 0; font-size: 12.5px; color: var(--ink-2); }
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
      <span class="live-pill"><span class="dot"></span>第一方统计 · <span id="pollLabel">正在加载…</span></span>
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
    <span id="metaTime" role="status">正在加载实时数据…</span>
    <span id="metaBots">已自动过滤爬虫与自动化测试</span>
  </div>

  <div id="report" hidden>
  <section id="quota" class="quota" aria-label="数据库读取额度" hidden>
    <div class="quota-row">
      <strong id="quotaState"></strong>
      <progress id="quotaBar" aria-label="D1 每日读取额度使用比例"></progress>
      <span id="quotaValue" class="mono"></span>
    </div>
    <div id="quotaNote" class="quota-note"></div>
  </section>
  <section id="pausedNotice" class="partial" aria-label="报表读取保护" hidden>
    <strong>已暂停重新计算报表</strong>
    <div id="pausedSummary" class="partial-note"></div>
    <div id="pausedLive" class="partial-note"></div>
  </section>
  <div id="reportBody">
  <div class="data-times" id="dataTimes" aria-label="数据截至时间（北京时间）" hidden>
    <span><b>活跃与最近记录</b><span id="liveTime"></span></span>
    <span><b>UV / PV、互动、指纹与趋势</b><span id="countsTime"></span></span>
    <span><b>新老访客、累计与其他分析</b><span id="detailTime"></span></span>
  </div>
  <section id="partialNotice" class="partial" aria-label="临时统计与完整快照" hidden>
    <strong>临时统计 · 下方报表仅含暂存记录</strong>
    <div class="comparison">
      <div>
        <b>当前暂存</b>
        <div id="bufferCounts" class="mono"></div>
        <div id="bufferWhen" class="partial-note"></div>
      </div>
      <div>
        <b id="snapshotLabel">上次完整快照</b>
        <div id="snapshotCounts" class="mono"></div>
        <div id="snapshotWhen" class="partial-note"></div>
      </div>
    </div>
    <div class="partial-note">完整快照只统计到标注时间，之后的访问可能仍在主库中。两组访客可能重叠，请勿相加。主库恢复后将自动合并，所有时间均为北京时间。</div>
  </section>
  <div class="kpis">
    <div class="kpi hl">
      <div class="kpi-label" id="onlineLabel">近 5 分钟活跃</div>
      <div class="kpi-val mono" id="kOnline">-</div>
      <div class="kpi-sub" id="kOnlineSub">近 30 分钟活跃 - 人</div>
    </div>
    <div class="kpi hl-brand">
      <div class="kpi-label">独立访客 (UV)</div>
      <div class="kpi-val mono" id="kUv">-</div>
      <div class="kpi-sub" id="kUvSub">新客 - · 回访 - · 指纹 -</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">页面浏览 (PV)</div>
      <div class="kpi-val mono" id="kPv">-</div>
      <div class="kpi-sub" id="kPvSub">人均浏览 - 页</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">停留或互动率</div>
      <div class="kpi-val mono" id="kEng">-</div>
      <div class="kpi-sub" id="kEngSub">停留≥30s 或交互 - 人 · - 次交互</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">累计独立访客</div>
      <div class="kpi-val mono" id="kAll">-</div>
      <div class="kpi-sub" id="kAllSub">跨天回访老客 - · 有效邮箱登记 -</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">累计浏览量 (PV)</div>
      <div class="kpi-val mono" id="kAllPv">—</div>
      <div class="kpi-sub" id="kAllPvSub">按已保存的访客 ID 汇总，排除爬虫</div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">分享、回访与开源转化</span>
      <span class="panel-sub">按访客去重 · GitHub 跳转包含 Star、源码、测试和模板等链接</span>
    </div>
    <div class="growth" id="conversions"></div>
    <p class="note" id="cohort"></p>
    <div class="panel-sub" id="githubSnapshot">站内点击只代表跳转，Star 数以 GitHub 为准。</div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">Star 邀请效果</span>
      <span class="panel-sub">看到后点击率 = 同次访问中先看到再点击该入口的人数 ÷ 看到人数</span>
    </div>
    <div class="table-wrap">
      <table class="rates" aria-label="各场景的 Star 邀请曝光、点击和关闭人数">
        <thead><tr>
          <th>邀请位置</th><th>看到</th><th>全部点击</th><th>看到后点击</th><th>看到后点击率</th><th>关闭</th>
        </tr></thead>
        <tbody id="starPlacements"></tbody>
      </table>
    </div>
    <p class="note">页面在前台且入口至少一半进入可视范围才记录曝光。分行去重，同一人可能看到多个入口。旧版点击或尚未收到曝光的点击只列入全部点击。曝光与关闭均不计入互动。</p>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">这次访问来自哪里？</span>
      <span class="panel-sub">前 30 个渠道 · 每个渠道内按访客去重</span>
    </div>
    <div class="table-wrap">
      <table class="rates" aria-label="按本次访问渠道统计体验和跳转人数">
        <thead><tr>
          <th>渠道</th><th>访问次数</th><th>访客</th><th>去重体验</th><th>分组页到达</th><th>自动预览</th><th>主动运行</th><th>运行样例</th><th>自填成功</th><th>导出结果</th><th>看到 Star</th><th>看到后点击</th><th>GitHub</th><th>打开模板</th>
        </tr></thead>
        <tbody id="sessionChannels"></tbody>
      </table>
    </div>
    <p class="note">同一标签页内的站内跳转沿用进入时的渠道，再次从外部进入时重新计算。只计有会话标识和浏览记录的访问。README 中英文演示链接均归入 utm:github_readme，原始来源仍可分语言查看。打开演示不算运行，自填成功仅计使用自填标题完成分组的访客。同一人可来自多个渠道，人数不可相加。去重体验含导览与实验操作，各列独立统计。</p>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">首个外部渠道带来了哪些行动？</span>
      <span class="panel-sub">前 20 个渠道 · 除浏览量外，均为人数</span>
    </div>
    <div class="table-wrap">
      <table class="rates" aria-label="按访客首次外部来源统计后续行动">
        <thead><tr>
          <th>渠道</th><th>访客</th><th>浏览量</th><th>操作</th><th>点原文</th><th>打开对读</th><th>确认追踪</th><th>打开追踪更新</th><th>配置下载</th><th>GitHub</th><th>点 Star 入口</th><th>打开模板</th><th>跨日再访</th>
        </tr></thead>
        <tbody id="channels"></tbody>
      </table>
    </div>
    <p class="note">每位有浏览记录的访客，按所选期间首个带来源标记或外部引荐的页面归入一个渠道，只计该次进入及之后的事件。无可识别来源的访客归入直接访问。跨日再访指期间内至少两天打开过页面，操作不含单纯停留。点原文不含 GitHub 跳转。各项按人独立去重，无法据此推断操作顺序。</p>
    <div id="cohortBreakdown" hidden>
      <div class="panel-hd"><span class="panel-title">哪些入口的新客第二天回来了？</span><span class="panel-sub">首日落地渠道 · 前 20 项</span></div>
      <div class="table-wrap"><table class="rates" aria-label="首日落地渠道与次日留存">
        <thead><tr><th>首次打开来源</th><th>可观察新客</th><th>次日再访</th><th>次日留存率</th></tr></thead>
        <tbody id="cohortChannels"></tbody>
      </table></div>
      <p class="note">只看有稳定匿名标识且次日已结束的新客。按首日第一次浏览分组，当天晚些时候的外部链接或次日来源不改变归属。小样本请同时查看人数。</p>
    </div>
  </div>

  <div class="grid2">
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">GitHub 跳转位置</span>
        <span class="panel-sub">同一人可能点过多处</span>
      </div>
      <div class="bar-list" id="githubEntries"></div>
    </div>
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-hd">
        <span class="panel-title">带分享标记的访问</span>
        <span class="panel-sub">按链接类型分别去重</span>
      </div>
      <div class="bar-list" id="shareSources"></div>
      <p class="note">统计来源为 *_share 或 daily_poster 的页面。手动复制地址、丢失来源标记的访问无法单独识别。复制链接和下载图片不代表已分享。</p>
    </div>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">读者追更与再次打开</span>
      <span class="panel-sub">各项独立去重，人数可能重叠</span>
    </div>
    <h3>多源对读</h3>
    <div class="chip-grid" id="coverageSteps"></div>
    <div class="table-wrap">
      <table class="rates" aria-label="对读入口可见与主动打开人数">
        <thead><tr>
          <th>对读入口</th><th>看到</th><th>看到且有会话标识</th><th>全部打开</th><th>看到后打开</th><th>看到后打开率</th>
        </tr></thead>
        <tbody id="coveragePlacements"></tbody>
      </table>
    </div>
    <p class="note">专题页人数含直接到站和站内跳转，按行为各自去重。仅访问专题页不算主动打开对读。打开率以有会话标识的曝光人数为分母，分子只计同次访问中先看到、后主动打开同类入口的人。各行和合计分别去重。详情弹层没有曝光记录，只计入上方的主动打开人数。旧版只记录欢迎卡打开。曝光不计作互动。</p>
    <h3>邮箱登记</h3>
    <div class="chip-grid" id="subscriptionSteps"></div>
    <p class="note">按浏览器收到的登记结果统计。提交未确认含网络异常。旧版提交未区分新增和更新。登记可进入候补名单，不能据此判断是否已发信或送达。</p>
    <h3>关注与跟进</h3>
    <div class="chip-grid" id="followupSteps"></div>
    <p class="note">进入追踪页和实际追踪分别统计，取消人数也单列。新版以本机保存成功计入追踪，保存或取消失败单列。跟进曝光不计作互动。成功复制 RSS 地址不能证明已订阅。日历与每日对读 RSS 到站只统计带相应来源标记的页面，同日访问也会计入。</p>
    <h3>提醒与安装</h3>
    <div class="chip-grid" id="adoption"></div>
    <p class="note">日历下载后还需导入。安装完成依赖浏览器上报。新事件从对应网页上线开始记录，旧快照缺少的字段显示为 —。</p>
  </div>

  <div class="panel">
    <div class="panel-hd">
      <span class="panel-title">自带标题分组实验</span>
      <span class="panel-sub">仅统计中英文分组页与相关操作 · 不记录输入内容</span>
    </div>
    <div class="chip-grid" id="playSteps"></div>
    <div class="chip-grid" id="playErrors"></div>
    <p class="note">自动预览不计入互动和运行。选择真实案例只记录选用操作。主动运行合并样例运行与自填成功，同一访客只计一次。各项独立去重，同一人可尝试多种操作。复制命令不能证明已安装，点击反馈链接也不能证明已提交。</p>
    <h3>其他功能统计</h3>
    <div class="chip-grid" id="otherTools"></div>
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
        <span class="panel-title">按页面统计的原始来源</span>
        <span class="panel-sub">来源内去重 · 各来源人数不可相加</span>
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
      <span class="panel-title">最新访问记录（全站最近 40 条 · 已排除识别到的自动化请求）</span>
      <span class="panel-sub" id="feedWhen">按北京时间倒序</span>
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
    star_view: "看到 Star 邀请",
    star_dismiss: "关闭 Star 邀请",
    mcp_modal_open: "打开接入配置",
    mcp_copy: "复制接入配置",
    asset_compare_modal: "多标的对比",
    watch_updates: "查看关注更新",
    play_preview: "自动预览示例",
    tool_use: "工具与设置",
    subscribe_open: "追更入口与邮箱登记",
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
      el.textContent = "点击不代表已 Star。GitHub 现有 " + repo.stargazers_count + " Stars · " + repo.forks_count + " Forks";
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

  function renderTrend(trend, range, asOf) {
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
      if (d.unknown) {
        bars += '<rect x="' + (cx - step/2).toFixed(1) + '" y="' + padT + '" width="' + step.toFixed(1) + '" height="' + innerH + '" fill="#F1F2F4"><title>' + esc(d.label) + ' · 暂存开始前，数据待恢复</title></rect>';
        return;
      }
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
      (range === "today" ? (asOf || "今日") + "分时独立访客 UV / 浏览 PV（北京时间 GMT+8）"
        : (asOf ? "截至 " + asOf + " 的 " : "近 ") + trend.length + " 天每日独立访客 UV / 浏览 PV（北京时间 GMT+8）") +
      (trend.some(d => d.unknown) ? " · 灰色区域待恢复" : "");
  }

  function renderGrowth(d) {
    const s = d.summary;
    const r = d.retention;
    const pct = (n, total) => total ? (100 * n / total).toFixed(2) + "%" : "—";
    const visitors = d.detail_uv ?? s.uv;
    const rate = pct(s.github_uv, visitors);
    const metrics = [
      ["分享标记到站", s.share_uv, "复制或下载分享内容 " + s.share_action_uv + " 人"],
      ["前往 GitHub", s.github_uv, "占访客 " + rate],
      ["打开自建模板", s.template_uv, "下载自建配置 " + s.download_uv + " 人"],
      ["次日留存率", r.d1_pct == null ? "—" : r.d1_pct + "%", r.eligible ? r.retained + " / " + r.eligible + " 位新客次日再访" : "暂无完整样本"],
      ["看到 Star 邀请", s.star_seen_uv, "关闭邀请 " + s.star_dismiss_uv + " 人"],
      ["点击 Star 入口", s.star_uv, "占访客 " + pct(s.star_uv, visitors)],
      ["查看项目代码", s.code_uv, "源码、引擎及相应项目入口"],
      ["查看测试", s.tests_uv, "跳转到 GitHub 测试文件"],
    ];
    document.getElementById("conversions").innerHTML = metrics.map(([label, count, detail]) =>
      '<div><span>' + esc(label) + '</span><strong>' + esc(count) + '</strong><small>' + esc(detail) + '</small></div>').join("");
    document.getElementById("cohort").textContent = d.range === "today"
      ? "选择近 7 天或更长时段查看次日留存。只统计有稳定匿名标识、次日已结束的新客。"
      : "次日留存按 " + d.start_day_cst + " 至 " + r.last_cohort_day + " 首次访问且有稳定匿名标识的访客计算，统计下一个自然日再次打开页面的比例。";
    const placements = {
      ...${JSON.stringify(STAR_LABELS)},
      github_template: "创建模板", github_source: "查看源码", github_tests: "项目测试", github_project_code: "开源介绍 · 项目源码",
      github_footer: "页脚链接", github_mcp: "MCP 接入", github_story: "多源事件页",
      github_compare: "标的对比", github_tools: "金融工具", github_en_hub: "英文入口",
      github_tour_code: "导览顶部项目链接", github_tour_engine: "导览 · 分组源码",
      github_lab_tests: "去重测试", github_play_engine: "分组工具 · Python 源码",
      github_play_code: "分组工具 · 网页源码", github_tour_nav: "导览导航", github_lab_nav: "实验导航",
      github_play_package: "分组工具 · Python 文档", github_play_feedback: "分组工具 · 反馈链接",
      github_story_feedback: "专题 · 反馈归组问题"
    };
    function table(id, rows, keys) {
      document.getElementById(id).innerHTML = rows.map(row =>
        '<tr>' + keys.map(k => '<td>' + esc(typeof k === "function" ? k(row) : row[k]) + '</td>').join("") + '</tr>'
      ).join("") || '<tr><td colspan="' + keys.length + '" class="empty">暂无记录</td></tr>';
    }
    table("channels", d.first_channels, ["channel","uv","pv","action_uv",r => r.article_uv ?? "—",r => r.coverage_open_uv ?? "—",r => r.story_follow_uv ?? "—",r => r.tracked_open_uv ?? "—","download_uv","github_uv","star_uv","template_uv","repeat_uv"]);
    const cohorts = !d.partial && d.cohort_channels || [];
    document.getElementById("cohortBreakdown").hidden = !cohorts.length;
    table("cohortChannels", cohorts, ["channel","eligible","retained",row => pct(row.retained, row.eligible)]);
    table("sessionChannels", d.session_channels, ["channel","visits","uv","lab_uv",r => r.play_uv ?? "—", r => r.play_preview_uv ?? "—", r => r.play_run_uv ?? "—", r => r.play_example_uv ?? "—", r => r.play_custom_uv ?? "—", r => r.play_export_uv ?? "—","star_seen_uv","seen_click_uv","github_uv","template_uv"]);
    table("starPlacements", [d.star_total, ...d.star_placements], [row => row.target ? placements[row.target] || row.target : "所有位置（去重）",
      "seen_uv","click_uv","seen_click_uv",row => pct(row.seen_click_uv, row.seen_uv),"dismiss_uv"]);
    const shares = {
      daily_poster: "早报长图", ticker_share: "单个标的", story_share: "单条新闻",
      compare_share: "标的对比", tools_share: "工具", builder_share: "自建配置"
    };
    renderBars(document.getElementById("githubEntries"), d.github_entries,
      row => placements[row.target] || row.target, row => row.uv, row => row.uv + " 人 · " + row.cnt + " 次");
    renderBars(document.getElementById("shareSources"), d.share_sources,
      row => shares[row.source] || row.source, row => row.uv, row => row.uv + " 人 · " + row.pv + " PV", true);
    function chips(id, items) {
      document.getElementById(id).innerHTML = items.map(([label, n]) =>
        '<span class="chip">' + esc(label) + ' <strong>' + (Number.isFinite(n) ? n : '—') + '</strong> 人</span>').join("");
    }
    chips("coverageSteps", [
      ["访问专题页", s.story_page_uv], ["专题页点原文", s.story_article_uv], ["专题页追踪成功", s.story_page_follow_uv],
      ["看到对读入口", s.coverage_view_uv], ["主动打开（含弹层，去重）", s.coverage_open_uv],
      ["详情弹层打开", s.coverage_open_sheet_uv], ["欢迎卡打开", s.compare_open_uv],
      ["对读查看原标题", s.compare_original_uv], ["筛选中英原文", s.bilingual_filter_uv], ["查看相关进展", s.related_open_uv]
    ]);
    const coverageLabels = ${JSON.stringify(Object.fromEntries(Object.entries(COVERAGE).map(([key, p]) => [key, p.label])))};
    if (d.coverage_total && d.coverage_placements) {
      table("coveragePlacements", [d.coverage_total, ...d.coverage_placements], [
        row => row.target ? coverageLabels[row.target] || row.target : "三处合计（去重）",
        "seen_uv", "eligible_uv", "open_uv", "seen_open_uv", row => pct(row.seen_open_uv, row.eligible_uv)
      ]);
    } else {
      document.getElementById("coveragePlacements").innerHTML = '<tr><td colspan="6" class="empty">旧快照暂无分入口统计</td></tr>';
    }
    chips("subscriptionSteps", [
      ["点击追更入口", s.subscribe_jump_uv], ["新增登记", s.subscribe_new_uv],
      ["更新登记", s.subscribe_updated_uv], ["重新登记", s.subscribe_resub_uv],
      ["提交未确认", s.subscribe_failed_uv], ["旧版成功提交", s.subscribe_legacy_uv]
    ]);
    chips("followupSteps", [
      ["点击追踪入口", s.story_follow_entry_uv], ["追踪事件", s.story_follow_uv], ["保存失败", s.story_save_failed_uv], ["取消追踪", s.story_unfollow_uv],
      ["打开个性化卡片", s.personal_open_uv], ["看到跟进", s.followup_view_uv],
      ["已追踪 · 看到更新", s.tracked_view_uv], ["已追踪 · 打开更新", s.tracked_open_uv],
      ["普通已读 · 看到更新", s.read_view_uv], ["普通已读 · 打开更新", s.read_open_uv],
      ["打开跟进", s.followup_open_uv], ["点击跟进来源", s.followup_source_uv],
      ["每日对读 RSS 入口", s.daily_rss_uv], ["成功复制每日对读 RSS", s.daily_rss_copy_uv], ["每日对读 RSS 到站", s.rss_arrival_uv],
      ["复制播客 RSS", s.podcast_rss_uv], ["打开 Apple Podcasts", s.apple_podcast_uv]
    ]);
    chips("adoption", [
      ["下载日历", s.calendar_uv], ["从日历打开", s.reminder_uv],
      ["查看安装提示", s.install_prompt_uv], ["安装完成", s.installed_uv]
    ]);
    chips("playSteps", [
      ["README 演示到达", s.readme_demo_uv],
      ["选择真实案例", s.play_real_uv],
      ["分组页到达", s.play_uv], ["自动预览", s.play_preview_uv], ["主动运行（去重）", s.play_run_uv], ["样例运行", s.play_example_uv],
      ["开始自填", s.play_input_uv], ["自填成功", s.play_custom_uv],
      ["导出结果", s.play_export_uv], ["保存标题", s.play_text_uv],
      ["复制命令", s.play_command_uv], ["下载 ZIP", s.play_zip_uv],
      ["打开 Python 文档", s.play_docs_uv], ["点击反馈链接", s.play_feedback_uv]
    ]);
    chips("playErrors", [
      ["条数不符", s.play_invalid_count_uv], ["单条过长", s.play_invalid_length_uv],
      ["输入总量过大", s.play_invalid_size_uv]
    ]);
    chips("otherTools", [
      ["全部去重操作与导览", s.lab_uv], ["金融工具", s.tool_uv], ["选用自建方案", s.builder_uv],
      ["打开自建示例站点", s.builder_preview_uv]
    ]);
  }

  const report = document.getElementById("report");
  const meta = document.getElementById("metaTime");
  const pollLabel = document.getElementById("pollLabel");
  const pending = new Set();
  let timer, failures = 0, lastTime = "";

  function delayText(seconds) {
    return seconds > 60 && seconds % 60 === 0 ? seconds / 60 + " 分钟" : seconds + " 秒";
  }

  const count = n => Number.isSafeInteger(n) && n >= 0;
  const fmt = n => count(n) ? n.toLocaleString("zh-CN") : "—";
  const cachePrefix = "sb_radar_v1:${cacheId}:";
  const snapshots = new Map();

  // Only allow dates, the selected range and four counters. Never persist report rows.
  function snapshot(data, range) {
    if (!data || data.range !== range || data.partial || data.stale) return null;
    const { now_cst, today_cst, start_day_cst } = data;
    const source = data.summary || data;
    // Preserve a consistent point-in-time snapshot even when live counters
    // have advanced beyond the last attribution and lifetime reports.
    const { all_time_uv, all_time_pv } = source;
    const uv = data.detail_uv ?? source.uv, pv = data.detail_pv ?? source.pv;
    const day = value => typeof value === "string" && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value);
    if (!count(uv) || !count(pv) || !day(today_cst) || !day(start_day_cst) || start_day_cst > today_cst ||
        typeof now_cst !== "string" || !now_cst.startsWith(today_cst + " ") ||
        !/^[0-9]{2}:[0-9]{2}:[0-9]{2}$/.test(now_cst.slice(11))) return null;
    return { range, now_cst, today_cst, start_day_cst, uv, pv,
      all_time_uv: count(all_time_uv) ? all_time_uv : null,
      all_time_pv: count(all_time_pv) ? all_time_pv : null };
  }

  function readSummary(range) {
    try { return snapshot(JSON.parse(localStorage.getItem(cachePrefix + range)), range); } catch { return null; }
  }

  function latestSnapshot(range, saved, incoming) {
    return [saved, snapshots.get(range), snapshot(incoming, range)].filter(Boolean)
      .sort((a, b) => b.now_cst.localeCompare(a.now_cst))[0];
  }

  function renderSnapshot(d) {
    const range = d.range;
    const storageKey = cachePrefix + range;
    const saved = readSummary(range);
    const latest = latestSnapshot(range, saved, d.partial ? d.last_complete : d);
    if (latest && !d.stale) {
      snapshots.set(range, latest);
      if (!saved || latest.now_cst > saved.now_cst) {
        try { localStorage.setItem(storageKey, JSON.stringify(latest)); } catch {}
      }
    }
    document.getElementById("partialNotice").hidden = !d.partial;
    if (!d.partial) return;
    const totals = s => fmt(s.uv) + " UV · " + fmt(s.pv) + " PV";
    document.getElementById("bufferCounts").textContent = totals(d.summary);
    document.getElementById("bufferWhen").textContent = d.buffered_since_cst
      ? "自 " + d.buffered_since_cst + " 起暂存，按所选范围统计" : "仅限所选范围内已暂存的记录";
    document.getElementById("snapshotLabel").textContent = latest && latest.today_cst !== d.today_cst
      ? "上次完整快照 · 历史日期" : "上次完整快照";
    document.getElementById("snapshotCounts").textContent = latest ? totals(latest) : "暂无完整快照";
    document.getElementById("snapshotWhen").textContent = latest
      ? (latest.start_day_cst === latest.today_cst ? "" : latest.start_day_cst + " 至 ") +
        latest.now_cst + (count(latest.all_time_uv) && count(latest.all_time_pv)
          ? " · 累计 " + fmt(latest.all_time_uv) + " UV / " + fmt(latest.all_time_pv) + " PV" : " · 截至该时刻")
      : "此范围尚无完整数据，主库恢复后再查看。";
  }

  function renderQuota(q) {
    const box = document.getElementById("quota");
    box.hidden = !q || !count(q.reads) || !count(q.limit) || !q.limit;
    if (box.hidden) return;
    const estimated = q.source !== "account" || q.estimated;
    const exhausted = q.confirmed_limit || q.exhausted || q.level === "exhausted" || q.reads >= q.limit;
    const level = exhausted ? "exhausted" : q.level === "critical" ? "critical"
      : q.protected || q.reads >= 0.8 * q.limit || q.level === "warning" ? "warning" : "normal";
    const warnings = { normal: "", warning: " · 用量预警", critical: " · 即将用完", exhausted: " · 额度已用完" };
    box.className = "quota " + level;
    document.getElementById("quotaState").textContent = "D1 每日读取额度" +
      (q.protected && !exhausted ? " · 读取保护中" : warnings[level]);
    const meter = document.getElementById("quotaBar");
    meter.max = q.limit;
    meter.value = Math.min(q.reads, q.limit);
    const percent = Math.floor(q.reads * 1000 / q.limit) / 10;
    if (q.confirmed_limit) {
      meter.value = q.limit;
      document.getElementById("quotaValue").textContent = "已达 " + fmt(q.limit) + " 行上限";
      document.getElementById("quotaNote").textContent = "Cloudflare 已返回账户读取超限通知，正在暂存访问。预计 " +
        q.reset_cst + " 重置（北京时间），重置后约 1 分钟开始重试。";
      return;
    }
    document.getElementById("quotaValue").textContent =
      (estimated ? "至少 " : "") + fmt(q.reads) + " / " + fmt(q.limit) + " 行 (" + percent + "%)";
    const source = q.source === "account" ? "账户总用量" : "本站统计 Worker";
    const policy = count(q.report_cap)
      ? "达到 " + fmt(q.report_cap) + " 行时暂停重算报表，优先保障访问记录与订阅。"
      : "达到 80% 自动降频。";
    document.getElementById("quotaNote").textContent = source +
      (q.since_cst ? " 自 " + q.since_cst + " 起" : "") +
      (estimated ? "的估算下限，账户实际用量可能更高。" : "的读取行数。") + policy +
      (q.reset_cst ? " " + q.reset_cst + " 重置（北京时间）" : "");
  }

  function renderPaused(d) {
    const saved = latestSnapshot(d.range, readSummary(d.range), d.last_complete);
    document.getElementById("pausedSummary").textContent = saved
      ? "上次完整快照（" + (saved.start_day_cst === saved.today_cst ? "" : saved.start_day_cst + " 至 ") +
        saved.now_cst + " GMT+8） · " + fmt(saved.uv) + " UV · " + fmt(saved.pv) + " PV"
      : "所选范围暂无完整快照。额度重置后将自动重试。";
    document.getElementById("pausedLive").textContent = d.live_cst && count(d.realtime?.online_5m_uv)
      ? "截至 " + d.live_cst + "（北京时间），近 5 分钟活跃 " + fmt(d.realtime.online_5m_uv) +
        " 人，近 30 分钟活跃 " + fmt(d.realtime.online_30m_uv) + " 人。" : "";
    renderQuota(d.quota);
    document.getElementById("metaBots").textContent = "";
    document.getElementById("reportBody").hidden = true;
    document.getElementById("pausedNotice").hidden = false;
    meta.textContent = "读取保护中 · 保留额度用于记录访问和订阅";
    report.hidden = false;
  }

  function renderTimes(d) {
    const show = d.live_cst || d.counts_cst || d.detail_cst;
    document.getElementById("dataTimes").hidden = !show;
    const live = d.live_cst || d.now_cst;
    document.getElementById("feedWhen").textContent = "按北京时间倒序 · 截至 " + live;
    document.getElementById("onlineLabel").textContent = d.stale && !d.live_cst
      ? "快照前 5 分钟活跃" : "近 5 分钟活跃";
    if (!show) return;
    const clock = t => t.startsWith(d.today_cst + " ") ? t.slice(11) : t;
    document.getElementById("liveTime").textContent = clock(live);
    document.getElementById("countsTime").textContent = clock(d.counts_cst || d.now_cst);
    document.getElementById("detailTime").textContent = clock(d.detail_cst || d.now_cst) +
      (d.stale || d.quota?.protected ? " · 暂停重算" : d.range === "today" ? " · 至少间隔 10 分钟" : " · 至少间隔 15 分钟");
  }

  // Keep one in-flight request per range, including rapid A → B → A switches.
  async function loadData() {
    const range = curRange;
    if (document.visibilityState === "hidden" || pending.has(range)) return;
    clearTimeout(timer);
    pending.add(range);
    const interval = range === "today" ? 60 : 300;
    let delay = interval;
    let problem = "";
    pollLabel.textContent = "正在刷新…";
    try {
      const resp = await fetch("/stats/data?range=" + encodeURIComponent(range), {
        headers: { Authorization: "Bearer " + key },
        cache: "no-store",
        signal: globalThis.AbortSignal?.timeout?.(30000),
      });
      if (range !== curRange) return;
      if (resp.status === 401 || resp.status === 403) {
        report.hidden = true;
        lastTime = "";
        meta.textContent = "访问验证失败，请重新登录。";
        document.getElementById("metaBots").textContent = "";
        pollLabel.textContent = "已暂停刷新";
        delay = 0;
        return;
      }
      const d = await resp.json();
      if (range !== curRange) return;
      delay = Math.max(interval, Math.min(86400, Number(d?.retry_after_sec) || 0));
      if (d?.code === "report_paused" && d.range === range) {
        renderPaused(d);
        failures = 0;
        lastTime = "";
        pollLabel.textContent = delayText(delay) + "后检查";
        return;
      }
      if (!resp.ok || !d?.ok || d.range !== range) {
        if (d?.code === "db_quota") problem = "统计数据库额度已用完";
        if (d?.code === "db_unavailable") problem = "统计数据库暂时不可用";
        throw new Error("Invalid report");
      }

      document.getElementById("metaBots").textContent =
        "已自动过滤 " + d.summary.bots_filtered + " 次爬虫 / 自动化测试请求";

      document.getElementById("kOnline").textContent = fmt(d.realtime.online_5m_uv);
      document.getElementById("kOnlineSub").textContent = "近 30 分钟活跃 " + fmt(d.realtime.online_30m_uv) + " 人";

      renderGrowth(d);
      document.getElementById("kUv").textContent = d.summary.uv;
      document.getElementById("kUvSub").textContent =
        "新客 " + d.summary.new_uv + " · 回访 " + d.summary.returning_uv + " · 独立网络指纹 " + d.summary.ip_ua_uv;

      document.getElementById("kPv").textContent = d.summary.pv;
      document.getElementById("kPvSub").textContent = "人均浏览 " + d.summary.pv_per_uv + " 页";

      document.getElementById("kEng").textContent = d.summary.engage_rate + "%";
      document.getElementById("kEngSub").textContent =
        "停留 30 秒或互动 " + d.summary.engaged_uv + " 人 · " + d.summary.actions + " 次操作";

      document.getElementById("kAll").textContent = d.summary.all_time_uv;
      document.getElementById("kAllSub").textContent =
        "跨天回访老客 " + d.summary.loyal_uv + " · 有效邮箱登记 " + d.realtime.active_subscribers;
      const hasTotalPv = !d.partial && count(d.summary.all_time_pv);
      document.getElementById("kAllPv").textContent = hasTotalPv ? fmt(d.summary.all_time_pv) : "—";
      document.getElementById("kAllPvSub").textContent = hasTotalPv
        ? "按已保存的访客 ID 汇总，排除爬虫" : "累计浏览量暂不可用";

      if (d.partial) {
        document.getElementById("kUvSub").textContent = "历史恢复后区分新客与回访";
        document.getElementById("kAll").textContent = "—";
        document.getElementById("kAllSub").textContent = "累计访客与订阅暂不可用";
      }
      renderTrend(d.trend, d.range, d.stale ? d.today_cst : "");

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
        tbody.innerHTML = '<tr><td colspan="6" class="empty">当前统计范围内暂未记录到访客</td></tr>';
      } else {
        tbody.innerHTML = d.recent_feed.map((f) => {
          const passive = (f.event === "watch_updates" || f.event === "engage") && ${JSON.stringify(updateViews)}.includes(f.target) ? "看到跟进"
            : (f.event === "tool_use" || f.event === "engage") && ${JSON.stringify(coverageViews)}.includes(f.target) ? "看到对读入口"
            : (f.event === "tool_use" || f.event === "engage") && f.target === "dedup_play_preview" ? "看到自动预览" : "";
          const evLabel = passive || EVENT_LABELS[f.event] || f.event;
          const evCls = f.event === "pv" ? "pv" : passive || f.event === "engage" || f.event.startsWith("star_") ? "" : "act";
          const targetTxt = f.target ? ' · <strong>' + esc(f.target) + '</strong>' : (f.path && f.path !== "/" ? ' · <span>' + esc(f.path) + '</span>' : "");
          const geoTxt = (COUNTRY_MAP[f.country] || f.country || "未知") + (f.city ? " · " + f.city : "");
          const retBadge = d.partial ? "" : f.returning ? '<span class="badge-ret">回访</span>' : '<span class="badge-new">新客</span>';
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
      renderQuota(d.quota);
      renderSnapshot(d);
      renderTimes(d);
      lastTime = d.now_cst;
      document.getElementById("pausedNotice").hidden = true;
      document.getElementById("reportBody").hidden = false;
      report.hidden = false;
      failures = 0;
      const period = d.range === "today" ? d.today_cst : d.start_day_cst + " 至 " + d.today_cst;
      meta.textContent = "统计范围 " + period + "（北京时间）" +
        (d.stale ? " · 缓存数据截至 " + lastTime : d.live_cst ? "" : " · 最后更新 " + lastTime);
      if (d.partial) {
        meta.textContent = "临时统计 · 主库暂不可用" +
          (d.buffered_since_cst ? "，自 " + d.buffered_since_cst + " 起暂存" : "") +
          " · 活跃更新于 " + (d.live_cst || lastTime) + " (GMT+8)";
      }
      pollLabel.textContent = d.stale ? delayText(delay) + "后检查" :
        "每 " + delayText(delay) + (d.partial ? "刷新" : "更新活跃人数");
    } catch {
      if (range !== curRange) return;
      delay = Math.max(delay, Math.min(1800, interval * 2 ** ++failures));
      pollLabel.textContent = delayText(delay) + "后重试";
      const cached = snapshots.get(range) || readSummary(range);
      meta.textContent = (problem || "访客统计加载失败") +
        (lastTime ? "，保留上次数据（" + lastTime + " GMT+8）" : "，稍后将自动重试。");
      if (!lastTime && cached) {
        meta.textContent += " 上次完整快照（截至 " + cached.now_cst + " GMT+8） · " +
          fmt(cached.uv) + " UV · " + fmt(cached.pv) + " PV";
      }
    } finally {
      pending.delete(range);
      if (range === curRange && delay && document.visibilityState !== "hidden") {
        timer = setTimeout(loadData, delay * 1000);
      }
    }
  }

  document.getElementById("rangeSeg").addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-range]");
    if (!btn) return;
    if (curRange !== btn.dataset.range) {
      clearTimeout(timer);
      curRange = btn.dataset.range;
      report.hidden = true;
      failures = 0;
      lastTime = "";
      meta.textContent = "正在加载所选范围…";
      document.getElementById("metaBots").textContent = "";
      pollLabel.textContent = "正在刷新…";
    }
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

  document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (document.visibilityState === "visible") loadData();
  });
  loadData();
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
