-- Saved questions: a review's type, question and agenda, to start the next one from.
CREATE TABLE review_template (
    id INTEGER PRIMARY KEY,
    workspace_id INTEGER NOT NULL REFERENCES workspace(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    review_type TEXT NOT NULL,
    question TEXT NOT NULL,
    agenda TEXT NOT NULL,  -- JSON: [{"title": ..., "description": ...}]
    created_at TEXT NOT NULL,
    UNIQUE (workspace_id, name)
);
