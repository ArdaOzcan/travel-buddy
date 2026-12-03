-- Table: Country   Owner: Sungur Kayra İşler

CREATE TABLE Country (
    country_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    iso2_code  CHAR(2)      NOT NULL,   -- e.g. 'TR'
    iso3_code  CHAR(3)      NOT NULL,   -- e.g. 'TUR'

    CONSTRAINT uq_country_name
        UNIQUE (name),
    CONSTRAINT uq_country_iso2
        UNIQUE (iso2_code),
    CONSTRAINT uq_country_iso3
        UNIQUE (iso3_code),
    CONSTRAINT chk_country_iso2
        CHECK (iso2_code ~ '^[A-Z]{2}$'),
    CONSTRAINT chk_country_iso3
        CHECK (iso3_code ~ '^[A-Z]{3}$')
);
