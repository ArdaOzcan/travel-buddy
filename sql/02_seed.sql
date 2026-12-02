INSERT INTO Country (name, iso2) VALUES
    ('Turkey', 'TR'),
    ('Poland', 'PL'),
    ('Hungary', 'HU');

INSERT INTO Destination (country_id, name, region, latitude, longitude) VALUES
    (1, 'Istanbul', 'Marmara',         41.008200, 28.978400),
    (2, 'Krakow',   'Lesser Poland',   50.064700, 19.945000),
    (3, 'Budapest', 'Central Hungary', 47.497900, 19.040200);

INSERT INTO Trip (destination_id, traveler_name, start_date, end_date, travel_style) VALUES
    (1, 'Arda', '2026-12-10', '2026-12-15', 'backpacking'),
    (2, 'Mert', '2026-12-12', '2026-12-18', 'budget');
