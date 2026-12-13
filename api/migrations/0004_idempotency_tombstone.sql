-- Retention scrubs terminal jobs into idempotency tombstones instead of
-- deleting them, so a purged attempt's key keeps answering with its terminal
-- state while a later retry attempt may still hold paid results.
ALTER TABLE jobs ADD COLUMN purged_at INTEGER;
