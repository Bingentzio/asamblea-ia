-- Phase 2: project folders and everything a review produces.

-- Folders the app reads (never writes or runs). Documents live here too until phase 5.
CREATE TABLE project_folder (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    path        TEXT NOT NULL,
    UNIQUE (project_id, path)
);

ALTER TABLE project ADD COLUMN ignore_patterns TEXT NOT NULL DEFAULT '[]';
-- Free text; used to break ties between options.
ALTER TABLE project ADD COLUMN priorities TEXT NOT NULL DEFAULT '';

CREATE TABLE review (
    id                  INTEGER PRIMARY KEY,
    project_id          INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    question            TEXT NOT NULL,
    review_type         TEXT NOT NULL CHECK (review_type IN
                            ('validate_decision', 'code_review', 'propose_changes', 'assess_idea')),
    status              TEXT NOT NULL DEFAULT 'convened' CHECK (status IN
                            ('convened', 'running', 'awaiting_person', 'interrupted',
                             'minutes_draft', 'approved')),
    stop_reason         TEXT,
    connection_id       INTEGER REFERENCES connection (id) ON DELETE SET NULL,
    language            TEXT NOT NULL DEFAULT 'es',
    rounds_planned      INTEGER NOT NULL CHECK (rounds_planned >= 1),
    -- Highest round the person has let start. Raised each time they continue.
    rounds_allowed      INTEGER NOT NULL DEFAULT 1,
    pause_between_rounds INTEGER NOT NULL DEFAULT 1 CHECK (pause_between_rounds IN (0, 1)),
    adjourned           INTEGER NOT NULL DEFAULT 0 CHECK (adjourned IN (0, 1)),
    max_calls           INTEGER,
    calls_made          INTEGER NOT NULL DEFAULT 0,
    -- JSON: folder -> commit id, when the folder is a git repository.
    code_commits        TEXT NOT NULL DEFAULT '{}',
    -- JSON list of files that did not fit in the context and were not sent.
    context_left_out    TEXT NOT NULL DEFAULT '[]',
    -- Ready for "what if" branches (after the first version).
    parent_review_id    INTEGER REFERENCES review (id) ON DELETE SET NULL,
    branched_from_round INTEGER,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE agenda_item (
    id           INTEGER PRIMARY KEY,
    review_id    INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,
    title        TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    UNIQUE (review_id, position)
);

-- The profile is copied as it was when the review was convened.
CREATE TABLE review_speaker (
    review_id         INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    profile_id        TEXT NOT NULL,
    position          INTEGER NOT NULL,
    profile_snapshot  TEXT NOT NULL,
    PRIMARY KEY (review_id, profile_id)
);

-- Snapshot of each file sent, so prompts and citation checks use what was read.
CREATE TABLE review_file (
    id         INTEGER PRIMARY KEY,
    review_id  INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    path       TEXT NOT NULL,
    content    TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    UNIQUE (review_id, path)
);

-- Every model call, in order. Exported as JSONL.
CREATE TABLE call_log (
    id             INTEGER PRIMARY KEY,
    review_id      INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    task           TEXT NOT NULL,
    profile_id     TEXT,
    round          INTEGER,
    system         TEXT NOT NULL,
    prompt         TEXT NOT NULL,
    response       TEXT NOT NULL,
    model          TEXT NOT NULL,
    is_demo        INTEGER NOT NULL,
    input_tokens   INTEGER NOT NULL DEFAULT 0,
    output_tokens  INTEGER NOT NULL DEFAULT 0,
    cost           REAL,
    created_at     TEXT NOT NULL
);

-- Round 0 is the initial report; rounds 1.. are the debate.
CREATE TABLE statement (
    id          INTEGER PRIMARY KEY,
    review_id   INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    round       INTEGER NOT NULL,
    turn        INTEGER NOT NULL,
    profile_id  TEXT NOT NULL,
    call_id     INTEGER REFERENCES call_log (id),
    created_at  TEXT NOT NULL,
    UNIQUE (review_id, round, profile_id)
);

-- What one statement says about one agenda item.
CREATE TABLE stance (
    id                 INTEGER PRIMARY KEY,
    statement_id       INTEGER NOT NULL REFERENCES statement (id) ON DELETE CASCADE,
    agenda_item_id     INTEGER NOT NULL REFERENCES agenda_item (id) ON DELETE CASCADE,
    stance             TEXT NOT NULL CHECK (stance IN ('support', 'qualify', 'rebut')),
    -- Profile answered, or NULL when the stance is about the proposal itself.
    target_profile_id  TEXT,
    reason             TEXT NOT NULL,
    risks              TEXT NOT NULL DEFAULT '[]',
    changed_position   INTEGER NOT NULL DEFAULT 0,
    convinced_by       TEXT
);

CREATE TABLE evidence (
    id            INTEGER PRIMARY KEY,
    stance_id     INTEGER NOT NULL REFERENCES stance (id) ON DELETE CASCADE,
    basis         TEXT NOT NULL CHECK (basis IN
                      ('code', 'document', 'person', 'general_knowledge', 'assumption')),
    path          TEXT,
    line          INTEGER,
    section       TEXT,
    quote         TEXT,
    check_status  TEXT CHECK (check_status IN
                      ('verified', 'found_elsewhere', 'not_found', 'assumption')),
    found_path    TEXT,
    found_line    INTEGER
);

CREATE TABLE amendment (
    id               INTEGER PRIMARY KEY,
    stance_id        INTEGER NOT NULL REFERENCES stance (id) ON DELETE CASCADE,
    agenda_item_id   INTEGER NOT NULL REFERENCES agenda_item (id) ON DELETE CASCADE,
    round            INTEGER NOT NULL,
    old_text         TEXT NOT NULL,
    new_text         TEXT NOT NULL,
    reason           TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN
                         ('pending', 'incorporated', 'alternative')),
    -- Why it became an alternative: objected, text_not_found or not_debated.
    resolution       TEXT
);

