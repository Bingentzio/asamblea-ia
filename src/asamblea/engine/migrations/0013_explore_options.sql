-- rebuilds tables
-- A fifth kind of review, "explore options": the type is checked by the table, and SQLite
-- cannot change a CHECK, so the table is rebuilt with every row (foreign keys are off
-- while it runs, and checked before it is kept).
CREATE TABLE review_new (
    id                  INTEGER PRIMARY KEY,
    project_id          INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    question            TEXT NOT NULL,
    review_type         TEXT NOT NULL CHECK (review_type IN
                            ('validate_decision', 'code_review', 'propose_changes', 'assess_idea',
                             'explore_options')),
    status              TEXT NOT NULL DEFAULT 'convened' CHECK (status IN
                            ('convened', 'running', 'awaiting_person', 'interrupted',
                             'minutes_draft', 'approved')),
    stop_reason         TEXT,
    connection_id       INTEGER REFERENCES connection (id) ON DELETE SET NULL,
    language            TEXT NOT NULL DEFAULT 'es',
    rounds_planned      INTEGER NOT NULL CHECK (rounds_planned >= 1),
    rounds_allowed      INTEGER NOT NULL DEFAULT 1,
    pause_between_rounds INTEGER NOT NULL DEFAULT 1 CHECK (pause_between_rounds IN (0, 1)),
    adjourned           INTEGER NOT NULL DEFAULT 0 CHECK (adjourned IN (0, 1)),
    max_calls           INTEGER,
    calls_made          INTEGER NOT NULL DEFAULT 0,
    code_commits        TEXT NOT NULL DEFAULT '{}',
    context_left_out    TEXT NOT NULL DEFAULT '[]',
    parent_review_id    INTEGER REFERENCES review (id) ON DELETE SET NULL,
    branched_from_round INTEGER,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    archived_at         TEXT
);
INSERT INTO review_new (
    id, project_id, question, review_type, status, stop_reason, connection_id, language,
    rounds_planned, rounds_allowed, pause_between_rounds, adjourned, max_calls, calls_made,
    code_commits, context_left_out, parent_review_id, branched_from_round, created_at,
    updated_at, archived_at
)
SELECT
    id, project_id, question, review_type, status, stop_reason, connection_id, language,
    rounds_planned, rounds_allowed, pause_between_rounds, adjourned, max_calls, calls_made,
    code_commits, context_left_out, parent_review_id, branched_from_round, created_at,
    updated_at, archived_at
FROM review;
DROP TABLE review;
ALTER TABLE review_new RENAME TO review;
