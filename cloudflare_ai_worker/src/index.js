/**
 * Signal Brief Inline AI Analyst Worker (Cloudflare Workers AI + KV Cache + Rate Limit).
 *
 * Endpoints:
 *   GET  /health -> Service status & binding readiness
 *   POST /ask    -> Streaming SSE deep Q&A for any Signal Brief story (KV cached 24h)
 *
 * Security & Cost Controls:
 *   - Strict CORS origin allowlist
 *   - Deterministic SHA-256 KV cache (same story + question shared across all readers in <20ms)
 *   - Per-IP hourly sliding rate limit on uncached generations
 *   - Optional DEEPSEEK_API_KEY secret (auto-falls back to free built-in Cloudflare Workers AI)
 */

const ALLOWED_ORIGINS = new Set([
  "https://signal-brief-e8i.pages.dev",
  "https://chengtang1205.github.io",
  "http://localhost:8000",
  "http://127.0.0.1:8000",
]);

function corsHeaders(origin, env) {
  const allowed = new Set(ALLOWED_ORIGINS);
  const extra = String((env && env.EXTRA_ALLOWED_ORIGINS) || "").split(",").map((s) => s.trim()).filter(Boolean);
  for (const o of extra) allowed.add(o);
  const allow = origin && allowed.has(origin) ? origin : "https://signal-brief-e8i.pages.dev";
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Expose-Headers": "X-Cache, X-Model",
    Vary: "Origin",
  };
}

