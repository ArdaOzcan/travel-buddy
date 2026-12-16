--Table Name: Interest, Owner: Ahmet İlkay Topçu

CREATE TABLE Interest (
    interest_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255),

    CONSTRAINT chk_interest_name_not_blank
        CHECK (CHAR_LENGTH(TRIM(name)) > 0)
);
