-- Initial Feed schema.
-- Times are ISO 8601 UTC text. Voter keys are salted hashes, never raw device IDs or IPs.

-- One card per source report. Unique key: (source, source_id).
CREATE TABLE cards (
    id               INTEGER PRIMARY KEY,
    source           TEXT NOT NULL,                 -- e.g. 'reliefweb'
    source_id        TEXT NOT NULL,                 -- the report's ID at the source
    title            TEXT NOT NULL,
    url              TEXT,                          -- official link
    publisher        TEXT,
    published_at     TEXT,                          -- publication time at the source
    format_type      TEXT,                          -- e.g. 'Situation Report', 'Map'
    language         TEXT,                          -- ISO 639-1 code of the original
    language_origin  TEXT CHECK (language_origin IN ('source', 'detected')),
    quote            TEXT,                          -- short unmodified excerpt
    trust_label      TEXT NOT NULL DEFAULT 'official'
                     CHECK (trust_label IN ('official', 'context', 'unverified')),
    license_policy   TEXT NOT NULL DEFAULT 'full'   -- what we may show
                     CHECK (license_policy IN ('full', 'quote_only', 'link_only')),
    event_id         TEXT,                          -- e.g. ReliefWeb disaster ID (enrichment)
    event_name       TEXT,
    cover_url        TEXT,                          -- enrichment, later
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (source, source_id)
);
CREATE INDEX idx_cards_published ON cards (published_at DESC, id DESC);
CREATE INDEX idx_cards_event ON cards (event_id, published_at DESC);

-- Countries per card. iso3 is filled by enrichment and may be NULL until then.
CREATE TABLE card_countries (
    card_id  INTEGER NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    name     TEXT NOT NULL,
    iso3     TEXT CHECK (iso3 IS NULL OR length(iso3) = 3),
    PRIMARY KEY (card_id, name)
);
CREATE INDEX idx_card_countries_iso3 ON card_countries (iso3, card_id);

-- At most one summary per card, ever. The UNIQUE card_id is also the generation lock.
CREATE TABLE summaries (
    id             INTEGER PRIMARY KEY,
    card_id        INTEGER NOT NULL UNIQUE REFERENCES cards (id) ON DELETE CASCADE,
    status         TEXT NOT NULL
                   CHECK (status IN ('generating', 'published', 'failed', 'in_review')),
    version        INTEGER NOT NULL DEFAULT 1,
    text           TEXT,
    model          TEXT,
    attempts       INTEGER NOT NULL DEFAULT 0,
    error          TEXT,
    correct_count  INTEGER NOT NULL DEFAULT 0,
    wrong_count    INTEGER NOT NULL DEFAULT 0,
    started_at     TEXT,
    published_at   TEXT,
    updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_summaries_status ON summaries (status);

-- Every published version is kept, so a replaced summary stays on record.
CREATE TABLE summary_versions (
    summary_id  INTEGER NOT NULL REFERENCES summaries (id) ON DELETE CASCADE,
    version     INTEGER NOT NULL,
    text        TEXT NOT NULL,
    model       TEXT,
    reason      TEXT,                               -- 'generated', 'admin_edit', 'regenerated'
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (summary_id, version)
);

-- Correct / wrong votes on a specific summary version. One vote per voter per version.
CREATE TABLE verdicts (
    id               INTEGER PRIMARY KEY,
    summary_id       INTEGER NOT NULL REFERENCES summaries (id) ON DELETE CASCADE,
    summary_version  INTEGER NOT NULL,
    verdict          TEXT NOT NULL CHECK (verdict IN ('correct', 'wrong')),
    voter_hash       TEXT NOT NULL,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (summary_id, summary_version, voter_hash)
);

-- Anonymous likes. One per voter per card.
CREATE TABLE likes (
    card_id     INTEGER NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    voter_hash  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (card_id, voter_hash)
);

-- Aggregate counters only (no per-user rows): views, official-source clicks, shares.
CREATE TABLE card_daily_stats (
    card_id  INTEGER NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    day      TEXT NOT NULL,                         -- YYYY-MM-DD
    metric   TEXT NOT NULL CHECK (metric IN ('view', 'source_click', 'share')),
    count    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (card_id, day, metric)
);

-- General anonymous feedback. No voter or device info is stored.
CREATE TABLE feedback (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('language', 'feature', 'bug', 'other')),
    message     TEXT NOT NULL CHECK (length(message) BETWEEN 1 AND 2000),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- One row per sync job run; drives the "last updated" banner.
CREATE TABLE sync_runs (
    id             INTEGER PRIMARY KEY,
    source         TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('running', 'ok', 'failed')),
    started_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    finished_at    TEXT,
    rows_seen      INTEGER NOT NULL DEFAULT 0,
    rows_inserted  INTEGER NOT NULL DEFAULT 0,
    rows_updated   INTEGER NOT NULL DEFAULT 0,
    error          TEXT
);
CREATE INDEX idx_sync_runs_source ON sync_runs (source, started_at DESC);

-- LLM spend, one row per paid call. Monthly cap = SUM(cost_usd) for the month.
CREATE TABLE budget_ledger (
    id          INTEGER PRIMARY KEY,
    month       TEXT NOT NULL,                      -- YYYY-MM
    kind        TEXT NOT NULL CHECK (kind IN ('summary')),
    card_id     INTEGER REFERENCES cards (id) ON DELETE SET NULL,
    model       TEXT,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_budget_month ON budget_ledger (month);
