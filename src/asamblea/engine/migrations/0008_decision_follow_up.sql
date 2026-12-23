-- Reviewing a decision on a date and noting whether it worked. Kept apart from the
-- minutes: approved minutes never change, but what happened afterwards is news.
CREATE TABLE decision_follow_up (
    review_id   INTEGER PRIMARY KEY REFERENCES review (id) ON DELETE CASCADE,
    check_on    TEXT,
    result      TEXT NOT NULL DEFAULT 'pending'
                CHECK (result IN ('pending', 'worked', 'mixed', 'failed')),
    note        TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL
);
