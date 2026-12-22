-- What a profile reads becomes a list of kinds of material (JSON), and a profile that
-- searches the internet says what it looks for.
UPDATE profile SET reads = CASE reads
    WHEN 'code' THEN '["all"]'
    WHEN 'structure' THEN '["structure", "docs"]'
    ELSE '[]'
END;
ALTER TABLE profile ADD COLUMN web_focus TEXT NOT NULL DEFAULT '';
