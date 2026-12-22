-- What each profile reads (code, structure or question) and whether it searches the internet.
ALTER TABLE profile ADD COLUMN reads TEXT NOT NULL DEFAULT 'code';
ALTER TABLE profile ADD COLUMN web INTEGER NOT NULL DEFAULT 0;
