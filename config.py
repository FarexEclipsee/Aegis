"""Centralized configuration loaded from environment variables (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _int_list(raw: str) -> list[int]:
    raw = raw.strip()
    if not raw:
        return []
    return [int(x) for x in raw.split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    token: str = os.getenv("DISCORD_TOKEN", "")
    default_prefix: str = os.getenv("DEFAULT_PREFIX", "!")
    dev_guild_id: int | None = (
        int(os.environ["DEV_GUILD_ID"]) if os.getenv("DEV_GUILD_ID") else None
    )

    # ---- Database ----
    # Leave POSTGRES_DSN unset for local development: the bot automatically
    # falls back to a local SQLite file (see sqlite_path below). Set it to a
    # real DSN (e.g. postgresql://user:pass@host:5432/db) to use PostgreSQL
    # instead — recommended for production/multi-shard deployments.
    postgres_dsn: str = os.getenv("POSTGRES_DSN", "")
    sqlite_path: str = os.getenv("SQLITE_PATH", "data/aegis.sqlite3")

    # ---- Cache ----
    # Leave REDIS_URL unset to skip Redis entirely — guild-config caching
    # falls back to a local in-process dict, which is fine for a single
    # process. Set it to enable Redis-backed caching shared across shards.
    redis_url: str = os.getenv("REDIS_URL", "")

    shard_count: int = int(os.getenv("SHARD_COUNT", "1"))
    shard_ids: list[int] = field(default_factory=lambda: _int_list(os.getenv("SHARD_IDS", "")))

    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # Leveling tuning
    xp_min: int = 15
    xp_max: int = 25
    xp_cooldown_seconds: int = 60

    # Economy tuning
    daily_amount: int = 250
    work_min: int = 50
    work_max: int = 200
    work_cooldown_seconds: int = 3600

    @property
    def use_postgres(self) -> bool:
        """False (the default) means: use the built-in SQLite backend."""
        return bool(self.postgres_dsn.strip())

    @property
    def use_redis(self) -> bool:
        """False (the default) means: guild-config caching stays in-process."""
        return bool(self.redis_url.strip())


settings = Settings()
