"""Guild-config caching layer.

At 1,000-10,000 guild scale, hitting Postgres for a guild_config row on
every single message would be a bottleneck. This layer caches rows in
Redis (shared across all shard processes) with a short TTL, and falls
back to a local in-process dict if Redis isn't configured/reachable so
the bot still runs fine on a single small deployment.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

log = logging.getLogger("aegis.cache")

TTL_SECONDS = 300

DEFAULT_CONFIG: dict[str, Any] = {
    "prefix": "!",
    "mod_log_channel_id": None,
    "mute_role_id": None,
    "level_up_channel_id": None,
    "level_up_message": "GG {user}, you just advanced to level **{level}**!",
    "leveling_enabled": True,
    "ticket_category_id": None,
    "ticket_log_channel_id": None,
    "currency_name": "coins",
    "automod_banned_words": [],
}


class GuildConfigCache:
    def __init__(self, pool, redis_url: str | None):
        self.pool = pool
        self._redis: Optional[Any] = None
        self._redis_url = redis_url
        self._local: dict[int, dict] = {}

    async def connect(self) -> None:
        if not self._redis_url:
            log.info("REDIS_URL not set — guild-config caching will stay in-process.")
            return
        try:
            import redis.asyncio as redis
        except ImportError:
            log.warning(
                "REDIS_URL is set but the 'redis' package isn't installed "
                "(see requirements-postgres.txt) — falling back to local cache."
            )
            return
        try:
            self._redis = redis.from_url(self._redis_url, decode_responses=True)
            await self._redis.ping()
            log.info("Connected to Redis for guild-config caching.")
        except Exception as exc:  # noqa: BLE001
            log.warning("Redis unavailable (%s) — falling back to local cache.", exc)
            self._redis = None

    async def get(self, guild_id: int) -> dict:
        key = f"guildcfg:{guild_id}"

        if self._redis is not None:
            cached = await self._redis.get(key)
            if cached is not None:
                return json.loads(cached)
        elif guild_id in self._local:
            return self._local[guild_id]

        row = await self.pool.fetchrow(
            "SELECT * FROM guild_config WHERE guild_id = $1", guild_id
        )
        if row is None:
            await self.pool.execute(
                "INSERT INTO guild_config (guild_id) VALUES ($1) ON CONFLICT DO NOTHING",
                guild_id,
            )
            data = {**DEFAULT_CONFIG}
        else:
            data = dict(row)
            data.pop("guild_id", None)
            data.pop("created_at", None)

        await self._store(guild_id, data)
        return data

    async def invalidate(self, guild_id: int) -> None:
        key = f"guildcfg:{guild_id}"
        if self._redis is not None:
            await self._redis.delete(key)
        self._local.pop(guild_id, None)

    async def _store(self, guild_id: int, data: dict) -> None:
        if self._redis is not None:
            await self._redis.set(f"guildcfg:{guild_id}", json.dumps(data, default=str), ex=TTL_SECONDS)
        else:
            self._local[guild_id] = data
