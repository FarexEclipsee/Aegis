"""Core listeners: XP gain, level-up handling, global error handling."""
from __future__ import annotations

import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from config import settings
from utils import embeds
from utils.checks import ModerationError

log = logging.getLogger("aegis.events")


def xp_for_level(level: int) -> int:
    """Total XP required to reach `level`. Quadratic-ish curve so early
    levels come quickly and later levels take real effort."""
    return 5 * (level ** 2) + 50 * level + 100


class Events(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot
        self._xp_cooldowns: dict[tuple[int, int], float] = {}

    # ---------- XP / leveling ----------

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return

        cfg = await self.bot.config_cache.get(message.guild.id)

        if cfg["automod_banned_words"] and not message.author.guild_permissions.manage_messages:
            content_lower = message.content.lower()
            if any(word in content_lower for word in cfg["automod_banned_words"]):
                try:
                    await message.delete()
                    warn = await message.channel.send(
                        embed=embeds.warning(f"{message.author.mention}, that message was removed by automod."),
                    )
                    await warn.delete(delay=5)
                except discord.Forbidden:
                    pass
                return

        if not cfg["leveling_enabled"]:
            return

        key = (message.guild.id, message.author.id)
        now = time.time()
        last = self._xp_cooldowns.get(key, 0)
        if now - last < settings.xp_cooldown_seconds:
            return
        self._xp_cooldowns[key] = now

        gained = random.randint(settings.xp_min, settings.xp_max)

        row = await self.bot.pool.fetchrow(
            """
            INSERT INTO levels (guild_id, user_id, xp, total_messages, last_message_at)
            VALUES ($1, $2, $3, 1, now())
            ON CONFLICT (guild_id, user_id) DO UPDATE
                SET xp = levels.xp + $3,
                    total_messages = levels.total_messages + 1,
                    last_message_at = now()
            RETURNING xp, level
            """,
            message.guild.id, message.author.id, gained,
        )

        current_xp, current_level = row["xp"], row["level"]
        next_level_xp = xp_for_level(current_level + 1)

        if current_xp >= next_level_xp:
            new_level = current_level + 1
            await self.bot.pool.execute(
                "UPDATE levels SET level = $1 WHERE guild_id = $2 AND user_id = $3",
                new_level, message.guild.id, message.author.id,
            )
            await self._handle_level_up(message, new_level, cfg)

    async def _handle_level_up(self, message: discord.Message, new_level: int, cfg: dict) -> None:
        # Reward coins on level up.
        reward = new_level * 25
        await self.bot.pool.execute(
            """
            INSERT INTO economy (guild_id, user_id, balance)
            VALUES ($1, $2, $3)
            ON CONFLICT (guild_id, user_id) DO UPDATE SET balance = economy.balance + $3
            """,
            message.guild.id, message.author.id, reward,
        )

        channel = message.channel
        if cfg["level_up_channel_id"]:
            target = message.guild.get_channel(cfg["level_up_channel_id"])
            if target is not None:
                channel = target

        text = cfg["level_up_message"].format(user=message.author.mention, level=new_level)
        try:
            await channel.send(embed=embeds.success(f"{text}\n+**{reward}** {cfg['currency_name']}", title="Level Up! 🎉"))
        except discord.Forbidden:
            pass

        # Level-role rewards.
        role_row = await self.bot.pool.fetchrow(
            "SELECT role_id FROM level_roles WHERE guild_id = $1 AND level = $2",
            message.guild.id, new_level,
        )
        if role_row:
            role = message.guild.get_role(role_row["role_id"])
            if role and message.guild.me.guild_permissions.manage_roles:
                try:
                    await message.author.add_roles(role, reason=f"Reached level {new_level}")
                except discord.Forbidden:
                    pass

    # ---------- guild join/remove ----------

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        log.info("Joined guild %s (%s) — now in %d guilds", guild.name, guild.id, len(self.bot.guilds))
        await self.bot.pool.execute(
            "INSERT INTO guild_config (guild_id) VALUES ($1) ON CONFLICT DO NOTHING", guild.id
        )

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        log.info("Removed from guild %s (%s)", guild.name, guild.id)
        if self.bot.config_cache:
            await self.bot.config_cache.invalidate(guild.id)

    # ---------- global error handling ----------

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: Exception) -> None:
        error = getattr(error, "original", error)
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, ModerationError):
            await ctx.send(embed=embeds.error(str(error)))
            return
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(embed=embeds.error("You don't have permission to do that."))
            return
        if isinstance(error, commands.CheckFailure):
            await ctx.send(embed=embeds.error("You don't have permission to use that command here."))
            return
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(embed=embeds.warning(f"Slow down — try again in {error.retry_after:.1f}s."))
            return
        if isinstance(error, commands.MemberNotFound):
            await ctx.send(embed=embeds.error("I couldn't find that member."))
            return
        log.exception("Unhandled command error in %s", ctx.command, exc_info=error)
        await ctx.send(embed=embeds.error("Something went wrong running that command."))

    @commands.Cog.listener()
    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, ModerationError):
            msg = embeds.error(str(error))
        elif isinstance(error, app_commands.CommandOnCooldown):
            msg = embeds.warning(f"Slow down — try again in {error.retry_after:.1f}s.")
        elif isinstance(error, app_commands.MissingPermissions):
            msg = embeds.error("You don't have permission to do that.")
        else:
            log.exception("Unhandled app command error", exc_info=error)
            msg = embeds.error("Something went wrong running that command.")

        if interaction.response.is_done():
            await interaction.followup.send(embed=msg, ephemeral=True)
        else:
            await interaction.response.send_message(embed=msg, ephemeral=True)


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Events(bot))
