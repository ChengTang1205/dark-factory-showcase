import { engagedFlag, getCstParts, readWindow, windowLimit } from "./analytics.js";

const DAY = 86400000;
const visitor = "coalesce(nullif(client_id, ''), visitor_hash)";

// One bounded, ephemeral working set per named object. Eviction, a change of
// day, replay or an outage invalidates it. The high water mark always comes
// from the source DB. In-flight writes above it are picked up next time.
export async function currentWindow(previous, db, day, through) {
  if (previous?.day !== day || previous.through > through) previous = null;
  if (previous?.through === through) return previous;
  const win = previous ?? {
    day, through: 0, rows: [], visitors: new Set(), hashes: new Set(), engaged: new Set(),
    pv: 0, actions: 0,
    hours: Array.from({ length: 24 }, () => ({ visitors: new Set(), pv: 0 })),
  };
  // Never sample a busy day. Use the complete SQL aggregates at the slower
  // cadence. Drop obsolete IDs and avoid re-probing until the next day.
  if (!win.rows) return { day, through, rows: null };
  const delta = through ? await readWindow(db, day, win.through, through) : [];
  if (!delta || win.rows.length + delta.length > windowLimit) return { day, through, rows: null };
  for (const row of delta) {
    const hour = win.hours[Number(row.hour_cst)];
    win.rows.push(row);
    win.visitors.add(row.visitor);
    win.hashes.add(row.visitor_hash);
    if (row.flags & engagedFlag) win.engaged.add(row.visitor);
    win.actions += row.acted;
    if (hour) hour.visitors.add(row.visitor);
    if (row.kind === "pv") {
      win.pv++;
      if (hour) hour.pv++;
    }
  }
  win.through = through;
  return win;
}

export function updateCounts(data, win, now) {
  if (!win?.rows || data.range !== "today") return data;
  const { full, hour } = getCstParts(now);
  const uv = win.visitors.size, pv = win.pv, engaged = win.engaged.size;
  return {
    ...data, counts_cst: full, detail_uv: data.detail_uv ?? data.summary.uv,
    detail_pv: data.detail_pv ?? data.summary.pv,
    summary: {
      ...data.summary, uv, pv, actions: win.actions, ip_ua_uv: win.hashes.size, engaged_uv: engaged,
      pv_per_uv: uv ? Number((pv / uv).toFixed(2)) : 0,
      engage_rate: uv ? Number((100 * engaged / uv).toFixed(1)) : 0,
    },
    trend: data.trend.map((row, i) => row.unknown ? row : ({
      ...row, uv: win.hours[i].visitors.size, pv: win.hours[i].pv, future: i > Number(hour),
    })),
  };
}

// Only calendar-day counts are durable. The small single row is an atomic
// checkpoint, independent of outage, replay and visitor tables. The last 29
// closed days cover all report ranges. NO summing daily UV for range totals.
export function initCalendar(sql) {
  sql.exec(`CREATE TABLE IF NOT EXISTS radar_calendar (
    id INTEGER PRIMARY KEY, day TEXT NOT NULL, through_id INTEGER NOT NULL, buckets TEXT NOT NULL)`);
}

export async function closeDays(sql, db, now, through) {
  const today = getCstParts(now).day;
  const first = getCstParts(now - 29 * DAY).day;
  const prev = sql.exec("SELECT day, through_id, buckets FROM radar_calendar WHERE id=1").toArray()[0];
  const reset = !prev || prev.day < first || prev.day > today || prev.through_id > through;
  let from = reset ? first : prev.day;
  let buckets = reset ? [] : JSON.parse(prev.buckets);
  if (!reset && prev.through_id !== through) {
    // Replayed records may be days old. Inspect only appended IDs, then
    // replace all affected buckets from source, even after an object restart.
    const late = await db.prepare(`SELECT MIN(day_cst) AS day FROM site_events NOT INDEXED
      WHERE id > ? AND id <= ? AND day_cst >= ? AND day_cst < ? AND is_bot = 0`)
      .bind(prev.through_id, through, first, from).first();
    if (late?.day) from = late.day;
  }
  if (from < today) {
    const { results } = await db.prepare(`SELECT day_cst AS bucket, COUNT(DISTINCT ${visitor}) AS uv,
      SUM(event_type = 'pv') AS pv FROM site_events
      WHERE day_cst >= ? AND day_cst < ? AND is_bot = 0 AND id <= ?
      GROUP BY day_cst ORDER BY day_cst`).bind(from, today, through).all();
    buckets = buckets.filter(b => b.bucket >= first && b.bucket < from).concat(results);
  }
  if (from < today || prev?.through_id !== through) {
    sql.exec("INSERT OR REPLACE INTO radar_calendar (id,day,through_id,buckets) VALUES (1,?,?,?)",
      today, through, JSON.stringify(buckets));
  }
  return buckets;
}

export async function dailyTrend(sql, db, now, through, win) {
  const buckets = await closeDays(sql, db, now, through);
  const day = getCstParts(now).day;
  const latest = win?.day === day && win.through === through && win.rows
    ? { bucket: day, uv: win.visitors.size, pv: win.pv }
    : await db.prepare(`SELECT ? AS bucket, COUNT(DISTINCT ${visitor}) AS uv,
        COALESCE(SUM(event_type = 'pv'),0) AS pv FROM site_events
        WHERE day_cst = ? AND is_bot = 0 AND id <= ?`).bind(day, day, through).first();
  return { results: [...buckets, latest] };
}
