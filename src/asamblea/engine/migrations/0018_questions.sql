-- Ruegos y preguntas: after the debate, the person asks a participant, everyone or the
-- secretary. Each question is one call; the answers never change the minutes.
CREATE TABLE review_question (
    id          INTEGER PRIMARY KEY,
    review_id   INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    target      TEXT NOT NULL,  -- a speaker's profile id, 'all' or 'secretary'
    text        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'answered', 'failed')),
    error       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE review_answer (
    id           INTEGER PRIMARY KEY,
    question_id  INTEGER NOT NULL REFERENCES review_question (id) ON DELETE CASCADE,
    profile_id   TEXT,  -- NULL: the secretary
    text         TEXT NOT NULL
);

CREATE INDEX review_question_review ON review_question (review_id);
