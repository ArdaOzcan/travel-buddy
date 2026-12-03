-- Table: Activity  Owner: Sungur Kayra İşler


CREATE TABLE Activity (
    activity_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    organizer_id    INT NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
    destination_id  INT NOT NULL REFERENCES Destination(destination_id) ON DELETE RESTRICT,
    title       VARCHAR(100) NOT NULL CHECK(CHAR_LENGTH(TRIM(title)) > 0),
    description     TEXT,
    start_time      TIMESTAMP NOT NULL,
    end_time        TIMESTAMP,
    meeting_point   VARCHAR(255),
    estimated_cost  DECIMAL(10,2) CHECK(estimated_cost >= 0),
    max_participants    SMALLINT NOT NULL CHECK(max_participants >= 2),
    status      VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled', 'completed')),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_activity_time CHECK (end_time IS NULL OR end_time > start_time)
);
