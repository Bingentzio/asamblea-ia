-- What a participant does not accept: the condition under which it rebuts the text and
-- votes against. A profile says what to look at; this says what to stand for, so that
-- speakers who share a model have a reason of their own to disagree.
ALTER TABLE profile ADD COLUMN red_line TEXT NOT NULL DEFAULT '';
