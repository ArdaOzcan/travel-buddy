-- Owner: Ahmet İlkay Topçu — Functional Requirements: FR-02 (Profile & Interests) & FR-07 (Shared Activities)
-- Tables: "User", Interest, UserInterest, Activity, ActivityParticipant (with Destination, Country, Trip, Match)
-- Purpose: Self-contained CRUD & complex query demonstration (rolls back all temporary data)
-- Run with:
--   docker exec -i travel_buddy_db psql -U postgres -d travel_buddy -v ON_ERROR_STOP=1 < sql/queries/ilkay_crud_demo.sql

BEGIN;

\echo '================================================================='
\echo 'SECTION 1: FR-02 - Profile & UserInterest CRUD'
\echo '================================================================='

-- Setup temporary travelers and interests inside this transaction
INSERT INTO "User" (
    email, password_hash, first_name, last_name,
    birth_date, gender, primary_language, travel_style, bio, profile_photo_url
)
VALUES (
    'ilkay.demo.organizer@example.com',
    '$2b$12$abcdefghijklmnopqrstuvABCDEFGHIJKLMNOPQRSTUVWXYZ01234',
    'Ilkay', 'Organizer',
    DATE '1999-05-14', 'prefer_not_to_say', 'Turkish', 'backpacking',
    'Enjoying historic neighborhoods and scenic hikes.',
    'https://example.com/photos/ilkay-demo.jpg'
)
RETURNING user_id AS demo_u1 \gset

INSERT INTO "User" (
    email, password_hash, first_name, last_name,
    birth_date, gender, primary_language, travel_style
)
VALUES (
    'ilkay.demo.participant@example.com',
    '$2b$12$abcdefghijklmnopqrstuvABCDEFGHIJKLMNOPQRSTUVWXYZ01234',
    'Deniz', 'Companion',
    DATE '2000-08-22', 'female', 'English', 'comfort'
)
RETURNING user_id AS demo_u2 \gset

INSERT INTO "User" (
    email, password_hash, first_name, last_name, travel_style
)
VALUES (
    'ilkay.demo.nointerest@example.com',
    '$2b$12$abcdefghijklmnopqrstuvABCDEFGHIJKLMNOPQRSTUVWXYZ01234',
    'Ece', 'NoInterests', 'budget'
)
RETURNING user_id AS demo_u3 \gset

INSERT INTO Interest (name, description)
VALUES ('Astrophotography Demo', 'Night-sky photography in low-light reserves.')
RETURNING interest_id AS int_astro \gset

INSERT INTO Interest (name, description)
VALUES ('Culinary Walks Demo', 'Guided street food and neighborhood tasting tours.')
RETURNING interest_id AS int_culinary \gset

INSERT INTO Interest (name, description)
VALUES ('Thermal Baths Demo', 'Traditional mineral hot springs and bathhouses.')
RETURNING interest_id AS int_thermal \gset

\echo '--- 1.1 CREATE (UserInterest): Assign initial interests to demo travelers'
INSERT INTO UserInterest (user_id, interest_id)
VALUES
    (:demo_u1, :int_astro),
    (:demo_u1, :int_culinary),
    (:demo_u2, :int_astro)
RETURNING user_id, interest_id, created_at;

\echo '--- 1.2 READ ("User" + UserInterest + Interest): Read profile & interests (no password_hash)'
SELECT u.user_id,
       u.first_name,
       u.last_name,
       u.email,
       u.birth_date,
       u.gender,
       u.primary_language,
       u.travel_style,
       u.bio,
       u.profile_photo_url,
       i.interest_id,
       i.name AS interest_name
FROM "User" AS u
JOIN UserInterest AS ui ON ui.user_id = u.user_id
JOIN Interest AS i      ON i.interest_id = ui.interest_id
WHERE u.user_id = :demo_u1
ORDER BY i.name ASC;

\echo '--- 1.3 UPDATE (FR-02 Atomic Profile & Interest Set Replacement):'
UPDATE "User"
SET travel_style = 'adventure',
    primary_language = 'Turkish, English',
    bio = 'Updated bio: dark-sky stargazing, mountain trails, and thermal baths.'
