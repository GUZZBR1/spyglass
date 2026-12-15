-- How far a running job is, as the runner last reported it: JSON with stage and frame counts.
ALTER TABLE jobs ADD COLUMN progress TEXT;
