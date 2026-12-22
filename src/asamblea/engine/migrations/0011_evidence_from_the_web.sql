-- Evidence can now come from a web page, and is then left unchecked: the page is not kept.
-- SQLite cannot change a CHECK constraint, so the table is rebuilt with the same rows.
-- Nothing references evidence, so dropping it touches no other table.
CREATE TABLE evidence_new (
    id            INTEGER PRIMARY KEY,
    stance_id     INTEGER NOT NULL REFERENCES stance (id) ON DELETE CASCADE,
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
INSERT INTO evidence_new SELECT id, stance_id, basis, path, line, section, quote, check_status,
    found_path, found_line FROM evidence;
DROP TABLE evidence;
ALTER TABLE evidence_new RENAME TO evidence;
