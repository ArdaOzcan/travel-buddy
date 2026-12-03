--Owner: Arda Özcan

-- Table 1: Destination

--FR-10: Admin Management (Destinations)
--create operation
INSERT INTO Destination (country_id, name, region, latitude, longitude) VALUES
    (1, 'Nevşehir', 'Central Anatolia', 38.624444, 34.714167);

--FR-03 & FR-10: Browse / List Destinations with Country info
--read operation
SELECT d.destination_id,
       d.name AS city_name,
       d.region,
       c.name AS country_name,
       c.iso2, -- change to iso2_code
       d.latitude,
       d.longitude
FROM Destination AS d
JOIN Country AS c ON d.country_id = c.country_id
ORDER BY c.name ASC, d.name ASC;

--FR-10: Admin Management (Destinations)
--update operation
UPDATE Destination
SET region = 'Cappadocia',
    latitude = 38.643333,
    longitude = 34.830833
WHERE country_id = 1 AND name = 'Nevşehir';

--FR-10: Admin Management (Destinations)
--delete operation (blocked by ON DELETE RESTRICT if referenced by Trip or Activity)
DELETE FROM Destination
WHERE country_id = 1 AND name = 'Nevşehir';


-- Table 2: Match

--FR-04: Send Match Request between overlapping trips at the same destination
--create operation
INSERT INTO Match (requester_trip_id, target_trip_id, status) VALUES
    (1, 2, 'pending');

--FR-05: List incoming pending match requests for a user's trip (Q-02)
--read operation
SELECT m.match_id,
       m.status,
       m.created_at,
       req_u.user_id AS requester_id,
       req_u.first_name,
       req_u.last_name,
       d.name AS destination_name,
       req_t.start_date AS requester_start_date,
       req_t.end_date AS requester_end_date
FROM Match AS m
JOIN Trip AS target_t ON m.target_trip_id = target_t.trip_id
JOIN Trip AS req_t ON m.requester_trip_id = req_t.trip_id
JOIN "User" AS req_u ON req_t.user_id = req_u.user_id
JOIN Destination AS d ON target_t.destination_id = d.destination_id
WHERE target_t.user_id = 1
  AND m.status = 'pending'
ORDER BY m.created_at DESC;

--FR-05: Accept or reject an incoming pending match request
--update operation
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

--Cancel / Withdraw an outgoing pending match request
--delete operation
DELETE FROM Match
WHERE match_id = 5
  AND status = 'pending'
  AND requester_trip_id IN (
      SELECT trip_id
      FROM Trip
      WHERE user_id = 2
  );


--Additional Complex Query (Q-01): Find compatible travelers for a given trip (e.g. trip_id = 10),
--with overlapping dates at the same destination, excluding already matched trips, ranked by shared interests.
SELECT other_t.trip_id AS candidate_trip_id,
       other_u.user_id AS candidate_user_id,
       other_u.first_name,
       other_u.last_name,
       other_t.start_date,
       other_t.end_date,
       other_t.travel_style,
       COUNT(ui_other.interest_id) AS shared_interest_count
FROM Trip AS my_t
JOIN Trip AS other_t
    ON my_t.destination_id = other_t.destination_id
   AND my_t.user_id <> other_t.user_id
   AND other_t.visibility = 'public'
   AND other_t.start_date <= my_t.end_date
   AND other_t.end_date >= my_t.start_date
JOIN "User" AS other_u
    ON other_t.user_id = other_u.user_id
   AND other_u.account_status = 'active'
LEFT JOIN UserInterest AS ui_my
    ON ui_my.user_id = my_t.user_id
LEFT JOIN UserInterest AS ui_other
    ON ui_other.user_id = other_u.user_id
   AND ui_other.interest_id = ui_my.interest_id
WHERE my_t.trip_id = 10
  AND NOT EXISTS (
      SELECT 1
      FROM Match AS m
      WHERE (m.requester_trip_id = my_t.trip_id AND m.target_trip_id = other_t.trip_id)
         OR (m.requester_trip_id = other_t.trip_id AND m.target_trip_id = my_t.trip_id)
  )
GROUP BY other_t.trip_id,
         other_u.user_id,
         other_u.first_name,
         other_u.last_name,
         other_t.start_date,
         other_t.end_date,
         other_t.travel_style
ORDER BY shared_interest_count DESC, other_t.start_date ASC
LIMIT 20;
