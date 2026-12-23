-- Findings: what the initial reports and the debate claim, each once. The rounds are
-- about them, so a speaker reads a short list instead of every report.
CREATE TABLE finding (
    id              INTEGER PRIMARY KEY,
    review_id       INTEGER NOT NULL REFERENCES review (id) ON DELETE CASCADE,
    agenda_item_id  INTEGER NOT NULL REFERENCES agenda_item (id) ON DELETE CASCADE,
    -- 1, 2, 3... within the review: prompts and the interface use it.
    number          INTEGER NOT NULL,
    text            TEXT NOT NULL,
    -- 0: taken from the initial reports by the secretary; N: raised by a speaker in round N.
    round           INTEGER NOT NULL DEFAULT 0,
    -- JSON list of the profile ids that raised it.
    raised_by       TEXT NOT NULL DEFAULT '[]',
    UNIQUE (review_id, number)
);

-- A stance may be about a finding instead of the proposal: confirm (support), qualify or rebut.
ALTER TABLE stance ADD COLUMN finding_id INTEGER REFERENCES finding (id) ON DELETE CASCADE;

-- Go to the last round as soon as there is nothing left to debate. Reviews convened
-- before this keep every planned round.
ALTER TABLE review ADD COLUMN close_early INTEGER NOT NULL DEFAULT 0 CHECK (close_early IN (0, 1));
-- Why rounds were skipped: unanimous_reports or nothing_new. NULL when none was.
ALTER TABLE review ADD COLUMN closed_early TEXT;
