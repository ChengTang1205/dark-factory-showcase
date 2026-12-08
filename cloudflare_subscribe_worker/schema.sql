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
