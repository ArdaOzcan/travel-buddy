-- Table: Review  Owner: Mert Yaşar

CREATE TABLE Review(
    review_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reviewer_id INT NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE, 
    reviewed_user_id    INT NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
    rating      SMALLINT NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comment     VARCHAR(1000),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT  chk_review_not_self CHECK (reviewer_id <> reviewed_user_id),
    CONSTRAINT uq_review_pair UNIQUE (reviewer_id, reviewed_user_id)
);