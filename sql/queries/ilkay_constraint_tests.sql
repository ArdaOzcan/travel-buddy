-- Owner: Ahmet İlkay Topçu
-- Tables: Interest, UserInterest
-- Purpose: Integrity Constraint Verification

-- TEST 1: Interest.name UNIQUE constraint
INSERT INTO Interest (name, description)
VALUES ('Hiking', 'Duplicate interest name should be rejected.');
-- Expected: ERROR - duplicate key value violates unique constraint "interest_name_key"

-- TEST 2: Interest.name NOT NULL constraint
INSERT INTO Interest (name, description)
VALUES (NULL, 'Interest without a name should be rejected.');
-- Expected: ERROR - null value in column "name" of relation "interest" violates not-null constraint

-- TEST 3: Interest.interest_id GENERATED ALWAYS AS IDENTITY
INSERT INTO Interest (interest_id, name, description)
VALUES (999, 'Manual ID Interest', 'Explicit ID insertion should be rejected.');
-- Expected: ERROR - cannot insert a non-DEFAULT value into column "interest_id"

-- TEST 4: UserInterest Composite Primary Key (user_id, interest_id)
-- Precondition: (1, 1) exists from 32_seed.sql
INSERT INTO UserInterest (user_id, interest_id)
VALUES (1, 1);
-- Expected: ERROR - duplicate key value violates unique constraint "userinterest_pkey"

-- TEST 5: UserInterest.user_id Foreign Key -> "User"(user_id)
INSERT INTO UserInterest (user_id, interest_id)
VALUES (999999, 1);
-- Expected: ERROR - violates foreign key constraint "userinterest_user_id_fkey"


-- TEST 6: UserInterest.interest_id Foreign Key -> Interest(interest_id)
INSERT INTO UserInterest (user_id, interest_id)
VALUES (1, 999999);
-- Expected: ERROR - violates foreign key constraint "userinterest_interest_id_fkey"

-- TEST 7: UserInterest NOT NULL on Composite PK columns
INSERT INTO UserInterest (user_id, interest_id)
VALUES (1, NULL);
-- Expected: ERROR - null value in column "interest_id" violates not-null constraint
