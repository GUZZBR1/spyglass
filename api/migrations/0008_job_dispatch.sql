-- Dispatch instant (epoch milliseconds, API clock) for the queue
-- decomposition: queued_to_dispatch_seconds is dispatched_at_ms -
-- queued_at_ms, and dispatch_to_process_seconds subtracts it from the
-- runner container's process-start instant (cross-clock, NTP; negative
-- becomes null/clock_skew in the API, never a clamped number). Stamped
-- immediately before the submit fetch and persisted only when the runner
-- accepts. Existing rows keep NULL and report the derived fields
-- unavailable (transition_not_recorded), never estimated.
ALTER TABLE jobs ADD COLUMN dispatched_at_ms INTEGER;
