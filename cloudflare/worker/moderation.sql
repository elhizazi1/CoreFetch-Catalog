CREATE TABLE IF NOT EXISTS panel_sessions (
    session_hash TEXT PRIMARY KEY,
    github_id TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS panel_sessions_expiry ON panel_sessions(expires_at);
CREATE TABLE IF NOT EXISTS ad_decisions (
    ad_key TEXT PRIMARY KEY,
    decision TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
    reviewed_at INTEGER NOT NULL
);

-- Shared comments and delegated moderators. Existing sessions, ads and Firestore bans are retained.
CREATE TABLE IF NOT EXISTS comment_managers (
    github_id TEXT PRIMARY KEY,
    login TEXT NOT NULL,
    permissions TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS moderated_comments (
    comment_id INTEGER PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('hidden','deleted')),
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS admin_review_snapshot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    updated_at INTEGER NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS moderation_events (
    id INTEGER PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    details TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS moderation_events_time ON moderation_events(created_at);
