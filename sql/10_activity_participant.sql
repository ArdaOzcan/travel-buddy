-- Table: ActivityParticipant          Owner: Mert Yaşar


CREATE TABLE ActivityParticipant (
    user_id     INT NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
    activity_id INT NOT NULL REFERENCES Activity(activity_id) ON DELETE CASCADE,
    joined_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status      VARCHAR(20) NOT NULL DEFAULT 'joined' CHECK (status IN ('pending', 'joined', 'rejected', 'left', 'cancelled')),
    PRIMARY KEY (user_id, activity_id)
);
