-- Aegis schema (SQLite). Idempotent: safe to run on every boot.
-- This is the SQLite equivalent of schema.sql (PostgreSQL). Keep the two
-- in sync when you change one — see database/pool logic in
-- database/backend.py for how the right one gets picked and applied.

CREATE TABLE IF NOT EXISTS guild_config (
    guild_id                INTEGER PRIMARY KEY,
    prefix                  TEXT NOT NULL DEFAULT '!',
    mod_log_channel_id      INTEGER,
    mute_role_id            INTEGER,
    level_up_channel_id     INTEGER,
    level_up_message        TEXT NOT NULL DEFAULT 'GG {user}, you just advanced to level **{level}**!',
    leveling_enabled        INTEGER NOT NULL DEFAULT 1,
    ticket_category_id      INTEGER,
    ticket_log_channel_id   INTEGER,
    currency_name           TEXT NOT NULL DEFAULT 'coins',
    automod_banned_words    TEXT NOT NULL DEFAULT '[]',
    created_at               TEXT NOT NULL DEFAULT (STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS warnings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id        INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    moderator_id    INTEGER NOT NULL,
    reason          TEXT NOT NULL DEFAULT 'No reason provided',
    created_at      TEXT NOT NULL DEFAULT (STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_warnings_guild_user ON warnings(guild_id, user_id);

CREATE TABLE IF NOT EXISTS mod_logs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id            INTEGER NOT NULL,
    user_id             INTEGER NOT NULL,
    moderator_id        INTEGER NOT NULL,
    action              TEXT NOT NULL,
    reason              TEXT,
    duration_seconds    INTEGER,
    created_at          TEXT NOT NULL DEFAULT (STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_modlogs_guild_user ON mod_logs(guild_id, user_id);

CREATE TABLE IF NOT EXISTS levels (
    guild_id            INTEGER NOT NULL,
    user_id             INTEGER NOT NULL,
    xp                  INTEGER NOT NULL DEFAULT 0,
    level               INTEGER NOT NULL DEFAULT 0,
    total_messages      INTEGER NOT NULL DEFAULT 0,
    last_message_at     TEXT,
    PRIMARY KEY (guild_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_levels_guild_xp ON levels(guild_id, xp DESC);

CREATE TABLE IF NOT EXISTS level_roles (
    guild_id    INTEGER NOT NULL,
    level       INTEGER NOT NULL,
    role_id     INTEGER NOT NULL,
    PRIMARY KEY (guild_id, level)
);

CREATE TABLE IF NOT EXISTS economy (
    guild_id        INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    balance         INTEGER NOT NULL DEFAULT 0,
    bank            INTEGER NOT NULL DEFAULT 0,
    last_daily      TEXT,
    last_work       TEXT,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS tickets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id        INTEGER NOT NULL,
    channel_id      INTEGER NOT NULL UNIQUE,
    user_id         INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'open',
    claimed_by      INTEGER,
    created_at      TEXT NOT NULL DEFAULT (STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now')),
    closed_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_tickets_guild_status ON tickets(guild_id, status);

CREATE TABLE IF NOT EXISTS ticket_panels (
    guild_id      INTEGER NOT NULL,
    channel_id    INTEGER NOT NULL,
    message_id    INTEGER NOT NULL PRIMARY KEY,
    category_id   INTEGER
);