CREATE TABLE amendment_objection (
    amendment_id  INTEGER NOT NULL REFERENCES amendment (id) ON DELETE CASCADE,
    statement_id  INTEGER NOT NULL REFERENCES statement (id) ON DELETE CASCADE,
    PRIMARY KEY (amendment_id, statement_id)
);

CREATE TABLE proposal_version (
    id              INTEGER PRIMARY KEY,
    agenda_item_id  INTEGER NOT NULL REFERENCES agenda_item (id) ON DELETE CASCADE,
    version         INTEGER NOT NULL,
    text            TEXT NOT NULL,
    source          TEXT NOT NULL CHECK (source IN ('secretary', 'decision', 'amendment')),
    amendment_id    INTEGER REFERENCES amendment (id),
    created_at      TEXT NOT NULL,
    UNIQUE (agenda_item_id, version)
);

-- Speakers, attendees and the person vote separately; their votes are never added up.
CREATE TABLE vote (
    id              INTEGER PRIMARY KEY,
    agenda_item_id  INTEGER NOT NULL REFERENCES agenda_item (id) ON DELETE CASCADE,
    voter_kind      TEXT NOT NULL CHECK (voter_kind IN ('speaker', 'attendee', 'person')),
    voter_id        TEXT NOT NULL,
    vote            TEXT NOT NULL CHECK (vote IN ('for', 'against', 'abstain')),
    reason          TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    UNIQUE (agenda_item_id, voter_kind, voter_id)
);

-- What the person says when they ask for the floor between rounds.
CREATE TABLE person_note (
    id          INTEGER PRIMARY KEY,
    review_id   INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    after_round INTEGER NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('information', 'correction')),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE minutes (
    id               INTEGER PRIMARY KEY,
    review_id        INTEGER NOT NULL UNIQUE REFERENCES review (id) ON DELETE CASCADE,
    status           TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved')),
    payload          TEXT NOT NULL,
    markdown         TEXT NOT NULL,
    -- Once the person edits the text by hand, it is no longer regenerated.
    is_edited        INTEGER NOT NULL DEFAULT 0 CHECK (is_edited IN (0, 1)),
    decision        TEXT NOT NULL DEFAULT 'pending' CHECK (decision IN ('accepted', 'rejected', 'pending')),
    decision_reason  TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    approved_at      TEXT
);

-- Approved minutes never change: to change an agreement, convene another review.
CREATE TRIGGER minutes_approved_is_final_update
BEFORE UPDATE ON minutes WHEN OLD.status = 'approved'
BEGIN
    SELECT RAISE (ABORT, 'approved minutes cannot be changed');
END;

CREATE TRIGGER minutes_approved_is_final_delete
BEFORE DELETE ON minutes WHEN OLD.status = 'approved'
BEGIN
    SELECT RAISE (ABORT, 'approved minutes cannot be deleted');
END;

CREATE TABLE task (
    id              INTEGER PRIMARY KEY,
    review_id       INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    agenda_item_id  INTEGER REFERENCES agenda_item (id) ON DELETE SET NULL,
    description     TEXT NOT NULL,
    owner           TEXT NOT NULL DEFAULT '',
    due_date        TEXT,
    done            INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
    created_at      TEXT NOT NULL
);

CREATE INDEX statement_by_review ON statement (review_id, round, turn);
CREATE INDEX stance_by_item ON stance (agenda_item_id);
CREATE INDEX call_log_by_review ON call_log (review_id, id);
