-- Unit versioning for the credits -> microdollars migration. Existing rows
-- keep the historical unit via the column default; they are preserved for
-- audit and never reinterpreted as microdollars. New rows are written with
-- unit = 'micro_usd' explicitly, and balances sum only that unit. Jobs carry
-- their unit so a job reserved before activation settles in its own unit.
ALTER TABLE ledger ADD COLUMN unit TEXT NOT NULL DEFAULT 'credit';
ALTER TABLE jobs ADD COLUMN unit TEXT NOT NULL DEFAULT 'credit';
