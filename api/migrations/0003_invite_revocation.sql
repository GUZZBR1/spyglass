-- Track which grant ref issued the currently active invite so retries cannot revive replaced links.
ALTER TABLE users ADD COLUMN invite_ref TEXT;
