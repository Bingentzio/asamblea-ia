-- A participant has a first name and a short role ("Edurne", "Seguridad").
-- The longer description stays in role.
ALTER TABLE profile ADD COLUMN title TEXT NOT NULL DEFAULT '';
