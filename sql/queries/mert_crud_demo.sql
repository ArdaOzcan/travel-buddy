-- CRUD demo: "User" and Review        Owner: Mert Yaşar
-- Enter to psql: docker compose exec db psql -U postgres -d travel_buddy
-- Exit from psql: \q
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/mert_crud_demo.sql
-- Everything runs in one transaction and is rolled back at the end,
-- so the sample data is unchanged after the demo.

BEGIN;

---------------- Part 1: "User" (FR-01)-------------------------------------------


\echo '--- C: sign up a new user (FR-01)'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('demo.user@example.com', '$2b$12$QwhXq54HL3mECCHOicLj4uNbKNtYMR5ds4xuI7K18RoXYZTE8QWIa', 'Demo', 'User')
RETURNING user_id, email, role, account_status, created_at;

\echo '--- R: find the user by e-mail for login (FR-01)'
SELECT user_id, role, account_status
FROM "User"
WHERE email = 'demo.user@example.com';

\echo '--- U: update the profile'
UPDATE "User"
SET bio = 'Loves museums and street food.', travel_style = 'backpacking'
WHERE email = 'demo.user@example.com'
RETURNING user_id, bio, travel_style;



---------------------------Part 2: Review (FR-08) ------------------------

\echo '--- C: write a review (FR-08)'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating, comment)
VALUES (
    (SELECT user_id FROM "User" WHERE email = 'demo.user@example.com'),
    (SELECT user_id FROM "User" WHERE email = 'ayse.yilmaz@example.com'),
    4, 'Great travel buddy, very punctual.'
)
RETURNING review_id, reviewer_id, reviewed_user_id, rating;

\echo '--- R: all reviews about Ayşe, with the reviewer name'
SELECT u.first_name || ' ' || u.last_name AS reviewer_name, r.rating, r.comment
FROM Review r
JOIN "User" u ON u.user_id = r.reviewer_id
WHERE r.reviewed_user_id = (SELECT user_id FROM "User" WHERE email = 'ayse.yilmaz@example.com')
ORDER BY r.created_at DESC;

\echo '--- U: the reviewer edits their own review'
UPDATE Review
SET rating = 5, comment = 'Great travel buddy, very punctual and fun.'
WHERE reviewer_id = (SELECT user_id FROM "User" WHERE email = 'demo.user@example.com')
RETURNING review_id, rating, comment;



------------------ Part 3: ActivityParticipant (FR-07) -------
-- The sample data has no activities yet, so one is created here

\echo '--- 3.Setup: Ayşe organizes a walking tour in Istanbul (capacity 2)'
INSERT INTO Activity (organizer_id, destination_id, title, start_time, end_time, max_participants)
VALUES (
    (SELECT user_id FROM "User" WHERE email = 'ayse.yilmaz@example.com'),
    (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
    'Galata walking tour', '2026-12-12 10:00', '2026-12-12 13:00', 2
)
RETURNING activity_id, title, max_participants;

\echo '--- 3.C: Can joins (allowed only if the activity is active and not full)'
INSERT INTO ActivityParticipant (user_id, activity_id)
SELECT (SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), a.activity_id
FROM Activity a
WHERE a.title = 'Galata walking tour'
  AND a.status = 'active'
  AND (SELECT COUNT(*) FROM ActivityParticipant ap
       WHERE ap.activity_id = a.activity_id AND ap.status = 'joined') < a.max_participants
RETURNING user_id, activity_id, status;

\echo '--- 3.C: Zeynep joins (second and last place)'
INSERT INTO ActivityParticipant (user_id, activity_id)
SELECT (SELECT user_id FROM "User" WHERE email = 'zeynep.arslan@example.com'), a.activity_id
FROM Activity a
WHERE a.title = 'Galata walking tour'
  AND a.status = 'active'
  AND (SELECT COUNT(*) FROM ActivityParticipant ap
       WHERE ap.activity_id = a.activity_id AND ap.status = 'joined') < a.max_participants
RETURNING user_id, activity_id, status;

\echo '--- 3.C: Mehmet tries to join -> INSERT 0 0, the activity is full'
INSERT INTO ActivityParticipant (user_id, activity_id)
SELECT (SELECT user_id FROM "User" WHERE email = 'mehmet.ozturk@example.com'), a.activity_id
FROM Activity a
WHERE a.title = 'Galata walking tour'
  AND a.status = 'active'
  AND (SELECT COUNT(*) FROM ActivityParticipant ap
       WHERE ap.activity_id = a.activity_id AND ap.status = 'joined') < a.max_participants;

\echo '--- 3.R: participants of the activity, with their names'
SELECT u.first_name || ' ' || u.last_name AS participant, ap.status, ap.joined_at
FROM ActivityParticipant ap
JOIN "User" u ON u.user_id = ap.user_id
JOIN Activity a ON a.activity_id = ap.activity_id
WHERE a.title = 'Galata walking tour'
ORDER BY u.first_name;

\echo '--- 3.U: Can leaves; the row stays, only the status changes'
UPDATE ActivityParticipant
SET status = 'left'
WHERE user_id = (SELECT user_id FROM "User" WHERE email = 'can.demir@example.com')
  AND activity_id = (SELECT activity_id FROM Activity WHERE title = 'Galata walking tour')
RETURNING user_id, activity_id, status;

\echo '--- 3.C: Mehmet tries again -> now there is a free place'
INSERT INTO ActivityParticipant (user_id, activity_id)
SELECT (SELECT user_id FROM "User" WHERE email = 'mehmet.ozturk@example.com'), a.activity_id
FROM Activity a
WHERE a.title = 'Galata walking tour'
  AND a.status = 'active'
  AND (SELECT COUNT(*) FROM ActivityParticipant ap
       WHERE ap.activity_id = a.activity_id AND ap.status = 'joined') < a.max_participants
RETURNING user_id, activity_id, status;



------- Part 4: Delete (D) ----------------------------

\echo '--- 4.D: delete the activity; its participant rows go with it (ON DELETE CASCADE)'
SELECT COUNT(*) AS participants_before FROM ActivityParticipant;
DELETE FROM Activity WHERE title = 'Galata walking tour';
SELECT COUNT(*) AS participants_after FROM ActivityParticipant;

\echo '--- 4.D: delete the demo user; their review goes with it (ON DELETE CASCADE)'
SELECT COUNT(*) AS reviews_before FROM Review;
DELETE FROM "User" WHERE email = 'demo.user@example.com';
SELECT COUNT(*) AS reviews_after FROM Review;

ROLLBACK;
\echo '--- Rolled back: sample data is unchanged.'
