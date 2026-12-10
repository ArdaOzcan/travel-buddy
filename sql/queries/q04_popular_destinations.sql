-- Q-04: Most popular destinations by number of upcoming trips (FR-03)   Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/q04_popular_destinations.sql
--
-- For every destination that at least two different travelers are going to, the query returns:
--   * how many upcoming trips and different travelers it has, and its share of all upcoming trips,
--   * how many of those trips overlap with another traveler's trip there (possible travel buddies),
--   * how many match requests were sent and accepted for trips there,
--   * the average trip length and budget,
--   * the interest that its travelers share most often,
-- and ranks the destinations overall and inside their own country. The top 10 are returned.
--
-- Techniques: CTEs, JOINs over 7 tables, aggregate FILTER, correlated EXISTS subquery,
-- GROUP BY + HAVING, ROW_NUMBER / RANK / DENSE_RANK window functions, scalar subquery, LEFT JOINs.

WITH upcoming AS (
    -- Trips that have not started yet
    SELECT t.trip_id,
           t.user_id,
           t.destination_id,
           t.start_date,
           t.end_date,
           t.budget,
           t.visibility,
           (t.end_date - t.start_date + 1) AS trip_days
    FROM Trip t
    WHERE t.start_date > CURRENT_DATE
),
destination_stats AS (
    SELECT up.destination_id,
           COUNT(*)                                        AS upcoming_trips,
           COUNT(DISTINCT up.user_id)                      AS travelers,
           COUNT(*) FILTER (WHERE up.visibility = 'public') AS public_trips,
           -- trips that overlap with a different traveler's trip at the same destination
           COUNT(*) FILTER (WHERE EXISTS (
               SELECT 1
               FROM Trip other
               WHERE other.destination_id = up.destination_id
                 AND other.user_id       <> up.user_id
                 AND other.start_date    <= up.end_date
                 AND other.end_date      >= up.start_date
           ))                                              AS trips_with_overlap,
           ROUND(AVG(up.trip_days), 1)                     AS avg_trip_days,
           ROUND(AVG(up.budget), 2)                        AS avg_budget,
           MIN(up.start_date)                              AS next_trip_starts
    FROM upcoming up
    GROUP BY up.destination_id
    HAVING COUNT(DISTINCT up.user_id) >= 2               -- popular = at least two different travelers
),
destination_matches AS (
    -- Match requests whose target trip is one of the upcoming trips above
    SELECT up.destination_id,
           COUNT(m.match_id)                                   AS match_requests,
           COUNT(m.match_id) FILTER (WHERE m.status = 'accepted') AS accepted_matches
    FROM upcoming up
    JOIN Match m ON m.target_trip_id = up.trip_id
    WHERE up.destination_id IN (SELECT destination_id FROM destination_stats)
    GROUP BY up.destination_id
),
interest_counts AS (
    -- How many travelers of each destination have each interest
    SELECT up.destination_id,
           i.name                      AS interest_name,
           COUNT(DISTINCT up.user_id)  AS interested_travelers,
           ROW_NUMBER() OVER (
               PARTITION BY up.destination_id
               ORDER BY COUNT(DISTINCT up.user_id) DESC, i.name
           )                           AS interest_rank
    FROM upcoming up
    JOIN UserInterest ui ON ui.user_id = up.user_id
    JOIN Interest i      ON i.interest_id = ui.interest_id
    WHERE up.destination_id IN (SELECT destination_id FROM destination_stats)
    GROUP BY up.destination_id, i.name
),
ranked AS (
    SELECT d.destination_id,
           d.name                                   AS city,
           c.name                                   AS country,
           s.upcoming_trips,
           s.travelers,
           s.public_trips,
           s.trips_with_overlap,
           COALESCE(dm.match_requests, 0)           AS match_requests,
           COALESCE(dm.accepted_matches, 0)         AS accepted_matches,
           s.avg_trip_days,
           s.avg_budget,
           ic.interest_name                         AS top_interest,
           s.next_trip_starts,
           ROUND(100.0 * s.upcoming_trips / (SELECT COUNT(*) FROM upcoming), 2) AS share_of_upcoming_pct,
           RANK() OVER (
               ORDER BY s.upcoming_trips DESC, s.travelers DESC, s.trips_with_overlap DESC
           )                                        AS overall_rank,
           DENSE_RANK() OVER (
               PARTITION BY c.country_id
               ORDER BY s.upcoming_trips DESC, s.travelers DESC
           )                                        AS rank_in_country
    FROM destination_stats s
    JOIN Destination d               ON d.destination_id = s.destination_id
    JOIN Country c                   ON c.country_id     = d.country_id
    LEFT JOIN destination_matches dm ON dm.destination_id = s.destination_id
    LEFT JOIN interest_counts ic     ON ic.destination_id = s.destination_id
                                    AND ic.interest_rank  = 1
)
SELECT overall_rank,
       city,
       country,
       rank_in_country,
       upcoming_trips,
       travelers,
       share_of_upcoming_pct,
       trips_with_overlap,
       match_requests,
       accepted_matches,
       avg_trip_days,
       avg_budget,
       top_interest,
       next_trip_starts
FROM ranked
ORDER BY overall_rank, next_trip_starts, city
LIMIT 10;