WHERE user_id = :demo_u1
RETURNING user_id, first_name, last_name, travel_style, primary_language, bio;

DELETE FROM UserInterest
WHERE user_id = :demo_u1;

INSERT INTO UserInterest (user_id, interest_id)
VALUES
    (:demo_u1, :int_astro),
    (:demo_u1, :int_thermal)
RETURNING user_id, interest_id;

SELECT u.user_id,
       u.first_name || ' ' || u.last_name AS full_name,
       u.travel_style,
       u.primary_language,
       i.interest_id,
       i.name AS interest_name
FROM "User" AS u
JOIN UserInterest AS ui ON ui.user_id = u.user_id
JOIN Interest AS i      ON i.interest_id = ui.interest_id
WHERE u.user_id = :demo_u1
ORDER BY i.name ASC;

\echo '--- 1.4 DELETE (UserInterest): Remove one interest from traveler profile'
DELETE FROM UserInterest
WHERE user_id = :demo_u1
  AND interest_id = :int_thermal
RETURNING user_id, interest_id;


\echo '================================================================='
\echo 'SECTION 2: FR-07 - Shared Activities & Participants CRUD'
\echo '================================================================='

-- Pick an existing destination, create two overlapping trips, and an accepted match
SELECT destination_id AS demo_dest
FROM Destination
ORDER BY destination_id ASC
LIMIT 1 \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date, budget, travel_style, visibility)
VALUES (:demo_u1, :demo_dest, CURRENT_DATE + 5, CURRENT_DATE + 10, 850.00, 'adventure', 'public')
RETURNING trip_id AS demo_trip_u1 \gset

INSERT INTO Trip (user_id, destination_id, start_date, end_date, budget, travel_style, visibility)
VALUES (:demo_u2, :demo_dest, CURRENT_DATE + 6, CURRENT_DATE + 12, 950.00, 'comfort', 'public')
RETURNING trip_id AS demo_trip_u2 \gset

INSERT INTO Match (requester_trip_id, target_trip_id, status, responded_at)
VALUES (:demo_trip_u1, :demo_trip_u2, 'accepted', CURRENT_TIMESTAMP)
RETURNING match_id AS demo_match \gset

\echo '--- 2.1 CREATE (Activity & ActivityParticipant): Organizer creates activity and matched traveler joins'
INSERT INTO Activity (
    organizer_id, destination_id, title, description,
    start_time, end_time, meeting_point, estimated_cost, max_participants
)
VALUES (
    :demo_u1,
    :demo_dest,
    'FR-07 Sunset Walking Tour Demo',
    'Evening walk through historic streets with photo stops.',
    CURRENT_DATE + INTERVAL '7 days 17 hours',
    CURRENT_DATE + INTERVAL '7 days 20 hours',
    'Central Station Main Entrance',
    15.00,
    5
)
RETURNING activity_id AS demo_act \gset

SELECT activity_id, organizer_id, destination_id, title, start_time, end_time,
       meeting_point, estimated_cost, max_participants, status
FROM Activity
WHERE activity_id = :demo_act;

INSERT INTO ActivityParticipant (user_id, activity_id, status)
VALUES
    (:demo_u1, :demo_act, 'joined'),
    (:demo_u2, :demo_act, 'joined')
RETURNING user_id, activity_id, status, joined_at;

\echo '--- 2.2 READ (Activity + Destination + Country + "User" + ActivityParticipant): List active activities with joined count'
SELECT a.activity_id,
       a.title,
       d.name AS city,
       c.name AS country_name,
       u.first_name || ' ' || u.last_name AS organizer_name,
       a.start_time,
       a.end_time,
       a.meeting_point,
       COUNT(ap.user_id) FILTER (WHERE ap.status = 'joined') AS joined_count,
       a.max_participants,
       a.status
