-- Libraries: Markdown and text documents grouped by topic, in linked folders that
-- the app only reads. The index keeps no text (FTS5 content=''): only the words
-- and where each fragment is. The text is read from the file when it is used.

CREATE TABLE library (
    id            INTEGER PRIMARY KEY,
    workspace_id  INTEGER NOT NULL REFERENCES workspace (id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    UNIQUE (workspace_id, name)
);

CREATE TABLE library_folder (
    id          INTEGER PRIMARY KEY,
    library_id  INTEGER NOT NULL REFERENCES library (id) ON DELETE CASCADE,
    path        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE (library_id, path)
);

CREATE TABLE library_document (
    id          INTEGER PRIMARY KEY,
    folder_id   INTEGER NOT NULL REFERENCES library_folder (id) ON DELETE CASCADE,
    path        TEXT NOT NULL,          -- relative to the folder
    title       TEXT NOT NULL DEFAULT '',
    mtime       REAL NOT NULL,
    size        INTEGER NOT NULL,
    sha256      TEXT NOT NULL,
    obsolete    INTEGER NOT NULL DEFAULT 0,  -- kept in the app, never in the file
    indexed_at  TEXT NOT NULL,
    UNIQUE (folder_id, path)
);
CREATE INDEX library_document_sha ON library_document (sha256);

-- A piece of a document: a section, or part of a long one.
CREATE TABLE library_fragment (
    id           INTEGER PRIMARY KEY,
    document_id  INTEGER NOT NULL REFERENCES library_document (id) ON DELETE CASCADE,
    start_line   INTEGER NOT NULL,
    end_line     INTEGER NOT NULL,
    heading      TEXT NOT NULL DEFAULT '',
    sha256       TEXT NOT NULL
);
CREATE INDEX library_fragment_document ON library_fragment (document_id);

-- Only the words: rowid is library_fragment.id. Rows of fragments that no longer
-- exist are left behind (a contentless table cannot delete without the text) and
-- skipped by joining library_fragment; the index is rebuilt when too many pile up.
CREATE VIRTUAL TABLE library_fragment_index USING fts5 (
    body, content = '', tokenize = 'unicode61 remove_diacritics 2'
);

-- A project uses whole libraries, or only some of their documents.
CREATE TABLE project_library (
    project_id  INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    library_id  INTEGER NOT NULL REFERENCES library (id) ON DELETE CASCADE,
    whole       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (project_id, library_id)
);
CREATE TABLE project_library_document (
    project_id   INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    document_id  INTEGER NOT NULL REFERENCES library_document (id) ON DELETE CASCADE,
    PRIMARY KEY (project_id, document_id)
);

-- Fragments sent to a review keep their lines: the rest of the document is left
-- blank, so line numbers in citations match the file as it was that day.
ALTER TABLE review_file ADD COLUMN fragments TEXT;  -- JSON [[start, end], ...], or NULL for whole files
