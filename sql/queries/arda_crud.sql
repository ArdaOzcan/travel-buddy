--Owner: Arda Özcan

-- Table 1: Destination

-- Create operation
-- FR-10: Admin Management (Destinations)
INSERT INTO Destination (country_id, name, region, latitude, longitude) VALUES
    (1, 'Nevşehir', 'Central Anatolia', 38.624444, 34.714167);

-- Read operation
-- FR-03 & FR-10: Browse / List Destinations with Country info
SELECT d.destination_id,
       d.name AS city_name,
       d.region,
       c.name AS country_name,
       c.iso2_code,
       d.latitude,
       d.longitude
FROM Destination AS d
JOIN Country AS c ON d.country_id = c.country_id
ORDER BY c.name ASC, d.name ASC;

-- Update operation
-- FR-10: Admin Management (Destinations)
UPDATE Destination
SET region = 'Cappadocia',
    latitude = 38.643333,
    longitude = 34.830833
WHERE country_id = 1 AND name = 'Nevşehir';

-- Delete operation:
-- FR-10: Admin Management (Destinations)
DELETE FROM Destination
WHERE country_id = 1 AND name = 'Nevşehir';


-- Table 2: Match

-- Create operation:
-- FR-04: Send Match Request between overlapping trips at the same destination
INSERT INTO Match (requester_trip_id, target_trip_id, status) VALUES
    (1, 2, 'pending');

-- Read operation:
-- Q-02: Find other active users who have a public trip to the same destination
-- with overlapping dates for each of your upcoming trips, includes their rating
-- and any existing match status, and orders each trip's list by no existing match first,
-- then shared interests, then overlapping days
WITH my_interests AS (
    SELECT interest_id
    FROM UserInterest
    WHERE user_id = %(viewer_id)s
)
SELECT t.trip_id,
       t.user_id,
       CONCAT(u.first_name, ' ', u.last_name) AS traveler_name,
       t.start_date,
       t.end_date,
       t.travel_style,
       COALESCE(ov.max_overlap_days, 0) AS overlap_days,
       COALESCE(si.shared_count, 0)     AS shared_interests,
       si.shared_names                  AS shared_interest_names,
       r.avg_rating,
       COALESCE(r.review_count, 0)      AS review_count
FROM Trip t
JOIN "User" u ON u.user_id = t.user_id
LEFT JOIN LATERAL (
    SELECT MAX(
        LEAST(t.end_date, mt.end_date)
        - GREATEST(t.start_date, mt.start_date) + 1
    ) AS max_overlap_days
    FROM Trip mt
    WHERE mt.user_id = %(viewer_id)s
      AND mt.destination_id = t.destination_id
      AND mt.start_date <= t.end_date
      AND mt.end_date   >= t.start_date
) ov ON %(viewer_id)s IS NOT NULL
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS shared_count,
           STRING_AGG(i.name, ', ' ORDER BY i.name) AS shared_names
    FROM UserInterest ui
    JOIN my_interests mi ON mi.interest_id = ui.interest_id
    JOIN Interest i      ON i.interest_id = ui.interest_id
    WHERE ui.user_id = t.user_id
) si ON %(viewer_id)s IS NOT NULL
LEFT JOIN (
    SELECT reviewed_user_id,
           ROUND(AVG(rating), 1) AS avg_rating,
           COUNT(*)              AS review_count
    FROM Review
    GROUP BY reviewed_user_id
) r ON r.reviewed_user_id = t.user_id
WHERE t.destination_id = %(dest_id)s
  AND t.visibility = 'public'
  AND t.end_date >= CURRENT_DATE
  AND u.account_status <> 'suspended'
ORDER BY (t.user_id = %(viewer_id)s) DESC,
         (COALESCE(ov.max_overlap_days, 0) > 0) DESC,
         COALESCE(si.shared_count, 0) DESC,
         t.start_date ASC;

-- Update operation:
-- FR-05: Accept or reject an incoming pending match request
UPDATE Match
SET status = 'accepted',
    responded_at = CURRENT_TIMESTAMP
WHERE match_id = 1
  AND status = 'pending'
  AND target_trip_id IN (
      SELECT trip_id
      FROM Trip
      WHERE user_id = 1
  );

-- Delete operation:
-- Cancel a pending match request
DELETE FROM Match
WHERE match_id = 5
  AND status = 'pending'
  AND requester_trip_id IN (
      SELECT trip_id
      FROM Trip
      WHERE user_id = 2
  );


-- Complex Query (Q-01): Find other active users who have a public trip to the same destination
-- with overlapping dates for each of your upcoming trips, includes their rating and any existing match status,
-- and orders each trip's list by no existing match first, then shared interests, then overlapping days.
WITH my_trips AS (
    SELECT trip_id, destination_id, start_date, end_date
    FROM Trip
    WHERE user_id = %(uid)s
      AND end_date >= CURRENT_DATE
),
candidates AS (
    SELECT mt.trip_id AS my_trip_id,
           ot.trip_id AS their_trip_id,
           ot.user_id AS their_user_id,
           ot.start_date,
           ot.end_date,
           ot.travel_style,
           LEAST(mt.end_date, ot.end_date) - GREATEST(mt.start_date, ot.start_date) + 1 AS overlap_days,
           sent.status AS sent_status,          -- my trip asked their trip
           inc.status  AS incoming_status,      -- their trip asked my trip
           COALESCE(sent.match_id, inc.match_id) AS match_id,
           (SELECT COUNT(*)
            FROM UserInterest theirs
            JOIN UserInterest mine ON mine.interest_id = theirs.interest_id
                                  AND mine.user_id = %(uid)s
            WHERE theirs.user_id = ot.user_id) AS shared_interests
    FROM my_trips mt
    JOIN Trip ot     ON ot.destination_id = mt.destination_id
                    AND ot.start_date <= mt.end_date
                    AND ot.end_date   >= mt.start_date
    JOIN "User" u    ON u.user_id = ot.user_id
    LEFT JOIN Match sent ON sent.requester_trip_id = mt.trip_id AND sent.target_trip_id = ot.trip_id
    LEFT JOIN Match inc  ON inc.requester_trip_id  = ot.trip_id AND inc.target_trip_id  = mt.trip_id
    WHERE ot.user_id <> %(uid)s
      AND ot.visibility = 'public'
      AND u.account_status <> 'suspended'
),
ranked AS (
    SELECT c.*,
           COUNT(*)     OVER (PARTITION BY c.my_trip_id) AS total_for_trip,
           ROW_NUMBER() OVER (PARTITION BY c.my_trip_id
                              ORDER BY (c.sent_status IS NULL AND c.incoming_status IS NULL) DESC,
                                       c.shared_interests DESC, c.overlap_days DESC, c.their_trip_id) AS rn
    FROM candidates c
)
SELECT r.*,
       u.first_name, u.last_name,
       u.first_name || ' ' || u.last_name AS name,
       u.profile_photo_url,
       rv.avg_rating,
       COALESCE(rv.review_count, 0) AS review_count
FROM ranked r
JOIN "User" u ON u.user_id = r.their_user_id
LEFT JOIN LATERAL (
    SELECT ROUND(AVG(rating), 1) AS avg_rating, COUNT(*) AS review_count
    FROM Review
    WHERE reviewed_user_id = r.their_user_id
) rv ON TRUE
WHERE r.rn <= %(lim)s
ORDER BY r.my_trip_id, r.rn;

