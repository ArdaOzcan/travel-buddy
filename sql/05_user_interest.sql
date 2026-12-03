--Table Name: UserInterest,  Owner: Ahmet İlkay Topçu

CREATE TABLE UserInterest (
    user_id INT NOT NULL,
    interest_id INT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, interest_id),
    FOREIGN KEY (user_id) 
      REFERENCES "User"(user_id)
      ON DELETE CASCADE,
    FOREIGN KEY (interest_id) 
      REFERENCES Interest(interest_id) 
      ON DELETE CASCADE
);
