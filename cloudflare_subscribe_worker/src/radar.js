import { eventFields, eventStatements, getCstParts, queryStats, quotaError } from "./analytics.js";

const DAY = 86400000;
const REPLAY = "CREATE TABLE IF NOT EXISTS radar_replay (stream TEXT PRIMARY KEY, last_id INTEGER NOT NULL)";
const STREAM = "analytics-v1";

const LIMIT = 5000000;
const epoch = ms => Math.floor(ms / DAY);

// Read counts are lower bounds. Only D1 knows about other clients and reads
// that failed without metadata. Local SQLite reads have a separate budget.
function rowsRead(results) {
  return (Array.isArray(results) ? results : [results])
    .reduce((n, r) => n + Number(r?.meta?.rows_read || 0), 0);
}

function interval(range, level, partial) {
  const base = range === "today" ? 60 : 300;
  if (partial || level === "normal") return base;
  return base * (level === "warning" ? 3 : 10);
}

function compact({ range, now_cst, today_cst, start_day_cst, summary }) {
  const { uv, pv, all_time_uv = null, all_time_pv = null } = summary;
  return { range, now_cst, today_cst, start_day_cst, uv, pv, all_time_uv, all_time_pv };
}

// Mirror only normalized analytics fields while D1 is unavailable. The private
// SQLite object has no subscription/email records and no public fetch route.
function localReports(sql) {
  return {
    reads: 0,
    prepare(text) {
      let params = [];
      const rows = () => {
        const result = sql.exec(text, ...params);
        const values = result.toArray();
        this.reads += Number(result.rowsRead || 0);
        return values;
      };
      return {
        bind(...values) { params = values; return this; },
        all: () => ({ results: rows() }),
        // Don't pretend to have historical visitor cohorts or subscribers.
        first: () => /\b(?:site_visitors|subscribers)\b/.test(text) ? null : rows()[0],
      };
    },
  };
}

// Count actual D1 scans, including temporary query results. Use measured cost
// to slow down expensive reports instead of repeatedly exhausting the account.
function metered(db) {
  return {
    reads: 0,
    prepare(text) {
      let stmt = db.prepare(text);
      const all = async () => {
        const result = await stmt.all();
        this.reads += rowsRead(result);
        return result;
      };
      return {
        bind(...values) { stmt = stmt.bind(...values); return this; },
        all, first: async () => (await all()).results[0] || null,
      };
    },
  };
}

