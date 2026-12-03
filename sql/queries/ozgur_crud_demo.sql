-- CRUD demo: Trip and Report        Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/ozgur_crud_demo.sql
-- Everything runs in one transaction and is rolled back at the end,
-- so the sample data is unchanged after the demo.

BEGIN;

SELECT user_id AS zeynep FROM "User" WHERE email = 'zeynep.arslan@example.com' \gset
SELECT user_id AS can    FROM "User" WHERE email = 'can.demir@example.com' \gset
SELECT user_id AS ayse   FROM "User" WHERE email = 'ayse.yilmaz@example.com' \gset
SELECT user_id AS admin  FROM "User" WHERE email = 'yasarm23@itu.edu.tr' \gset

-- ================= Trip (FR-03) =================

\echo '--- C: Zeynep creates a trip plan to Budapest'
INSERT INTO Trip (user_id, destination_id, start_date, end_date, budget, travel_style, visibility)
VALUES (:zeynep,
        (SELECT destination_id FROM Destination WHERE name = 'Budapest'),
        '2027-03-01', '2027-03-06', 700.00, 'budget', 'public')
RETURNING trip_id AS demo_trip \gset

\echo '--- R: browse public trips with destination and country, filtered by city (FR-03)'
SELECT t.trip_id,
       u.first_name || ' ' || u.last_name AS traveler,
       d.name  AS city,
       c.name  AS country,
       t.start_date, t.end_date, t.travel_style, t.budget
FROM Trip t
JOIN "User" u      ON u.user_id = t.user_id
JOIN Destination d ON d.destination_id = t.destination_id
JOIN Country c     ON c.country_id = d.country_id
WHERE t.visibility = 'public'
  AND d.name ILIKE '%buda%'
ORDER BY t.start_date;

\echo '--- U: Zeynep extends her own trip (the user_id check keeps others out, NFR-05)'
UPDATE Trip
SET end_date = '2027-03-08', budget = 850.00
WHERE trip_id = :demo_trip
  AND user_id = :zeynep
RETURNING trip_id, start_date, end_date, budget;

\echo '--- U: Can tries to edit Zeynep''s trip -> 0 rows updated'
UPDATE Trip
SET visibility = 'private'
WHERE trip_id = :demo_trip
  AND user_id = :can
RETURNING trip_id;

\echo '--- D: Zeynep deletes her own trip'
DELETE FROM Trip
WHERE trip_id = :demo_trip
  AND user_id = :zeynep
RETURNING trip_id;

\echo '--- D: deleting a trip also deletes its match requests (ON DELETE CASCADE)'
SELECT COUNT(*) AS matches_before FROM Match WHERE requester_trip_id = 1 OR target_trip_id = 1;
DELETE FROM Trip WHERE trip_id = 1;
SELECT COUNT(*) AS matches_after FROM Match WHERE requester_trip_id = 1 OR target_trip_id = 1;

-- ================= Report (FR-09) =================
-- Set-up: two overlapping trips to Krakow, an accepted match between them,
-- and a message from Can to Ayşe inside that match.
INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:ayse, (SELECT destination_id FROM Destination WHERE name = 'Krakow'), '2027-05-01', '2027-05-07')
RETURNING trip_id AS ayse_trip \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:can, (SELECT destination_id FROM Destination WHERE name = 'Krakow'), '2027-05-03', '2027-05-09')
RETURNING trip_id AS can_trip \gset

INSERT INTO Match (requester_trip_id, target_trip_id, status, responded_at)
VALUES (:ayse_trip, :can_trip, 'accepted', CURRENT_TIMESTAMP)
RETURNING match_id AS demo_match \gset

INSERT INTO Message (match_id, sender_id, content)
VALUES (:demo_match, :can, 'Send me your card number and I will book the hotel.')
RETURNING message_id AS bad_message \gset

\echo '--- C: Ayşe reports the message; reported_user_id is the sender of the message'
INSERT INTO Report (reporter_id, reported_user_id, reported_message_id, reason, description)
SELECT :ayse, m.sender_id, m.message_id, 'inappropriate_content', 'Asked for my card details.'
FROM Message m
WHERE m.message_id = :bad_message
RETURNING report_id AS demo_report, status, created_at \gset

\echo '--- R: admin lists open reports with reporter, reported user and message text'
SELECT r.report_id,
       rep.first_name || ' ' || rep.last_name AS reporter,
       tgt.first_name || ' ' || tgt.last_name AS reported_user,
       r.reason,
       m.content AS reported_message,
       r.created_at
FROM Report r
JOIN "User" rep    ON rep.user_id = r.reporter_id
JOIN "User" tgt    ON tgt.user_id = r.reported_user_id
LEFT JOIN Message m ON m.message_id = r.reported_message_id
WHERE r.status = 'open'
ORDER BY r.created_at;

\echo '--- U: admin resolves the report and writes a note'
UPDATE Report
SET status = 'resolved',
    admin_notes = 'Message removed, user warned.',
    handled_by = :admin
WHERE report_id = :demo_report
RETURNING report_id, status, handled_by;

\echo '--- D: admin deletes the reported message; the report is kept (ON DELETE SET NULL)'
DELETE FROM Message WHERE message_id = :bad_message;
SELECT report_id, reported_message_id, status
FROM Report
WHERE report_id = :demo_report;

\echo '--- U: admin suspends a user with many complaints (FR-09)'
UPDATE "User"
SET account_status = 'suspended'
WHERE user_id = :can
RETURNING user_id, account_status;

ROLLBACK;
\echo '--- Rolled back: sample data is unchanged.'
