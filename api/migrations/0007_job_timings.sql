-- Job state-transition instants (epoch milliseconds) for per-job stage
-- timings: queue_seconds is processing_at_ms - queued_at_ms (dispatch,
-- Modal queue, container start and model load until the runner's first
-- contact), wall_seconds is finished_at_ms - created_at. Existing rows
-- keep NULL and report those fields unavailable, never estimated.
ALTER TABLE jobs ADD COLUMN queued_at_ms INTEGER;
ALTER TABLE jobs ADD COLUMN processing_at_ms INTEGER;
ALTER TABLE jobs ADD COLUMN finished_at_ms INTEGER;