export class RadarBuffer {
  constructor(ctx, env) {
    this.storage = ctx.storage;
    this.sql = ctx.storage.sql;
    this.db = env.DB;
    this.pending = new Map();
    this.hot = new Map(); // At most four reports, including oversized KV values.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS site_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ${eventFields.map(k => k + (k === "ts" || k === "is_bot" ? " INTEGER" : " TEXT") + " NOT NULL").join(",")},
      is_returning INTEGER NOT NULL DEFAULT 0, uncertain INTEGER NOT NULL DEFAULT 0)`);
    this.sql.exec("CREATE INDEX IF NOT EXISTS buffer_time ON site_events(ts, is_bot)");
    this.sql.exec("CREATE INDEX IF NOT EXISTS buffer_day ON site_events(day_cst, is_bot, event_type)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS outage (since INTEGER NOT NULL)");
    this.since = this.sql.exec("SELECT since FROM outage LIMIT 1").toArray()[0]?.since;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS radar_usage (
      id INTEGER PRIMARY KEY, day INTEGER, started INTEGER, reads INTEGER, exhausted INTEGER)`);
    this.usage = this.sql.exec("SELECT * FROM radar_usage WHERE id = 1").toArray()[0];
    this.sql.exec(`CREATE TABLE IF NOT EXISTS radar_complete (
      period TEXT PRIMARY KEY, captured INTEGER NOT NULL, summary TEXT NOT NULL)`);
    if (this.since && env.RADAR_BASELINE) this.importBaseline(env.RADAR_BASELINE);
  }

  // Optional operator-supplied, verified pre-installation counts. Never write
  // them to the event or visitor tables or add them to buffered counts.
  importBaseline(value) {
    try {
      const seed = JSON.parse(value);
      const at = seed.captured;
      if (!Number.isSafeInteger(at) || at <= 0 || at > this.since) return;
      const cst = getCstParts(at);
      for (const [range, days] of Object.entries({ today: 1, "7d": 7, "14d": 14, "30d": 30 })) {
        const pair = seed[range];
        if (!Array.isArray(pair) || pair.length !== 2 || !pair.every(n => Number.isSafeInteger(n) && n >= 0)) continue;
        this.saveComplete(at, { range, now_cst: cst.full, today_cst: cst.day,
          start_day_cst: getCstParts(at - (days - 1) * DAY).day, summary: { uv: pair[0], pv: pair[1] } });
      }
      const now = Date.now();
      if (epoch(this.since) === epoch(now) && seed.read_limit_utc === new Date(now).toISOString().slice(0, 10)) {
        this.record(0, true);
      }
    } catch { console.warn("radar_baseline_skipped"); }
  }

  saveComplete(at, data) {
    if (data.partial || data.stale) return;
    try {
      this.sql.exec(`INSERT INTO radar_complete (period, captured, summary) VALUES (?,?,?)
        ON CONFLICT(period) DO UPDATE SET captured = excluded.captured, summary = excluded.summary
        WHERE excluded.captured > captured`, data.range, at, JSON.stringify(compact(data)));
    } catch { console.warn("radar_history_skipped"); }
  }

  record(reads, exhausted = false) {
    const now = Date.now();
    if (this.usage?.day !== epoch(now)) {
      this.usage = { day: epoch(now), started: now, reads: 0, exhausted: 0 };
    }
    const u = this.usage;
    if (!reads && (!exhausted || u.exhausted)) return;
    u.reads += reads;
    u.exhausted ||= Number(exhausted);
    // Accounting failure must never cause a committed PV to be queued again.
    try {
      this.sql.exec("INSERT OR REPLACE INTO radar_usage VALUES (1,?,?,?,?)",
        u.day, u.started, u.reads, u.exhausted);
    } catch { console.warn("radar_meter_skipped"); }
  }

  quota() {
    this.record(0);
    const { day, started, reads, exhausted } = this.usage;
    const level = exhausted || reads >= LIMIT ? "exhausted" :
      reads >= LIMIT * 0.95 ? "critical" : reads >= LIMIT * 0.8 ? "warning" : "normal";
    return { limit: LIMIT, reads, source: "worker", estimated: true, level,
      exhausted: level === "exhausted", confirmed_limit: Boolean(exhausted),
      since_cst: getCstParts(started).full, reset_cst: getCstParts((day + 1) * DAY).full };
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/event" && request.method === "POST") {
      const e = await request.json();
      let uncertain = 0;
      if (!this.since) {
        try {
          const results = await this.db.batch(eventStatements(this.db, e));
          this.record(rowsRead(results));
          return new Response(null, { status: 204 });
        } catch (error) {
          uncertain = quotaError(error) ? 0 : 1;
          await this.pause(error, e.ts);
        }
      }
      this.sql.exec(`INSERT INTO site_events (${eventFields.join(",")}, uncertain)
        VALUES (${eventFields.map(() => "?").join(",")}, ?)`, ...eventFields.map(k => e[k]), uncertain);
      return new Response(null, { status: 204 });
    }
    const range = url.searchParams.get("range");
    if (url.pathname !== "/report" || !["today", "7d", "14d", "30d"].includes(range)) {
      return new Response(null, { status: 404 });
    }
    if (!this.pending.has(range)) {
      this.pending.set(range, this.report(range).finally(() => this.pending.delete(range)));
    }
    return Response.json(await this.pending.get(range));
  }

  async pause(error, now) {
    if (this.since) return;
    this.since = now;
    this.sql.exec("INSERT INTO outage VALUES (?)", now);
    await this.scheduleRetry(error);
  }

  async scheduleRetry(error) {
    const now = Date.now();
    const quota = quotaError(error);
    if (quota && /row[s ]+read|read[s ]+row|read limit/i.test(String(error))) this.record(0, true);
    console.warn(quota ? "radar_quota_buffering" : "radar_d1_retry");
    // D1 Free resets at 00:00 UTC. Leave a small margin for the daily reset.
    await this.storage.setAlarm(quota ? (Math.floor(now / DAY) + 1) * DAY + 60000 : now + 60000);
  }

  async report(range) {
    const key = "snapshot:" + range;
    let cached = this.hot.get(key);
    if (!cached) {
      try { cached = await this.storage.get(key); } catch { console.warn("radar_cache_miss"); }
    }
    const now = Date.now();
    const day = getCstParts(now).day;
    if (cached && cached.version !== 2 && !cached.since && cached.data?.summary) {
      this.saveComplete(cached.created, cached.data);
    }
    const reusable = cached?.version === 2 && cached.data.today_cst === day &&
      cached.since === (this.since || 0) && epoch(cached.checked) === epoch(now);
    const quota = this.quota();
    if (reusable) {
      // Re-evaluate the warning on cache hits, including D1 reads since the
      // last report. Manual refreshes and other tabs share this same gate.
      const wait = Math.max(cached.delay, interval(range, quota.level, this.since));
      const left = Math.ceil((cached.checked + wait * 1000 - now) / 1000);
      if (left > 0) return this.present(cached.data, quota, left, now);
    }
    let data, lastId, created = now;
    const budget = range === "today" ? 2000000 : 700000;
    const counted = metered(this.db);
    if (!this.since) {
      try {
        lastId = (await counted.prepare("SELECT MAX(id) AS id FROM site_events").first())?.id || 0;
        if (reusable && lastId === cached.lastId && now - cached.created < 900000) {
          // No new events. Only the rolling activity counts can change.
          const live = await counted.prepare(`SELECT
            COUNT(DISTINCT CASE WHEN ts >= ? THEN coalesce(nullif(client_id,''),visitor_hash) END) AS active5,
            COUNT(DISTINCT coalesce(nullif(client_id,''),visitor_hash)) AS active30
            FROM site_events WHERE ts >= ? AND is_bot = 0`).bind(now - 300000, now - 1800000).first();
          created = cached.created;
          data = { ...cached.data, realtime: { ...cached.data.realtime } };
          data.realtime.online_5m_uv = live.active5;
          data.realtime.online_30m_uv = live.active30;
          data.now_cst = getCstParts(now).full;
        } else {
          data = await queryStats(counted, range, now);
        }
      } catch (error) {
        await this.pause(error, now);
      } finally {
        this.record(counted.reads);
      }
    }
    let reads = counted.reads;
    if (this.since) {
      const since = this.since;
      const buffer = localReports(this.sql);
      data = await queryStats(buffer, range, now);
      if (this.since !== since) return this.report(range);
      reads = buffer.reads;
      data.partial = true;
      const start = getCstParts(since);
      data.buffered_since_cst = start.full;
      // Hours/days before the buffer opened are unknown, not zero traffic.
      for (const row of data.trend) {
        if (row.day ? row.day < start.day : day === start.day && row.label.slice(0, 2) < start.hour) {
          row.unknown = true;
          row.pv = row.uv = null;
        }
      }
      data.realtime.active_subscribers = null;
      for (const k of ["new_uv","returning_uv","all_time_uv","all_time_pv","loyal_uv"]) data.summary[k] = null;
      for (const row of data.recent_feed) row.returning = null;
      const previous = this.sql.exec("SELECT summary FROM radar_complete WHERE period = ?", range).toArray()[0];
      data.last_complete = previous ? JSON.parse(previous.summary) : null;
    } else {
      this.saveComplete(now, data);
    }
    const usage = this.quota();
    // Spend proportionally to the query cost. Above 80%, reserve half of
    // what's left for ingestion, recovery and other users of the account.
    let delay = Math.max(interval(range, usage.level, data.partial), Math.ceil(reads * 86400 / budget));
    if (!data.partial && usage.level !== "normal") {
      const secondsLeft = (DAY - now % DAY) / 1000;
      const available = Math.max(1, (LIMIT - usage.reads) * 0.5 * budget / 4100000);
      delay = Math.max(delay, Math.ceil(reads * secondsLeft / available));
    }
    const snapshot = { version: 2, since: this.since || 0, created, checked: now, lastId, delay, data };
    this.hot.set(key, snapshot);
    // Bound private KV values. A cache write must not cause a second DB read.
    if (new TextEncoder().encode(JSON.stringify(snapshot)).length < 120000) {
      try { await this.storage.put(key, snapshot); } catch { console.warn("radar_snapshot_skipped"); }
    }
    return this.present(data, usage, delay, now);
  }

  present(data, quota, delay, now) {
    // Don't carry a backoff through either a UTC quota reset or local midnight.
    const boundary = Math.min(DAY - now % DAY, DAY - (now + 8 * 3600000) % DAY);
    return { ...data, quota, retry_after_sec: Math.min(delay, Math.ceil(boundary / 1000)) };
  }

  async alarm() {
    if (!this.since) return;
    const counted = metered(this.db);
    try {
      // The checkpoint commits in the same D1 transaction as visitor counters
      // and events. Alarm retries after an ambiguous commit are idempotent.
      counted.reads += rowsRead(await this.db.prepare(REPLAY).run());
      const done = await counted.prepare("SELECT last_id FROM radar_replay WHERE stream = ?").bind(STREAM).first();
      const batch = this.sql.exec("SELECT * FROM site_events WHERE id > ? ORDER BY id LIMIT 12",
        done?.last_id || 0).toArray();
      if (batch.length) {
        const statements = [];
        for (const e of batch) {
          // The initial direct write can commit but lose its reply. Check the
          // original timestamp and all normalized fields only on ambiguous errors.
          if (e.uncertain) {
            const existing = await counted.prepare(`SELECT id FROM site_events
              WHERE ${eventFields.map(k => k + " = ?").join(" AND ")} LIMIT 1`)
              .bind(...eventFields.map(k => e[k])).first();
            if (existing) continue;
          }
          statements.push(...eventStatements(this.db, e));
        }
        statements.push(this.db.prepare("INSERT OR REPLACE INTO radar_replay VALUES (?,?)")
          .bind(STREAM, batch.at(-1).id));
        counted.reads += rowsRead(await this.db.batch(statements));
        await this.storage.setAlarm(Date.now() + 1000);
        return;
      }
      // No await between the final empty read and switching back to D1.
      // AUTOINCREMENT keeps future local ids above the checkpoint.
      this.storage.transactionSync(() => {
        this.sql.exec("DELETE FROM site_events");
        this.sql.exec("DELETE FROM outage");
      });
      this.since = undefined;
      this.hot.clear();
      await this.storage.delete(["snapshot:today", "snapshot:7d", "snapshot:14d", "snapshot:30d"]);
    } catch (error) {
      await this.scheduleRetry(error);
    } finally {
      this.record(counted.reads);
    }
  }
}
