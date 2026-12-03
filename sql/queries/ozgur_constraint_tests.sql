-- Constraint tests: Trip and Report   Owner: Özgür Özcan
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/ozgur_constraint_tests.sql
-- Every statement below is wrong on purpose. Each one must fail with an ERROR.

\echo '--- 1) Trip ends before it starts -> CHECK chk_trip_dates (NFR-02)'
INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-02-10', '2027-02-05');

\echo '--- 2) Negative budget -> CHECK chk_trip_budget'
INSERT INTO Trip (user_id, destination_id, start_date, end_date, budget)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-02-01', '2027-02-05', -50);

\echo '--- 3) Unknown travel style -> CHECK chk_trip_travel_style'
INSERT INTO Trip (user_id, destination_id, start_date, end_date, travel_style)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-02-01', '2027-02-05', 'cruise');

\echo '--- 4) Unknown visibility -> CHECK chk_trip_visibility'
INSERT INTO Trip (user_id, destination_id, start_date, end_date, visibility)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT destination_id FROM Destination WHERE name = 'Istanbul'),
        '2027-02-01', '2027-02-05', 'friends');

\echo '--- 5) Trip without an owner -> NOT NULL user_id'
INSERT INTO Trip (destination_id, start_date, end_date)
VALUES ((SELECT destination_id FROM Destination WHERE name = 'Istanbul'), '2027-02-01', '2027-02-05');

\echo '--- 6) Trip to a destination that does not exist -> FOREIGN KEY fk_trip_destination'
INSERT INTO Trip (user_id, destination_id, start_date, end_date)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), 9999, '2027-02-01', '2027-02-05');

\echo '--- 7) Delete a destination that trips still use -> FK RESTRICT'
DELETE FROM Destination WHERE name = 'Istanbul';

\echo '--- 8) Reporting yourself -> CHECK chk_report_not_self'
INSERT INTO Report (reporter_id, reported_user_id, reason)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'), 'spam');

\echo '--- 9) Unknown reason -> CHECK chk_report_reason'
INSERT INTO Report (reporter_id, reported_user_id, reason)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'akkayabasar@example.com'), 'boring');

\echo '--- 10) Unknown status -> CHECK chk_report_status'
INSERT INTO Report (reporter_id, reported_user_id, reason, status)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'akkayabasar@example.com'), 'spam', 'closed');

\echo '--- 11) Report without a reason -> NOT NULL reason'
INSERT INTO Report (reporter_id, reported_user_id)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'akkayabasar@example.com'));

\echo '--- 12) Report about a message that does not exist -> FOREIGN KEY fk_report_message'
INSERT INTO Report (reporter_id, reported_user_id, reported_message_id, reason)
VALUES ((SELECT user_id FROM "User" WHERE email = 'can.demir@example.com'),
        (SELECT user_id FROM "User" WHERE email = 'akkayabasar@example.com'), 999999, 'spam');
