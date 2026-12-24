-- A speaker wrote an amendment that could not be read (loose text, no new text). The
-- answer is kept without it, and the room says so instead of losing it in silence.
ALTER TABLE stance ADD COLUMN amendment_left_out INTEGER NOT NULL DEFAULT 0;
