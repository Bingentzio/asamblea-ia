-- A speaker may support a pending amendment, not only object to it. Support
-- never incorporates an amendment by itself (only the absence of objections
-- does), but the minutes show who wanted each alternative.
CREATE TABLE amendment_support (
    amendment_id  INTEGER NOT NULL REFERENCES amendment (id) ON DELETE CASCADE,
    statement_id  INTEGER NOT NULL REFERENCES statement (id) ON DELETE CASCADE,
    PRIMARY KEY (amendment_id, statement_id)
);

-- With a connection that can read files (Claude Code), every ticked file is
-- stored and copied to the working folder, but only those that fit the budget
-- go whole in the initial reports. The rest are opened by speakers if needed.
ALTER TABLE review_file ADD COLUMN sent_whole INTEGER NOT NULL DEFAULT 1;
