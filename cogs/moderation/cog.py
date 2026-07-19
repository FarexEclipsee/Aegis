"""Moderation: warn, kick, ban, timeout, purge, mod-log."""
from __future__ import annotations

import datetime as dt

import discord
from discord import app_commands
from discord.ext import commands

from utils import embeds
from utils.checks import can_moderate, is_mod
from utils.pagination import Paginator


async def _log_action(bot, guild: discord.Guild, user: discord.abc.User, moderator: discord.abc.User,
                       action: str, reason: str | None, duration_seconds: int | None = None) -> None:
    await bot.pool.execute(
        """INSERT INTO mod_logs (guild_id, user_id, moderator_id, action, reason, duration_seconds)
           VALUES ($1, $2, $3, $4, $5, $6)""",
        guild.id, user.id, moderator.id, action, reason, duration_seconds,
    )
    cfg = await bot.config_cache.get(guild.id)
    if cfg["mod_log_channel_id"]:
        channel = guild.get_channel(cfg["mod_log_channel_id"])
        if channel:
            embed = embeds.brand(reason or "No reason provided", title=f"{action.title()} — {user}")
            embed.set_footer(text=f"Moderator: {moderator} ({moderator.id})")
            embed.set_thumbnail(url=user.display_avatar.url if hasattr(user, "display_avatar") else None)
            try:
                await channel.send(embed=embed)
            except discord.Forbidden:
                pass


