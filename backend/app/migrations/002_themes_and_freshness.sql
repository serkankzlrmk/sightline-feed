-- Themes per card (e.g. 'Health', 'Food and Nutrition'), for the theme filter.
CREATE TABLE card_themes (
    card_id  INTEGER NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    name     TEXT NOT NULL,
    PRIMARY KEY (card_id, name)
);
CREATE INDEX idx_card_themes_name ON card_themes (name, card_id);

-- When the newest report entered the source. This, not the sync time, is what
-- "Updated X ago" shows: syncing an old copy must not look fresh.
ALTER TABLE sync_runs ADD COLUMN source_newest_at TEXT;
