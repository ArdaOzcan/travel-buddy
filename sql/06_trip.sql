

CREATE TABLE Trip (
    trip_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    destination_id INT NOT NULL REFERENCES Destination(destination_id) ON DELETE RESTRICT,
    traveler_name VARCHAR(100) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    travel_style VARCHAR(20) NOT NULL DEFAULT 'budget'
        CHECK (travel_style IN ('budget', 'backpacking', 'comfort', 'luxury', 'adventure')),
    CONSTRAINT chk_trip_dates CHECK (end_date >= start_date)
);