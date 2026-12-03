-- NFR-03: does the matching search use idx_trip_destination_dates?   Owner: Mert Yaşar
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/nfr03_explain.sql
-- With only a few sample trips PostgreSQL rightly prefers reading the whole table
-- (Seq Scan). Turning Seq Scan off for one query shows that the index can be used.
-- The real measurement comes when the Trip table has 2,500 rows.

\echo '--- Normal plan'
EXPLAIN ANALYZE
SELECT trip_id, start_date, end_date
FROM Trip
WHERE destination_id = 1
  AND start_date <= DATE '2026-12-15'
  AND end_date   >= DATE '2026-12-10';

\echo '--- Plan with Seq Scan turned off (demo only)'
SET enable_seqscan = off;
EXPLAIN ANALYZE
SELECT trip_id, start_date, end_date
FROM Trip
WHERE destination_id = 1
  AND start_date <= DATE '2026-12-15'
  AND end_date   >= DATE '2026-12-10';
RESET enable_seqscan;
