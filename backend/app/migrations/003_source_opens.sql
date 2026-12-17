-- Which device (salted hash only) opened a card's official report, and when.
-- Feedback on AI key facts counts only from readers who opened the report first.
CREATE TABLE source_opens (
    card_id     INTEGER NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    voter_hash  TEXT NOT NULL,
    opened_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (card_id, voter_hash)
);

-- Optional "what was wrong" from the reader.
ALTER TABLE verdicts ADD COLUMN note TEXT CHECK (note IS NULL OR length(note) <= 280);
