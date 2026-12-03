-- Table: Message   Owner: Sungur Kayra İşler

CREATE TABLE Message (
    message_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id   INT       NOT NULL,
    sender_id  INT       NOT NULL,
    content    TEXT      NOT NULL,
    sent_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_read    BOOLEAN   NOT NULL DEFAULT FALSE,

    CONSTRAINT fk_message_match
        FOREIGN KEY (match_id) REFERENCES Match (match_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_message_sender
        FOREIGN KEY (sender_id) REFERENCES "User" (user_id)
        ON DELETE CASCADE,
    CONSTRAINT chk_message_content_not_empty
        CHECK (CHAR_LENGTH(TRIM(content)) > 0)
);
