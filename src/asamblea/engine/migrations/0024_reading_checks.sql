-- What backs each finding of the deep reading, checked without AI like any other citation.
CREATE TABLE finding_evidence (
    id            INTEGER PRIMARY KEY,
    finding_id    INTEGER NOT NULL REFERENCES finding (id) ON DELETE CASCADE,
    basis         TEXT NOT NULL CHECK (basis IN
                      ('code', 'document', 'person', 'web', 'general_knowledge', 'assumption')),
    path          TEXT,
    line          INTEGER,
    section       TEXT,
    quote         TEXT,
    check_status  TEXT CHECK (check_status IN
                      ('verified', 'found_elsewhere', 'not_found', 'assumption', 'unchecked')),
    found_path    TEXT,
    found_line    INTEGER
);
CREATE INDEX finding_evidence_finding ON finding_evidence (finding_id);

-- The hours of work the person has for what is decided. The app adds up what the plan
-- and the amendments take, and says so when they go over. NULL: no limit given.
ALTER TABLE review ADD COLUMN hours_available REAL CHECK (hours_available IS NULL OR hours_available > 0);
