-- The Claude model each profile speaks with. Empty: the connection's model.
ALTER TABLE profile ADD COLUMN model TEXT NOT NULL DEFAULT '';
