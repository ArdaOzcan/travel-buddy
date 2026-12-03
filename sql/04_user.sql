-- Table: "User" Owner: Mert Yaşar

-- user is reserved in postgresql
CREATE TABLE "User" (
    user_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email       VARCHAR(255) NOT NULL UNIQUE,
    password_hash       VARCHAR(255) NOT NULL,   -- bcrpt hash
    role        VARCHAR(10) NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    account_status  VARCHAR(10) NOT NULL DEFAULT 'active' CHECK (account_status In ('active', 'passive', 'suspended')),
    first_name  VARCHAR(50) NOT NULL,
    last_name   VARCHAR(50) NOT NULL,
    birth_date  DATE,
    gender      VARCHAR(20) CHECK (gender IN ('female', 'male', 'other', 'prefer_not_to_say')),
    bio         VARCHAR(500),
    primary_language    VARCHAR(50),
    travel_style    VARCHAR(20) CHECK (travel_style IN ('budget', 'backpacking', 'comfort', 'luxury', 'adventure')),
    profile_photo_url   VARCHAR(255),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_user_email_lowercase CHECK (email = LOWER(email))
);
