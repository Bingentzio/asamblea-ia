-- How the face is drawn: feminine, masculine or '' (left to chance). Only the hair and
-- facial hair depend on it; the rest still comes from the seed.
ALTER TABLE profile ADD COLUMN face_style TEXT NOT NULL DEFAULT '';
