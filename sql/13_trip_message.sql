-- Table: TripMessage  Owner: Mert Yaşar
-- Group chat of a trip. The group is the trip owner plus every user whose trip
-- has an accepted match with this trip. Membership is read from Match, so it is
-- not stored here; the Flask routes check it before showing or adding messages.

CREATE TABLE TripMessage (
    trip_message_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id INT NOT NULL,
    sender_id INT NOT NULL,
    content TEXT NOT NULL,
    sent_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_trip_message_trip
        FOREIGN KEY(trip_id) REFERENCES Trip(trip_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_trip_message_sender
        FOREIGN KEY(sender_id) REFERENCES "User"(user_id)
        ON DELETE CASCADE,
    CONSTRAINT chk_trip_message_content_not_empty
        CHECK (CHAR_LENGTH(TRIM(content)) > 0)
);