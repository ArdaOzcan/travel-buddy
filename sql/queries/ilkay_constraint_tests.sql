-- Owner: Ahmet İlkay Topçu
-- Tables: Interest, UserInterest
-- Purpose: Self-contained Integrity Constraint & Cascade Verification
-- Run with:
--   docker exec -i travel_buddy_db psql -U postgres -d travel_buddy -v ON_ERROR_STOP=1 < sql/queries/ilkay_constraint_tests.sql

BEGIN;

\echo '================================================================='
\echo 'Interest & UserInterest Integrity Constraint Tests (T1 - T8)'
\echo '================================================================='

-- Setup isolated temporary rows for this transaction and expose IDs via local session settings
DO $$
DECLARE
    v_uid INT;
    v_iid INT;
    v_cascade_iid INT;
BEGIN
    INSERT INTO "User" (email, password_hash, first_name, last_name)
    VALUES ('ilkay.constraint.test@example.com', '$2b$12$abcdefghijklmnopqrstuvABCDEFGHIJKLMNOPQRSTUVWXYZ01234', 'Constraint', 'Tester')
    RETURNING user_id INTO v_uid;

    INSERT INTO Interest (name, description)
    VALUES ('Ilkay Unique Test Interest', 'Temporary interest for constraint verification.')
    RETURNING interest_id INTO v_iid;

    INSERT INTO Interest (name, description)
    VALUES ('Ilkay Cascade Test Interest', 'Temporary interest for ON DELETE CASCADE verification.')
    RETURNING interest_id INTO v_cascade_iid;

    INSERT INTO UserInterest (user_id, interest_id)
    VALUES (v_uid, v_iid), (v_uid, v_cascade_iid);

    PERFORM set_config('ilkay_test.uid', v_uid::TEXT, TRUE);
    PERFORM set_config('ilkay_test.iid', v_iid::TEXT, TRUE);
    PERFORM set_config('ilkay_test.cascade_iid', v_cascade_iid::TEXT, TRUE);
END $$;

-- TEST 1: Interest.name UNIQUE constraint (SQLSTATE 23505)
DO $$
BEGIN
    INSERT INTO Interest (name, description)
    VALUES ('Ilkay Unique Test Interest', 'Duplicate interest name must fail.');
    RAISE EXCEPTION 'TEST 1 FAILED: Duplicate Interest.name was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23505' THEN
        RAISE NOTICE 'PASS [TEST 1 - 23505 Interest.name UNIQUE]: %', SQLERRM;
END $$;

-- TEST 2: Interest.name NOT NULL constraint (SQLSTATE 23502)
DO $$
BEGIN
    INSERT INTO Interest (name, description)
    VALUES (NULL, 'NULL interest name must fail.');
    RAISE EXCEPTION 'TEST 2 FAILED: NULL Interest.name was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23502' THEN
        RAISE NOTICE 'PASS [TEST 2 - 23502 Interest.name NOT NULL]: %', SQLERRM;
END $$;

-- TEST 3: Interest.name non-blank CHECK chk_interest_name_not_blank (SQLSTATE 23514)
DO $$
BEGIN
    INSERT INTO Interest (name, description)
    VALUES ('   ', 'Whitespace-only interest name must fail.');
    RAISE EXCEPTION 'TEST 3 FAILED: Blank/whitespace Interest.name was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23514' THEN
        RAISE NOTICE 'PASS [TEST 3 - 23514 chk_interest_name_not_blank]: %', SQLERRM;
END $$;

-- TEST 4: Interest.interest_id GENERATED ALWAYS AS IDENTITY manual value rejection (SQLSTATE 428C9)
DO $$
BEGIN
    EXECUTE 'INSERT INTO Interest (interest_id, name, description) VALUES (999999, ''Manual Identity Interest'', ''Explicit identity insert must fail.'')';
    RAISE EXCEPTION 'TEST 4 FAILED: Explicit Interest.interest_id was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '428C9' THEN
        RAISE NOTICE 'PASS [TEST 4 - 428C9 GENERATED ALWAYS AS IDENTITY]: %', SQLERRM;
END $$;

-- TEST 5: UserInterest Composite Primary Key (user_id, interest_id) duplicate violation (SQLSTATE 23505)
DO $$
DECLARE
    v_uid INT := current_setting('ilkay_test.uid')::INT;
    v_iid INT := current_setting('ilkay_test.iid')::INT;
BEGIN
    INSERT INTO UserInterest (user_id, interest_id)
    VALUES (v_uid, v_iid);
    RAISE EXCEPTION 'TEST 5 FAILED: Duplicate (user_id, interest_id) in UserInterest was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23505' THEN
        RAISE NOTICE 'PASS [TEST 5 - 23505 UserInterest Composite PK]: %', SQLERRM;
END $$;

-- TEST 6: UserInterest.user_id Foreign Key violation for non-existent user (SQLSTATE 23503)
DO $$
DECLARE
    v_iid INT := current_setting('ilkay_test.iid')::INT;
BEGIN
    INSERT INTO UserInterest (user_id, interest_id)
    VALUES (-999999, v_iid);
    RAISE EXCEPTION 'TEST 6 FAILED: Non-existent user_id in UserInterest was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23503' THEN
        RAISE NOTICE 'PASS [TEST 6 - 23503 UserInterest.user_id FK]: %', SQLERRM;
END $$;

-- TEST 7: UserInterest.interest_id Foreign Key violation for non-existent interest (SQLSTATE 23503)
DO $$
DECLARE
    v_uid INT := current_setting('ilkay_test.uid')::INT;
BEGIN
    INSERT INTO UserInterest (user_id, interest_id)
    VALUES (v_uid, -999999);
    RAISE EXCEPTION 'TEST 7 FAILED: Non-existent interest_id in UserInterest was unexpectedly accepted.';
EXCEPTION
    WHEN SQLSTATE '23503' THEN
        RAISE NOTICE 'PASS [TEST 7 - 23503 UserInterest.interest_id FK]: %', SQLERRM;
END $$;

-- TEST 8: Deleting an Interest cascades automatically to UserInterest (ON DELETE CASCADE)
DO $$
DECLARE
    v_uid INT := current_setting('ilkay_test.uid')::INT;
    v_cascade_iid INT := current_setting('ilkay_test.cascade_iid')::INT;
    v_before INT;
    v_after INT;
BEGIN
    SELECT COUNT(*) INTO v_before
    FROM UserInterest
    WHERE user_id = v_uid AND interest_id = v_cascade_iid;

    IF v_before <> 1 THEN
        RAISE EXCEPTION 'TEST 8 SETUP FAILED: Expected 1 UserInterest row before delete, found %', v_before;
    END IF;

    DELETE FROM Interest
    WHERE interest_id = v_cascade_iid;

    SELECT COUNT(*) INTO v_after
    FROM UserInterest
    WHERE user_id = v_uid AND interest_id = v_cascade_iid;

    IF v_after <> 0 THEN
        RAISE EXCEPTION 'TEST 8 FAILED: Expected 0 UserInterest rows after Interest delete, found %', v_after;
    END IF;

    RAISE NOTICE 'PASS [TEST 8 - ON DELETE CASCADE Interest -> UserInterest]: before=%, after=%', v_before, v_after;
END $$;

ROLLBACK;
\echo '--- All 8 constraint/cascade tests passed and rolled back cleanly.'
