INSERT INTO Country (name, iso2_code, iso3_code) VALUES
    ('Turkey', 'TR', 'TUR'),
    ('Poland', 'PL', 'POL'),
    ('Hungary', 'HU', 'HUN');

INSERT INTO Destination (country_id, name, region, latitude, longitude) VALUES
    (1, 'Istanbul', 'Marmara',         41.008200, 28.978400),
    (2, 'Krakow',   'Lesser Poland',   50.064700, 19.945000),
    (3, 'Budapest', 'Central Hungary', 47.497900, 19.040200);

INSERT INTO Interest (name, description) VALUES
    ('Architecture', 'Discovering historic buildings, bridges, and modern cityscapes.'),
    ('Road Trips', 'Driving scenic routes and exploring small towns along the way.'),
    ('Festivals & Events', 'Joining local cultural festivals, parades, and seasonal events.'),
    ('Hiking', 'Exploring mountain trails, national parks, and scenic nature routes.'),
    ('Museums', 'Visiting art galleries, history museums, and cultural exhibitions.');

INSERT INTO Trip (destination_id, traveler_name, start_date, end_date, travel_style) VALUES
    (1, 'Arda', '2026-12-10', '2026-12-15', 'backpacking'),
    (2, 'Mert', '2026-12-12', '2026-12-18', 'budget');

-- Sample data: "User"                 Owner: Mert Yaşar
-- Demo password for every account: Password123!  (stored as a bcrypt hash)
-- 2 admins, 8 active travelers, 1 passive and 1 suspended account

INSERT INTO "User"
    (email, password_hash, role, account_status, first_name, last_name,
     birth_date, gender, bio, primary_language, travel_style, created_at)
VALUES
    ('yasarm23@itu.edu.tr',      '$2b$12$QwhXq54HL3mECCHOicLj4uNbKNtYMR5ds4xuI7K18RoXYZTE8QWIa',  'admin', 'active',    'Mert',   'Yaşar',    '1995-02-14', 'male', 'Platform admin.', 'Turkish', 'comfort', '2026-01-10 09:00'),
    ('ozcanar23@itu.edu.tr',    '$2b$12$GmwvvQff95wKyF3oZg/2bufjidtKIhyPVAyh3sHvcfU.ysn.B5SFC',  'admin', 'active',    'Arda',   'Özcan',  '1990-08-30', 'male',   'Platform admin.', 'English', 'comfort', '2026-01-10 09:05'),
    ('ayse.yilmaz@example.com',    '$2b$12$RscnXdzMv6f/w8DBmv.ndua7aZcMXYsctkyV44hTFL4TLt655.3mu',  'user',  'active',    'Ayşe',   'Yılmaz',  '1999-04-12', 'female', 'Museums by day, street food by night.', 'Turkish', 'backpacking', '2026-03-02 18:41'),
    ('can.demir@example.com',      '$2b$12$zNLu2G7srWOspiiKtmyw/uvVcjRj6wIVu/eToLcJ21hZW0ehJyaxC',  'user',  'active',    'Can',    'Demir',   '1998-11-03', 'male',   'Hiking and photography, always on a budget.', 'Turkish', 'budget', '2026-03-05 21:12'),
    ('hakanozcn@example.com',   '$2b$12$WdE/xLpzk59Nlf07E0CWiO2lrjNLjmzdB2YW//UFrU3rtZKC.03fy',  'user',  'active',    'Hakan',   'Özcan', '1997-06-21', 'male', 'Climbing, kayaking, anything outdoors.', 'German', 'adventure', '2026-03-19 08:27'),
    ('sungurkyr@example.com',  '$2b$12$ycEJiySRv1i7eebr.Hg3KuU5KfPWWAJMFndYPnG1yrIByD8HiPNTq',  'user',  'active',    'Sungur', 'Kayra',  '1994-01-09', 'male',   'Good food, good hotels, slow mornings.', 'Spanish', 'luxury', '2026-04-11 14:03'),
    ('ilkaytopcu@example.com',   '$2b$12$LGDYajag50wfyLm5iAu8ZuBK2Hu4/4O/utKdojfdOsY8odGJCkYO.',  'user',  'active',    'İlkay',   'Topçu', '2000-09-17', 'male', 'Student, hostels and night trains.', 'English', 'budget', '2026-04-23 10:55'),
    ('mehmet.ozturk@example.com',  '$2b$12$.SoxSzw7NxClTzROAT7UrOl3L2BugggmpMMSuTMXlbJkewNoY.Evy',  'user',  'active',    'Mehmet', 'Öztürk',  '1996-03-28', 'male',   'Mountains first, cities second.', 'Turkish', 'adventure', '2026-05-07 19:30'),
    ('ivaozcan@example.com',    '$2b$12$qQEiS1ygKfrG2M4A5T0yyOIWUEwWd43gcMTB1kKvEVlpWZw7YIlUy',  'user',  'active',    'Iva',  'Özcan',   '2001-12-05', 'female', 'Art history student who loves old towns.', 'Italian', 'comfort', '2026-05-15 16:48'),
    ('kuki@example.com',    '$2b$12$EwWIODMsB0K5SJuo0naOq.iHM/zmdLK3RcamryR/OXjUpr00yerWK',  'user',  'passive',   'Kuki',  'Özcan',   '1993-07-11', 'female',   NULL, 'German', 'backpacking', '2026-06-01 11:20'),
    ('zeynep.arslan@example.com',  '$2b$12$mKj5IhJhpvOamVInT.Z8RuSLqo6danH01GatO7mvXfFIVAupPiq3y', 'user',  'active',    'Zeynep', 'Arslan',  '2002-05-19', 'prefer_not_to_say', 'First solo trip this year.', 'Turkish', 'budget', '2026-06-14 22:05'),
    ('akkayabasar@example.com',      '$2b$12$a.l0IjLKquaEh542ZQ60QurWA6MkgGjQSFjB032DJZQaPr7pgSfIG', 'user',  'suspended', 'Başar',   'Akkaya',    '1991-10-25', 'male',   NULL, 'English', 'luxury', '2026-07-03 13:37');


