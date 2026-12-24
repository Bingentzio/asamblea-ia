-- Exploring options, nobody votes for or against a text: each speaker says which option
-- they would choose, which may be none of those asked about.
ALTER TABLE vote ADD COLUMN prefers TEXT NOT NULL DEFAULT '';
