-- Notifications written in the admin panel or by automatic jobs, and what happened to them.
CREATE TABLE notifications (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('manual', 'digest', 'country_alert')),
    title       TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 80),
    body        TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 240),
    audience    TEXT NOT NULL CHECK (audience IN ('all', 'country')),
    country     TEXT CHECK (country IS NULL OR length(country) = 3),
    status      TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'sent', 'failed', 'not_configured')),
    error       TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    sent_at     TEXT,
    CHECK ((audience = 'country') = (country IS NOT NULL))
);
CREATE INDEX idx_notifications_created ON notifications (created_at);

-- Admin switches (automatic notifications and the like). Values are short strings.
CREATE TABLE settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
INSERT INTO settings (key, value) VALUES ('auto_digest', 'off'), ('auto_country_alerts', 'off');
