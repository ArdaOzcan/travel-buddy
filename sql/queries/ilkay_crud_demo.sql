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
