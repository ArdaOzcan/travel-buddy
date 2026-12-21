-- CRUD demo: Country and Message        Owner: Sungur Kayra İşler
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/sungur_crud_demo.sql
-- The demo creates its own sample rows (a test country, three users, two trips and a match),
-- so it works on the populated database. Everything runs in one transaction and is
-- rolled back at the end, so the data is unchanged after the demo.

BEGIN;

-- ================= Country (admin, FR-10) =================

\echo '--- C: admin adds a new country'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('Demoland', 'QX', 'QXX')
RETURNING country_id, name, iso2_code, iso3_code;

\echo '--- R: the 10 countries with the most destinations'
SELECT c.name, c.iso2_code, c.iso3_code, COUNT(d.destination_id) AS destination_count
FROM Country c
LEFT JOIN Destination d ON d.country_id = c.country_id
GROUP BY c.country_id
ORDER BY destination_count DESC, c.name
LIMIT 10;

\echo '--- U: admin renames a country'
UPDATE Country
SET name = 'Republic of Türkiye'
WHERE iso2_code = 'TR'
RETURNING country_id, name;

\echo '--- D: admin deletes a country that has no destinations'
DELETE FROM Country
WHERE iso2_code = 'QX'
RETURNING country_id, name;

-- ================= Message (FR-06) =================
-- Set-up: three demo users, two overlapping trips to Istanbul and an accepted match.

INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('demo.ayse@example.com', 'x', 'Ayşe', 'Demo')
RETURNING user_id AS ayse \gset

INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('demo.can@example.com', 'x', 'Can', 'Demo')
RETURNING user_id AS can \gset

INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('demo.zeynep@example.com', 'x', 'Zeynep', 'Demo')
RETURNING user_id AS zeynep \gset

SELECT d.destination_id AS istanbul
FROM Destination d
JOIN Country c ON c.country_id = d.country_id
WHERE d.name = 'Istanbul' AND c.iso2_code = 'TR' \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:ayse, :istanbul, '2027-07-01', '2027-07-10')
RETURNING trip_id AS ayse_trip \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:can, :istanbul, '2027-07-03', '2027-07-12')
RETURNING trip_id AS can_trip \gset

INSERT INTO Match (requester_trip_id, target_trip_id, status, responded_at)
VALUES (:ayse_trip, :can_trip, 'accepted', CURRENT_TIMESTAMP)
RETURNING match_id AS demo_match \gset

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
RETURNING message_id AS ayse_msg, sender_id, content \gset
\echo 'inserted message' :ayse_msg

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
-- LEFT JOIN: a message is still listed if its sender no longer exists.
SELECT msg.message_id,
       COALESCE(u.first_name || ' ' || u.last_name, 'Deleted user') AS sender,
       msg.content, msg.sent_at, msg.is_read
FROM Message msg
LEFT JOIN "User" u ON u.user_id = msg.sender_id
WHERE msg.match_id = :demo_match
ORDER BY msg.sent_at, msg.message_id;

\echo '--- U: Ayşe edits her own message (sender_id in WHERE: nobody else can change it)'
UPDATE Message
SET content = 'Hi! When do you arrive in Istanbul? I land on the 1st.'
WHERE message_id = :ayse_msg
  AND match_id = :demo_match
  AND sender_id = :ayse
RETURNING message_id, content;

\echo '--- U: Can tries to edit Ayşe''s message -> 0 rows updated'
UPDATE Message
SET content = 'changed by someone else'
WHERE message_id = :ayse_msg
  AND match_id = :demo_match
  AND sender_id = :can
RETURNING message_id;

\echo '--- U: Can opens the chat; messages he received are marked as read'
UPDATE Message
SET is_read = TRUE
WHERE match_id = :demo_match
  AND sender_id <> :can
  AND is_read = FALSE
RETURNING message_id, sender_id, is_read;

\echo '--- D: Ayşe unsends her own message'
DELETE FROM Message
WHERE message_id = :ayse_msg
  AND match_id = :demo_match
  AND sender_id = :ayse
RETURNING message_id, content;

\echo '--- D: deleting the match removes its whole conversation (ON DELETE CASCADE)'
SELECT COUNT(*) AS messages_before FROM Message WHERE match_id = :demo_match;
DELETE FROM Match WHERE match_id = :demo_match;
SELECT COUNT(*) AS messages_after FROM Message WHERE match_id = :demo_match;

ROLLBACK;
\echo '--- Rolled back: sample data is unchanged.'
