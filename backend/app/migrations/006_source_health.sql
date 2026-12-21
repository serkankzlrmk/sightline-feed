-- Lazy source health tracking: detect removed/404 sources on demand and allow admin hide.
ALTER TABLE cards ADD COLUMN source_status TEXT NOT NULL DEFAULT 'ok';
ALTER TABLE cards ADD COLUMN source_checked_at TEXT;
ALTER TABLE cards ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0;

CREATE TABLE broken_reports (
    card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    voter_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (card_id, voter_hash)
);

CREATE INDEX idx_cards_hidden_pub ON cards(hidden, published_at DESC, id DESC);