FROM Activity AS a
JOIN Destination AS d          ON d.destination_id = a.destination_id
JOIN Country AS c              ON c.country_id = d.country_id
JOIN "User" AS u               ON u.user_id = a.organizer_id
LEFT JOIN ActivityParticipant AS ap ON ap.activity_id = a.activity_id
WHERE a.status = 'active'
GROUP BY a.activity_id, d.name, c.name, u.first_name, u.last_name
ORDER BY (a.activity_id = :demo_act) DESC, a.start_time ASC
LIMIT 10;

\echo '--- 2.3 UPDATE (Activity & ActivityParticipant): Organizer updates activity and participant leaves'
UPDATE Activity
SET title = 'FR-07 Sunset Walking & Photo Tour (Updated)',
    meeting_point = 'Old Town Clock Tower',
    max_participants = 6
WHERE activity_id = :demo_act
  AND organizer_id = :demo_u1
RETURNING activity_id, title, meeting_point, max_participants, status;

UPDATE ActivityParticipant
SET status = 'left'
WHERE activity_id = :demo_act
  AND user_id = :demo_u2
  AND status = 'joined'
RETURNING user_id, activity_id, status;

\echo '--- 2.4 DELETE (Activity) & ON DELETE CASCADE check on ActivityParticipant'
SELECT COUNT(*) AS participants_before_delete
FROM ActivityParticipant
WHERE activity_id = :demo_act;

DELETE FROM Activity
WHERE activity_id = :demo_act
  AND organizer_id = :demo_u1
RETURNING activity_id, title;

SELECT COUNT(*) AS participants_after_delete
FROM ActivityParticipant
WHERE activity_id = :demo_act;


\echo '================================================================='
\echo 'SECTION 3: Complex Queries (FR-02 & FR-07)'
\echo '================================================================='

\echo '--- 3.1 FR-02 Complex Query: Travelers sharing an interest or having no interests selected'
SELECT u.user_id,
       u.first_name,
       u.last_name,
       u.email,
       u.travel_style,
       i.interest_id,
       i.name AS interest_name
FROM "User" AS u
LEFT JOIN UserInterest AS ui ON u.user_id = ui.user_id
LEFT JOIN Interest AS i      ON ui.interest_id = i.interest_id
WHERE u.user_id IN (
    SELECT DISTINCT ui1.user_id
    FROM UserInterest AS ui1
    JOIN UserInterest AS ui2
        ON ui1.interest_id = ui2.interest_id
       AND ui1.user_id <> ui2.user_id
)
   OR ui.interest_id IS NULL
ORDER BY (u.user_id IN (:demo_u1, :demo_u2, :demo_u3)) DESC,
         u.user_id ASC,
         ui.interest_id ASC
LIMIT 10;

\echo '--- 3.2 FR-07 Complex Query: Active upcoming activities occupancy & remaining capacity summary'
SELECT a.activity_id,
       a.title,
       d.name AS city,
       c.name AS country_name,
       u.first_name || ' ' || u.last_name AS organizer_name,
       COUNT(ap.user_id) FILTER (WHERE ap.status = 'joined') AS joined_count,
       a.max_participants,
       (a.max_participants - COUNT(ap.user_id) FILTER (WHERE ap.status = 'joined')) AS remaining_spots,
       ROUND(
           100.0 * COUNT(ap.user_id) FILTER (WHERE ap.status = 'joined') / a.max_participants,
           1
       ) AS occupancy_pct
FROM Activity AS a
JOIN Destination AS d               ON d.destination_id = a.destination_id
JOIN Country AS c                   ON c.country_id = d.country_id
JOIN "User" AS u                    ON u.user_id = a.organizer_id
LEFT JOIN ActivityParticipant AS ap ON ap.activity_id = a.activity_id
WHERE a.status = 'active'
  AND a.start_time >= CURRENT_TIMESTAMP
  AND u.account_status <> 'suspended'
GROUP BY a.activity_id, d.name, c.name, u.first_name, u.last_name
HAVING COUNT(ap.user_id) FILTER (WHERE ap.status = 'joined') < a.max_participants
ORDER BY occupancy_pct DESC, a.start_time ASC
LIMIT 10;

ROLLBACK;
\echo '--- All FR-02 & FR-07 demo changes rolled back cleanly; database state is unchanged.'