INSERT INTO UserInterest (user_id, interest_id) VALUES
    (1,1),
    (1,3),
    (2,1),
    (2,2),
    (2,5);


    -- Sample data: Review                 Owner: Mert Yaşar
-- Users are found by e-mail, so the file does not depend on generated ids.
-- Each pair should later get an accepted match on a finished trip in the Trip/Match sample data.

INSERT INTO Review (reviewer_id, reviewed_user_id, rating, comment, created_at)
SELECT reviewer.user_id, reviewed.user_id, v.rating, v.comment, v.created_at::TIMESTAMP
FROM (VALUES
    ('can.demir@example.com',     'ayse.yilmaz@example.com',   5, 'Ayşe planned the whole museum route in Rome. Highly recommended.', '2026-09-21 20:10'),
    ('ayse.yilmaz@example.com',   'can.demir@example.com',     5, 'Perfect buddy for Rome, we split every cost fairly.',              '2026-09-22 09:45'),
    ('ilkaytopcu@example.com',    'ayse.yilmaz@example.com',   5, 'Friendly and organised, would travel together again.',             '2026-10-04 18:02'),
    ('ayse.yilmaz@example.com',   'ilkaytopcu@example.com',    4, 'Fun to travel with, a bit late in the mornings.',                  '2026-10-05 11:30'),
    ('hakanozcn@example.com',     'ayse.yilmaz@example.com',   5, 'Great company on the Barcelona food tour.',                        '2026-10-19 21:15'),
    ('mehmet.ozturk@example.com', 'can.demir@example.com',     5, 'Great hiking partner in Cappadocia.',                              '2026-08-30 17:40'),
    ('zeynep.arslan@example.com', 'can.demir@example.com',     3, 'Nice person, but changed our plans often.',                        '2026-11-02 12:05'),
    ('can.demir@example.com',     'zeynep.arslan@example.com', 4, 'Easy-going and on time.',                                          '2026-11-02 19:50'),
    ('hakanozcn@example.com',     'mehmet.ozturk@example.com', 4, 'Strong climber, a little too competitive.',                        '2026-08-12 08:25'),
    ('mehmet.ozturk@example.com', 'hakanozcn@example.com',     5, 'Best adventure buddy so far.',                                     '2026-08-12 10:00'),
    ('sungurkyr@example.com',     'ivaozcan@example.com',      5, 'Knew every gallery in Florence.',                                  '2026-07-28 22:30'),
    ('ivaozcan@example.com',      'sungurkyr@example.com',     4, 'Great restaurants, expensive taste.',                              '2026-07-29 09:15'),
    ('ilkaytopcu@example.com',    'akkayabasar@example.com',   1, 'Kept asking me to pay for everything.',                            '2026-09-09 23:05')
) AS v(reviewer_email, reviewed_email, rating, comment, created_at)
JOIN "User" reviewer ON reviewer.email = v.reviewer_email
JOIN "User" reviewed ON reviewed.email = v.reviewed_email;

INSERT INTO Match (requester_trip_id, target_trip_id, status, responded_at) VALUES
(1, 2, 'accepted', CURRENT_TIMESTAMP);
