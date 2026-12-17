-- Integrity constraint verification 
-- psql: \i /docker-entrypoint-initdb.d/queries/constraint_verification.sql
-- Creates its own test rows inside a transaction, runs one invalid operation per
-- constraint and rolls everything back at the end, so it works on any data and
-- leaves the database unchanged.

\set ON_ERROR_ROLLBACK on
\set VERBOSITY terse
BEGIN;

-- ---------------------------------------------------------------- test data
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('Testland', 'QZ', 'QZZ') RETURNING country_id AS c \gset
INSERT INTO Destination (country_id, name, latitude, longitude)
VALUES (:c, 'Test City', 10, 10) RETURNING destination_id AS d \gset
INSERT INTO Interest (name) VALUES ('Test Interest') RETURNING interest_id AS i \gset
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('test.one@example.com', 'x', 'Test', 'One') RETURNING user_id AS u1 \gset
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('test.two@example.com', 'x', 'Test', 'Two') RETURNING user_id AS u2 \gset
INSERT INTO UserInterest (user_id, interest_id) VALUES (:u1, :i);
INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:u1, :d, '2027-03-01', '2027-03-10') RETURNING trip_id AS t1 \gset
INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES (:u2, :d, '2027-03-05', '2027-03-12') RETURNING trip_id AS t2 \gset
INSERT INTO Match (requester_trip_id, target_trip_id)
VALUES (:t1, :t2) RETURNING match_id AS m \gset
INSERT INTO Message (match_id, sender_id, content)
VALUES (:m, :u2, 'Hello!') RETURNING message_id AS msg \gset
INSERT INTO Activity (organizer_id, destination_id, title, start_time, max_participants)
VALUES (:u1, :d, 'Test tour', '2027-03-06 10:00', 4) RETURNING activity_id AS a \gset
INSERT INTO ActivityParticipant (user_id, activity_id) VALUES (:u2, :a);
INSERT INTO TripMessage(trip_id, sender_id, content)
VALUES (:t1, :u1, 'See you in Test City!'); 
INSERT INTO Review (reviewer_id, reviewed_user_id, rating) VALUES (:u1, :u2, 5);
INSERT INTO Report (reporter_id, reported_user_id, reported_message_id, reason)
VALUES (:u1, :u2, :msg, 'spam') RETURNING report_id AS r \gset
\echo

\echo '==================== Country / Destination / Interest'
\echo '--- T1  UNIQUE uq_country_name: same country twice'
INSERT INTO Country (name, iso2_code, iso3_code) VALUES ('Testland', 'QY', 'QYY');
\echo '--- T2  CHECK chk_country_iso2: lowercase ISO code'
INSERT INTO Country (name, iso2_code, iso3_code) VALUES ('Otherland', 'qy', 'QYY');
\echo '--- T3  UNIQUE uq_destination_country_name: same city twice in one country'
INSERT INTO Destination (country_id, name, latitude, longitude) VALUES (:c, 'Test City', 20, 20);
\echo '--- T4  CHECK chk_destination_latitude: latitude 100'
INSERT INTO Destination (country_id, name, latitude, longitude) VALUES (:c, 'North Pole+', 100, 0);
\echo '--- T5  ON DELETE RESTRICT fk_destination_country: delete a country that has cities'
DELETE FROM Country WHERE country_id = :c;
\echo '--- T6  UNIQUE interest_name_key: same interest twice'
INSERT INTO Interest (name) VALUES ('Test Interest');

