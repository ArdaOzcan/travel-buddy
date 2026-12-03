-- Sample data: Review                 Owner: Mert Yaşar
-- Users are found by e-mail, so the file does not depend on generated ids
-- Each pair should later get an accepted match on a finished trip in the Trip/Match sample data

INSERT INTO Review (reviewer_id, reviewed_user_id, rating, comment, created_at)
SELECT reviewer.user_id, reviewed.user_id, v.rating, v.comment, v.created_at::TIMESTAMP
FROM (VALUES
    ('can.demir@example.com',     'ayse.yilmaz@example.com',   5, 'Ayşe planned the whole museum route in Rome. Highly recommended.', '2026-09-21 20:10'),
    ('ayse.yilmaz@example.com',   'can.demir@example.com',     5, 'Perfect buddy for Rome, we split every cost fairly.',              '2026-09-22 09:45'),
    ('emma.johnson@example.com',  'ayse.yilmaz@example.com',   5, 'Friendly and organised, would travel together again.',             '2026-10-04 18:02'),
    ('ayse.yilmaz@example.com',   'emma.johnson@example.com',  4, 'Fun to travel with, a bit late in the mornings.',                  '2026-10-05 11:30'),
    ('lena.schmidt@example.com',  'ayse.yilmaz@example.com',   5, 'Great company on the Barcelona food tour.',                        '2026-10-19 21:15'),
    ('mehmet.ozturk@example.com', 'can.demir@example.com',     5, 'Great hiking partner in Cappadocia.',                              '2026-08-30 17:40'),
    ('zeynep.arslan@example.com', 'can.demir@example.com',     3, 'Nice person, but changed our plans often.',                        '2026-11-02 12:05'),
    ('can.demir@example.com',     'zeynep.arslan@example.com', 4, 'Easy-going and on time.',                                          '2026-11-02 19:50'),
    ('lena.schmidt@example.com',  'mehmet.ozturk@example.com', 4, 'Strong climber, a little too competitive.',                        '2026-08-12 08:25'),
    ('mehmet.ozturk@example.com', 'lena.schmidt@example.com',  5, 'Best adventure buddy so far.',                                     '2026-08-12 10:00'),
    ('carlos.garcia@example.com', 'sofia.rossi@example.com',   5, 'Knew every gallery in Florence.',                                  '2026-07-28 22:30'),
    ('sofia.rossi@example.com',   'carlos.garcia@example.com', 4, 'Great restaurants, expensive taste.',                              '2026-07-29 09:15'),
    ('emma.johnson@example.com',  'ryan.cole@example.com',     1, 'Kept asking me to pay for everything.',                            '2026-09-09 23:05')
) AS v(reviewer_email, reviewed_email, rating, comment, created_at)
JOIN "User" reviewer ON reviewer.email = v.reviewer_email
JOIN "User" reviewed ON reviewed.email = v.reviewed_email;
