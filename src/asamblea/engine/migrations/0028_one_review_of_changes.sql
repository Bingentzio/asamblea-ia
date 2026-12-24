-- "Review code" and "propose changes" ran the same debate: they are one kind of review now,
-- kept under the name code_review. Reviews and templates of the other kind move to it.
UPDATE review SET review_type = 'code_review' WHERE review_type = 'propose_changes';
UPDATE review_template SET review_type = 'code_review' WHERE review_type = 'propose_changes';