\echo '==================== User / UserInterest'
\echo '--- T7  UNIQUE User_email_key: same e-mail twice'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('test.one@example.com', 'x', 'Copy', 'User');
\echo '--- T8  CHECK chk_user_email_lowercase: e-mail with capital letters'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('Test.Three@Example.com', 'x', 'Test', 'Three');
\echo '--- T9  NOT NULL "User".first_name'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('test.four@example.com', 'x', NULL, 'Four');
\echo '--- T10 CHECK User_role_check: role outside (user, admin)'
UPDATE "User" SET role = 'superuser' WHERE user_id = :u1;
\echo '--- T11 CHECK User_account_status_check: unknown account status'
UPDATE "User" SET account_status = 'banned' WHERE user_id = :u1;
\echo '--- T12 PRIMARY KEY userinterest_pkey: same interest selected twice'
INSERT INTO UserInterest (user_id, interest_id) VALUES (:u1, :i);
\echo '--- T13 FOREIGN KEY userinterest_interest_id_fkey: interest that does not exist'
INSERT INTO UserInterest (user_id, interest_id) VALUES (:u1, -1);

\echo '==================== Trip'
\echo '--- T14 FOREIGN KEY fk_trip_user: trip for a user that does not exist'
INSERT INTO Trip (user_id, destination_id, start_date, end_date) VALUES (-1, :d, '2027-04-01', '2027-04-05');
\echo '--- T15 CHECK chk_trip_dates: trip ends before it starts'
INSERT INTO Trip (user_id, destination_id, start_date, end_date) VALUES (:u1, :d, '2027-04-10', '2027-04-01');
\echo '--- T16 CHECK chk_trip_budget: negative budget'
INSERT INTO Trip (user_id, destination_id, start_date, end_date, budget) VALUES (:u1, :d, '2027-04-01', '2027-04-05', -50);
\echo '--- T17 CHECK chk_trip_visibility: unknown visibility'
UPDATE Trip SET visibility = 'friends' WHERE trip_id = :t1;
\echo '--- T18 ON DELETE RESTRICT fk_trip_destination: delete a city that trips still use'
DELETE FROM Destination WHERE destination_id = :d;

\echo '==================== Match / Message'
\echo '--- T19 CHECK chk_match_no_self_match: trip matched with itself'
INSERT INTO Match (requester_trip_id, target_trip_id) VALUES (:t1, :t1);
\echo '--- T20 UNIQUE uq_match_trip_pair: same match request twice'
INSERT INTO Match (requester_trip_id, target_trip_id) VALUES (:t1, :t2);
\echo '--- T21 CHECK chk_match_status: unknown match status'
UPDATE Match SET status = 'maybe' WHERE match_id = :m;
\echo '--- T22 CHECK chk_match_responded_at: answered before it was created'
UPDATE Match SET responded_at = created_at - INTERVAL '1 day' WHERE match_id = :m;
\echo '--- T23 CHECK chk_message_content_not_empty: message with only spaces'
INSERT INTO Message (match_id, sender_id, content) VALUES (:m, :u1, '   ');
\echo '--- T24 FOREIGN KEY fk_message_match: message in a match that does not exist'
INSERT INTO Message (match_id, sender_id, content) VALUES (-1, :u1, 'Hi');

\echo '==================== Activity / ActivityParticipant'
\echo '--- T25 CHECK activity_max_participants_check: activity for 1 person'
INSERT INTO Activity (organizer_id, destination_id, title, start_time, max_participants)
VALUES (:u1, :d, 'Solo tour', '2027-03-07 10:00', 1);
\echo '--- T26 CHECK chk_activity_time: activity ends before it starts'
INSERT INTO Activity (organizer_id, destination_id, title, start_time, end_time, max_participants)
VALUES (:u1, :d, 'Time travel', '2027-03-07 10:00', '2027-03-07 09:00', 4);
\echo '--- T27 CHECK activity_estimated_cost_check: negative cost'
INSERT INTO Activity (organizer_id, destination_id, title, start_time, max_participants, estimated_cost)
VALUES (:u1, :d, 'Paid to come', '2027-03-07 10:00', 4, -10);
\echo '--- T28 CHECK activity_title_check: title with only spaces'
INSERT INTO Activity (organizer_id, destination_id, title, start_time, max_participants)
VALUES (:u1, :d, '   ', '2027-03-07 10:00', 4);
\echo '--- T29 PRIMARY KEY activityparticipant_pkey: joining the same activity twice'
INSERT INTO ActivityParticipant (user_id, activity_id) VALUES (:u2, :a);
\echo '--- T30 CHECK activityparticipant_status_check: unknown participation status'
UPDATE ActivityParticipant SET status = 'maybe' WHERE user_id = :u2 AND activity_id = :a;

