-- A review is read again before every step of a debate, and the book reads every review
-- of a project. These are the columns those readings join and filter by that had no index.
CREATE INDEX stance_statement ON stance (statement_id);
CREATE INDEX evidence_stance ON evidence (stance_id);
CREATE INDEX amendment_stance ON amendment (stance_id);
CREATE INDEX review_project ON review (project_id);
CREATE INDEX task_review ON task (review_id);
CREATE INDEX person_note_review ON person_note (review_id);
