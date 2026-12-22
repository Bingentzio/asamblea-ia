-- Of the tokens read, how many came from the provider's cache: they cost far less
-- (about a tenth with the API) and count less towards a subscription's limits.
ALTER TABLE call_log ADD COLUMN cache_read_tokens INTEGER NOT NULL DEFAULT 0;
