-- Table: Trip   Owner: Özgür Özcan

CREATE TABLE Trip (
    trip_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id        INT           NOT NULL,
    destination_id INT           NOT NULL,
    start_date     DATE          NOT NULL,
    end_date       DATE          NOT NULL,
    budget         NUMERIC(10,2),                    -- optional estimated budget
    travel_style   VARCHAR(20)   NOT NULL DEFAULT 'budget',
    visibility     VARCHAR(10)   NOT NULL DEFAULT 'public',

    CONSTRAINT fk_trip_user
        FOREIGN KEY (user_id) REFERENCES "User" (user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_trip_destination
        FOREIGN KEY (destination_id) REFERENCES Destination (destination_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_trip_dates
        CHECK (end_date >= start_date),                -- NFR-02
    CONSTRAINT chk_trip_budget
        CHECK (budget IS NULL OR budget >= 0),
    CONSTRAINT chk_trip_travel_style
        CHECK (travel_style IN ('budget', 'backpacking', 'comfort', 'luxury', 'adventure')),
    CONSTRAINT chk_trip_visibility
        CHECK (visibility IN ('public', 'private'))
);
