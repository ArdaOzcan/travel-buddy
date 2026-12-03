-- CRUD demo: "User" and Review        Owner: Mert Yaşar
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/mert_crud_demo.sql
-- Everything runs in one transaction and is rolled back at the end,
-- so the sample data is unchanged after the demo.

BEGIN;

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

\echo '--- D: delete the user; their review is removed by ON DELETE CASCADE'
SELECT COUNT(*) AS reviews_before FROM Review;
DELETE FROM "User" WHERE email = 'demo.user@example.com';
SELECT COUNT(*) AS reviews_after FROM Review;

ROLLBACK;
\echo '--- Rolled back: sample data is unchanged.'