class Moderation(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    # ---------------- warn ----------------

    @commands.hybrid_command(description="Warn a member.")
    @app_commands.describe(member="Member to warn", reason="Why they're being warned")
    @is_mod()
    async def warn(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided"):
        err = can_moderate(ctx.author, member)
        if err:
            return await ctx.send(embed=embeds.error(err))

        await self.bot.pool.execute(
            "INSERT INTO warnings (guild_id, user_id, moderator_id, reason) VALUES ($1, $2, $3, $4)",
            ctx.guild.id, member.id, ctx.author.id, reason,
        )
        await _log_action(self.bot, ctx.guild, member, ctx.author, "warn", reason)
        await ctx.send(embed=embeds.success(f"{member.mention} has been warned.\n**Reason:** {reason}"))

        try:
            await member.send(embed=embeds.warning(f"You were warned in **{ctx.guild.name}**.\n**Reason:** {reason}"))
        except discord.Forbidden:
            pass

    @commands.hybrid_command(description="List a member's warnings.")
    @app_commands.describe(member="Member to check")
    @is_mod()
    async def warnings(self, ctx: commands.Context, member: discord.Member):
        rows = await self.bot.pool.fetch(
            "SELECT * FROM warnings WHERE guild_id = $1 AND user_id = $2 ORDER BY created_at DESC",
            ctx.guild.id, member.id,
        )
        if not rows:
            return await ctx.send(embed=embeds.info(f"{member.mention} has no warnings."))

        lines = [f"**#{r['id']}** — {r['reason']} (<t:{int(r['created_at'].timestamp())}:R>)" for r in rows]
        chunks = ["\n".join(lines[i:i + 10]) for i in range(0, len(lines), 10)]
        pages = [embeds.brand(chunk, title=f"Warnings for {member} ({len(rows)} total)") for chunk in chunks]
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=Paginator(pages, ctx.author.id))

    @commands.hybrid_command(description="Clear all warnings for a member.")
    @app_commands.describe(member="Member to clear")
    @is_mod()
    async def clearwarnings(self, ctx: commands.Context, member: discord.Member):
        result = await self.bot.pool.execute(
            "DELETE FROM warnings WHERE guild_id = $1 AND user_id = $2", ctx.guild.id, member.id
        )
        count = int(result.split()[-1]) if result else 0
        await ctx.send(embed=embeds.success(f"Cleared {count} warning(s) for {member.mention}."))

    # ---------------- kick / ban ----------------

    @commands.hybrid_command(description="Kick a member.")
    @app_commands.describe(member="Member to kick", reason="Reason")
    @commands.has_permissions(kick_members=True)
    @is_mod()
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided"):
        err = can_moderate(ctx.author, member)
        if err:
            return await ctx.send(embed=embeds.error(err))
        try:
            await member.send(embed=embeds.warning(f"You were kicked from **{ctx.guild.name}**.\n**Reason:** {reason}"))
        except discord.Forbidden:
            pass
        await member.kick(reason=f"{ctx.author}: {reason}")
        await _log_action(self.bot, ctx.guild, member, ctx.author, "kick", reason)
        await ctx.send(embed=embeds.success(f"{member} has been kicked.\n**Reason:** {reason}"))

    @commands.hybrid_command(description="Ban a member.")
    @app_commands.describe(member="Member to ban", reason="Reason", delete_days="Days of message history to delete (0-7)")
    @commands.has_permissions(ban_members=True)
    @is_mod()
    async def ban(self, ctx: commands.Context, member: discord.Member, delete_days: app_commands.Range[int, 0, 7] = 0, *, reason: str = "No reason provided"):
        err = can_moderate(ctx.author, member)
        if err:
            return await ctx.send(embed=embeds.error(err))
        try:
            await member.send(embed=embeds.error(f"You were banned from **{ctx.guild.name}**.\n**Reason:** {reason}"))
        except discord.Forbidden:
            pass
        await member.ban(reason=f"{ctx.author}: {reason}", delete_message_seconds=delete_days * 86400)
        await _log_action(self.bot, ctx.guild, member, ctx.author, "ban", reason)
        await ctx.send(embed=embeds.success(f"{member} has been banned.\n**Reason:** {reason}"))

    @commands.hybrid_command(description="Unban a user by ID.")
    @app_commands.describe(user_id="The user ID to unban", reason="Reason")
    @commands.has_permissions(ban_members=True)
    @is_mod()
    async def unban(self, ctx: commands.Context, user_id: str, *, reason: str = "No reason provided"):
        try:
            user = discord.Object(id=int(user_id))
            await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
        except (ValueError, discord.NotFound):
            return await ctx.send(embed=embeds.error("That user isn't banned or the ID is invalid."))
        await _log_action(self.bot, ctx.guild, user, ctx.author, "unban", reason)
        await ctx.send(embed=embeds.success(f"Unbanned user `{user_id}`."))

    # ---------------- timeout ----------------

    @commands.hybrid_command(description="Timeout (mute) a member for a duration in minutes.")
    @app_commands.describe(member="Member to timeout", minutes="Duration in minutes (max 40320 = 28 days)", reason="Reason")
    @commands.has_permissions(moderate_members=True)
    @is_mod()
    async def timeout(self, ctx: commands.Context, member: discord.Member, minutes: app_commands.Range[int, 1, 40320], *, reason: str = "No reason provided"):
        err = can_moderate(ctx.author, member)
        if err:
            return await ctx.send(embed=embeds.error(err))
        until = discord.utils.utcnow() + dt.timedelta(minutes=minutes)
        await member.timeout(until, reason=f"{ctx.author}: {reason}")
        await _log_action(self.bot, ctx.guild, member, ctx.author, "timeout", reason, minutes * 60)
        await ctx.send(embed=embeds.success(f"{member.mention} has been timed out for **{minutes}m**.\n**Reason:** {reason}"))

    @commands.hybrid_command(description="Remove a member's timeout.")
    @app_commands.describe(member="Member to un-timeout")
    @commands.has_permissions(moderate_members=True)
    @is_mod()
    async def untimeout(self, ctx: commands.Context, member: discord.Member):
        await member.timeout(None, reason=f"Removed by {ctx.author}")
        await _log_action(self.bot, ctx.guild, member, ctx.author, "untimeout", None)
        await ctx.send(embed=embeds.success(f"Removed timeout for {member.mention}."))

    # ---------------- purge ----------------

    @commands.hybrid_command(description="Bulk delete messages in this channel.")
    @app_commands.describe(amount="Number of messages to delete (1-100)", member="Only delete messages from this member")
    @commands.has_permissions(manage_messages=True)
    @is_mod()
    async def purge(self, ctx: commands.Context, amount: app_commands.Range[int, 1, 100], member: discord.Member | None = None):
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        else:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

        def check(m: discord.Message) -> bool:
            return member is None or m.author.id == member.id

        deleted = await ctx.channel.purge(limit=amount, check=check)
        msg = embeds.success(f"Deleted {len(deleted)} message(s).")
        if ctx.interaction:
            await ctx.send(embed=msg, ephemeral=True)
        else:
            await ctx.send(embed=msg, delete_after=5)


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Moderation(bot))
