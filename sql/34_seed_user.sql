-- Sample data: "User"                 Owner: Mert Yaşar
-- Demo password for every account: Password123!  (stored as a bcrypt hash)
-- 2 admins, 8 active travelers, 1 passive and 1 suspended account

INSERT INTO "User"
    (email, password_hash, role, account_status, first_name, last_name,
     birth_date, gender, bio, primary_language, travel_style, created_at)
VALUES
    ('elif.kaya@example.com',      '$2b$12$QwhXq54HL3mECCHOicLj4uNbKNtYMR5ds4xuI7K18RoXYZTE8QWIa',  'admin', 'active',    'Elif',   'Kaya',    '1995-02-14', 'female', 'Platform admin.', 'Turkish', 'comfort', '2026-01-10 09:00'),
    ('john.miller@example.com',    '$2b$12$GmwvvQff95wKyF3oZg/2bufjidtKIhyPVAyh3sHvcfU.ysn.B5SFC',  'admin', 'active',    'John',   'Miller',  '1990-08-30', 'male',   'Platform admin.', 'English', 'comfort', '2026-01-10 09:05'),
    ('ayse.yilmaz@example.com',    '$2b$12$RscnXdzMv6f/w8DBmv.ndua7aZcMXYsctkyV44hTFL4TLt655.3mu',  'user',  'active',    'Ayşe',   'Yılmaz',  '1999-04-12', 'female', 'Museums by day, street food by night.', 'Turkish', 'backpacking', '2026-03-02 18:41'),
    ('can.demir@example.com',      '$2b$12$zNLu2G7srWOspiiKtmyw/uvVcjRj6wIVu/eToLcJ21hZW0ehJyaxC',  'user',  'active',    'Can',    'Demir',   '1998-11-03', 'male',   'Hiking and photography, always on a budget.', 'Turkish', 'budget', '2026-03-05 21:12'),
    ('lena.schmidt@example.com',   '$2b$12$WdE/xLpzk59Nlf07E0CWiO2lrjNLjmzdB2YW//UFrU3rtZKC.03fy',  'user',  'active',    'Lena',   'Schmidt', '1997-06-21', 'female', 'Climbing, kayaking, anything outdoors.', 'German', 'adventure', '2026-03-19 08:27'),
    ('carlos.garcia@example.com',  '$2b$12$ycEJiySRv1i7eebr.Hg3KuU5KfPWWAJMFndYPnG1yrIByD8HiPNTq',  'user',  'active',    'Carlos', 'García',  '1994-01-09', 'male',   'Good food, good hotels, slow mornings.', 'Spanish', 'luxury', '2026-04-11 14:03'),
    ('emma.johnson@example.com',   '$2b$12$LGDYajag50wfyLm5iAu8ZuBK2Hu4/4O/utKdojfdOsY8odGJCkYO.',  'user',  'active',    'Emma',   'Johnson', '2000-09-17', 'female', 'Student, hostels and night trains.', 'English', 'budget', '2026-04-23 10:55'),
    ('mehmet.ozturk@example.com',  '$2b$12$.SoxSzw7NxClTzROAT7UrOl3L2BugggmpMMSuTMXlbJkewNoY.Evy',  'user',  'active',    'Mehmet', 'Öztürk',  '1996-03-28', 'male',   'Mountains first, cities second.', 'Turkish', 'adventure', '2026-05-07 19:30'),
    ('sofia.rossi@example.com',    '$2b$12$qQEiS1ygKfrG2M4A5T0yyOIWUEwWd43gcMTB1kKvEVlpWZw7YIlUy',  'user',  'active',    'Sofia',  'Rossi',   '2001-12-05', 'female', 'Art history student who loves old towns.', 'Italian', 'comfort', '2026-05-15 16:48'),
    ('lukas.weber@example.com',    '$2b$12$EwWIODMsB0K5SJuo0naOq.iHM/zmdLK3RcamryR/OXjUpr00yerWK',  'user',  'passive',   'Lukas',  'Weber',   '1993-07-11', 'male',   NULL, 'German', 'backpacking', '2026-06-01 11:20'),
    ('zeynep.arslan@example.com',  '$2b$12$mKj5IhJhpvOamVInT.Z8RuSLqo6danH01GatO7mvXfFIVAupPiq3y', 'user',  'active',    'Zeynep', 'Arslan',  '2002-05-19', 'prefer_not_to_say', 'First solo trip this year.', 'Turkish', 'budget', '2026-06-14 22:05'),
    ('ryan.cole@example.com',      '$2b$12$a.l0IjLKquaEh542ZQ60QurWA6MkgGjQSFjB032DJZQaPr7pgSfIG', 'user',  'suspended', 'Ryan',   'Cole',    '1991-10-25', 'male',   NULL, 'English', 'luxury', '2026-07-03 13:37');
