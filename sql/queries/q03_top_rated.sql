-- Q-03: Top rated travelers with at least 3 reviews (FR-08)    Owner: Mert Yaşar
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/q03_top_rated.sql

SELECT u.user_id,
       u.first_name || ' ' || u.last_name AS full_name,
       COUNT(*)                AS review_count,
       ROUND(AVG(r.rating), 2) AS avg_rating
FROM Review r
JOIN "User" u ON u.user_id = r.reviewed_user_id
WHERE u.account_status = 'active'
GROUP BY u.user_id, u.first_name, u.last_name
HAVING COUNT(*) >= 3
ORDER BY avg_rating DESC, review_count DESC
LIMIT 10;
