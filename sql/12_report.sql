-- Table: Report   Owner: Özgür Özcan

CREATE TABLE Report (
    report_id           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reporter_id         INT           NOT NULL,
    reported_user_id    INT           NOT NULL,
    reported_message_id INT,                          -- filled only when a message is reported
    reason              VARCHAR(30)   NOT NULL,
    description         VARCHAR(1000),
    status              VARCHAR(15)   NOT NULL DEFAULT 'open',
    admin_notes         VARCHAR(1000),
    handled_by          INT,                          -- admin who handled the report
    created_at          TIMESTAMP     NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_report_reporter
        FOREIGN KEY (reporter_id) REFERENCES "User" (user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_report_reported_user
        FOREIGN KEY (reported_user_id) REFERENCES "User" (user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_report_message
        FOREIGN KEY (reported_message_id) REFERENCES Message (message_id)
        ON DELETE SET NULL,
    CONSTRAINT fk_report_handled_by
        FOREIGN KEY (handled_by) REFERENCES "User" (user_id)
        ON DELETE SET NULL,
    CONSTRAINT chk_report_not_self
        CHECK (reported_user_id <> reporter_id),
    CONSTRAINT chk_report_reason
        CHECK (reason IN ('spam', 'harassment', 'inappropriate_content', 'fake_profile', 'other')),
    CONSTRAINT chk_report_status
        CHECK (status IN ('open', 'resolved', 'dismissed'))
);
