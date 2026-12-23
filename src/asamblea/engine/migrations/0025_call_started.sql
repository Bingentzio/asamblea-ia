-- When each call was sent. The log row is written when the answer arrives, so without
-- this the time of the first call (often the longest: the deep reading) was never counted.
ALTER TABLE call_log ADD COLUMN started_at TEXT;
