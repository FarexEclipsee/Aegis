-- Aegis schema. Idempotent: safe to run on every boot.

CREATE TABLE IF NOT EXISTS guild_config (
    guild_id                BIGINT PRIMARY KEY,
    prefix                  VARCHAR(10) NOT NULL DEFAULT '!',
    mod_log_channel_id      BIGINT,
    mute_role_id            BIGINT,
    level_up_channel_id     BIGINT,
    level_up_message        TEXT NOT NULL DEFAULT 'GG {user}, you just advanced to level **{level}**!',
    leveling_enabled        BOOLEAN NOT NULL DEFAULT TRUE,
    ticket_category_id      BIGINT,
    ticket_log_channel_id   BIGINT,
    currency_name           VARCHAR(32) NOT NULL DEFAULT 'coins',
    automod_banned_words    TEXT[] NOT NULL DEFAULT '{}',
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS warnings (
    id              SERIAL PRIMARY KEY,
    guild_id        BIGINT NOT NULL,
    user_id         BIGINT NOT NULL,
    moderator_id    BIGINT NOT NULL,
    reason          TEXT NOT NULL DEFAULT 'No reason provided',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_warnings_guild_user ON warnings(guild_id, user_id);

CREATE TABLE IF NOT EXISTS mod_logs (
    id                  SERIAL PRIMARY KEY,
    guild_id            BIGINT NOT NULL,
    user_id             BIGINT NOT NULL,
    moderator_id        BIGINT NOT NULL,
    action              VARCHAR(32) NOT NULL,
    reason              TEXT,
    duration_seconds    INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_modlogs_guild_user ON mod_logs(guild_id, user_id);

CREATE TABLE IF NOT EXISTS levels (
    guild_id            BIGINT NOT NULL,
    user_id             BIGINT NOT NULL,
    xp                  BIGINT NOT NULL DEFAULT 0,
    level               INTEGER NOT NULL DEFAULT 0,
    total_messages      BIGINT NOT NULL DEFAULT 0,
    last_message_at     TIMESTAMPTZ,
    PRIMARY KEY (guild_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_levels_guild_xp ON levels(guild_id, xp DESC);

CREATE TABLE IF NOT EXISTS level_roles (
    guild_id    BIGINT NOT NULL,
    level       INTEGER NOT NULL,
    role_id     BIGINT NOT NULL,
    PRIMARY KEY (guild_id, level)
);

CREATE TABLE IF NOT EXISTS economy (
    guild_id        BIGINT NOT NULL,
    user_id         BIGINT NOT NULL,
    balance         BIGINT NOT NULL DEFAULT 0,
    bank            BIGINT NOT NULL DEFAULT 0,
    last_daily      TIMESTAMPTZ,
    last_work       TIMESTAMPTZ,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS tickets (
    id              SERIAL PRIMARY KEY,
    guild_id        BIGINT NOT NULL,
    channel_id      BIGINT NOT NULL UNIQUE,
    user_id         BIGINT NOT NULL,
    status          VARCHAR(16) NOT NULL DEFAULT 'open',
    claimed_by      BIGINT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_tickets_guild_status ON tickets(guild_id, status);

CREATE TABLE IF NOT EXISTS ticket_panels (
    guild_id      BIGINT NOT NULL,
    channel_id    BIGINT NOT NULL,
    message_id    BIGINT NOT NULL PRIMARY KEY,
    category_id   BIGINT
);
