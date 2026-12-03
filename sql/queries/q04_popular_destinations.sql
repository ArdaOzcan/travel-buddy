-- Q-04: Most popular destinations by number of upcoming trips (FR-03)   Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/q04_popular_destinations.sql
-- Counts trips (public and private) that have not started yet, per destination, and returns the top 10
-- with their country. Admins can also use it as a statistic.

SELECT d.destination_id,
       d.name             AS city,
       c.name             AS country,
       COUNT(t.trip_id)   AS upcoming_trips,
       MIN(t.start_date)  AS next_trip_starts
FROM Destination d
JOIN Country c ON c.country_id = d.country_id
JOIN Trip t    ON t.destination_id = d.destination_id
WHERE t.start_date > CURRENT_DATE
GROUP BY d.destination_id, d.name, c.name
HAVING COUNT(t.trip_id) >= 1
ORDER BY upcoming_trips DESC, next_trip_starts ASC, city ASC
LIMIT 10;
