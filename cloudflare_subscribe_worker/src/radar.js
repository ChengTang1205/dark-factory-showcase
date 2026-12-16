import { eventFields, eventStatements, getCstParts, queryStats, quotaError } from "./analytics.js";

const DAY = 86400000;
const REPLAY = "CREATE TABLE IF NOT EXISTS radar_replay (stream TEXT PRIMARY KEY, last_id INTEGER NOT NULL)";
const STREAM = "analytics-v1";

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
        this.reads += Number(result.meta?.rows_read || 0);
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
    this.sql.exec(`CREATE TABLE IF NOT EXISTS site_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ${eventFields.map(k => k + (k === "ts" || k === "is_bot" ? " INTEGER" : " TEXT") + " NOT NULL").join(",")},
      is_returning INTEGER NOT NULL DEFAULT 0, uncertain INTEGER NOT NULL DEFAULT 0)`);
    this.sql.exec("CREATE INDEX IF NOT EXISTS buffer_time ON site_events(ts, is_bot)");
    this.sql.exec("CREATE INDEX IF NOT EXISTS buffer_day ON site_events(day_cst, is_bot, event_type)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS outage (since INTEGER NOT NULL)");
    this.since = this.sql.exec("SELECT since FROM outage LIMIT 1").toArray()[0]?.since;
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/event" && request.method === "POST") {
      const e = await request.json();
      let uncertain = 0;
      if (!this.since) {
        try {
          await this.db.batch(eventStatements(this.db, e));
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
    if (url.pathname !== "/report") return new Response(null, { status: 404 });
    const range = url.searchParams.get("range");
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
    console.warn(quota ? "radar_quota_buffering" : "radar_d1_retry");
    // D1 Free resets at 00:00 UTC. Leave a small margin for the daily reset.
    await this.storage.setAlarm(quota ? (Math.floor(now / DAY) + 1) * DAY + 60000 : now + 60000);
  }

  async report(range) {
    const now = Date.now();
    const key = "snapshot:" + range;
    const cached = await this.storage.get(key);
    const day = getCstParts(now).day;
    const reusable = cached && cached.data.today_cst === day &&
      cached.since === (this.since || 0);
    if (reusable && now < cached.until) return cached.data;
    let data, lastId, delay = range === "today" ? 60 : 300;
    const budget = range === "today" ? 2000000 : 700000;
    if (!this.since) {
      try {
        lastId = (await this.db.prepare("SELECT MAX(id) AS id FROM site_events").first())?.id || 0;
        if (reusable && lastId === cached.lastId && now - cached.created < 900000) {
          // No new events. Only the rolling activity counts can change.
          const live = await this.db.prepare(`SELECT
            COUNT(DISTINCT CASE WHEN ts >= ? THEN coalesce(nullif(client_id,''),visitor_hash) END) AS active5,
            COUNT(DISTINCT coalesce(nullif(client_id,''),visitor_hash)) AS active30
            FROM site_events WHERE ts >= ? AND is_bot = 0`).bind(now - 300000, now - 1800000).first();
          cached.data.realtime.online_5m_uv = live.active5;
          cached.data.realtime.online_30m_uv = live.active30;
          cached.data.now_cst = getCstParts(now).full;
          cached.until = now + delay * 1000;
          try { await this.storage.put(key, cached); } catch { console.warn("radar_snapshot_skipped"); }
          return cached.data;
        }
        const counted = metered(this.db);
        data = await queryStats(counted, range, now);
        // Reserve headroom for writes, subscriptions, other D1 consumers and
        // the three historical ranges even with a dashboard open all day.
        delay = Math.max(delay, Math.ceil(counted.reads * 86400 / budget));
      } catch (error) {
        await this.pause(error, now);
      }
    }
    if (this.since) {
      const buffer = localReports(this.sql);
      data = await queryStats(buffer, range, now);
      delay = Math.max(delay, Math.ceil(buffer.reads * 86400 / budget));
      data.partial = true;
      data.buffered_since_cst = getCstParts(this.since).full;
      data.realtime.active_subscribers = null;
      for (const k of ["new_uv","returning_uv","all_time_uv","loyal_uv"]) data.summary[k] = null;
      for (const row of data.recent_feed) row.returning = null;
    }
    data.retry_after_sec = delay;
    const snapshot = { since: this.since || 0, created: now, lastId, until: now + delay * 1000, data };
    // Bound private KV values. A cache write must not cause a second DB read.
    if (new TextEncoder().encode(JSON.stringify(snapshot)).length < 120000) {
      try { await this.storage.put(key, snapshot); } catch { console.warn("radar_snapshot_skipped"); }
    }
    return data;
  }

  async alarm() {
    if (!this.since) return;
    try {
      // The checkpoint commits in the same D1 transaction as visitor counters
      // and events. Alarm retries after an ambiguous commit are idempotent.
      await this.db.prepare(REPLAY).run();
      const done = await this.db.prepare("SELECT last_id FROM radar_replay WHERE stream = ?").bind(STREAM).first();
      const batch = this.sql.exec("SELECT * FROM site_events WHERE id > ? ORDER BY id LIMIT 12",
        done?.last_id || 0).toArray();
      if (batch.length) {
        const statements = [];
        for (const e of batch) {
          // The initial direct write can commit but lose its reply. Check the
          // original timestamp and all normalized fields only on ambiguous errors.
          if (e.uncertain) {
            const existing = await this.db.prepare(`SELECT id FROM site_events
              WHERE ${eventFields.map(k => k + " = ?").join(" AND ")} LIMIT 1`)
              .bind(...eventFields.map(k => e[k])).first();
            if (existing) continue;
          }
          statements.push(...eventStatements(this.db, e));
        }
        statements.push(this.db.prepare("INSERT OR REPLACE INTO radar_replay VALUES (?,?)")
          .bind(STREAM, batch.at(-1).id));
        await this.db.batch(statements);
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
      await this.storage.delete(["snapshot:today", "snapshot:7d", "snapshot:14d", "snapshot:30d"]);
    } catch (error) {
      await this.scheduleRetry(error);
    }
  }
}
