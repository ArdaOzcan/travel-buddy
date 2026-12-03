CREATE TABLE Country (
    country_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    iso2 CHAR(2) NOT NULL UNIQUE
);

CREATE TABLE Destination (
    destination_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    country_id     INT NOT NULL,
    name           VARCHAR(100) NOT NULL,
    region         VARCHAR(100),                     -- state or province
    latitude       DECIMAL(9,6) NOT NULL,
    longitude      DECIMAL(9,6) NOT NULL,

    CONSTRAINT fk_destination_country
        FOREIGN KEY (country_id) REFERENCES Country (country_id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_destination_country_name
        UNIQUE (country_id, name),
    CONSTRAINT chk_destination_latitude
        CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT chk_destination_longitude
        CHECK (longitude BETWEEN -180 AND 180)
);

CREATE TABLE Interest (
    interest_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255)
);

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

CREATE TABLE Match (
    match_id          INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requester_trip_id INT NOT NULL,
    target_trip_id    INT NOT NULL,
    status            VARCHAR(10) NOT NULL DEFAULT 'pending',
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    responded_at      TIMESTAMP,                     -- set when the target trip owner accepts or rejects

    CONSTRAINT fk_match_requester_trip
        FOREIGN KEY (requester_trip_id) REFERENCES Trip (trip_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_match_target_trip
        FOREIGN KEY (target_trip_id) REFERENCES Trip (trip_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_match_trip_pair
        UNIQUE (requester_trip_id, target_trip_id),
    CONSTRAINT chk_match_no_self_match
        CHECK (requester_trip_id <> target_trip_id),
    CONSTRAINT chk_match_status
        CHECK (status IN ('pending', 'accepted', 'rejected')),
    CONSTRAINT chk_match_responded_at
        CHECK (responded_at IS NULL OR responded_at >= created_at)
);

