-- Q-05: Users with the most unresolved reports against them (FR-09)   Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/q05_reported_users.sql
-- Lists users with at least 3 open reports, together with how many different users
-- reported them and how many different messages were reported, so admins can decide
-- on suspensions.

SELECT u.user_id,
       u.first_name || ' ' || u.last_name       AS reported_user,
       u.account_status,
       COUNT(*)                                 AS open_reports,
       COUNT(DISTINCT r.reporter_id)            AS different_reporters,
       COUNT(DISTINCT m.message_id)             AS reported_messages,
       MAX(r.created_at)                        AS last_report_at
FROM Report r
JOIN "User" u ON u.user_id = r.reported_user_id
LEFT JOIN Message m ON m.message_id = r.reported_message_id
WHERE r.status = 'open'
GROUP BY u.user_id, u.first_name, u.last_name, u.account_status
HAVING COUNT(*) >= 3
ORDER BY open_reports DESC, last_report_at DESC;
