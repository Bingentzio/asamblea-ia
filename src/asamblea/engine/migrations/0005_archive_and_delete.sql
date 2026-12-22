-- Archiving hides a project or a review from the lists; nothing is lost and it
-- can be brought back. NULL means not archived.
ALTER TABLE project ADD COLUMN archived_at TEXT;
ALTER TABLE review ADD COLUMN archived_at TEXT;

-- Approved minutes never change and are never deleted, with one exception: the
-- person deletes the whole project, typing its name to confirm. Only that
-- operation writes here, inside its own transaction, and empties it again.
CREATE TABLE deletion_permit (
    review_id  INTEGER PRIMARY KEY
);

DROP TRIGGER minutes_approved_is_final_delete;
CREATE TRIGGER minutes_approved_is_final_delete
BEFORE DELETE ON minutes
WHEN OLD.status = 'approved'
    AND NOT EXISTS (SELECT 1 FROM deletion_permit WHERE review_id = OLD.review_id)
BEGIN
    SELECT RAISE (ABORT, 'approved minutes cannot be deleted');
END;
