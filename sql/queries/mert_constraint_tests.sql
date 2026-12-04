-- Constraint tests: "User" and Review   Owner: Mert Yaşar
-- Enter to psql: docker compose exec db psql -U postgres -d travel_buddy
-- Exit from psql: \q
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/mert_constraint_tests.sql
-- Every INSERT below is wrong on purpose. Each one must fail with an ERROR.

\echo '--- 1) Same e-mail twice -> UNIQUE'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('ayse.yilmaz@example.com', 'x', 'Ayşe', 'Copy');

\echo '--- 2) E-mail with capital letters -> CHECK chk_user_email_lowercase'
INSERT INTO "User" (email, password_hash, first_name, last_name)
VALUES ('New.User@Example.com', 'x', 'New', 'User');

\echo '--- 3) Unknown role -> CHECK'
INSERT INTO "User" (email, password_hash, first_name, last_name, role)
VALUES ('boss@example.com', 'x', 'Big', 'Boss', 'superuser');

\echo '--- 4) Missing e-mail -> NOT NULL'
INSERT INTO "User" (password_hash, first_name, last_name)
VALUES ('x', 'No', 'Email');

\echo '--- 5) Rating 6 -> CHECK (rating BETWEEN 1 AND 5)'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'hakanozcn@example.com'), 6);

\echo '--- 6) Reviewing yourself -> CHECK chk_review_not_self'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), 5);

\echo '--- 7) Reviewing a user that does not exist -> FOREIGN KEY'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), 9999, 5);

\echo '--- 8) Second review for the same pair -> UNIQUE uq_review_pair'
INSERT INTO Review (reviewer_id, reviewed_user_id, rating)
VALUES ((SELECT user_id FROM "User" WHERE email = 'ayse.yilmaz@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), 2);
