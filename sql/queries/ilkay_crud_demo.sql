--Owner: Ahmet İlkay Topçu

--FR-10: Admin Management
--create operation
INSERT INTO Interest (name, description) VALUES
        ('Camping', 'Staying outdoors in tents, campsites, and natural reserves.');

--read operation
SELECT interest_id, name, description
FROM Interest
ORDER BY name ASC;

--update operation
UPDATE Interest
SET description = 'Overnight outdoor stays in tents and national park campsites.'
WHERE name = 'Camping';

--delete operation
DELETE FROM Interest
WHERE name = 'Camping';

--FR-02: Profile Interests
--update operation
UPDATE UserInterest
SET interest_id = 4
WHERE user_id = 1 and interest_id = 1;

--delete operation
DELETE FROM UserInterest
WHERE user_id = 1 and interest_id = 1;

--Additional Complex Query: Search for Users who have same interests with another User or have no interest.
SELECT *
FROM "User" AS u
LEFT JOIN UserInterest AS ui ON u.user_id = ui.user_id
LEFT JOIN Interest AS i ON ui.interest_id = i.interest_id
WHERE ui.user_id IN (
    SELECT DISTINCT ui1.user_id
    FROM UserInterest AS ui1
    JOIN UserInterest AS ui2 
        ON ui1.interest_id = ui2.interest_id
       AND ui1.user_id <> ui2.user_id
)
    OR ui.interest_id IS NULL
ORDER BY u.user_id, ui.interest_id;
