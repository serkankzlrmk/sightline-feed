-- When a report first reached the source (its ingest time), kept once set. "New" and the
-- Today strip use this: publication dates are day-only and often a day behind.
ALTER TABLE cards ADD COLUMN added_at TEXT;
CREATE INDEX idx_cards_added_at ON cards (added_at);
