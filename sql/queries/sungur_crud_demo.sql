-- CRUD demo: Country and Message        Owner: Sungur Kayra İşler
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/sungur_crud_demo.sql
-- Everything runs in one transaction and is rolled back at the end,
-- so the sample data is unchanged after the demo.
-- The Message part needs Trip.user_id (Milestone 2 design of the Trip table).

BEGIN;

-- ================= Country (admin, FR-10) =================

\echo '--- C: admin adds a new country'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('France', 'FR', 'FRA')
RETURNING country_id, name, iso2_code, iso3_code;

\echo '--- R: countries with their number of destinations'
SELECT c.name, c.iso2_code, c.iso3_code, COUNT(d.destination_id) AS destination_count
FROM Country c
LEFT JOIN Destination d ON d.country_id = c.country_id
GROUP BY c.country_id
ORDER BY c.name;

\echo '--- U: admin renames a country'
UPDATE Country
SET name = 'Türkiye'
WHERE iso2_code = 'TR'
RETURNING country_id, name;

\echo '--- D: admin deletes a country that has no destinations'
DELETE FROM Country
WHERE iso2_code = 'FR'
RETURNING country_id, name;

-- ================= Message (FR-06) =================
-- Set-up: two overlapping trips to Istanbul and an accepted match between them.

INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES ((SELECT user_id FROM "User" WHERE email = 'ayse.yilmaz@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-07-01', '2027-07-10')
RETURNING trip_id AS ayse_trip \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-07-03', '2027-07-12')
RETURNING trip_id AS can_trip \gset

INSERT INTO Match (requester_trip_id, target_trip_id, status, responded_at)
VALUES (:ayse_trip, :can_trip, 'accepted', CURRENT_TIMESTAMP)
RETURNING match_id AS demo_match \gset

SELECT user_id AS ayse FROM "User" WHERE email = 'ayse.yilmaz@example.com' \gset
SELECT user_id AS can FROM "User" WHERE email = 'can.demir@example.com' \gset
SELECT user_id AS zeynep FROM "User" WHERE email = 'zeynep.arslan@example.com' \gset

\echo '--- C: Ayşe sends a message in the accepted match'
-- The row is inserted only if the match is accepted and the sender owns one of its two trips.
INSERT INTO Message (match_id, sender_id, content)
SELECT m.match_id, :ayse, 'Hi! When do you arrive in Istanbul?'
FROM Match m
JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
JOIN Trip t2 ON t2.trip_id = m.target_trip_id
WHERE m.match_id = :demo_match
  AND m.status = 'accepted'
  AND :ayse IN (t1.user_id, t2.user_id)
RETURNING message_id, sender_id, content;

\echo '--- C: Can replies'
INSERT INTO Message (match_id, sender_id, content)
SELECT m.match_id, :can, 'On the 3rd. Shall we visit Topkapı together?'
FROM Match m
JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
JOIN Trip t2 ON t2.trip_id = m.target_trip_id
WHERE m.match_id = :demo_match
  AND m.status = 'accepted'
  AND :can IN (t1.user_id, t2.user_id)
RETURNING message_id, sender_id, content;

\echo '--- C: Zeynep is not part of this match -> 0 rows inserted'
INSERT INTO Message (match_id, sender_id, content)
SELECT m.match_id, :zeynep, 'Can I join your chat?'
FROM Match m
JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
JOIN Trip t2 ON t2.trip_id = m.target_trip_id
WHERE m.match_id = :demo_match
  AND m.status = 'accepted'
  AND :zeynep IN (t1.user_id, t2.user_id)
RETURNING message_id;

\echo '--- R: the conversation in time order, with sender names'
SELECT msg.message_id, u.first_name AS sender, msg.content, msg.sent_at, msg.is_read
FROM Message msg
JOIN "User" u ON u.user_id = msg.sender_id
WHERE msg.match_id = :demo_match
ORDER BY msg.sent_at, msg.message_id;

\echo '--- U: Can opens the chat; messages he received are marked as read'
UPDATE Message
SET is_read = TRUE
WHERE match_id = :demo_match
  AND sender_id <> :can
  AND is_read = FALSE
RETURNING message_id, sender_id, is_read;

\echo '--- D: an admin removes a reported message'
DELETE FROM Message
WHERE message_id = (SELECT MAX(message_id) FROM Message WHERE match_id = :demo_match)
RETURNING message_id, content;

\echo '--- D: deleting the match removes its whole conversation (ON DELETE CASCADE)'
SELECT COUNT(*) AS messages_before FROM Message WHERE match_id = :demo_match;
DELETE FROM Match WHERE match_id = :demo_match;
SELECT COUNT(*) AS messages_after FROM Message WHERE match_id = :demo_match;

ROLLBACK;
\echo '--- Rolled back: sample data is unchanged.'
