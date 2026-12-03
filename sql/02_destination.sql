-- Table: Destination   Owner: Arda Özcan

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