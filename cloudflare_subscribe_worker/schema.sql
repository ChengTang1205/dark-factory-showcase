CREATE TABLE IF NOT EXISTS subscribers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  topics TEXT NOT NULL DEFAULT 'all',
  lang TEXT NOT NULL DEFAULT 'bi',
  status TEXT NOT NULL DEFAULT 'active',
  unsub_token TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL DEFAULT 'web',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  last_sent_date TEXT
);

CREATE INDEX IF NOT EXISTS idx_sub_status ON subscribers(status);

CREATE TABLE IF NOT EXISTS send_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  send_date TEXT NOT NULL,
  sent_count INTEGER NOT NULL DEFAULT 0,
  failed_count INTEGER NOT NULL DEFAULT 0,
  provider TEXT NOT NULL DEFAULT 'resend',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- First-party real-time privacy-preserving analytics (GMT+8 calendar days, zero raw IPs)
CREATE TABLE IF NOT EXISTS site_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL,
  day_cst TEXT NOT NULL,
  hour_cst TEXT NOT NULL,
  event_type TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '',
  path TEXT NOT NULL DEFAULT '/',
  visitor_hash TEXT NOT NULL,
  client_id TEXT NOT NULL DEFAULT '',
  session_id TEXT NOT NULL DEFAULT '',
  ref_host TEXT NOT NULL DEFAULT '',
  utm_source TEXT NOT NULL DEFAULT '',
  country TEXT NOT NULL DEFAULT '',
  city TEXT NOT NULL DEFAULT '',
  device TEXT NOT NULL DEFAULT '',
  os TEXT NOT NULL DEFAULT '',
  browser TEXT NOT NULL DEFAULT '',
  is_returning INTEGER NOT NULL DEFAULT 0,
  is_bot INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_se_day_bot ON site_events(day_cst, is_bot, event_type);
CREATE INDEX IF NOT EXISTS idx_se_ts_bot ON site_events(ts, is_bot);
CREATE INDEX IF NOT EXISTS idx_se_client ON site_events(client_id);
CREATE INDEX IF NOT EXISTS idx_se_visitor ON site_events(day_cst, visitor_hash);

CREATE TABLE IF NOT EXISTS site_visitors (
  client_id TEXT PRIMARY KEY,
  first_day_cst TEXT NOT NULL,
  last_day_cst TEXT NOT NULL,
  last_ts INTEGER NOT NULL,
  visit_days INTEGER NOT NULL DEFAULT 1,
  pv_count INTEGER NOT NULL DEFAULT 1,
  last_country TEXT NOT NULL DEFAULT '',
  last_city TEXT NOT NULL DEFAULT '',
  last_os TEXT NOT NULL DEFAULT '',
  last_browser TEXT NOT NULL DEFAULT '',
  first_ref TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_sv_last_day ON site_visitors(last_day_cst);
