# Visitor radar

The subscription Worker owns the private dashboard and its ingestion endpoint.
Keep DB, RADAR, the SQLite migration and the exported RadarBuffer class together.
Set the API secrets with Wrangler. Never commit an admin URL, API key, subscriber
list or production database identifier to a public fork.

- The authenticated report shares a private snapshot per range. Hidden tabs stop
  polling. Active tabs start at 60 seconds for today and 300 seconds for history.
  Expensive queries extend that interval based on the measured rows read.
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
