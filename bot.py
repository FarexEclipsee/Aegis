"""Aegis — entrypoint.

Run with `python bot.py`. Designed to run as one process per group of
shards (see SHARD_COUNT / SHARD_IDS in .env) so it can be horizontally
scaled across multiple containers for large deployments.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

import discord
from discord.ext import commands

from config import settings
from database.backend import create_database
from utils.cache import GuildConfigCache
from utils.logger import setup_logging

log = setup_logging(settings.log_level, process_name="bot")

INITIAL_EXTENSIONS = [
    "cogs.events",
    "cogs.moderation",
    "cogs.leveling",
    "cogs.economy",
    "cogs.tickets",
    "cogs.fun",
    "cogs.utility",
    "cogs.admin",
]

INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True


class Aegis(commands.AutoShardedBot):
    def __init__(self) -> None:
        super().__init__(
            command_prefix=self._get_prefix,
            intents=INTENTS,
            help_command=None,
            shard_count=settings.shard_count or None,
            shard_ids=settings.shard_ids or None,
            case_insensitive=True,
        )
        self.pool: Any | None = None
        self.config_cache: GuildConfigCache | None = None
        self.start_time: float = time.time()

    async def _get_prefix(self, bot: "Aegis", message: discord.Message):
        if message.guild is None:
            return commands.when_mentioned_or(settings.default_prefix)(bot, message)
        cfg = await self.config_cache.get(message.guild.id)
        return commands.when_mentioned_or(cfg["prefix"])(bot, message)

    async def setup_hook(self) -> None:
        self.pool = await create_database(settings)
        log.info("Database backend: %s", "PostgreSQL" if settings.use_postgres else "SQLite")

        self.config_cache = GuildConfigCache(self.pool, settings.redis_url or None)
        await self.config_cache.connect()

        for ext in INITIAL_EXTENSIONS:
            try:
                await self.load_extension(ext)
                log.info("Loaded extension %s", ext)
            except Exception:
                log.exception("Failed to load extension %s", ext)

        # Re-register the persistent ticket panel view so buttons keep
        # working across restarts (view added with a static custom_id).
        from cogs.tickets import TicketPanelView
        self.add_view(TicketPanelView())

        if settings.dev_guild_id:
            guild = discord.Object(id=settings.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d commands to dev guild %s", len(synced), settings.dev_guild_id)
        else:
            synced = await self.tree.sync()
            log.info("Synced %d global commands", len(synced))

    async def on_ready(self) -> None:
        log.info(
            "Logged in as %s (%s) | shards=%s | guilds=%d",
            self.user, self.user.id, self.shard_ids or "all", len(self.guilds),
        )
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="over your server")
        )

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
        await super().close()


async def main() -> None:
    if not settings.token:
        raise SystemExit("DISCORD_TOKEN is not set. Copy .env.example to .env and fill it in.")
    bot = Aegis()
    async with bot:
        await bot.start(settings.token)


if __name__ == "__main__":
    asyncio.run(main())