async function sha256Hex(str) {
  const bytes = new TextEncoder().encode(str);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function cleanStr(val, maxLen) {
  return String(val ?? "").replace(/\s+/g, " ").trim().slice(0, maxLen);
}

export function buildMessages(payload) {
  const isEn = payload.lang === "en";
  if (payload.mode === "brief") {
    const sysPrompt = isEn
      ? "You are the Editor-in-Chief of Signal Brief. Based strictly on the curated high-signal global news items below, synthesize the main narrative, bullish/bearish divergences, and cross-sector implications in concise, authoritative English.\n" +
        "Requirements:\n" +
        "1. Keep the answer to 120-220 words; lead directly with the core takeaway with zero filler;\n" +
        "2. Use 3-4 crisp bullet points (starting with '• ') highlighting specific companies, assets, policies, and next catalysts to watch;\n" +
        "3. Never fabricate numbers or facts outside the provided list; do not output reasoning/thinking tags."
      : "你是《信号早报》AI 总编辑。请严格基于下面提供的同日/同频道全球高信号新闻清单，跨事件串联主线、提炼多空分化与产业链联动影响，用简体中文输出高密度分析。\n" +
        "输出要求：\n" +
        "1. 篇幅控制在 220~380 字，直奔核心判断，禁止寒暄废话；\n" +
        "2. 用 3~4 个简明分点（用「• 」开头），点明具体涉及的公司/资产/政策与后续风向标；\n" +
        "3. 严禁编造清单之外的数字或事实；不输出思考过程标签。";

    const ctxLines = isEn
      ? [
          `[Scope] ${payload.scope || payload.title || "Global High-Signal Briefing"}`,
          payload.digestSummary ? `[Current Overview] ${payload.digestSummary}` : "",
          "[Key Stories]",
          ...payload.contextList.map((line, i) => `${i + 1}. ${line}`),
          "",
          `[Reader Question] ${payload.question}`,
        ].filter(Boolean)
      : [
          `【分析范围】${payload.scope || payload.title || "全站高信号早报"}`,
          payload.digestSummary ? `【当前总览】${payload.digestSummary}` : "",
          "【核心新闻清单】",
          ...payload.contextList.map((line, i) => `${i + 1}. ${line}`),
          "",
          `【读者向总编提问】${payload.question}`,
        ].filter(Boolean);

    return [
      { role: "system", content: sysPrompt },
      { role: "user", content: ctxLines.join("\n") },
    ];
  }

  const sysPrompt = isEn
    ? "You are the Chief Industry & Investment Analyst at Signal Brief. Based strictly on the provided reporting, deliver a clear, direct, high-signal analysis in English.\n" +
      "Requirements:\n" +
      "1. Keep the answer to 100-180 words; lead directly with your conclusion with zero filler;\n" +
      "2. Use 3 crisp bullet points (starting with '• ') breaking down the core logic, winners/losers, and key metrics to watch next;\n" +
      "3. If specific figures are not disclosed in the report, explicitly note 'not yet disclosed' and never fabricate numbers; do not output reasoning/thinking tags."
    : "你是《信号早报》首席行业与投资分析师。请严格基于提供的新闻事实，用简体中文给出清晰、直接、高密度的深度回答。\n" +
      "输出要求：\n" +
      "1. 篇幅控制在 180~320 字，直奔结论，禁止废话寒暄；\n" +
      "2. 用 3 个简明分点（用「• 」开头）拆解核心逻辑、受益/受损方或后续关键观察指标；\n" +
      "3. 若新闻未披露具体数字，明确注明“尚待进一步披露”，严禁编造数据；不输出思考过程标签。";

  const ctxLines = isEn
    ? [
        `[Headline] ${payload.title}`,
        payload.titleOrig && payload.titleOrig !== payload.title ? `[Original Headline] ${payload.titleOrig}` : "",
        payload.source ? `[Source] ${payload.source}` : "",
        payload.impact ? `[Core Impact] ${payload.impact}` : "",
        payload.snippet ? `[Summary] ${payload.snippet}` : "",
        payload.bullets && payload.bullets.length ? `[Key Points] ${payload.bullets.join("; ")}` : "",
        "",
        `[Reader Question] ${payload.question}`,
      ].filter(Boolean)
    : [
        `【标题】${payload.title}`,
        payload.titleOrig && payload.titleOrig !== payload.title ? `【英文原标题】${payload.titleOrig}` : "",
        payload.source ? `【来源】${payload.source}` : "",
        payload.impact ? `【核心影响】${payload.impact}` : "",
        payload.snippet ? `【摘要】${payload.snippet}` : "",
        payload.bullets && payload.bullets.length ? `【要点】${payload.bullets.join("；")}` : "",
        "",
        `【读者追问】${payload.question}`,
      ].filter(Boolean);

  return [
    { role: "system", content: sysPrompt },
    { role: "user", content: ctxLines.join("\n") },
  ];
}

function extractDeltaFromSseJson(obj) {
  if (!obj || typeof obj !== "object") return "";
  if (typeof obj.response === "string") return obj.response;
  const choice = obj.choices && obj.choices[0];
  if (choice) {
    if (choice.delta && typeof choice.delta.content === "string") return choice.delta.content;
    if (choice.message && typeof choice.message.content === "string") return choice.message.content;
  }
  return "";
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, env);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    if (url.pathname === "/health") {
      return new Response(
        JSON.stringify({
          ok: true,
          service: "signal-brief-ai",
          modes: ["article", "brief"],
          has_ai: Boolean(env.AI),
          has_kv: Boolean(env.QA_CACHE),
          has_deepseek: Boolean(env.DEEPSEEK_API_KEY),
          model: env.DEEPSEEK_API_KEY ? "deepseek-chat" : env.AI_MODEL || "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        }),
        { status: 200, headers: { ...cors, "Content-Type": "application/json; charset=utf-8" } }
      );
    }

    if (url.pathname !== "/ask" || request.method !== "POST") {
      return new Response(JSON.stringify({ error: "Not Found" }), {
        status: 404,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return new Response(JSON.stringify({ error: "Invalid JSON body" }), {
        status: 400,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }

    const mode = body.mode === "brief" ? "brief" : "article";
    const lang = String(body.lang || "").toLowerCase().startsWith("en") ? "en" : "zh";
    const payload = {
      mode,
      lang,
      eventId: cleanStr(body.eventId, 64),
      scope: cleanStr(body.scope, 80),
      digestSummary: cleanStr(body.digestSummary, 320),
      contextList: Array.isArray(body.contextList)
        ? body.contextList.slice(0, 14).map((x) => cleanStr(x, 190)).filter(Boolean)
        : [],
      title: cleanStr(body.title, 220),
      titleOrig: cleanStr(body.titleOrig, 220),
      source: cleanStr(body.source, 60),
      impact: cleanStr(body.impact, 200),
      snippet: cleanStr(body.snippet, 420),
      bullets: Array.isArray(body.bullets) ? body.bullets.slice(0, 3).map((x) => cleanStr(x, 120)).filter(Boolean) : [],
      question: cleanStr(body.question, 160),
    };

    if (mode === "brief") {
      if (!payload.contextList.length || !payload.question) {
        return new Response(JSON.stringify({ error: "Missing contextList or question" }), {
          status: 400,
          headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
        });
      }
    } else if (!payload.title || !payload.question) {
      return new Response(JSON.stringify({ error: "Missing title or question" }), {
        status: 400,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }

    // 1. Check KV Cache first (shared across all readers, instant <20ms, bypasses rate limit!)
    const cacheSeed = `${mode}|${payload.lang}|${payload.eventId || payload.scope || payload.title}|${payload.question.toLowerCase()}`;
    const cacheKey = `qa:v1:${(await sha256Hex(cacheSeed)).slice(0, 28)}`;

    if (env.QA_CACHE) {
      try {
        const cachedText = await env.QA_CACHE.get(cacheKey);
        if (cachedText) {
          console.log(JSON.stringify({ event: "qa_cache_hit", key: cacheKey, chars: cachedText.length }));
          const sse = `data: ${JSON.stringify({ delta: cachedText, cached: true })}\n\ndata: [DONE]\n\n`;
          return new Response(sse, {
            status: 200,
            headers: {
              ...cors,
              "Content-Type": "text/event-stream; charset=utf-8",
              "Cache-Control": "no-store",
              "X-Cache": "HIT",
            },
          });
        }
      } catch (err) {
        console.log(JSON.stringify({ event: "kv_get_err", message: String(err) }));
      }
    }

    // 2. Per-IP sliding hourly rate limit on uncached generations
    const ip = request.headers.get("CF-Connecting-IP") || "anon";
    const hourSlot = Math.floor(Date.now() / 3600000);
    const limitPerHour = Number(env.RATE_LIMIT_PER_HOUR || 25);
    if (env.QA_CACHE) {
      try {
        const rlKey = `rl:${(await sha256Hex(ip)).slice(0, 16)}:${hourSlot}`;
        const curCnt = Number((await env.QA_CACHE.get(rlKey)) || "0");
        if (curCnt >= limitPerHour) {
          console.log(JSON.stringify({ event: "rate_limited", count: curCnt }));
          const rlMsg =
            payload.lang === "en"
              ? "Hourly AI Q&A limit reached. Please try again later or open an external AI link below."
              : "本小时 AI 深度追问次数已达上限，请稍后再试或使用下方外链提问。";
          return new Response(
            JSON.stringify({ error: rlMsg }),
            { status: 429, headers: { ...cors, "Content-Type": "application/json; charset=utf-8" } }
          );
        }
        ctx.waitUntil(env.QA_CACHE.put(rlKey, String(curCnt + 1), { expirationTtl: 3900 }));
      } catch (err) {
        console.log(JSON.stringify({ event: "rl_err", message: String(err) }));
      }
    }

    // 3. Call Upstream Streaming LLM (DeepSeek if secret configured, else Cloudflare Workers AI)
    const messages = buildMessages(payload);
    let upstreamStream = null;
    let usedModel = "";

    const maxTok = mode === "brief" ? 680 : 520;
    try {
      if (env.DEEPSEEK_API_KEY) {
        usedModel = "deepseek-chat";
        const resp = await fetch("https://api.deepseek.com/chat/completions", {
          method: "POST",
          headers: {
            Authorization: `Bearer ${env.DEEPSEEK_API_KEY}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ model: "deepseek-chat", messages, temperature: 0.3, max_tokens: maxTok, stream: true }),
        });
        if (!resp.ok || !resp.body) throw new Error(`DeepSeek HTTP ${resp.status}`);
        upstreamStream = resp.body;
      } else if (env.AI) {
        const primary = env.AI_MODEL || "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
        const fallback = env.AI_FALLBACK_MODEL || "@cf/google/gemma-4-26b-a4b-it";
        try {
          usedModel = primary;
          upstreamStream = await env.AI.run(primary, {
            messages,
            max_tokens: maxTok,
            temperature: 0.35,
            stream: true,
          });
        } catch (primaryErr) {
          console.log(JSON.stringify({ event: "primary_ai_err", model: primary, err: String(primaryErr) }));
          usedModel = fallback;
          upstreamStream = await env.AI.run(fallback, {
            messages,
            max_tokens: maxTok,
            temperature: 0.35,
            stream: true,
          });
        }
      } else {
        return new Response(JSON.stringify({ error: "AI backend not configured" }), {
          status: 503,
          headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
        });
      }
    } catch (err) {
      console.log(JSON.stringify({ event: "upstream_ai_fail", err: String(err) }));
      const failMsg =
        payload.lang === "en"
          ? "AI analyst is temporarily busy. Please try again shortly."
          : "AI 思考通道暂忙，请稍后重试或使用外链追问。";
      return new Response(JSON.stringify({ error: failMsg }), {
        status: 502,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }

    // 4. Stream normalized SSE deltas to client & save bounded result to KV via ctx.waitUntil
    const { readable, writable } = new TransformStream();
    const writer = writable.getWriter();
    const enc = new TextEncoder();
    const dec = new TextDecoder();

    ctx.waitUntil(
      (async () => {
        const reader = upstreamStream.getReader();
        let lineBuf = "";
        let fullAnswer = "";
        let inThink = false;

        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            lineBuf += dec.decode(value, { stream: true });
            const lines = lineBuf.split("\n");
            lineBuf = lines.pop() || "";

            for (const rawLine of lines) {
              const line = rawLine.trim();
              if (!line.startsWith("data:")) continue;
              const dataStr = line.slice(5).trim();
              if (!dataStr || dataStr === "[DONE]") continue;
              try {
                const parsed = JSON.parse(dataStr);
                let delta = extractDeltaFromSseJson(parsed);
                if (!delta) continue;
                // Strip optional reasoning <think>...</think> tags transparently
                if (delta.includes("<think>")) {
                  inThink = true;
                  delta = delta.split("<think>")[0];
                }
                if (inThink) {
                  if (delta.includes("</think>")) {
                    inThink = false;
                    delta = delta.split("</think>").slice(1).join("");
                  } else {
                    continue;
                  }
                }
                if (delta) {
                  if (fullAnswer.length < 4000) fullAnswer += delta;
                  await writer.write(enc.encode(`data: ${JSON.stringify({ delta })}\n\n`));
                }
              } catch {
                // Ignore partial/non-JSON comment lines
              }
            }
          }
          await writer.write(enc.encode("data: [DONE]\n\n"));
        } catch (streamErr) {
          console.log(JSON.stringify({ event: "stream_err", err: String(streamErr) }));
        } finally {
          await writer.close();
          const cleaned = fullAnswer.trim();
          if (env.QA_CACHE && cleaned.length >= 24) {
            try {
              await env.QA_CACHE.put(cacheKey, cleaned, { expirationTtl: 86400 });
              console.log(JSON.stringify({ event: "qa_cache_store", model: usedModel, chars: cleaned.length }));
            } catch (kvErr) {
              console.log(JSON.stringify({ event: "kv_put_err", err: String(kvErr) }));
            }
          }
        }
      })()
    );

    return new Response(readable, {
      status: 200,
      headers: {
        ...cors,
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Cache": "MISS",
        "X-Model": usedModel,
      },
    });
  },
};
