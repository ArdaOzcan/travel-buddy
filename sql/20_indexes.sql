-- Indexes                             Owner: Mert Yaşar (NFR-03)

-- Matching search (Q-01): same destination and overlapping dates.
CREATE INDEX idx_trip_destination_dates 
ON Trip (destination_id, start_date, end_date);

-- Profile page and Q-03 look up reviews by the reviewed user.
CREATE INDEX idx_review_reviewed_user 
ON Review (reviewed_user_id);

-- Group chat: load the messages of one trip in time order
CREATE INDEX idx_trip_message_trip
ON TripMessage(trip_id, sent_at);