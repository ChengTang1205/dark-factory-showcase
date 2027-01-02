# Visitor radar

The subscription Worker owns the private dashboard and its ingestion endpoint.
Keep DB, RADAR, the SQLite migration and the exported RadarBuffer class together.
Set the API secrets with Wrangler. Never commit an admin URL, API key, subscriber
list or production database identifier to a public fork.

### Read budget and freshness

- The dashboard shares a private cache per range. Hidden tabs stop polling.
  Today polls at 60 seconds, historical views at 300 seconds. All ranges
  share rolling active counts and the latest 40 events. An unchanged high
  water mark reuses the sanitized feed. Active counts still expire on time.
- Today's first 1,500 non-bot events fit in a bounded, in-memory window.
  A poll reads only later event IDs and updates unique visitors, views,
  engagement and hourly bins. Eviction rebuilds the window from the database.
  Above the bound, use complete SQL aggregates at the slower cadence. Never
  treat the first 1,500 events as a sample of a busier day.
- Attribution, Star, devices and lifetime counts recompute on new events at
  most once per 10 minutes (today) or 15 minutes (history). The measured
  query cost can extend these intervals. Check live_cst, counts_cst and
  detail_cst separately. Conversion rates use the UV at the detail cutoff.
- The existing daily cron, successful replay and historical requests can
  close calendar days. Only the previous 29 daily UV/PV pairs and a high
  water mark go in the private radar_calendar SQLite table. Late events
  cause the affected days to be recomputed. A multi-day report still
  deduplicates across its entire range. Adding daily UV would overcount.
- At 3,500,000 measured D1 rows per UTC day, stop issuing expensive report
  queries. Existing snapshots keep their timestamps. Missing snapshots
  return report_paused with no made-up totals. Lightweight queries back off
  at 80% and 95%, and stop at 4,800,000. Neither protection mode blocks
  ingestion or replay. The account resets at 08:00 China time. The local
  report date changes at midnight. A query already running can cross a
  threshold before its cost is known. The hard platform limit is 5,000,000.
- The meter counts returned D1 rows_read metadata for reports, event writes
  and replay. It is a lower bound. Other databases, direct queries, pruning,
  subscription jobs, prior activity and failed calls without metadata are
  outside the meter. A confirmed account read-limit error is shown separately.
  Buffered reports use their own SQLite budget. See [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/).

### Reader and developer metrics

Each metric deduplicates visitors within the selected period. A single visitor
may appear in several metrics. Only explicitly matched views and clicks require
an order. All metrics share the normal detail refresh and database scans.

- `cohort_channels` groups eligible new visitors by the first landing on their
  first day. Only visitors whose entire next day has elapsed are eligible.
  The table shows the top 20 channels. Today and buffered reports omit these
  cohorts because the required history is unavailable. The separate action
  table uses the first external source in the selected period.
- `tracked_view_uv` and `tracked_open_uv` measure updates to explicitly followed
  stories. `read_view_uv` and `read_open_uv` measure updates to previously read
  stories. Older unsplit events still count in the combined follow-up metrics.
  Seeing an update alone never counts as an action.
- `coverage_view_uv` counts visible comparison entrances on the welcome
  panel, news cards and archive. `coverage_open_uv` counts manual opens
  across these three placements and the reader sheet. `coverage_open_sheet_uv`
  counts the sheet alone. Historical `compare_open_uv` remains welcome-only.
  Opening a comparison and revealing an original title are separate actions.
- `coverage_placements` and `coverage_total` use only the three placements
  with visibility signals. Each row measures all exposed visitors (`seen_uv`),
  exposed visitors with a session ID (`eligible_uv`), all manual openers
  (`open_uv`) and those who first saw that placement and then opened it
  (`seen_open_uv`). Divide the last count by `eligible_uv` when positive.
  The total deduplicates across placements. A match requires the same
  visitor, tab and placement, in receipt order by timestamp then event ID.
  A new external arrival resets matching. The card identifies a placement,
  not an individual story. A missing impression cannot be inferred from
  an open. Impressions add neither actions nor engaged visitors.
- `story_page_uv`, `story_article_uv` and `story_page_follow_uv` count readers
  visiting a dated story, opening a source there and following there. These
  counts include internal and external arrivals. A page view by itself does
  not count as an active comparison open.
- `story_follow_entry` measures choosing to follow on a story page. New
  clients send `story_follow` or `story_unfollow` only after a successful
  local save. A failed change emits `story_save_failed`. No story title,
  URL list or lab input is sent with these actions.
  These counts describe actions. They cannot reveal a current subscriber
  total. `daily_rss` measures feed opens, `daily_rss_copy` successful copies
  and `daily_comparison_rss` tagged page arrivals. Individually none confirms
  a subscription.

