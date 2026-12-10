-- Q-05: Users with the most unresolved reports against them (FR-09)   Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/q05_reported_users.sql
--
-- Builds a moderation queue for admins. For every user with open reports it returns:
--   * how many open reports there are, from how many different reporters,
--   * how many of them are about a message that still exists,
--   * a severity score (each reason has a weight: harassment 3, inappropriate content 2,
--     fake profile 2, spam 1, other 1) and the most common reason,
--   * the user's moderation history (earlier resolved and dismissed reports),
--   * the average rating the user received from travel buddies (FR-08),
--   * how long the oldest open report has been waiting,
-- and suggests an action. Users with at least 3 open reports, or with fewer reports
-- but a severity score of 4 or more, are listed; the most urgent ones come first.
--
-- Techniques: CTEs, CASE, JOINs over 4 tables, COUNT DISTINCT, aggregate FILTER,
-- GROUP BY + HAVING, ROW_NUMBER / DENSE_RANK window functions, correlated subquery,
-- LEFT JOINs, date arithmetic.

WITH open_reports AS (
    SELECT r.report_id,
           r.reporter_id,
           r.reported_user_id,
           r.reported_message_id,
           r.reason,
           r.created_at,
           CASE r.reason
               WHEN 'harassment'            THEN 3
               WHEN 'inappropriate_content' THEN 2
               WHEN 'fake_profile'          THEN 2
               ELSE 1                                   -- spam, other
           END AS severity
    FROM Report r
    WHERE r.status = 'open'
),
per_user AS (
    SELECT o.reported_user_id                 AS user_id,
           COUNT(*)                           AS open_reports,
           COUNT(DISTINCT o.reporter_id)      AS different_reporters,
           SUM(o.severity)                    AS severity_score,
           COUNT(*) FILTER (WHERE o.reason = 'harassment') AS harassment_reports,
           MIN(o.created_at)                  AS oldest_open_report,
           MAX(o.created_at)                  AS last_report_at
    FROM open_reports o
    GROUP BY o.reported_user_id
    HAVING COUNT(*) >= 3 OR SUM(o.severity) >= 4
),
reason_ranked AS (
    -- Most common reason per user (ties: the more serious reason wins)
    SELECT o.reported_user_id AS user_id,
           o.reason,
           ROW_NUMBER() OVER (
               PARTITION BY o.reported_user_id
               ORDER BY COUNT(*) DESC, MAX(o.severity) DESC, o.reason
           ) AS reason_rank
    FROM open_reports o
    WHERE o.reported_user_id IN (SELECT user_id FROM per_user)
    GROUP BY o.reported_user_id, o.reason
),
history AS (
    -- Reports about the same user that admins have already handled
    SELECT r.reported_user_id AS user_id,
           COUNT(*) FILTER (WHERE r.status = 'resolved')  AS past_resolved,
           COUNT(*) FILTER (WHERE r.status = 'dismissed') AS past_dismissed
    FROM Report r
    WHERE r.status <> 'open'
      AND r.reported_user_id IN (SELECT user_id FROM per_user)
    GROUP BY r.reported_user_id
),
ratings AS (
    SELECT rv.reviewed_user_id         AS user_id,
           ROUND(AVG(rv.rating), 2)    AS avg_rating,
           COUNT(*)                    AS review_count
    FROM Review rv
    WHERE rv.reviewed_user_id IN (SELECT user_id FROM per_user)
    GROUP BY rv.reviewed_user_id
)
SELECT DENSE_RANK() OVER (
           ORDER BY p.severity_score DESC, p.open_reports DESC, p.different_reporters DESC
       )                                               AS priority,
       u.user_id,
       u.first_name || ' ' || u.last_name              AS reported_user,
       u.account_status,
       p.open_reports,
       p.different_reporters,
       -- open reports about a message that still exists (deleted messages become NULL)
       (SELECT COUNT(*)
        FROM open_reports o
        JOIN Message m ON m.message_id = o.reported_message_id
        WHERE o.reported_user_id = p.user_id)          AS reported_messages,
       p.severity_score,
       rr.reason                                       AS most_common_reason,
       COALESCE(h.past_resolved, 0)                    AS past_resolved,
       COALESCE(h.past_dismissed, 0)                   AS past_dismissed,
       rt.avg_rating,
       COALESCE(rt.review_count, 0)                    AS review_count,
       (CURRENT_DATE - p.oldest_open_report::DATE)     AS days_waiting,
       p.last_report_at,
       CASE
           WHEN u.account_status = 'suspended'                          THEN 'already suspended'
           WHEN p.harassment_reports >= 2
             OR p.severity_score >= 6
             OR COALESCE(h.past_resolved, 0) >= 1                       THEN 'suspend'
           WHEN p.different_reporters >= 2                              THEN 'warn'
           ELSE 'review'
       END                                             AS suggested_action
FROM per_user p
JOIN "User" u            ON u.user_id   = p.user_id
LEFT JOIN reason_ranked rr ON rr.user_id = p.user_id AND rr.reason_rank = 1
LEFT JOIN history h      ON h.user_id   = p.user_id
LEFT JOIN ratings rt     ON rt.user_id  = p.user_id
ORDER BY priority, p.last_report_at DESC
LIMIT 25;
