-- Table: Match   Owner: Arda Özcan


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