\echo '==================== Review / Report'
\echo '--- T31 CHECK review_rating_check: rating 6'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating) VALUES (:u2, :u1, 6);
\echo '--- T32 CHECK chk_review_not_self: reviewing yourself'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating) VALUES (:u1, :u1, 5);
\echo '--- T33 UNIQUE uq_review_pair: reviewing the same person twice'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating) VALUES (:u1, :u2, 4);
\echo '--- T34 VARCHAR(1000) Review.comment: comment longer than 1000 characters'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating, comment) VALUES (:u2, :u1, 4, REPEAT('a', 1001));
\echo '--- T35 CHECK chk_report_reason: report with an unknown reason'
INSERT INTO Report (reporter_id, reported_user_id, reason) VALUES (:u1, :u2, 'boring');
\echo '--- T36 CHECK chk_report_not_self: reporting yourself'
INSERT INTO Report (reporter_id, reported_user_id, reason) VALUES (:u1, :u1, 'spam');

\echo '==================== TripMessage (group chat)'
\echo '--- T37 CHECK chk_trip_message_content_not_empty: group message with only spaces'
INSERT INTO TripMessage (trip_id, sender_id, content) VALUES (:t1, :u1, '   ');
\echo '--- T38 FOREIGN KEY fk_trip_message_trip: group message for a trip that does not exist'
INSERT INTO TripMessage (trip_id, sender_id, content) VALUES (-1, :u1, 'Hi all');

\echo '==================== Referential actions'
\echo '--- T39 ON DELETE SET NULL fk_report_message: delete a reported message, the report stays'
SELECT report_id, reported_message_id FROM Report WHERE report_id = :r;
DELETE FROM Message WHERE message_id = :msg;
SELECT report_id, reported_message_id FROM Report WHERE report_id = :r;
\echo '--- T40 ON DELETE CASCADE: delete user Two, its rows in child tables disappear'
SELECT (SELECT COUNT(*) FROM Trip WHERE user_id = :u2) AS trips,
       (SELECT COUNT(*) FROM Match WHERE match_id = :m) AS matches,
       (SELECT COUNT(*) FROM ActivityParticipant WHERE user_id = :u2) AS activities,
       (SELECT COUNT(*) FROM Review WHERE reviewed_user_id = :u2) AS reviews,
       (SELECT COUNT(*) FROM Report WHERE reported_user_id = :u2) AS reports;
DELETE FROM "User" WHERE user_id = :u2;
SELECT (SELECT COUNT(*) FROM Trip WHERE user_id = :u2) AS trips,
       (SELECT COUNT(*) FROM Match WHERE match_id = :m) AS matches,
       (SELECT COUNT(*) FROM ActivityParticipant WHERE user_id = :u2) AS activities,
       (SELECT COUNT(*) FROM Review WHERE reviewed_user_id = :u2) AS reviews,
       (SELECT COUNT(*) FROM Report WHERE reported_user_id = :u2) AS reports;


\echo '--- T41 ON DELETE CASCADE fk_trip_message_trip: delete trip One, its group messages disappear'
SELECT COUNT(*) AS group_messages FROM TripMessage WHERE trip_id = :t1;
DELETE FROM Trip WHERE trip_id = :t1;
SELECT COUNT(*) AS group_messages FROM TripMessage WHERE trip_id = :t1;

ROLLBACK;
\echo '--- All test rows rolled back; the database is unchanged.'
\set ON_ERROR_ROLLBACK off
\set VERBOSITY default