- `subscribe_open` targets are limited to `jump`, `subscribed`, `updated`,
  `resubscribed`, `failed`, and legacy `submit`. Do not send addresses,
  message text or subscriber IDs via analytics. Counts reflect the response
  observed by the browser. A failed request can have an ambiguous result.
  Legacy submits are never credited as new signups. Active registrations
  can include the waitlist and do not prove mail delivery.
- `followup_view` is exposure only. Count opens and source clicks separately.
  RSS arrivals use `daily_comparison_rss` and calendar arrivals use
  `calendar_reminder`. An arrival can occur on the original visit day.
- `play_uv` counts page views deduplicated across both versions of the
  headline tool. The older `lab_uv` includes interactions with other demos
  and the tour. Input checks and successes use fixed action labels only.
  The feedback metric measures clicks on the issue form link.
- The session table splits lab arrivals, successful sample runs and successful
  custom runs by channel. README demo links fold into the README channel,
  while raw page sources keep the language suffix. Repeated runs by one
  reader count once per column and channel. No headline text is collected.
  `play_real_uv` counts selecting the real-news example. Only the separate
  run event counts a successful run. `builder_preview_uv` counts opening
  the example site, independently of downloads and template use.
- Snapshot v7 refreshes derived counts without changing event storage,
  historical submissions or pending replay. A protected old snapshot
  displays missing fields as unavailable. New actions cannot be inferred
  before the matching site update. The small window uses a separate third
  bit mask for these metrics. Larger reports share the Star placement query
  and compute full counts independently of the top-target display limit.

### Outage and recovery

No D1 schema or binding changes are required for these optimizations.
Keep the same Worker name, RADAR object class and analytics-v1 instance,
including the existing alarm and radar_replay checkpoint. Deploy the
original configuration with `wrangler deploy --keep-vars`. Do not re-create
the object or clear its storage during an outage.

- The latest successful summary for each range survives in the private
  object. An authenticated browser also caches date, range and counts only.
  Temporary reports show that timestamped snapshot beside the buffer.
  Never sum UV across the two. Lifetime UV and PV use the retained visitor
  records, excluding bots and events without a client ID. Pruning event
  details does not reset these counters.
- For an outage already underway before this upgrade, an optional private
  RADAR_BASELINE JSON string accepts captured (Unix milliseconds before
  the outage) and pairs [uv, pv] for today, 7d, 14d or 30d. Only set
  read_limit_utc (YYYY-MM-DD) for a confirmed D1 read-limit incident.
  Newer complete snapshots win. Import never inserts traffic or edits the
  queue. Keep production values out of source control.
- When D1 rejects a request, the single named object buffers normalized events
  in SQLite. It does not copy raw IP addresses, user agents or subscriber records.
  A partial report covers only that buffer. Unknown lifetime counts are null.
  The system cannot reconstruct beacons lost before buffering started.
- On the free daily limit the object schedules a retry for 00:01 UTC. Other
  errors retry after one minute. Each replay batch commits events, visitor
  updates and its checkpoint together in D1. The first replay creates the
  radar_replay checkpoint table. Local event copies clear only after all
  batches commit. Keep the object namespace and D1 database paired.
- GET /health reports DB readiness separately from binding configuration.
  A configured buffer by itself is not proof of successful ingestion. Check
  /stats with an admin session. POST /pulse returns 503 on storage failure.
  Use the wd flag on tests to exclude them from audience metrics.
- Subscription delivery still needs D1. A temporary report does not indicate
  mail delivery or signup success.

Run the analytics suite from the repository root with Node 22.13+ using
`node --test tests/analytics.test.mjs`. Validate the Worker with
`wrangler deploy --dry-run` from this directory. Initial SQLite object creation
requires a migration-aware deployment. For a hotfix keep the class exported
and deploy a forward fix so queued records remain accessible.

### Preview and intentional use

The six-headline demo records a visible automatic preview as `dedup_play_preview`.
This adds to `play_preview_uv` only among the lab interaction metrics. It does not
count as an action, engagement, or a successful run. `play_run_uv` counts distinct
visitors running an example or successfully grouping their own headlines. Do not
sum the two subgroups. Per-channel export counts cover JSON downloads. Visitors
can use several channels, and an export need not follow a manual run. These
metrics reuse the existing event window and work during buffered operation.
The reader also counts enabling the bilingual filter and opening a related
story. No headline text is needed for these events.
