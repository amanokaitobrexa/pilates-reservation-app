CREATE TABLE reservations (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(20) NOT NULL,
    instructor  VARCHAR(20) NOT NULL,
    date        DATE NOT NULL,
    time        VARCHAR(5) NOT NULL,
    token       VARCHAR(64) NOT NULL,
    CONSTRAINT reservations_slot_unique UNIQUE (instructor, date, time)

);