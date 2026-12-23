-- A deep reading before the assembly: one call that reads everything and leaves the
-- findings, a proposal and an order of work. The person then decides whether to take
-- it to the assembly, which debates that proposal instead of writing initial reports.
ALTER TABLE review ADD COLUMN deep_reading INTEGER NOT NULL DEFAULT 0 CHECK (deep_reading IN (0, 1));
-- What the reading said, as JSON: summary, verdicts, plan and assumptions.
ALTER TABLE review ADD COLUMN reading TEXT;

-- How much work an amendment adds, in the words of who presents it.
ALTER TABLE amendment ADD COLUMN effort TEXT NOT NULL DEFAULT '';
