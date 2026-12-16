/**
 * Signal Brief Daily Newsletter, Subscription & First-Party Analytics Worker
 * (Cloudflare D1 + Resend + Cron 08:00 GMT+8).
 *
 * Endpoints:
 *   GET  /health               -> Service readiness & active subscriber count
 *   POST /subscribe            -> Subscribe or update topic preferences in Cloudflare D1
 *   GET  /unsubscribe?token=.. -> One-click unsubscribe confirmation page
 *   GET  /preview              -> Live responsive HTML preview of today's Morning Brief email
 *   POST /send-digest          -> Admin-authenticated manual dispatch (requires ADMIN_DISPATCH_TOKEN)
 *   POST /pulse                -> First-party privacy-preserving telemetry beacon (anti-adblock)
 *   GET  /stats                -> Private real-time UV/PV & behavior cockpit (requires STATS_ADMIN_KEY)
 *   GET  /stats/data           -> Protected JSON metrics API for /stats (requires STATS_ADMIN_KEY)
 *
 * Scheduled Cron:
 *   0 0 * * * (08:00 GMT+8)    -> Sends Morning Brief email via Resend & prunes >90d analytics logs
 */

export { RadarBuffer } from "./radar.js";

import {
  handlePulse,
  handleStatsData,
  handleStatsPage,
  pruneOldAnalytics,
  verifySecret,
} from "./analytics.js";

const VALID_TOPICS = new Set([
  "finance", "ai_tech", "ev_auto", "dev_sec", "startup", "world",
  "science", "crypto", "cn", "gadgets", "gaming", "health", "sports",
]);

const TOPIC_LABELS = {
  finance: "金融宏观", ai_tech: "AI科技", ev_auto: "新能源智驾", dev_sec: "开发安全",
  startup: "创投出海", world: "全球要闻", science: "科学医药", crypto: "Web3加密",
  cn: "中文商业", gadgets: "数码效率", gaming: "游戏影音", health: "健康长寿", sports: "体育焦点",
};

const EMAIL_RE = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$/i;

function getAllowedOrigins(env) {
  const set = new Set([
    "https://signal-brief-e8i.pages.dev",
    "https://chengtang1205.github.io",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
  ]);
  const siteUrl = String(env.SITE_BASE_URL || "").trim();
  if (siteUrl) {
    try { set.add(new URL(siteUrl).origin); } catch {}
  }
  const extra = String(env.EXTRA_ALLOWED_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean);
  for (const o of extra) set.add(o);
  return set;
}

function corsHeaders(origin, env) {
  const allowed = getAllowedOrigins(env);
  const fallback = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");
  const allow = origin && allowed.has(origin) ? origin : fallback;
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    Vary: "Origin",
  };
}

function jsonResp(data, status, cors) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });
}

function escHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function randomTokenHex(byteLen = 20) {
  const arr = new Uint8Array(byteLen);
  crypto.getRandomValues(arr);
  return [...arr].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function sanitizeTopics(raw) {
  if (!raw || raw === "all") return "all";
  const arr = Array.isArray(raw) ? raw : String(raw).split(",");
  const picked = [...new Set(arr.map((t) => String(t || "").trim()).filter((t) => VALID_TOPICS.has(t)))];
  return picked.length ? picked.join(",") : "all";
}

function pickEventsForSubscriber(events, topicsStr, limit = 6) {
  const all = Array.isArray(events) ? events : [];
  if (!topicsStr || topicsStr === "all") return all.slice(0, limit);
  const fav = new Set(topicsStr.split(",").filter(Boolean));
  const preferred = all.filter((e) => fav.has(e.category));
  const rest = all.filter((e) => !fav.has(e.category));
  return [...preferred.slice(0, limit), ...rest].slice(0, limit);
}

function renderEmailHtml(payload, { siteBase, unsubUrl, topicsStr = "all" }) {
  const base = String(siteBase || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");
  const dateStr = payload.date || new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
  const dig = payload.daily_digest || {};
  const headline = dig.headline || "今日全球高信号热点早报";
  const summary = dig.summary || "每 30 分钟聚合全球 116 个一手信源，去重降噪与中英精译。";
  const mkt = (payload.market_ticker || []).slice(0, 4);
  const topEvents = pickEventsForSubscriber(payload.events || [], topicsStr, 6);
  const calendar = (payload.upcoming_calendar || []).slice(0, 4);
  const dailyUrl = `${base}/daily/${dateStr}.html`;

  const mktCells = mkt.length
    ? `<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border-collapse:separate;border-spacing:6px 0;">
        <tr>
          ${mkt
            .map((m) => {
              const up = Number(m.pct || 0) >= 0;
              const col = up ? "#dc2626" : "#15803d";
              return `<td style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 8px;text-align:center;">
                <div style="font-size:11px;color:#64748b;font-weight:700;">${escHtml(m.label)}</div>
                <div style="font-size:14px;color:${col};font-weight:800;margin-top:3px;">${up ? "▲" : "▼"}${Math.abs(Number(m.pct || 0)).toFixed(2)}%</div>
              </td>`;
            })
            .join("")}
        </tr>
      </table>`
    : "";

  const eventCards = topEvents
    .map((ev, idx) => {
      const title = (ev.lang === "en" && ev.title_zh) ? ev.title_zh : ev.title;
      const catName = TOPIC_LABELS[ev.category] || ev.category || "焦点";
      const hotBadge = (ev.count || 1) >= 2 ? ` · 🔥 ${ev.count}篇共振` : "";
      const impactHtml = ev.impact_zh
        ? `<div style="margin:8px 0 0;padding:8px 10px;background:#f0f9ff;border-left:3px solid #0284c7;border-radius:6px;font-size:13px;color:#0f172a;line-height:1.55;"><strong>💡 核心影响：</strong>${escHtml(ev.impact_zh)}</div>`
        : "";
      const angleHtml = ev.angles_zh
        ? `<div style="margin:6px 0 0;padding:7px 10px;background:#faf5ff;border-left:3px solid #9333ea;border-radius:6px;font-size:12.5px;color:#3b0764;line-height:1.5;"><strong>⚖️ 视角对比：</strong>${escHtml(ev.angles_zh)}</div>`
        : "";
      return `
        <div style="padding:14px 16px;margin-bottom:12px;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;">
          <div style="font-size:11.5px;color:#64748b;margin-bottom:5px;">
            <span style="display:inline-block;background:#e0f2fe;color:#0369a1;padding:1px 7px;border-radius:99px;font-weight:700;">${escHtml(catName)}</span>
            <span style="margin-left:6px;font-weight:700;color:#334155;">${escHtml(ev.source)}</span>
            <span>${escHtml(hotBadge)}</span>
          </div>
          <div style="font-size:16px;font-weight:800;line-height:1.45;margin:0;">
            <a href="${escHtml(ev.url || base)}" style="color:#0f172a;text-decoration:none;">${idx + 1}. ${escHtml(title)} ↗</a>
          </div>
          ${impactHtml}
          ${angleHtml}
        </div>
      `;
    })
    .join("");

  const calHtml = calendar.length
    ? `<div style="margin:18px 0;padding:14px 16px;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;">
        <div style="font-size:14px;font-weight:900;color:#0f172a;margin-bottom:10px;">📅 近期重磅催化日程</div>
        ${calendar
          .map(
            (c) => `<div style="padding:6px 0;border-top:1px dashed #e2e8f0;font-size:13px;line-height:1.5;">
              <span style="display:inline-block;background:#fef3c7;color:#b45309;font-weight:800;font-size:11px;padding:1px 6px;border-radius:4px;margin-right:6px;">${escHtml(c.date || "近期")}</span>
              <strong style="color:#0f172a;">[${escHtml(c.tag || "焦点")}] ${escHtml(c.title)}</strong>
              ${c.impact ? `<div style="font-size:12px;color:#64748b;margin-top:2px;">${escHtml(c.impact)}</div>` : ""}
            </div>`
          )
          .join("")}
      </div>`
    : "";

  const topicNote =
    topicsStr && topicsStr !== "all"
      ? `定制关注：${topicsStr.split(",").map((t) => TOPIC_LABELS[t] || t).join(" · ")}`
      : "全 13 板块综合高信号精选";

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>⚡ 信号早报 · ${escHtml(dateStr)} | ${escHtml(headline)}</title>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;">
          <tr>
            <td style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);border-radius:16px;padding:24px 22px;color:#f8fafc;">
              <div style="font-size:12px;font-weight:800;color:#38bdf8;letter-spacing:0.06em;">⚡ SIGNAL BRIEF · 信号早报</div>
              <h1 style="margin:8px 0 8px;font-size:22px;line-height:1.35;color:#ffffff;">${escHtml(headline)}</h1>
              <div style="font-size:12.5px;color:#94a3b8;">${escHtml(payload.generated_at || dateStr)} (GMT+8) · ${payload.feeds_ok || 116} 个全球一手源 · ${escHtml(topicNote)}</div>
            </td>
          </tr>
          <tr><td style="height:16px;"></td></tr>
          <tr><td>${mktCells}</td></tr>
          <tr>
            <td style="background:#e0f2fe;border:1px solid #bae6fd;border-radius:12px;padding:14px 16px;">
              <div style="font-size:13px;font-weight:900;color:#0369a1;margin-bottom:6px;">🧠 AI 主编 60 秒总览</div>
              <div style="font-size:14px;line-height:1.7;color:#0f172a;">${escHtml(summary)}</div>
            </td>
          </tr>
          <tr><td style="height:16px;"></td></tr>
          <tr>
            <td>
              <div style="font-size:14px;font-weight:900;color:#0f172a;margin:0 0 10px 2px;">🔥 今日高信号必读（共 ${topEvents.length} 条）</div>
              ${eventCards}
            </td>
          </tr>
          <tr><td>${calHtml}</td></tr>
          <tr>
            <td align="center" style="padding:10px 0 18px;">
              <a href="${escHtml(base)}/" style="display:inline-block;background:#0284c7;color:#ffffff;font-weight:800;font-size:14px;padding:12px 24px;border-radius:10px;text-decoration:none;margin:4px;">⚡ 打开交互版早报 & 站内 AI 追问</a>
              <a href="${escHtml(dailyUrl)}" style="display:inline-block;background:#ffffff;color:#0f172a;border:1px solid #cbd5e1;font-weight:700;font-size:13px;padding:11px 18px;border-radius:10px;text-decoration:none;margin:4px;">📚 今日静态日刊归档</a>
            </td>
          </tr>
          <tr>
            <td style="text-align:center;font-size:12px;color:#64748b;padding:14px 10px;border-top:1px solid #e2e8f0;line-height:1.7;">
              你收到这封邮件是因为你在 <a href="${escHtml(base)}/" style="color:#0284c7;">信号早报</a> 订阅了每日 08:00 中文晨报。<br />
              无需回复此邮件 · <a href="${escHtml(unsubUrl)}" style="color:#64748b;text-decoration:underline;">一键退订每日晨报</a>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>`;
}

async function sendResendEmail(env, { to, subject, html }) {
  const apiKey = String(env.RESEND_API_KEY || "").trim();
  if (!apiKey) return { ok: false, skipped: true, error: "RESEND_API_KEY not configured" };
  const from = String(env.FROM_EMAIL || "信号早报 <brief@resend.dev>").trim();
  const resp = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ from, to: [to], subject, html }),
  });
  if (!resp.ok) {
    const errText = await resp.text().catch(() => "");
    return { ok: false, status: resp.status, error: errText.slice(0, 200) };
  }
  const j = await resp.json().catch(() => ({}));
  return { ok: true, id: j.id || "" };
}

async function fetchLatestBrief(env) {
  const base = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");
  const r = await fetch(`${base}/data/latest.json?_cb=${Date.now()}`, { cf: { cacheTtl: 60 } });
  if (!r.ok) throw new Error(`Failed to fetch latest.json (${r.status})`);
  return await r.json();
}

function scheduledSubscriptionOrigin(env) {
  // A cron trigger has no request URL from which to build unsubscribe links.
  const configured = String(env.SUBSCRIBE_ORIGIN || env.SIGNAL_SUBSCRIBE_URL || "").trim();
  if (configured) {
    try {
      const url = new URL(configured);
      if (url.protocol === "https:" && !url.username && !url.password) return url.origin;
    } catch {
      return null;
    }
    return null;
  }
  const site = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");
  return site === "https://signal-brief-e8i.pages.dev"
    ? "https://signal-brief-subscribe.signal-brief-ctang.workers.dev"
    : null;
}

async function dispatchMorningDigest(env, workerOrigin, { force = false } = {}) {
  const apiKey = String(env.RESEND_API_KEY || "").trim();
  if (!apiKey) {
    console.log(JSON.stringify({ event: "digest_skipped", reason: "RESEND_API_KEY not set" }));
    return { ok: true, skipped: true, sent: 0, failed: 0, reason: "RESEND_API_KEY not configured" };
  }
  if (!workerOrigin) {
    const reason = "Configure SIGNAL_SUBSCRIBE_URL or SUBSCRIBE_ORIGIN for scheduled email";
    console.log(JSON.stringify({ event: "digest_skipped", reason }));
    return { ok: true, skipped: true, sent: 0, failed: 0, reason };
  }
  const payload = await fetchLatestBrief(env);
  const dateStr = payload.date || new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
  const headline = (payload.daily_digest && payload.daily_digest.headline) || "今日全球高信号热点早报";
  const subject = `⚡ 信号早报 · ${dateStr} | ${headline}`;
  const siteBase = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");

  const stmt = force
    ? env.DB.prepare("SELECT id, email, topics, unsub_token FROM subscribers WHERE status = 'active' ORDER BY id ASC LIMIT 200")
    : env.DB.prepare("SELECT id, email, topics, unsub_token FROM subscribers WHERE status = 'active' AND (last_sent_date IS NULL OR last_sent_date != ?) ORDER BY id ASC LIMIT 200").bind(dateStr);

  const { results } = await stmt.all();
  const subs = results || [];
  let sent = 0;
  let failed = 0;

  for (const sub of subs) {
    const unsubUrl = `${workerOrigin}/unsubscribe?token=${encodeURIComponent(sub.unsub_token)}`;
    const html = renderEmailHtml(payload, { siteBase, unsubUrl, topicsStr: sub.topics || "all" });
    const res = await sendResendEmail(env, { to: sub.email, subject, html });
    if (res.ok) {
      sent++;
      await env.DB.prepare("UPDATE subscribers SET last_sent_date = ?, updated_at = datetime('now') WHERE id = ?")
        .bind(dateStr, sub.id)
        .run();
    } else {
      failed++;
      console.log(JSON.stringify({ event: "resend_fail", sub_id: sub.id, err: res.error }));
    }
  }

  await env.DB.prepare("INSERT INTO send_logs (send_date, sent_count, failed_count, provider) VALUES (?, ?, ?, 'resend')")
    .bind(dateStr, sent, failed)
    .run();

  console.log(JSON.stringify({ event: "digest_dispatched", date: dateStr, sent, failed, total: subs.length }));
  return { ok: true, date: dateStr, sent, failed, total: subs.length };
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, env);
    const siteBase = String(env.SITE_BASE_URL || "https://signal-brief-e8i.pages.dev").replace(/\/$/, "");

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    if (url.pathname === "/pulse" && request.method === "POST") {
      return handlePulse(request, env, cors, getAllowedOrigins(env));
    }

    if (url.pathname === "/stats" && request.method === "GET") {
      return handleStatsPage(request, env, url);
    }

    if (url.pathname === "/stats/data" && request.method === "GET") {
      return handleStatsData(request, env, url);
    }

    if (url.pathname === "/health") {
      let activeCount = null;
      try {
        const row = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM subscribers WHERE status = 'active'").first();
        activeCount = Number((row && row.cnt) || 0);
      } catch (err) {
        console.warn("health_db_unavailable");
      }
      return jsonResp(
        {
          ok: activeCount !== null,
          service: "signal-brief-subscribe",
          db_available: activeCount !== null,
          has_radar_buffer: Boolean(env.RADAR),
          has_db: Boolean(env.DB),
          has_resend: Boolean(env.RESEND_API_KEY),
          has_stats: Boolean(env.STATS_ADMIN_KEY),
          active_subscribers: activeCount,
          site_base_url: siteBase,
          cron_schedule: "0 0 * * * (08:00 GMT+8)",
        },
        200,
        cors
      );
    }

    if (url.pathname === "/preview" && request.method === "GET") {
      try {
        const payload = await fetchLatestBrief(env);
        const topics = sanitizeTopics(url.searchParams.get("topics") || "all");
        const html = renderEmailHtml(payload, {
          siteBase,
          unsubUrl: `${url.origin}/unsubscribe?token=demo-preview`,
          topicsStr: topics,
        });
        return new Response(html, {
          status: 200,
          headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=120" },
        });
      } catch (err) {
        return new Response(`预览加载失败：${escHtml(String(err))}`, {
          status: 502,
          headers: { "Content-Type": "text/plain; charset=utf-8" },
        });
      }
    }

    if (url.pathname === "/subscribe" && request.method === "POST") {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResp({ ok: false, error: "请求格式错误，请重试" }, 400, cors);
      }
      const email = String(body.email || "").trim().toLowerCase();
      if (!email || email.length > 160 || !EMAIL_RE.test(email)) {
        return jsonResp({ ok: false, error: "请输入有效的电子邮箱地址" }, 400, cors);
      }
      const topics = sanitizeTopics(body.topics);
      const lang = ["bi", "zh", "orig"].includes(body.lang) ? body.lang : "bi";
      const source = String(body.source || "web").trim().slice(0, 32) || "web";

      try {
        const existing = await env.DB.prepare("SELECT id, status, unsub_token FROM subscribers WHERE email = ?")
          .bind(email)
          .first();

        let statusTag = "subscribed";
        let unsubToken = "";
        if (existing) {
          unsubToken = existing.unsub_token;
          statusTag = existing.status === "active" ? "updated" : "resubscribed";
          await env.DB.prepare(
            "UPDATE subscribers SET topics = ?, lang = ?, status = 'active', updated_at = datetime('now') WHERE id = ?"
          )
            .bind(topics, lang, existing.id)
            .run();
        } else {
          unsubToken = randomTokenHex(20);
          await env.DB.prepare(
            "INSERT INTO subscribers (email, topics, lang, status, unsub_token, source) VALUES (?, ?, ?, 'active', ?, ?)"
          )
            .bind(email, topics, lang, unsubToken, source)
            .run();
        }

        const cntRow = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM subscribers WHERE status = 'active'").first();
        const activeCount = Number((cntRow && cntRow.cnt) || 0);

        let welcomeQueued = false;
        if (env.RESEND_API_KEY && statusTag !== "updated") {
          welcomeQueued = true;
          ctx.waitUntil(
            (async () => {
              try {
                const payload = await fetchLatestBrief(env);
                const unsubUrl = `${url.origin}/unsubscribe?token=${encodeURIComponent(unsubToken)}`;
                const html = renderEmailHtml(payload, { siteBase, unsubUrl, topicsStr: topics });
                await sendResendEmail(env, {
                  to: email,
                  subject: `⚡ 欢迎订阅信号早报 · 这是今天的全球高信号晨报`,
                  html,
                });
              } catch (e) {
                console.log(JSON.stringify({ event: "welcome_email_err", err: String(e) }));
              }
            })()
          );
        }

        return jsonResp(
          {
            ok: true,
            status: statusTag,
            topics,
            active_subscribers: activeCount,
            welcome_sent: welcomeQueued,
            delivery_ready: Boolean(env.RESEND_API_KEY),
            message: !env.RESEND_API_KEY
              ? statusTag === "updated"
                ? "已更新优先订阅偏好！邮件发信通道上线后将每日 08:00 自动送达，期间可先订阅 RSS 或 Apple Podcasts 追更。"
                : "已登记进优先订阅名单！邮件发信通道上线后将自动开启每日 08:00 晨报，期间可先订阅 RSS 或 Apple Podcasts 追更。"
              : statusTag === "updated"
                ? "✅ 订阅偏好已更新！每日 08:00 (GMT+8) 准点送达。"
                : "✅ 订阅成功！已登记每日 08:00 (GMT+8) 信号早报邮件晨报。",
          },
          200,
          cors
        );
      } catch (err) {
        console.log(JSON.stringify({ event: "subscribe_err", err: String(err) }));
        return jsonResp({ ok: false, error: "订阅服务暂时繁忙，请稍后再试" }, 500, cors);
      }
    }

    if (url.pathname === "/unsubscribe" && request.method === "GET") {
      const token = String(url.searchParams.get("token") || "").trim();
      let msg = "链接无效或已完成退订。";
      if (token === "demo-preview") {
        msg = "当前为邮件预览演示链接，未对真实订阅状态做任何更改。";
      } else if (token && token.length >= 16) {
        try {
          const res = await env.DB.prepare(
            "UPDATE subscribers SET status = 'unsubscribed', updated_at = datetime('now') WHERE unsub_token = ?"
          )
            .bind(token)
            .run();
          if (res && res.meta && res.meta.changes > 0) {
            msg = "✅ 你已成功退订《信号早报》每日邮件晨报，后续将不再发送。随时欢迎回来重新订阅。";
          }
        } catch (err) {
          console.log(JSON.stringify({ event: "unsub_err", err: String(err) }));
        }
      }
      const html = `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" /><title>退订确认 · 信号早报</title></head>
      <body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#080d1a;color:#eef3fb;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;padding:20px;">
        <div style="max-width:460px;background:#10192e;border:1px solid #223052;border-radius:16px;padding:28px 24px;text-align:center;">
          <div style="font-size:32px;margin-bottom:10px;">⚡</div>
          <h1 style="margin:0 0 10px;font-size:20px;">信号早报 · 退订状态</h1>
          <p style="font-size:14px;line-height:1.7;color:#9fb0d0;margin:0 0 22px;">${escHtml(msg)}</p>
          <a href="${escHtml(siteBase)}/" style="display:inline-block;background:#38bdf8;color:#080d1a;font-weight:800;font-size:14px;padding:10px 22px;border-radius:10px;text-decoration:none;">返回信号早报首页</a>
        </div>
      </body></html>`;
      return new Response(html, { status: 200, headers: { "Content-Type": "text/html; charset=utf-8" } });
    }

    if (url.pathname === "/send-digest" && request.method === "POST") {
      const expected = String(env.ADMIN_DISPATCH_TOKEN || "").trim();
      const auth = request.headers.get("Authorization") || "";
      const provided = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
      const okAuth = await verifySecret(provided, expected);
      if (!okAuth) {
        return jsonResp({ ok: false, error: "Unauthorized" }, 401, cors);
      }
      const force = url.searchParams.get("force") === "1";
      const result = await dispatchMorningDigest(env, url.origin, { force });
      return jsonResp(result, 200, cors);
    }

    return jsonResp({ ok: false, error: "Not Found" }, 404, cors);
  },

  async scheduled(controller, env, ctx) {
    const workerOrigin = scheduledSubscriptionOrigin(env);
    ctx.waitUntil(
      Promise.all([
        dispatchMorningDigest(env, workerOrigin, { force: false }),
        pruneOldAnalytics(env, 90),
        // Use the existing daily schedule; no new route on the public Worker.
        env.RADAR && env.RADAR.get(env.RADAR.idFromName("analytics-v1"))
          .fetch("https://radar.internal/rollup", { method: "POST" })
          .catch(() => console.warn("radar_rollup_deferred")),
      ])
    );
  },
};
