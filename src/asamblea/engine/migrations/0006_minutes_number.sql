-- Approved minutes are numbered within their project, in the order they are
-- approved, as in a minutes book. Drafts have no number. A number is never
-- given twice: the project keeps the last one, so deleting minutes leaves a gap.
ALTER TABLE minutes ADD COLUMN number INTEGER;
ALTER TABLE project ADD COLUMN last_minutes_number INTEGER NOT NULL DEFAULT 0;

-- Minutes approved before this migration: numbered by when they were approved.
-- The trigger that keeps approved minutes final is set aside just for this.
DROP TRIGGER minutes_approved_is_final_update;

UPDATE minutes SET number = (
    SELECT COUNT(*) FROM minutes AS m
    JOIN review AS r ON r.id = m.review_id
    WHERE m.status = 'approved'
      AND r.project_id = (SELECT project_id FROM review WHERE id = minutes.review_id)
      AND (m.approved_at < minutes.approved_at OR (m.approved_at = minutes.approved_at AND m.id <= minutes.id))
)
WHERE status = 'approved';

UPDATE project SET last_minutes_number = (
    SELECT COALESCE(MAX(m.number), 0) FROM minutes AS m JOIN review AS r ON r.id = m.review_id
    WHERE r.project_id = project.id
);

-- Approved minutes never change: to change an agreement, convene another review.
CREATE TRIGGER minutes_approved_is_final_update
BEFORE UPDATE ON minutes WHEN OLD.status = 'approved'
BEGIN
    SELECT RAISE (ABORT, 'approved minutes cannot be changed');
END;
