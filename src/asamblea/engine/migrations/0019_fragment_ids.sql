-- Fragment ids are never reused: the word index has no text (content=''), so a row
-- cannot be taken out of it, and a reused id would keep the words of a deleted fragment.
-- The fragments are indexed again on the next check of the folders (each document is
-- marked as changed), so nothing is lost.
INSERT INTO library_fragment_index (library_fragment_index) VALUES ('delete-all');
DROP TABLE library_fragment;
CREATE TABLE library_fragment (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  INTEGER NOT NULL REFERENCES library_document (id) ON DELETE CASCADE,
    start_line   INTEGER NOT NULL,
    end_line     INTEGER NOT NULL,
    heading      TEXT NOT NULL DEFAULT '',
    sha256       TEXT NOT NULL
);
CREATE INDEX library_fragment_document ON library_fragment (document_id);
UPDATE library_document SET mtime = 0, size = -1, sha256 = '';
