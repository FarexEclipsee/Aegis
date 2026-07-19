# Aegis

A production-structured, all-in-one Discord bot: moderation, leveling
(with coin rewards), a lightweight economy, a full ticket system, fun
commands, and per-server config — all commands available as both
slash (`/`) and prefix (`!`) commands via discord.py hybrid commands.

Runs out of the box on SQLite — zero external services needed for local
development. Set `POSTGRES_DSN` (and optionally `REDIS_URL`) to switch to
PostgreSQL + Redis-backed guild-config caching and sharding for production
scale, without changing any code.

## Features

- **Moderation** — warn / warnings / clearwarnings, kick, ban, unban,
  timeout / untimeout, purge, full mod-log channel, role-hierarchy
  safety checks, keyword automod filter.
- **Leveling** — XP on message (cooldown-limited), levels, rank cards,
  paginated leaderboard, configurable level-up channel/message,
  level-based role rewards, coin rewards on level-up.
- **Economy** — wallet + bank balances, daily claim, work command, pay
  other members, deposit/withdraw, richest leaderboard, per-server
  currency name.
- **Tickets** — persistent button panel, private per-user ticket
  channels, claim/close buttons, add/remove members from a ticket,
  configurable category + log channel.
- **Fun** — 8-ball, coinflip, dice, interactive rock-paper-scissors.
- **Admin** — prefix, mod-log channel, mute role, currency name,
  automod word list, live config viewer, bot stats (guild count,
  shard info, uptime, latency).

## Quick start (no external services)

1. `cp .env.example .env` and fill in `DISCORD_TOKEN`. Leave
   `POSTGRES_DSN` and `REDIS_URL` empty — that's the default.
2. `pip install -r requirements.txt`
3. `python bot.py`

That's it — the bot creates a local SQLite database (`data/aegis.sqlite3`
by default) and applies its schema automatically on first boot. Guild
config caching runs in-process (no Redis needed). Slash commands sync
globally, or instantly to `DEV_GUILD_ID` if you set one.

## Quick start (Docker)

`docker compose up --build` — same as above, just containerized. The
SQLite file persists in a named volume across restarts.

## Switching to PostgreSQL + Redis

Recommended once you're running multiple shards/containers against the
same database, or want caching shared across processes.

1. Install the extra dependencies: `pip install -r requirements-postgres.txt`
   (or build the Docker image with `--build-arg WITH_POSTGRES=1`).
2. Set `POSTGRES_DSN` (and optionally `REDIS_URL`) in `.env`.
3. With Docker, bring up Postgres/Redis alongside the bot with the
   `postgres` profile: `docker compose --profile postgres up --build`.

Nothing else changes — every cog talks to `bot.pool` the same way
regardless of which backend is active; `database/backend.py` picks
PostgreSQL automatically whenever `POSTGRES_DSN` is set, and falls back to
SQLite (with Redis-dependent caching disabled) whenever it isn't.

## Scaling to thousands of guilds

Requires the PostgreSQL + Redis backend (see above) — SQLite is a single
file meant for one process and isn't shareable across a sharded fleet.

- **Caching**: guild config is cached in Redis with a 5-minute TTL, so
  the hot path (every message) rarely touches Postgres.
- **Connection pooling**: asyncpg pool (2–15 connections) shared across
  all cogs.
- **Sharding**: `SHARD_COUNT` / `SHARD_IDS` in `.env` let you run
  multiple bot containers, each owning a slice of shards, all sharing
  the same Postgres + Redis. See the commented example block in
  `docker-compose.yml`. Discord requires sharding once you cross 2,500
  guilds — this bot is ready for it from day one.
- **Idempotent migrations**: `schema.sql` uses `IF NOT EXISTS`
  everywhere, so every replica can safely run it on boot with no
  coordination needed.

## Project layout

```
aegis/
├── bot.py                # entrypoint for a single process (internal sharding)
├── launcher.py            # optional multi-process cluster launcher (see below)
├── config.py               # env-driven settings
├── .env / .env.example
├── database/
│   ├── schema.sql            # full current schema (PostgreSQL), runs on every boot
│   ├── schema_sqlite.sql       # same schema, SQLite dialect
│   ├── backend.py                # picks Postgres or SQLite based on config, applies schema
│   ├── sqlite_backend.py           # SQLite adapter (mimics the asyncpg.Pool interface)
│   └── migrations/              # history of PostgreSQL schema changes, for reference
├── cogs/
│   ├── moderation/    ├── leveling/    ├── economy/    ├── tickets/
│   ├── utility/       ├── fun/         ├── admin/       └── events/
│   (each is a package: cog.py holds the Cog class + setup(), __init__.py re-exports it)
├── utils/
│   ├── embeds.py            # consistent embed styling
│   ├── checks.py              # permission + moderation-hierarchy checks
│   ├── cache.py                 # guild config cache — Redis if configured, else in-process
│   ├── pagination.py              # button-based paginator
│   └── logger.py                    # console + rotating file logging
├── assets/                # logo/banner/screenshots for the repo README
└── logs/                  # runtime logs (gitignored)
```

### Single process vs. cluster launcher

- **`python bot.py`** — runs one process, internally sharded via
  `AutoShardedBot`. Fine until you outgrow what one process/machine
  can hold.
- **`python launcher.py`** — for real horizontal scaling: set
  `TOTAL_SHARDS` and `CLUSTER_COUNT` in the environment, and it spawns
  that many `bot.py` subprocesses, each owning its own slice of
  shards, restarting any that crash with exponential backoff.
  Example: `TOTAL_SHARDS=8 CLUSTER_COUNT=4 python launcher.py` runs 4
  clusters of 2 shards each.

## Required bot permissions / intents

Enable **Server Members Intent** and **Message Content Intent** in the
Discord Developer Portal for your application. Invite the bot with at
least: Manage Roles, Manage Channels, Kick Members, Ban Members,
Moderate Members, Manage Messages, Send Messages, Embed Links, Read
Message History.

## Author

**Farex Eclipse**
- GitHub: [@farexeclipsee](https://github.com/farexeclipsee)
- Email: farexeclipse@gmail.com
