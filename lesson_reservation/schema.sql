CREATE TABLE users (
    id               INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name             VARCHAR(20) NOT NULL,
    email            VARCHAR(254) NOT NULL UNIQUE,
    password_hash    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()

);

CREATE TABLE sessions (
    token_hash  CHAR(64) PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL
    
);

CREATE TABLE user_purposes (
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose          VARCHAR(20) NOT NULL CHECK (purpose IN ('refresh', 'performance', 'posture', 'condition', 'other')),
    detail           VARCHAR(100),
    PRIMARY KEY (user_id, purpose),
    CONSTRAINT other_needs_detail CHECK ((purpose = 'other') = (detail IS NOT NULL))

);


CREATE TABLE reservations (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    instructor  VARCHAR(20) NOT NULL,
    date        DATE NOT NULL,
    time        VARCHAR(5) NOT NULL,
    CONSTRAINT reservations_slot_unique UNIQUE (instructor, date, time),
    CONSTRAINT reservations_user_time_unique UNIQUE (user_id, date, time)
);


CREATE TABLE login_failures (
    email           TEXT PRIMARY KEY,
    failed_count    INTEGER NOT NULL,
    last_failed_at  TIMESTAMPTZ NOT NULL
);