-- The question each participant must answer in its initial report: what makes it look
-- for something different from the others, more than its job title does.
ALTER TABLE profile ADD COLUMN assignment TEXT NOT NULL DEFAULT '';
